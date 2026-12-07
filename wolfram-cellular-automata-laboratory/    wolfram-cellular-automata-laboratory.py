#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Laboratório Wolfram — autômatos celulares elementares sobre os inteiros.

Python 3.10+; interface: Tkinter e Pillow. No Debian:
    sudo apt install python3-tk python3-pil python3-pil.imagetk
"""
from __future__ import annotations

import argparse
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
import math
import os
from pathlib import Path
import queue
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
import zlib

MAX_SIDE = 100
EXAMPLE = "00000;10000"
BIT_BYTES = tuple(bytes((n >> k) & 1 for k in range(8)) for n in range(256))
COLORS = {"zero": "#111C2D", "one": "#67E8C1", "background": "#080E18",
          "grid": "#2B3C50"}


def parse_initial(text: str) -> tuple[int, list[int]]:
    """O símbolo imediatamente após ';' é a célula de índice zero."""
    text = text.strip()
    if text.count(";") != 1 or re.fullmatch(r"[01]*;[01]*", text) is None:
        raise ValueError("Use somente 0 e 1, com um único ponto e vírgula. Exemplo: 001;100.")
    negative, nonnegative = text.split(";")
    if not negative and not nonnegative:
        raise ValueError("Escreva pelo menos uma célula. Exemplo: ;1.")
    if max(len(negative), len(nonnegative)) > MAX_SIDE:
        raise ValueError(f"São permitidas até {MAX_SIDE} células de cada lado do ponto e vírgula.")
    return -len(negative), [int(c) for c in negative + nonnegative]


@dataclass(frozen=True)
class Row:
    left: int
    width: int
    background: int
    packed: bytes

    def value(self, index: int) -> int:
        p = index - self.left
        return ((self.packed[p // 8] >> (p % 8)) & 1
                if 0 <= p < self.width else self.background)

    def values(self, left: int, count: int) -> bytes:
        """Recorta uma linha sem descompactar células fora do recorte."""
        result = bytearray([self.background]) * count
        a, b = max(left, self.left), min(left + count, self.left + self.width)
        if b > a:
            offset, length = a - self.left, b - a
            raw = self.packed[offset // 8:(offset + length + 7) // 8]
            decoded = b"".join(BIT_BYTES[v] for v in raw)
            result[a - left:b - left] = decoded[offset % 8:offset % 8 + length]
        return bytes(result)


class Automaton:
    """Atualização simultânea exata: bit p da regra corresponde à vizinhança p.

    Guarda um intervalo finito e o estado uniforme do seu complemento infinito.
    O intervalo cresce uma posição por lado a cada geração. O fundo da rede
    também evolui; isso é essencial, por exemplo, nas regras 1, 51 e 255.
    """
    def __init__(self, rule: int, left: int, values: list[int]):
        if not isinstance(rule, int) or not 0 <= rule <= 255:
            raise ValueError("A regra deve ser um inteiro entre 0 e 255.")
        if not values or any(v not in (0, 1) for v in values):
            raise ValueError("A configuração deve conter células binárias.")
        self.rule = rule
        self.left = self.initial_left = left
        self.width = self.initial_width = len(values)
        self.background = 0
        self.bits = sum(v << i for i, v in enumerate(values))
        self.generation = 0
        self.patterns = tuple(p for p in range(8) if (rule >> p) & 1)

    def row(self) -> Row:
        return Row(self.left, self.width, self.background,
                   self.bits.to_bytes((self.width + 7) // 8, "little"))

    def step(self) -> Row:
        width = self.width + 2
        mask = (1 << width) - 1
        center = self.bits << 1
        if self.background:
            center |= 1 | (1 << (width - 1))
        left = ((center << 1) & mask) | self.background
        right = (center >> 1) | (self.background << (width - 1))
        inverse_left, inverse_center, inverse_right = mask ^ left, mask ^ center, mask ^ right
        result = 0
        for p in self.patterns:
            result |= ((left if p & 4 else inverse_left)
                       & (center if p & 2 else inverse_center)
                       & (right if p & 1 else inverse_right))
        self.background = (self.rule >> (7 if self.background else 0)) & 1
        self.bits = result
        self.width = width
        self.left -= 1
        self.generation += 1
        return self.row()


class History:
    """Histórico em disco com cache limitado a 8 MiB, sem teto de gerações."""
    def __init__(self, initial: Row):
        self.directory = tempfile.TemporaryDirectory(prefix="wolfram_")
        self.path = str(Path(self.directory.name) / "history.sqlite3")
        self.connection = sqlite3.connect(self.path)
        self.connection.execute("PRAGMA cache_size=-2048")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        self.connection.execute("CREATE TABLE rows (t INTEGER PRIMARY KEY, x INTEGER, "
                                "n INTEGER, b INTEGER, data BLOB)")
        self.cache: OrderedDict[int, Row] = OrderedDict()
        self.cache_bytes = 0
        self.count = 0
        self.last_commit = time.monotonic()
        self.append(initial)
        self.flush()

    def _remember(self, t: int, row: Row) -> Row:
        if t in self.cache:
            self.cache.move_to_end(t)
            return self.cache[t]
        self.cache[t] = row
        self.cache_bytes += len(row.packed) + 160
        while self.cache_bytes > 8 * 1024 ** 2 and len(self.cache) > 1:
            _, old = self.cache.popitem(last=False)
            self.cache_bytes -= len(old.packed) + 160
        return row

    def append(self, row: Row) -> None:
        self.connection.execute("INSERT INTO rows VALUES (?, ?, ?, ?, ?)",
                                (self.count, row.left, row.width, row.background,
                                 zlib.compress(row.packed, level=1)))
        self._remember(self.count, row)
        self.count += 1
        if time.monotonic() - self.last_commit > 0.5:
            self.flush()

    def get(self, t: int) -> Row:
        if t in self.cache:
            self.cache.move_to_end(t)
            return self.cache[t]
        record = self.connection.execute("SELECT x,n,b,data FROM rows WHERE t=?", (t,)).fetchone()
        if record is None:
            raise IndexError(t)
        x, n, b, packed = record
        return self._remember(t, Row(x, n, b, zlib.decompress(packed)))

    def flush(self) -> None:
        self.connection.commit()
        self.last_commit = time.monotonic()

    def close(self) -> None:
        self.connection.close()
        self.cache.clear()
        self.directory.cleanup()


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def palette(colors: dict[str, str]) -> list[int]:
    return [v for key in ("zero", "one", "grid", "background") for v in rgb(colors[key])]


def available_memory() -> int:
    """Memória disponível no momento; estimativa conservadora fora do Linux."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return 512 * 1024 ** 2


def photo_limits() -> tuple[int, int]:
    # Reserva ampla para o sistema e para abrir o PNG em um visualizador RGBA.
    # São limites conservadores estimados, não uma certificação de hardware.
    return max(1, min(64_000_000, available_memory() // 32)), 32768


def max_photo_scale(columns: int, rows: int, limits=None) -> int:
    pixels, dimension = limits or photo_limits()
    return min(64, math.isqrt(pixels // (columns * rows)),
               dimension // columns, dimension // rows)


class ExportCancelled(Exception):
    pass


def export_png(history_path: str, destination: str, bounds: tuple[int, int, int, int],
               scale: int, colors: dict[str, str], grid: bool = True,
               metadata: dict | None = None, progress=None,
               cancel: threading.Event | None = None) -> None:
    """PNG sem perdas, escrito linha a linha. Nunca aloca a imagem inteira.

    bounds = (primeiro índice, primeira geração, número de células, gerações).
    A troca do arquivo de destino é atômica e só ocorre ao terminar com sucesso.
    """
    x0, t0, columns, rows = bounds
    if columns <= 0 or rows <= 0 or scale < 1:
        raise ValueError("Dimensões da fotografia inválidas.")
    width, height = columns * scale, rows * scale
    if max(width, height) > 2 ** 31 - 1:
        raise ValueError("A imagem excede as dimensões do formato PNG.")
    target = Path(destination)
    temporary = None
    connection = None
    try:
        connection = sqlite3.connect(Path(history_path).resolve().as_uri() + "?mode=ro", uri=True)
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".wolfram_", suffix=".png.tmp",
                                         dir=target.parent, delete=False) as stream:
            temporary = stream.name

            def chunk(kind: bytes, payload: bytes):
                stream.write(struct.pack(">I", len(payload)))
                stream.write(kind)
                stream.write(payload)
                stream.write(struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

            stream.write(b"\x89PNG\r\n\x1a\n")
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
            chunk(b"PLTE", bytes(palette(colors)))
            info = {"Software": "Laboratorio Wolfram", "Bounds": str(bounds),
                    "PixelsPerCell": str(scale), **(metadata or {})}
            for key, value in info.items():
                chunk(b"tEXt", str(key).encode("latin1", "replace")[:79] + b"\0"
                      + str(value).encode("latin1", "replace"))
            compressor = zlib.compressobj(level=6)
            with_grid = grid and scale >= 4
            repeated = tuple(bytes([v]) * (scale - 1) + b"\x02" if with_grid
                             else bytes([v]) * scale for v in (0, 1))
            horizontal_grid = b"\0" + b"\x02" * width
            for offset in range(rows):
                if cancel is not None and cancel.is_set():
                    raise ExportCancelled()
                record = connection.execute("SELECT x,n,b,data FROM rows WHERE t=?",
                                            (t0 + offset,)).fetchone()
                if record is None:
                    raise ValueError("O recorte contém gerações ainda não calculadas.")
                x, n, background, packed = record
                values = Row(x, n, background, zlib.decompress(packed)).values(x0, columns)
                scanline = b"\0" + (values if scale == 1 else b"".join(repeated[v] for v in values))
                for sy in range(scale):
                    data = compressor.compress(horizontal_grid if with_grid and sy == scale - 1
                                               else scanline)
                    if data:
                        chunk(b"IDAT", data)
                if progress is not None and (offset % 32 == 0 or offset == rows - 1):
                    progress((offset + 1) / rows)
            tail = compressor.flush()
            if tail:
                chunk(b"IDAT", tail)
            chunk(b"IEND", b"")
        if cancel is not None and cancel.is_set():
            raise ExportCancelled()
        os.replace(temporary, target)
        temporary = None
    finally:
        if connection is not None:
            connection.close()
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def render_view(history: History, width: int, height: int, view_x: float,
                view_t: float, cell_size: float, colors: dict[str, str], grid: bool):
    """Rasteriza somente a janela; zoom menor que um pixel usa amostragem."""
    from PIL import Image, ImageDraw
    width, height = max(1, width), max(1, height)
    pal = palette(colors)
    canvas = Image.new("P", (width, height), 3)
    canvas.putpalette(pal)
    if cell_size >= 1:
        x0, t0 = math.floor(view_x), math.floor(view_t)
        columns = math.ceil(width / cell_size) + 2
        rows = math.ceil(height / cell_size) + 2
        raw = bytearray()
        for t in range(t0, t0 + rows):
            raw.extend(history.get(t).values(x0, columns) if 0 <= t < history.count
                       else b"\x03" * columns)
        block = Image.frombytes("P", (columns, rows), bytes(raw))
        block.putpalette(pal)
        block = block.resize((round(columns * cell_size), round(rows * cell_size)),
                             resample=Image.Resampling.NEAREST)
        dx, dy = round((x0 - view_x) * cell_size), round((t0 - view_t) * cell_size)
        canvas.paste(block, (dx, dy))
        if grid and cell_size >= 5:
            draw = ImageDraw.Draw(canvas)
            bottom = min(height - 1, round((history.count - view_t) * cell_size) - 1)
            if bottom >= 0:
                for column in range(columns + 1):
                    x = round(dx + column * cell_size) - 1
                    draw.line((x, 0, x, bottom), fill=2, width=1)
                for row in range(rows + 1):
                    y = round(dy + row * cell_size) - 1
                    if 0 <= y <= bottom:
                        draw.line((0, y, width - 1, y), fill=2, width=1)
    else:
        indices = [math.floor(view_x + (px + 0.5) / cell_size) for px in range(width)]
        raw = bytearray()
        for py in range(height):
            t = math.floor(view_t + (py + 0.5) / cell_size)
            if 0 <= t < history.count:
                row = history.get(t)
                raw.extend(row.value(i) for i in indices)
            else:
                raw.extend(b"\x03" * width)
        canvas = Image.frombytes("P", (width, height), bytes(raw))
        canvas.putpalette(pal)
    return canvas.convert("RGB")


def launch() -> None:
    try:
        import tkinter as tk
        from tkinter import ttk, colorchooser, filedialog, messagebox
        from PIL import ImageTk
    except ImportError as exc:
        raise SystemExit("Falta uma dependência. No Debian, execute:\n"
                         "sudo apt install python3-tk python3-pil python3-pil.imagetk\n"
                         f"Detalhe: {exc}") from exc

    class Application:
        BG = "#0B1220"
        PANEL = "#142033"
        TEXT = "#E5EDF7"
        MUTED = "#98AAC2"
        ACCENT = "#67E8C1"
        ZOOMS = (1 / 1024, 1 / 512, 1 / 256, 1 / 128, 1 / 64, 1 / 32,
                 1 / 16, 1 / 8, 1 / 4, 1 / 2, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48)

        def __init__(self, root):
            self.root = root
            root.title("Laboratório Wolfram · 256 autômatos celulares")
            root.geometry(f"{min(1250, root.winfo_screenwidth() - 60)}x"
                          f"{min(820, root.winfo_screenheight() - 80)}")
            root.minsize(900, 560)
            root.configure(bg=self.BG)
            self.colors = dict(COLORS)
            self.model = None
            self.history = None
            self.running = False
            self.cell_size = 8.0
            self.view_x, self.view_t = -50.0, 0.0
            self.dirty = True
            self.credit = 0.0
            self.last_tick = time.monotonic()
            self.last_draw = 0.0
            self.drag_start = None
            self.active_signature = None
            self.active_initial = ""
            self.storage_failed = False
            self.exporting = False
            self.export_cancel = threading.Event()
            self.export_queue = queue.Queue()
            self.closing = False
            self.closed = False
            self.photo_window = None
            self.rule = tk.StringVar(value="30")
            self.speed = tk.DoubleVar(value=30)
            self.follow = tk.BooleanVar(value=True)
            self.grid = tk.BooleanVar(value=True)
            self.initial = tk.StringVar()
            self.status = tk.StringVar(value="Escreva uma configuração e clique em Iniciar. O exemplo é apenas uma guia.")
            self.coordinates = tk.StringVar(value="i ∈ ℤ   ·   t ≥ 0")
            self.configure_style()
            self.build()
            self.initial.trace_add("write", self.input_changed)
            root.bind_all("<Button-1>", self.global_click, add="+")
            root.bind("<space>", self.space_key)
            root.bind("<Escape>", lambda event: self.pause())
            root.protocol("WM_DELETE_WINDOW", self.close)
            self.root.after(20, self.tick)

        def configure_style(self):
            style = ttk.Style(self.root)
            style.theme_use("clam")
            style.configure(".", font=("DejaVu Sans", 10), background=self.BG,
                            foreground=self.TEXT)
            style.configure("TFrame", background=self.BG)
            style.configure("TLabel", background=self.BG, foreground=self.TEXT)
            style.configure("Muted.TLabel", foreground=self.MUTED)
            style.configure("TButton", background=self.PANEL, foreground=self.TEXT,
                            borderwidth=0, padding=(12, 8))
            style.map("TButton", background=[("active", "#263952"), ("disabled", "#172233")],
                      foreground=[("disabled", "#65748A")])
            style.configure("Accent.TButton", background=self.ACCENT, foreground="#09241D")
            style.map("Accent.TButton", background=[("active", "#9AF5D9"), ("disabled", "#263F3C")],
                      foreground=[("disabled", "#78918D")])
            style.configure("TCheckbutton", background=self.BG, foreground=self.TEXT)
            style.map("TCheckbutton", background=[("active", self.BG)])
            style.configure("TCombobox", fieldbackground=self.PANEL, background=self.PANEL,
                            foreground=self.TEXT, arrowcolor=self.ACCENT, padding=6)
            style.map("TCombobox", fieldbackground=[("readonly", self.PANEL)],
                      foreground=[("readonly", self.TEXT)])
            style.configure("TScrollbar", background="#2B3C50", troughcolor=self.BG,
                            arrowcolor=self.MUTED, borderwidth=0)
            self.root.option_add("*TCombobox*Listbox.background", self.PANEL)
            self.root.option_add("*TCombobox*Listbox.foreground", self.TEXT)
            self.root.option_add("*TCombobox*Listbox.selectBackground", "#306352")

        def button(self, parent, text, command, accent=False, **kwargs):
            return ttk.Button(parent, text=text, command=command,
                              style="Accent.TButton" if accent else "TButton", **kwargs)

        def build(self):
            outer = ttk.Frame(self.root, padding=(20, 14, 20, 10))
            outer.pack(fill="both", expand=True)
            header = ttk.Frame(outer)
            header.pack(fill="x")
            ttk.Label(header, text="WOLFRAM", font=("DejaVu Sans", 21, "bold")).pack(side="left")
            ttk.Label(header, text="   /   LABORATÓRIO DE AUTÔMATOS CELULARES",
                      style="Muted.TLabel", font=("DejaVu Sans", 9)).pack(side="left", pady=(8, 0))
            self.button(header, "Ajuda", self.help).pack(side="right")
            ttk.Label(outer, text="256 regras · espaço infinito · evolução em tempo discreto",
                      style="Muted.TLabel").pack(anchor="w", pady=(2, 14))
            input_row = ttk.Frame(outer)
            input_row.pack(fill="x")
            input_box = ttk.Frame(input_row)
            input_box.pack(side="left", fill="x", expand=True, padx=(0, 14))
            ttk.Label(input_box, text="CONFIGURAÇÃO INICIAL", style="Muted.TLabel",
                      font=("DejaVu Sans", 8, "bold")).pack(anchor="w", pady=(0, 5))
            self.entry = tk.Entry(input_box, textvariable=self.initial, bg=self.PANEL,
                                  fg=self.TEXT, insertbackground=self.ACCENT, relief="flat",
                                  font=("DejaVu Sans Mono", 14), highlightthickness=1,
                                  highlightbackground="#30405A", highlightcolor=self.ACCENT)
            self.entry.pack(fill="x", ipady=7)
            # Um rótulo sobreposto deixa o valor real do campo sempre vazio.
            # Tk não oferece alfa por rótulo: a cor mistura cinza e fundo (45%).
            self.placeholder = tk.Label(self.entry, text=EXAMPLE, bg=self.PANEL,
                                        fg="#667384", font=("DejaVu Sans Mono", 14),
                                        cursor="xterm", padx=3, pady=0)
            self.placeholder.place(x=5, rely=0.5, anchor="w")
            self.placeholder.bind("<Button-1>", self.focus_entry)
            self.entry.bind("<FocusIn>", lambda event: self.placeholder.place_forget())
            self.entry.bind("<FocusOut>", self.update_placeholder)
            self.entry.bind("<Return>", lambda event: self.start())
            ttk.Label(input_box, text="Até 10 à esquerda ; até 10 à direita  •  primeiro símbolo à direita = índice 0",
                      style="Muted.TLabel", font=("DejaVu Sans", 9)).pack(anchor="w", pady=(5, 0))
            rule_box = ttk.Frame(input_row)
            rule_box.pack(side="left", anchor="n")
            ttk.Label(rule_box, text="REGRA DE WOLFRAM", style="Muted.TLabel",
                      font=("DejaVu Sans", 8, "bold")).pack(anchor="w", pady=(0, 5))
            self.rule_box = ttk.Combobox(rule_box, textvariable=self.rule, state="readonly",
                                         values=tuple(range(256)), width=10, height=18)
            self.rule_box.pack(ipady=3)
            self.rule_box.bind("<<ComboboxSelected>>", self.rule_changed)
            self.rule_preview = tk.Canvas(rule_box, width=235, height=32, bg=self.BG,
                                          highlightthickness=0)
            self.rule_preview.pack(pady=(4, 0))
            self.draw_rule()
            controls = ttk.Frame(outer)
            controls.pack(fill="x", pady=(13, 9))
            self.start_button = self.button(controls, "▶  Iniciar", self.start, accent=True)
            self.start_button.pack(side="left", padx=(0, 6))
            self.pause_button = self.button(controls, "Ⅱ  Pausar", self.pause, state="disabled")
            self.pause_button.pack(side="left", padx=(0, 6))
            self.reset_button = self.button(controls, "Reiniciar", self.reset)
            self.reset_button.pack(side="left", padx=(0, 6))
            self.step_button = self.button(controls, "+1 geração", self.single_step)
            self.step_button.pack(side="left", padx=(0, 6))
            self.speed_button = self.button(controls, "Velocidade: 30/s", self.speed_dialog)
            self.speed_button.pack(side="left", padx=(0, 6))
            self.photo_button = self.button(controls, "Fotografar PNG", self.photo_dialog)
            self.photo_button.pack(side="right")
            appearance = ttk.Frame(outer)
            appearance.pack(fill="x", pady=(0, 10))
            ttk.Label(appearance, text="CORES", style="Muted.TLabel",
                      font=("DejaVu Sans", 8, "bold")).pack(side="left", padx=(0, 8))
            self.color_buttons = {}
            for key, label in (("zero", "0"), ("one", "1"), ("background", "Fundo"), ("grid", "Grade")):
                b = tk.Button(appearance, text=label, command=lambda k=key: self.choose_color(k),
                              relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
                              font=("DejaVu Sans", 10, "bold"))
                b.pack(side="left", padx=(0, 6))
                self.color_buttons[key] = b
            self.refresh_color_buttons()
            ttk.Checkbutton(appearance, text="Mostrar grade", variable=self.grid,
                            command=self.invalidate).pack(side="left", padx=(6, 0))
            self.button(appearance, "Zoom −", lambda: self.zoom(-1)).pack(side="left", padx=(18, 4))
            self.zoom_label = ttk.Label(appearance, text="8 px/célula", style="Muted.TLabel", width=13)
            self.zoom_label.pack(side="left")
            self.button(appearance, "Zoom +", lambda: self.zoom(1)).pack(side="left", padx=(0, 6))
            self.button(appearance, "Enquadrar", self.fit).pack(side="left")
            nav = ttk.Frame(outer)
            nav.pack(fill="x", pady=(0, 6))
            ttk.Label(nav, text="Roda: rolar  ·  Ctrl + roda: zoom  ·  arrastar: mover",
                      style="Muted.TLabel", font=("DejaVu Sans", 9)).pack(side="left")
            ttk.Checkbutton(nav, text="Acompanhar evolução", variable=self.follow,
                            command=self.follow_changed).pack(side="right")
            self.button(nav, "Última geração", self.latest).pack(side="right", padx=8)
            self.button(nav, "Origem", self.origin).pack(side="right")
            plot = ttk.Frame(outer)
            plot.pack(fill="both", expand=True)
            plot.rowconfigure(1, weight=1)
            plot.columnconfigure(1, weight=1)
            self.top_axis = tk.Canvas(plot, height=23, bg=self.BG, highlightthickness=0)
            self.top_axis.grid(row=0, column=1, sticky="ew")
            self.left_axis = tk.Canvas(plot, width=56, bg=self.BG, highlightthickness=0)
            self.left_axis.grid(row=1, column=0, sticky="ns")
            self.canvas = tk.Canvas(plot, bg=self.colors["background"], highlightthickness=1,
                                    highlightbackground="#29394E", cursor="fleur")
            self.canvas.grid(row=1, column=1, sticky="nsew")
            self.vertical = ttk.Scrollbar(plot, orient="vertical", command=self.scroll_vertical)
            self.vertical.grid(row=1, column=2, sticky="ns")
            self.horizontal = ttk.Scrollbar(plot, orient="horizontal", command=self.scroll_horizontal)
            self.horizontal.grid(row=2, column=1, sticky="ew")
            self.canvas.bind("<Configure>", lambda event: self.invalidate())
            self.canvas.bind("<ButtonPress-1>", self.drag_begin)
            self.canvas.bind("<B1-Motion>", self.drag_move)
            self.canvas.bind("<ButtonRelease-1>", lambda event: setattr(self, "drag_start", None))
            self.canvas.bind("<Motion>", self.mouse_move)
            for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.canvas.bind(event, self.wheel)
            bottom = ttk.Frame(outer)
            bottom.pack(fill="x", pady=(9, 0))
            self.status_label = ttk.Label(bottom, textvariable=self.status, wraplength=900,
                                          style="Muted.TLabel", font=("DejaVu Sans", 9))
            self.status_label.pack(side="left", fill="x", expand=True)
            ttk.Label(bottom, textvariable=self.coordinates, style="Muted.TLabel",
                      font=("DejaVu Sans Mono", 9)).pack(side="right", padx=(8, 0))

        def invalidate(self):
            self.dirty = True

        def focus_entry(self, event=None):
            self.placeholder.place_forget()
            self.entry.focus_set()
            return "break"

        def update_placeholder(self, event=None):
            if not self.initial.get() and self.root.focus_get() is not self.entry:
                self.placeholder.place(x=5, rely=0.5, anchor="w")
            else:
                self.placeholder.place_forget()

        def global_click(self, event):
            if event.widget not in (self.entry, self.placeholder) and self.root.focus_get() is self.entry:
                self.root.focus_set()
                self.update_placeholder()

        def input_changed(self, *args):
            self.update_placeholder()
            if self.model is not None and not self.exporting:
                self.pause()
                self.status.set("Configuração alterada. Iniciar começa uma nova evolução; Reiniciar também volta a t = 0.")

        def rule_changed(self, event=None):
            self.pause()
            self.draw_rule()
            if self.model is not None:
                self.status.set("Regra alterada. Clique em Iniciar para começar a nova evolução.")

        def draw_rule(self):
            c = self.rule_preview
            c.delete("all")
            rule = int(self.rule.get())
            for k, pattern in enumerate(range(7, -1, -1)):
                x = 12 + k * 29
                c.create_text(x, 7, text=f"{pattern:03b}", fill=self.MUTED,
                              font=("DejaVu Sans Mono", 8))
                bit = (rule >> pattern) & 1
                c.create_text(x, 23, text=str(bit), fill=self.colors["one"] if bit else self.MUTED,
                              font=("DejaVu Sans Mono", 9, "bold"))

        def read_input(self):
            if not self.initial.get().strip():
                raise ValueError("O texto cinza é apenas um exemplo. Digite sua configuração, como ;1 ou 001;100.")
            left, values = parse_initial(self.initial.get())
            return int(self.rule.get()), left, values

        def prepare(self, force=False):
            if self.exporting:
                return False
            try:
                rule, left, values = self.read_input()
            except ValueError as exc:
                self.status.set(str(exc))
                self.focus_entry()
                return False
            signature = (rule, left, tuple(values))
            if self.storage_failed and not force and signature == self.active_signature:
                self.status.set("O histórico foi interrompido por falta de recursos. Clique em Reiniciar para começar novamente.")
                return False
            if force or signature != self.active_signature or self.history is None:
                model = Automaton(rule, left, values)
                try:
                    history = History(model.row())
                except (OSError, sqlite3.Error) as exc:
                    messagebox.showerror("Não foi possível iniciar", str(exc), parent=self.root)
                    return False
                if self.history is not None:
                    self.history.close()
                self.model, self.history = model, history
                self.active_signature = signature
                self.active_initial = self.initial.get().strip()
                self.storage_failed = False
                self.view_x = -(self.canvas.winfo_width() / self.cell_size) / 2
                self.view_t = 0.0
                self.follow.set(True)
                self.credit = 0.0
                self.invalidate()
            return True

        def start(self):
            if self.exporting or not self.prepare():
                return
            self.running = True
            self.last_tick = time.monotonic()
            self.credit = 0.0
            self.start_button.configure(text="▶  Continuar", state="disabled")
            self.pause_button.configure(state="normal")
            self.set_status()

        def pause(self):
            self.running = False
            if self.history is not None:
                try:
                    self.history.flush()
                except (OSError, sqlite3.Error):
                    pass
            if not self.exporting:
                self.start_button.configure(state="normal", text="▶  Continuar" if self.model else "▶  Iniciar")
            self.pause_button.configure(state="disabled")
            if self.model is not None:
                self.set_status()

        def reset(self):
            self.pause()
            if self.prepare(force=True):
                self.set_status()

        def single_step(self):
            self.pause()
            if self.prepare():
                self.advance()
                self.set_status()

        def advance(self):
            try:
                if self.history.count % 500 == 0 and shutil.disk_usage(self.history.directory.name).free < 100 * 1024 ** 2:
                    raise OSError("Pouco espaço livre para continuar o histórico. Fotografe a evolução e reinicie.")
                self.history.append(self.model.step())
            except (OSError, sqlite3.Error, MemoryError) as exc:
                self.storage_failed = True
                self.pause()
                messagebox.showerror("Simulação pausada", f"Não foi possível calcular/guardar a próxima geração.\n{exc}",
                                     parent=self.root)
                return False
            if self.follow.get():
                self.view_t = max(0, self.history.count - self.canvas.winfo_height() / self.cell_size)
            self.invalidate()
            return True

        def set_status(self):
            if self.model is None:
                return
            state = "Em execução" if self.running else "Pausado"
            last = self.history.count - 1
            detail = " · zoom reduzido por amostragem" if self.cell_size < 1 else ""
            self.status.set(f"{state} · regra {self.active_signature[0]} · geração {last:,}"
                            f" · alvo: {self.speed.get():g} gerações/s{detail}".replace(",", "."))

        def tick(self):
            if self.closed:
                return
            now = time.monotonic()
            elapsed = min(0.25, now - self.last_tick)
            self.last_tick = now
            if self.running:
                self.credit = min(100, self.credit + elapsed * self.speed.get())
                deadline = now + 0.010
                while self.credit >= 1 and time.monotonic() < deadline:
                    self.credit -= 1
                    if not self.advance():
                        break
                self.set_status()
            if self.dirty and now - self.last_draw >= 1 / 24:
                self.draw()
                self.last_draw = time.monotonic()
            self.poll_export()
            if not self.closed:
                self.root.after(16, self.tick)

        def draw(self):
            self.dirty = False
            w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
            self.clamp_vertical()
            self.canvas.delete("all")
            self.canvas.configure(bg=self.colors["background"])
            if self.history is None:
                self.canvas.create_text(w / 2, h / 2 - 16, text="Uma regra. Infinitas possibilidades.",
                                        fill=self.TEXT, font=("DejaVu Sans", 18, "bold"))
                self.canvas.create_text(w / 2, h / 2 + 20,
                                        text="Digite a configuração inicial acima e clique em Iniciar.",
                                        fill=self.MUTED, font=("DejaVu Sans", 11))
            else:
                try:
                    raster = render_view(self.history, w, h, self.view_x, self.view_t,
                                         self.cell_size, self.colors, self.grid.get())
                    self.screen_image = ImageTk.PhotoImage(raster, master=self.root)
                    self.canvas.create_image(0, 0, anchor="nw", image=self.screen_image)
                except (MemoryError, sqlite3.Error, OSError) as exc:
                    self.pause()
                    self.status.set(f"Não foi possível desenhar este trecho: {exc}")
            self.draw_axes()
            self.update_scrollbars()
            self.zoom_label.configure(text=f"{self.cell_size:g} px/célula")

        @staticmethod
        def tick_step(target):
            power = 10 ** math.floor(math.log10(max(target, 1)))
            return next(v * power for v in (1, 2, 5, 10) if v * power >= target)

        def draw_axes(self):
            self.top_axis.delete("all")
            self.left_axis.delete("all")
            w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
            step = self.tick_step(75 / self.cell_size)
            index = math.ceil(self.view_x / step) * step
            while (index - self.view_x) * self.cell_size < w:
                x = (index + 0.5 - self.view_x) * self.cell_size
                self.top_axis.create_text(x, 11, text=str(index), fill=self.ACCENT if index == 0 else self.MUTED,
                                          font=("DejaVu Sans Mono", 9))
                index += step
            step = self.tick_step(45 / self.cell_size)
            t = math.ceil(self.view_t / step) * step
            while (t - self.view_t) * self.cell_size < h:
                if self.history is not None and t < self.history.count:
                    self.left_axis.create_text(49, (t + 0.5 - self.view_t) * self.cell_size,
                                               text=str(t), anchor="e", fill=self.MUTED,
                                               font=("DejaVu Sans Mono", 9))
                t += step

        def horizontal_extent(self):
            visible = self.canvas.winfo_width() / self.cell_size
            g = self.history.count - 1 if self.history else 0
            left = self.model.initial_left - g - 16 if self.model else -50
            right = self.model.initial_left + self.model.initial_width + g + 16 if self.model else 50
            # Inclui a região atualmente explorada: arrastar nunca bate em borda.
            return min(left, self.view_x - visible / 2), max(right, self.view_x + visible * 1.5)

        def update_scrollbars(self):
            n = self.history.count if self.history else 1
            visible = self.canvas.winfo_height() / self.cell_size
            extent = max(n, visible)
            self.vertical.set(self.view_t / extent, min(1, (self.view_t + visible) / extent))
            left, right = self.horizontal_extent()
            visible_x = self.canvas.winfo_width() / self.cell_size
            self.horizontal.set((self.view_x - left) / (right - left),
                                (self.view_x + visible_x - left) / (right - left))

        def clamp_vertical(self):
            n = self.history.count if self.history else 1
            self.view_t = max(0.0, min(self.view_t, max(0, n - self.canvas.winfo_height() / self.cell_size)))

        def scroll_vertical(self, action, value, units=None):
            visible = self.canvas.winfo_height() / self.cell_size
            self.follow.set(False)
            if action == "moveto":
                self.view_t = float(value) * max(self.history.count if self.history else 1, visible)
            else:
                self.view_t += int(value) * (visible * 0.85 if units == "pages" else 4 / self.cell_size)
            self.clamp_vertical()
            self.invalidate()

        def scroll_horizontal(self, action, value, units=None):
            visible = self.canvas.winfo_width() / self.cell_size
            if action == "moveto":
                left, right = self.horizontal_extent()
                self.view_x = left + float(value) * (right - left)
            else:
                self.view_x += int(value) * (visible * 0.85 if units == "pages" else 24 / self.cell_size)
            self.invalidate()

        def wheel(self, event):
            direction = 1 if getattr(event, "num", None) == 4 else -1 if getattr(event, "num", None) == 5 else (1 if event.delta > 0 else -1)
            if event.state & 0x0004:
                self.zoom(direction, (event.x, event.y))
            elif event.state & 0x0001:
                self.view_x -= direction * 70 / self.cell_size
                self.invalidate()
            else:
                self.follow.set(False)
                self.view_t -= direction * 70 / self.cell_size
                self.clamp_vertical()
                self.invalidate()
            return "break"

        def drag_begin(self, event):
            self.canvas.focus_set()
            self.follow.set(False)
            self.drag_start = (event.x, event.y, self.view_x, self.view_t)

        def drag_move(self, event):
            if self.drag_start:
                x, y, vx, vt = self.drag_start
                self.view_x = vx - (event.x - x) / self.cell_size
                self.view_t = vt - (event.y - y) / self.cell_size
                self.clamp_vertical()
                self.invalidate()

        def mouse_move(self, event):
            index = math.floor(self.view_x + event.x / self.cell_size)
            t = math.floor(self.view_t + event.y / self.cell_size)
            if self.history is not None and 0 <= t < self.history.count:
                value = self.history.get(t).value(index)
                self.coordinates.set(f"i = {index}   t = {t}   célula = {value}")
            else:
                self.coordinates.set(f"i = {index}   t = {t}")

        def set_zoom(self, size, anchor=None):
            x, y = anchor or (self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2)
            ix, it = self.view_x + x / self.cell_size, self.view_t + y / self.cell_size
            self.cell_size = max(1e-9, min(48, size))
            self.view_x, self.view_t = ix - x / self.cell_size, it - y / self.cell_size
            self.follow.set(False)
            self.clamp_vertical()
            self.invalidate()
            self.set_status()

        def zoom(self, direction, anchor=None):
            candidates = [z for z in self.ZOOMS if z > self.cell_size * 1.001] if direction > 0 else [z for z in self.ZOOMS if z < self.cell_size * 0.999]
            size = min(candidates) if direction > 0 and candidates else max(candidates) if candidates else self.cell_size * (2 if direction > 0 else 0.5)
            self.set_zoom(size, anchor)

        def fit(self):
            if self.model is None:
                return
            g = self.history.count - 1
            width = self.model.initial_width + 2 * g + 12
            self.cell_size = min(24, self.canvas.winfo_width() / width,
                                 self.canvas.winfo_height() / (self.history.count + 2))
            center = self.model.initial_left + self.model.initial_width / 2
            self.view_x = center - self.canvas.winfo_width() / self.cell_size / 2
            self.view_t = 0
            self.follow.set(False)
            self.invalidate()
            self.set_status()

        def origin(self):
            self.view_x = -self.canvas.winfo_width() / self.cell_size / 2
            self.view_t = 0
            self.follow.set(False)
            self.invalidate()

        def latest(self):
            self.follow.set(True)
            self.follow_changed()

        def follow_changed(self):
            if self.follow.get() and self.history is not None:
                self.view_t = max(0, self.history.count - self.canvas.winfo_height() / self.cell_size)
            self.invalidate()

        def choose_color(self, key):
            names = {"zero": "células 0", "one": "células 1", "background": "fundo da área de exposição", "grid": "grade"}
            value = colorchooser.askcolor(self.colors[key], title=f"Cor: {names[key]}", parent=self.root)[1]
            if value:
                self.colors[key] = value
                self.refresh_color_buttons()
                self.draw_rule()
                self.invalidate()

        def refresh_color_buttons(self):
            for key, button in self.color_buttons.items():
                color = self.colors[key]
                r, g, b = rgb(color)
                text = "#071018" if (0.2126 * r + 0.7152 * g + 0.0722 * b) > 145 else "#FFFFFF"
                button.configure(bg=color, fg=text, activebackground=color, activeforeground=text)

        def speed_dialog(self):
            window = tk.Toplevel(self.root)
            window.title("Velocidade da simulação")
            window.configure(bg=self.BG)
            window.resizable(False, False)
            window.transient(self.root)
            frame = ttk.Frame(window, padding=22)
            frame.pack(fill="both", expand=True)
            label = ttk.Label(frame, font=("DejaVu Sans", 14, "bold"))
            label.pack(anchor="w")

            def update(value=None):
                self.speed.set(round(float(self.speed.get())))
                label.configure(text=f"{self.speed.get():g} gerações por segundo")
                self.speed_button.configure(text=f"Velocidade: {self.speed.get():g}/s")
                self.set_status()

            ttk.Scale(frame, from_=1, to=240, variable=self.speed, command=update,
                      orient="horizontal", length=360).pack(pady=16)
            presets = ttk.Frame(frame)
            presets.pack()
            for rate in (1, 5, 15, 30, 60, 120, 240):
                self.button(presets, str(rate), lambda r=rate: (self.speed.set(r), update()), width=3).pack(side="left", padx=2)
            ttk.Label(frame, text="A velocidade efetiva depende do tamanho da evolução e do computador.",
                      style="Muted.TLabel", wraplength=390).pack(pady=16)
            self.button(frame, "Concluir", window.destroy, accent=True).pack(anchor="e")
            update()

        def photo_bounds(self, mode):
            if mode == "Evolução completa":
                g = self.history.count - 1
                return (self.model.initial_left - g - 4, 0,
                        self.model.initial_width + 2 * g + 8, self.history.count)
            x0, t0 = math.floor(self.view_x), max(0, math.floor(self.view_t))
            columns = max(1, math.ceil(self.view_x + self.canvas.winfo_width() / self.cell_size) - x0)
            rows = max(1, min(self.history.count, math.ceil(self.view_t + self.canvas.winfo_height() / self.cell_size)) - t0)
            return x0, t0, columns, rows

        def photo_dialog(self):
            if self.history is None:
                self.status.set("Inicie uma evolução antes de fotografar.")
                return
            if self.photo_window is not None and self.photo_window.winfo_exists():
                self.photo_window.lift()
                return
            self.pause()
            window = tk.Toplevel(self.root)
            self.photo_window = window
            window.title("Fotografar evolução · PNG sem perdas")
            window.configure(bg=self.BG)
            window.resizable(False, False)
            window.transient(self.root)
            window.grab_set()
            frame = ttk.Frame(window, padding=24)
            frame.pack()
            ttk.Label(frame, text="Fotografar evolução", font=("DejaVu Sans", 17, "bold")).pack(anchor="w")
            ttk.Label(frame, text="Imagem gerada a partir das células, com as cores escolhidas.",
                      style="Muted.TLabel").pack(anchor="w", pady=(4, 16))
            mode = tk.StringVar(value="Evolução completa")
            scale_choice = tk.StringVar(value="Automática · alta resolução")
            ttk.Label(frame, text="Área da fotografia").pack(anchor="w")
            mode_box = ttk.Combobox(frame, textvariable=mode, state="readonly", width=45,
                                   values=("Evolução completa", "Trecho visível"))
            mode_box.pack(fill="x", pady=(4, 12))
            ttk.Label(frame, text="Resolução").pack(anchor="w")
            scale_box = ttk.Combobox(frame, textvariable=scale_choice, state="readonly", width=45,
                                    values=("Automática · alta resolução", "1 px/célula", "2 px/célula",
                                            "4 px/célula", "8 px/célula", "16 px/célula", "32 px/célula", "64 px/célula"))
            scale_box.pack(fill="x", pady=(4, 12))
            info = tk.StringVar()
            ttk.Label(frame, textvariable=info, wraplength=480).pack(anchor="w", pady=8)
            ttk.Label(frame, text="O limite automático é estimado pela memória disponível. A exportação escreve "
                      "linha a linha e preserva cada célula. A grade aparece a partir de 4 px/célula.",
                      style="Muted.TLabel", wraplength=480).pack(anchor="w", pady=8)
            progress_var = tk.DoubleVar(value=0)
            ttk.Progressbar(frame, variable=progress_var, maximum=1, length=480).pack(fill="x", pady=10)
            actions = ttk.Frame(frame)
            actions.pack(fill="x")
            limit = photo_limits()
            chosen = {}

            def update(*args):
                bounds = self.photo_bounds(mode.get())
                maximum = max_photo_scale(bounds[2], bounds[3], limit)
                scale = maximum if scale_choice.get().startswith("Automática") else int(scale_choice.get().split()[0])
                chosen.update(bounds=bounds, scale=scale)
                if maximum < 1:
                    info.set("A evolução completa excede o limite estimado. Selecione Trecho visível e "
                             "aumente o zoom para fotografar uma parte com cada célula preservada.")
                    save.configure(state="disabled")
                elif scale > maximum:
                    info.set(f"Esta escala excede o limite estimado. Use Automática ou até {maximum} px/célula.")
                    save.configure(state="disabled")
                else:
                    w, h = bounds[2] * scale, bounds[3] * scale
                    info.set(f"{w:,} × {h:,} pixels · {w * h / 1_000_000:.2f} megapixels\n"
                             f"{scale} pixels por célula · índices {bounds[0]} a {bounds[0] + bounds[2] - 1}\n"
                             f"Gerações {bounds[1]} a {bounds[1] + bounds[3] - 1}".replace(",", "."))
                    save.configure(state="normal")

            def cancel_or_close():
                if self.exporting:
                    self.export_cancel.set()
                    info.set("Cancelando a exportação…")
                else:
                    window.destroy()
                    self.photo_window = None

            def save_photo():
                path = filedialog.asksaveasfilename(parent=window, title="Salvar fotografia",
                    defaultextension=".png", filetypes=[("Imagem PNG", "*.png")],
                    initialfile=f"wolfram_regra_{self.active_signature[0]:03d}_t{self.history.count - 1}_"
                                f"{datetime.now():%Y%m%d_%H%M%S}.png")
                if not path:
                    return
                try:
                    self.history.flush()
                except (OSError, sqlite3.Error) as exc:
                    messagebox.showerror("Falha ao preparar fotografia", str(exc), parent=window)
                    return
                self.exporting = True
                self.export_cancel.clear()
                save.configure(state="disabled")
                mode_box.configure(state="disabled")
                scale_box.configure(state="disabled")
                for widget in (self.start_button, self.reset_button, self.step_button):
                    widget.configure(state="disabled")
                self.entry.configure(state="disabled")
                self.rule_box.configure(state="disabled")
                self.export_ui = (window, progress_var, info, save, mode_box, scale_box, path, update)
                data = dict(colors=dict(self.colors), rule=self.active_signature[0], initial=self.active_initial)
                bounds, scale = chosen["bounds"], chosen["scale"]
                history_path = self.history.path
                show_grid = self.grid.get()

                def worker():
                    try:
                        export_png(history_path, path, bounds, scale, dict(data["colors"]), show_grid,
                                   {"Rule": data["rule"], "Initial": data["initial"]},
                                   lambda p: self.export_queue.put(("progress", p)), self.export_cancel)
                        self.export_queue.put(("done", path))
                    except ExportCancelled:
                        self.export_queue.put(("cancel", None))
                    except Exception as exc:
                        self.export_queue.put(("error", str(exc)))

                threading.Thread(target=worker, name="wolfram-png", daemon=True).start()

            close_button = self.button(actions, "Cancelar / fechar", cancel_or_close)
            close_button.pack(side="left")
            save = self.button(actions, "Salvar PNG", save_photo, accent=True)
            save.pack(side="right")
            mode.trace_add("write", update)
            scale_choice.trace_add("write", update)
            window.protocol("WM_DELETE_WINDOW", cancel_or_close)
            update()

        def poll_export(self):
            while True:
                try:
                    kind, value = self.export_queue.get_nowait()
                except queue.Empty:
                    break
                window, progress, info, save, mode_box, scale_box, path, update = self.export_ui
                if kind == "progress":
                    progress.set(value)
                    info.set(f"Exportando… {value:.0%}")
                    continue
                self.exporting = False
                self.entry.configure(state="normal")
                self.rule_box.configure(state="readonly")
                for widget in (self.start_button, self.reset_button, self.step_button):
                    widget.configure(state="normal")
                mode_box.configure(state="readonly")
                scale_box.configure(state="readonly")
                update()
                if self.closing:
                    self.finish_close()
                    return
                if kind == "done":
                    progress.set(1)
                    info.set("Fotografia salva.\n" + value)
                    self.status.set("PNG salvo: " + value)
                elif kind == "cancel":
                    progress.set(0)
                    info.set("Exportação cancelada; nenhum arquivo parcial foi mantido.")
                else:
                    info.set("Não foi possível salvar: " + value)

        def space_key(self, event):
            widget = self.root.focus_get()
            if isinstance(widget, (tk.Entry, ttk.Entry, ttk.Combobox)) or self.photo_window is not None and self.photo_window.winfo_exists():
                return
            self.pause() if self.running else self.start()
            return "break"

        def help(self):
            messagebox.showinfo("Como usar", "CONFIGURAÇÃO\n"
                "Use até 10 zeros/uns de cada lado de ;.\n"
                "001;100 → índices −3, −2, −1 ; 0, 1, 2.\n"
                ";1 → uma única célula 1 no índice zero.\n"
                "Posições não escritas começam em 0.\n"
                "O exemplo cinza é uma guia; é necessário digitar.\n\n"
                "EVOLUÇÃO\n"
                "Iniciar também continua uma simulação pausada.\n"
                "Alterar regra/configuração inicia um novo histórico ao clicar em Iniciar.\n"
                "Reiniciar volta à geração zero. +1 avança um passo.\n"
                "Cada linha é uma geração; o tempo cresce para baixo.\n\n"
                "NAVEGAÇÃO\n"
                "Roda: tempo. Shift + roda: esquerda/direita.\n"
                "Ctrl + roda: zoom. Arraste a área para mover.\n"
                "Enquadrar mostra todo o cone de evolução calculado.\n"
                "Acompanhar evolução mantém a última geração visível.\n"
                "Espaço: iniciar/pausar. Esc: pausar.\n\n"
                "CORES E FOTOGRAFIA\n"
                "0 e 1 alteram as cores dos estados; Fundo altera a área vazia.\n"
                "Grade escolhe a cor da grade fina de 1 pixel.\n"
                "No zoom muito reduzido, a grade desaparece e a prévia usa amostragem.\n"
                "O PNG preserva todas as células do recorte, independentemente do zoom.\n\n"
                "RECURSOS\n"
                "Não há teto programado de gerações nem bordas da rede.\n"
                "Tempo, memória e disco disponíveis são limites físicos.\n"
                "O histórico temporário é apagado ao reiniciar ou fechar normalmente.\n"
                "Fotografe antes de fechar se quiser guardar a evolução.", parent=self.root)

        def close(self):
            self.pause()
            if self.exporting:
                self.closing = True
                self.export_cancel.set()
                self.status.set("Cancelando a exportação e fechando…")
            else:
                self.finish_close()

        def finish_close(self):
            self.closed = True
            if self.history is not None:
                self.history.close()
            self.root.destroy()

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise SystemExit("Não foi possível abrir a janela. Execute este programa no ambiente gráfico do seu computador.\n"
                         + str(exc)) from exc
    app = Application(root)
    # Facilita a inspeção automatizada da aplicação sem depender de coordenadas.
    root.wolfram_app = app
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--exportar", metavar="ARQUIVO.png", help="Gera um PNG sem abrir a interface.")
    parser.add_argument("--regra", type=int, default=30)
    parser.add_argument("--inicial", default=";1")
    parser.add_argument("--geracoes", type=int, default=100, help="Quantidade de passos após t=0.")
    parser.add_argument("--escala", type=int, default=4, help="Pixels por célula no PNG.")
    parser.add_argument("--sem-grade", action="store_true")
    args = parser.parse_args()
    if args.exportar:
        if args.geracoes < 0 or args.escala < 1:
            parser.error("Use gerações ≥ 0 e escala ≥ 1.")
        try:
            left, values = parse_initial(args.inicial)
            model = Automaton(args.regra, left, values)
        except ValueError as exc:
            parser.error(str(exc))
        bounds = (left - args.geracoes - 4, 0, len(values) + 2 * args.geracoes + 8, args.geracoes + 1)
        if args.escala > max_photo_scale(bounds[2], bounds[3]):
            parser.error("A imagem excede o limite estimado. Reduza --escala ou --geracoes.")
        history = History(model.row())
        try:
            for _ in range(args.geracoes):
                history.append(model.step())
            history.flush()
            export_png(history.path, args.exportar, bounds, args.escala, COLORS, not args.sem_grade,
                       {"Rule": args.regra, "Initial": args.inicial})
            print(f"PNG salvo: {Path(args.exportar).resolve()}")
        finally:
            history.close()
    else:
        launch()


if __name__ == "__main__":
    main()
