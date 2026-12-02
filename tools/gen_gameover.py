#!/usr/bin/env python3
"""
gen_gameover.py - Genera els banners GAMEOVER per nivell (assets/bbdata/GAMEOVER_<n>.BIN)
a partir del frame 127 de SPRITE.SQV (DOS/Amiga), convertit 2:1 a Mode 0 (80x34 px = 1360 B)
fidel a la paleta d'Amiga i remapejat als pens reals de cada un dels 6 nivells.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from bbdata.sprites import load_sqv_frames  # noqa: E402
from pack_level import LEVEL_PALETTES       # noqa: E402

SQV = os.path.join(PROJ, "assets", "bbdata", "SPRITE.SQV")
OUT = os.path.join(PROJ, "assets", "bbdata", "GAMEOVER.BIN")

# Rols de color d'Amiga (L1 _colors_data[0]) ordenats per prioritat dins cada nivell:
#   K = negre fons, W = blanc brillant, B = blau fosc, P = rosa/salmo,
#   C = blau cel/cian, L = blau/cian clar, Y = groc/crema, G = gris/clar
ROLE_PREFS = {
    "K": [0x54],
    "W": [0x4B],
    "B": [0x44],
    "P": [0x47],
    "C": [0x57, 0x46],
    "L": [0x5B, 0x5F, 0x57],
    "Y": [0x43, 0x5E, 0x40],
    "G": [0x40, 0x5F, 0x57],
}


def find_level_pens(level_idx):
    pal = LEVEL_PALETTES[level_idx]
    pens = {}
    for role, prefs in ROLE_PREFS.items():
        pens[role] = 0
        for hw in prefs:
            if hw in pal:
                pens[role] = pal.index(hw)
                break
    return pens


def pair_amiga(c0, c1, x, y):
    s = {c0, c1}
    if c0 == 4 or c1 == 4:
        if 8 in s:
            return "B" if ((x + y) & 1) == 0 else "C"
        return "B"
    if c0 == 8 or c1 == 8:
        if 15 in s:
            return "L"
        return "C"
    if c0 == 15 and c1 == 15:
        return "W"
    if 15 in s and (0 in s or 11 in s):
        return "W"
    if 7 in s:
        return "P"
    if 5 in s:
        return "Y"
    if 3 in s:
        return "G"
    return "K"


def pack_mode0_byte(p0, p1):
    return (((p0 & 1) << 7) |
            ((p1 & 1) << 6) |
            (((p0 >> 2) & 1) << 5) |
            (((p1 >> 2) & 1) << 4) |
            (((p0 >> 1) & 1) << 3) |
            (((p1 >> 1) & 1) << 2) |
            (((p0 >> 3) & 1) << 1) |
            ((p1 >> 3) & 1))


def generate_gameover(level_idx=None):
    frames = load_sqv_frames(SQV)
    w, h, px = frames[127]
    assert w == 160 and h == 34, (w, h)

    roles = [[pair_amiga(px[y][x * 2], px[y][x * 2 + 1], x, y)
              for x in range(80)] for y in range(34)]

    targets = range(6) if level_idx is None else (level_idx,)
    last_out = OUT
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for lid in targets:
        pens = find_level_pens(lid)
        raw_bytes = bytearray()
        for y in range(34):
            row = roles[y]
            for x in range(0, 80, 2):
                p0 = pens[row[x]]
                p1 = pens[row[x + 1]]
                raw_bytes.append(pack_mode0_byte(p0, p1))
        assert len(raw_bytes) == 40 * 34
        out_n = os.path.join(PROJ, "assets", "bbdata", "GAMEOVER_%d.BIN" % lid)
        open(out_n, "wb").write(raw_bytes)
        if lid == 0:
            open(OUT, "wb").write(raw_bytes)
        last_out = out_n
        print(f"GAMEOVER_{lid}: {len(raw_bytes)} bytes generats a {out_n}")
    return last_out


if __name__ == "__main__":
    generate_gameover()
