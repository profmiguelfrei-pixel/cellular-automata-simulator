import pygame
import sys
import json
import os

# --- Inicialização ---
pygame.init()
WIDTH, HEIGHT = 1000, 700
UI_HEIGHT = 90
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("Jogo da Vida 2D - Matriz Infinita")
clock = pygame.time.Clock()

# --- Arquivo de Saves ---
SAVE_FILE = "matrix_2d_saves.json"

def load_save_data():
    if os.path.exists(SAVE_FILE):
        with open(SAVE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_data(name, active_cells):
    data = load_save_data()
    data[name] = list(active_cells)
    with open(SAVE_FILE, "w") as f:
        json.dump(data, f, indent=4)

# --- Paleta de Cores ---
BG_COLOR = (20, 22, 24)
GRID_COLOR = (35, 40, 45)
CELL_COLOR = (0, 255, 0)
UI_BG = (15, 18, 20)
WHITE = (255, 255, 255)
GRAY = (120, 120, 120)
BUTTON_COLOR = (50, 60, 70)
OVERLAY_COLOR = (0, 0, 0, 200)

# --- Configurações do Mundo Infinito ---
active_cells = set()
camera_x, camera_y = 0, 0
cell_size = 20

# --- Lógica 2D ---
def compute_next_gen(cells):
    neighbor_counts = {}
    for cx, cy in cells:
        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:
                if dx == 0 and dy == 0:
                    continue
                neighbor = (cx + dx, cy + dy)
                neighbor_counts[neighbor] = neighbor_counts.get(neighbor, 0) + 1

    new_cells = set()
    for cell, count in neighbor_counts.items():
        if count == 3 or (count == 2 and cell in cells):
            new_cells.add(cell)
    return new_cells

def get_grid_pos(mouse_pos):
    mx, my = mouse_pos
    gx = (mx - camera_x) // cell_size
    gy = (my - camera_y) // cell_size
    return (gx, gy)

# --- Estados e Controles ---
app_state = "PLAYING"
input_text = ""
saved_configs = {}

font = pygame.font.SysFont("Consolas", 14, bold=True)
title_font = pygame.font.SysFont("Consolas", 24, bold=True)

playing = False
fps = 10          # Velocidade inicial padrão
max_fps = 60      # Limite máximo focado na visualização fluida
time_accumulator = 0.0

draw_mode = None 
is_panning = False
dragging_slider = False

running = True
while running:
    dt = clock.tick(60) / 1000.0
    
    ui_rect = pygame.Rect(0, HEIGHT - UI_HEIGHT, WIDTH, UI_HEIGHT)
    
    btn_play = pygame.Rect(20, HEIGHT - 80, 80, 30)
    btn_reset = pygame.Rect(110, HEIGHT - 80, 80, 30)
    btn_save = pygame.Rect(200, HEIGHT - 80, 80, 30)
    btn_load = pygame.Rect(290, HEIGHT - 80, 100, 30)
    
    btn_zoom_in = pygame.Rect(20, HEIGHT - 40, 40, 30)
    btn_zoom_out = pygame.Rect(70, HEIGHT - 40, 40, 30)
    slider_rect = pygame.Rect(140, HEIGHT - 25, 200, 10)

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
                        active_cells = set(tuple(cell) for cell in saved_configs[nome])
                        playing = False
                        app_state = "PLAYING"
                        
                        if active_cells:
                            avg_x = sum(c[0] for c in active_cells) / len(active_cells)
                            avg_y = sum(c[1] for c in active_cells) / len(active_cells)
                            camera_x = WIDTH // 2 - avg_x * cell_size
                            camera_y = (HEIGHT - UI_HEIGHT) // 2 - avg_y * cell_size
                        break

        elif app_state == "PLAYING":
            if event.type == pygame.MOUSEBUTTONDOWN:
                if ui_rect.collidepoint(event.pos):
                    if btn_play.collidepoint(event.pos): playing = not playing
                    elif btn_reset.collidepoint(event.pos):
                        active_cells.clear()
                        playing = False
                    elif btn_save.collidepoint(event.pos):
                        app_state = "SAVING"
                        input_text = ""
                        playing = False
                    elif btn_load.collidepoint(event.pos):
                        app_state = "LOADING"
                        saved_configs = load_save_data()
                        playing = False
                    elif btn_zoom_in.collidepoint(event.pos): cell_size = min(100, cell_size + 2)
                    elif btn_zoom_out.collidepoint(event.pos): cell_size = max(4, cell_size - 2)
                    elif slider_rect.inflate(0, 30).collidepoint(event.pos): dragging_slider = True
                else:
                    grid_pos = get_grid_pos(event.pos)
                    if event.button == 1: 
                        if grid_pos in active_cells:
                            active_cells.discard(grid_pos) 
                            draw_mode = "ERASE"             
                        else:
                            active_cells.add(grid_pos)     
                            draw_mode = "DRAW"              
                    elif event.button == 3: 
                        active_cells.discard(grid_pos)
                        draw_mode = "ERASE"
                    elif event.button == 2: 
                        is_panning = True
                        
            elif event.type == pygame.MOUSEBUTTONUP:
                draw_mode = None
                is_panning = False
                dragging_slider = False
                
            elif event.type == pygame.MOUSEMOTION:
                if is_panning:
                    camera_x += event.rel[0]
                    camera_y += event.rel[1]
                elif draw_mode == "DRAW" and not ui_rect.collidepoint(event.pos):
                    active_cells.add(get_grid_pos(event.pos))
                elif draw_mode == "ERASE" and not ui_rect.collidepoint(event.pos):
                    active_cells.discard(get_grid_pos(event.pos))
                    
                # Novo controle do Slider (Linear de 1 a 60)
                if dragging_slider:
                    rel_x = max(0, min(event.pos[0] - slider_rect.x, slider_rect.width))
                    fps = 1 + int((rel_x / slider_rect.width) * (max_fps - 1))
                    
            elif event.type == pygame.MOUSEWHEEL:
                old_cell_size = cell_size
                cell_size = max(4, min(100, cell_size + event.y * 2))
                if not ui_rect.collidepoint(pygame.mouse.get_pos()):
                    mx, my = pygame.mouse.get_pos()
                    ratio = cell_size / old_cell_size
                    camera_x = mx - (mx - camera_x) * ratio
                    camera_y = my - (my - camera_y) * ratio

    # --- PROCESSAMENTO (Correção do Tempo) ---
    if playing and app_state == "PLAYING":
        time_per_gen = 1.0 / fps
        time_accumulator += dt
        
        # Limita o acumulador para no máximo 3 frames acumulados
        # Impede a espiral da morte se você arrastar a janela, mas permite rodar a 1 TPS sem travar
        if time_accumulator > time_per_gen * 3:
            time_accumulator = time_per_gen * 3
            
        while time_accumulator >= time_per_gen:
            active_cells = compute_next_gen(active_cells)
            time_accumulator -= time_per_gen

    # --- RENDERIZAÇÃO ---
    screen.fill(BG_COLOR)
    
    start_x = camera_x % cell_size
    start_y = camera_y % cell_size
    for x in range(int(start_x), WIDTH, cell_size):
        pygame.draw.line(screen, GRID_COLOR, (x, 0), (x, HEIGHT - UI_HEIGHT))
    for y in range(int(start_y), HEIGHT - UI_HEIGHT, cell_size):
        pygame.draw.line(screen, GRID_COLOR, (0, y), (WIDTH, y))

    for cx, cy in active_cells:
        px = cx * cell_size + camera_x
        py = cy * cell_size + camera_y
        if -cell_size <= px <= WIDTH and -cell_size <= py <= HEIGHT - UI_HEIGHT:
            pygame.draw.rect(screen, CELL_COLOR, (px, py, cell_size - 1, cell_size - 1))

    # --- INTERFACE INFERIOR ---
    pygame.draw.rect(screen, UI_BG, ui_rect)
    pygame.draw.line(screen, CELL_COLOR, (0, HEIGHT - UI_HEIGHT), (WIDTH, HEIGHT - UI_HEIGHT), 2)

    def draw_button(rect, text, color):
        pygame.draw.rect(screen, color, rect, border_radius=5)
        pygame.draw.rect(screen, GRAY, rect, 1, border_radius=5)
        surf = font.render(text, True, WHITE)
        screen.blit(surf, surf.get_rect(center=rect.center))

    draw_button(btn_play, "PAUSAR" if playing else "INICIAR", (180, 50, 50) if playing else (50, 180, 50))
    draw_button(btn_reset, "LIMPAR", BUTTON_COLOR)
    draw_button(btn_save, "SALVAR", (200, 150, 50))
    draw_button(btn_load, "CARREGAR", (50, 150, 200))
    
    draw_button(btn_zoom_in, "Z+", BUTTON_COLOR)
    draw_button(btn_zoom_out, "Z-", BUTTON_COLOR)

    # Novo desenho do Slider (Linear)
    pygame.draw.rect(screen, GRAY, slider_rect, border_radius=5)
    knob_x = slider_rect.x + int(((fps - 1) / (max_fps - 1)) * slider_rect.width)
    pygame.draw.circle(screen, WHITE, (knob_x, slider_rect.centery), 8)
    speed_text = font.render(f"Velocidade: {fps} TPS", True, WHITE)
    screen.blit(speed_text, (slider_rect.x, slider_rect.y - 20))

    hud_top = font.render("Clique Esquerdo = Inverter Estado / Desenhar | Botão do Meio = Arrastar Câmera", True, CELL_COLOR)
    screen.blit(hud_top, (10, 10))
    hud_pop = font.render(f"População Vivas: {len(active_cells)}", True, GRAY)
    screen.blit(hud_pop, (10, 30))

    # --- OVERLAYS ---
    if app_state in ["SAVING", "LOADING"]:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill(OVERLAY_COLOR)
        screen.blit(overlay, (0, 0))

        if app_state == "SAVING":
            box = pygame.Rect(WIDTH//2 - 200, HEIGHT//2 - 60, 400, 120)
            pygame.draw.rect(screen, UI_BG, box, border_radius=10)
            pygame.draw.rect(screen, CELL_COLOR, box, 2, border_radius=10)
            
            lbl = title_font.render("NOME DA ESTRUTURA:", True, WHITE)
            screen.blit(lbl, (box.x + 20, box.y + 20))
            
            txt_box = pygame.Rect(box.x + 20, box.y + 60, 360, 40)
            pygame.draw.rect(screen, (30, 30, 30), txt_box)
            pygame.draw.rect(screen, GRAY, txt_box, 1)
            
            txt_surf = font.render(input_text + "_", True, CELL_COLOR)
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
                for i, (nome, coords) in enumerate(saved_configs.items()):
                    rect = pygame.Rect(WIDTH//2 - 150, menu_start_y + i * 45, 300, 35)
                    pygame.draw.rect(screen, BUTTON_COLOR, rect, border_radius=5)
                    pygame.draw.rect(screen, CELL_COLOR, rect, 1, border_radius=5)
                    
                    texto = font.render(f"{nome} ({len(coords)} células)", True, WHITE)
                    screen.blit(texto, (rect.x + 10, rect.y + 10))

    pygame.display.flip()

pygame.quit()
sys.exit()
