"""
DUNGEON PARTY - a turn-based party RPG made with Python + Pygame.
All graphics and sounds are generated in code (no asset files needed).

Install:  pip install pygame
Run:      python dungeon_party.py

NEW IN THIS VERSION
  * PARTY CREATOR: rename your heroes, pick skin tone, outfit colour, an accessory,
    a TALENT (permanent stat bonus) and a SIGNATURE SPELL (a 4th skill, 9 to choose from).
  * NEW MECHANICS: Burn, Chill, Freeze (+30% damage taken), Sleep (wakes when hit),
    Marked (+40% damage taken), Taunt, Rage, Shields (absorb damage), Encore (extra turn),
    multi-hit Volley, front-row sweeps, HP-cost spells and elemental combos:
        Fire + Poison  = TOXIC BLAZE      Ice + Burn = STEAM BURST
        Hitting a frozen enemy = SHATTER
  * NEW PERKS: Spellweaver (+20% spell power), Vampiric Touch (lifesteal).
  * QUALITY EFFECTS: baked dungeon lighting, bloom glows, slash arcs, shockwave rings,
    elemental particles, status auras, shield bubbles, hit-stop, screen flashes,
    special-move cinematic, ghost HP bars, ambient dust + torch embers, procedural sound.

HOW TO PLAY
  * Your party of 3 heroes fights a group of undead. Every unit acts once per round,
    in the order shown in the TURN ORDER bar (top right). Speed decides the order.
  * On your hero's turn, round skill buttons appear next to them (3 skills + your spell).
    Click one (or press 1 / 2 / 3 / 4), then click a target.
  * Bottom-left buttons:  SWAP places (S) / DEFEND (D) / POTION (P)
  * ROWS: each side has 2 FRONT slots and 1 BACK slot. Melee attacks can only hit
    the front row while a front unit is alive. Ranged / magic skills hit anyone.
  * Skills cost MP, except specials (orange badge) which cost FOCUS (the yellow bar).
  * Every floor has a different boss. Beat it, pick a perk, go deeper.
  * Right click / ESC cancels targeting.  ESC (no target) opens the pause menu.
    The >> button toggles fast battle speed.
"""
import array
import math
import random
import sys

import pygame
from pygame import Vector2 as V

try:
    pygame.mixer.pre_init(22050, -16, 1, 512)
except Exception:
    pass
pygame.init()
W, H = 960, 720
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Dungeon Party")
clock = pygame.time.Clock()

_font_cache = {}


def font(size, bold=True):
    k = (size, bold)
    if k not in _font_cache:
        _font_cache[k] = pygame.font.SysFont("trebuchetms,verdana,dejavusans,arial", size, bold=bold)
    return _font_cache[k]


F_XS, F_S, F_M, F_L, F_XL = font(13), font(16), font(20), font(30), font(54)

GOLD = (240, 200, 90)
WHITE = (240, 240, 245)
RED = (225, 70, 80)
BLUE = (70, 130, 240)
ORANGE = (240, 160, 40)
GREEN = (90, 220, 120)


def txt(surf, s, f, col, pos, anchor="topleft", shadow=True):
    img = f.render(str(s), True, col)
    r = img.get_rect(**{anchor: pos})
    if shadow:
        surf.blit(f.render(str(s), True, (10, 8, 12)), r.move(1, 2))
    surf.blit(img, r)
    return r


def wrap(text, f, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.size(t)[0] <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# =============================================================================
#  PROCEDURAL SOUND
# =============================================================================
SFX = {}


def synth(f0, f1, dur, vol=0.35, noise=0.0, wave="sine", decay=1.6):
    init = pygame.mixer.get_init()
    rate, ch = init[0], init[2]
    n = int(rate * dur)
    buf = array.array("h")
    ph = 0.0
    for i in range(n):
        k = i / n
        ph += 2 * math.pi * (f0 + (f1 - f0) * k) / rate
        v = math.sin(ph)
        if wave == "square":
            v = 0.6 if v > 0 else -0.6
        v = v * (1 - noise) + random.uniform(-1, 1) * noise
        smp = int(v * ((1 - k) ** decay) * vol * 32767)
        for _ in range(ch):
            buf.append(smp)
    return pygame.mixer.Sound(buffer=buf.tobytes())


def init_sfx():
    init = pygame.mixer.get_init()
    if not init or init[1] != -16:
        return
    try:
        SFX.update(
            hit=synth(260, 70, .16, .5, .55, "sine", 2), crit=synth(520, 90, .3, .55, .4, "square", 1.8),
            swing=synth(900, 300, .12, .2, .8, "sine", 1), heal=synth(520, 1040, .4, .3, 0, "sine", 1.2),
            magic=synth(320, 900, .3, .25, .1, "square", 1.4), select=synth(640, 880, .07, .25, 0, "sine", 1),
            buff=synth(400, 700, .35, .28, 0, "square", 1.5), fire=synth(200, 90, .4, .45, .85, "sine", 1.3),
            ice=synth(1400, 500, .3, .3, .35, "sine", 2), death=synth(240, 40, .55, .5, .4, "sine", 1.5),
            special=synth(150, 600, .7, .45, .2, "square", 1), shield=synth(300, 520, .25, .3, 0, "sine", 2),
            error=synth(180, 120, .15, .3, 0, "square", 2))
    except Exception:
        SFX.clear()


def sfx(name):
    s = SFX.get(name)
    if s:
        s.play()


init_sfx()

# =============================================================================
#  PIXEL-ART SPRITES (drawn procedurally on small canvases, then scaled up)
# =============================================================================
CW, CH = 42, 46
SKIN = (240, 190, 150)
BONE = (235, 230, 210)


def R(s, c, x, y, w, h):
    pygame.draw.rect(s, c, (x, y, w, h))


def C(s, c, x, y, r):
    pygame.draw.circle(s, c, (x, y), r)


def P(s, c, pts):
    pygame.draw.polygon(s, c, pts)


def spr_bard(s):
    R(s, (90, 60, 40), 12, 28, 3, 9); R(s, (90, 60, 40), 17, 28, 3, 9)
    R(s, (50, 35, 30), 11, 35, 5, 4); R(s, (50, 35, 30), 16, 35, 5, 4)
    R(s, (60, 110, 200), 10, 16, 12, 13); R(s, (40, 80, 160), 10, 16, 12, 2)
    R(s, (120, 80, 40), 10, 25, 12, 2)
    R(s, SKIN, 8, 17, 3, 8); R(s, SKIN, 21, 19, 5, 3)
    C(s, SKIN, 16, 10, 6)
    R(s, (245, 205, 80), 9, 3, 14, 5); R(s, (245, 205, 80), 9, 6, 3, 7)
    R(s, (245, 205, 80), 20, 6, 3, 6); R(s, (225, 175, 50), 12, 3, 6, 2)
    R(s, (30, 30, 50), 13, 10, 2, 2); R(s, (30, 30, 50), 18, 10, 2, 2)
    pygame.draw.ellipse(s, (170, 100, 45), (19, 22, 10, 10))
    pygame.draw.ellipse(s, (110, 60, 25), (19, 22, 10, 10), 1)
    C(s, (50, 25, 10), 24, 27, 2)
    pygame.draw.line(s, (120, 70, 30), (25, 24), (30, 11), 2)
    R(s, (80, 45, 20), 29, 8, 3, 4)


def spr_dwarf(s):
    R(s, (70, 55, 50), 10, 30, 5, 8); R(s, (70, 55, 50), 19, 30, 5, 8)
    R(s, (40, 35, 35), 9, 35, 7, 4); R(s, (40, 35, 35), 18, 35, 7, 4)
    R(s, (120, 125, 140), 7, 16, 20, 15); R(s, (155, 160, 175), 7, 16, 20, 3)
    R(s, (95, 60, 40), 7, 27, 20, 2); R(s, (240, 200, 70), 16, 27, 3, 2)
    R(s, (120, 125, 140), 3, 17, 5, 9); R(s, SKIN, 3, 25, 5, 3)
    R(s, (120, 125, 140), 27, 17, 5, 7); R(s, SKIN, 27, 24, 5, 3)
    C(s, SKIN, 17, 11, 6)
    R(s, (150, 155, 170), 10, 3, 14, 6); R(s, (110, 115, 130), 10, 7, 14, 2)
    R(s, (175, 180, 195), 15, 1, 4, 3)
    R(s, (30, 30, 40), 13, 12, 2, 2); R(s, (30, 30, 40), 20, 12, 2, 2)
    P(s, (215, 120, 40), [(10, 14), (24, 14), (23, 24), (17, 29), (11, 24)])
    R(s, (240, 150, 60), 12, 15, 10, 2)
    R(s, (100, 65, 35), 33, 8, 2, 26)
    R(s, (160, 165, 180), 29, 3, 10, 8); R(s, (205, 210, 225), 29, 3, 10, 2)


def spr_ranger(s):
    R(s, (85, 60, 40), 13, 29, 3, 9); R(s, (85, 60, 40), 19, 29, 3, 9)
    R(s, (45, 30, 25), 12, 35, 5, 4); R(s, (45, 30, 25), 18, 35, 5, 4)
    R(s, (50, 130, 70), 11, 17, 12, 13); R(s, (35, 100, 55), 11, 17, 12, 2)
    R(s, (110, 75, 40), 11, 26, 12, 2)
    P(s, (35, 95, 55), [(9, 16), (12, 16), (12, 32), (7, 34)])
    R(s, (120, 80, 45), 8, 13, 4, 10)
    R(s, (230, 230, 230), 9, 10, 1, 4); R(s, (230, 230, 230), 11, 10, 1, 4)
    R(s, SKIN, 10, 18, 3, 8); R(s, SKIN, 22, 19, 5, 3)
    C(s, (50, 135, 70), 17, 10, 7)
    R(s, SKIN, 13, 9, 8, 6)
    P(s, (50, 135, 70), [(10, 7), (5, 11), (11, 12)])
    R(s, (30, 30, 40), 14, 11, 2, 2); R(s, (30, 30, 40), 19, 11, 2, 2)
    pygame.draw.arc(s, (150, 100, 50), (22, 8, 14, 28), -math.pi / 2, math.pi / 2, 3)
    pygame.draw.line(s, (235, 235, 235), (29, 8), (29, 35), 1)


def spr_skeleton(s):
    R(s, BONE, 13, 28, 2, 10); R(s, BONE, 19, 28, 2, 10)
    R(s, BONE, 12, 37, 4, 2); R(s, BONE, 18, 37, 4, 2)
    R(s, (60, 55, 60), 12, 16, 10, 12)
    for y in (17, 20, 23, 26):
        R(s, BONE, 12, y, 10, 2)
    R(s, BONE, 16, 15, 2, 14); R(s, BONE, 11, 15, 12, 2); R(s, BONE, 13, 27, 8, 2)
    C(s, BONE, 17, 9, 6); R(s, BONE, 13, 12, 8, 4)
    R(s, (20, 15, 25), 13, 8, 3, 3); R(s, (20, 15, 25), 18, 8, 3, 3)
    R(s, (255, 90, 60), 14, 9, 1, 1); R(s, (255, 90, 60), 19, 9, 1, 1)
    R(s, (20, 15, 25), 16, 12, 2, 2)
    for x in (14, 16, 18, 20):
        R(s, (70, 65, 70), x, 15, 1, 2)
    R(s, BONE, 22, 16, 2, 9)
    R(s, (195, 200, 210), 26, 6, 3, 18); P(s, (195, 200, 210), [(26, 6), (29, 6), (27, 2)])
    R(s, (130, 85, 40), 24, 22, 7, 2); R(s, (130, 85, 40), 26, 24, 3, 4)
    C(s, (150, 95, 50), 9, 24, 7); C(s, (195, 55, 45), 9, 24, 5); C(s, (225, 205, 120), 9, 24, 2)


def spr_skelmage(s, robe=(70, 80, 120), trim=(190, 165, 90), orb=(90, 230, 255)):
    dark = tuple(max(0, c - 28) for c in robe)
    P(s, robe, [(10, 15), (24, 15), (29, 39), (5, 39)])
    R(s, trim, 5, 37, 24, 2)
    R(s, dark, 16, 15, 2, 23)
    P(s, dark, [(9, 14), (13, 12), (13, 20)]); P(s, dark, [(25, 14), (21, 12), (21, 20)])
    C(s, dark, 17, 9, 8)
    C(s, BONE, 17, 10, 5)
    R(s, (20, 15, 25), 13, 8, 3, 3); R(s, (20, 15, 25), 19, 8, 3, 3)
    R(s, orb, 14, 9, 1, 1); R(s, orb, 20, 9, 1, 1)
    P(s, (215, 215, 225), [(13, 14), (21, 14), (19, 22), (17, 25), (15, 22)])
    R(s, (110, 75, 40), 31, 6, 2, 33)
    C(s, orb, 32, 5, 4); C(s, (255, 255, 255), 32, 5, 1)
    R(s, BONE, 27, 20, 5, 2)


def spr_golem(s):
    stone, dark, light = (125, 125, 138), (80, 80, 94), (160, 160, 172)
    R(s, dark, 9, 30, 8, 9); R(s, dark, 22, 30, 8, 9)
    R(s, stone, 6, 12, 28, 19); R(s, light, 6, 12, 28, 3); R(s, dark, 6, 28, 28, 3)
    R(s, stone, 0, 14, 6, 18); R(s, light, 0, 14, 6, 3)
    R(s, stone, 34, 14, 6, 18); R(s, light, 34, 14, 6, 3)
    R(s, dark, 0, 30, 7, 6); R(s, dark, 33, 30, 7, 6)
    R(s, stone, 12, 3, 16, 10); R(s, light, 12, 3, 16, 2)
    R(s, (255, 150, 40), 15, 7, 4, 3); R(s, (255, 150, 40), 22, 7, 4, 3)
    R(s, (50, 50, 60), 17, 11, 6, 1)
    pygame.draw.line(s, (50, 50, 60), (12, 16), (17, 24), 1)
    pygame.draw.line(s, (50, 50, 60), (28, 18), (24, 27), 1)
    R(s, (75, 135, 75), 7, 12, 7, 2); R(s, (75, 135, 75), 26, 12, 6, 2); R(s, (75, 135, 75), 1, 14, 3, 2)
    pygame.draw.circle(s, (255, 150, 40), (20, 22), 4, 1); C(s, (255, 200, 90), 20, 22, 1)


def spr_lich(s):
    robe = (62, 40, 92)
    P(s, robe, [(10, 14), (30, 14), (36, 40), (4, 40)])
    R(s, (32, 20, 52), 19, 14, 2, 26)
    R(s, (205, 175, 60), 4, 38, 32, 2)
    P(s, (42, 30, 74), [(6, 13), (13, 9), (13, 19)]); P(s, (42, 30, 74), [(34, 13), (27, 9), (27, 19)])
    C(s, (30, 20, 50), 20, 10, 8)
    C(s, (235, 230, 215), 20, 10, 6); R(s, (235, 230, 215), 16, 13, 8, 4)
    R(s, (20, 15, 25), 16, 9, 3, 3); R(s, (20, 15, 25), 22, 9, 3, 3)
    R(s, (100, 210, 255), 17, 10, 1, 1); R(s, (100, 210, 255), 23, 10, 1, 1)
    P(s, (245, 205, 60), [(14, 5), (14, 1), (17, 3), (20, 0), (23, 3), (26, 1), (26, 5)])
    R(s, (75, 62, 85), 36, 6, 2, 35)
    C(s, (120, 255, 160), 37, 5, 4); C(s, (230, 255, 240), 37, 5, 1)
    R(s, (235, 230, 215), 31, 22, 6, 2)


SPRITES = {
    "bard": dict(fn=spr_bard, scale=3, feet=40, top=3, head=(8, 2, 18, 17)),
    "dwarf": dict(fn=spr_dwarf, scale=3, feet=40, top=1, head=(6, 0, 24, 25)),
    "ranger": dict(fn=spr_ranger, scale=3, feet=40, top=2, head=(5, 1, 20, 17)),
    "skeleton": dict(fn=spr_skeleton, scale=3, feet=40, top=2, head=(10, 2, 16, 16)),
    "skelmage": dict(fn=spr_skelmage, scale=3, feet=40, top=1, head=(7, 0, 20, 25)),
    "necro": dict(fn=lambda s: spr_skelmage(s, (95, 40, 115), (225, 185, 70), (255, 90, 200)),
                  scale=4, feet=40, top=1, head=(7, 0, 20, 25)),
    "golem": dict(fn=spr_golem, scale=4, feet=40, top=3, head=(9, 1, 22, 16)),
    "lich": dict(fn=spr_lich, scale=4, feet=41, top=0, head=(11, 0, 20, 18)),
}

# ----- character customization data
SKINS = [(240, 190, 150), (255, 216, 184), (205, 150, 105), (150, 100, 65), (96, 62, 42), (150, 205, 130)]
OUTFITS = [("Blue", (60, 110, 200)), ("Crimson", (200, 70, 70)), ("Forest", (60, 170, 90)),
           ("Violet", (150, 80, 200)), ("Amber", (230, 150, 40)), ("Teal", (40, 170, 180)),
           ("Rose", (220, 100, 160)), ("Steel", (125, 130, 145))]
ACCS = ["None", "Eyepatch", "Scar", "Shades", "Headband"]
# original palette colours -> brightness factor relative to the chosen outfit colour
RECOLOR = {
    "bard": {(60, 110, 200): 1.0, (40, 80, 160): 0.68},
    "dwarf": {(120, 125, 140): 1.0, (155, 160, 175): 1.28},
    "ranger": {(50, 130, 70): 1.0, (50, 135, 70): 1.02, (35, 100, 55): 0.74, (35, 95, 55): 0.72},
}
EYES = {"bard": (13, 18, 10), "dwarf": (13, 20, 12), "ranger": (14, 19, 11)}


def apply_look(s, name, look):
    skin, outfit, acc = look
    rec = RECOLOR.get(name, {})
    w, h = s.get_size()
    for x in range(w):
        for y in range(h):
            c = s.get_at((x, y))
            if c.a == 0:
                continue
            t = (c.r, c.g, c.b)
            if t == SKIN:
                s.set_at((x, y), (*skin, 255))
            elif t in rec:
                f = rec[t]
                s.set_at((x, y), (min(255, int(outfit[0] * f)), min(255, int(outfit[1] * f)),
                                  min(255, int(outfit[2] * f)), 255))
    lx, rx, ey = EYES[name]
    if acc == 1:      # eyepatch
        pygame.draw.line(s, (20, 18, 24), (rx + 2, ey - 1), (lx - 4, ey - 4), 1)
        R(s, (20, 18, 24), rx - 1, ey - 1, 4, 4)
    elif acc == 2:    # scar
        pygame.draw.line(s, (215, 70, 70), (lx, ey - 3), (lx + 2, ey + 4), 1)
    elif acc == 3:    # shades
        R(s, (20, 22, 30), lx - 1, ey - 1, rx - lx + 4, 3)
        R(s, (120, 200, 255), lx, ey - 1, 1, 1); R(s, (120, 200, 255), rx, ey - 1, 1, 1)
    elif acc == 4:    # headband
        R(s, (215, 50, 60), lx - 4, ey - 4, rx - lx + 9, 2)
        R(s, (215, 50, 60), lx - 6, ey - 3, 3, 1); R(s, (215, 50, 60), lx - 6, ey - 1, 2, 1)


_base, _img, _por = {}, {}, {}


def base_sprite(name, look=None):
    key = (name, look)
    if key not in _base:
        s = pygame.Surface((CW, CH), pygame.SRCALPHA)
        SPRITES[name]["fn"](s)
        if look:
            apply_look(s, name, look)
        sil = pygame.mask.from_surface(s).to_surface(setcolor=(18, 12, 20, 255), unsetcolor=(0, 0, 0, 0))
        out = pygame.Surface((CW + 2, CH + 2), pygame.SRCALPHA)
        for dx in (0, 1, 2):
            for dy in (0, 1, 2):
                if (dx, dy) != (1, 1):
                    out.blit(sil, (dx, dy))
        out.blit(s, (1, 1))
        _base[key] = out
    return _base[key]


TINTS = {"frost": ("add", (30, 80, 130)), "rage": ("add", (85, 8, 8)), "dark": ("sub", (55, 55, 35))}


def sprite_img(name, flip=False, flash=False, look=None, tint=None):
    key = (name, flip, flash, look, tint)
    if key not in _img:
        b = base_sprite(name, look)
        if flash:
            b = pygame.mask.from_surface(b).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
        sc = SPRITES[name]["scale"]
        im = pygame.transform.scale(b, (b.get_width() * sc, b.get_height() * sc))
        if tint and not flash:
            mode, col = TINTS[tint]
            im.fill(col, special_flags=pygame.BLEND_RGB_ADD if mode == "add" else pygame.BLEND_RGB_SUB)
        _img[key] = pygame.transform.flip(im, True, False) if flip else im
    return _img[key]


def portrait(name, size, border, look=None):
    key = (name, size, border, look)
    if key not in _por:
        surf = pygame.Surface((size, size))
        surf.fill((36, 32, 42))
        pygame.draw.rect(surf, (54, 50, 64), (0, 0, size, size // 2))
        hx, hy, hw, hh = SPRITES[name]["head"]
        crop = base_sprite(name, look).subsurface((hx + 1, hy + 1, hw, hh)).copy()
        k = min((size - 6) / hw, (size - 6) / hh)
        crop = pygame.transform.scale(crop, (max(1, int(hw * k)), max(1, int(hh * k))))
        surf.blit(crop, crop.get_rect(center=(size // 2, size // 2)))
        pygame.draw.rect(surf, border, (0, 0, size, size), 3, border_radius=5)
        _por[key] = surf
    return _por[key]


# =============================================================================
#  ICONS
# =============================================================================
def draw_icon(s, kind, cx, cy, r, col=(235, 235, 245)):
    lw = max(2, int(r * 0.22))
    wood = (195, 135, 75)
    if kind == "hammer":
        pygame.draw.line(s, wood, (cx - r * .7, cy + r * .9), (cx + r * .3, cy - r * .2), lw + 1)
        P(s, col, [(cx - r * .1, cy - r * .95), (cx + r * .95, cy), (cx + r * .55, cy + r * .4), (cx - r * .55, cy - r * .55)])
    elif kind == "sword":
        pygame.draw.line(s, col, (cx - r * .7, cy + r * .7), (cx + r * .85, cy - r * .85), lw + 1)
        pygame.draw.line(s, wood, (cx - r * .7, cy), (cx, cy + r * .7), lw)
    elif kind == "shield":
        P(s, col, [(cx - r * .8, cy - r * .8), (cx + r * .8, cy - r * .8), (cx + r * .8, cy + r * .1), (cx, cy + r), (cx - r * .8, cy + r * .1)])
        P(s, (90, 110, 170), [(cx - r * .5, cy - r * .5), (cx + r * .5, cy - r * .5), (cx + r * .5, cy), (cx, cy + r * .6), (cx - r * .5, cy)])
    elif kind == "quake":
        pts = [(cx - r, cy - r * .2), (cx - r * .4, cy + r * .1), (cx - r * .2, cy - r * .5), (cx + r * .2, cy + r * .4), (cx + r * .5, cy - r * .2), (cx + r, cy + r * .1)]
        pygame.draw.lines(s, col, False, pts, lw)
        pygame.draw.line(s, wood, (cx - r, cy + r * .6), (cx + r, cy + r * .6), lw)
    elif kind == "arrow":
        pygame.draw.line(s, wood, (cx - r * .9, cy + r * .9), (cx + r * .6, cy - r * .6), lw)
        P(s, col, [(cx + r * .95, cy - r * .95), (cx + r * .2, cy - r * .6), (cx + r * .6, cy - r * .2)])
        pygame.draw.line(s, col, (cx - r * .9, cy + r * .9), (cx - r * .9, cy + r * .4), lw)
        pygame.draw.line(s, col, (cx - r * .9, cy + r * .9), (cx - r * .4, cy + r * .9), lw)
    elif kind == "drop":
        C(s, (110, 220, 120), cx, int(cy + r * .25), int(r * .65))
        P(s, (110, 220, 120), [(cx, cy - r), (cx - r * .6, cy), (cx + r * .6, cy)])
        C(s, (210, 255, 215), int(cx - r * .2), int(cy + r * .1), max(1, int(r * .15)))
    elif kind == "target":
        pygame.draw.circle(s, col, (cx, cy), int(r), lw)
        pygame.draw.circle(s, col, (cx, cy), int(r * .5), lw - 1 if lw > 2 else 1)
        pygame.draw.line(s, col, (cx - r * 1.1, cy), (cx + r * 1.1, cy), 2)
        pygame.draw.line(s, col, (cx, cy - r * 1.1), (cx, cy + r * 1.1), 2)
    elif kind == "note":
        pygame.draw.ellipse(s, col, (cx - r * .8, cy + r * .2, r * .9, r * .65))
        pygame.draw.line(s, col, (cx + r * .05, cy + r * .5), (cx + r * .05, cy - r * .9), lw)
        P(s, col, [(cx + r * .05, cy - r * .9), (cx + r * .8, cy - r * .5), (cx + r * .05, cy - r * .2)])
    elif kind == "heart":
        c2 = (240, 90, 120)
        C(s, c2, int(cx - r * .4), int(cy - r * .25), int(r * .5)); C(s, c2, int(cx + r * .4), int(cy - r * .25), int(r * .5))
        P(s, c2, [(cx - r * .88, cy - r * .1), (cx + r * .88, cy - r * .1), (cx, cy + r * .9)])
    elif kind == "swirl":
        pts = []
        for i in range(46):
            a = i * 0.42
            rad = r * (0.08 + 0.92 * i / 46)
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        pygame.draw.lines(s, (150, 230, 235), False, pts, lw)
    elif kind == "bolt":
        P(s, (255, 230, 90), [(cx + r * .2, cy - r), (cx - r * .6, cy + r * .1), (cx - r * .05, cy + r * .1), (cx - r * .25, cy + r), (cx + r * .65, cy - r * .2), (cx + r * .05, cy - r * .2)])
    elif kind == "skull":
        C(s, col, cx, int(cy - r * .1), int(r * .75)); R(s, col, int(cx - r * .45), int(cy + r * .3), int(r * .9), int(r * .55))
        C(s, (25, 20, 30), int(cx - r * .3), int(cy - r * .1), max(2, int(r * .2))); C(s, (25, 20, 30), int(cx + r * .3), int(cy - r * .1), max(2, int(r * .2)))
    elif kind == "rock":
        P(s, (150, 150, 160), [(cx - r * .8, cy + r * .5), (cx - r * .6, cy - r * .5), (cx, cy - r * .9), (cx + r * .7, cy - r * .4), (cx + r * .9, cy + r * .4), (cx, cy + r * .8)])
        pygame.draw.line(s, (90, 90, 100), (cx - r * .2, cy - r * .5), (cx, cy + r * .2), 2)
    elif kind == "burst":
        pts = []
        for i in range(16):
            a = i * math.pi / 8
            rad = r if i % 2 == 0 else r * .45
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        P(s, (200, 120, 255), pts)
    elif kind == "potion":
        R(s, (210, 210, 220), int(cx - r * .25), int(cy - r * .9), int(r * .5), int(r * .5))
        C(s, (225, 60, 90), cx, int(cy + r * .3), int(r * .7))
        C(s, (255, 170, 190), int(cx - r * .25), int(cy + r * .1), max(1, int(r * .15)))
    elif kind == "swap":
        g = (110, 230, 120)
        pygame.draw.line(s, g, (cx - r * .8, cy - r * .35), (cx + r * .5, cy - r * .35), lw)
        P(s, g, [(cx + r * .95, cy - r * .35), (cx + r * .35, cy - r * .85), (cx + r * .35, cy + r * .15)])
        pygame.draw.line(s, g, (cx + r * .8, cy + r * .45), (cx - r * .5, cy + r * .45), lw)
        P(s, g, [(cx - r * .95, cy + r * .45), (cx - r * .35, cy - r * .05), (cx - r * .35, cy + r * .95)])
    elif kind == "menu":
        for dy in (-.6, 0, .6):
            pygame.draw.line(s, col, (cx - r * .8, cy + r * dy), (cx + r * .8, cy + r * dy), lw)
    elif kind == "ff":
        P(s, col, [(cx - r * .9, cy - r * .7), (cx - r * .9, cy + r * .7), (cx, cy)])
        P(s, col, [(cx, cy - r * .7), (cx, cy + r * .7), (cx + r * .9, cy)])
    # ---- new icons
    elif kind == "bubble":
        pygame.draw.circle(s, (130, 200, 255), (cx, cy), int(r), lw)
        C(s, (220, 240, 255), int(cx - r * .35), int(cy - r * .35), max(1, int(r * .18)))
    elif kind == "cleave":
        pygame.draw.arc(s, (255, 150, 60), (cx - r, cy - r, r * 2, r * 2), 0.4, 2.8, lw + 2)
        pygame.draw.arc(s, (255, 220, 120), (cx - r * .6, cy - r * .6, r * 1.2, r * 1.2), 0.6, 2.6, lw)
    elif kind == "rage":
        pts = []
        for i in range(16):
            a = i * math.pi / 8
            rad = r if i % 2 == 0 else r * .5
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        P(s, (240, 60, 60), pts)
        C(s, (255, 200, 90), cx, cy, max(2, int(r * .25)))
    elif kind == "snow":
        for i in range(3):
            a = i * math.pi / 3
            pygame.draw.line(s, (190, 235, 255), (cx - math.cos(a) * r, cy - math.sin(a) * r),
                             (cx + math.cos(a) * r, cy + math.sin(a) * r), lw)
    elif kind == "volley":
        for dx in (-.55, 0, .55):
            pygame.draw.line(s, wood, (cx + dx * r - r * .3, cy + r * .8), (cx + dx * r + r * .3, cy - r * .5), lw)
            P(s, col, [(cx + dx * r + r * .35, cy - r * .95), (cx + dx * r + r * .0, cy - r * .45), (cx + dx * r + r * .6, cy - r * .35)])
    elif kind == "mark":
        red = (255, 90, 90)
        pygame.draw.circle(s, red, (cx, cy), int(r), lw)
        pygame.draw.line(s, red, (cx - r * 1.2, cy), (cx - r * .4, cy), lw)
        pygame.draw.line(s, red, (cx + r * .4, cy), (cx + r * 1.2, cy), lw)
        pygame.draw.line(s, red, (cx, cy - r * 1.2), (cx, cy - r * .4), lw)
        pygame.draw.line(s, red, (cx, cy + r * .4), (cx, cy + r * 1.2), lw)
    elif kind == "zzz":
        pts = [(cx - r * .6, cy - r * .6), (cx + r * .6, cy - r * .6), (cx - r * .6, cy + r * .6), (cx + r * .6, cy + r * .6)]
        pygame.draw.lines(s, (190, 170, 255), False, pts, lw)
    elif kind == "star":
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rad = r if i % 2 == 0 else r * .45
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        P(s, (255, 215, 80), pts)


def round_button(surf, center, r, icon, hover=False, disabled=False, badge=None, badge_col=BLUE, selected=False):
    x, y = center
    pygame.draw.circle(surf, (10, 8, 10), (x + 2, y + 4), r + 2)
    pygame.draw.circle(surf, (40, 38, 44), (x, y), r)
    pygame.draw.circle(surf, (66, 64, 72), (x, y - 2), r - 4)
    pygame.draw.circle(surf, (28, 26, 32), (x, y + 2), r - 6)
    ring = GOLD if (hover or selected) else (200, 204, 212)
    pygame.draw.circle(surf, ring, (x, y), r, 3)
    draw_icon(surf, icon, x, y, int(r * .52))
    if disabled:
        ov = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.circle(ov, (0, 0, 0, 150), (r, r), r)
        surf.blit(ov, (x - r, y - r))
    if badge is not None:
        bx, by = int(x + r * .72), int(y + r * .72)
        pygame.draw.circle(surf, (15, 12, 16), (bx, by), 11)
        pygame.draw.circle(surf, badge_col, (bx, by), 10)
        txt(surf, badge, F_XS, WHITE, (bx, by), "center", shadow=False)


# =============================================================================
#  BACKGROUND, LIGHTING
# =============================================================================
def make_background():
    rnd = random.Random(7)
    bg = pygame.Surface((W, H))
    wall_h = 245
    bg.fill((24, 26, 36))
    by, row = 0, 0
    while by < wall_h:
        bx = -36 if row % 2 else 0
        while bx < W:
            sh = rnd.randint(-6, 8)
            pygame.draw.rect(bg, (44 + sh, 48 + sh, 62 + sh), (bx + 2, by + 2, 70, 31), border_radius=3)
            bx += 72
        by += 34
        row += 1
    pygame.draw.rect(bg, (9, 10, 15), (250, 76, 190, wall_h - 76))
    pygame.draw.ellipse(bg, (9, 10, 15), (250, 32, 190, 90))
    for px in (230, 440):
        pygame.draw.rect(bg, (72, 78, 96), (px, 62, 22, wall_h - 62))
        pygame.draw.rect(bg, (38, 42, 56), (px, 62, 22, wall_h - 62), 3)
    pygame.draw.arc(bg, (72, 78, 96), (240, 26, 210, 104), 0, math.pi, 12)
    pygame.draw.rect(bg, (90, 98, 114), (0, wall_h - 6, W, 12))
    pygame.draw.rect(bg, (36, 40, 52), (0, wall_h + 6, W, 8))
    pygame.draw.rect(bg, (38, 44, 56), (0, wall_h + 12, W, H))
    y = wall_h + 12
    while y < H:
        rh = int(46 + (y - wall_h) * 0.12)
        x = -rnd.randint(0, 80)
        while x < W:
            rw = rnd.randint(int(rh * 1.3), int(rh * 2.6))
            sh = rnd.randint(-10, 10)
            pygame.draw.rect(bg, (88 + sh, 100 + sh, 117 + sh), (x + 2, y + 2, rw - 4, rh - 4), border_radius=10)
            pygame.draw.rect(bg, (112 + sh, 126 + sh, 142 + sh), (x + 8, y + 4, rw - 16, 4), border_radius=3)
            x += rw
        y += rh
    rune = (122, 144, 168)
    pygame.draw.ellipse(bg, rune, (540, 300, 420, 240), 5)
    pygame.draw.ellipse(bg, rune, (590, 330, 320, 180), 3)
    for i in range(12):
        a = i * math.tau / 12
        p1 = (750 + math.cos(a) * 210, 420 + math.sin(a) * 120)
        p2 = (750 + math.cos(a) * 160, 420 + math.sin(a) * 90)
        pygame.draw.line(bg, rune, p1, p2, 3)
    return bg


def bake_light(bg):
    """Multiply a warm light map (torch + glowing rune circle) into the background once."""
    sw, sh = 48, 36
    small = pygame.Surface((sw, sh))
    for x in range(sw):
        for y in range(sh):
            px, py = (x + .5) * W / sw, (y + .5) * H / sh
            t = max(0, 1 - math.hypot(px - 468, py - 120) / 600) ** 1.4
            r_ = max(0, 1 - math.hypot(px - 750, (py - 420) * 1.7) / 290) ** 1.4
            col = (min(255, 150 + 105 * t + 40 * r_), min(255, 154 + 90 * t + 20 * r_), min(255, 182 + 50 * t + 70 * r_))
            small.set_at((x, y), tuple(int(c) for c in col))
    big = pygame.transform.smoothscale(small, (W, H))
    bg.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    return bg


def make_vignette():
    small = pygame.Surface((96, 72), pygame.SRCALPHA)
    for x in range(96):
        for y in range(72):
            d = math.hypot((x - 48) / 48, (y - 36) / 36)
            small.set_at((x, y), (0, 0, 0, max(0, min(255, int((d - 0.55) * 330)))))
    return pygame.transform.smoothscale(small, (W, H))


_glow_base = {}


def glow_surf(col, r):
    """Soft additive glow (blit with BLEND_RGB_ADD). Cached per colour, scaled to radius r."""
    col = tuple(col)
    if col not in _glow_base:
        n = 96
        g = pygame.Surface((n, n))
        for x in range(n):
            for y in range(n):
                d = math.hypot(x - n / 2 + .5, y - n / 2 + .5) / (n / 2)
                if d < 1:
                    a = (1 - d) ** 2 * .75
                    g.set_at((x, y), (int(col[0] * a), int(col[1] * a), int(col[2] * a)))
        _glow_base[col] = g
    r = max(6, int(r))
    return pygame.transform.smoothscale(_glow_base[col], (r * 2, r * 2))


BACKGROUND = bake_light(make_background())
VIGNETTE = make_vignette()
HERO_SLOTS = [V(345, 345), V(325, 480), V(150, 410)]
FOE_SLOTS = [V(625, 345), V(645, 480), V(815, 410)]


def slot_pos(team, slot):
    return (HERO_SLOTS if team == "hero" else FOE_SLOTS)[slot].copy()


def draw_torch(surf, t):
    tx, ty = 468, 112
    f = math.sin(t * 11) * 3 + math.sin(t * 7.3) * 2
    g = glow_surf((255, 170, 70), 150 + f * 4)
    surf.blit(g, (tx - g.get_width() // 2, ty - 20 - g.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.rect(surf, (30, 26, 28), (tx - 4, ty, 8, 22))
    pygame.draw.polygon(surf, (50, 44, 48), [(tx - 12, ty), (tx + 12, ty), (tx + 7, ty + 12), (tx - 7, ty + 12)])
    pygame.draw.polygon(surf, (240, 110, 30), [(tx - 9, ty), (tx - 4 + f * .3, ty - 22), (tx + f, ty - 34 - f), (tx + 5 + f * .3, ty - 20), (tx + 9, ty)])
    pygame.draw.polygon(surf, (255, 200, 80), [(tx - 5, ty), (tx + f * .2, ty - 22), (tx + 5, ty)])


# =============================================================================
#  GAME DATA
# =============================================================================
class Skill:
    def __init__(self, name, icon, desc, target="enemy", power=0.0, mp=0, focus=0, melee=False,
                 heal=0.0, effects=None, ignore_def=False, cooldown=0, ai=None, weight=1,
                 color=(255, 255, 255), proj=None, drain=0.0, special=None,
                 hits=1, hp_cost=0.0, shield=0, extra_turn=False, element=None, spell=False, focus_gain=0):
        for k, v in list(locals().items()):
            if k != "self":
                setattr(self, k, v)
        self.effects = effects or {}


TARGET_TEXT = {"enemy": "One enemy", "enemies": "All enemies", "ally": "One ally", "allies": "All allies",
               "self": "Self", "ally_other": "Another ally", "dead_ally": "A fallen ally",
               "front": "Enemy front row", "random": "Random enemies"}

# ----- base hero skills
S_SOUR = Skill("Sour Note", "note", "A jarring chord that hurts one enemy. Ranged.", power=1.0, proj="note", color=(255, 230, 120))
S_HEAL = Skill("Healing Song", "heart", "Restore 22 HP to one ally.", target="ally", heal=22, mp=8, color=(120, 255, 150), element="holy")
S_HYMN = Skill("Battle Hymn", "swirl", "SPECIAL: the whole party gains +30% attack for 3 turns.", target="allies", effects={"atk_up": 3}, focus=50, color=(150, 230, 235))
S_HAMMER = Skill("Hammer Blow", "hammer", "A crushing strike. Melee: hits the front row only.", power=1.1, melee=True, color=(255, 210, 140))
S_BASH = Skill("Shield Bash", "shield", "Melee hit with a 70% chance to stun the target.", power=0.8, mp=6, melee=True, effects={"stun": (1, 0.7)}, color=(180, 200, 255))
S_QUAKE = Skill("Earthquake", "quake", "SPECIAL: shake the ground, hurting ALL enemies.", target="enemies", power=0.9, focus=50, color=(200, 170, 120), element="earth")
S_SHOT = Skill("Quick Shot", "arrow", "A swift arrow. Ranged: can hit any row.", power=1.0, proj="arrow", color=(255, 240, 200))
S_POISON = Skill("Poison Arrow", "drop", "Poisons the target: 4 damage per turn for 3 turns.", power=0.6, mp=6, proj="arrow", effects={"poison": (3, 4)}, color=(120, 230, 120), element="nature")
S_DEADEYE = Skill("Deadeye", "target", "SPECIAL: a huge shot that ignores armor.", power=2.3, focus=50, proj="arrow", ignore_def=True, color=(255, 120, 90))

# ----- NEW signature spells (the 4th skill - chosen in the party creator)
S_BULWARK = Skill("Bulwark", "shield", "Raise a 24-point shield on yourself and TAUNT: enemies must target you for 2 turns.",
                  target="self", mp=8, shield=24, effects={"taunt": 2}, element="holy", spell=True, color=(170, 200, 255))
S_CLEAVE = Skill("Flame Cleave", "cleave", "Sweep the enemy FRONT row with fire. Burns for 5 damage x 3 turns. Fire + poison = Toxic Blaze!",
                 target="front", power=0.85, mp=10, effects={"burn": (3, 5)}, element="fire", spell=True, color=(255, 150, 60))
S_RAGE = Skill("Blood Rage", "rage", "Sacrifice 15% max HP: +50% attack for 3 turns, but you take 20% more damage.",
               target="self", mp=6, hp_cost=0.15, effects={"rage": 3}, element="fire", spell=True, color=(255, 80, 80))
S_FROST = Skill("Frost Arrow", "snow", "Ice shot. Chills (slows) for 3 turns, 30% to FREEZE: frozen enemies skip a turn and take +30% damage. Ice + burn = Steam Burst.",
                power=0.9, mp=7, proj="arrow", effects={"chill": 3, "freeze": (1, 0.3)}, element="ice", spell=True, color=(170, 225, 255))
S_VOLLEY = Skill("Arrow Volley", "volley", "Fire 3 arrows at random enemies, 0.55x damage each.",
                 target="random", power=0.55, hits=3, mp=9, proj="arrow", spell=True, color=(255, 240, 200))
S_MARK = Skill("Hunter's Mark", "mark", "Mark an enemy: it takes +40% damage from everyone for 3 turns. Gain +25 Focus.",
               mp=6, effects={"mark": 3}, focus_gain=25, element="shadow", spell=True, color=(255, 90, 90))
S_LULL = Skill("Lullaby", "zzz", "Put all enemies to sleep (65% each, bosses 33%). Sleepers skip turns until they are hit.",
               target="enemies", mp=12, effects={"sleep": (2, 0.65)}, element="arcane", spell=True, color=(190, 170, 255))
S_AEGIS = Skill("Aegis Chorus", "bubble", "Grant the whole party a damage-absorbing shield.",
                target="allies", mp=14, shield=14, element="holy", spell=True, color=(150, 215, 255))
S_ENCORE = Skill("Encore!", "star", "Inspire another ally: they immediately take an EXTRA turn.",
                 target="ally_other", mp=16, extra_turn=True, element="holy", spell=True, color=(255, 215, 80))

# ----- enemy skills
S_SLASH = Skill("Slash", "sword", "", power=1.0, melee=True, weight=3, color=(220, 220, 230))
S_RAISE = Skill("Raise Shield", "shield", "", target="self", effects={"def_up": 3}, cooldown=4, ai="buff_self", color=(170, 190, 255))
S_BONE = Skill("Bone Bolt", "bolt", "", power=1.0, proj="bolt", weight=3, color=(160, 255, 220))
S_MEND = Skill("Mend Bones", "heart", "", target="ally", heal=16, ai="heal", color=(120, 255, 150))
S_HEX = Skill("Hex", "skull", "", power=0.4, proj="bolt", effects={"atk_down": 3}, cooldown=3, weight=2, color=(230, 100, 230), element="shadow")
S_SLAM = Skill("Slam", "hammer", "", power=1.2, melee=True, weight=3, effects={"stun": (1, 0.35)}, color=(230, 200, 150))
S_HARDEN = Skill("Harden", "shield", "", target="self", effects={"def_up": 3}, cooldown=4, ai="buff_self", color=(190, 190, 210))
S_ROCK = Skill("Boulder Toss", "rock", "", power=0.9, proj="orb", weight=2, color=(170, 170, 180))
S_DRAIN = Skill("Soul Drain", "skull", "", power=1.0, proj="bolt", drain=0.6, weight=3, color=(120, 255, 170), element="shadow")
S_NOVA = Skill("Death Nova", "burst", "", target="enemies", power=0.55, cooldown=3, weight=3, color=(200, 120, 255), element="shadow")
S_RAISEDEAD = Skill("Raise Dead", "swirl", "", target="dead_ally", heal=0.45, cooldown=4, ai="revive", color=(120, 255, 160))
S_FROSTBOLT = Skill("Frost Bolt", "snow", "", power=0.9, proj="bolt", effects={"chill": 3}, weight=2, color=(150, 220, 255), element="ice")
S_WARD = Skill("Bone Ward", "bubble", "", target="self", shield=26, cooldown=4, ai="shield", color=(190, 230, 255))

SPECIALS = {
    "defend": Skill("Defend", "shield", "Brace: take 50% less damage until your next turn. Restores 4 MP.", target="self", special="defend"),
    "potion": Skill("Healing Potion", "potion", "Heal an ally for 40% of their max HP. Shared stock.", target="ally", special="potion"),
    "swap": Skill("Swap Places", "swap", "Trade formation slots with an ally (uses your turn). The front row takes melee hits.", target="ally_other", special="swap"),
}

HEROES = [
    dict(name="Brom", role="Warrior", sprite="dwarf", hp=70, mp=18, atk=11, df=3, spd=4, slot=0, skills=[S_HAMMER, S_BASH, S_QUAKE]),
    dict(name="Lyra", role="Ranger", sprite="ranger", hp=52, mp=22, atk=10, df=1, spd=9, slot=1, skills=[S_SHOT, S_POISON, S_DEADEYE]),
    dict(name="Pod", role="Bard", sprite="bard", hp=44, mp=30, atk=8, df=1, spd=7, slot=2, skills=[S_SOUR, S_HEAL, S_HYMN]),
]
SPELLS = [[S_BULWARK, S_CLEAVE, S_RAGE], [S_FROST, S_VOLLEY, S_MARK], [S_LULL, S_AEGIS, S_ENCORE]]

FOE_T = {
    "skeleton": dict(name="Skeleton", sprite="skeleton", hp=38, mp=99, atk=8, df=2, spd=5, skills=[S_SLASH, S_RAISE]),
    "skelmage": dict(name="Bone Mage", sprite="skelmage", hp=30, mp=99, atk=8, df=0, spd=6, skills=[S_BONE, S_MEND, S_FROSTBOLT]),
    "necro": dict(name="Mordo", sprite="necro", hp=95, mp=99, atk=9, df=1, spd=6, boss=True, skills=[S_BONE, S_HEX, S_MEND, S_WARD]),
    "golem": dict(name="Grumlock", sprite="golem", hp=150, mp=99, atk=11, df=4, spd=3, boss=True, skills=[S_SLAM, S_HARDEN, S_ROCK]),
    "lich": dict(name="Vexar", sprite="lich", hp=190, mp=99, atk=11, df=2, spd=7, boss=True, skills=[S_DRAIN, S_NOVA, S_RAISEDEAD]),
}
FLOORS = [
    dict(name="The Forgotten Crypt", boss="Mordo the Necromancer", enemies=[("skeleton", 0), ("skeleton", 1), ("necro", 2)]),
    dict(name="The Sunken Vault", boss="Grumlock the Stone Golem", enemies=[("golem", 0), ("skeleton", 1), ("skelmage", 2)]),
    dict(name="The Throne of Bone", boss="Vexar the Lich King", enemies=[("skeleton", 0), ("skeleton", 1), ("lich", 2)]),
]


# ----- talents (chosen in the party creator)
def tal_vit(u): u.max_hp += 12; u.hp += 12; u.hp_disp = u.hp
def tal_might(u): u.atk += 2
def tal_arcana(u): u.max_mp += 8; u.mp += 8; u.spellpow += 0.2
def tal_swift(u): u.spd += 2
def tal_guard(u): u.df += 2
def tal_fury(u): u.focus = 70


TALENTS = [("Vitality", "+12 max HP", tal_vit), ("Might", "+2 attack", tal_might),
           ("Arcana", "+8 MP, spells +20%", tal_arcana), ("Swiftness", "+2 speed", tal_swift),
           ("Ironhide", "+2 defense", tal_guard), ("Fury", "start with 70 Focus", tal_fury)]


# ----- perks (chosen after each boss)
def perk_hp(g):
    for h in g.heroes:
        h.max_hp += 8
        h.hp += 8


def perk_atk(g):
    for h in g.heroes:
        h.atk += 2


def perk_mp(g):
    for h in g.heroes:
        h.max_mp += 6
        h.mp += 6


def perk_spd(g):
    for h in g.heroes:
        h.spd += 1


def perk_pot(g):
    g.potions += 2


def perk_def(g):
    for h in g.heroes:
        h.df += 1


def perk_spell(g):
    for h in g.heroes:
        h.spellpow += 0.2


def perk_vamp(g):
    for h in g.heroes:
        h.lifesteal += 0.12


PERKS = [("Iron Will", "+8 max HP for everyone", perk_hp), ("Sharpened Steel", "+2 attack for everyone", perk_atk),
         ("Arcane Flow", "+6 max MP for everyone", perk_mp), ("Quick Feet", "+1 speed for everyone", perk_spd),
         ("Medic's Pack", "+2 healing potions", perk_pot), ("Thick Skin", "+1 defense for everyone", perk_def),
         ("Spellweaver", "+20% spell power for everyone", perk_spell),
         ("Vampiric Touch", "Heal 12% of damage dealt", perk_vamp)]

STAT_ICONS = {"stun": ("Z", (255, 230, 90)), "freeze": ("F", (150, 220, 255)), "sleep": ("S", (190, 170, 255)),
              "poison": ("P", (120, 230, 120)), "burn": ("B", (255, 140, 40)), "chill": ("C", (140, 200, 255)),
              "mark": ("M", (255, 90, 90)), "taunt": ("T", (255, 170, 90)), "rage": ("R", (255, 80, 80)),
              "atk_up": ("+A", (255, 190, 90)), "atk_down": ("-A", (230, 120, 230)), "def_up": ("+D", (150, 190, 255))}
LABELS = {"atk_up": ("Attack up", (150, 230, 255)), "atk_down": ("Attack down", (230, 120, 230)),
          "def_up": ("Defense up", (150, 190, 255)), "chill": ("Chilled", (140, 200, 255)),
          "mark": ("Marked!", (255, 90, 90)), "taunt": ("Taunt!", (255, 170, 90)), "rage": ("RAGE!", (255, 80, 80)),
          "poison": ("Poisoned", (120, 230, 120)), "burn": ("Burning", (255, 150, 50)),
          "stun": ("Stunned!", (255, 230, 90)), "freeze": ("Frozen!", (150, 220, 255)), "sleep": ("Asleep", (190, 170, 255))}


def default_cfg():
    return [dict(name="Brom", skin=0, outfit=7, acc=0, talent=0, spell=0),
            dict(name="Lyra", skin=1, outfit=2, acc=0, talent=3, spell=0),
            dict(name="Pod", skin=0, outfit=0, acc=0, talent=2, spell=0)]


def cfg_look(c):
    return (SKINS[c["skin"]], OUTFITS[c["outfit"]][1], c["acc"])


def make_hero(i, c):
    t = dict(HEROES[i])
    t["name"] = c["name"].strip() or t["name"]
    t["skills"] = list(t["skills"]) + [SPELLS[i][c["spell"]]]
    u = Unit(t, "hero", t["slot"])
    u.look = cfg_look(c)
    TALENTS[c["talent"]][2](u)
    return u


# =============================================================================
#  UNITS / EFFECTS
# =============================================================================
def espd(u):
    return u.spd - (3 if "chill" in u.status else 0)


class Unit:
    def __init__(self, t, team, slot, scale=1.0):
        self.name, self.sprite, self.team, self.slot = t["name"], t["sprite"], team, slot
        self.max_hp = int(t["hp"] * scale)
        self.hp = self.max_hp
        self.hp_disp = float(self.hp)
        self.max_mp = t.get("mp", 0)
        self.mp = self.max_mp
        self.atk = round(t["atk"] * (1 + (scale - 1) * 0.6))
        self.df, self.spd = t["df"], t["spd"]
        self.skills = t["skills"]
        self.boss = t.get("boss", False)
        self.focus = 30 if team == "hero" else 0
        self.pos = slot_pos(team, slot)
        self.alive = True
        self.fade = 1.0
        self.look = None
        self.spellpow = 1.0
        self.lifesteal = 0.0
        self.reset_state()

    def reset_state(self):
        self.status, self.cd = {}, {}
        self.guard = False
        self.off = V(0, 0)
        self.anim = None
        self.flash = self.shake = 0.0
        self.t = random.random() * 6

    def rect(self):
        sp = SPRITES[self.sprite]
        sc = sp["scale"]
        w, h = 30 * sc * 0.8, (sp["feet"] - sp["top"]) * sc
        return pygame.Rect(self.pos.x + self.off.x - w / 2, self.pos.y - h, w, h)

    def center(self):
        r = self.rect()
        return V(r.centerx, r.centery)

    def top_y(self):
        sp = SPRITES[self.sprite]
        return self.pos.y + self.off.y - (sp["feet"] - sp["top"]) * sp["scale"]

    def update(self, dt):
        self.t += dt
        self.pos += (slot_pos(self.team, self.slot) - self.pos) * min(1.0, 7 * dt)
        self.flash = max(0, self.flash - dt)
        self.shake = max(0, self.shake - dt)
        self.hp_disp = max(float(self.hp), self.hp_disp - self.max_hp * 0.5 * dt)
        if self.anim:
            a = self.anim
            a["t"] += dt
            self.off = a["vec"] * math.sin(math.pi * min(1, a["t"] / a["dur"]))
            if a["t"] >= a["dur"]:
                self.anim, self.off = None, V(0, 0)
        if not self.alive and self.fade > 0:
            self.fade = max(0, self.fade - dt * 1.6)

    def draw(self, surf):
        if not self.alive and self.fade <= 0:
            return
        sp = SPRITES[self.sprite]
        flash = self.flash > 0 and int(self.flash * 30) % 2 == 0
        tint = None
        if self.alive:
            if "freeze" in self.status:
                tint = "frost"
            elif "sleep" in self.status:
                tint = "dark"
            elif "rage" in self.status:
                tint = "rage"
        img = sprite_img(self.sprite, flip=(self.team == "foe"), flash=flash, look=self.look, tint=tint)
        bob = math.sin(self.t * 2.6) * 2 if self.alive else (1 - self.fade) * 14
        sx = math.sin(self.t * 90) * 4 if self.shake > 0 else 0
        x = self.pos.x + self.off.x + sx
        y = self.pos.y + self.off.y + bob
        sh = pygame.Surface((90, 24), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 90), (0, 0, 90, 24))
        surf.blit(sh, (self.pos.x - 45, self.pos.y - 14))
        if self.fade < 1:
            img = img.copy()
            img.set_alpha(int(255 * self.fade))
        surf.blit(img, (x - img.get_width() / 2, y - sp["feet"] * sp["scale"]))


class Proj:
    def __init__(self, a, b, kind, col, dur):
        self.a, self.b, self.kind, self.col, self.dur, self.t = V(a), V(b), kind, col, dur, 0.0

    @property
    def pos(self):
        return self.a.lerp(self.b, min(1, self.t / self.dur))

    def draw(self, s):
        p = self.pos
        d = safe_dir(self.b - self.a)
        if self.kind == "arrow":
            pygame.draw.line(s, (200, 150, 90), p - d * 26, p, 3)
            P(s, (230, 230, 240), [p + d * 8, p - d * 2 + V(-d.y, d.x) * 5, p - d * 2 - V(-d.y, d.x) * 5])
        elif self.kind == "note":
            pygame.draw.ellipse(s, self.col, (p.x - 7, p.y - 4, 12, 9))
            pygame.draw.line(s, self.col, (p.x + 4, p.y), (p.x + 4, p.y - 18), 3)
            pygame.draw.line(s, self.col, (p.x + 4, p.y - 18), (p.x + 12, p.y - 12), 3)
        elif self.kind == "orb":
            C(s, (110, 110, 120), int(p.x), int(p.y), 12)
            C(s, (160, 160, 172), int(p.x - 3), int(p.y - 3), 6)
        else:
            C(s, self.col, int(p.x), int(p.y), 11)
            C(s, (255, 255, 255), int(p.x), int(p.y), 5)
            for i in range(1, 4):
                C(s, self.col, int(p.x - d.x * i * 9), int(p.y - d.y * i * 9), 9 - i * 2)


def safe_dir(v):
    return v.normalize() if v.length() > 0.01 else V(1, 0)


# =============================================================================
#  THE GAME
# =============================================================================
class Game:
    def __init__(self):
        self.t = 0.0
        self.paused = False
        self.fast = False
        self.cfg = default_cfg()
        self.edit_idx = None
        self.ui = []
        self.menu_rects = {}
        self.layer = pygame.Surface((W, H), pygame.SRCALPHA)
        self.motes = [[random.uniform(0, W), random.uniform(0, H), random.uniform(-6, 6), random.uniform(-12, -2),
                       random.random() * 6, random.choice((1, 2, 2, 3))] for _ in range(34)]
        self.embers = []
        self.new_run()
        self.state = "title"

    # ------------------------------------------------------------------ setup
    def new_run(self):
        self.floor = 0
        self.potions = 3
        self.heroes = [make_hero(i, c) for i, c in enumerate(self.cfg)]
        self.start_floor()

    def start_floor(self):
        fl = FLOORS[self.floor]
        scale = 1 + 0.2 * self.floor
        foes = []
        for key, slot in fl["enemies"]:
            t = FOE_T[key]
            foes.append(Unit(t, "foe", slot, 1.0 if t.get("boss") else scale))
        self.units = self.heroes + foes
        for h in self.heroes:
            h.reset_state()
            h.fade = 1.0 if h.alive else 0
            h.hp_disp = float(h.hp)
            h.pos = slot_pos("hero", h.slot) - V(380, 0)
        for f in foes:
            f.pos += V(380, 0)
        self.queue, self.current, self.round = [], None, 0
        self.texts, self.parts, self.projs, self.fxs = [], [], [], []
        self.pending, self.script, self.after = None, None, None
        self.shake, self.banner, self.banner_t = 0.0, "", 0.0
        self.hitstop = 0.0
        self.cine, self.cine_text, self.cine_col = 0.0, "", WHITE
        self.flash_t, self.flash_dur, self.flash_col, self.flash_a = 0.0, 0.1, WHITE, 0
        self.intro_t = 2.6
        self.phase, self.timer, self.after = "wait", 2.6, self.next_turn
        self.tip = None
        self.state = "battle"

    # ---------------------------------------------------------------- helpers
    def living(self, team):
        return [u for u in self.units if u.team == team and u.alive]

    def enemies_of(self, u):
        return self.living("foe" if u.team == "hero" else "hero")

    def say(self, s, dur=1.8):
        self.banner, self.banner_t = s, dur

    def popup(self, pos, s, col, size=22):
        self.texts.append(dict(s=s, p=V(pos), col=col, t=0.0, size=size))

    def spark(self, pos, col, n=10, spd=140, grav=380, shape=0, life=(.35, .7), size=(3, 6)):
        for _ in range(n):
            a = random.random() * math.tau
            v = random.uniform(.3, 1) * spd
            self.parts.append([pos[0], pos[1], math.cos(a) * v, math.sin(a) * v - (40 if grav > 0 else 0), 0.0,
                               random.uniform(*life), col, random.randint(*size), grav, shape])

    def burst(self, pos, col, n=14, spd=160):
        self.spark(pos, col, n, spd)

    def fx(self, kind, pos, col, dur=0.4, **kw):
        self.fxs.append(dict(kind=kind, p=V(pos), col=tuple(col), t=0.0, dur=dur, **kw))

    def screen_flash(self, col, dur=0.2, alpha=120):
        self.flash_col, self.flash_dur, self.flash_t, self.flash_a = col, dur, dur, alpha

    def elem_fx(self, el, pos):
        pos = V(pos)
        if el == "fire":
            self.spark(pos, (255, 140, 40), 16, 150, grav=-200, size=(3, 7))
            self.spark(pos, (255, 220, 90), 8, 110, grav=-260, size=(2, 4))
            self.fx("glow", pos, (255, 140, 50), dur=.45, r=90)
            self.fx("ring", pos + V(0, 30), (255, 160, 60), dur=.4, r0=8, r1=60)
        elif el == "ice":
            self.spark(pos, (190, 235, 255), 14, 210, grav=320, shape=1, size=(3, 6))
            self.fx("glow", pos, (120, 200, 255), dur=.4, r=80)
            self.fx("ring", pos + V(0, 30), (190, 235, 255), dur=.4, r0=8, r1=55)
        elif el == "holy":
            self.spark(pos, (255, 240, 160), 14, 80, grav=-120, shape=2, life=(.5, .9))
            self.fx("pillar", pos + V(0, 40), (255, 240, 160), dur=.6, w=44)
            self.fx("glow", pos, (255, 240, 160), dur=.5, r=80)
        elif el == "nature":
            self.spark(pos, (110, 230, 120), 14, 90, grav=-90, life=(.5, 1.0), size=(3, 6))
            self.fx("glow", pos, (90, 220, 110), dur=.4, r=70)
        elif el == "shadow":
            self.spark(pos, (190, 100, 230), 14, 110, grav=-60, life=(.5, .9))
            self.fx("glow", pos, (160, 70, 220), dur=.5, r=85)
            self.fx("ring", pos + V(0, 30), (190, 100, 230), dur=.5, r0=8, r1=64)
        elif el == "earth":
            self.spark(pos, (170, 140, 100), 14, 180, grav=520, shape=1, size=(3, 7))
            self.fx("ring", pos + V(0, 34), (200, 170, 120), dur=.55, r0=10, r1=90)
        elif el == "arcane":
            self.spark(pos, (190, 170, 255), 12, 110, grav=-80, shape=2, life=(.5, .9))
            self.fx("glow", pos, (170, 150, 255), dur=.5, r=80)
            self.fx("ring", pos + V(0, 30), (190, 170, 255), dur=.5, r0=8, r1=60)
        else:
            self.fx("glow", pos, (255, 240, 200), dur=.3, r=65)

    def cast_fx(self, user, s):
        self.fx("ring", user.pos + V(0, -6), s.color, dur=.6, r0=14, r1=78)
        self.fx("glow", user.center(), s.color, dur=.5, r=90)
        self.spark(user.center(), s.color, 10, 90, grav=-120, shape=2)

    def order(self):
        return sorted(self.living("hero") + self.living("foe"), key=lambda u: (-espd(u), u.team != "hero", self.units.index(u)))

    def upcoming(self, n=8):
        res = [self.current] if self.current and self.current.alive else []
        res += [u for u in self.queue if u.alive]
        o = self.order()
        while o and len(res) < n:
            res += o
        return res[:n]

    def usable(self, u, s):
        if s.hp_cost and u.hp <= u.max_hp * s.hp_cost + 1:
            return False
        return u.mp >= s.mp and u.focus >= s.focus and u.cd.get(s.name, 0) <= 0

    def front_targets(self, user):
        opp = self.enemies_of(user)
        return [u for u in opp if u.slot < 2] or opp

    def valid_targets(self, user, s):
        mine = self.living(user.team)
        opp = self.enemies_of(user)
        if s.target == "enemy":
            if s.melee:
                front = [u for u in opp if u.slot < 2]
                if front:
                    return front
            return opp
        if s.target == "ally":
            return mine
        if s.target == "ally_other":
            return [u for u in mine if u is not user]
        if s.target == "dead_ally":
            return [u for u in self.units if u.team == user.team and not u.alive and not u.boss]
        return []

    # --------------------------------------------------------------- turn flow
    def check_end(self):
        if not self.living("foe"):
            self.phase, self.timer, self.after = "victory", 1.8, self.on_victory
            self.say("VICTORY!", 3)
            return True
        if not self.living("hero"):
            self.phase, self.timer, self.after = "victory", 1.8, self.on_defeat
            self.say("Your party has fallen...", 3)
            return True
        return False

    def next_turn(self):
        if self.check_end():
            return
        while True:
            if not self.queue:
                self.queue = self.order()
                self.round += 1
            u = self.queue.pop(0)
            if u.alive:
                break
        self.current = u
        self.start_turn(u)

    def start_turn(self, u):
        u.guard = False
        for k in ("atk_up", "atk_down", "def_up", "chill", "mark", "taunt", "rage"):
            if k in u.status:
                u.status[k] -= 1
                if u.status[k] <= 0:
                    del u.status[k]
        for k in list(u.cd):
            u.cd[k] = max(0, u.cd[k] - 1)
        for k, col in (("poison", (120, 230, 120)), ("burn", (255, 140, 40))):
            if k in u.status and u.alive:
                turns, dmg = u.status[k]
                self.damage_unit(u, dmg, col, quiet=True)
                if turns - 1 <= 0:
                    u.status.pop(k, None)
                elif u.alive:
                    u.status[k] = (turns - 1, dmg)
        if not u.alive:
            self.phase, self.timer, self.after = "wait", 0.9, self.next_turn
            return
        for k in ("stun", "freeze", "sleep"):
            if k in u.status:
                u.status[k] -= 1
                if u.status[k] <= 0:
                    del u.status[k]
                lab, col = LABELS[k]
                self.popup(u.center() + V(0, -60), lab if k != "sleep" else "Zzz...", col)
                self.phase, self.timer, self.after = "wait", 1.0, self.next_turn
                return
        if u.team == "hero":
            self.phase = "choose"
        else:
            self.phase, self.timer = "foe_think", 0.8

    def on_victory(self):
        if self.floor >= len(FLOORS) - 1:
            self.state = "win"
        else:
            self.perks = random.sample(PERKS, 3)
            self.state = "reward"

    def on_defeat(self):
        self.state = "gameover"

    def finish_action(self):
        self.script, self.pending = None, None
        self.phase, self.timer, self.after = "wait", 0.35, self.next_turn

    # ---------------------------------------------------------------- combat
    def calc(self, user, tgt, s):
        atk = user.atk * (1.3 if "atk_up" in user.status else 1) * (0.7 if "atk_down" in user.status else 1) \
            * (1.5 if "rage" in user.status else 1)
        df = 0 if s.ignore_def else tgt.df * (1.6 if "def_up" in tgt.status else 1)
        dmg = max(1, round(atk * s.power * random.uniform(.9, 1.1) - df))
        if s.spell:
            dmg = round(dmg * user.spellpow)
        crit = random.random() < 0.1
        if crit:
            dmg = round(dmg * 1.5)
        if tgt.guard:
            dmg = max(1, dmg // 2)
        if "mark" in tgt.status:
            dmg = round(dmg * 1.4)
        if "freeze" in tgt.status:
            dmg = round(dmg * 1.3)
        if "rage" in tgt.status:
            dmg = round(dmg * 1.2)
        return max(1, dmg), crit

    def damage_unit(self, u, dmg, col=RED, crit=False, quiet=False):
        sh = u.status.get("shield", 0)
        if sh > 0:
            ab = min(sh, dmg)
            dmg -= ab
            sh -= ab
            if sh <= 0:
                u.status.pop("shield", None)
                self.popup(u.center() + V(0, -75), "Shield broke!", (150, 210, 255), 20)
                self.burst(u.center(), (150, 210, 255), 16, 200)
                sfx("shield")
            else:
                u.status["shield"] = sh
            if ab:
                self.popup(u.center() + V(random.randint(-10, 10), -50), f"({ab})", (150, 210, 255), 20)
            u.flash = 0.12
            if dmg <= 0:
                return
        u.hp -= dmg
        u.flash = 0.25
        u.shake = 0.2
        if not quiet:
            self.shake = max(self.shake, 0.18 if not crit else 0.3)
            self.hitstop = max(self.hitstop, 0.09 if crit else 0.03)
            if crit:
                self.screen_flash((255, 240, 200), 0.18, 90)
            if u.team == "hero":
                u.focus = min(100, u.focus + 12)
            if "sleep" in u.status:
                del u.status["sleep"]
                self.popup(u.center() + V(0, -80), "Woke up!", (255, 230, 150), 18)
        self.popup(u.center() + V(random.randint(-10, 10), -50), ("CRIT " if crit else "") + str(dmg),
                   (255, 220, 60) if crit else col, 30 if crit else 24)
        self.burst(u.center(), col, 8, 120)
        if u.hp <= 0:
            u.hp = 0
            u.alive = False
            u.fade = 1.0
            u.status = {}
            self.burst(u.center(), (230, 230, 240), 26, 220)
            self.spark(u.center(), (200, 220, 255), 18, 60, grav=-160, life=(.7, 1.3), size=(2, 5))
            self.fx("ring", u.pos, (230, 230, 240), dur=.6, r0=10, r1=90)
            self.hitstop = max(self.hitstop, 0.12)
            sfx("death")

    def heal_unit(self, u, amt):
        amt = min(amt, u.max_hp - u.hp)
        u.hp += amt
        self.popup(u.center() + V(0, -50), f"+{amt}", GREEN, 24)
        self.burst(u.center(), (120, 255, 150), 12, 90)
        self.spark(u.center(), (140, 255, 170), 8, 60, grav=-130, shape=2, life=(.5, .9))
        self.fx("pillar", u.pos + V(0, 6), (120, 255, 150), dur=.55, w=40)
        sfx("heal")

    def add_shield(self, u, amt):
        u.status["shield"] = min(u.max_hp, u.status.get("shield", 0) + amt)
        self.popup(u.center() + V(0, -60), f"+{amt} Shield", (150, 210, 255), 20)
        self.fx("ring", u.pos + V(0, -8), (150, 210, 255), dur=.5, r0=14, r1=64)
        self.fx("glow", u.center(), (130, 200, 255), dur=.5, r=85)
        sfx("shield")

    def apply_effects(self, s, tgt):
        for k, v in s.effects.items():
            lab, col = LABELS[k]
            if k in ("stun", "freeze", "sleep"):
                turns, prob = v
                if tgt.boss:
                    prob *= 0.5
                if random.random() < prob:
                    tgt.status[k] = turns
                    self.popup(tgt.center() + V(0, -80), lab, col, 20)
                else:
                    self.popup(tgt.center() + V(0, -80), "Resisted", (170, 170, 180), 16)
            elif k in ("poison", "burn", "regen"):
                tgt.status[k] = v
                self.popup(tgt.center() + V(0, -80), lab, col, 20)
            else:
                tgt.status[k] = v + 1
                self.popup(tgt.center() + V(0, -80), lab, col, 20)

    def hit(self, user, tgt, s):
        if not tgt.alive:
            return
        dmg, crit = self.calc(user, tgt, s)
        frozen = "freeze" in tgt.status
        c = tgt.center()
        self.damage_unit(tgt, dmg, crit=crit)
        self.burst(c, s.color, 10, 180)
        if s.melee:
            ang = random.uniform(-1.3, -0.7) if user.team == "hero" else random.uniform(2.3, 2.9)
            self.fx("slash", c, (255, 255, 255), dur=.3, a=ang, r=58)
        if s.element:
            self.elem_fx(s.element, c)
        else:
            self.fx("glow", c, s.color, dur=.3, r=70)
        sfx("crit" if crit else {"fire": "fire", "ice": "ice"}.get(s.element, "hit"))
        if frozen and tgt.alive:
            self.popup(c + V(0, -100), "SHATTER!", (190, 235, 255), 22)
            self.spark(c, (200, 240, 255), 14, 220, grav=420, shape=1)
        if s.drain and user.alive:
            self.heal_unit(user, int(dmg * s.drain))
            self.fx("beam", c, (120, 255, 170), dur=.35, p2=V(user.center()))
        if user.lifesteal > 0 and user.alive and dmg > 0:
            self.heal_unit(user, max(1, int(dmg * user.lifesteal)))
        if tgt.alive and s.effects:
            self.apply_effects(s, tgt)
        if tgt.alive and s.element == "fire" and "poison" in tgt.status:
            self.popup(c + V(0, -100), "TOXIC BLAZE!", (190, 255, 80), 22)
            self.damage_unit(tgt, 6, (190, 255, 80), quiet=True)
            self.elem_fx("nature", c)
        if tgt.alive and s.element == "ice" and "burn" in tgt.status:
            del tgt.status["burn"]
            self.popup(c + V(0, -100), "STEAM BURST!", (230, 240, 255), 22)
            self.damage_unit(tgt, 5, (230, 240, 255), quiet=True)
            self.spark(c, (235, 240, 250), 16, 100, grav=-100, life=(.5, 1.0), size=(4, 8))

    def action_gen(self, user, s, targets):
        sp = s.special
        big = False
        if sp is None:
            user.mp -= s.mp
            user.focus = max(0, user.focus - s.focus)
            if s.cooldown:
                user.cd[s.name] = s.cooldown
            if s.hp_cost:
                cost = max(1, int(user.max_hp * s.hp_cost))
                user.hp = max(1, user.hp - cost)
                self.popup(user.center() + V(0, -50), f"-{cost}", RED, 22)
                user.flash = 0.2
            self.say(f"{user.name} uses {s.name}!")
            if s.focus and user.team == "hero":
                big = True
                self.cine, self.cine_text, self.cine_col = 1.1, s.name, s.color
                sfx("special")
            if not s.melee:
                self.cast_fx(user, s)
                sfx("magic" if s.power > 0 else "buff")
        yield 0.7 if big else 0.3
        if sp == "defend":
            user.guard = True
            user.mp = min(user.max_mp, user.mp + 4)
            user.focus = min(100, user.focus + 15)
            self.popup(user.center() + V(0, -60), "Guarding", (150, 190, 255))
            self.burst(user.center(), (150, 190, 255), 16, 100)
            self.fx("ring", user.pos + V(0, -8), (150, 190, 255), dur=.5, r0=14, r1=60)
            sfx("shield")
            self.say(f"{user.name} defends.")
            yield 0.8
        elif sp == "potion":
            self.potions -= 1
            self.say(f"{user.name} uses a potion on {targets[0].name}.")
            user.anim = dict(t=0, dur=0.35, vec=V(0, -14))
            yield 0.3
            self.heal_unit(targets[0], int(targets[0].max_hp * 0.4))
            yield 0.7
        elif sp == "swap":
            a, b = user, targets[0]
            a.slot, b.slot = b.slot, a.slot
            self.say(f"{a.name} and {b.name} swap places.")
            self.fx("glow", a.center(), (110, 230, 120), dur=.4, r=70)
            self.fx("glow", b.center(), (110, 230, 120), dur=.4, r=70)
            yield 0.8
        elif s.target == "dead_ally":
            t = targets[0]
            user.anim = dict(t=0, dur=0.4, vec=V(0, -16))
            yield 0.35
            t.alive, t.fade, t.hp = True, 1.0, int(t.max_hp * s.heal)
            t.hp_disp = float(t.hp)
            t.status = {}
            self.burst(t.center(), (120, 255, 160), 30, 200)
            self.fx("pillar", t.pos + V(0, 6), (120, 255, 160), dur=.8, w=60)
            self.popup(t.center() + V(0, -60), "Risen!", (120, 255, 160))
            yield 0.8
        elif s.power > 0 and s.hits > 1:
            user.anim = dict(t=0, dur=0.3, vec=V(-8 if user.team == "hero" else 8, -8))
            yield 0.18
            for _ in range(s.hits):
                opp = self.enemies_of(user)
                if not opp:
                    break
                t = random.choice(opp)
                dur = max(0.2, t.center().distance_to(user.center()) / 1000)
                self.projs.append(Proj(user.center(), t.center(), s.proj or "arrow", s.color, dur))
                sfx("swing")
                yield dur
                self.hit(user, t, s)
                yield 0.16
            yield 0.4
        elif s.power > 0:
            first = targets[0]
            if s.melee and len(targets) == 1:
                user.anim = dict(t=0, dur=0.45, vec=(first.pos - user.pos) * 0.78)
                sfx("swing")
                yield 0.22
            elif s.proj:
                user.anim = dict(t=0, dur=0.3, vec=V(-8 if user.team == "hero" else 8, -8))
                yield 0.18
                dist = max(t.center().distance_to(user.center()) for t in targets)
                dur = max(0.25, dist / 900)
                for t in targets:
                    self.projs.append(Proj(user.center(), t.center(), s.proj, s.color, dur))
                sfx("swing")
                yield dur
            else:
                user.anim = dict(t=0, dur=0.4, vec=V(0, -16))
                yield 0.25
                if s.element == "earth":
                    self.shake = max(self.shake, 0.5)
                    self.fx("ring", user.pos, (200, 170, 120), dur=.7, r0=20, r1=420)
                if len(targets) > 1:
                    self.screen_flash(s.color, 0.2, 60)
                for t in targets:
                    self.burst(t.center(), s.color, 20, 220)
            for t in targets:
                self.hit(user, t, s)
            yield 0.7
        else:
            user.anim = dict(t=0, dur=0.4, vec=V(0, -16))
            yield 0.25
            for t in targets:
                if not t.alive:
                    continue
                if s.heal:
                    self.heal_unit(t, int((s.heal + user.atk * 0.3) * user.spellpow))
                if s.shield:
                    self.add_shield(t, int((s.shield + user.atk * 0.5) * user.spellpow))
                if s.effects:
                    self.apply_effects(s, t)
                    self.burst(t.center(), s.color, 14, 110)
                    if s.element:
                        self.elem_fx(s.element, t.center())
                    else:
                        self.fx("glow", t.center(), s.color, dur=.4, r=75)
                if s.extra_turn:
                    self.queue.insert(0, t)
                    self.popup(t.center() + V(0, -80), "EXTRA TURN!", (255, 215, 80), 22)
                    self.fx("pillar", t.pos + V(0, 6), (255, 215, 80), dur=.7, w=50)
                    self.spark(t.center(), (255, 215, 80), 14, 120, grav=-100, shape=2)
            yield 0.7
        if sp is None:
            if s.focus == 0:
                user.focus = min(100, user.focus + 20)
            if s.focus_gain:
                user.focus = min(100, user.focus + s.focus_gain)

    def start_action(self, user, s, targets):
        self.phase = "exec"
        self.pending = None
        self.script = self.action_gen(user, s, targets)
        self.timer = 0.0

    # ---------------------------------------------------------------- foe AI
    def foe_act(self, u):
        mine = self.living(u.team)
        cands = []
        for s in u.skills:
            if not self.usable(u, s):
                continue
            w = s.weight
            if s.ai == "heal":
                if not any(a.hp < a.max_hp * 0.6 for a in mine):
                    continue
                w = 5
            elif s.ai == "revive":
                if not self.valid_targets(u, s):
                    continue
                w = 8
            elif s.ai == "buff_self":
                if any(k in u.status for k in s.effects):
                    continue
                w = 2
            elif s.ai == "shield":
                if u.status.get("shield", 0) > 0:
                    continue
                w = 3
            cands.append((s, w))
        if not cands:
            cands = [(u.skills[0], 1)]
        s = random.choices([c[0] for c in cands], [c[1] for c in cands])[0]
        if s.target == "enemy":
            vt = self.valid_targets(u, s)
            taunters = [t for t in vt if "taunt" in t.status]
            if taunters:
                vt = taunters
            t = random.choices(vt, [2.5 - t.hp / t.max_hp for t in vt])[0]
            targets = [t]
        elif s.target == "ally":
            targets = [min(mine, key=lambda a: a.hp / a.max_hp)]
        elif s.target == "enemies":
            targets = self.enemies_of(u)
        elif s.target == "allies":
            targets = mine
        elif s.target == "dead_ally":
            targets = [random.choice(self.valid_targets(u, s))]
        else:
            targets = [u]
        self.start_action(u, s, targets)

    # ------------------------------------------------------------ hero input
    def hero_turn(self):
        return self.state == "battle" and self.phase in ("choose", "target") and self.current and self.current.team == "hero"

    def pick_skill(self, s):
        u = self.current
        if s.special == "potion" and self.potions <= 0:
            self.say("No potions left!", 1.2)
            sfx("error")
            return
        if not self.usable(u, s):
            self.say("Not enough MP / Focus / HP!", 1.2)
            sfx("error")
            return
        sfx("select")
        if s.target in ("enemies", "allies", "self", "front", "random"):
            tg = {"enemies": self.living("foe"), "allies": self.living("hero"), "self": [u],
                  "front": self.front_targets(u), "random": self.enemies_of(u)}[s.target]
            self.start_action(u, s, tg)
        else:
            if not self.valid_targets(u, s):
                self.say("No valid target.", 1.2)
                return
            self.pending = s
            self.phase = "target"

    def confirm_target(self, tgt):
        if self.phase == "target" and self.pending and tgt in self.valid_targets(self.current, self.pending):
            self.start_action(self.current, self.pending, [tgt])

    def radial_centers(self, u):
        c = V(u.pos.x, u.pos.y - 60)
        offs = [(92, -84), (134, 0), (92, 84)] if len(u.skills) <= 3 else [(76, -118), (128, -40), (128, 40), (76, 118)]
        return [c + V(o) for o in offs[:len(u.skills)]]

    BOTTOM = {"swap": (48, 672), "defend": (112, 672), "potion": (176, 672)}

    def ui_action(self, tag):
        k = tag[0]
        if k == "name":
            self.edit_idx = tag[1]
            sfx("select")
            return
        self.edit_idx = None
        sfx("select")
        if k == "skin":
            self.cfg[tag[1]]["skin"] = tag[2]
        elif k == "outfit":
            self.cfg[tag[1]]["outfit"] = tag[2]
        elif k == "acc":
            c = self.cfg[tag[1]]
            c["acc"] = (c["acc"] + tag[2]) % len(ACCS)
        elif k == "talent":
            c = self.cfg[tag[1]]
            c["talent"] = (c["talent"] + tag[2]) % len(TALENTS)
        elif k == "spell":
            c = self.cfg[tag[1]]
            c["spell"] = (c["spell"] + tag[2]) % 3
        elif k == "random":
            for c in self.cfg:
                c["skin"] = random.randrange(len(SKINS))
                c["outfit"] = random.randrange(len(OUTFITS))
                c["acc"] = random.randrange(len(ACCS))
                c["talent"] = random.randrange(len(TALENTS))
                c["spell"] = random.randrange(3)
        elif k == "back":
            self.state = "title"
        elif k == "start":
            self.new_run()

    def click(self, pos, button=1):
        pos = V(pos)
        if self.paused:
            for name, r in self.menu_rects.items():
                if r.collidepoint(pos):
                    if name == "resume":
                        self.paused = False
                    elif name == "restart":
                        self.new_run()
                        self.paused = False
                    elif name == "quit":
                        pygame.quit()
                        sys.exit()
            return
        if self.state == "title":
            sfx("select")
            self.state = "customize"
            return
        if self.state == "customize":
            for r, tag in self.ui:
                if r.collidepoint(pos):
                    self.ui_action(tag)
                    return
            self.edit_idx = None
            return
        if self.state in ("gameover", "win"):
            self.new_run()
            self.state = "title"
            return
        if self.state == "reward":
            for i, r in enumerate(self.perk_rects()):
                if r.collidepoint(pos):
                    self.perks[i][2](self)
                    for h in self.heroes:
                        if not h.alive:
                            h.alive, h.hp = True, int(h.max_hp * 0.35)
                        else:
                            h.hp = min(h.max_hp, h.hp + int(h.max_hp * 0.35))
                        h.mp = min(h.max_mp, h.mp + h.max_mp // 2)
                        h.focus = max(h.focus, 30)
                    self.floor += 1
                    self.start_floor()
            return
        # battle
        if pygame.Rect(W - 114, H - 54, 40, 40).collidepoint(pos):
            self.paused = True
            return
        if pygame.Rect(W - 64, H - 54, 40, 40).collidepoint(pos):
            self.fast = not self.fast
            return
        if not self.hero_turn():
            return
        if button == 3:
            self.pending, self.phase = None, "choose"
            return
        u = self.current
        for s, c in zip(u.skills, self.radial_centers(u)):
            if (pos - c).length() <= 28:
                self.pending, self.phase = None, "choose"
                self.pick_skill(s)
                return
        for name, c in self.BOTTOM.items():
            if (pos - V(c)).length() <= 28:
                self.pending, self.phase = None, "choose"
                self.pick_skill(SPECIALS[name])
                return
        if self.phase == "target":
            for t in self.units:
                if t.alive and t.rect().collidepoint(pos):
                    self.confirm_target(t)
                    return
            self.pending, self.phase = None, "choose"

    def key(self, k, ch=""):
        if self.state == "customize" and not self.paused:
            if self.edit_idx is not None:
                c = self.cfg[self.edit_idx]
                if k in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_TAB):
                    self.edit_idx = None
                elif k == pygame.K_BACKSPACE:
                    c["name"] = c["name"][:-1]
                elif ch and ch.isprintable() and len(c["name"]) < 10:
                    c["name"] += ch
                return
            if k == pygame.K_ESCAPE:
                self.state = "title"
            elif k == pygame.K_RETURN:
                self.ui_action(("start",))
            return
        if k == pygame.K_ESCAPE:
            if self.state == "title":
                pygame.quit()
                sys.exit()
            if self.paused:
                self.paused = False
            elif self.phase == "target":
                self.pending, self.phase = None, "choose"
            elif self.state == "battle":
                self.paused = True
            return
        if self.state in ("title", "gameover", "win") and k in (pygame.K_RETURN, pygame.K_SPACE):
            self.click((0, 0))
            return
        if self.paused or not self.hero_turn():
            return
        u = self.current
        idx = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3}.get(k)
        if idx is not None:
            if idx < len(u.skills):
                self.pending, self.phase = None, "choose"
                self.pick_skill(u.skills[idx])
        elif k == pygame.K_d:
            self.pending, self.phase = None, "choose"
            self.pick_skill(SPECIALS["defend"])
        elif k == pygame.K_p:
            self.pending, self.phase = None, "choose"
            self.pick_skill(SPECIALS["potion"])
        elif k == pygame.K_s:
            self.pending, self.phase = None, "choose"
            self.pick_skill(SPECIALS["swap"])

    # ---------------------------------------------------------------- update
    def update_amb(self, dt):
        for m in self.motes:
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            if m[1] < -5:
                m[1], m[0] = H + 5, random.uniform(0, W)
            if m[0] < -5:
                m[0] = W + 5
            elif m[0] > W + 5:
                m[0] = -5
        if random.random() < dt * 7:
            self.embers.append([468 + random.uniform(-8, 8), 104, random.uniform(-14, 14), random.uniform(-70, -35), 0.0, random.uniform(.8, 1.6)])
        for e in self.embers:
            e[0] += e[2] * dt
            e[1] += e[3] * dt
            e[4] += dt
        self.embers = [e for e in self.embers if e[4] < e[5]]

    def update(self, dt):
        if self.state == "battle" and not self.paused and self.hitstop > 0:
            self.hitstop -= dt
            self.t += dt
            self.update_amb(dt)
            return
        self.t += dt
        self.update_amb(dt)
        for u in self.units:
            u.update(dt)
        if self.state != "battle" or self.paused:
            return
        if self.fast:
            dt *= 2
        self.shake = max(0, self.shake - dt)
        self.banner_t = max(0, self.banner_t - dt)
        self.intro_t = max(0, self.intro_t - dt)
        self.cine = max(0, self.cine - dt)
        self.flash_t = max(0, self.flash_t - dt)
        for p in self.projs:
            p.t += dt
            if random.random() < 0.8:
                self.spark(p.pos, p.col, 1, 40, grav=0, life=(.2, .4), size=(2, 4))
        self.projs = [p for p in self.projs if p.t < p.dur]
        for p in self.parts:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += p[8] * dt
            p[4] += dt
        self.parts = [p for p in self.parts if p[4] < p[5]]
        for f in self.fxs:
            f["t"] += dt
        self.fxs = [f for f in self.fxs if f["t"] < f["dur"]]
        for tx in self.texts:
            tx["t"] += dt
            tx["p"].y -= 90 * (1 - tx["t"] / 1.3) ** 2 * dt
        self.texts = [tx for tx in self.texts if tx["t"] < 1.3]
        # status auras
        for u in self.units:
            if not u.alive:
                continue
            st = u.status
            feet = V(u.pos.x, u.pos.y - 10)
            if "burn" in st and random.random() < dt * 16:
                self.spark(feet + V(random.randint(-14, 14), 0), (255, random.randint(100, 190), 40), 1, 30, grav=-220, life=(.4, .8), size=(2, 5))
            if "poison" in st and random.random() < dt * 8:
                self.spark(feet + V(random.randint(-14, 14), -20), (120, 230, 120), 1, 20, grav=-70, life=(.6, 1.1), size=(2, 4))
            if ("chill" in st or "freeze" in st) and random.random() < dt * 10:
                self.spark(feet + V(random.randint(-18, 18), -70), (210, 240, 255), 1, 15, grav=60, shape=1, life=(.7, 1.2), size=(2, 4))
            if "rage" in st and random.random() < dt * 14:
                self.spark(feet + V(random.randint(-14, 14), -10), (255, 70, 60), 1, 30, grav=-240, life=(.4, .8), size=(2, 5))

        if self.phase in ("wait", "victory"):
            self.timer -= dt
            if self.timer <= 0 and self.after:
                f, self.after = self.after, None
                f()
        elif self.phase == "foe_think":
            self.timer -= dt
            if self.timer <= 0:
                self.foe_act(self.current)
        elif self.phase == "exec" and self.script:
            self.timer -= dt
            while self.timer <= 0 and self.script:
                try:
                    self.timer += next(self.script)
                except StopIteration:
                    self.finish_action()

    # ------------------------------------------------------------------ draw
    def draw_world(self, surf):
        surf.blit(BACKGROUND, (0, 0))
        draw_torch(surf, self.t)
        mp = pygame.mouse.get_pos()
        layer = self.layer
        layer.fill((0, 0, 0, 0))
        for u in sorted(self.units, key=lambda u: u.pos.y):
            if self.state == "battle" and u is self.current and u.alive and self.phase != "victory":
                col = (90, 235, 130) if u.team == "hero" else (240, 90, 90)
                pulse = 1 + math.sin(self.t * 5) * 0.06
                ring = pygame.Surface((110, 36), pygame.SRCALPHA)
                pygame.draw.ellipse(ring, (*col, 70), (0, 0, 110, 36))
                pygame.draw.ellipse(ring, (*col, 230), (0, 0, 110, 36), 4)
                ring = pygame.transform.smoothscale(ring, (int(110 * pulse), int(36 * pulse)))
                surf.blit(ring, (u.pos.x - ring.get_width() / 2, u.pos.y - ring.get_height() / 2 - 4))
            u.draw(surf)
        # active unit pointer
        if self.state == "battle" and self.current and self.current.alive and self.phase not in ("victory",) and self.phase != "target":
            u = self.current
            ay = u.top_y() - 52 + math.sin(self.t * 6) * 4
            P(surf, GOLD, [(u.pos.x, ay + 14), (u.pos.x - 8, ay), (u.pos.x + 8, ay)])
        # target markers
        if self.state == "battle" and self.phase == "target" and self.pending:
            vt = self.valid_targets(self.current, self.pending)
            for t in vt:
                hov = t.rect().collidepoint(mp)
                col = (255, 90, 90) if t.team != self.current.team else (90, 235, 130)
                w = 100 if hov else 90
                pygame.draw.ellipse(surf, col, (t.pos.x - w / 2, t.pos.y - 22, w, 30), 4 if hov else 2)
                ay = t.top_y() - 52 + math.sin(self.t * 8) * 4
                P(surf, col, [(t.pos.x, ay + 14), (t.pos.x - 10, ay), (t.pos.x + 10, ay)])
        for p in self.projs:
            p.draw(surf)
        for p in self.parts:
            a = max(0, 1 - p[4] / p[5])
            sz = max(1, int(p[7] * a))
            x, y, col, shp = int(p[0]), int(p[1]), p[6], p[9]
            if shp == 0:
                pygame.draw.circle(surf, col, (x, y), sz)
            elif shp == 1:
                P(surf, col, [(x, y - sz - 1), (x + sz * .7, y), (x, y + sz + 1), (x - sz * .7, y)])
            else:
                R(surf, col, x - sz, y - 1, 2 * sz + 1, 3)
                R(surf, col, x - 1, y - sz, 3, 2 * sz + 1)
        # ---- alpha layer: ambient, auras, fx
        for m in self.motes:
            a = int(35 + 35 * math.sin(self.t * 1.5 + m[4]))
            pygame.draw.circle(layer, (235, 225, 200, max(5, a)), (int(m[0]), int(m[1])), m[5])
        for e in self.embers:
            a = int(220 * (1 - e[4] / e[5]))
            pygame.draw.circle(layer, (255, 170, 80, a), (int(e[0]), int(e[1])), 2)
        for u in self.units:
            if not u.alive:
                continue
            c = u.center()
            if u.status.get("shield", 0) > 0:
                rr = u.rect()
                r = pygame.Rect(0, 0, int(rr.w * 1.25 + 24), int(rr.h * 1.05))
                r.center = (int(c.x), int(c.y))
                pygame.draw.ellipse(layer, (130, 200, 255, 45), r)
                pygame.draw.ellipse(layer, (190, 235, 255, 170 + int(60 * math.sin(self.t * 4))), r, 3)
            if "mark" in u.status:
                rad = 20 + math.sin(self.t * 6) * 2
                cc = (int(c.x), int(u.top_y() - 34))
                pygame.draw.circle(layer, (255, 80, 80, 220), cc, int(rad), 3)
                for ang in (0, 1.57, 3.14, 4.71):
                    a2 = ang + self.t * 2
                    pygame.draw.line(layer, (255, 80, 80, 230), (cc[0] + math.cos(a2) * (rad - 6), cc[1] + math.sin(a2) * (rad - 6)),
                                     (cc[0] + math.cos(a2) * (rad + 8), cc[1] + math.sin(a2) * (rad + 8)), 3)
        for f in self.fxs:
            k = f["t"] / f["dur"]
            p = f["p"]
            if f["kind"] == "ring":
                r = f["r0"] + (f["r1"] - f["r0"]) * (1 - (1 - k) ** 2)
                col = (*f["col"], int(220 * (1 - k)))
                wd = max(1, int(5 * (1 - k)) + 1)
                rect = pygame.Rect(int(p.x - r), int(p.y - r * .32), int(2 * r), max(4, int(r * .64)))
                pygame.draw.ellipse(layer, col, rect, min(wd, max(1, rect.h // 2)))
            elif f["kind"] == "slash":
                sweep = min(1, k * 2.5)
                a = int(255 * (1 - max(0, (k - .3) / .7)))
                R_, ang0, n = f["r"], f["a"] - 1.1, 14
                out, inn = [], []
                for i in range(n + 1):
                    fr = i / n
                    if fr > sweep:
                        break
                    ang = ang0 + 2.2 * fr
                    th = R_ * 0.4 * math.sin(math.pi * fr)
                    out.append((p.x + math.cos(ang) * R_, p.y + math.sin(ang) * R_))
                    inn.append((p.x + math.cos(ang) * (R_ - th), p.y + math.sin(ang) * (R_ - th)))
                if len(out) >= 2:
                    pygame.draw.polygon(layer, (*f["col"], a), out + inn[::-1])
            elif f["kind"] == "pillar":
                a = int(190 * (1 - k))
                w = f["w"] * (1 - k * .5)
                h = 240
                for ww, aa in ((w, .3), (w * .6, .55), (w * .25, 1.0)):
                    pygame.draw.rect(layer, (*f["col"], int(a * aa)), (int(p.x - ww / 2), int(p.y - h), int(ww), h))
            elif f["kind"] == "beam":
                a = int(230 * (1 - k))
                q = f["p2"]
                pts = [p]
                for i in range(1, 6):
                    pt = p.lerp(q, i / 6)
                    pts.append(pt + V(random.uniform(-9, 9), random.uniform(-9, 9)))
                pts.append(q)
                pygame.draw.lines(layer, (*f["col"], a), False, pts, 4)
                pygame.draw.lines(layer, (255, 255, 255, a), False, pts, 1)
        surf.blit(layer, (0, 0))
        for f in self.fxs:       # additive bloom glows
            if f["kind"] == "glow":
                k = f["t"] / f["dur"]
                g = glow_surf(f["col"], f["r"] * (0.7 + 0.5 * k))
                v = int(255 * (1 - k))
                g.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
                surf.blit(g, (f["p"].x - g.get_width() / 2, f["p"].y - g.get_height() / 2), special_flags=pygame.BLEND_RGB_ADD)
        # hp bars
        for u in self.units:
            if not u.alive:
                continue
            w = 70 if u.boss else 56
            bx, by = u.pos.x + u.off.x - w / 2, u.top_y() - 16
            pygame.draw.rect(surf, (20, 10, 14), (bx - 2, by - 2, w + 4, 11), border_radius=3)
            pygame.draw.rect(surf, (95, 25, 35), (bx, by, w, 7), border_radius=2)
            if u.hp_disp > u.hp:
                pygame.draw.rect(surf, (255, 225, 225), (bx, by, w * u.hp_disp / u.max_hp, 7), border_radius=2)
            pygame.draw.rect(surf, (225, 55, 70), (bx, by, w * u.hp / u.max_hp, 7), border_radius=2)
            sh = u.status.get("shield", 0)
            if sh > 0:
                pygame.draw.rect(surf, (150, 210, 255), (bx, by + 8, max(2, min(w, w * sh / u.max_hp)), 3), border_radius=1)
            icons = [v for k, v in STAT_ICONS.items() if k in u.status]
            if u.guard:
                icons.append(("G", (150, 190, 255)))
            for i, (tt, cc) in enumerate(icons):
                txt(surf, tt, F_XS, cc, (bx + i * 22, by - 17))
            if "sleep" in u.status:
                for i in range(3):
                    txt(surf, "z", F_S, (200, 185, 255), (u.pos.x + 20 + i * 11, u.top_y() - 30 - i * 13 + math.sin(self.t * 3 + i) * 3), "center")
        for tx in self.texts:
            f = font(tx["size"])
            a = 255 if tx["t"] < 0.9 else int(255 * (1.3 - tx["t"]) / 0.4)
            img = f.render(tx["s"], True, tx["col"])
            sh = f.render(tx["s"], True, (10, 8, 12))
            img.set_alpha(a)
            sh.set_alpha(a)
            r = img.get_rect(center=tx["p"])
            surf.blit(sh, r.move(2, 2))
            surf.blit(img, r)

    def draw_panel(self, u):
        pygame.draw.rect(screen, (22, 18, 16), (8, 8, 306, 104), border_radius=8)
        pygame.draw.rect(screen, (140, 105, 60), (8, 8, 306, 104), 3, border_radius=8)
        border = (90, 150, 255) if u.team == "hero" else (230, 90, 90)
        screen.blit(portrait(u.sprite, 82, border, u.look), (16, 16))
        txt(screen, u.name, F_M, WHITE, (106, 12))
        rows = [("heart", RED, u.hp, u.max_hp), ("drop", BLUE, u.mp, u.max_mp), ("bolt", ORANGE, u.focus, 100)]
        for i, (ic, col, v, mx) in enumerate(rows):
            if u.team == "foe" and i > 0:
                break
            y = 40 + i * 23
            draw_icon(screen, ic, 114, y + 8, 8, WHITE)
            pygame.draw.rect(screen, (16, 12, 14), (128, y, 176, 17), border_radius=4)
            pygame.draw.rect(screen, tuple(int(c * .35) for c in col), (130, y + 2, 172, 13), border_radius=3)
            pygame.draw.rect(screen, col, (130, y + 2, 172 * max(0, v) / max(1, mx), 13), border_radius=3)
            txt(screen, f"{int(v)} / {int(mx)}", F_XS, WHITE, (216, y + 8), "center")
        if u.team == "foe":
            txt(screen, "Enemy turn" if not u.boss else "BOSS", F_S, (230, 120, 120), (128, 66))
            sts = [LABELS[k][0] for k in u.status if k in LABELS]
            if sts:
                txt(screen, ", ".join(sts)[:34], F_XS, (200, 200, 215), (128, 90))

    def draw_turn_bar(self):
        up = self.upcoming(8)
        if not up:
            return
        sizes = [54 if i == 0 else 40 for i in range(len(up))]
        total = sum(sizes) + 6 * (len(up) - 1) + 16
        x0 = W - 10 - total
        pygame.draw.rect(screen, (22, 18, 16), (x0, 8, total, 70), border_radius=8)
        pygame.draw.rect(screen, (140, 105, 60), (x0, 8, total, 70), 3, border_radius=8)
        x = x0 + 8
        for i, u in enumerate(up):
            sz = sizes[i]
            col = (90, 150, 255) if u.team == "hero" else (230, 90, 90)
            if i == 0:
                col = GOLD
            screen.blit(portrait(u.sprite, sz, col, u.look), (x, 8 + (70 - sz) // 2))
            x += sz + 6

    def draw_cine(self):
        p = 1 - self.cine / 1.1
        bar = int(70 * min(1, p * 6, self.cine * 6))
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 20, int(110 * min(1, p * 6, self.cine * 6))))
        screen.blit(ov, (0, 0))
        pygame.draw.rect(screen, (0, 0, 0), (0, 0, W, bar))
        pygame.draw.rect(screen, (0, 0, 0), (0, H - bar, W, bar))
        if bar > 20:
            if p < .25:
                off = -((1 - p / .25) ** 2) * 500
            elif p > .75:
                off = ((p - .75) / .25) ** 2 * 500
            else:
                off = 0
            txt(screen, "SPECIAL", F_M, (255, 255, 255), (W // 2 + off, 300), "center")
            txt(screen, self.cine_text.upper(), F_XL, self.cine_col, (W // 2 + off, 350), "center")
            pygame.draw.line(screen, self.cine_col, (W // 2 - 220 + off, 388), (W // 2 + 220 + off, 388), 3)

    def draw_battle_ui(self):
        mp = V(pygame.mouse.get_pos())
        self.tip = None
        cur = self.current
        if cur and self.phase not in ("victory",):
            self.draw_panel(cur)
        else:
            self.draw_panel(self.heroes[0])
        self.draw_turn_bar()
        if self.banner_t > 0:
            f = F_M
            w = f.size(self.banner)[0] + 40
            a = min(1, self.banner_t / 0.4)
            ov = pygame.Surface((w, 38), pygame.SRCALPHA)
            pygame.draw.rect(ov, (14, 12, 14, int(190 * a)), (0, 0, w, 38), border_radius=10)
            screen.blit(ov, (W - 20 - w - 40 if w < 500 else 330, 92))
            txt(screen, self.banner, f, WHITE, ((W - 60 - w / 2) if w < 500 else 330 + w / 2, 111), "center")
        if self.hero_turn():
            u = self.current
            for i, (s, c) in enumerate(zip(u.skills, self.radial_centers(u))):
                hov = (mp - c).length() <= 28
                dis = not self.usable(u, s)
                badge = None
                bc = BLUE
                if s.focus:
                    badge, bc = s.focus, ORANGE
                elif s.mp:
                    badge = s.mp
                round_button(screen, (int(c.x), int(c.y)), 27, s.icon, hov, dis, badge, bc, selected=(self.pending is s))
                txt(screen, str(i + 1), F_XS, (170, 170, 185), (int(c.x) - 22, int(c.y) - 24), "center")
                if hov:
                    self.tip = (s, c)
        # bottom-left buttons (always visible)
        for name, c in self.BOTTOM.items():
            s = SPECIALS[name]
            hov = (mp - V(c)).length() <= 28
            dis = not self.hero_turn() or (name == "potion" and self.potions <= 0) or (name == "swap" and not self.valid_targets(self.current, s))
            badge = self.potions if name == "potion" else None
            round_button(screen, c, 27, s.icon, hov and not dis, dis, badge, (200, 60, 80), selected=(self.pending is s))
            if hov:
                self.tip = (s, V(c))
        for x, ic in ((W - 94, "menu"), (W - 44, "ff")):
            r = pygame.Rect(0, 0, 40, 40)
            r.center = (x, H - 34)
            hov = r.collidepoint(mp)
            pygame.draw.rect(screen, (28, 24, 24), r, border_radius=6)
            pygame.draw.rect(screen, GOLD if (hov or (ic == "ff" and self.fast)) else (160, 125, 75), r, 3, border_radius=6)
            draw_icon(screen, ic, r.centerx, r.centery, 11, WHITE)
        if self.phase == "target" and self.pending:
            txt(screen, f"{self.pending.name}: choose a target  (right-click to cancel)", F_S, GOLD, (W // 2, 140), "center")
        # tooltip
        if self.tip:
            s, c = self.tip
            lines = wrap(s.desc, F_XS, 230)
            meta = []
            if s.mp: meta.append(f"{s.mp} MP")
            if s.focus: meta.append(f"{s.focus} Focus")
            if s.hp_cost: meta.append(f"{int(s.hp_cost * 100)}% HP")
            meta.append(TARGET_TEXT.get(s.target, ""))
            h = 30 + 16 * len(lines) + 22
            x = min(W - 262, max(8, c.x + 36))
            y = min(H - h - 8, max(100, c.y - h / 2))
            pygame.draw.rect(screen, (18, 14, 14), (x, y, 254, h), border_radius=8)
            pygame.draw.rect(screen, (150, 115, 65), (x, y, 254, h), 2, border_radius=8)
            txt(screen, s.name, F_S, GOLD, (x + 10, y + 6))
            for i, ln in enumerate(lines):
                txt(screen, ln, F_XS, WHITE, (x + 10, y + 30 + i * 16), shadow=False)
            txt(screen, "  |  ".join(meta), F_XS, (150, 200, 255), (x + 10, y + h - 20), shadow=False)
        # intro card
        if self.intro_t > 0:
            fl = FLOORS[self.floor]
            a = min(1, self.intro_t / 0.5, (2.6 - self.intro_t) / 0.4)
            ov = pygame.Surface((W, 150), pygame.SRCALPHA)
            ov.fill((0, 0, 0, int(190 * a)))
            screen.blit(ov, (0, 285))
            for s, f, c, y in ((f"FLOOR {self.floor + 1}", F_M, (200, 200, 220), 312),
                               (fl["name"], F_XL if len(fl["name"]) < 20 else F_L, GOLD, 355),
                               (f"Boss: {fl['boss']}", F_M, (240, 120, 120), 408)):
                img = f.render(s, True, c)
                img.set_alpha(int(255 * a))
                screen.blit(img, img.get_rect(center=(W // 2, y)))
            fa = max(0, (self.intro_t - 2.1) / 0.5)
            if fa > 0:
                ov = pygame.Surface((W, H), pygame.SRCALPHA)
                ov.fill((0, 0, 0, int(255 * fa)))
                screen.blit(ov, (0, 0))
        if self.cine > 0:
            self.draw_cine()

    def perk_rects(self):
        return [pygame.Rect(90 + i * 270, 270, 250, 220) for i in range(3)]

    def overlay(self, a=170):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, a))
        screen.blit(ov, (0, 0))

    # ---- party creator
    def add_ui(self, rect, tag):
        self.ui.append((pygame.Rect(rect), tag))

    def draw_button(self, rect, label, tag, f=F_M, accent=False):
        r = pygame.Rect(rect)
        hov = r.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(screen, (58, 46, 36) if hov else (30, 26, 24), r, border_radius=10)
        pygame.draw.rect(screen, GOLD if (hov or accent) else (150, 115, 65), r, 3, border_radius=10)
        txt(screen, label, f, WHITE, r.center, "center")
        self.add_ui(r, tag)

    def arrow_row(self, x, y, i, key, label, value):
        txt(screen, label, F_XS, (190, 190, 205), (x + 16, y))
        ly = y + 16
        for dx, sym, d in ((16, "<", -1), (248, ">", 1)):
            r = pygame.Rect(x + dx, ly, 28, 28)
            hov = r.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(screen, (58, 46, 36) if hov else (34, 28, 26), r, border_radius=6)
            pygame.draw.rect(screen, GOLD if hov else (150, 115, 65), r, 2, border_radius=6)
            txt(screen, sym, F_M, WHITE, r.center, "center")
            self.add_ui(r, (key, i, d))
        txt(screen, value, F_S, GOLD, (x + 146, ly + 14), "center")

    def draw_customize(self):
        self.ui = []
        mpos = pygame.mouse.get_pos()
        txt(screen, "CREATE YOUR PARTY", F_L, GOLD, (W // 2, 14), "midtop")
        txt(screen, "Click a name to rename it.  Choose a look, a talent and a signature spell for each hero.",
            F_XS, (210, 210, 225), (W // 2, 52), "midtop")
        for i, c in enumerate(self.cfg):
            x, y, w, h = 30 + i * 304, 80, 292, 560
            pygame.draw.rect(screen, (24, 20, 20), (x, y, w, h), border_radius=12)
            pygame.draw.rect(screen, (140, 105, 60), (x, y, w, h), 3, border_radius=12)
            hd = HEROES[i]
            txt(screen, f"Hero {i + 1}  -  {hd['role']}", F_M, GOLD, (x + w // 2, y + 10), "midtop")
            # preview
            pv = pygame.Rect(x + 16, y + 44, 260, 160)
            pygame.draw.rect(screen, (40, 36, 48), pv, border_radius=8)
            pygame.draw.rect(screen, (58, 54, 70), (pv.x, pv.y, pv.w, pv.h // 2), border_radius=8)
            pygame.draw.ellipse(screen, (24, 22, 30), (pv.centerx - 48, pv.y + 128, 96, 24))
            screen.set_clip(pv)
            sp = SPRITES[hd["sprite"]]
            img = sprite_img(hd["sprite"], False, False, cfg_look(c))
            bob = math.sin(self.t * 2.6 + i) * 2
            screen.blit(img, (pv.centerx - img.get_width() / 2, pv.y + 134 + bob - sp["feet"] * sp["scale"]))
            screen.set_clip(None)
            pygame.draw.rect(screen, (150, 115, 65), pv, 2, border_radius=8)
            # name
            nr = pygame.Rect(x + 16, y + 214, 260, 30)
            editing = self.edit_idx == i
            pygame.draw.rect(screen, (20, 16, 16), nr, border_radius=6)
            pygame.draw.rect(screen, GOLD if editing else (130, 100, 60), nr, 2, border_radius=6)
            shown = c["name"] + ("|" if editing and int(self.t * 2) % 2 == 0 else "")
            txt(screen, shown if shown else "(click to name)", F_M, WHITE if shown else (130, 130, 140), (nr.x + 10, nr.centery), "midleft")
            self.add_ui(nr, ("name", i))
            # swatches
            txt(screen, "Skin", F_XS, (190, 190, 205), (x + 16, y + 262))
            for j, col in enumerate(SKINS):
                r = pygame.Rect(x + 82 + j * 30, y + 254, 24, 24)
                pygame.draw.rect(screen, col, r, border_radius=5)
                sel = c["skin"] == j
                pygame.draw.rect(screen, GOLD if sel else (20, 16, 16), r, 3 if sel else 2, border_radius=5)
                self.add_ui(r, ("skin", i, j))
            txt(screen, "Outfit", F_XS, (190, 190, 205), (x + 16, y + 298))
            for j, (_, col) in enumerate(OUTFITS):
                r = pygame.Rect(x + 82 + j * 25, y + 290, 21, 24)
                pygame.draw.rect(screen, col, r, border_radius=5)
                sel = c["outfit"] == j
                pygame.draw.rect(screen, GOLD if sel else (20, 16, 16), r, 3 if sel else 2, border_radius=5)
                self.add_ui(r, ("outfit", i, j))
            tal = TALENTS[c["talent"]]
            spell = SPELLS[i][c["spell"]]
            self.arrow_row(x, y + 328, i, "acc", "Accessory", ACCS[c["acc"]])
            self.arrow_row(x, y + 384, i, "talent", f"Talent  -  {tal[1]}", tal[0])
            self.arrow_row(x, y + 440, i, "spell", f"Signature spell  -  {spell.mp} MP" + (f", {int(spell.hp_cost * 100)}% HP" if spell.hp_cost else ""), spell.name)
            for k, ln in enumerate(wrap(spell.desc, F_XS, 262)[:4]):
                txt(screen, ln, F_XS, (225, 225, 238), (x + 16, y + 480 + k * 15), shadow=False)
        self.draw_button((30, 654, 200, 48), "Randomize", ("random",))
        self.draw_button((244, 654, 120, 48), "Back", ("back",))
        self.draw_button((620, 654, 310, 48), "START ADVENTURE", ("start",), accent=True)

    def draw(self):
        world = pygame.Surface((W, H))
        if self.state == "customize":
            world.blit(BACKGROUND, (0, 0))
            draw_torch(world, self.t)
        else:
            self.draw_world(world)
        world.blit(VIGNETTE, (0, 0))
        if self.state == "battle" and self.shake > 0:
            s = int(self.shake * 22)
            screen.fill((10, 8, 12))
            screen.blit(world, (random.randint(-s, s), random.randint(-s, s)))
        else:
            screen.blit(world, (0, 0))
        if self.state == "battle" and self.flash_t > 0:
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((*self.flash_col, int(self.flash_a * self.flash_t / self.flash_dur)))
            screen.blit(ov, (0, 0))
        mp = pygame.mouse.get_pos()
        if self.state == "title":
            self.overlay(120)
            pulse = 1 + math.sin(self.t * 2) * 0.03
            title = F_XL.render("GUILD OF CHAOS", True, RED)
            title = pygame.transform.smoothscale(title, (int(title.get_width() * pulse), int(title.get_height() * pulse)))
            sh = F_XL.render("DUNGEON PARTY", True, (10, 8, 12))
            sh = pygame.transform.smoothscale(sh, title.get_size())
            tr = title.get_rect(center=(W // 2, 130))
            screen.blit(sh, tr.move(2, 4))
            screen.blit(title, tr)
            txt(screen, "A turn-based tactics RPG  -  customize your party, master new spells", F_M, WHITE, (W // 2, 190), "center")
            lines = ["Click a skill button (or press 1 / 2 / 3 / 4), then click a target.",
                     "Melee attacks can only hit the FRONT row. Ranged skills hit anyone.",
                     "Build FOCUS to unleash each hero's SPECIAL (3rd skill). Your 4th skill is your own signature spell.",
                     "Combine elements: freeze then shatter, burn poisoned foes, put enemies to sleep, grant extra turns."]
            for i, l in enumerate(lines):
                txt(screen, l, F_S, (220, 220, 235), (W // 2, 560 + i * 24), "center")
            if int(self.t * 2) % 2 == 0:
                txt(screen, "Click or press ENTER to create your party", F_L, WHITE, (W // 2, 500), "center")
        elif self.state == "customize":
            self.overlay(165)
            self.draw_customize()
        elif self.state == "battle":
            self.draw_battle_ui()
        elif self.state == "reward":
            self.overlay(190)
            txt(screen, "BOSS DEFEATED!", F_XL, GOLD, (W // 2, 130), "center")
            txt(screen, "The party rests (+35% HP, +50% MP). Choose a perk:", F_M, WHITE, (W // 2, 200), "center")
            for r, (n, d, _) in zip(self.perk_rects(), self.perks):
                hov = r.collidepoint(mp)
                pygame.draw.rect(screen, (34, 28, 26) if not hov else (52, 42, 34), r, border_radius=10)
                pygame.draw.rect(screen, GOLD if hov else (150, 115, 65), r, 3, border_radius=10)
                txt(screen, n, F_L if len(n) < 14 else F_M, GOLD, (r.centerx, r.y + 60), "center")
                for i, ln in enumerate(wrap(d, F_S, 200)):
                    txt(screen, ln, F_S, WHITE, (r.centerx, r.y + 120 + i * 22), "center")
        elif self.state == "gameover":
            self.overlay(200)
            txt(screen, "DEFEAT", F_XL, RED, (W // 2, 270), "center")
            txt(screen, f"Your party fell on floor {self.floor + 1}.", F_M, WHITE, (W // 2, 340), "center")
            txt(screen, "Click or press ENTER to return to the title", F_M, GOLD, (W // 2, 420), "center")
        elif self.state == "win":
            self.overlay(190)
            txt(screen, "VICTORY!", F_XL, GOLD, (W // 2, 250), "center")
            txt(screen, "The Lich King is destroyed. The dungeon is yours!", F_M, WHITE, (W // 2, 330), "center")
            txt(screen, "Click or press ENTER to return to the title", F_M, GOLD, (W // 2, 420), "center")
        if self.paused:
            self.overlay(200)
            txt(screen, "PAUSED", F_XL, GOLD, (W // 2, 200), "center")
            self.menu_rects = {}
            for i, (k, label) in enumerate((("resume", "Resume"), ("restart", "Restart run"), ("quit", "Quit game"))):
                r = pygame.Rect(W // 2 - 120, 290 + i * 70, 240, 52)
                self.menu_rects[k] = r
                pygame.draw.rect(screen, (50, 42, 36) if r.collidepoint(mp) else (30, 26, 24), r, border_radius=10)
                pygame.draw.rect(screen, GOLD, r, 3, border_radius=10)
                txt(screen, label, F_M, WHITE, r.center, "center")

    # ------------------------------------------------------------------- main
    def run(self):
        while True:
            dt = min(clock.tick(60) / 1000, 0.05)
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif e.type == pygame.KEYDOWN:
                    self.key(e.key, e.unicode)
                elif e.type == pygame.MOUSEBUTTONDOWN:
                    self.click(e.pos, e.button)
            self.update(dt)
            self.draw()
            pygame.display.flip()


if __name__ == "__main__":
    Game().run()
