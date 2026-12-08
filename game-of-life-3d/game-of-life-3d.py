import pygame
import numpy as np
import sys
import json
import os

# --- Inicialização ---
pygame.init()
WIDTH, HEIGHT = 1000, 700
UI_HEIGHT = 90
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("Jogo da Vida 3D - Espaço Infinito")
clock = pygame.time.Clock()

# --- Arquivo de Saves ---
SAVE_FILE = "matrix_3d_infinite_saves.json"

def load_save_data():
    if os.path.exists(SAVE_FILE):
        with open(SAVE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_data(name, active_cells):
    data = load_save_data()
    # Salva as células ativas convertendo as tuplas em listas simples para o JSON
    data[name] = {
        "cells": [list(cell) for cell in active_cells]
    }
    with open(SAVE_FILE, "w") as f:
        json.dump(data, f, indent=4)

# --- Paleta de Cores ---
BG_COLOR = (35, 38, 40)
MATRIX_GREEN = (0, 255, 0)
CYAN = (0, 255, 255)
UI_BG = (20, 22, 25)
WHITE = (255, 255, 255)
GRAY = (120, 120, 120)
BUTTON_COLOR = (60, 70, 80)
OVERLAY_COLOR = (0, 0, 0, 200)

FACE_COLORS = [
    (60, 180, 75), (40, 140, 55), (50, 160, 65),
    (50, 160, 65), (30, 120, 45), (70, 200, 85)
]

# --- Configurações 3D ---
cell_spacing = 40
angle_x, angle_y = 0.5, -0.6
zoom = 1.0
FOV = 600

base_vertices = np.array([
    [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
    [-1, -1, 1],  [1, -1, 1],  [1, 1, 1],  [-1, 1, 1]
]) * (cell_spacing * 0.45)

cube_faces = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (4, 5, 1, 0), (3, 2, 6, 7)]
box_edges = [(0,1), (1,2), (2,3), (3,0), (4,5), (5,6), (6,7), (7,4), (0,4), (1,5), (2,6), (3,7)]

# --- Configurações do Mundo Infinito ---
active_cells = set()  # Armazena tuplas (x, y, z)
cursor_pos = [0, 0, 0]

# --- Lógica 3D Infinita ---
def compute_next_gen_3d(cells):
    neighbor_counts = {}
    # Mapeia vizinhos em 3D (26 direções por célula viva)
    for cx, cy, cz in cells:
        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:
                for dz in [-1, 0, 1]:
                    if dx == 0 and dy == 0 and dz == 0:
                        continue
                    neighbor = (cx + dx, cy + dy, cz + dz)
                    neighbor_counts[neighbor] = neighbor_counts.get(neighbor, 0) + 1

    new_cells = set()
    # Regra Conway 3D clássica (B4/S45): Nasce com 4, sobrevive com 4 ou 5
    for cell, count in neighbor_counts.items():
        if count == 4 or (count == 5 and cell in cells):
            new_cells.add(cell)
    return new_cells

def get_rotation_matrix(ax, ay):
    cx, sx, cy, sy = np.cos(ax), np.sin(ax), np.cos(ay), np.sin(ay)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    return Ry @ Rx

# --- Estados do Sistema ---
app_state = "PLAYING"
input_text = ""
saved_configs = {}

font = pygame.font.SysFont("Consolas", 14, bold=True)
title_font = pygame.font.SysFont("Consolas", 24, bold=True)
playing = False
fps = 5
max_fps = 30
dragging_slider = False
is_rotating = False

running = True
while running:
    dt = clock.tick(60) / 1000.0
    
    ui_rect = pygame.Rect(0, HEIGHT - UI_HEIGHT, WIDTH, UI_HEIGHT)
    
    btn_play = pygame.Rect(20, HEIGHT - 80, 80, 30)
    btn_reset = pygame.Rect(110, HEIGHT - 80, 80, 30)
    btn_random = pygame.Rect(200, HEIGHT - 80, 90, 30)
    btn_save = pygame.Rect(310, HEIGHT - 80, 80, 30)
    btn_load = pygame.Rect(400, HEIGHT - 80, 100, 30)
    
    btn_center = pygame.Rect(20, HEIGHT - 40, 110, 30) # Repurposto para resetar posição
    btn_zoom_in = pygame.Rect(140, HEIGHT - 40, 40, 30)
    btn_zoom_out = pygame.Rect(190, HEIGHT - 40, 40, 30)
    slider_rect = pygame.Rect(250, HEIGHT - 25, 150, 10)

    # --- EVENTOS ---
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.VIDEORESIZE:
            WIDTH, HEIGHT = event.w, event.h
            screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)

        elif app_state == "SAVING":
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN and input_text.strip() != "":
                    save_data(input_text, active_cells)
                    app_state = "PLAYING"
                elif event.key == pygame.K_ESCAPE:
                    app_state = "PLAYING"
                elif event.key == pygame.K_BACKSPACE:
                    input_text = input_text[:-1]
                else:
                    if len(input_text) < 20:
                        input_text += event.unicode

        elif app_state == "LOADING":
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                app_state = "PLAYING"
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                menu_start_y = 150
                for i, nome in enumerate(saved_configs.keys()):
                    rect = pygame.Rect(WIDTH//2 - 150, menu_start_y + i * 45, 300, 35)
                    if rect.collidepoint(event.pos):
                        data = saved_configs[nome]
                        active_cells = set(tuple(cell) for cell in data["cells"])
                        
                        # Transporta o cursor para a primeira célula do padrão carregado
                        if active_cells:
                            cursor_pos = list(list(active_cells)[0])
                        else:
                            cursor_pos = [0, 0, 0]
                            
                        playing = False
                        app_state = "PLAYING"
                        break

        elif app_state == "PLAYING":
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_a: cursor_pos[0] -= 1
                elif event.key == pygame.K_d: cursor_pos[0] += 1
                elif event.key == pygame.K_w: cursor_pos[1] -= 1
                elif event.key == pygame.K_s: cursor_pos[1] += 1
                elif event.key == pygame.K_q: cursor_pos[2] -= 1
                elif event.key == pygame.K_e: cursor_pos[2] += 1
                elif event.key == pygame.K_SPACE:
                    tuple_pos = tuple(cursor_pos)
                    if tuple_pos in active_cells:
                        active_cells.remove(tuple_pos)
                    else:
                        active_cells.add(tuple_pos)
                        
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if ui_rect.collidepoint(event.pos):
                    if btn_play.collidepoint(event.pos): playing = not playing
                    elif btn_reset.collidepoint(event.pos):
                        active_cells.clear()
                        playing = False
                    elif btn_random.collidepoint(event.pos):
                        # Gera um cluster aleatório concentrado ao redor do cursor atual
                        cx, cy, cz = cursor_pos
                        for x in range(cx - 5, cx + 6):
                            for y in range(cy - 5, cy + 6):
                                for z in range(cz - 5, cz + 6):
                                    if np.random.rand() < 0.2:
                                        active_cells.add((x, y, z))
                    elif btn_center.collidepoint(event.pos):
                        cursor_pos = [0, 0, 0] # Volta para a origem do universo
                    elif btn_save.collidepoint(event.pos):
                        app_state = "SAVING"
                        input_text = ""
                        playing = False
                    elif btn_load.collidepoint(event.pos):
                        app_state = "LOADING"
                        saved_configs = load_save_data()
                        playing = False
                    elif btn_zoom_in.collidepoint(event.pos): zoom *= 1.2
                    elif btn_zoom_out.collidepoint(event.pos): zoom /= 1.2
                    elif slider_rect.inflate(0, 30).collidepoint(event.pos): dragging_slider = True
                else:
                    if event.button == 1: is_rotating = True
                        
            elif event.type == pygame.MOUSEBUTTONUP:
                is_rotating = False
                dragging_slider = False
                
            elif event.type == pygame.MOUSEMOTION:
                if is_rotating:
                    angle_y -= event.rel[0] * 0.005
                    angle_x -= event.rel[1] * 0.005
                if dragging_slider:
                    rel_x = max(0, min(event.pos[0] - slider_rect.x, slider_rect.width))
                    fps = 1 + int((rel_x / slider_rect.width) * (max_fps - 1))
                    
            elif event.type == pygame.MOUSEWHEEL:
                zoom *= 1.1 if event.y > 0 else 0.9

    zoom = max(0.2, min(zoom, 5.0))

    if playing and app_state == "PLAYING":
        if not hasattr(compute_next_gen_3d, 'timer'): compute_next_gen_3d.timer = 0
        compute_next_gen_3d.timer += dt
        if compute_next_gen_3d.timer >= 1.0 / fps:
            active_cells = compute_next_gen_3d(active_cells)
            compute_next_gen_3d.timer = 0

    # --- RENDERIZAÇÃO 3D (Câmera Focada no Cursor) ---
    screen.fill(BG_COLOR)
    rot_matrix = get_rotation_matrix(angle_x, angle_y)
    camera_distance = 1000 / zoom
    
    # O centro dinâmico do mundo passa a ser o próprio cursor!
    camera_target = np.array(cursor_pos, dtype=float)

    # Marcador Vermelho Estiloso no Ponto Zero Absoluto (0,0,0) do universo
    origin_world = (np.array([0, 0, 0]) - camera_target) * cell_spacing
    rot_origin = origin_world @ rot_matrix.T
    if rot_origin[2] + camera_distance > 10:
        z_adj = rot_origin[2] + camera_distance
        f = FOV / z_adj
        ox = rot_origin[0] * f + WIDTH/2
        oy = rot_origin[1] * f + (HEIGHT - UI_HEIGHT)/2
        pygame.draw.circle(screen, (230, 80, 80), (int(ox), int(oy)), 5)

    # --- Renderizar Células ---
    if len(active_cells) > 0:
        cells_array = np.array(list(active_cells))
        world_coords = (cells_array - camera_target) * cell_spacing
        rotated_centers = world_coords @ rot_matrix.T
        
        # Algoritmo do Pintor (Ordem de profundidade Z de trás para frente)
        sort_indices = np.argsort(rotated_centers[:, 2])[::-1]
        
        for idx in sort_indices:
            center = rotated_centers[idx]
            if center[2] + camera_distance < 10: continue
            
            cell_verts = (base_vertices @ rot_matrix.T) + center
            proj_verts = []
            for vx, vy, vz in cell_verts:
                z_adj = vz + camera_distance
                f = FOV / z_adj
                proj_verts.append((vx * f + WIDTH/2, vy * f + (HEIGHT - UI_HEIGHT)/2))
                
            proj_verts = np.array(proj_verts)
            
            for face_idx, face in enumerate(cube_faces):
                pts = proj_verts[list(face)]
                vec1, vec2 = pts[1] - pts[0], pts[2] - pts[0]
                cross = vec1[0]*vec2[1] - vec1[1]*vec2[0]
                
                if cross > 0: # Backface Culling
                    pygame.draw.polygon(screen, FACE_COLORS[face_idx], pts)
                    pygame.draw.polygon(screen, (20, 50, 20), pts, 1)

    # --- Renderizar Caixa do Cursor (Sempre Centralizado) ---
    rot_cursor_center = np.array([0.0, 0.0, 0.0]) # Como a câmera foca nele, a posição relativa é zero
    cursor_verts = (base_vertices * 1.1 @ rot_matrix.T) + rot_cursor_center
    proj_cursor = []
    for vx, vy, vz in cursor_verts:
        z_adj = vz + camera_distance
        f = FOV / z_adj
        proj_cursor.append((vx * f + WIDTH/2, vy * f + (HEIGHT - UI_HEIGHT)/2))
    for edge in box_edges:
        pygame.draw.line(screen, CYAN, proj_cursor[edge[0]], proj_cursor[edge[1]], 2)

    # --- INTERFACE INFERIOR ---
    pygame.draw.rect(screen, UI_BG, ui_rect)
    pygame.draw.line(screen, MATRIX_GREEN, (0, HEIGHT - UI_HEIGHT), (WIDTH, HEIGHT - UI_HEIGHT), 2)

    def draw_button(rect, text, color):
        pygame.draw.rect(screen, color, rect, border_radius=5)
        pygame.draw.rect(screen, GRAY, rect, 1, border_radius=5)
        surf = font.render(text, True, WHITE)
        screen.blit(surf, surf.get_rect(center=rect.center))

    draw_button(btn_play, "PAUSAR" if playing else "INICIAR", (180, 50, 50) if playing else (50, 180, 50))
    draw_button(btn_reset, "LIMPAR", BUTTON_COLOR)
    draw_button(btn_random, "SORTEAR", BUTTON_COLOR)
    draw_button(btn_save, "SALVAR", (200, 150, 50))
    draw_button(btn_load, "CARREGAR", (50, 150, 200))
    
    draw_button(btn_center, "IR P/ ORIGEM", BUTTON_COLOR)
    draw_button(btn_zoom_in, "Z+", BUTTON_COLOR)
    draw_button(btn_zoom_out, "Z-", BUTTON_COLOR)

    pygame.draw.rect(screen, GRAY, slider_rect, border_radius=5)
    knob_x = slider_rect.x + int(((fps - 1) / (max_fps - 1)) * slider_rect.width)
    pygame.draw.circle(screen, WHITE, (knob_x, slider_rect.centery), 8)
    speed_text = font.render(f"Velocidade: {fps} TPS", True, WHITE)
    screen.blit(speed_text, (slider_rect.x, slider_rect.y - 20))

    hud_top = font.render(f"Posição Cursor: X={cursor_pos[0]} Y={cursor_pos[1]} Z={cursor_pos[2]} | Ponto Vermelho = Origem (0,0,0)", True, CYAN)
    screen.blit(hud_top, (10, 10))
    hud_pop = font.render(f"População Ativa: {len(active_cells)}", True, GRAY)
    screen.blit(hud_pop, (10, 30))

    # --- OVERLAYS ---
    if app_state in ["SAVING", "LOADING"]:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill(OVERLAY_COLOR)
        screen.blit(overlay, (0, 0))

        if app_state == "SAVING":
            box = pygame.Rect(WIDTH//2 - 200, HEIGHT//2 - 60, 400, 120)
            pygame.draw.rect(screen, UI_BG, box, border_radius=10)
            pygame.draw.rect(screen, MATRIX_GREEN, box, 2, border_radius=10)
            
            lbl = title_font.render("NOME DA ESTRUTURA:", True, WHITE)
            screen.blit(lbl, (box.x + 20, box.y + 20))
            
            txt_box = pygame.Rect(box.x + 20, box.y + 60, 360, 40)
            pygame.draw.rect(screen, (30, 30, 30), txt_box)
            pygame.draw.rect(screen, GRAY, txt_box, 1)
            
            txt_surf = font.render(input_text + "_", True, CYAN)
            screen.blit(txt_surf, (txt_box.x + 10, txt_box.y + 12))
            
            hint = font.render("Aperte ENTER para salvar ou ESC para cancelar.", True, GRAY)
            screen.blit(hint, (WIDTH//2 - hint.get_width()//2, box.y + 130))

        elif app_state == "LOADING":
            lbl = title_font.render("SELECIONE UMA ESTRUTURA PARA CARREGAR", True, WHITE)
            screen.blit(lbl, (WIDTH//2 - lbl.get_width()//2, 80))
            
            hint = font.render("Aperte ESC para cancelar.", True, GRAY)
            screen.blit(hint, (WIDTH//2 - hint.get_width()//2, 115))

            menu_start_y = 150
            if len(saved_configs) == 0:
                empty_lbl = font.render("Nenhum salvamento encontrado.", True, GRAY)
                screen.blit(empty_lbl, (WIDTH//2 - empty_lbl.get_width()//2, menu_start_y))
            else:
                for i, (nome, data) in enumerate(saved_configs.items()):
                    rect = pygame.Rect(WIDTH//2 - 150, menu_start_y + i * 45, 300, 35)
                    pygame.draw.rect(screen, BUTTON_COLOR, rect, border_radius=5)
                    pygame.draw.rect(screen, CYAN, rect, 1, border_radius=5)
                    
                    texto = font.render(f"{nome} ({len(data['cells'])} células)", True, WHITE)
                    screen.blit(texto, (rect.x + 10, rect.y + 10))

    pygame.display.flip()

pygame.quit()
sys.exit()
