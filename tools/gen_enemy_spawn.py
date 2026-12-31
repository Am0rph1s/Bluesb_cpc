#!/usr/bin/env python3
"""Genera la taula de spawns d'enemics d'un nivell (2..6) a partir de
tools/blues_dos/bb/staticres.c.

Nomes es converteixen els tipus que el motor C6 pot tractar:
  L2:
    type 11 -> static  (kind 22): op7 no hi ha case al switch DOS -> no es mou
    type 12 -> walker  (kind 18, op1): walk 1/2, atac 3
    type 13 -> llançador (kind 21, op7): walk 4/5, llançament 6
    type 14 -> walker  (kind 17, op10): walk 7/8, llançament 9
    type 21 -> walker  (kind 17, op10): walk 10/11, llançament 12
    El tipus 22 (premsa hidràulica, op11) queda fora: és un objecte mòbil
    vertical de 37 px i va en un subsistema propi.
  L3:
    type 3  -> guardia amb escut (kind 18, op2 sense tret): patrulla contínua,
               walk 0/1 (no dispara ni s'atura)
    type 4  -> policia amb pistola (kind 4): mateix comportament que a L1
               (patrulla + tret); walk 5/6, pose de tret 11
    type 6  -> gos     (kind 18, op1): walk 13/14 (celes de gen_enemy3_frames)
    Els tipus 5/23 (op4/op11) son movers, no walkers de C6.

Us:
  py -3 tools/gen_enemy_spawn.py --level 1 --out obj/lvl1/enemy_spawn.h
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from pack_level import parse_staticres_arrays  # noqa: E402

LEVEL_NAMES = ["magasin", "ent", "prison", "egou", "ville", "concert"]
MAX_OBJECTS = 41

# type DOS -> (kind CPC, vx, base_cell, aim_cell, throw_cell)
# L2 ENT (vegeu tools/gen_enemy2_frames.py per a les celes)
SPAWN_TYPES_L2 = {
    11: (31, 24, 0, 0, 0),    # científic walker (op1 / 1:1 DOS object_func_op1): walk 0/1
    12: (31, 24, 2, 2, 2),    # treballador walker (op1): walk 2/3
    13: (21, 32, 4, 6, 6),    # llançador (op7): walk 4/5, llançament 6
    14: (17, 20, 7, 9, 9),    # treballador llançador (op10): walk 7/8, llançament 9
    21: (17, 20, 10, 12, 12), # llançador (op10): walk 10/11, llançament 12
}

# L3 PRISON (vegeu tools/gen_enemy3_frames.py per a les celes)
# Atenció: a la decompilacio, object_func_opN implements op N+1
# (level_call_object_func fa switch(obj->op - 1)). Per tant:
#   t3  -> op2  -> object_func_op1  : patrulla (es gira a les parets)
#   t4  -> op3  -> object_func_op2  : patrulla i dispara (com la policia de L1)
#   t5  -> op4  -> object_func_op3  : ESTATIC, dispara en camp de visio (bazuka)
#   t6  -> op1  -> object_func_op0  : patrulla (rata)
#   t23 -> op11 -> object_func_op10 : ESTATIC, llança la bola en camp de visio
# Celes REALS d'ENEMI3.BIN (vegeu tools/check_enemy_cells.py):
#   0,1,2 t3 | 3,4,5 t4 | 6,7 t6 | 8,9,10 t23 | 11,12 t5 | 13 projectils
#   14 coet de la bazuka | 15 bola del presidiari
SPAWN_TYPES_L3 = {
    3: (31, 24, 0, 2, 2),      # guardia amb escut (op1): walk 0/1, atac 2
    4: (4, 24, 3, 5, 5),       # policia (op3): walk 3/4, tret 5
    5: (26, 0, 11, 12, 12),    # bazuka (op4): estatic, 11/12, coet cell 14
    6: (24, 24, 6, 7, 7),      # rata (op1): walk 6/7
    23: (17, 0, 8, 10, 10),    # presidiari (op11): estatic, 8 -> 10, bola cell 15
}

# L4 EGOU (vegeu tools/gen_enemy4_frames.py per a les celes)
# Les celes aim/throw han de caure dins de les 16 celes d'ENEMI4.BIN.
SPAWN_TYPES_L4 = {
    25: (31, 24, 0, 1, 1),    # policia L4 (objtype 2 -> op1: patrulla walk 0/1)
    26: (10, 16, 4, 5, 5),    # peix gran / monstre mari L4 (op5: neda diagonal 4/5)
    27: (28, 32, 6, 7, 7),    # rata gran L4 (op12: walker saltador rapid walk 6/7)
    28: (18, 24, 2, 3, 3),    # patruller L4 (op0: walk 2/3)
    29: (29, 32, 8, 9, 9),    # rata petita L4 (op12: walker saltador rapid walk 8/9)
    30: (22, 0,  13, 14, 14), # estatic L4 (op13: anim 13/14 1:1 DOS)
    31: (28, 32, 10, 11, 11), # walker mitja saltador L4 (op12: walk 10/11)
    32: (30, 0,  12, 12, 12), # aranya L4 (op14: puja i baixa vertical, cela 12)
    33: (8,  16, 14, 15, 15), # peix petit decoratiu d'aigua L4 (op15, swim 14/15, class 0)
    34: (9,  16, 4, 5, 5),    # peix gran d'aigua L4 (op15, swim 4/5, class 2)
}

# L5 VILLE (vegeu tools/gen_enemy5_frames.py)
SPAWN_TYPES_L5 = {
    4:  (4,  12, 0, 2, 2),     # policia (op2: vmax=24 DOS -> 12 CPC, walk 0/1 + tret 2)
    21: (17, 20, 3, 5, 5),     # cambrera llançadora (op10: walk 3/4 + throw 5)
    36: (17, 20, 6, 8, 8),     # home llançador (op10: walk 6/7 + throw 8)
    37: (18, 20, 9, 10, 10),   # patruller (op0: vmax=40 DOS -> 20 CPC, walk 9/10)
    38: (25, 20, 14, 15, 15),  # gos saltador (op18: walk 14/15)
    39: (31, 20, 11, 12, 12),  # walker (op1: vmax=40 DOS -> 20 CPC, walk 11/12)
}

# L6 CONCERT (vegeu tools/gen_enemy6_frames.py)
SPAWN_TYPES_L6 = {
    3: (31, 20, 0, 4, 4),      # guarda (op1: vmax=40 DOS -> 20 CPC, walk 0/1, atac 4)
    4: (4,  12, 7, 11, 11),    # policia (op2: vmax=24 DOS -> 12 CPC, walk 7/8, tret 11)
}

SPAWN_TYPES_DEFAULT = SPAWN_TYPES_L3


def generate(level_idx, out_path):
    if level_idx == 0:
        # Nivell 1: spawns oficials preservats
        l1_spawns = [
            (456, 1088, 15, 36, 1, 14, 15),
            (624, 1088, 15, 36, 1, 14, 15),
            (592, 960, 15, 36, 1, 14, 15),
            (744, 1088, 4, 24, 3, 14, 15),
            (280, 1088, 4, 24, 3, 14, 15),
            (272, 960, 4, 24, 3, 14, 15),
            (768, 496, 4, 0, 3, 14, 15),
            (688, 320, 4, 24, 3, 14, 15),
            (428, 480, 8, 16, 0, 0, 0),
            (548, 496, 8, 16, 0, 0, 0),
            (232, 64, 19, 24, 5, 14, 15),
            (512, 48, 19, 24, 5, 14, 15),
            (808, 64, 19, 24, 5, 14, 15),
            (352, 320, 31, 24, 7, 7, 15),
            (496, 320, 31, 24, 7, 7, 15),
            (72, 592, 17, 20, 9, 14, 15),
            (432, 960, 31, 24, 11, 11, 15),
            (624, 768, 31, 24, 11, 11, 15),
            (72, 464, 31, 24, 11, 11, 15),
            (584, 720, 31, 24, 11, 11, 15),
            (816, 768, 23, 0, 9, 15, 15),
        ]
        lines = [
            "#ifndef ENEMY_SPAWN_H",
            "#define ENEMY_SPAWN_H",
            "// Spawns L1 MAGASIN",
            "static const Spawn s_spawn[ENEMY_N] = {",
        ]
        for s in l1_spawns:
            lines.append(f"    {{ {s[0]}, {s[1]} << 3, {s[2]}, {s[3]}, {s[4]}, {s[5]}, {s[6]} }},")
        for _ in range(len(l1_spawns), 26):
            lines.append("    { -1000, 0, 19, 0, 5, 14, 15 }, // inactiu")
        lines.append("};")
        lines.append("#endif")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        open(out_path, "w").write("\n".join(lines) + "\n")
        print(f"{out_path}: {len(l1_spawns)} walkers actius")
        return

    dos_json = os.path.join(HERE, "dos_level_tables.json")
    arrays = parse_staticres_arrays(
        None if os.path.isfile(dos_json)
        else os.path.join(PROJ, "tools", "blues_dos", "bb", "staticres.c"))
    lname = LEVEL_NAMES[level_idx]
    xs = arrays["level_xpos_" + lname]
    ys = arrays["level_ypos_" + lname]
    data = arrays["level_data"]
    types = data[level_idx * MAX_OBJECTS:(level_idx + 1) * MAX_OBJECTS]

    spawn_map = {
        1: SPAWN_TYPES_L2,
        2: SPAWN_TYPES_L3,
        3: SPAWN_TYPES_L4,
        4: SPAWN_TYPES_L5,
        5: SPAWN_TYPES_L6,
    }
    spawn_types = spawn_map.get(level_idx, SPAWN_TYPES_DEFAULT)

    rows = []
    n = 0
    for slot in range(MAX_OBJECTS):
        t = types[slot]
        if t not in spawn_types:
            continue
        kind, vx, base, aim, throw = spawn_types[t]
        # DOS: centre X i base dels peus. CPC: top-left, PH=32.
        x = (xs[slot] >> 1) - 8
        y = ys[slot] - 32
        # L3 slot 25 (P25): a staticres.c neix a y=720 (r45, sobre taulell) i
        # caminant a la dreta passa per sobre del marcador tt=1 de (84,45) i
        # cau al passadis inferior sense caixa. Baixar-lo 16 px (r46, y=736 ->
        # cpc_y=704) el situa al terra real on patrulla netament entre col 76 i 84.
        if level_idx == 2 and slot == 25:
            y += 16
        rows.append((slot, t, x, y, kind, vx, base, aim, throw))
        n += 1

    max_enemies = 26
    if level_idx == 2:
        # L3: el presidiari del slot 10 es a les sales i el port encara no hi
        # te enemics. Descartem també el guardià del slot 2, redundant al
        # costat del policia de la zona inicial dreta. Aixi preservem el
        # guardià del checkpoint (slot 27) i les set rates estrategiques.
        PRIO = {23: 0, 5: 1, 4: 2, 6: 3, 3: 4}
        rows = [r for r in rows
                if not (r[1] == 23 and r[3] >= 72 * 16) and r[0] != 2]
        rows.sort(key=lambda r: (PRIO.get(r[1], 9), r[0]))
    if level_idx == 3:
        # L4: fora l'enemic de les sales i seleccionem 26 enemics del mapa.
        # Descartem el peix petit decoratiu (slot 3), el walker mitja inferior
        # (slot 15), el policia superior dret (slot 25) i el patruller
        # duplicat sobre el tren (slot 26). Conservem tots els peixos grans
        # i el policia S21 de la ruta secundaria.
        map_h = arrays["level_dim"][3 * 2 + 1] >> 4
        all_rows = list(rows)
        rows = [r for r in rows if r[3] + 32 < map_h * 16]
        map_rows = list(rows)
        selection_drops = {3, 15, 25, 26}
        rows = [r for r in rows if r[0] not in selection_drops]
        rows.sort(key=lambda r: (r[4] in (8, 9, 10), r[0]))
        dropped_rooms = [r for r in all_rows if r not in map_rows]
        dropped_limit = [r for r in map_rows if r[0] in selection_drops]
        print("  L4: %d enemics DOS, %d dins el mapa; ENEMY_N=%d" %
              (len(all_rows), len(map_rows), max_enemies))
        if dropped_limit:
            print("  L4: descartats per seleccio estrategica: %s" %
                  ", ".join("slot %d tipus %d" % (r[0], r[1])
                            for r in dropped_limit))
        if dropped_rooms:
            print("  L4: descartats per sales: %s" %
                  ", ".join("slot %d tipus %d" % (r[0], r[1]) for r in dropped_rooms))
    if len(rows) > max_enemies:
        rows = rows[:max_enemies]
    n = len(rows)

    lines = [
        "#ifndef ENEMY_SPAWN_H",
        "#define ENEMY_SPAWN_H",
        "// Generat per tools/gen_enemy_spawn.py: nivell %d (%s)." % (
            level_idx + 1, lname.upper()),
        "// { x, y8, kind, vx, base_cell, aim_cell, throw_cell }",
        "static const Spawn s_spawn[ENEMY_N] = {",
    ]
    for slot, t, x, y, kind, vx, base, aim, throw in rows:
        lines.append("    { %d, %d << 3, %d, %d, %d, %d, %d }, "
                     "// slot %d type 0x%02X" %
                     (x, y, kind, vx, base, aim, throw, slot, t))
    # ENEMY_N es 26; la resta queden fora de pantalla i no es dibuixen.
    for i in range(n, max_enemies):
        lines.append("    { -1000, 0, 19, 0, 5, 14, 15 }, // inactiu")
    lines.append("};")
    lines.append("#endif")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, "w").write("\n".join(lines) + "\n")
    print("%s: %d walkers actius" % (out_path, n))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--level", type=int, required=True, choices=range(0, 6))
    p.add_argument("--out", required=True)
    a = p.parse_args()
    generate(a.level, a.out)
