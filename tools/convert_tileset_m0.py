#!/usr/bin/env python3
"""
convert_tileset_m0.py - Conversor intel·ligent de tilesets 256x256 (proporció 320x200 DOS)
a 128x256 (proporció 160x200 Mode 0 Amstrad CPC, 50% resolució horitzontal).

Preserva:
  - Quadrícules i juntes verticals de totxanes (evitant fusió C-M-C).
  - Reixes romboïdals i trames d'1 píxel (dithering / mesh A-B-A-B).
  - Marcs tancats, barrots verticals, contorns i detalls fins en columnes senars.
  - Continuïtat als límits entre tiles veïns segons el mapa del nivell.

Ús:
  py -3 tools/convert_tileset_m0.py <input_256x256.png> <output_128x256.png> [--level 3] [--preview <preview_256x256.png>]
"""
import argparse
import json
import os
from collections import Counter
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
BBDATA = os.path.join(PROJ, "assets", "bbdata")
EXPORT_DIR = os.path.join(PROJ, "graphics_edit")

LEVEL_FOLDERS = [
    "level1_magasin",
    "level2_factory",
    "level3_prison",
    "level4_sewers",
    "level5_city",
    "level6_concert",
]


def build_neighbor_context(lid):
    """Obté el tile veí esquerre i dret més freqüent al mapa i sales del nivell."""
    left_nb = {t: Counter() for t in range(256)}
    right_nb = {t: Counter() for t in range(256)}

    if lid is not None:
        map_path = os.path.join(BBDATA, f"MAP{lid}.BIN")
        rooms_path = os.path.join(BBDATA, f"ROOMS{lid}.BIN")

        def scan_grid(data, w):
            if not data or w <= 0:
                return
            h = len(data) // w
            for y in range(h):
                row = data[y * w : (y + 1) * w]
                for x in range(w):
                    t = row[x]
                    if x > 0:
                        left_nb[t][row[x - 1]] += 1
                    if x + 1 < w:
                        right_nb[t][row[x + 1]] += 1

        if os.path.exists(map_path):
            scan_grid(open(map_path, "rb").read(), 128)
        if os.path.exists(rooms_path):
            rb = open(rooms_path, "rb").read()
            if rb:
                scan_grid(rb, len(rb) // 10)

    best_left = {t: (left_nb[t].most_common(1)[0][0] if left_nb[t] else None) for t in range(256)}
    best_right = {t: (right_nb[t].most_common(1)[0][0] if right_nb[t] else None) for t in range(256)}
    return best_left, best_right


def luminance(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def visual_dist(rgb1, lum1, rgb2, lum2):
    dr = rgb1[0] - rgb2[0]
    dg = rgb1[1] - rgb2[1]
    db = rgb1[2] - rgb2[2]
    rgb_d = (dr * dr + dg * dg + db * db) ** 0.5
    return 1.6 * abs(lum1 - lum2) + 0.55 * rgb_d


def convert_tileset(im_src, lid=None):
    assert im_src.width % 2 == 0, f"Amplada imparella: {im_src.size}"
    assert im_src.size == (256, 256), f"S'esperava un tileset 256x256 (16x16 tiles de 16x16), rebut: {im_src.size}"

    # Normalitzar a paleta indexada preservant els colors exactes
    if im_src.mode == "P":
        pal = list(im_src.getpalette())
        if len(pal) < 768:
            pal.extend([0] * (768 - len(pal)))
        im_idx = im_src
    else:
        im_rgba = im_src.convert("RGB")
        uniq_colors = sorted(set(im_rgba.get_flattened_data()))
        assert len(uniq_colors) <= 256, f"Massa colors: {len(uniq_colors)}"
        pal = []
        color_to_idx = {}
        for i, c in enumerate(uniq_colors):
            color_to_idx[c] = i
            pal.extend(c)
        pal.extend([0] * (768 - len(pal)))
        im_idx = Image.new("P", im_src.size, 0)
        im_idx.putpalette(pal)
        px_s = im_rgba.load()
        px_i = im_idx.load()
        for y in range(256):
            for x in range(256):
                px_i[x, y] = color_to_idx[px_s[x, y]]

    # Si s'indica nivell i existeix palette.json oficial de 16 pens, remapejar índexs als pens 0..15 si tots els colors hi són
    if lid is not None and 0 <= lid < len(LEVEL_FOLDERS):
        pal_json_path = os.path.join(EXPORT_DIR, LEVEL_FOLDERS[lid], "palette.json")
        if os.path.exists(pal_json_path):
            pj = json.load(open(pal_json_path, "r", encoding="utf-8"))
            rgb_to_pen = {tuple(item["rgb"]): item["pen"] for item in pj}
            used_idxs = set(im_idx.get_flattened_data())
            if all(tuple(pal[i * 3 : i * 3 + 3]) in rgb_to_pen for i in used_idxs):
                new_pal = [0] * 768
                for item in pj:
                    p = item["pen"]
                    new_pal[p * 3 : p * 3 + 3] = item["rgb"]
                remap = {i: rgb_to_pen[tuple(pal[i * 3 : i * 3 + 3])] for i in used_idxs}
                im_remapped = Image.new("P", im_idx.size, 0)
                im_remapped.putpalette(new_pal)
                px_old = im_idx.load()
                px_new = im_remapped.load()
                for y in range(256):
                    for x in range(256):
                        px_new[x, y] = remap[px_old[x, y]]
                im_idx = im_remapped
                pal = new_pal

    idx_rgb = {i: tuple(pal[i * 3 : i * 3 + 3]) for i in range(256)}
    idx_lum = {i: luminance(idx_rgb[i]) for i in range(256)}
    px = im_idx.load()

    def vdist(c1, c2):
        return visual_dist(idx_rgb[c1], idx_lum[c1], idx_rgb[c2], idx_lum[c2])

    best_left, best_right = build_neighbor_context(lid)

    tiles_16 = []
    for tid in range(256):
        tx, ty = (tid % 16) * 16, (tid // 16) * 16
        tiles_16.append([[px[tx + x, ty + y] for x in range(16)] for y in range(16)])

    # Detectar tiles de reixa romboïdal de període 8 (han de fer mostreig parell x*2
    # per casar 1:1 bit a bit amb la màscara resident _grate_lut d'engine/sprite.s!)
    # i tiles de disc de vinil frontal (han de mantenir la silueta rodona clàssica x*2!).
    grate_tiles = set()
    disc_tiles = set()

    # Màscara canònica 15x15 del disc frontal DOS (radi ~7.2 centrat a (7.0, 8.0))
    for tid in range(256):
        g = tiles_16[tid]
        # 1) Detecció de reixa romboïdal període 8:
        # Comprovar si la regió central/esquerra o dreta conté la malla diagonal X de període 8
        # (fins i tot si una vora té el pal del marc, com Tile 206/229 a L1 o Tile 87 a L3!)
        per8_diag = 0
        x_crosses = 0
        for y in range(2, 15):
            bg_c = Counter(g[y]).most_common(1)[0][0]
            for x in range(2, 14):
                c = g[y][x]
                if c != bg_c:
                    if x + 8 < 16 and g[y][x + 8] == c and ((g[y + 1][x + 1] == c) or (g[y + 1][x - 1] == c)):
                        per8_diag += 1
                    # Vèrtex de creuament romboïdal DOS: A - B - A a y, B a (x, y-1) i (x, y+1) amb A != bg_c
                    if y >= 3 and g[y][x - 1] == g[y][x + 1] != bg_c and g[y][x - 1] != c:
                        if g[y - 1][x] == c and g[y + 1][x] == c:
                            x_crosses += 1
        if per8_diag >= 8 or x_crosses >= 3:
            grate_tiles.add(tid)

        # 2) Detecció de disc de vinil frontal DOS:
        # El disc frontal té cos negre (lum == 0) en anell (y=2..14, x=1..13) i etiqueta central (x=6..9, y=7..9) no negra,
        # amb les 4 cantonades (y=0, x=0/15; y=15, x=0/15) o vora superior fora del cercle.
        # (Nota: a L3 Tile 248 el fons és negre i la vora del disc és blau marí lum ~14.6 a (5,1), (1,11), etc.)
        center_non_black = sum(1 for yy in range(7, 10) for xx in range(6, 10) if idx_lum[g[yy][xx]] > 10)
        ring_black = sum(
            1 for yy in range(2, 15) for xx in range(1, 14)
            if 10 <= (xx - 7.0) ** 2 + (yy - 8.0) ** 2 <= 42 and idx_lum[g[yy][xx]] < 20
        )
        # Comprovar absència de negre a les cantonades (o presència de l'arc blau exacte si el fons és negre)
        corners_not_black = sum(1 for (xx, yy) in [(0, 1), (14, 1), (0, 15), (14, 15)] if idx_lum[g[yy][xx]] > 10)
        rim_arc = sum(
            1 for (xx, yy) in [(10, 1), (12, 2), (14, 5), (14, 11), (12, 14), (10, 15)]
            if 5 < idx_lum[g[yy][xx]] < 60
        )
        if center_non_black >= 8 and ring_black >= 75 and (corners_not_black >= 3 or rim_arc >= 5):
            disc_tiles.add(tid)

    tiles_8 = []
    for tid in range(256):
        grid = tiles_16[tid]

        # Reixa romboïdal: mostreig parell exacte x*2 per casar 100% amb _grate_lut,
        # preservant només pals verticals sòlids de marc (>=10 files iguals) a x=15
        if tid in grate_tiles:
            g_out = [[grid[y][2 * k] for k in range(8)] for y in range(16)]
            col15 = [grid[y][15] for y in range(16)]
            top_c, top_cnt = Counter(col15).most_common(1)[0]
            bg_c = Counter(px_v for row_v in grid for px_v in row_v).most_common(1)[0][0]
            if top_cnt >= 10 and top_c != bg_c:
                for y in range(16):
                    if grid[y][15] == top_c:
                        g_out[y][7] = top_c
            tiles_8.append(g_out)
            continue
        lnb = best_left[tid]
        rnb = best_right[tid]
        out_grid = []
        prev_out_row = None

        for y in range(16):
            row = grid[y]
            l_ctx = tiles_16[lnb][y][12:16] if lnb is not None else (row[12:16] if row[:7] == row[8:15] else [])
            r_ctx = tiles_16[rnb][y][0:4] if rnb is not None else (row[0:4] if row[:7] == row[8:15] else [])

            if y > 0 and prev_out_row is not None and row == grid[y - 1]:
                prev_l = tiles_16[lnb][y - 1][12:16] if lnb is not None else l_ctx
                prev_r = tiles_16[rnb][y - 1][0:4] if rnb is not None else r_ctx
                if l_ctx == prev_l and r_ctx == prev_r:
                    out_row = list(prev_out_row)
                    out_grid.append(out_row)
                    prev_out_row = out_row
                    continue

            runs = []
            x = 0
            while x < 16:
                c = row[x]
                s = x
                while x + 1 < 16 and row[x + 1] == c:
                    x += 1
                e = x
                len_in = e - s + 1
                len_true = len_in
                if s == 0 and l_ctx:
                    for v in reversed(l_ctx):
                        if v == c:
                            len_true += 1
                        else:
                            break
                if e == 15 and r_ctx:
                    for v in r_ctx:
                        if v == c:
                            len_true += 1
                        else:
                            break

                v_sup = 0
                for xx in range(s, e + 1):
                    if y > 0 and grid[y - 1][xx] == c:
                        v_sup += 1
                    if y < 15 and grid[y + 1][xx] == c:
                        v_sup += 1

                runs.append({
                    "id": len(runs),
                    "color": c,
                    "start": s,
                    "end": e,
                    "len_in": len_in,
                    "len_true": len_true,
                    "v_sup": v_sup,
                })
                x += 1

            pixel_run = [0] * 16
            for r_info in runs:
                for xx in range(r_info["start"], r_info["end"] + 1):
                    pixel_run[xx] = r_info["id"]

            for i, r_info in enumerate(runs):
                c = r_info["color"]
                lt = r_info["len_true"]
                li = r_info["len_in"]

                lc = runs[i - 1]["color"] if i > 0 else (l_ctx[-1] if l_ctx else None)
                rc = runs[i + 1]["color"] if i + 1 < len(runs) else (r_ctx[0] if r_ctx else None)

                is_separator = False
                if lc is not None and rc is not None and lc == rc and lc != c:
                    if vdist(c, lc) > 95 and max(idx_lum[c], idx_lum[lc]) > 35:
                        is_separator = True

                is_aa = False
                if lc is not None and rc is not None and lc != rc:
                    lum_c = idx_lum[c]
                    lum_l = idx_lum[lc]
                    lum_r = idx_lum[rc]
                    if (lum_l + 15 < lum_c < lum_r - 15) or (lum_r + 15 < lum_c < lum_l - 15):
                        if abs(lum_l - lum_r) > 80:
                            is_aa = True

                d_left = vdist(c, lc) if lc is not None else None
                d_right = vdist(c, rc) if rc is not None else None
                if d_left is not None and d_right is not None:
                    min_c = min(d_left, d_right)
                    avg_c = 0.5 * (d_left + d_right)
                elif d_left is not None:
                    min_c = avg_c = d_left
                elif d_right is not None:
                    min_c = avg_c = d_right
                else:
                    min_c = avg_c = 0.0

                if li >= 3:
                    w = 5000.0
                elif li == 2:
                    w = 560.0
                else:
                    if lt >= 3:
                        w = 45.0
                    elif lt == 2:
                        w = 240.0
                    else:
                        w = 380.0

                w += 1.15 * min_c + 0.35 * avg_c
                if is_separator and lt <= 2:
                    w += 480.0
                if r_info["v_sup"] >= 1 and lt <= 2:
                    w += 75.0 * min(r_info["v_sup"], 2)
                if is_aa and lt <= 2:
                    w *= 0.55

                r_info["weight"] = w

            dither_pair = [False] * 8
            for k in range(7):
                a0, b0 = row[2 * k], row[2 * k + 1]
                a1, b1 = row[2 * k + 2], row[2 * k + 3]
                if a0 != b0 and (a0, b0) == (a1, b1):
                    if runs[pixel_run[2 * k + 1]]["len_in"] == 1 and runs[pixel_run[2 * k + 2]]["len_in"] == 1:
                        dither_pair[k] = True
                        dither_pair[k + 1] = True

            diff_ks = [k for k in range(8) if row[2 * k] != row[2 * k + 1]]
            best_score = -1e18
            best_out = None

            for mask in range(1 << len(diff_ks)):
                choices = [0] * 8
                for bit_i, k in enumerate(diff_ks):
                    choices[k] = (mask >> bit_i) & 1

                out = [row[2 * k + choices[k]] for k in range(8)]
                chosen_runs = set(pixel_run[2 * k + choices[k]] for k in range(8))

                score = 0.0
                for r_info in runs:
                    if r_info["id"] in chosen_runs:
                        score += r_info["weight"]

                for k in range(8):
                    if dither_pair[k]:
                        if choices[k] == (k & 1):
                            score += 450.0
                        if k + 1 < 8 and dither_pair[k + 1]:
                            if (row[2 * k], row[2 * k + 1]) == (row[2 * k + 2], row[2 * k + 3]):
                                if out[k] == out[k + 1]:
                                    score -= 900.0

                for k in diff_ks:
                    if dither_pair[k]:
                        continue
                    r0 = runs[pixel_run[2 * k]]
                    r1 = runs[pixel_run[2 * k + 1]]
                    picked = r1 if choices[k] == 1 else r0
                    other = r0 if choices[k] == 1 else r1
                    if picked["len_true"] < other["len_true"]:
                        cnt_p = sum(1 for kk in range(8) if pixel_run[2 * kk + choices[kk]] == picked["id"])
                        score += 35.0 if cnt_p == 1 else -65.0
                    elif picked["len_true"] > other["len_true"]:
                        cnt_o = sum(1 for kk in range(8) if pixel_run[2 * kk + choices[kk]] == other["id"])
                        if cnt_o >= 1:
                            score += 45.0

                for r_info in runs:
                    if r_info["len_true"] <= 2:
                        cnt = sum(1 for kk in range(8) if pixel_run[2 * kk + choices[kk]] == r_info["id"])
                        if cnt >= 2:
                            score -= 260.0 * (cnt - 1)

                if y > 0 and prev_out_row is not None:
                    for k in diff_ks:
                        if (grid[y - 1][2 * k], grid[y - 1][2 * k + 1]) == (row[2 * k], row[2 * k + 1]):
                            if out[k] == prev_out_row[k]:
                                score += 12.0

                for k in diff_ks:
                    if choices[k] == 0:
                        score += 0.1

                if score > best_score:
                    best_score = score
                    best_out = out

            out_grid.append(best_out)
            prev_out_row = best_out

        # Si és un tile de disc de vinil frontal, aplicar el mostreig rodó clàssic (x*2)
        # a tota la regió del disc (mantenint juntes de totxanes del fons a les cantonades exteriors!)
        if tid in disc_tiles:
            # Rang horitzontal Mode 0 (k0..k1 inclòs) del disc clàssic per cada scanline y=0..15
            disc_k_span = {
                1: (3, 5),
                2: (2, 6),
                3: (1, 6),
                4: (1, 6),
                5: (1, 7),
                6: (0, 7),
                7: (0, 7),
                8: (0, 7),
                9: (0, 7),
                10: (0, 7),
                11: (1, 7),
                12: (1, 6),
                13: (1, 6),
                14: (2, 6),
                15: (3, 5),
            }
            for y, (k0, k1) in disc_k_span.items():
                # Assegurar que la vora immediata fora del disc no deixi píxels negres/blaus del disc penjant
                for k in range(8):
                    if k0 <= k <= k1:
                        out_grid[y][k] = grid[y][2 * k]
                    else:
                        # Fora del disc: si best_out havia agafat el contorn fosc del disc en lloc del fons, usar el píxel exterior del fons
                        c_even = grid[y][2 * k]
                        c_odd = grid[y][2 * k + 1]
                        out_grid[y][k] = c_even if k < k0 else c_odd

        tiles_8.append(out_grid)

    im_out = Image.new("P", (128, 256), 0)
    im_out.putpalette(pal)
    px_out = im_out.load()
    for tid in range(256):
        tx, ty = (tid % 16) * 8, (tid // 16) * 16
        for y in range(16):
            for x in range(8):
                px_out[tx + x, ty + y] = tiles_8[tid][y][x]
    return im_out


def main():
    ap = argparse.ArgumentParser(description="Converteix tileset 256x256 (320x200) a 128x256 (160x200 Mode 0) mantenint llegibilitat.")
    ap.add_argument("input", help="PNG d'entrada (256x256)")
    ap.add_argument("output", help="PNG de sortida Mode 0 (128x256)")
    ap.add_argument("--level", type=int, default=None, help="Índex de nivell 0..5 (ex: 3 per Nivell 4 Clavegueres)")
    ap.add_argument("--preview", default=None, help="PNG opcional escalat 2x horitzontal (256x256) per previsualitzar proporció real Mode 0")
    args = ap.parse_args()

    im_src = Image.open(args.input)
    im_out = convert_tileset(im_src, lid=args.level)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    im_out.save(args.output)
    print(f"[OK] Tileset Mode 0 desat a: {args.output} ({im_out.width}x{im_out.height}, mode={im_out.mode})")

    if args.preview:
        im_prev = im_out.resize((256, 256), Image.NEAREST)
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        im_prev.save(args.preview)
        print(f"[OK] Preview proporció 4:3 desat a: {args.preview} ({im_prev.width}x{im_prev.height})")


if __name__ == "__main__":
    main()
