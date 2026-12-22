#!/usr/bin/env python3
"""
gen_plus_assets.py - Generador d'actius 12-bit (4096 colors DOS/Amiga) per a CPC 6128 Plus.

Genera tots els fitxers sota assets/plus/ sense alterar assets/bbdata/:
  - Paletes 12-bit ASIC (.PAL12 + palettes_plus.json) extretes directament de:
      * PRES.SQZ / CHOIX.SQZ / INTER.SQZ (SPLASH_P, SELECT_P, MAP_P)
      * MAG/ENT/PRISON/EGOU/VILLE/CONCERT.CK1 (LEVEL 0..5 BG i Sprites)
      * HUD_P.PAL12 (16 colors fidels DOS pel HUD static a Split-Screen)
  - Pantalles FRONT 160x200x16 colors DOS reals:
      * SPLASH_P.BIN, SELECT_P.BIN, MAP_P.BIN, DANCE20_P.BIN, MAPSTICK_P.BIN
  - Tilesets 128x256 compactats en colors DOS exactes (0..15):
      * TILESETP0..5.BIN (mateix mapa compacte que TILESETC0..5.BIN!)
  - Sprites hardware 15 colors + transparent (nibble-packed 2 px/byte):
      * JAKE_P.BIN (29 frames x 240 B = 6960 B)
      * ELWOOD_P.BIN (29 frames x 240 B = 6960 B)
      * EXTRA_P.BIN (BOX 128 B + BALLOON 224 B + UMBRELLA 256 B = 608 B)
      * ENEMIP1..6.BIN (16 celes x 256 B = 4096 B cadascun, sense comprimir!)
  - Maquinaria en colors DOS BG del nivell:
      * ELEV_P.BIN (224 B), PRESS_P.BIN (792 B), SCAFFOLD_P.BIN (528 B), LIFT6_P.BIN (224 B)
  - HUD i GameOver en colors DOS:
      * HUD_P.BIN (41 x 24 B = 984 B)
      * GAMEOVER_P0..5.BIN (1360 B cada nivell)
  - Preview complet a scratch/plus_assets_preview.png
"""
import json
import os
import sys
from functools import lru_cache
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
BBDATA = os.path.join(PROJ, "assets", "bbdata")
OUT_DIR = os.path.join(PROJ, "assets", "plus")
GRAPHICS_EDIT = os.path.join(PROJ, "graphics_edit")
PREVIEW_PATH = (
    r"C:\Users\esquerra\.gemini\antigravity\brain"
    r"\edd25c6d-94fb-496b-9aeb-a98e5b81ac6c\scratch\plus_assets_preview.png"
)

sys.path.insert(0, os.path.join(HERE, "bbdata"))
sys.path.insert(0, HERE)

import ast
from unsqz import unsqz  # noqa: E402
from ilbm import read_ilbm  # noqa: E402
from sprites import load_sqv_frames  # noqa: E402
import gen_enemy_frames as ge1  # noqa: E402
import gen_enemy2_frames as ge2  # noqa: E402
import gen_enemy3_frames as ge3  # noqa: E402
import gen_enemy4_frames as ge4  # noqa: E402
import gen_enemy5_frames as ge5  # noqa: E402
import gen_enemy6_frames as ge6  # noqa: E402
import gen_select_dance as gsd  # noqa: E402

# Pens reservats a la paleta de sprites per a Jake, Elwood, caixa, globus, paraigues i bombolla (MAG.CK1)
LOCKED_SPR_PENS = (4, 5, 6, 7, 8, 11, 12, 13, 15)
FREE_SPR_PENS = (1, 2, 3, 9, 10, 14)


def _rgb12_dist2(c1, c2):
    return (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2


def remap_nibble_bytes(buf, lut):
    return bytes(((lut[(b >> 4) & 0x0F] << 4) | lut[b & 0x0F]) for b in buf)

GAME_FRAMES_JAKE = [
    ("idle", 1), ("walk1", 2), ("walk2", 0), ("walk3", 3),
    ("jump", 7), ("ladder_back", 8),
    ("crouch1", 4), ("crouch2", 5), ("crouch3", 6),
    ("ladder1", 9), ("dance1", 33), ("dance2", 35),
    ("crate_walk1", 13), ("crate_walk2", 14), ("crate_walk3", 15),
    ("crate_walk4", 16), ("crate_walk5", 17), ("crate_lift", 12),
    ("crate_throw", 18), ("crate_push", 20), ("carry_float", 39),
    ("swim_idle", 48), ("swim_stroke1", 46), ("swim_stroke2", 47),
    ("swim_vert", 49), ("swim_floor", 45),
    ("dazed1", 27), ("dazed2", 28), ("dazed3", 29),
]
# Mateixos indexos DOS que la versio CPC 6128 (generate_cpc_elwood_dos.py):
# no tots son +50 de Jake (dansa i girs de tuberia difereixen).
GAME_FRAMES_ELWOOD = [
    ("idle", 51), ("walk1", 52), ("walk2", 50), ("walk3", 53),
    ("jump", 57), ("ladder_back", 58),
    ("crouch1", 54), ("crouch2", 55), ("crouch3", 56),
    ("ladder1", 59), ("dance1", 86), ("dance2", 88),
    ("crate_walk1", 63), ("crate_walk2", 64), ("crate_walk3", 65),
    ("crate_walk4", 66), ("crate_walk5", 67),
    ("pipe_spin1", 90), ("pipe_spin2", 92), ("pipe_spin3", 94),
    ("carry_float", 89),
    ("swim_idle", 98), ("swim_stroke1", 96), ("swim_stroke2", 97),
    ("swim_vert", 99), ("swim_floor", 95),
    ("dazed1", 77), ("dazed2", 78), ("dazed3", 79),
]
# Art final polit d'Elwood (mateix full 96x150 que graphics_edit/player_elwood/elwood.png).
# Es mapeja directament a pens bloquejats de la paleta de sprites Plus:
# negre 11, blau fosc 4, pell/rosa 7, blanc 15 (0 = transparent a les sprites HW).
ELWOOD_SHEET_PNG = os.path.join(
    GRAPHICS_EDIT, "player_elwood", "edit", "elwood_editat.png")
ELWOOD_SHEET_PENS = {
    (0, 0, 0, 0): 0,
    (0, 0, 0, 255): 11,
    (0, 0, 128, 255): 4,
    (255, 128, 128, 255): 7,
    (255, 255, 255, 255): 15,
}

LEVEL_FOLDERS = [
    "level1_magasin",
    "level2_factory",
    "level3_prison",
    "level4_sewers",
    "level5_city",
    "level6_concert",
]
LEVEL_CK1 = [
    "MAG.CK1",
    "ENT.CK1",
    "PRISON.CK1",
    "EGOU.CK1",
    "VILLE.CK1",
    "CONCERT.CK1",
]


def rgb_to_asic_tuple(r, g, b):
    r4, g4, b4 = (r >> 4) & 0x0F, (g >> 4) & 0x0F, (b >> 4) & 0x0F
    return (r4, g4, b4)


def rgb12_to_asic_bytes(pal12):
    """Converteix llista [(r4,g4,b4), ...] en bytes ASIC cru (RB, 0G)."""
    out = bytearray()
    for r4, g4, b4 in pal12:
        out.append(((r4 & 0x0F) << 4) | (b4 & 0x0F))
        out.append(g4 & 0x0F)
    return bytes(out)


def encode_m0_byte(p0, p1):
    """Codifica 2 pixels Mode 0 (0..15) en format VRAM CPC/CPC+."""
    return (
        ((p0 & 1) << 7)
        | (((p0 >> 1) & 1) << 3)
        | (((p0 >> 2) & 1) << 5)
        | (((p0 >> 3) & 1) << 1)
        | ((p1 & 1) << 6)
        | (((p1 >> 1) & 1) << 2)
        | (((p1 >> 2) & 1) << 4)
        | (p1 >> 3)
    )


def encode_m0_mask_pair(pen0, pen1):
    mask = 0
    img = 0
    if pen0 is not None:
        mask |= 0xAA
        p = pen0 & 0x0F
        img |= ((p & 1) << 7) | (((p >> 2) & 1) << 5) | (((p >> 1) & 1) << 3) | (((p >> 3) & 1) << 1)
    if pen1 is not None:
        mask |= 0x55
        p = pen1 & 0x0F
        img |= ((p & 1) << 6) | (((p >> 2) & 1) << 4) | (((p >> 1) & 1) << 2) | (p1_nibble(p))
    return (~mask) & 0xFF, img & mask


def p1_nibble(p):
    return (p >> 3) & 1


def extract_ilbm_pal12(path):
    d = unsqz(open(path, "rb").read())
    w, h, pl, pal, px = read_ilbm(d)
    pal12 = [rgb_to_asic_tuple(*pal[i]) for i in range(16)]
    return w, h, pal12, px


def decode_m0_byte(byte):
    """Invers de encode_m0_byte: retorna els dos indexs de pen (0..15)."""
    p0 = (((byte >> 7) & 1) | (((byte >> 3) & 1) << 1)
          | (((byte >> 5) & 1) << 2) | (((byte >> 1) & 1) << 3))
    p1 = (((byte >> 6) & 1) | (((byte >> 2) & 1) << 1)
          | (((byte >> 4) & 1) << 2) | ((byte & 1) << 3))
    return p0, p1


def remap_mode0_bytes(buf, lut):
    """Remapa tots els indexs de pen d'un flux Mode 0 segons lut[0..15]."""
    out = bytearray(len(buf))
    for i, byte in enumerate(buf):
        p0, p1 = decode_m0_byte(byte)
        out[i] = encode_m0_byte(lut[p0], lut[p1])
    return bytes(out)


def load_palette_json_rgb4(path):
    """Carrega palette.json (16 pens) i retorna els RGB en 4 bits/canal."""
    pj = json.load(open(path, "r", encoding="utf-8"))
    pal = [None] * 16
    for item in pj:
        pal[item["pen"]] = tuple((v >> 4) & 0x0F for v in item["rgb"])
    assert all(c is not None for c in pal), path
    return pal


def nearest_palette_lut(src_pal, dst_pal):
    """LUT src pen -> index de dst_pal mes proper (pot repetir desti)."""
    return [
        min(range(len(dst_pal)), key=lambda j: _rgb12_dist2(src_pal[p], dst_pal[j]))
        for p in range(16)
    ]


def injective_palette_lut(src_pal, dst_pal, used_pens):
    """Assigna cada pen usat a un index diferent de dst_pal (minima distancia
    RGB12 total). Aixi dos colors diferents de l'art editat no col.lapsen."""
    used = sorted(used_pens)
    n = len(used)
    m = len(dst_pal)
    costs = [
        [_rgb12_dist2(src_pal[p], dst_pal[j]) for j in range(m)]
        for p in used
    ]

    @lru_cache(maxsize=None)
    def solve(i, mask):
        if i == n:
            return 0, ()
        best_cost = 1 << 60
        best_sel = None
        for j in range(m):
            if mask & (1 << j):
                continue
            c, rest = solve(i + 1, mask | (1 << j))
            val = costs[i][j] + c
            if val < best_cost:
                best_cost = val
                best_sel = (j,) + rest
        return best_cost, best_sel

    _, assign = solve(0, 0)
    lut = [None] * 16
    for p, j in zip(used, assign):
        lut[p] = j
    unused_dst = [j for j in range(m) if j not in assign]
    for p in range(16):
        if lut[p] is not None:
            continue
        if unused_dst:
            j = min(unused_dst, key=lambda j: _rgb12_dist2(src_pal[p], dst_pal[j]))
            unused_dst.remove(j)
        else:
            j = min(range(m), key=lambda j: _rgb12_dist2(src_pal[p], dst_pal[j]))
        lut[p] = j
    return lut


def used_mode0_pens(buf):
    used = set()
    for byte in buf:
        p0, p1 = decode_m0_byte(byte)
        used.add(p0)
        used.add(p1)
    return used


def interleave_160x200(px, row_offset=0, map_fn=None):
    """Empaqueta 320x200 (2->1 Mode 0 prioritari) a 16384 B entrellacat VRAM."""
    lin = bytearray(16000)
    for y in range(200):
        src_row = px[y + row_offset]
        for xb in range(80):
            x = xb * 2
            p0 = src_row[x * 2] & 15
            p1 = src_row[x * 2 + 1] & 15
            p2 = src_row[(x + 1) * 2] & 15
            p3 = src_row[(x + 1) * 2 + 1] & 15
            a = p0 if p0 != 0 else p1
            b = p2 if p2 != 0 else p3
            if map_fn:
                a = map_fn(a, x, y)
                b = map_fn(b, x + 1, y)
            lin[y * 80 + xb] = encode_m0_byte(a, b)
    inter = bytearray(16384)
    for y in range(200):
        base = (y % 8) * 2048 + (y // 8) * 80
        inter[base:base + 80] = lin[y * 80:(y + 1) * 80]
    return bytes(inter)


# Prioritat visual de downsample horitzontal 2:1 per a sprites DOS 15 colors:
# Preserva ulls/camisa/pell/arma per sobre de contorns negres i ombres fosques.
SPR_PRIORITY = {
    0: 0,
    11: 1,   # contorn/vestit negre fosc
    3: 2,    # gris/blau fosc ombra
    4: 4,    # vestit blau reflex (ha de sobreviure davant del negre 11!)
    1: 5,
    2: 5,
    9: 6,
    10: 7,
    6: 8,    # pell mitja
    7: 9,    # pell / galta
    5: 10,   # pell clara / highlight
    14: 11,  # detall / accent
    13: 12,  # vermell / corbata / foc
    8: 13,   # blau cel / ulleres / reflex
    12: 14,  # blau clar camisa
    15: 15,  # blanc pur ulls/camisa
}


def pick_dos_spr_pixel(p0, p1):
    if p0 == 0:
        return p1
    if p1 == 0:
        return p0
    return p0 if SPR_PRIORITY.get(p0, 6) >= SPR_PRIORITY.get(p1, 6) else p1


def pack_nibble_box(box):
    """box[h][16] valors 0..15 -> h * 8 bytes (high nibble = left px, low nibble = right px)."""
    out = bytearray()
    for row in box:
        assert len(row) == 16
        for x in range(0, 16, 2):
            out.append(((row[x] & 0x0F) << 4) | (row[x + 1] & 0x0F))
    return bytes(out)


def pack_player_nibble_frame(frames, idx, is_swim=False, is_float=False):
    w, h, px = frames[idx]
    w_m0 = 16
    min_x, max_x = w, 0
    for y in range(h):
        for x in range(w):
            if px[y][x] != 0:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
    bw = max_x - min_x + 1 if max_x >= min_x else 0

    if is_swim:
        y_shift = (30 - h) // 2
    elif is_float:
        y_shift = 0
    else:
        y_shift = 30 - h
    x_shift = (w_m0 - ((w + 1) // 2)) // 2

    box = [[0] * 16 for _ in range(30)]
    for y in range(h):
        oy = y + y_shift
        if 0 <= oy < 30:
            for xm in range(16):
                if bw > 32 and is_swim:
                    xdos0 = min_x + (xm * bw) // 16
                    xdos1 = min_x + ((xm * 2 + 1) * bw) // 32
                else:
                    xdos0 = (xm - x_shift) * 2
                    xdos1 = xdos0 + 1
                p0 = px[y][xdos0] if 0 <= xdos0 < w else 0
                p1 = px[y][xdos1] if 0 <= xdos1 < w else 0
                box[oy][xm] = pick_dos_spr_pixel(p0, p1)
    return pack_nibble_box(box)


def pack_player_smart_frame(frames, idx, is_swim=False, is_float=False):
    """Conversio DOS 15 colors amb compressio vertical intel.ligent per a sprites
    alts (h > 30, com Elwood): preserva el barret/mans superiors, protegeix la
    zona de la cara (r < 12) i mante els peus ancorats a la fila 29."""
    w, h, px = frames[idx]
    ys = [y for y in range(h) for x in range(w) if px[y][x] != 0]
    y0, y1 = (min(ys), max(ys)) if ys else (0, h - 1)
    rows = [list(px[y]) for y in range(y0, y1 + 1)]
    while len(rows) > 30:
        best_r, best_cost = None, 10 ** 9
        rh = len(rows)
        for r in range(2, rh - 2):
            diff = sum((rows[r][x] != rows[r - 1][x]) + (rows[r][x] != rows[r + 1][x]) for x in range(w))
            if r < 12:
                diff += 30
            if diff < best_cost:
                best_cost, best_r = diff, r
        rows.pop(best_r)

    rh = len(rows)
    if is_swim:
        y_shift = (30 - rh) // 2
    elif is_float:
        y_shift = 0
    else:
        y_shift = 30 - rh

    xs = [x for r in rows for x in range(w) if r[x] != 0]
    min_x, max_x = (min(xs), max(xs)) if xs else (0, 0)
    bw = max_x - min_x + 1 if xs else 0
    x_shift = (16 - ((w + 1) // 2)) // 2

    box = [[0] * 16 for _ in range(30)]
    for y in range(rh):
        oy = y + y_shift
        if 0 <= oy < 30:
            for xm in range(16):
                if bw > 32 and is_swim:
                    xdos0 = min_x + (xm * bw) // 16
                    xdos1 = min_x + ((xm * 2 + 1) * bw) // 32
                else:
                    xdos0 = (xm - x_shift) * 2
                    xdos1 = xdos0 + 1
                p0 = rows[y][xdos0] if 0 <= xdos0 < w else 0
                p1 = rows[y][xdos1] if 0 <= xdos1 < w else 0
                box[oy][xm] = pick_dos_spr_pixel(p0, p1)
    return box


_ELWOOD_HEX = {
    ".": 0, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "B": 11, "C": 12, "F": 15,
}

# Cap canonic d'Elwood (11x7), basat en walk1/2/3 amb ulleres fosques definides
# i patilla/orella neta sense pixels negres flotants a la galta.
ELWOOD_HEAD_CANON = (
    "..44...",
    ".4BB4..",
    ".44B4..",
    "4B44B..",
    "BBB44..",
    ".BBB44.",
    ".5BBBB.",
    ".74757.",
    ".BB557.",
    ".B455..",
    ".475C..",
)

# Cara canonica per als frames amb el brac aixecat (crate_walk / carry_float)
ELWOOD_FACE_CARRY = (
    "BB44.",
    "BBBB.",
    "4757.",
    "B557.",
    "455..",
    "75C..",
)

# Cara canonica dreta (6x5, equivalent a ELWOOD_HEAD_CANON files 5..10 cols 1..5)
# per a crouch, pipe_spin i swim.
ELWOOD_FACE_RIGHT = (
    "BBB44",
    "5BBBB",
    "74757",
    "BB557",
    "B455.",
    "475C.",
)

# Variant compacta de 4 columnes per a 25:swim_floor (enganxada a la vora dreta x=12..15)
ELWOOD_FACE_RIGHT_4 = (
    "7BB4",
    "7BBB",
    "4757",
    "B557",
    "455.",
    "75C.",
)


def _stamp_pattern(box, pattern, x0, y0, flip=False, vflip=False, skip_transparent=False):
    rows_pat = pattern[::-1] if vflip else pattern
    for dy, row_pat in enumerate(rows_pat):
        row_s = row_pat[::-1] if flip else row_pat
        y = y0 + dy
        if 0 <= y < 30:
            for dx, ch in enumerate(row_s):
                if skip_transparent and ch == ".":
                    continue
                x = x0 + dx
                if 0 <= x < 16:
                    box[y][x] = _ELWOOD_HEX[ch]


def unify_elwood_face(fi, box):
    """Unifica el cap/cara d'Elwood en tots els frames de perfil, ajupit,
    tuberia, carga i natacio per garantir coherencia total en animacio."""
    if fi in (0, 1, 2, 3):
        _stamp_pattern(box, ELWOOD_HEAD_CANON, 6, 0)
    elif fi == 4:
        _stamp_pattern(box, ELWOOD_HEAD_CANON, 5, 0)
    elif fi == 10:
        _stamp_pattern(box, ELWOOD_HEAD_CANON, 5, 0, flip=True)
    elif fi == 11:
        _stamp_pattern(box, ELWOOD_HEAD_CANON, 5, 1)
    elif fi in (12, 13):
        _stamp_pattern(box, ELWOOD_FACE_CARRY, 8, 4)
    elif fi in (14, 15):
        _stamp_pattern(box, ELWOOD_FACE_CARRY, 8, 5)
    elif fi == 16:
        _stamp_pattern(box, ELWOOD_FACE_CARRY, 7, 7)
    elif fi == 20:
        _stamp_pattern(box, ELWOOD_FACE_CARRY, 7, 6)
        _stamp_pattern(box, (
            "....4B444B......",
            "....4B4BB44.....",
            "....4B4BBBB.....",
            "....4B44757.....",
            "....4B4B557.....",
            ".....B4455......",
            ".....4475C......",
            ".....4BCC4......",
            ".....4BCCB4.....",
            ".....4BCCB4.....",
            ".....4BCBB4.....",
            ".....4BCCB4.....",
            ".....4BCBB4.....",
            ".....4BBBC4.....",
            ".....4BBBB4.....",
            ".....4BBBBB.....",
            ".....BBBCBB.....",
        ), 0, 5)
    elif fi == 6:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 8, 18, skip_transparent=True)
    elif fi in (7, 8):
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 9, 22, skip_transparent=True)
    elif fi == 17:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 9, 8, skip_transparent=True)
    elif fi == 18:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 4, 16, flip=True, vflip=True, skip_transparent=True)
    elif fi == 19:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 3, 5, skip_transparent=True)
    elif fi == 21:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 11, 5, skip_transparent=True)
    elif fi == 22:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 11, 8, skip_transparent=True)
    elif fi == 24:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT, 10, 7, skip_transparent=True)
    elif fi == 25:
        _stamp_pattern(box, ELWOOD_FACE_RIGHT_4, 12, 9, skip_transparent=True)
    return box


def apply_shirt_tie_plus(fi, box, is_elwood=False):
    """Aplica Proposta 3 (F+B+C) a la camisa i corbata de Jake i Elwood Plus:
    blanc pur (15) a l'esquerra, corbata negra (11) al centre i blau clar (12)
    a la dreta i sota la corbata."""
    if fi in (5, 6, 7, 8, 9, 21, 22, 23, 24, 25, 26, 27, 28):
        return box
    if not is_elwood and fi == 19:
        return box

    y_lo, y_hi = (12, 22) if not is_elwood else (11, 21)
    x_lo, x_hi = (6, 13) if not is_elwood else (5, 11)
    shirt_pens = (8, 12, 15)

    row_spans = {}
    for y in range(y_lo, y_hi):
        xs = [x for x in range(x_lo, x_hi + 1) if box[y][x] in shirt_pens]
        if not xs:
            continue
        runs = []
        cur = [xs[0]]
        for x in xs[1:]:
            if x == cur[-1] + 1:
                cur.append(x)
            else:
                runs.append(cur)
                cur = [x]
        runs.append(cur)
        best = max(runs, key=lambda r: (len(r), -abs((r[0] + r[-1]) / 2.0 - 9.0)))
        row_spans[y] = best

    if not row_spans:
        return box

    ys = sorted(row_spans.keys())
    y_top, y_bot = ys[0], ys[-1]
    wide_centers = [(row_spans[y][0] + row_spans[y][-1]) / 2.0 for y in ys if len(row_spans[y]) >= 2]
    if not wide_centers:
        for y in ys:
            for x in row_spans[y]:
                box[y][x] = 15 if y < y_bot else 12
        return box

    tie_x = round(sum(wide_centers) / len(wide_centers))
    tie_y0 = y_top + 1 if (y_bot - y_top) >= 2 else y_top
    tie_y1 = y_bot - 1 if (y_bot - y_top) >= 2 else y_top
    if tie_y1 - tie_y0 > 3:
        tie_y1 = tie_y0 + 3

    facing_left = (fi == 10)
    for y in ys:
        run = row_spans[y]
        in_tie_y = (tie_y0 <= y <= tie_y1)
        if len(run) >= 3:
            tx = min(max(tie_x, run[0] + 1), run[-1] - 1)
            for x in run:
                if x == tx and in_tie_y:
                    box[y][x] = 11
                elif (x > tx) if facing_left else (x < tx):
                    box[y][x] = 15
                else:
                    box[y][x] = 12
        elif len(run) == 2:
            x0, x1 = run[0], run[1]
            if facing_left:
                box[y][x1] = 15 if y < y_bot else 12
                box[y][x0] = 11 if in_tie_y else 12
            else:
                box[y][x0] = 15 if y < y_bot else 12
                box[y][x1] = 11 if in_tie_y else 12
        else:
            x0 = run[0]
            box[y][x0] = 15 if y < y_bot else 12
    return box


def _stamp_plus_rows(box, y0, x0, rows):
    for dy, s in enumerate(rows):
        for dx, ch in enumerate(s):
            box[y0 + dy][x0 + dx] = _ELWOOD_HEX[ch]


def polish_players_plus(fi, box, is_elwood=False):
    """Retocs finals de silueta, barbeta, boca, ombrejat 12-bit i mitjons blancs (pen 15)."""
    if not is_elwood:
        if fi in (1, 14):
            box[12][10] = 5
            box[13][10] = 7
        elif fi in (2, 4, 12):
            box[11][10] = 5
            box[12][10] = 7
        elif fi == 3:
            _stamp_plus_rows(box, 16, 0, (
                "....44BBFBC4....",
                "....BB4BFBC4....",
                "....4BB4FBC4....",
                ".....4B7FBC4....",
                ".....477FCC4....",
                "....4B77C844....",
                "...BBB4BB4B4....",
                "...4BBBBBBBB4...",
            ))
        elif fi in (10, 11):
            box[10][10] = 0
        elif fi == 15:
            _stamp_plus_rows(box, 16, 0, (
                ".....4BBFBC4....",
                ".....4BBFBC4....",
                ".....4BBFBC4....",
                ".....4BBFBC4....",
                ".....4BBFCC4....",
                "....4B4BC844....",
                "...BBB4BB4B4....",
                "...4BBBBBBBB4...",
            ))
        elif fi == 16:
            box[12][10] = 0
            _stamp_plus_rows(box, 13, 0, (
                "....4B48FC4.....",
                "...44BBFBC4.....",
                "...4BBBFBC4.....",
                "...4B4BFBC4.....",
                "...4BBBFBC4.....",
                "...4BB4FCC8.....",
                "...4BBBFCC4..4..",
                "...44444BB444B..",
                ".....4B4B44.BB..",
            ))
        elif fi == 20:
            box[11][12] = 5
            box[11][13] = 0
            _stamp_plus_rows(box, 14, 5, (
                "4B48FC84",
                "4B4BFBCB",
                "4BBBFBCB",
                "4B4BFBCB",
                "4BBBFCC8",
                "4B4BFCCB",
                "4B48C48B",
                "4B44BB4B",
            ))
        elif fi == 27:
            _stamp_plus_rows(box, 17, 7, (
                "7B766",
                "7B667",
                "5B766",
            ))
            box[20][8] = 5
            box[20][9] = 7
            box[20][10] = 7
        jake_socks = {
            4: ((22, 2), (23, 2), (26, 13)),
            5: ((21, 9), (26, 6)),
            9: ((21, 5), (26, 9)),
            10: ((24, 4), (25, 11)),
            11: ((26, 4), (26, 11)),
            16: ((24, 3), (24, 11)),
            19: ((26, 3), (26, 12)),
            21: ((20, 3), (24, 4)),
            24: ((18, 3),),
        }
        for sy, sx in jake_socks.get(fi, ()):
            box[sy][sx] = 15
    else:
        if fi == 4:
            box[11][9] = 5
            _stamp_plus_rows(box, 13, 0, (
                ".....44FC8......",
                ".....4BFBC4.....",
                ".....4BFBCB.....",
                "....4B4FBCB.....",
                ".7.44BBFBC44....",
                ".7C444BFCC84C77.",
                "..7C4B4FCCBC7...",
                "..7..BB4BB447...",
                "..7..BBBBBB.7...",
            ))
        elif fi == 10:
            _stamp_plus_rows(box, 12, 0, (
                "......B4CF4.....",
                ".....4BBCBF4....",
                ".....4BBCBF4B4..",
                "...7CBB4CBF4B4..",
                "...7C4BCBFBB4...",
                "...57.BCBFBB4...",
                "...57.8CCF4B....",
                "......BCCC757...",
                "......B4CC77....",
                ".....4BB4BB4....",
            ))
        elif fi == 16:
            _stamp_plus_rows(box, 13, 0, (
                "....4B45F4......",
                ".....44FBC4.....",
                ".....4BFBC4.....",
                ".....44FBC4.....",
                ".....4BFBC4.....",
                "....4BBFCC8.....",
                "....4BB4BBB4....",
                ".....4BBBBB4....",
                ".....4BBBB4.....",
            ))
        elif fi == 20:
            _stamp_plus_rows(box, 12, 0, (
                ".....44FC84.....",
                ".....4BFBC4.....",
                ".....44FBC4.....",
                ".....4BFBC4.....",
                ".....4BFCC8.....",
                ".....4B4CC4.....",
                ".....4BB4B4.....",
                ".....4BBBB4.....",
                ".....4BB4BB.....",
                ".....4BBBB4.....",
            ))
        elw_socks = {
            0: ((26, 6),),
            1: ((25, 3), (26, 11)),
            2: ((26, 8),),
            3: ((25, 3), (26, 11)),
            4: ((24, 3), (25, 12)),
            5: ((21, 9), (26, 6)),
            9: ((21, 5), (26, 9)),
            10: ((24, 5), (25, 10)),
            11: ((26, 10), (27, 5)),
            12: ((26, 8),),
            13: ((26, 6),),
            14: ((25, 3), (26, 11)),
            15: ((25, 3), (26, 11)),
            16: ((25, 3), (25, 12)),
            17: ((25, 7),),
            18: ((25, 7), (26, 7)),
            20: ((25, 3), (25, 12)),
            24: ((18, 3),),
        }
        for sy, sx in elw_socks.get(fi, ()):
            box[sy][sx] = 15
    return box


def pack_player_rgba_sheet(path, nframes, color_to_pen):
    """Empaqueta un full RGBA 6x5 de cel.les 16x30 a frames nibble 16x30
    (8 B/fila = 240 B/frame, igual que pack_player_nibble_frame)."""
    im = Image.open(path).convert("RGBA")
    assert im.size == (96, 150), im.size
    px = im.load()
    out = bytearray()
    for fi in range(nframes):
        gx = (fi % 6) * 16
        gy = (fi // 6) * 30
        for y in range(30):
            for xb in range(8):
                x = gx + xb * 2
                c0 = px[x, gy + y]
                c1 = px[x + 1, gy + y]
                assert c0 in color_to_pen, (path, fi, y, x, c0)
                assert c1 in color_to_pen, (path, fi, y, x + 1, c1)
                p0 = color_to_pen[c0]
                p1 = color_to_pen[c1]
                out.append((p0 << 4) | p1)
    assert len(out) == nframes * 240, len(out)
    return bytes(out)


def build_front_plus(spr_frames):
    # 1. SPLASH_P: art editat de la versio CPC 6128 (credits TITUS 1991 /
    #    CPC 6128 PORT BY XEVIMET4L 2026) remapat a la paleta 12-bit DOS de PRES.SQZ.
    _, _, pal_splash, _ = extract_ilbm_pal12(os.path.join(BBDATA, "PRES.SQZ"))
    splash_src = open(os.path.join(BBDATA, "SPLASH.BIN"), "rb").read()
    assert len(splash_src) == 16384
    splash_src_pal = load_palette_json_rgb4(
        os.path.join(GRAPHICS_EDIT, "screen_splash", "palette.json"))
    splash_lut = nearest_palette_lut(splash_src_pal, pal_splash)
    splash_bin = remap_mode0_bytes(splash_src, splash_lut)
    open(os.path.join(OUT_DIR, "SPLASH_P.BIN"), "wb").write(splash_bin)
    open(os.path.join(OUT_DIR, "SPLASH_P.PAL12"), "wb").write(rgb12_to_asic_bytes(pal_splash))

    # 2. SELECT_P (CHOIX.SQZ): pens 5=FDA, 12=FFF, 15=66A, 11=000 lliures per ballarins!
    # Cons: esq=3, oval esq=10; dret=2, oval dret=9. Inicialment Jake encès (3/10 brillant).
    _, _, pal_sel_raw, px_sel = extract_ilbm_pal12(os.path.join(BBDATA, "CHOIX.SQZ"))
    pal_select = list(pal_sel_raw)
    pal_select[3] = (15, 14, 7)    # Focus esquerre encès (groc càlid DOS)
    pal_select[10] = (15, 15, 10)  # Oval esquerre il·luminat
    pal_select[2] = (0, 1, 4)      # Focus dret apagat (blau nit)
    pal_select[9] = (0, 1, 6)      # Oval dret apagat
    pal_select[12] = (15, 15, 15)  # Camisa blanca pura dels ballarins
    select_bin = interleave_160x200(px_sel, row_offset=0)
    open(os.path.join(OUT_DIR, "SELECT_P.BIN"), "wb").write(select_bin)
    open(os.path.join(OUT_DIR, "SELECT_P.PAL12"), "wb").write(rgb12_to_asic_bytes(pal_select))

    # DANCE20_P: 20 frames 16x30 Mode 0 (480 B/f = 9600 B) amb colors reals SELECT_P
    # Mateixa ordenacio i geometria (peus alineats) que tools/gen_select_dance.py.
    sel_spr_map = {
        0: None,
        11: 11, 4: 11, 2: 11,   # Negre / contorn
        15: 12,                 # Camisa blanca pura (pen 12 = FFF)
        12: 12,
        5: 5,                   # Pell clara (pen 5 = FDA)
        7: 7,                   # Pell ombra (pen 7 = F87)
        8: 15,                  # Vestit blau (pen 15 = 66A)
    }
    blob = bytearray()
    for idx in gsd.ORDER:
        w, h, px = spr_frames[idx]
        cv = [[None] * 16 for _ in range(30)]
        for sy in range(30):
            if h <= 30:
                y = sy - (30 - h)
                if not (0 <= y < h):
                    continue
            elif sy < 8:
                y = sy
            elif sy >= 24:
                y = h - 30 + sy
            else:
                y = 8 + ((sy - 8) * (h - 14)) // 16
            for xm in range(16):
                p0 = px[y][xm * 2] if xm * 2 < w else 0
                p1 = px[y][xm * 2 + 1] if (xm * 2 + 1) < w else 0
                v = pick_dos_spr_pixel(p0, p1)
                cv[sy][xm] = sel_spr_map.get(v, 15 if v else None)
        gsd.polish_dance_frame(cv, idx, 11, 12)
        for y in range(30):
            for xb in range(0, 16, 2):
                a, b = cv[y][xb], cv[y][xb + 1]
                blob.append(gsd.pack(15 if a is None else 0, 15 if b is None else 0))
                blob.append(gsd.pack(0 if a is None else a, 0 if b is None else b))
    assert len(blob) == 9600
    open(os.path.join(OUT_DIR, "DANCE20_P.BIN"), "wb").write(bytes(blob))

    # 3. MAP_P (INTER.SQZ) + MAPSTICK_P
    _, _, pal_map, px_map = extract_ilbm_pal12(os.path.join(BBDATA, "INTER.SQZ"))
    map_bin = interleave_160x200(px_map, row_offset=0)
    open(os.path.join(OUT_DIR, "MAP_P.BIN"), "wb").write(map_bin)
    open(os.path.join(OUT_DIR, "MAP_P.PAL12"), "wb").write(rgb12_to_asic_bytes(pal_map))

    # Sticker nota musical (SQV #126, 48x34 -> 24x34 Mode 0, 1088 B) + dash (#125, 16x6 -> 8x6, 96 B)
    # Remapa cada color DOS del sticker (en paleta MAG.CK1) al pen més proper de MAP_P (INTER.SQZ)
    _, _, mag_pal12, _ = extract_ilbm_pal12(os.path.join(BBDATA, "MAG.CK1"))
    def closest_in_pal(rgb12, target_pal):
        return min(range(len(target_pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(rgb12, target_pal[i])))

    stick_lut = {0: None}
    for i in range(1, 16):
        stick_lut[i] = closest_in_pal(mag_pal12[i], pal_map)

    stick_bin = bytearray()
    for sqv_idx, wm, hm, pad_pairs in ((126, 24, 34, 16), (125, 8, 6, 8)):
        sw, sh, spx = spr_frames[sqv_idx]
        for y in range(hm):
            row_pairs = 0
            for xb in range(wm // 2):
                x0 = xb * 2
                a = pick_dos_spr_pixel(spx[y][x0 * 2], spx[y][x0 * 2 + 1]) if y < sh and x0 * 2 + 1 < sw else 0
                b = pick_dos_spr_pixel(spx[y][(x0 + 1) * 2], spx[y][(x0 + 1) * 2 + 1]) if y < sh and (x0 + 1) * 2 + 1 < sw else 0
                pa, pb = stick_lut[a], stick_lut[b]
                inv, img = encode_m0_mask_pair(pa, pb)
                stick_bin.extend((inv, img))
                row_pairs += 1
            while row_pairs < pad_pairs:
                stick_bin.extend((0xFF, 0x00))
                row_pairs += 1
    assert len(stick_bin) == 1184, len(stick_bin)
    open(os.path.join(OUT_DIR, "MAPSTICK_P.BIN"), "wb").write(bytes(stick_bin))

    return pal_splash, pal_select, pal_map


def build_tilesets_plus():
    """Converteix els tilesets compactes editats de la versio CPC 6128
    (TILESETC0..5.BIN, pens de graphics_edit/levelN/palette.json) a la
    paleta 12-bit DOS CK1, mantenint l'ordre compacte que espera el joc."""
    level_bg_pals = []
    for lid in range(6):
        ck_pal = extract_ilbm_pal12(os.path.join(BBDATA, LEVEL_CK1[lid]))[2]
        level_bg_pals.append(ck_pal)
        open(os.path.join(OUT_DIR, f"LEVEL_BG_{lid}.PAL12"), "wb").write(rgb12_to_asic_bytes(ck_pal))

        src_pal = load_palette_json_rgb4(
            os.path.join(GRAPHICS_EDIT, LEVEL_FOLDERS[lid], "palette.json"))
        ts_c = open(os.path.join(BBDATA, f"TILESETC{lid}.BIN"), "rb").read()
        assert len(ts_c) % 64 == 0
        lut = injective_palette_lut(src_pal, ck_pal, used_mode0_pens(ts_c))
        comp_plus = remap_mode0_bytes(ts_c, lut)
        out_p = os.path.join(OUT_DIR, f"TILESETP{lid}.BIN")
        open(out_p, "wb").write(comp_plus)
        print("TILESETP%d: %d tiles (%d B), TILESETC editat + paleta CK1" % (
            lid, len(ts_c) // 64, len(comp_plus)))
    return level_bg_pals

def build_players_and_extra_plus(spr_frames, mag_pal12):
    player_lut = list(range(16))
    player_lut[0] = 0
    player_lut[10] = 8  # estrelles Elwood dazed -> cyan #4AF (com Jake)
    for p in range(1, 16):
        if p not in LOCKED_SPR_PENS and p != 10:
            player_lut[p] = min(LOCKED_SPR_PENS, key=lambda k: _rgb12_dist2(mag_pal12[p], mag_pal12[k]))

    # Jake (29 frames x 240 B = 6960 B)
    jake = bytearray()
    for fi, (_, idx) in enumerate(GAME_FRAMES_JAKE):
        raw = pack_player_nibble_frame(
            spr_frames, idx, is_swim=(idx in (45, 46, 47, 48, 49)), is_float=(idx == 39)
        )
        box = [
            [player_lut[(raw[y * 8 + (x >> 1)] >> (4 if (x & 1) == 0 else 0)) & 0xF] for x in range(16)]
            for y in range(30)
        ]
        apply_shirt_tie_plus(fi, box, is_elwood=False)
        polish_players_plus(fi, box, is_elwood=False)
        jake += pack_nibble_box(box)
    jake_bytes = bytes(jake)
    assert len(jake_bytes) == len(GAME_FRAMES_JAKE) * 240
    assert all(p == 0 or p in LOCKED_SPR_PENS for b in jake_bytes for p in ((b >> 4) & 0xF, b & 0xF))
    open(os.path.join(OUT_DIR, "JAKE_P.BIN"), "wb").write(jake_bytes)

    # Elwood (29 frames x 240 B = 6960 B): conversio DOS 15 colors (estil Jake)
    # amb smart-fit vertical per als frames h=31..35 (sense retallar barret/mans)
    # i unificacio canonica de cap/cara als frames de perfil i carga.
    elwood = bytearray()
    for fi, (_, idx) in enumerate(GAME_FRAMES_ELWOOD):
        box = pack_player_smart_frame(
            spr_frames, idx, is_swim=(idx in (95, 96, 97, 98, 99)), is_float=(idx == 89)
        )
        for y in range(30):
            for x in range(16):
                box[y][x] = player_lut[box[y][x]]
        unify_elwood_face(fi, box)
        apply_shirt_tie_plus(fi, box, is_elwood=True)
        polish_players_plus(fi, box, is_elwood=True)
        elwood += pack_nibble_box(box)
    elwood_bytes = bytes(elwood)
    assert len(elwood_bytes) == len(GAME_FRAMES_ELWOOD) * 240
    assert all(p == 0 or p in LOCKED_SPR_PENS for b in elwood_bytes for p in ((b >> 4) & 0xF, b & 0xF))
    open(os.path.join(OUT_DIR, "ELWOOD_P.BIN"), "wb").write(elwood_bytes)

    # EXTRA_P.BIN:
    #   +0   BOX (16x16 = 128 B) des del tile 19 de TILESETP0.BIN (convertit 2px/byte)
    #   +128 BALLOON (16x28 = 224 B) des de SPRITE.SQV[103]
    #   +352 UMBRELLA (16x32 = 256 B) des de SPRITE.SQV[107] (37px DOS escalats netament a 16px Mode-0)
    #   +608 BUBBLE (16x16 = 128 B) petita bombolla d'aigua 8x8 centrada
    # Tile 19 de l'art editat CPC 6128 (tileset_edit.png), remapat amb la
    # mateixa LUT que TILESETP0 (pens classics -> pens CK1).
    ts_c0 = open(os.path.join(BBDATA, "TILESETC0.BIN"), "rb").read()
    src_pal0 = load_palette_json_rgb4(
        os.path.join(GRAPHICS_EDIT, LEVEL_FOLDERS[0], "palette.json"))
    tile_lut0 = injective_palette_lut(src_pal0, mag_pal12, used_mode0_pens(ts_c0))
    im_t0 = Image.open(os.path.join(GRAPHICS_EDIT, LEVEL_FOLDERS[0], "edit", "tileset_edit.png")).convert("RGB")
    box_grid = []
    tx19 = (19 % 16) * 8
    ty19 = (19 // 16) * 16
    for y in range(16):
        row = []
        for x in range(8):
            rgb4 = tuple(v >> 4 for v in im_t0.getpixel((tx19 + x, ty19 + y)))
            pen = min(range(16), key=lambda p: _rgb12_dist2(rgb4, src_pal0[p]))
            v = tile_lut0[pen]
            # A les sprites HW el pen 0 es transparent: si la caixa te 0
            # intern el deixem 11 (negre solid) a les vores.
            row.append(11 if v == 0 else v)
        row += [0] * 8
        box_grid.append(row)
    box_bytes = pack_nibble_box(box_grid)
    assert len(box_bytes) == 128

    # BALLOON: SQV[103] (16x28 DOS -> 8 px Mode 0 x 28 files, dins box 16x28 -> 224 B)
    bw, bh, bpx = spr_frames[103]
    bal_box = [[0] * 16 for _ in range(28)]
    for y in range(bh):
        for xm in range(8):
            bal_box[y][xm] = pick_dos_spr_pixel(bpx[y][xm * 2], bpx[y][xm * 2 + 1])
    balloon_bytes = pack_nibble_box(bal_box)
    assert len(balloon_bytes) == 224

    # UMBRELLA: SQV[107] (content x=5..41 = 37 DOS px x 32 scanlines -> 16 px Mode-0 x 32 -> 256 B)
    uw, uh, upx = spr_frames[107]
    umb_box = [[0] * 16 for _ in range(32)]
    for y in range(32):
        for xm in range(16):
            xdos0 = 5 + (xm * 37) // 16
            xdos1 = min(41, xdos0 + 1)
            umb_box[y][xm] = pick_dos_spr_pixel(upx[y][xdos0], upx[y][xdos1])
    umb_bytes = pack_nibble_box(umb_box)
    assert len(umb_bytes) == 256

    # BUBBLE (16x16 = 128 B): petita bombolla celeste (pen 8 cyan + 15 blanc glint + 4 contorn)
    bub_grid = [[0] * 16 for _ in range(16)]
    bub_art = [
        "....4884....",
        "...8FF884...",
        "..8F888884..",
        "..88888884..",
        "...488884...",
        "....4444....",
    ]
    for r, line in enumerate(bub_art):
        for c, ch in enumerate(line):
            v = {".": 0, "4": 4, "8": 8, "F": 15}[ch]
            bub_grid[4 + r][2 + c] = v
    bub_bytes = pack_nibble_box(bub_grid)
    assert len(bub_bytes) == 128

    extra = remap_nibble_bytes(box_bytes + balloon_bytes + umb_bytes + bub_bytes, player_lut)
    assert len(extra) == 736
    assert all(p == 0 or p in LOCKED_SPR_PENS for b in extra for p in ((b >> 4) & 0xF, b & 0xF))
    open(os.path.join(OUT_DIR, "EXTRA_P.BIN"), "wb").write(extra)
    print("PLAYERS_P: JAKE_P=%d B, ELWOOD_P=%d B, EXTRA_P=%d B" % (len(jake_bytes), len(elwood_bytes), len(extra)))


def pack_enemy_nibble_cell(px, w, h):
    w_m0 = (w + 1) // 2
    x_shift = (16 - w_m0) // 2
    y_shift = 32 - h
    box = [[0] * 16 for _ in range(32)]
    for y in range(h):
        oy = y + y_shift
        if 0 <= oy < 32:
            for xm in range(16):
                xdos = (xm - x_shift) * 2
                p0 = px[y][xdos] if 0 <= xdos < w else 0
                p1 = px[y][xdos + 1] if 0 <= (xdos + 1) < w else 0
                box[oy][xm] = pick_dos_spr_pixel(p0, p1)
    return pack_nibble_box(box)


def build_enemies_plus(level_bg_pals):
    def crop(px, w, h):
        xs = [x for y in range(h) for x in range(w) if px[y][x] != 0]
        ys = [y for y in range(h) for x in range(w) if px[y][x] != 0]
        if not xs:
            return px, w, h
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if x1 - x0 + 1 > 32:
            x1 -= (x1 - x0 + 1) - 32
        if y1 - y0 + 1 > 32:
            y0 += (y1 - y0 + 1) - 32
        cw, ch = x1 - x0 + 1, y1 - y0 + 1
        out = [[0] * cw for _ in range(ch)]
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                out[y - y0][x - x0] = px[y][x]
        return out, cw, ch

    raw_cells = []

    # L1 (ENEMIP1): CELLS 0..12 + cell 13 projectiles + POSE_CELLS 14..15
    frs1 = load_sqv_frames(os.path.join(BBDATA, "ENEMI1.SQV"))
    cells1 = [bytes(256) for _ in range(16)]
    for ci, (_, idx) in enumerate(ge1.CELLS):
        w, h, px = frs1[idx]
        px, w, h = crop(px, w, h)
        cells1[ci] = pack_enemy_nibble_cell(px, w, h)
    # cell 13 projectiles (ou r0..12, bala r13..18, plat r19..29)
    pbox1 = [[0] * 16 for _ in range(32)]
    for sqv_idx, row_start in ((20, 0), (12, 13), (40, 19)):
        w, h, px = frs1[sqv_idx]
        x_shift = (16 - ((w + 1) // 2)) // 2
        for y in range(min(h, 32 - row_start)):
            for xm in range(16):
                xdos = (xm - x_shift) * 2
                p0 = px[y][xdos] if 0 <= xdos < w else 0
                p1 = px[y][xdos + 1] if 0 <= (xdos + 1) < w else 0
                v = pick_dos_spr_pixel(p0, p1)
                if v:
                    pbox1[row_start + y][xm] = v
    cells1[13] = pack_nibble_box(pbox1)
    for pi, (_, idx) in enumerate(ge1.POSE_CELLS):
        w, h, px = frs1[idx]
        px, w, h = crop(px, w, h)
        cells1[14 + pi] = pack_enemy_nibble_cell(px, w, h)
    raw_cells1_proj = cells1[13]
    raw_cells.append(cells1)

    # L2 (ENEMIP2)
    frs2 = load_sqv_frames(os.path.join(BBDATA, "ENEMI2.SQV"))
    cells2 = [bytes(256) for _ in range(16)]
    for cell, idx in ge2.CELLS:
        w, h, px = frs2[idx]
        px, w, h = crop(px, w, h)
        cells2[cell] = pack_enemy_nibble_cell(px, w, h)
    pbox2 = [[0] * 16 for _ in range(32)]
    for sqv_idx, row_start in ((32, 0), (18, 7), (34, 16)):
        w, h, px = frs2[sqv_idx]
        px, w, h = crop(px, w, h)
        x_shift = (16 - ((w + 1) // 2)) // 2
        for y in range(min(h, 32 - row_start)):
            for xm in range(16):
                xdos = (xm - x_shift) * 2
                p0 = px[y][xdos] if 0 <= xdos < w else 0
                p1 = px[y][xdos + 1] if 0 <= (xdos + 1) < w else 0
                v = pick_dos_spr_pixel(p0, p1)
                if v:
                    pbox2[row_start + y][xm] = v
    cells2[13] = pack_nibble_box(pbox2)
    raw_cells.append(cells2)

    # L3 (ENEMIP3)
    frs3 = load_sqv_frames(os.path.join(BBDATA, "ENEMI3.SQV"))
    cells3 = [bytes(256) for _ in range(16)]
    for cell, idx in ge3.CELLS:
        w, h, px = frs3[idx]
        px, w, h = crop(px, w, h)
        cells3[cell] = pack_enemy_nibble_cell(px, w, h)
    cells3[13] = raw_cells1_proj
    for cell, fidx, row0, xs in ge3.PROJECTILE_CELLS:
        w, h, px = frs3[fidx]
        box = [[0] * 16 for _ in range(32)]
        for y in range(min(h, 32 - row0)):
            for xm in range(16 - xs):
                xdos = xm * 2
                p0 = px[y][xdos] if xdos < w else 0
                p1 = px[y][xdos + 1] if (xdos + 1) < w else 0
                box[row0 + y][xs + xm] = pick_dos_spr_pixel(p0, p1)
        cells3[cell] = pack_nibble_box(box)
    raw_cells.append(cells3)

    # L4 (ENEMIP4)
    frs4 = load_sqv_frames(os.path.join(BBDATA, "ENEMI4.SQV"))
    cells4 = [bytes(256) for _ in range(16)]
    for cell, idx in ge4.CELLS:
        w, h, px = frs4[idx]
        px, w, h = crop(px, w, h)
        cells4[cell] = pack_enemy_nibble_cell(px, w, h)
    raw_cells.append(cells4)

    # L5 (ENEMIP5)
    frs5 = load_sqv_frames(os.path.join(BBDATA, "ENEMI5.SQV"))
    cells5 = [bytes(256) for _ in range(16)]
    for cell, idx in ge5.CELLS:
        w, h, px = frs5[idx]
        px, w, h = crop(px, w, h)
        cells5[cell] = pack_enemy_nibble_cell(px, w, h)
    pbox5 = [[0] * 16 for _ in range(32)]
    for sqv_idx, row_start in ((4, 0), (32, 13), (12, 19)):
        w, h, px = frs5[sqv_idx]
        px, w, h = crop(px, w, h)
        x_shift = (16 - ((w + 1) // 2)) // 2
        for y in range(min(h, 32 - row_start)):
            for xm in range(16):
                xdos = (xm - x_shift) * 2
                p0 = px[y][xdos] if 0 <= xdos < w else 0
                p1 = px[y][xdos + 1] if 0 <= (xdos + 1) < w else 0
                v = pick_dos_spr_pixel(p0, p1)
                if v:
                    pbox5[row_start + y][xm] = v
    cells5[13] = pack_nibble_box(pbox5)
    raw_cells.append(cells5)

    # L6 (ENEMIP6)
    frs6 = load_sqv_frames(os.path.join(BBDATA, "ENEMI6.SQV"))
    cells6 = [bytes(256) for _ in range(16)]
    for cell, idx in ge6.CELLS:
        w, h, px = frs6[idx]
        px, w, h = crop(px, w, h)
        cells6[cell] = pack_enemy_nibble_cell(px, w, h)
    cells6[13] = raw_cells1_proj
    raw_cells.append(cells6)

    # Construeix LEVEL_SPR_0..5.PAL12 amb els 9 pens de Jake/Elwood fixats a MAG.CK1 i
    # els 6 pens restants dedicats als colors unics d'enemics (i caixes) de cada nivell + remap
    mag_pal = level_bg_pals[0]
    level_spr_pals = []
    crate_boxes = []
    for lid in range(6):
        trig_data = open(os.path.join(BBDATA, f"TRIGC{lid}.BIN"), "rb").read()
        t_crate = next((i for i in range(len(trig_data) // 5) if trig_data[i * 5] == 5), 19)
        ts_data = open(os.path.join(OUT_DIR, f"TILESETP{lid}.BIN"), "rb").read()
        tile_bytes = ts_data[t_crate * 64:(t_crate + 1) * 64]
        crate_grid = []
        for y in range(16):
            crow = []
            for xb in range(4):
                b = tile_bytes[y * 4 + xb]
                crow.append(((b >> 7) & 1) | (((b >> 3) & 1) << 1) | (((b >> 5) & 1) << 2) | (((b >> 1) & 1) << 3))
                crow.append(((b >> 6) & 1) | (((b >> 2) & 1) << 1) | (((b >> 4) & 1) << 2) | ((b & 1) << 3))
            crate_grid.append(crow)

        if lid == 0:
            spr_pal = list(mag_pal)
            final_cells = raw_cells[0]
            avg_err = 0.0
        else:
            src_pal = level_bg_pals[lid]
            counts = [0] * 16
            for ci, cell_bytes in enumerate(raw_cells[lid]):
                if lid in (2, 5) and ci == 13:
                    continue
                for b in cell_bytes:
                    counts[(b >> 4) & 0xF] += 1
                    counts[b & 0xF] += 1
            for crow in crate_grid:
                for p in crow:
                    if p != 0:
                        counts[p] += 8
            counts[0] = 0

            spr_pal = [(0, 0, 0)] * 16
            for p in LOCKED_SPR_PENS:
                spr_pal[p] = mag_pal[p]
            cur_cols = [spr_pal[p] for p in LOCKED_SPR_PENS]
            for slot in FREE_SPR_PENS:
                best_p = None
                best_score = -1
                for p in range(1, 16):
                    if counts[p] == 0:
                        continue
                    d = min(_rgb12_dist2(src_pal[p], cc) for cc in cur_cols)
                    score = counts[p] * d
                    if score > best_score:
                        best_score = score
                        best_p = p
                if best_p is not None and best_score > 0:
                    spr_pal[slot] = src_pal[best_p]
                    cur_cols.append(src_pal[best_p])
                else:
                    spr_pal[slot] = (0, 0, 0)

            enemy_lut = [0] + [
                min(range(1, 16), key=lambda k: _rgb12_dist2(src_pal[p], spr_pal[k]))
                for p in range(1, 16)
            ]
            l1_lut = [0] + [
                min(range(1, 16), key=lambda k: _rgb12_dist2(mag_pal[p], spr_pal[k]))
                for p in range(1, 16)
            ]
            tot_px = sum(counts) or 1
            err_sum = sum(
                counts[p] * (_rgb12_dist2(src_pal[p], spr_pal[enemy_lut[p]]) ** 0.5)
                for p in range(1, 16) if counts[p] > 0
            )
            avg_err = err_sum / tot_px

            final_cells = [
                remap_nibble_bytes(cb, l1_lut if (lid in (2, 5) and ci == 13) else enemy_lut)
                for ci, cb in enumerate(raw_cells[lid])
            ]

        black_pen = min(range(1, 16), key=lambda k: _rgb12_dist2((0, 0, 0), spr_pal[k]))
        crate_lut = [black_pen] + [
            min(range(1, 16), key=lambda k: _rgb12_dist2(level_bg_pals[lid][p], spr_pal[k]))
            for p in range(1, 16)
        ]
        crate_err = max(
            (_rgb12_dist2(level_bg_pals[lid][p], spr_pal[crate_lut[p]]) ** 0.5)
            for crow in crate_grid for p in crow if p != 0
        ) if any(p != 0 for crow in crate_grid for p in crow) else 0.0
        crate_box = [[crate_lut[p] for p in crow] + [0] * 8 for crow in crate_grid]
        crate_boxes.append(pack_nibble_box(crate_box))

        level_spr_pals.append(spr_pal)
        open(os.path.join(OUT_DIR, f"LEVEL_SPR_{lid}.PAL12"), "wb").write(rgb12_to_asic_bytes(spr_pal[1:]))
        open(os.path.join(OUT_DIR, f"ENEMIP{lid+1}.BIN"), "wb").write(b"".join(final_cells))
        print("ENEMIP%d: 4096 B, avg_rgb_err=%.2f, crate_t=%d max_err=%.2f" %
              (lid + 1, avg_err, t_crate, crate_err))
    extra_path = os.path.join(OUT_DIR, "EXTRA_P.BIN")
    extra_base = open(extra_path, "rb").read()[:736]
    assert len(extra_base) == 736
    open(extra_path, "wb").write(extra_base + b"".join(crate_boxes))
    print("EXTRA_P: %d B (base 736 + 6x128 caixes)" % (736 + 6 * 128))
    return level_spr_pals


def build_machinery_and_gameover(spr_frames, level_bg_pals):
    def encode_masked_sqv(px, w, h, target_w_px):
        data = bytearray()
        for y in range(h):
            for xb in range(target_w_px // 2):
                x0 = xb * 2
                l = pick_dos_spr_pixel(px[y][x0 * 2], px[y][x0 * 2 + 1]) if (x0 * 2) < w else 0
                r = pick_dos_spr_pixel(px[y][(x0 + 1) * 2], px[y][(x0 + 1) * 2 + 1]) if ((x0 + 1) * 2) < w else 0
                inv, img = encode_m0_mask_pair(None if l == 0 else l, None if r == 0 else r)
                data.extend((inv, img))
        return bytes(data)

    frs1 = load_sqv_frames(os.path.join(BBDATA, "ENEMI1.SQV"))
    ew, eh, epx = frs1[0]
    elev_p = encode_masked_sqv(epx, ew, eh, 16)
    assert len(elev_p) == 224
    open(os.path.join(OUT_DIR, "ELEV_P.BIN"), "wb").write(elev_p)

    frs2 = load_sqv_frames(os.path.join(BBDATA, "ENEMI2.SQV"))
    pw, ph, ppx = frs2[33]
    press_p = encode_masked_sqv(ppx, pw, ph, 24)
    assert len(press_p) == 792
    open(os.path.join(OUT_DIR, "PRESS_P.BIN"), "wb").write(press_p)

    frs5 = load_sqv_frames(os.path.join(BBDATA, "ENEMI5.SQV"))
    sw, sh, spx = frs5[0]
    scaf_p = encode_masked_sqv(spx, sw, sh, 24)
    assert len(scaf_p) == 528
    open(os.path.join(OUT_DIR, "SCAFFOLD_P.BIN"), "wb").write(scaf_p)

    frs6 = load_sqv_frames(os.path.join(BBDATA, "ENEMI6.SQV"))
    lw, lh, lpx = frs6[14]
    lift6_p = encode_masked_sqv(lpx, lw, lh, 16)
    assert len(lift6_p) == 224
    open(os.path.join(OUT_DIR, "LIFT6_P.BIN"), "wb").write(lift6_p)

    # GAMEOVER_P0..5: mapeja els colors DOS de SPRITE.SQV[127] (paleta MAG) a CK1[lid]
    mag_pal = level_bg_pals[0]
    gw, gh, gpx = spr_frames[127]
    assert gw == 160 and gh == 34
    for lid in range(6):
        pal = level_bg_pals[lid]
        lut = [min(range(16), key=lambda k: sum((a - b) ** 2 for a, b in zip(mag_pal[i], pal[k]))) for i in range(16)]
        raw = bytearray()
        for y in range(34):
            for xb in range(40):
                x0 = xb * 2
                a = lut[pick_dos_spr_pixel(gpx[y][x0 * 2], gpx[y][x0 * 2 + 1])]
                b = lut[pick_dos_spr_pixel(gpx[y][(x0 + 1) * 2], gpx[y][(x0 + 1) * 2 + 1])]
                raw.append(encode_m0_byte(a, b))
        assert len(raw) == 1360
        open(os.path.join(OUT_DIR, f"GAMEOVER_P{lid}.BIN"), "wb").write(bytes(raw))
    print("MACHINERY & GAMEOVER_P0..5 generats")


def build_hud_plus(spr_frames):
    """Genera HUD_P.BIN (41 x 24 B = 984 B) i HUD_P.PAL12 (32 B) en format Static Split Screen (sy=0,1)."""
    # Paleta dedicada HUD 12-bit fidel a DOS:
    # 0=FFF blanc, 1=FDA pell clara, 2=989 gris acer, 3=669 gris fosc,
    # 4=147 blau vestit, 5=DB9 pell mitja, 6=E11 vermell brillant cor,
    # 7=F87 pell fosca, 8=4AF blau cel banda, 9=900 vermell ombra cor,
    # 10=49E blau mitja, 11=000 negre pur, 12=BCF blanc gelat,
    # 13=E60 taronja accent, 14=FB0 or/groc instrument, 15=853 marro guitarra
    hud_pal12 = [
        (15, 15, 15), (15, 13, 10), (9, 8, 9), (6, 6, 9),
        (1, 4, 7),    (13, 11, 9),  (14, 1, 1), (15, 8, 7),
        (4, 10, 15),  (9, 0, 0),    (4, 9, 14), (0, 0, 0),
        (11, 12, 15), (14, 6, 0),   (15, 11, 0),(8, 5, 3),
    ]
    open(os.path.join(OUT_DIR, "HUD_P.PAL12"), "wb").write(rgb12_to_asic_bytes(hud_pal12))

    # IMPORTANT: en Split Screen (sy=0, sy=1), les 12 files de la barra del HUD viuen als scanlines
    # 2..7 de sy=0 i 0..5 de sy=1 (o directament y=2..13 -> ra=(y&7), sy=(y>>3)):
    # Per mantenir 100% compatibilitat amb grid_to_strip24() i hud_blit_columns() (bytes 0..11 a sy=0 ra=2..7,
    # bytes 12..23 a sy=1 ra=0..5), reutilitzem EXACTAMENT l'ordenacio de grid_to_strip24!
    def grid_to_strip24_split(grid12x4):
        out = []
        for y in range(6):
            out.append(encode_m0_byte(grid12x4[y][0], grid12x4[y][1]))
            out.append(encode_m0_byte(grid12x4[y][2], grid12x4[y][3]))
        for y in range(6, 12):
            out.append(encode_m0_byte(grid12x4[y][0], grid12x4[y][1]))
            out.append(encode_m0_byte(grid12x4[y][2], grid12x4[y][3]))
        assert len(out) == 24
        return out

    _, _, px124 = spr_frames[124]
    bar_map = {11: 11, 4: 4, 3: 3, 8: 8, 15: 0, 5: 1}
    bar_rows = [bar_map.get(px124[y][10], 11) for y in range(12)]
    strip_bar = [[bar_rows[y]] * 4 for y in range(12)]
    strip_cap_l = [[bar_map.get(px124[y][xm * 2], 11) for xm in range(4)] for y in range(12)]
    strip_cap_r = [[bar_map.get(px124[y][312 + xm * 2], 11) for xm in range(4)] for y in range(12)]

    # Jake & Elwood icons (8x12): aprofitem pell clara/mitja/ombra (1, 7) + camisa (0) + vestit (4, 11)
    icon_pen = {"#": 11, "B": 4, "P": 1, "S": 7, "W": 0}
    jake_ascii = [
        "..B###..",
        ".###B#..",
        ".##BB##.",
        ".######.",
        ".###PPS.",
        "##B####.",
        "###SP##.",
        ".##PPPS.",
        ".#P#PPS.",
        ".#S#PP#.",
        ".###PPS.",
        ".B####..",
    ]
    elwood_ascii = [
        "...##...",
        "..####..",
        ".##BB##.",
        "B#######",
        ".####PP.",
        ".##B###.",
        ".###S##.",
        ".#P#PPS.",
        ".#S##PP.",
        "..###S#.",
        "..###PP.",
        "..##WW#.",
    ]
    jake_grid = [[bar_rows[y] if c == "." else icon_pen[c] for c in jake_ascii[y]] for y in range(12)]
    elwood_grid = [[bar_rows[y] if c == "." else icon_pen[c] for c in elwood_ascii[y]] for y in range(12)]

    # Instruments (5 slots: DOS off 135..139, on 140..144) en 16 colors reals
    off_map = {11: 11, 4: 3, 3: 2, 8: 2, 15: 12}
    on_map = {11: 11, 4: 4, 3: 3, 8: 8, 7: 13, 5: 14, 15: 0, 2: 15, 13: 6}
    inst_grids = []
    for slot in range(5):
        _, _, px_ioff = spr_frames[135 + slot]
        _, _, px_ion = spr_frames[140 + slot]
        ioff_g, ion_g = [], []
        for y in range(12):
            ro, rn = [], []
            for xm in range(8):
                v0 = pick_dos_spr_pixel(px_ioff[y][xm * 2], px_ioff[y][xm * 2 + 1])
                ro.append(off_map.get(v0, 2 if v0 else 11))
                v1 = pick_dos_spr_pixel(px_ion[y][xm * 2], px_ion[y][xm * 2 + 1])
                rn.append(on_map.get(v1, 14 if v1 else 11))
            ioff_g.append(ro)
            ion_g.append(rn)
        inst_grids.append((ioff_g, ion_g))

    vinyl_map = {"B": 11, "4": 4, "G": 2, "L": 12, "W": 0}
    vinyl_ascii = [
        "........", "..BBBB..", ".B4GBBB.", ".BB4BBB.",
        "BBGLLBBB", "B4BWWBBB", "BBBWWBBB", "BBBLLGBB",
        ".BBB4BB.", ".BBBB4B.", "..BBBB..", "........",
    ]
    vinyl_grid = [[bar_rows[y] if c == "." else vinyl_map[c] for c in vinyl_ascii[y]] for y in range(12)]

    _, _, px120 = spr_frames[120]
    heart_grid = []
    for y in range(12):
        row = []
        for xm in range(8):
            p0, p1 = px120[y][xm * 2], px120[y][xm * 2 + 1]
            if y in (3, 4) and xm == 2:
                pen = 0
            elif 15 in (p0, p1) and 1 < y < 9 and 0 < xm < 6:
                pen = 6
            elif 5 in (p0, p1) and 0 < xm < 6:
                pen = 13
            elif 7 in (p0, p1):
                pen = 9
            elif 11 in (p0, p1):
                pen = 11
            else:
                pen = bar_rows[y]
            row.append(pen)
        heart_grid.append(row)

    digits_ascii = [
        ["111", "101", "101", "101", "101", "101", "111"],
        ["010", "110", "010", "010", "010", "010", "111"],
        ["111", "001", "001", "111", "100", "100", "111"],
        ["111", "001", "001", "111", "001", "001", "111"],
        ["101", "101", "101", "111", "001", "001", "001"],
        ["111", "100", "100", "111", "001", "001", "111"],
        ["111", "100", "100", "111", "101", "101", "111"],
        ["111", "001", "001", "001", "001", "001", "001"],
        ["111", "101", "101", "111", "101", "101", "111"],
        ["111", "101", "101", "111", "001", "001", "111"],
    ]
    digit_strips = []
    for d in range(10):
        g = digits_ascii[d]
        d_grid = []
        for y in range(12):
            row = []
            for xm in range(4):
                if y < 2 or y > 9:
                    row.append(bar_rows[y])
                else:
                    gy = y - 2
                    row.append(0 if (0 <= gy < 7 and xm < 3 and g[gy][xm] == "1") else 11)
            d_grid.append(row)
        digit_strips.append(grid_to_strip24_split(d_grid))

    strips = [
        grid_to_strip24_split(strip_bar),
        grid_to_strip24_split(strip_cap_l),
        grid_to_strip24_split(strip_cap_r),
        grid_to_strip24_split([r[0:4] for r in jake_grid]),
        grid_to_strip24_split([r[4:8] for r in jake_grid]),
        grid_to_strip24_split([r[0:4] for r in vinyl_grid]),
        grid_to_strip24_split([r[4:8] for r in vinyl_grid]),
        grid_to_strip24_split([r[0:4] for r in heart_grid]),
        grid_to_strip24_split([r[4:8] for r in heart_grid]),
    ]
    for d in digit_strips:
        strips.append(d)
    for ioff_g, ion_g in inst_grids:
        strips.append(grid_to_strip24_split([r[0:4] for r in ioff_g]))
        strips.append(grid_to_strip24_split([r[4:8] for r in ioff_g]))
        strips.append(grid_to_strip24_split([r[0:4] for r in ion_g]))
        strips.append(grid_to_strip24_split([r[4:8] for r in ion_g]))
    strips.append(grid_to_strip24_split([r[0:4] for r in elwood_grid]))
    strips.append(grid_to_strip24_split([r[4:8] for r in elwood_grid]))
    assert len(strips) == 41, len(strips)
    hud_raw = bytearray()
    for s in strips:
        hud_raw.extend(s)
    assert len(hud_raw) == 41 * 24
    open(os.path.join(OUT_DIR, "HUD_P.BIN"), "wb").write(bytes(hud_raw))
    print("HUD_P: %d B + HUD_P.PAL12 (32 B)" % len(hud_raw))
    return hud_pal12


def render_preview(pal_splash, pal_select, pal_map, level_bg_pals, level_spr_pals, hud_pal12):
    os.makedirs(os.path.dirname(PREVIEW_PATH), exist_ok=True)
    to_rgb8 = lambda c12: (c12[0] * 17, c12[1] * 17, c12[2] * 17)

    def decode_m0(b):
        p0 = ((b >> 7) & 1) | (((b >> 3) & 1) << 1) | (((b >> 5) & 1) << 2) | (((b >> 1) & 1) << 3)
        p1 = ((b >> 6) & 1) | (((b >> 2) & 1) << 1) | (((b >> 4) & 1) << 2) | ((b >> 0) & 1) << 3
        return p0, p1

    def render_interleaved_screen(bin_name, pal12):
        raw = open(os.path.join(OUT_DIR, bin_name), "rb").read()
        im = Image.new("RGB", (320, 200))
        px = im.load()
        for y in range(200):
            base = (y % 8) * 2048 + (y // 8) * 80
            for xb in range(80):
                p0, p1 = decode_m0(raw[base + xb])
                c0, c1 = to_rgb8(pal12[p0]), to_rgb8(pal12[p1])
                px[xb * 4, y] = px[xb * 4 + 1, y] = c0
                px[xb * 4 + 2, y] = px[xb * 4 + 3, y] = c1
        return im

    canvas = Image.new("RGB", (1020, 760), (20, 22, 28))
    dr = ImageDraw.Draw(canvas)

    # Fila superior: Splash, Select, Map
    for i, (lbl, bn, pl) in enumerate([
        ("SPLASH_P (12-bit DOS)", "SPLASH_P.BIN", pal_splash),
        ("SELECT_P (12-bit DOS)", "SELECT_P.BIN", pal_select),
        ("MAP_P (12-bit DOS)", "MAP_P.BIN", pal_map),
    ]):
        im = render_interleaved_screen(bn, pl).resize((320, 200), Image.NEAREST)
        x = 15 + i * 335
        dr.text((x, 6), lbl, fill=(240, 240, 245))
        canvas.paste(im, (x, 24))

    # Fila mitjana: Jake & Elwood frames + Carry
    dr.text((15, 236), "JAKE_P / ELWOOD_P / EXTRA_P (15-color DOS HW Sprites, L1 MAG palette)", fill=(240, 240, 245))
    jraw = open(os.path.join(OUT_DIR, "JAKE_P.BIN"), "rb").read()
    eraw = open(os.path.join(OUT_DIR, "ELWOOD_P.BIN"), "rb").read()
    exraw = open(os.path.join(OUT_DIR, "EXTRA_P.BIN"), "rb").read()
    p1 = level_bg_pals[0]
    def draw_nib_sprite(buf, off, w, h, dx, dy, scale=2):
        for y in range(h):
            for x in range(w):
                b = buf[off + y * (w // 2) + (x // 2)]
                v = (b >> 4) & 15 if (x & 1) == 0 else (b & 15)
                if v != 0:
                    col = to_rgb8(p1[v])
                    for yy in range(scale):
                        for xx in range(scale * 2):
                            canvas.putpixel((dx + x * scale * 2 + xx, dy + y * scale + yy), col)

    for k, fi in enumerate((0, 1, 4, 6, 10, 12, 20, 22, 26)):
        draw_nib_sprite(jraw, fi * 240, 16, 30, 15 + k * 42, 256)
        draw_nib_sprite(eraw, fi * 240, 16, 30, 15 + k * 42, 326)
    draw_nib_sprite(exraw, 0, 16, 16, 420, 256)
    draw_nib_sprite(exraw, 128, 16, 28, 465, 256)
    draw_nib_sprite(exraw, 352, 16, 32, 510, 256)
    draw_nib_sprite(exraw, 608, 16, 16, 555, 256)

    # HUD_P strip preview
    hraw = open(os.path.join(OUT_DIR, "HUD_P.BIN"), "rb").read()
    layout = [1] + [0]*2 + [3, 4] + [0]*5 + [5, 6] + [0]*6 + [7, 8] + [0]*2 + [9, 9] + [0]*2 + [19, 20] + [0]*2 + [39, 40] + [0]*2 + [21, 22] + [0]*4 + [2]
    for col_i, st in enumerate(layout[:40]):
        s = hraw[st * 24:(st + 1) * 24]
        for y in range(12):
            for xb in range(2):
                p0, p1_h = decode_m0(s[y * 2 + xb])
                for px_i, pv in enumerate((p0, p1_h)):
                    c = to_rgb8(hud_pal12[pv])
                    for yy in range(3):
                        for xx in range(3):
                            canvas.putpixel((610 + (col_i * 4 + xb * 2 + px_i) * 2 + xx, 260 + y * 3 + yy), c)

    # Fila inferior: L1..L6 enemics i mostra de tiles 12-bit DOS + Jake amb paleta de sprites del nivell
    for lid in range(6):
        pal = level_bg_pals[lid]
        spal = level_spr_pals[lid]
        y_base = 405 + lid * 58
        dr.text((15, y_base), f"L{lid+1} DOS", fill=(220, 220, 230))
        # Jake frame 0 amb spal[lid] per confirmar consistencia visual L1..L6
        for y in range(30):
            for x in range(16):
                b = jraw[y * 8 + (x // 2)]
                v = (b >> 4) & 15 if (x & 1) == 0 else (b & 15)
                if v != 0:
                    c = to_rgb8(spal[v])
                    for xx in range(2):
                        canvas.putpixel((22 + x * 2 + xx, y_base + 14 + y), c)
        # Tiles 0..11
        tp = open(os.path.join(OUT_DIR, f"TILESETP{lid}.BIN"), "rb").read()
        for t in range(min(12, len(tp) // 64)):
            blk = tp[t * 64:(t + 1) * 64]
            for y in range(16):
                for xb in range(4):
                    a, b = decode_m0(blk[y * 4 + xb])
                    for pi, pv in enumerate((a, b)):
                        c = to_rgb8(pal[pv])
                        for yy in range(2):
                            for xx in range(2):
                                canvas.putpixel((85 + t * 20 + (xb * 2 + pi) * 2 + xx, y_base + 14 + y * 2 + yy), c)
        # Enemics
        ep = open(os.path.join(OUT_DIR, f"ENEMIP{lid+1}.BIN"), "rb").read()
        for ce in range(16):
            for y in range(32):
                for x in range(16):
                    b = ep[ce * 256 + y * 8 + (x // 2)]
                    v = (b >> 4) & 15 if (x & 1) == 0 else (b & 15)
                    if v != 0:
                        c = to_rgb8(spal[v])
                        for xx in range(2):
                            canvas.putpixel((350 + ce * 38 + x * 2 + xx, y_base + 14 + y), c)

    canvas.save(PREVIEW_PATH)
    print("PREVIEW: %s" % PREVIEW_PATH)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    spr_frames = load_sqv_frames(os.path.join(BBDATA, "SPRITE.SQV"))
    pal_splash, pal_select, pal_map = build_front_plus(spr_frames)
    level_bg_pals = build_tilesets_plus()
    build_players_and_extra_plus(spr_frames, level_bg_pals[0])
    level_spr_pals = build_enemies_plus(level_bg_pals)
    build_machinery_and_gameover(spr_frames, level_bg_pals)
    hud_pal12 = build_hud_plus(spr_frames)
    render_preview(pal_splash, pal_select, pal_map, level_bg_pals, level_spr_pals, hud_pal12)


if __name__ == "__main__":
    main()
