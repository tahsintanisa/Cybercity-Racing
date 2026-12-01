"""
CYBERCITY RACING - powered by Tan
Requires: pip install pygame

Controls
  LEFT / RIGHT or A / D : change lane
  SPACE                 : turbo boost
  DOWN or S             : brake
  R                     : restart after crash
  ESC                   : quit
"""
import math
import os
import random
import sys

import pygame

pygame.init()

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------
W, H = 960, 640
CX = W // 2
HORIZON = 235
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("CyberCity Racing - powered by Tan")
clock = pygame.time.Clock()

font = pygame.font.SysFont("Arial", 24, bold=True)
small = pygame.font.SysFont("Arial", 18, bold=True)
big = pygame.font.SysFont("Arial", 64, bold=True)

# Try to find a font that can draw Chinese characters (optional)
CJK_FONT = None
for name in ("notosanscjksc", "notosanscjk", "microsoftyahei", "simhei",
             "simsun", "wenquanyimicrohei", "pingfangsc", "droidsansfallback",
             "arplukaimingcn", "notoserifcjksc"):
    path = pygame.font.match_font(name)
    if path:
        try:
            CJK_FONT = pygame.font.Font(path, 64)
            break
        except Exception:
            CJK_FONT = None

SIGN_TEXTS = ["龍", "夜", "酒", "茶", "火鍋", "霓虹", "麵", "福", "電", "城"]

# Colours
SKY_TOP = (8, 2, 30)
SKY_BOT = (90, 10, 90)
PINK = (255, 40, 190)
CYAN = (0, 235, 255)
PURPLE = (130, 40, 255)
YELLOW = (255, 220, 60)
RED = (255, 30, 50)
GOLD = (255, 190, 40)
GROUND = (10, 5, 24)
ROAD = (18, 12, 40)

# Road geometry (world units)
ROAD_HALF = 300          # half road width at the camera
LANE_W = 200             # width of one lane
LANES = [-LANE_W, 0, LANE_W]
D = 300                  # perspective depth constant


def project(z):
    """World distance ahead of camera -> perspective scale (1 at the player, 0 at horizon)."""
    return 1.0 / (1.0 + max(z, -D * 0.5) / D)


def screen_y(p):
    return HORIZON + (H - HORIZON) * p


def shade(color, f):
    f = max(0.0, min(1.0, f))
    return (int(color[0] * f), int(color[1] * f), int(color[2] * f))


def fog(p):
    """Far things are darker."""
    return min(1.0, 0.25 + p * 1.1)


# ----------------------------------------------------------------------------
# Pre-rendered background (sky, moon, far skyline)
# ----------------------------------------------------------------------------
def make_background():
    surf = pygame.Surface((W, H))
    # sky gradient
    for y in range(HORIZON + 1):
        t = y / HORIZON
        c = (int(SKY_TOP[0] + (SKY_BOT[0] - SKY_TOP[0]) * t),
             int(SKY_TOP[1] + (SKY_BOT[1] - SKY_TOP[1]) * t),
             int(SKY_TOP[2] + (SKY_BOT[2] - SKY_TOP[2]) * t))
        pygame.draw.line(surf, c, (0, y), (W, y))
    # stars
    rnd = random.Random(7)
    for _ in range(90):
        sx, sy = rnd.randint(0, W), rnd.randint(0, HORIZON - 60)
        b = rnd.randint(120, 255)
        surf.set_at((sx, sy), (b, b, b))
    # big neon moon
    pygame.draw.circle(surf, (255, 120, 200), (CX + 200, 120), 62)
    pygame.draw.circle(surf, (255, 190, 230), (CX + 200, 120), 52)
    for i in range(5):
        pygame.draw.rect(surf, (150, 30, 120), (CX + 140, 118 + i * 9, 130, 3 + i))
    # far skyline silhouette
    x = 0
    while x < W:
        bw = rnd.randint(30, 70)
        bh = rnd.randint(40, 120)
        col = (28, 8, 55)
        pygame.draw.rect(surf, col, (x, HORIZON - bh, bw, bh))
        if rnd.random() < 0.25:  # tiny pagoda roof
            pygame.draw.polygon(surf, col, [(x - 6, HORIZON - bh), (x + bw + 6, HORIZON - bh),
                                            (x + bw // 2, HORIZON - bh - 22)])
        for wy in range(HORIZON - bh + 6, HORIZON - 4, 10):
            for wx in range(x + 5, x + bw - 4, 9):
                if rnd.random() < 0.35:
                    surf.set_at((wx, wy), rnd.choice([PINK, CYAN, YELLOW]))
        x += bw + rnd.randint(0, 6)
    # ground
    pygame.draw.rect(surf, GROUND, (0, HORIZON, W, H - HORIZON))
    return surf


BACKGROUND = make_background()

# ----------------------------------------------------------------------------
# Buildings
# ----------------------------------------------------------------------------
SPACING = 480
PER_SIDE = 12
TOTAL_LEN = SPACING * PER_SIDE
GAP = 50


def make_building(z, side):
    w = random.randint(240, 360)
    h = random.randint(380, 900)
    cols = max(3, w // 45)
    rows = max(4, h // 60)
    lit = [[random.random() < 0.6 for _ in range(cols)] for _ in range(rows)]
    wcol = [[random.choice([PINK, CYAN, YELLOW, (255, 255, 255)]) for _ in range(cols)]
            for _ in range(rows)]
    return {
        "z": z, "side": side, "w": w, "h": h, "cols": cols, "rows": rows,
        "lit": lit, "wcol": wcol,
        "body": random.choice([(20, 10, 50), (30, 8, 45), (12, 12, 48)]),
        "edge": random.choice([PINK, CYAN, PURPLE]),
        "roof": random.random() < 0.6,
        "lanterns": random.random() < 0.7,
        "sign": random.choice(SIGN_TEXTS),
        "sign_col": random.choice([PINK, CYAN, YELLOW, RED]),
        "phase": random.random() * 6.28,
    }


def make_city():
    blds = []
    for i in range(PER_SIDE):
        blds.append(make_building(i * SPACING, -1))
        blds.append(make_building(i * SPACING + SPACING // 2, 1))
    return blds


sign_cache = {}


def get_sign_surface(text, color):
    key = (text, color)
    if key not in sign_cache:
        if CJK_FONT:
            sign_cache[key] = CJK_FONT.render(text, True, color)
        else:
            sign_cache[key] = None
    return sign_cache[key]


def draw_building(b, t):
    p = project(b["z"])
    if b["z"] < -60 or p < 0.04:
        return
    f = fog(p)
    bw, bh = b["w"] * p, b["h"] * p
    inner = (ROAD_HALF + GAP) * p
    if b["side"] < 0:
        left = CX - inner - bw
    else:
        left = CX + inner
    bottom = screen_y(p)
    top = bottom - bh
    rect = pygame.Rect(int(left), int(top), int(bw), int(bh))

    pygame.draw.rect(screen, shade(b["body"], f * 1.2), rect)

    # windows
    cw = bw / b["cols"]
    ch = bh / (b["rows"] + 1)
    ww, wh = max(1, cw * 0.4), max(1, ch * 0.45)
    for r in range(b["rows"]):
        for c in range(b["cols"]):
            if b["lit"][r][c]:
                col = shade(b["wcol"][r][c], f)
                pygame.draw.rect(screen, col, (left + c * cw + cw * 0.3,
                                               top + (r + 1) * ch, ww, wh))

    # neon edge
    pygame.draw.rect(screen, shade(b["edge"], f), rect, max(1, int(3 * p)))

    # pagoda style roof
    if b["roof"]:
        ov = 22 * p
        rh = 60 * p
        pts = [(left - ov, top), (left + bw + ov, top),
               (left + bw - 30 * p, top - rh), (left + 30 * p, top - rh)]
        pygame.draw.polygon(screen, shade((170, 15, 40), f), pts)
        pygame.draw.polygon(screen, shade(GOLD, f), pts, max(1, int(2 * p)))
        # upturned eaves
        pygame.draw.polygon(screen, shade(GOLD, f),
                            [(left - ov, top), (left - ov - 14 * p, top - 14 * p), (left + 14 * p, top)])
        pygame.draw.polygon(screen, shade(GOLD, f),
                            [(left + bw + ov, top), (left + bw + ov + 14 * p, top - 14 * p),
                             (left + bw - 14 * p, top)])
        # second tier
        pygame.draw.rect(screen, shade((140, 10, 35), f),
                         (left + 60 * p, top - rh - 25 * p, bw - 120 * p, 25 * p))
        pygame.draw.polygon(screen, shade(GOLD, f),
                            [(left + 40 * p, top - rh - 25 * p), (left + bw - 40 * p, top - rh - 25 * p),
                             (left + bw / 2, top - rh - 55 * p)])

    # vertical neon sign on the road-facing side
    sw, sh = 60 * p, 190 * p
    sx = left + bw - sw - 6 * p if b["side"] < 0 else left + 6 * p
    sy = top + bh * 0.25
    flicker = 0.6 + 0.4 * (math.sin(t * 5 + b["phase"]) > -0.6)
    sc = shade(b["sign_col"], f * flicker)
    pygame.draw.rect(screen, shade((10, 0, 20), f), (sx, sy, sw, sh))
    pygame.draw.rect(screen, sc, (sx, sy, sw, sh), max(1, int(3 * p)))
    surf = get_sign_surface(b["sign"], b["sign_col"])
    if surf is not None and sw > 6:
        tw = max(2, int(sw * 0.8))
        th = max(2, int(surf.get_height() * tw / surf.get_width()))
        th = min(th, int(sh * 0.9))
        img = pygame.transform.smoothscale(surf, (tw, th))
        img.fill((int(255 * f * flicker),) * 3 + (255,), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(img, (sx + (sw - tw) / 2, sy + (sh - th) / 2))
    else:
        for i in range(4):
            pygame.draw.rect(screen, sc, (sx + sw * 0.2, sy + sh * (0.12 + i * 0.22), sw * 0.6, sh * 0.08))

    # hanging red lanterns
    if b["lanterns"]:
        lx = left + bw + 10 * p if b["side"] < 0 else left - 10 * p
        for i in range(3):
            ly = bottom - bh * 0.18 - i * 70 * p
            r = max(2, 16 * p)
            pygame.draw.line(screen, shade(GOLD, f), (lx, ly - 30 * p), (lx, ly - r), 1)
            glow = shade((255, 60, 40), f * 0.35)
            pygame.draw.circle(screen, glow, (lx, ly), r * 1.7)
            pygame.draw.ellipse(screen, shade(RED, f), (lx - r, ly - r * 1.2, r * 2, r * 2.4))
            pygame.draw.line(screen, shade(GOLD, f), (lx, ly + r * 1.2), (lx, ly + r * 1.7), 1)


# ----------------------------------------------------------------------------
# Cars
# ----------------------------------------------------------------------------
def draw_car(cx, bottom, scale, body, glow, player=False, t=0.0):
    w = 120 * scale
    h = 78 * scale
    if w < 3:
        return
    x = cx - w / 2
    y = bottom - h
    # underglow
    gs = pygame.Surface((int(w * 1.5) + 2, int(h * 0.5) + 2), pygame.SRCALPHA)
    pygame.draw.ellipse(gs, glow + (110,), gs.get_rect())
    screen.blit(gs, (cx - gs.get_width() / 2, bottom - gs.get_height() * 0.6))
    # wheels
    ww, wh = w * 0.16, h * 0.34
    pygame.draw.rect(screen, (8, 8, 12), (x - ww * 0.2, bottom - wh, ww, wh), border_radius=3)
    pygame.draw.rect(screen, (8, 8, 12), (x + w - ww * 0.8, bottom - wh, ww, wh), border_radius=3)
    # cabin
    cab = pygame.Rect(x + w * 0.16, y, w * 0.68, h * 0.5)
    pygame.draw.rect(screen, shade(body, 0.7), cab, border_radius=int(10 * scale))
    pygame.draw.rect(screen, (20, 10, 70),
                     (cab.x + w * 0.05, cab.y + h * 0.08, cab.w - w * 0.1, cab.h * 0.7),
                     border_radius=int(6 * scale))
    # body
    pygame.draw.rect(screen, body, (x, y + h * 0.38, w, h * 0.5), border_radius=int(12 * scale))
    # neon stripe
    pygame.draw.rect(screen, glow, (x + 3 * scale, y + h * 0.6, w - 6 * scale, max(1, 4 * scale)))
    # tail lights
    tl = RED if not player else (255, 60, 60)
    pygame.draw.rect(screen, tl, (x + w * 0.05, y + h * 0.45, w * 0.22, h * 0.13), border_radius=3)
    pygame.draw.rect(screen, tl, (x + w * 0.73, y + h * 0.45, w * 0.22, h * 0.13), border_radius=3)
    # plate
    pygame.draw.rect(screen, (230, 230, 240), (cx - w * 0.1, y + h * 0.7, w * 0.2, h * 0.12))


# ----------------------------------------------------------------------------
# Road
# ----------------------------------------------------------------------------
def draw_road(dist, t, player_x):
    # road surface
    shift = -player_x * 0.0  # camera stays centred
    left_b = (CX - ROAD_HALF + shift, H)
    right_b = (CX + ROAD_HALF + shift, H)
    pygame.draw.polygon(screen, ROAD, [(CX, HORIZON), right_b, left_b])

    # glowing horizontal grid lines
    gap = 300
    off = dist % gap
    for i in range(24):
        z = i * gap - off
        if z < 0:
            continue
        p = project(z)
        y = screen_y(p)
        hw = ROAD_HALF * p
        pygame.draw.line(screen, shade(PURPLE, fog(p) * 0.6), (CX - hw, y), (CX + hw, y), 1)

    # lane dashes
    seg = 400
    off = dist % seg
    for i in range(14):
        z0 = i * seg - off
        z1 = z0 + 160
        if z1 < 0:
            continue
        z0 = max(z0, 0)
        p0, p1 = project(z0), project(z1)
        y0, y1 = screen_y(p0), screen_y(p1)
        for bx in (-LANE_W / 2, LANE_W / 2):
            th0, th1 = 5 * p0, 5 * p1
            x0, x1 = CX + bx * p0, CX + bx * p1
            pygame.draw.polygon(screen, shade(CYAN, fog(p1)),
                                [(x0 - th0, y0), (x0 + th0, y0), (x1 + th1, y1), (x1 - th1, y1)])

    # neon road edges
    for side, col in ((-1, PINK), (1, CYAN)):
        x_bottom = CX + side * ROAD_HALF
        pygame.draw.line(screen, shade(col, 0.35), (CX, HORIZON), (x_bottom, H), 14)
        pygame.draw.line(screen, col, (CX, HORIZON), (x_bottom, H), 5)


# ----------------------------------------------------------------------------
# Rain
# ----------------------------------------------------------------------------
rain = [[random.randint(0, W), random.randint(0, H)] for _ in range(90)]


def draw_rain(speed):
    for d in rain:
        d[1] += 18 + speed * 0.3
        d[0] -= 3
        if d[1] > H:
            d[1] = random.randint(-40, 0)
            d[0] = random.randint(0, W + 40)
        pygame.draw.line(screen, (110, 110, 190), (d[0], d[1]), (d[0] - 3, d[1] - 14), 1)


# ----------------------------------------------------------------------------
# Game state
# ----------------------------------------------------------------------------
class Game:
    def __init__(self):
        self.best = 0
        self.state = "title"
        self.buildings = make_city()
        self.reset()

    def reset(self):
        self.score = 0.0
        self.base_speed = 14.0
        self.speed = 14.0
        self.dist = 0.0
        self.player_x = 0.0
        self.lane = 1
        self.obstacles = []
        self.spawn_cd = 1200
        self.shake = 0
        self.time = 0.0

    def start(self):
        self.reset()
        self.state = "play"

    # --- logic ---
    def spawn_car(self):
        used = {o["lane"] for o in self.obstacles if o["z"] > 2800}
        free = [i for i in range(3) if i not in used]
        if len(free) <= 1:      # never block the whole road
            return
        lane = random.choice(free)
        self.obstacles.append({
            "lane": lane, "z": 4200.0, "spd": random.uniform(4, 8),
            "color": random.choice([(120, 40, 255), (0, 150, 200), (200, 60, 20), (60, 60, 180)]),
            "glow": random.choice([CYAN, PINK, YELLOW]),
        })

    def update(self, keys):
        self.time += 1 / 60
        if self.state != "play":
            return

        self.base_speed = min(26.0, 14.0 + self.score / 900.0)
        target = self.base_speed
        if keys[pygame.K_SPACE]:
            target *= 1.5
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            target *= 0.6
        self.speed += (target - self.speed) * 0.08

        self.dist += self.speed
        self.score += self.speed * 0.08

        # steering
        self.player_x += (LANES[self.lane] - self.player_x) * 0.18

        # buildings loop
        for b in self.buildings:
            b["z"] -= self.speed
            if b["z"] < -D * 0.5:
                b["z"] += TOTAL_LEN

        # obstacles
        self.spawn_cd -= self.speed
        if self.spawn_cd <= 0:
            self.spawn_car()
            self.spawn_cd = random.uniform(500, 1000)

        for o in self.obstacles[:]:
            o["z"] -= (self.speed - o["spd"])
            if o["z"] < -400:
                self.obstacles.remove(o)
                self.score += 25
                continue
            if abs(o["z"]) < 70 and abs(LANES[o["lane"]] - self.player_x) < 105:
                self.state = "over"
                self.shake = 20
                self.best = max(self.best, int(self.score))

    # --- drawing ---
    def draw(self):
        screen.blit(BACKGROUND, (0, 0))
        t = self.time
        draw_road(self.dist, t, self.player_x)

        # collect everything with a depth, draw far -> near
        items = []
        for b in self.buildings:
            items.append((b["z"], "b", b))
        for o in self.obstacles:
            items.append((o["z"], "o", o))
        items.sort(key=lambda i: -i[0])

        for z, kind, obj in items:
            if kind == "b":
                draw_building(obj, t)
            else:
                p = project(obj["z"])
                if obj["z"] > 4000 or p < 0.05:
                    continue
                cx = CX + LANES[obj["lane"]] * p
                draw_car(cx, screen_y(p) - 2, p, shade(obj["color"], fog(p) + 0.3), obj["glow"])

        # player (drawn last, at z=0)
        if self.state != "over" or int(self.time * 10) % 2 == 0:
            tilt = (LANES[self.lane] - self.player_x) * 0.0
            draw_car(CX + self.player_x + tilt, H - 14, 1.0, PINK, CYAN, True, t)
            # boost flames
            if self.state == "play" and self.speed > self.base_speed * 1.2:
                for dx in (-38, 38):
                    fl = random.randint(18, 40)
                    pygame.draw.polygon(screen, YELLOW, [(CX + self.player_x + dx - 8, H - 14),
                                                         (CX + self.player_x + dx + 8, H - 14),
                                                         (CX + self.player_x + dx, H - 14 + fl)])

        self.draw_hud()

        if self.state == "title":
            self.overlay("CYBERCITY RACING", "Press SPACE to start",
                         "← → / A D change lane   SPACE boost   S brake")
        elif self.state == "over":
            self.overlay("CRASHED!", f"Score {int(self.score)}    Best {self.best}",
                         "Press R to restart")

    def draw_hud(self):
        pygame.draw.rect(screen, (10, 0, 30), (0, 0, W, 46))
        pygame.draw.line(screen, PINK, (0, 46), (W, 46), 2)
        screen.blit(font.render(f"SCORE {int(self.score)}", True, CYAN), (20, 9))
        screen.blit(font.render(f"BEST {self.best}", True, YELLOW), (W // 2 - 50, 9))
        kmh = int(self.speed * 9)
        txt = font.render(f"{kmh} KM/H", True, PINK)
        screen.blit(txt, (W - txt.get_width() - 20, 9))

    def overlay(self, title, line1, line2):
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((5, 0, 20, 170))
        screen.blit(veil, (0, 0))
        t = big.render(title, True, PINK)
        glow = big.render(title, True, CYAN)
        screen.blit(glow, (CX - t.get_width() // 2 + 3, 203))
        screen.blit(t, (CX - t.get_width() // 2, 200))
        by = small.render("powered by Tan", True, YELLOW)
        screen.blit(by, (CX - by.get_width() // 2, 272))
        a = font.render(line1, True, YELLOW)
        b = small.render(line2, True, CYAN)
        screen.blit(a, (CX - a.get_width() // 2, 305))
        screen.blit(b, (CX - b.get_width() // 2, 355))


def main():
    game = Game()
    max_frames = int(os.environ.get("RACER_TEST_FRAMES", "0"))
    frame = 0
    while True:
        clock.tick(60)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if game.state == "title" and e.key == pygame.K_SPACE:
                    game.start()
                elif game.state == "over" and e.key == pygame.K_r:
                    game.start()
                elif game.state == "play":
                    if e.key in (pygame.K_LEFT, pygame.K_a):
                        game.lane = max(0, game.lane - 1)
                    if e.key in (pygame.K_RIGHT, pygame.K_d):
                        game.lane = min(2, game.lane + 1)

        game.update(pygame.key.get_pressed())
        game.draw()
        pygame.display.flip()

        frame += 1
        if max_frames:
            if frame == 5:
                game.start()
            if frame == max_frames:
                pygame.image.save(screen, "/tmp/racer_test.png")
                pygame.quit()
                return


if __name__ == "__main__":
    main()
