#!/usr/bin/env python3
"""
convert_sprites_m0.py - Conversor intel·ligent de fulls d'sprites RGBA 2x horitzontal
(ex: 128x128 graella 4x4 de cel·les 32x32 -> 64x128 graella 4x4 de cel·les 16x32 Mode 0).

Dissenyat específicament per a sprites amb canal alfa transparent:
  - Mai trenca contorns d'1 píxel, anells de bombolles, potes ni aletes davant de fons transparent.
  - Evita inflar (+1 px Mode 0) cues imparelles de trams opacs amples que ja sobreviuen sencers.
  - Preserva dents, ulls, reflexos especulars, estries del casc (A-B-A-B) i separadors interns (C-M-C).
  - Simetria especular des del centre de cada sprite per no deformar objectes simètrics (gotes, bombolles, aranya).

Ús:
  py -3 tools/convert_sprites_m0.py <input_2x.png> <output_m0.png> [--cols 4 --rows 4] [--preview <preview_2x.png>]
"""
import argparse
import os
from PIL import Image


def luminance(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def visual_dist_rgba(c1, c2):
    """Perceptual distance handling transparency cleanly."""
    if c1 is None and c2 is None:
        return 0.0
    if c1 is None or c2 is None:
        # Transition between opaque and transparent is a silhouette boundary!
        return 320.0
    dr = c1[0] - c2[0]
    dg = c1[1] - c2[1]
    db = c1[2] - c2[2]
    rgb_d = (dr * dr + dg * dg + db * db) ** 0.5
    lum_d = abs(luminance(c1) - luminance(c2))
    return 1.6 * lum_d + 0.55 * rgb_d


def convert_sprite_cell(grid_rgba, w_in, h_in):
    """Converteix una cel·la (w_in x h_in) RGBA a (w_in//2 x h_in) RGBA."""
    w_out = w_in // 2

    # Calcular centre horitzontal del contingut opac per al tie-breaker simètric
    opaque_xs = [x for y in range(h_in) for x in range(w_in) if grid_rgba[y][x] is not None]
    center_x = 0.5 * (min(opaque_xs) + max(opaque_xs)) if opaque_xs else (w_in - 1) * 0.5

    out_grid = []
    prev_out_row = None

    for y in range(h_in):
        row = grid_rgba[y]

        # Si tota la fila és transparent, sortida transparent directa
        if all(c is None for c in row):
            out_row = [None] * w_out
            out_grid.append(out_row)
            prev_out_row = out_row
            continue

        # Si la fila és idèntica al 100% a la fila anterior, mantenir exactament la mateixa reducció vertical!
        if y > 0 and prev_out_row is not None and row == grid_rgba[y - 1]:
            out_row = list(prev_out_row)
            out_grid.append(out_row)
            prev_out_row = out_row
            continue

        # Construir runs contigus sobre row[0..w_in-1] (incloent runs de None!)
        runs = []
        x = 0
        while x < w_in:
            c = row[x]
            s = x
            while x + 1 < w_in and row[x + 1] == c:
                x += 1
            e = x
            length = e - s + 1

            v_sup = 0
            if c is not None:
                for xx in range(s, e + 1):
                    if y > 0 and grid_rgba[y - 1][xx] == c:
                        v_sup += 1
                    if y + 1 < h_in and grid_rgba[y + 1][xx] == c:
                        v_sup += 1

            runs.append({
                "id": len(runs),
                "color": c,
                "start": s,
                "end": e,
                "len": length,
                "v_sup": v_sup,
            })
            x += 1

        pixel_run = [0] * w_in
        for r_info in runs:
            for xx in range(r_info["start"], r_info["end"] + 1):
                pixel_run[xx] = r_info["id"]

        # Calcular pes de supervivència de cada run opac (i dels forats interns transparents!)
        for i, r_info in enumerate(runs):
            c = r_info["color"]
            ln = r_info["len"]
            lc = runs[i - 1]["color"] if i > 0 else None
            rc = runs[i + 1]["color"] if i + 1 < len(runs) else None

            if c is None:
                # Forat transparent INTERN entre dues parts opaques (p. ex. reflex intern de bombolla, espai entre cames/potes)!
                if lc is not None and rc is not None:
                    if ln >= 3:
                        r_info["weight"] = 3200.0
                    elif ln == 2:
                        r_info["weight"] = 1750.0
                    else:
                        r_info["weight"] = 520.0
                else:
                    # Fons transparent exterior: no penalitza si no sobreviu, però controla amplada proporcional
                    r_info["weight"] = 0.0
                continue

            # Run OPAC:
            # 1. És vora/contorn exterior (toca transparència per un o ambdós costats)?
            touches_transp_both = (lc is None and rc is None)
            touches_transp_one = (lc is None) ^ (rc is None)

            # 2. És separador estructural intern C - M - C (ex: dents, línia entre dits/ulls/ulleres)?
            is_separator = False
            if lc is not None and rc is not None and lc == rc and lc != c:
                if visual_dist_rgba(c, lc) > 85:
                    is_separator = True

            # 3. És píxel d'anti-aliasing / bisell intermedi monotònic entre dos colors opacs?
            is_aa = False
            if lc is not None and rc is not None and lc != rc:
                lum_c = luminance(c)
                lum_l = luminance(lc)
                lum_r = luminance(rc)
                if (lum_l + 15 < lum_c < lum_r - 15) or (lum_r + 15 < lum_c < lum_l - 15):
                    if abs(lum_l - lum_r) > 80:
                        is_aa = True

            d_left = visual_dist_rgba(c, lc)
            d_right = visual_dist_rgba(c, rc)
            min_c = min(d_left, d_right)
            avg_c = 0.5 * (d_left + d_right)

            if ln >= 3:
                w = 6000.0
            elif ln == 2:
                w = 720.0
            else:
                w = 500.0

            if touches_transp_both:
                # Traç prim aïllat en transparència (anell de bombolla, pota d'aranya, antena!): MAI s'ha de perdre!
                w += 1800.0
            elif touches_transp_one and ln == 1:
                # Contorn exterior d'1 píxel del personatge/projectil: mantenir silueta tancada!
                w += 650.0

            if is_separator and ln <= 2:
                w += 520.0

            w += 1.15 * min_c + 0.35 * avg_c

            if r_info["v_sup"] >= 1 and ln <= 2:
                w += 75.0 * min(r_info["v_sup"], 2)

            if is_aa and ln == 1 and not touches_transp_one and not touches_transp_both:
                w *= 0.58

            r_info["weight"] = w

        # Detectar parelles alternades d'1 px (ex: cinta del casc BYBYBYBY)
        dither_pair = [False] * w_out
        for k in range(w_out - 1):
            a0, b0 = row[2 * k], row[2 * k + 1]
            a1, b1 = row[2 * k + 2], row[2 * k + 3]
            if a0 is not None and b0 is not None and a0 != b0 and (a0, b0) == (a1, b1):
                if runs[pixel_run[2 * k + 1]]["len"] == 1 and runs[pixel_run[2 * k + 2]]["len"] == 1:
                    dither_pair[k] = True
                    dither_pair[k + 1] = True

        # Cercar assignació òptima per programació dinàmica / branch exhaustiu sobre parelles amb diferència
        diff_ks = [k for k in range(w_out) if row[2 * k] != row[2 * k + 1]]

        # Com que w_out <= 16 i gairebé totes les parelles externes són (None, None), len(diff_ks) sol ser 2..9
        best_score = -1e18
        best_out = None

        for mask in range(1 << len(diff_ks)):
            choices = [0] * w_out
            for bit_i, k in enumerate(diff_ks):
                choices[k] = (mask >> bit_i) & 1

            out = [row[2 * k + choices[k]] for k in range(w_out)]
            chosen_runs = set(pixel_run[2 * k + choices[k]] for k in range(w_out))

            score = 0.0

            # 1. Supervivència dels runs
            for r_info in runs:
                if r_info["id"] in chosen_runs:
                    score += r_info["weight"]

            # 2. Alternança dither/banda (ex: casc BYBY)
            for k in range(w_out):
                if dither_pair[k]:
                    if choices[k] == (k & 1):
                        score += 450.0
                    if k + 1 < w_out and dither_pair[k + 1]:
                        if (row[2 * k], row[2 * k + 1]) == (row[2 * k + 2], row[2 * k + 3]):
                            if out[k] == out[k + 1]:
                                score -= 900.0

            # 3. Proporció exacta d'amplada dels runs (especialment a la frontera amb transparència!)
            # Cada run opac de longitud L té amplada ideal L / 2.0 en Mode 0.
            run_counts = {}
            for kk in range(w_out):
                rid = pixel_run[2 * kk + choices[kk]]
                run_counts[rid] = run_counts.get(rid, 0) + 1

            for r_info in runs:
                if r_info["color"] is None:
                    continue
                cnt = run_counts.get(r_info["id"], 0)
                if cnt == 0:
                    continue
                ln = r_info["len"]
                if ln <= 2 and cnt >= 2:
                    # Mai duplicar una línia d'1-2 px en 2 píxels Mode 0 (= 4 px!)
                    score -= 340.0 * (cnt - 1)
                elif ln >= 3:
                    # Penalitzar desviar-se de l'amplada ideal L / 2.0 (evita inflar cues imparelles com BBB -> BB!)
                    # Si el run ocupa exactament les mateixes vores d'un cos simètric que a y-1/y+1 ocupava k0..k1,
                    # permetre mantenir la silueta alineada amb y-1 i y+1!
                    ideal = ln * 0.5
                    if ln % 2 == 0 and r_info["start"] % 2 == 1:
                        # Run parell desfasat 1 px (ex: x=13..18, L=6 -> toca k=6..9):
                        # Si a dalt i a baix els extrems k_start i k_end són opacs, alinear amb la silueta vertical!
                        k_s = r_info["start"] // 2
                        k_e = r_info["end"] // 2
                        up_w = (1 if (y > 0 and (grid_rgba[y - 1][2 * k_s] is not None or grid_rgba[y - 1][2 * k_s + 1] is not None)) else 0) + \
                               (1 if (y > 0 and (grid_rgba[y - 1][2 * k_e] is not None or grid_rgba[y - 1][2 * k_e + 1] is not None)) else 0)
                        dn_w = (1 if (y + 1 < h_in and (grid_rgba[y + 1][2 * k_s] is not None or grid_rgba[y + 1][2 * k_s + 1] is not None)) else 0) + \
                               (1 if (y + 1 < h_in and (grid_rgba[y + 1][2 * k_e] is not None or grid_rgba[y + 1][2 * k_e + 1] is not None)) else 0)
                        if up_w == 2 and dn_w == 2:
                            ideal = (k_e - k_s + 1)
                    err = abs(cnt - ideal)
                    score -= 140.0 * (err ** 1.5)
                    if ln == 3 and cnt == 2:
                        lc = runs[r_info["id"] - 1]["color"] if r_info["id"] > 0 else None
                        rc = runs[r_info["id"] + 1]["color"] if r_info["id"] + 1 < len(runs) else None
                        if lc is None and rc is None:
                            score -= 45.0  # Punta de gota / cap estreta de 3px -> 1px centrada!

            # 4. Coherència vertical suau amb la fila superior
            if y > 0 and prev_out_row is not None:
                for k in diff_ks:
                    if (grid_rgba[y - 1][2 * k], grid_rgba[y - 1][2 * k + 1]) == (row[2 * k], row[2 * k + 1]):
                        if out[k] == prev_out_row[k]:
                            score += 14.0

            # 5. Tie-breaker simètric respecte al centre horitzontal de l'sprite!
            # A l'esquerra del centre afavoreix el píxel exterior esquerre (0), a la dreta l'exterior dret (1)
            for k in diff_ks:
                pair_mid = 2 * k + 0.5
                prefer_choice = 0 if pair_mid < center_x else 1
                if choices[k] == prefer_choice:
                    score += 0.2

            if score > best_score:
                best_score = score
                best_out = out

        out_grid.append(best_out)
        prev_out_row = best_out

    return out_grid


def convert_spritesheet(im_src, cols=4, rows=4):
    im_rgba = im_src.convert("RGBA")
    w, h = im_rgba.size
    assert w % (cols * 2) == 0 and h % rows == 0, f"Mida {im_rgba.size} incompatible amb graella {cols}x{rows}"
    cw_in = w // cols
    ch_in = h // rows
    cw_out = cw_in // 2

    px_in = im_rgba.load()
    im_out = Image.new("RGBA", (w // 2, h), (0, 0, 0, 0))
    px_out = im_out.load()

    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cw_in, r * ch_in
            grid = []
            for y in range(ch_in):
                row = []
                for x in range(cw_in):
                    rv, gv, bv, av = px_in[x0 + x, y0 + y]
                    row.append(None if av < 128 else (rv, gv, bv))
                grid.append(row)

            out_cell = convert_sprite_cell(grid, cw_in, ch_in)
            ox0 = c * cw_out
            for y in range(ch_in):
                for x in range(cw_out):
                    col_rgb = out_cell[y][x]
                    px_out[ox0 + x, y0 + y] = (0, 0, 0, 0) if col_rgb is None else (col_rgb[0], col_rgb[1], col_rgb[2], 255)

    return im_out


def main():
    ap = argparse.ArgumentParser(description="Converteix full d'sprites RGBA al 50% d'amplada per a Mode 0 CPC.")
    ap.add_argument("input", help="PNG RGBA d'entrada (ex: 128x128)")
    ap.add_argument("output", help="PNG RGBA Mode 0 de sortida (ex: 64x128)")
    ap.add_argument("--cols", type=int, default=4, help="Columnes de cel·les al full (defecte: 4)")
    ap.add_argument("--rows", type=int, default=4, help="Files de cel·les al full (defecte: 4)")
    ap.add_argument("--preview", default=None, help="PNG opcional 2x horitzontal per previsualitzar proporció real 4:3")
    args = ap.parse_args()

    im_src = Image.open(args.input)
    im_out = convert_spritesheet(im_src, cols=args.cols, rows=args.rows)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    im_out.save(args.output)
    print(f"[OK] Sprites Mode 0 desats a: {args.output} ({im_out.width}x{im_out.height}, RGBA)")

    if args.preview:
        im_prev = im_out.resize((im_out.width * 2, im_out.height), Image.NEAREST)
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        im_prev.save(args.preview)
        print(f"[OK] Preview proporció 4:3 desat a: {args.preview} ({im_prev.width}x{im_prev.height})")


if __name__ == "__main__":
    main()
