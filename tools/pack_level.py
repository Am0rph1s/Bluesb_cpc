#!/usr/bin/env python3
"""
pack_level.py - Empaquetador de dades de nivell per a Blues Brothers CPC (Banc 5)
=================================================================================
Extreu automàticament de les dades originals de DOS (tools/blues_dos/bb/staticres.c,
MAP0.BIN, TRIG0.BIN) les particularitats del nivell (dimensions, posició d'inici,
ascensors/entitats i spans de tiles animats com cintes i superfície d'aigua)
i genera src/level_pkg.h per ser compilat dins del mòdul de nivell al Banc 5.

Ãšs:
    py -3 tools/pack_level.py [level_num]
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)

LEVEL_NAMES = ["magasin", "ent", "prison", "egou", "ville", "concert"]

# Tile original de l'instrument obligatori a les dades DOS extretes
# (ROOMS/MAP). No es el mateix ID a tots els nivells: L1=159, L2=60,
# L3=149, L4=234, L5=65. L6 no en porta.
INSTRUMENT_TILES = [159, 60, 149, 234, 65, 0]

# Seqüències d'animació de tiles de DOS (level_tilesdata_1e8c a staticres.c)
# indexades pel byte 4 de TRIG.BIN (op_table2). LONGITUD EXACTA 1:1 DOS
# (no MCM6): el raig d'àcid fa 20 frames (10 on + 10 off = cicle 80 loops;
# a 25 fps són 3,2 s amb finestres d'1,6 s, com els 2,67 s del DOS a 30 Hz).
# Truncar a 6 donava cicles de 24 loops (0,96 s) sense finestra útil.
LEVEL_PALETTES = [
    # L1: Magatzem (magasin)
    [0x4B, 0x47, 0x40, 0x55, 0x44, 0x43, 0x5B, 0x4C, 0x57, 0x56, 0x52, 0x54, 0x5F, 0x5C, 0x58, 0x5D],
    # L2: Fabrica (ent)
    [0x4B, 0x47, 0x40, 0x46, 0x44, 0x55, 0x5E, 0x58, 0x57, 0x5D, 0x4C, 0x54, 0x45, 0x5C, 0x4D, 0x5F],
    # L3: Preso (prison)
    [0x4B, 0x47, 0x40, 0x5F, 0x44, 0x43, 0x55, 0x5C, 0x57, 0x56, 0x52, 0x54, 0x5B, 0x4C, 0x5E, 0x58],
    # L4: Clavegueres (egou)
    [0x4B, 0x47, 0x5E, 0x46, 0x44, 0x57, 0x5F, 0x40, 0x45, 0x58, 0x5D, 0x54, 0x5C, 0x4C, 0x55, 0x5B],
    # L5: Ciutat / Teulades (ville)
    [0x4B, 0x47, 0x5E, 0x40, 0x44, 0x5C, 0x45, 0x4F, 0x46, 0x58, 0x5B, 0x54, 0x5F, 0x5D, 0x4C, 0x4D],
    # L6: Concert (concert)
    [0x4B, 0x47, 0x58, 0x57, 0x44, 0x43, 0x5C, 0x5B, 0x46, 0x40, 0x4E, 0x54, 0x5D, 0x4C, 0x4A, 0x5F],
]

DOS_ANIM_SEQS = {
    67: [110, 110, 110, 110, 110, 110, 111, 112, 113, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 113, 112, 111, 110], # Comporta superior L4 (44 frames)
    68: [51, 51, 51, 51, 51, 51, 51, 51, 51, 110, 111, 112, 113, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 123, 113, 112, 111, 110, 51, 51, 51, 51], # Comporta inferior L4 (44 frames)
    19: [147, 146, 167, 146],  # level_tiledata_1cce (4 frames; 167 = buit b6=255)
    20: [133, 132, 131],  # level_tiledata_1cd4: cinta dreta L2 (cap/cua)
    21: [143, 144, 145],  # level_tiledata_1cd9: cinta esquerra L2 (cap/cua)
    22: [128, 129, 130, 140],  # level_tiledata_1cde: cinta esquerra L2 (cos)
    23: [221, 220, 219, 218],  # level_tiledata_1ce4: cinta dreta L2 (cos)
    24: [134, 135, 136],  # level_tiledata_1cea: trituradores / dents 1 (3 frames)
    25: [137, 138, 139],  # level_tiledata_1cef: trituradores / dents 2 (3 frames)
    26: [188, 190, 192],  # level_tiledata_1cf4: panell / llums L2 (3 frames)
    27: [189, 191, 193],  # level_tiledata_1cf9: panell / llums L2 (3 frames)
    28: [194, 195],       # level_tiledata_1cfe: panell / llums L2 (2 frames)
    29: [253, 252, 251],  # level_tiledata_1d1c: corró cinta dreta L1
    30: [240, 241, 242],  # level_tiledata_1d21: corró cinta esquerra L1
    31: [248, 249, 250],  # level_tiledata_1d26: cos cinta dreta L1
    32: [239, 238, 237],  # level_tiledata_1d2b: cos cinta esquerra L1
    59: [44, 45, 45, 44, 45, 44, 45, 44, 45, 44,
         90, 90, 90, 90, 90, 90, 90, 90, 90, 90],  # level_tiledata_1dcf (20: 10 on + 10 off b6=255)
    60: [10, 46, 47, 38, 47, 38, 46, 47, 38, 46, 38,
         10, 10, 10, 10, 10, 10, 10, 10, 10],  # level_tiledata_1de5 (20: 11 on + 9 off)
    63: [157, 158, 174],  # level_tiledata_1e00: banderola fi de nivell L1 (3 frames)
    64: [205, 206, 207],  # level_tiledata_1e05: banderola fi de nivell L2 (3 frames)
    66: [165, 166, 167],  # banderola fi de nivell L4 (3 frames)
    70: [236, 237, 238],  # level_tiledata_1e0a: banderola fi de nivell L3 (3 frames)
    76: [131, 199],       # level_tiledata_1e48: superfície d'aigua (peixeres)
    77: [149, 217],       # level_tiledata_1e4c: vora dreta peixera
    # L5 VILLE (fanals i retols)
    71: [109, 110, 111],
    72: [103, 105, 107, 105, 107, 103],
    73: [104, 106, 108, 104, 106, 108],
    # L6 CONCERT (focus escenari)
    74: [230, 232, 234, 232, 234, 230],
    75: [231, 233, 235, 233, 231, 235],
    78: [170, 247],       # level_tiledata_1e50: vora esquerra peixera
    4: [149, 149, 149, 149, 149, 149, 149, 149, 149, 146, 147, 146, 147, 146, 147, 146],
    5: [146, 147, 146, 147, 146, 147, 146, 149, 149, 149, 149, 149, 149, 149, 149, 149],
    7: [149, 149, 149, 149, 149, 149, 149, 149, 149, 166, 167, 168, 167, 168, 166, 168],
    8: [167, 168, 167, 166, 166, 168, 167, 149, 149, 149, 149, 149, 149, 149, 149, 149],
}


DOS_TABLES_JSON = os.path.join(HERE, "dos_level_tables.json")


def load_dos_tables():
    """Carrega les taules DOS pre-extretes de tools/dos_level_tables.json."""
    import json
    with open(DOS_TABLES_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_staticres_arrays(path=None):
    if (path is None or not os.path.isfile(path)) and os.path.isfile(DOS_TABLES_JSON):
        return load_dos_tables()["arrays"]
    txt = open(path, "r", encoding="utf-8", errors="replace").read()
    arrays = {}
    for m in re.finditer(r"const\s+\w+\s+(\w+)\[\]\s*=\s*\{([^}]*)\}", txt, re.S):
        name = m.group(1)
        vals = [int(x.strip(), 0) for x in m.group(2).split(",") if x.strip()]
        arrays[name] = vals
    for m in re.finditer(r"uint8_t\s+(\w+)\[\]\s*=\s*\{([^}]*)\}", txt, re.S):
        name = m.group(1)
        vals = [int(x.strip(), 0) for x in m.group(2).split(",") if x.strip()]
        arrays[name] = vals
    return arrays


def load_dos_anim_seqs(staticres_path, arrays):
    """Retorna {b4: [frames]} llegint level_tilesdata_1e8c/1fe8.

    La taula DOS indexa les sequencies per b4 (0..85 i 0..16 per b4>=128).
    Cada array es [pos_inicial, llargada, frame0, ...]. Substitueix la
    llista manual DOS_ANIM_SEQS, que no cobria les 20 sequencies del L4.
    """
    seqs = {}
    if os.path.isfile(DOS_TABLES_JSON):
        tbl = load_dos_tables()
        lists = ((0, tbl["level_tilesdata_1e8c"]), (128, tbl["level_tilesdata_1fe8"]))
    else:
        txt = open(staticres_path, "r", encoding="utf-8", errors="replace").read()
        lists = []
        for base, list_name in ((0, "level_tilesdata_1e8c"),
                                (128, "level_tilesdata_1fe8")):
            m = re.search(list_name + r"\[\]\s*=\s*\{(.*?)\};", txt, re.S)
            if m:
                lists.append((base, [x.strip() for x in m.group(1).split(",") if x.strip()]))
    for base, names in lists:
        for i, name in enumerate(names):
            vals = arrays.get(name)
            if not vals or len(vals) < 2:
                continue
            n = vals[1]
            if n and 2 + n <= len(vals):
                seqs[base + i] = vals[2:2 + n]
    return seqs


def build_level_pkg(level_idx=0, out_dir=None):
    measure_only = "--measure" in sys.argv
    staticres_path = os.path.join(HERE, "blues_dos", "bb", "staticres.c")
    arrays = parse_staticres_arrays(staticres_path)
    anim_seqs = dict(DOS_ANIM_SEQS)
    # Nomes L4: la resta de nivells ja tenen les sequencies que caben al
    # seu Banc 5 (afegir-les totes feia petar L1 a 0x805A).
    if level_idx == 3:
        anim_seqs.update(load_dos_anim_seqs(staticres_path, arrays))
        # b4=83 és l'animació dels discos de vinil (48/50/80/82/100/102).
        # Es manté desactivada a L4, igual que a L1-L3, per evitar el cost
        # de repintar els nombrosos spans de discos amb el presupost de Z80.
        anim_seqs.pop(83, None)
    elif level_idx == 2:
        dos_seqs = load_dos_anim_seqs(staticres_path, arrays)
        for k in (0, 1, 2, 3, 6, 9, 10, 15, 69):
            if k in dos_seqs:
                anim_seqs[k] = dos_seqs[k]
    elif level_idx == 0:
        dos_seqs = load_dos_anim_seqs(staticres_path, arrays)
        if 53 in dos_seqs:
            anim_seqs[53] = dos_seqs[53]
    lname = LEVEL_NAMES[level_idx]

    map_w = arrays["level_dim"][level_idx * 2]
    map_h = arrays["level_dim"][level_idx * 2 + 1] >> 4
    xpos_arr = arrays[f"level_xpos_{lname}"]
    ypos_arr = arrays[f"level_ypos_{lname}"]
    level_data = arrays["level_data"][level_idx * 41 : (level_idx + 1) * 41]

    # Objectes tipus 7 = Ascensors magnètics (convertits a coordenades Mode 0: X / 2)
    elevators = []
    for slot, obj_kind in enumerate(level_data):
        if obj_kind == 7:
            dos_x = xpos_arr[slot]
            dos_y = ypos_arr[slot]
            m0_center_x = (dos_x >> 1) - 120 if slot < 23 else (dos_x >> 1)
            # Nota: a Magasin slots 19..23 tenen les coordenades exactes del mapa Mode 0:
            elevators.append((slot, dos_x, dos_y))

    # PREMSES (op11): objectes amb level_objtypes[type] == 12. Al DOS
    # (objects.c object_func_op11) puja 40 passos, baixa 40 i reescriu els
    # tiles que deixa al pas: el jugador hi puja. Coordenades: X centrat
    # (DOS 320 -> CPC 160, horitzontal 2:1) i Y als peus (vertical 1:1).
    obj_types = arrays["level_objtypes"]
    presses = []
    for slot, obj_kind in enumerate(level_data):
        if level_idx == 1 and obj_kind < len(obj_types) and obj_types[obj_kind] == 12:
            dos_x = xpos_arr[slot]
            dos_y = ypos_arr[slot]
            presses.append((slot, dos_x >> 1, dos_y, dos_x >> 4))
    press_x = [p[1] for p in presses]
    press_y = [p[2] for p in presses]
    press_col = [p[3] for p in presses]

    # Formula oficial DOS_CPC_COORDINATES per defecte:
    start_px = (xpos_arr[39] >> 1) - 8
    start_py = ypos_arr[39] - 30
    dos_x = xpos_arr[39]
    dos_y = ypos_arr[39]
    cam_col = (dos_x >> 4) - ((320 // 16) // 2)
    if cam_col < 0:
        cam_col = 0
    cam0_x4 = cam_col * 2
    max_cam_x4 = max(0, (map_w * 2) - 40)
    if cam0_x4 > max_cam_x4:
        cam0_x4 = max_cam_x4
    cam_top = ((dos_y >> 4) - ((160 // 16) // 2 + 1)) << 4
    if cam_top < 0:
        cam_top = 0
    level_h_px = map_h * 16
    if cam_top + 176 > level_h_px:
        cam_top = level_h_px - 176
    else:
        cam_top += 16
    if cam_top < 0:
        cam_top = 0
    cam0_row = cam_top >> 3
    max_cam_row = max(0, (map_h * 2) - 20)
    if cam0_row > max_cam_row:
        cam0_row = max_cam_row

    if level_idx == 0:
        elev_x = [760, 808, 760, 808, 304]
        elev_y = [384, 464, 592, 736, 784]
        elev_col = [95, 101, 95, 101, 38]
    elif level_idx == 4:
        scaffolds = []
        for slot in range(7):
            dos_x = xpos_arr[slot]
            dos_y = ypos_arr[slot]
            center_x = dos_x >> 1
            scaffolds.append((slot, center_x, dos_y, center_x >> 3))
        elev_x = [s[1] for s in scaffolds]
        elev_y = [s[2] for s in scaffolds]
        elev_col = [s[3] for s in scaffolds]
    elif level_idx == 5:
        elev_x = [528, 528]
        elev_y = [448, 688]
        elev_col = [66, 66]
        start_px = 24
        start_py = 320
        cam0_x4 = 0
        cam0_row = 34
    else:
        elev_x = [(x >> 1) for _, x, _ in elevators]
        elev_y = [y for _, _, y in elevators]
        elev_col = [(x >> 4) for _, x, _ in elevators]
        if level_idx == 3:
            # L4 (egou): DOS start=(64,32) -> col 4 es escala (type 7) entre parets
            # solides a col 3 (flags=3, r=3 type=1) i col 5 (r=0 flags=3).
            # Centrar a col 4 ((4<<3)-4 = 28) deixa el jugador net dins l'escala
            # i cam0_row=0 mostra la fila superior des del primer frame.
            start_px = 28
            cam0_row = 0

    DOS_RESTART_X = [720, 912, 336, 288, 960, 64]
    DOS_RESTART_Y = [496, 752, 816, 304, 592, 352]
    chk_px = (DOS_RESTART_X[level_idx] - 16) // 2
    if level_idx == 2:
        # L3: DOS_RESTART_X=336 -> col 20 es paret solida; centrar a col 21 (164)
        chk_px = 164
    elif level_idx == 4:
        # L5: DOS_RESTART_X=960 (col 60) queda dins la patrulla del gos saltador
        # (obj 16, que gira a col 61 en detectar tt=1 a col 63 -> ex <= 481).
        # Posar chk_px=496 (cols 62..63, sobre el pal del checkpoint a la vora
        # dreta de la plataforma 47..63) deixa 6 px de marge segur (496-9=487 > 481).
        chk_px = 496
    chk_py = DOS_RESTART_Y[level_idx] - (30 if level_idx == 4 else 32)
    chk_cam_x4 = max(0, min((map_w * 2) - 40, (chk_px - 80) // 4))
    chk_cam_row = max(0, min((map_h * 2) - 20, (chk_py - 80) // 8))

    # Fitxers del nivell (permetre N nivells: MAP<n>.BIN, TRIG<n>.BIN...)
    map_path = os.path.join(PROJ, "assets", "bbdata", "MAP%d.BIN" % level_idx)
    trig_path = os.path.join(PROJ, "assets", "bbdata", "TRIG%d.BIN" % level_idx)
    rooms_path = os.path.join(PROJ, "assets", "bbdata", "ROOMS%d.BIN" % level_idx)
    tileset_path = os.path.join(PROJ, "assets", "bbdata", "TILESET%d.BIN" % level_idx)
    map_bin = open(map_path, "rb").read()
    trig_bin = open(trig_path, "rb").read()
    rooms_bin = open(rooms_path, "rb").read() if os.path.exists(rooms_path) else b""
    tileset_full = open(tileset_path, "rb").read()

    # Només les seqs realment presents al mapa (1:1 DOS: op_table2 per tile).
    # Abans s'empaquetaven totes (12) a tots els nivells i el C5 d'L2
    # desbordava (marge 0 -> FATAL 0x80A2). Ara L1=7, L2=àcid.
    present_b4 = sorted({trig_bin[t * 10 + 4] for t in set(map_bin) | set(rooms_bin)} & set(anim_seqs.keys()))
    used_b4 = present_b4
    b4_to_seq = {b4: i for i, b4 in enumerate(used_b4)}

    spans = []
    for r in range(map_h):
        c = 0
        while c < map_w:
            t = map_bin[(r << 7) + c]
            b4 = trig_bin[t * 10 + 4]
            if b4 in b4_to_seq:
                c0 = c
                while c < map_w and trig_bin[map_bin[(r << 7) + c] * 10 + 4] == b4:
                    c += 1
                spans.append((r, c0, c - 1, b4_to_seq[b4], b4))
            else:
                c += 1

    # Extreure les taules de triggers d'ítems/bonus/malus (byte 6 de TRIG.BIN -> level_triggersdata_2030)
    if os.path.isfile(DOS_TABLES_JSON):
        tbl = load_dos_tables()
        names6 = tbl["level_triggersdata_2030"]
        names4b = [x for x in tbl["level_tilesdata_1fe8"] if x != "0"]
    else:
        txt = open(staticres_path, "r", encoding="utf-8", errors="replace").read()
        m6 = re.search(r"level_triggersdata_2030\[\]\s*=\s*\{([^}]*)\}", txt, re.S)
        names6 = [x.strip() for x in m6.group(1).split(",") if x.strip()]
        m4b = re.search(r"level_tilesdata_1fe8\[\]\s*=\s*\{([^}]*)\}", txt, re.S)
        names4b = [x.strip() for x in m4b.group(1).split(",") if x.strip() and x.strip() != "0"]

    used_b6 = sorted(set(trig_bin[t * 10 + 6] for t in range(256) if trig_bin[t * 10 + 6] != 255))
    # L'àcid (kind=10, b6=2/3/4) es gestiona per b6 directe a moving_bank
    # (dany segueix MAP_MUT) i no cal entrada a s_level_trig3: estalvia C5.
    # I només els b6 presents al mapa+sales (p. ex. b6=27 no hi és a L2).
    b6_in_level = set(trig_bin[t * 10 + 6] for t in set(map_bin) | set(rooms_bin))
    trig_b6 = [b6 for b6 in used_b6
               if b6 in b6_in_level and list(arrays[names6[b6]])[1] in (11, 12)]
    # Switches/palanques: entrades de level_triggersdata_2030 amb p[1] < 10.
    # El DOS les processa amb triggers_update_tiles2: canvien un conjunt de
    # tiles (palanca + comporta) i la propia palanca passa a un altre b6.
    switch_b6s = [b6 for b6 in used_b6
                  if b6 in b6_in_level and list(arrays[names6[b6]])[1] < 10]
    b6_to_idx = {b6: i for i, b6 in enumerate(trig_b6)}
    b6_lut = [b6_to_idx.get(b6, 0xFF) for b6 in range(64)]

    trig_entries = []
    for b6 in trig_b6:
        p = list(arrays[names6[b6]])
        # trig_b6 ja filtra kind 11/12 (l'àcid va per b6 directe).
        p2 = p[2]
        b4 = trig_bin[p2 * 10 + 4]
        final_bg = p2
        if 128 <= b4 < 255:
            # DOS staticres.c trunca level_tiledata_1b18 (b4=143, 0x1B18..0x1B1E) a 6 B,
            # ometent el 7e byte 0x01 (totxanes netes) que TRIG4.BIN[49][8]=6 llegeix.
            final_bg = 1 if b4 == 143 else arrays[names4b[b4 - 128]][-1]
        # (kind=p[1], bg_tile, add_vinyls=p[3], sub_vinyls=p[4], add_heart=p[5],
        #  special_anim=p[6], instrument=p[7], exit_flag=p[8], popup_or_chk=p[9], add_life=p[10], b6)
        trig_entries.append((p[1], final_bg, p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], b6))

    # L'instrument col·leccionable obligatori viu exclusivament a la sala secreta (ROOMS0.BIN).
    # Al mapa principal no hi ha d'aparèixer duplicat.
    inst_col, inst_row, inst_tile = (0, 0, 0)

    # --- Compactacio d'IDs de tile (build-time, 1:1) ---------------------
    # Es reordena el tileset amb els tiles realment usats i es remapegen
    # mapa, sales, TRIG, restore, sequencies animades i bg_tile dels triggers.
    # Els IDs compactes son els que veu el runtime (tileset + TRIG + mapa).
    used = set(map_bin) | set(rooms_bin)
    for b4 in present_b4:
        used |= set(anim_seqs[b4])
    for entry in trig_entries:
        used.add(entry[1])
    switch_targets = set()
    switch_targets.add(15)
    for b6 in switch_b6s:
        p = list(arrays[names6[b6]])
        ns, nc = p[0], p[1]
        base = 2 + (ns - 1) * nc * 4
        for k in range(nc):
            t_sw = p[base + k * 4 + 2]
            if t_sw in (241, 245, 246):
                used.add(t_sw)
                switch_targets.add(t_sw)
    instr_orig = INSTRUMENT_TILES[level_idx]
    if level_idx == 4:
        used |= {24, 65, 2}          # vinil, instrument, tile buit L5
    elif level_idx == 5:
        used |= {106}                # tile buit L6 (sense vinils ni instruments)
    else:
        used |= {208, instr_orig, 96}  # vinil, instrument, tile buit L1..L4
    tile_order = sorted(used)
    for t in sorted(switch_targets - used):
        tile_order.append(t)
    assert len(tile_order) <= 256, len(tile_order)
    remap = [0] * 256
    for i, t in enumerate(tile_order):
        remap[t] = i
    assert len(tileset_full) == 16384, len(tileset_full)
    tileset_c = b"".join(tileset_full[t * 64:(t + 1) * 64] for t in tile_order)
    map_c = bytes(remap[t] for t in map_bin)
    rooms_c = bytes(remap[t] for t in rooms_bin)
    # TRIG compacte (5 B): type, flags|data5<<2, op, b6, avt.
    # El byte 5 original (DOS triggers_get_tile_data, nomes 0/1) s'empaca al
    # bit 2 de flags perque el runtime pugui implementar unk2E (ajupiment).
    # Els bits 0/1 son parets i el bit 2 no xoca amb cap comprovacio &1/&2.
    # Els col·leccionables/bonus que desapareixen (kind 11/12 amb final_bg != t,
    # p. ex. vinils i cors a L4/L5) no han d'actuar com a marcadors de gir (tt=1)
    # per als enemics. Els marcadors purs (b6=255), els hazards (b6=2..5) i els
    # checkpoints persistents (final_bg == t, com L5 col 63 b6=59) mantenen tt=1.
    b6_final_bg = {e[10]: e[1] for e in trig_entries}
    trig_c = []
    for t in tile_order:
        tt = trig_bin[t * 10]
        b1, b5 = trig_bin[t * 10 + 1], trig_bin[t * 10 + 5]
        b6 = trig_bin[t * 10 + 6]
        if tt == 1 and b6 in b6_final_bg and b6_final_bg[b6] != t:
            tt = 0
        assert b5 in (0, 1), "TRIG tile %d: byte5=%d (nomes 0/1)" % (t, b5)
        trig_c.append(bytes((tt, b1 | (b5 << 2),
                             trig_bin[t * 10 + 2], b6,
                             trig_bin[t * 10 + 9])))
    trig_c = b"".join(trig_c)
    if level_idx == 3:
        # L4: tile 0 is also used as scenery. Only the beams in the
        # first row of the rooms should stop a jump (solid op 20).
        beam = remap[0]
        solid = len(tile_order)
        assert solid < 256 and tile_order[beam] == 0
        tile_order.append(0)
        tileset_c += tileset_c[beam * 64:(beam + 1) * 64]
        trigger = trig_c[beam * 5:(beam + 1) * 5]
        assert trigger[2] == 25
        trig_c += trigger[:2] + bytes([20]) + trigger[3:]
        width = len(rooms_c) // 10
        rooms_c = rooms_c[:width].replace(bytes([beam]), bytes([solid])) + rooms_c[width:]
    trig_entries = [
        (k, remap[bg], av, sv, ah, sa, inst, ex, pop, al, b6)
        for (k, bg, av, sv, ah, sa, inst, ex, pop, al, b6) in trig_entries
    ]
    if inst_tile:
        inst_tile = remap[inst_tile]
    if level_idx == 4:
        tile_vinyl_c = remap[24]
        tile_empty_c = remap[2]
    elif level_idx == 5:
        tile_vinyl_c = 0
        tile_empty_c = remap[106]
    else:
        tile_vinyl_c = remap[208]
        tile_empty_c = remap[96]
    tile_instr_c = remap[instr_orig] if instr_orig else 0
    # Taula compacta de switches: (b6, n_states, n_changes, offset) + tiles.
    switch_b6_c, switch_ns, switch_nc, switch_off, switch_tiles = [], [], [], [], []
    for b6 in switch_b6s:
        p = list(arrays[names6[b6]])
        ns, nc = p[0], p[1]
        base = 2 + (ns - 1) * nc * 4
        changes = []
        for k in range(nc):
            col = p[base + k * 4]
            row = p[base + k * 4 + 1]
            tile = p[base + k * 4 + 2]
            if tile in (241, 245, 246):
                changes.append((col, row, remap[tile]))
                continue
            changes.append((col, row, remap[15]))
        if not changes:
            continue
        switch_b6_c.append(b6)
        switch_ns.append(1)
        switch_nc.append(len(changes))
        switch_off.append(len(switch_tiles))
        for col, row, tile in changes:
            switch_tiles.extend((col, row, tile))
    print("  tile compaction: %d tiles usats (tileset %d B, TRIG %d B)" %
          (len(tile_order), len(tileset_c), len(trig_c)))
    if measure_only:
        return
    for name, data in (("TILESETC%d.BIN" % level_idx, tileset_c),
                       ("MAPC%d.BIN" % level_idx, map_c),
                       ("ROOMSC%d.BIN" % level_idx, rooms_c),
                       ("TRIGC%d.BIN" % level_idx, trig_c)):
        with open(os.path.join(PROJ, "assets", "bbdata", name), "wb") as f:
            f.write(data)

    elev_storage = max(1, len(elev_x))
    span_storage = max(1, len(spans))
    trig_storage = max(1, len(trig_entries))
    lines = [
        "#ifndef LEVEL_PKG_H",
        "#define LEVEL_PKG_H",
        "",
        "// ============================================================================",
        f"// level_pkg.h - Paquet de dades del Nivell {level_idx + 1} ({lname.upper()}) per al Banc 5",
        "// Generat automàticament per tools/pack_level.py des de MAP0.BIN + TRIG0.BIN",
        "// i tools/blues_dos/bb/staticres.c. NO EDITAR MANUALMENT.",
        "// ============================================================================",
        "",
        f"#define LEVEL_ID            {level_idx}",
        f"#define LEVEL_MAP_W         {map_w}",
        f"#define LEVEL_MAP_H         {map_h}",
        f"#define LEVEL_W_PX          ({map_w} * 8)",
        f"#define LEVEL_MAX_CAM_ROW   {(map_h * 2) - 20}",
        f"#define LEVEL_START_PX      {start_px}",
        f"#define LEVEL_START_PY      {start_py}",
        f"#define LEVEL_CAM0_X4       {cam0_x4}",
        f"#define LEVEL_CAM0_ROW      {cam0_row}",
        f"#define LEVEL_CHK_PX        {chk_px}",
        f"#define LEVEL_CHK_PY        {chk_py}",
        f"#define LEVEL_CHK_CAM_X4    {chk_cam_x4}",
        f"#define LEVEL_CHK_CAM_ROW   {chk_cam_row}",
        "",
        f"#define LEVEL_ELEVATOR_COUNT {len(elev_x)}",
        f"#define LEVEL_ELEVATOR_STORAGE {elev_storage}",
        f"#define LEVEL_PRESS_COUNT {len(press_x)}",
        f"#define LEVEL_PRESS_STORAGE {max(1, len(press_x))}",
        f"#define LEVEL_SCAFFOLD_COUNT {len(elev_x) if level_idx == 4 else 0}",
        f"#define LEVEL_HAS_WATER {(1 if any(trig_bin[x * 10] in (11, 12, 13, 14, 15) for x in (set(map_bin) | set(rooms_bin))) else 0)}",
        f"#define LEVEL_HAS_PIPE {(1 if any((t in (17, 18, 19)) for t in set(trig_bin[x * 10 + 2] for x in (set(map_bin) | set(rooms_bin)))) else 0)}",
        f"#define LEVEL_HAS_CONVEYOR {(1 if any((t in (27, 28, 29, 30, 32, 33, 34, 35, 36, 37, 38, 39)) for t in set(trig_bin[x * 10 + 2] for x in (set(map_bin) | set(rooms_bin)))) else 0)}",
        f"#define LEVEL_HAS_SLOPES {(1 if any((t in (32, 33, 34, 35, 36, 37, 38, 39)) for t in set(trig_bin[x * 10 + 2] for x in (set(map_bin) | set(rooms_bin)))) else 0)}",
        f"#define LEVEL_HAS_ACID {(1 if any((t in (2, 3, 4, 5)) for t in set(trig_bin[x * 10 + 6] for x in (set(map_bin) | set(rooms_bin)))) else 0)}",
        f"#define LEVEL_HAS_BALLOON {(1 if any((trig_bin[x * 10] == 8) for x in (set(map_bin) | set(rooms_bin))) else 0)}",
        f"#define LEVEL_HAS_UMBRELLA {(1 if any((trig_bin[x * 10] == 9) for x in (set(map_bin) | set(rooms_bin))) else 0)}",
        f"#define LEVEL_INST_COL      {inst_col}",
        f"#define LEVEL_INST_ROW      {inst_row}",
        f"#define LEVEL_INST_TILE     {inst_tile}",
        "",
        "#ifndef LEVEL_PKG_DEFS_ONLY",
        "static const i16 s_bank_start_x[LEVEL_ELEVATOR_STORAGE] = { "
        + (", ".join(str(x) for x in elev_x) if elev_x else "0")
        + " };",
        "static const i16 s_bank_start_y[LEVEL_ELEVATOR_STORAGE] = { "
        + (", ".join(str(y) for y in elev_y) if elev_y else "0")
        + " };",
        "static const u8 s_bank_map_col[LEVEL_ELEVATOR_STORAGE] = { "
        + (", ".join(str(c) for c in elev_col) if elev_col else "0")
        + " };",
        "static const i16 s_bank_press_x[LEVEL_PRESS_STORAGE] = { "
        + (", ".join(str(x) for x in press_x) if press_x else "0")
        + " };",
        "static const i16 s_bank_press_y[LEVEL_PRESS_STORAGE] = { "
        + (", ".join(str(y) for y in press_y) if press_y else "0")
        + " };",
        "static const u8 s_bank_press_map_col[LEVEL_PRESS_STORAGE] = { "
        + (", ".join(str(c) for c in press_col) if press_col else "0")
        + " };",
        "",
        "// Seqüències EXACTES 1:1 DOS en pla (sense MCM6): cada b4 cicla amb",
        "// el seu propi període (2/3/4/20 frames × tick de 4 game-frames).",
        "// Índex: tile = s_anim_data[s_anim_off[seq] + s_anim_phase[seq]].",
        "// s_anim_len porta sentinella 0 (bucle sense comptador).",
        f"#define LEVEL_ANIM_SEQ_COUNT {len(used_b4)}",
        f"#define LEVEL_ANIM_DATA_LEN {sum(len(anim_seqs[b4]) for b4 in used_b4)}",
    ]
    assert len(used_b4) <= 24, "massa seqs (s_anim_pos és [24])"
    flat, offs, lens = [], [], []
    for b4 in used_b4:
        seq = [remap[t] for t in anim_seqs[b4]]
        offs.append(len(flat))
        lens.append(len(seq))
        flat.extend(seq)
    assert len(flat) <= 255, "s_anim_data no cap en índex u8"
    data_storage = max(1, len(flat))
    seq_storage = max(1, len(used_b4))
    lines.append(
        "static const u8 s_anim_data[%d] = { %s };" % (
            data_storage,
            ", ".join(str(t) for t in flat) if flat else "0")
    )
    lines.append(
        "static const u8 s_anim_off[%d] = { %s };" % (
            seq_storage,
            ", ".join(str(o) for o in offs) if offs else "0")
    )
    lines.append(
        "static const u8 s_anim_len[%d] = { %s };" % (
            seq_storage + 1,
            (", ".join(str(l) for l in lens) + ", 0") if lens else "0")
    )
    lines.append("")
    lines.append("// Trams animats: (row, col_ini, col_fi, seq). Tipus AnimSpan de moving.h.")
    lines.append("")
    lines.append(f"#define LEVEL_ANIM_SPAN_COUNT {len(spans)}")
    lines.append(f"#define LEVEL_ANIM_SPAN_STORAGE {span_storage}")
    lines.append("static const AnimSpan s_level_anim_spans[LEVEL_ANIM_SPAN_STORAGE] = {")
    for r, c0, c1, seq_idx, b4 in spans:
        lines.append(
            f"    {{ {r:2d}, {c0:3d}, {c1:3d}, {seq_idx} }}, // row {r}, cols {c0}..{c1} (DOS b4={b4})"
        )
    if not spans:
        lines.append("    { 0, 0, 0, 0 },")
    lines.append("};")
    lines.append("")
    lines.append("// Taula de triggers d'ítems / bonus / malus (DOS level_triggersdata_2030)")
    lines.append("typedef struct {")
    lines.append("    u8 kind;         // 11 = directe, 12 = amb popup emergent")
    lines.append("    u8 bg_tile;      // tile de fons net que substitueix l'ítem al mapa")
    lines.append("    u8 add_vinyls;   // vinils a sumar (+1, +50)")
    lines.append("    u8 sub_vinyls;   // vinils a restar (-10, -20, -30, -40, -50)")
    lines.append("    u8 add_heart;    // +1 cor d'energia (màx 5)")
    lines.append("    u8 special_anim; // 21 = ballar")
    lines.append("    u8 instrument;   // >0 = objecte col·leccionable obligatori del nivell")
    lines.append("    u8 exit_flag;    // 1 = meta final de nivell (requereix instrument)")
    lines.append("    u8 popup_or_chk; // kind==12: grab_type (16..22); kind==11: checkpoint")
    lines.append("    u8 add_life;     // +1 vida (ulleres i barret)")
    lines.append("} LevelTriggerEntry;")
    lines.append("")
    # Identificar quins sprites emergents (grab_type 16..22) s'utilitzen realment en aquest nivell
    used_popups = sorted(set(
        pop for (kind, _, _, _, _, _, _, _, pop, _, _) in trig_entries
        if kind == 12 and 16 <= pop <= 22
    ))
    popup_to_idx = {pop: i for i, pop in enumerate(used_popups)}

    lines.append(f"#define LEVEL_TRIG3_COUNT {len(trig_entries)}")
    lines.append(f"#define LEVEL_TRIG3_STORAGE {trig_storage}")
    lines.append("static const LevelTriggerEntry s_level_trig3[LEVEL_TRIG3_STORAGE] = {")
    for kind, bg, av, sv, ah, sa, inst, ex, pop, al, b6 in trig_entries:
        pop_val = popup_to_idx.get(pop, 0xFF) if kind == 12 else pop
        lines.append(
            f"    {{ {kind:2d}, {bg:3d}, {av:2d}, {sv:2d}, {ah}, {sa:2d}, {inst}, {ex}, {pop_val:3d}, {al} }}, // DOS b6={b6}"
        )
    if not trig_entries:
        lines.append("    { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 },")
    lines.append("};")
    lines.append("")
    lines.append("// LUT ràpida: byte 6 de TRIG.BIN (0..63) -> índex a s_level_trig3 (0xFF = cap)")
    lines.append("static const u8 s_b6_to_trig3[64] = {")
    for i in range(0, 64, 16):
        chunk = ", ".join(f"0x{v:02X}" if v == 0xFF else f"{v:4d}" for v in b6_lut[i : i + 16])
        lines.append(f"    {chunk},")
    lines.append("};")
    lines.append("")

    lines.append("// Switches/palanques (DOS triggers_update_tiles2, b6 < 10).")
    lines.append(f"#define LEVEL_SWITCH_COUNT {len(switch_b6_c)}")
    if switch_b6_c:
        fmt = lambda a: ", ".join(str(v) for v in a)
        lines.append(f"static const u8 s_switch_b6[LEVEL_SWITCH_COUNT] = {{ {fmt(switch_b6_c)} }};")
        lines.append(f"static const u8 s_switch_off[LEVEL_SWITCH_COUNT] = {{ {fmt(switch_off)} }};")
        lines.append(f"static const u8 s_switch_nc[LEVEL_SWITCH_COUNT] = {{ {fmt(switch_nc)} }};")
        lines.append(f"static const u8 s_switch_changes[{len(switch_tiles)}] = {{ {fmt(switch_tiles)} }};")
    lines.append("")

    lines.append("")

    # Popups emergents 12x5 px Mode 0 (6 bytes/fila * 2 [inv_mask, img] * 5 files = 60 bytes/popup)
    # Dibuixats amb font pixelada neta en blanc (pen 0) perquè 1UP, +50, -10, -20... siguin llegibles.
    sys.path.insert(0, os.path.join(HERE, "bbdata"))
    from sprites import load_sqv_frames  # noqa: E402
    from gen_extra_frames import encode_pair  # noqa: E402

    sqv_frames = load_sqv_frames(os.path.join(PROJ, "assets", "bbdata", "SPRITE.SQV"))

    popup_labels = {16: "-10", 17: "-20", 18: "-30", 19: "-40", 20: "-50", 21: "+50", 22: "1UP"}
    glyphs_3x5 = {
        "-": ["...", "...", "###", "...", "..."],
        "+": ["...", ".#.", "###", ".#.", "..."],
        "0": ["###", "#.#", "#.#", "#.#", "###"],
        "1": [".#.", "##.", ".#.", ".#.", "###"],
        "2": ["###", "..#", "###", "#..", "###"],
        "3": ["###", "..#", "###", "..#", "###"],
        "4": ["#.#", "#.#", "###", "..#", "..#"],
        "5": ["###", "#..", "###", "..#", "###"],
        "U": ["#.#", "#.#", "#.#", "#.#", "###"],
        "P": ["###", "#.#", "###", "#..", "#.."],
    }
    has_water = any(trig_bin[x * 10] in (11, 12, 13, 14, 15) for x in (set(map_bin) | set(rooms_bin)))
    popup_storage = (len(used_popups) + 1) if has_water else max(1, len(used_popups))
    lines.append(f"#define LEVEL_POPUP_COUNT {len(used_popups)}")
    lines.append(f"#define LEVEL_POPUP_STORAGE {popup_storage}")
    lines.append("static const u8 s_popup_sprites[LEVEL_POPUP_STORAGE][60] = {")
    for idx_p, pop_gt in enumerate(used_popups):
        label = popup_labels[pop_gt]
        raw = []
        for y in range(5):
            m0_pens = [None] * 12
            for ci, ch in enumerate(label):
                pat = glyphs_3x5[ch][y]
                x0 = ci * 4
                for gx in range(3):
                    if pat[gx] == "#":
                        m0_pens[x0 + gx] = 0
            for xb in range(6):
                inv_mask, img = encode_pair(m0_pens[xb * 2], m0_pens[xb * 2 + 1])
                raw.append(inv_mask)
                raw.append(img)
        hex_str = ", ".join(f"0x{b:02X}" for b in raw)
        lines.append(f"    {{ {hex_str} }}, // {idx_p}: grab_type {pop_gt} ({label})")
    if has_water:
        pal = LEVEL_PALETTES[level_idx]
        bubble_pen = {
            ".": None,
            "W": pal.index(0x4B),
            "C": pal.index(0x5B) if 0x5B in pal else pal.index(0x5F),
        }
        bubble_pat = [
            "CC..........",
            "CW..........",
            "CC..CC......",
            "....CW......",
            "....CC......",
        ]
        raw = []
        for y in range(5):
            m0_pens = [bubble_pen[ch] for ch in bubble_pat[y]]
            for xb in range(6):
                inv_mask, img = encode_pair(m0_pens[xb * 2], m0_pens[xb * 2 + 1])
                raw.append(inv_mask)
                raw.append(img)
        hex_str = ", ".join(f"0x{b:02X}" for b in raw)
        lines.append(f"    {{ {hex_str} }}, // {len(used_popups)}: bubble")
    elif not used_popups:
        lines.append("    { " + ", ".join(["0"] * 60) + " },")
    lines.append("};")
    # Les files ja estan ordenades. L'ultim index es el final exclusiu.
    # L5 conserva el seu dibuixador de cel.les individuals i no usa la taula.
    if level_idx != 4:
        assert map_w == 128 and 0 < map_h <= 118
        assert len(spans) <= 255
        first = []
        cursor = 0
        for row in range(map_h + 1):
            while cursor < len(spans) and spans[cursor][0] < row:
                cursor += 1
            first.append(cursor)
        assert first[-1] == len(spans)
        lines.append("static const u8 s_anim_first[LEVEL_MAP_H + 1] = { %s };" %
                     ", ".join(map(str, first)))
    lines.append("#endif // LEVEL_PKG_DEFS_ONLY")
    lines.append("")
    lines.append("#endif")

    hdr_dir = out_dir if out_dir else os.path.join(PROJ, "src")
    os.makedirs(hdr_dir, exist_ok=True)
    out_path = os.path.join(hdr_dir, "level_pkg.h")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(
        f"Generat {out_path}: nivell {level_idx + 1} ({lname}), "
        f"{len(elev_x)} ascensors, {len(spans)} spans animats, {len(trig_entries)} triggers bonus/malus."
    )

    # ==========================================================================
    # Taula de RESTAURACIO en reinici per mort.
    # 1:1 DOS: al morir, game.c torna a cridar load_level_data() i el mapa es
    # re-llegeix del disc -> discos, cors, ulleres i interrogants reapareixen.
    # Aqui NO recarreguem res: guardem les posicions que es poden modificar i el
    # seu TILE INICIAL (el de MAP0.BIN). Els comptadors de tile son sempre els
    # mateixos en carregar, aixi que n'hi ha prou de tornar-los a escriure.
    #  - kind 11/12 (portes/checkpoints/bonus): el tile es consumeix.
    #  - types 5/8/9 (caixa/globus/paraigua): el tile s'esborra en agafar-los.
    # L'item secret NO s'hi posa: el seu estat persisteix (DOS).
    # Format: [n u16 LE] + n * (col, row, tile)
    # ==========================================================================
    def is_restorable(t):
        if tile_instr_c and t == tile_instr_c:
            return False
        if trig_c[t * 5 + 0] in (5, 8, 9):
            return True
        b6 = trig_c[t * 5 + 3]
        if b6 < 64:
            i = b6_lut[b6]
            if i != 0xFF and trig_entries[i][0] in (11, 12) and trig_entries[i][6] == 0:
                return True
        return False

    restore = []
    seen = set()
    for r in range(map_h):
        for c in range(map_w):
            t = map_c[(r << 7) + c]
            if is_restorable(t) and not (c == inst_col and r == inst_row):
                if (c, r) not in seen:
                    restore.append((c, r, t))
                    seen.add((c, r))
                if trig_c[t * 5 + 0] in (8, 9) and r > 0 and (c, r - 1) not in seen:
                    restore.append((c, r - 1, map_c[((r - 1) << 7) + c]))
                    seen.add((c, r - 1))
    blob = struct.pack("<H", len(restore))
    blob += b"".join(bytes((c, r, t)) for c, r, t in restore)
    restore_path = os.path.join(PROJ, "assets", "bbdata", "RESTORE%d.BIN" % level_idx)
    with open(restore_path, "wb") as f:
        f.write(blob)
    print("  RESTORE%d.BIN: %d posicions restaurables (%d bytes)"
          % (level_idx, len(restore), len(blob)))

    room_restore = []
    rseen = set()
    for off, t in enumerate(rooms_c):
        if is_restorable(t):
            if off not in rseen:
                room_restore.append((off, t))
                rseen.add(off)
            if trig_c[t * 5 + 0] in (8, 9) and off >= 20 and (off - 20) not in rseen:
                room_restore.append((off - 20, rooms_c[off - 20]))
                rseen.add(off - 20)
    rblob = struct.pack("<H", len(room_restore))
    rblob += b"".join(struct.pack("<HB", off, t) for off, t in room_restore)
    rrestore_path = os.path.join(PROJ, "assets", "bbdata", "ROOMRESTORE%d.BIN" % level_idx)
    with open(rrestore_path, "wb") as f:
        f.write(rblob)
    print("  ROOMRESTORE%d.BIN: %d posicions restaurables (%d bytes)"
          % (level_idx, len(room_restore), len(rblob)))

    # --- Bloc de PARAMETRES DEL NIVELL per al paquet -----------------------
    # Tot el que es del nivell (geometria del mapa, de les habitacions, tiles
    # dels items, posicio inicial, checkpoint, parametres de camera) va aqui,
    # al paquet, i el resident el llegeix en carregar: al Bloc 0 no hi ha de
    # quedar cap constant del nivell 1.
    prm = bytearray()
    prm += bytes((0xB0, 1))                  # magic, version
    room_count = len(rooms_bin) // 200
    if os.path.isfile(DOS_TABLES_JSON):
        room_pos = load_dos_tables()["room_pos"]
    else:
        txt_level = open(os.path.join(HERE, "blues_dos", "bb", "level.c"),
                         encoding="latin1").read()
        mpos = re.search(r"uint8_t\s+pos\[\]\s*=\s*\{([^}]*)\}", txt_level)
        room_pos = [int(x.strip(), 0) for x in mpos.group(1).split(",") if x.strip()]
    r0 = room_pos[level_idx] if level_idx < len(room_pos) else 0
    room_total_cols = 20 * room_count
    if room_count == 0:
        r0 = 255
        room_floor_row = 255
        room_cam_row = 0
    else:
        room_floor_row = r0 + 9
        room_cam_row = r0 * 2
    prm += bytes((room_count, 20, 10))        # habitacions, columnes, files
    prm += bytes((r0, room_floor_row, room_total_cols, room_cam_row))
    prm += bytes((tile_vinyl_c, tile_instr_c, tile_empty_c))  # vinil, instrument, buit (compactes)
    prm += bytes(((len(press_x) if level_idx == 1 else len(elev_x)), level_idx)) # nombre d'ascensors / premses, id del nivell
    # Offsets de fila dins el mapa de les habitacions (el resident no ha de
    # multiplicar: multiplicar 16 bits costa codi).
    prm += b"".join(struct.pack("<H", r * room_total_cols) for r in range(10))
    prm += struct.pack("<hhhhhhhh", start_px, start_py, cam0_x4, cam0_row,
                       chk_px, chk_py, chk_cam_x4, chk_cam_row)
    prm += struct.pack("<H", max(0, (map_h * 2) - 20))   # fila maxima de camera
    # --- v2: geometries i OFFSETS dels blocs (Fase 3, PLA_NIVELLS_UNIVERSAL) --
    # El build els reescriu si cal (build.py); aqui van els valors actuals perque
    # el fitxer sigui autosuficient.
    doors_path = os.path.join(PROJ, "assets", "bbdata", "DOORS%d.BIN" % level_idx)
    door_count = (len(open(doors_path, "rb").read()) // 4) if os.path.exists(doors_path) else 0
    prm += bytes((map_w & 0xFF, map_h & 0xFF, map_h & 0xFF, door_count))
    prm += struct.pack("<HHH", 0x6400, 0x6800, 0x6860)  # rooms (C5), doors/restore (C1)
    # Valors derivats perque el resident NO faci matematiques de 16 bits:
    prm += struct.pack("<HHH", map_w * 8, map_w * 2, max(0, map_w * 2 - 20))
    # NOTA: SDCC empaqueta LevelParams sense alineacio: room_row_last=68,
    # trig_off=69, code_exc_off=71, hud_off=73, gameover_off=75,
    # mover_half_width=77 (sizeof=78).
    # El blob ha de coincidir-hi. Els camps d'adreces C1 els reescriu build.py
    # segons el layout variable de cada nivell; aqui van valors de llegat.
    prm += bytes(((room_floor_row & 0xFF),))            # room_row_last
    prm += struct.pack("<H", 0x67E8)                   # trig_off (el build el reescriu)
    prm += struct.pack("<H", 0x6950)                   # code_exc_off (el build el reescriu)
    prm += struct.pack("<HH", 0x6000, 0x5AB0)           # hud_off, gameover_off
    # Geometria del suport actiu. El resident no ha de saber que L5 usa
    # bastides i la resta d'escenaris fan servir la finestra d'ascensor.
    prm += bytes((12 if level_idx == 4 else 9,))
    prm += bytes(LEVEL_PALETTES[level_idx])
    assert len(prm) == 94, len(prm)
    parm_path = os.path.join(PROJ, "assets", "bbdata", "LEVELPARM%d.BIN" % level_idx)
    with open(parm_path, "wb") as f:
        f.write(bytes(prm))
    print("  LEVELPARM%d.BIN: %d bytes (parametres del nivell per al paquet)"
          % (level_idx, len(prm)))

    build_hud_pkg(level_idx, sqv_frames, hdr_dir)


def encode_m0_byte(p0, p1):
    b0 = ((p0 & 1) << 7) | (((p0 >> 1) & 1) << 3) | (((p0 >> 2) & 1) << 5) | (((p0 >> 3) & 1) << 1)
    b1 = ((p1 & 1) << 6) | (((p1 >> 1) & 1) << 2) | (((p1 >> 2) & 1) << 4) | (((p1 >> 3) & 1) << 0)
    return b0 | b1


def grid_to_strip24(grid12x4):
    """Converteix una columna de 12 files x 4 píxels Mode 0 en 24 bytes:
    bytes 0..11 = sy=20 (ra=2..7), bytes 12..23 = sy=21 (ra=0..5)."""
    out = []
    for y in range(12):
        r = grid12x4[y]
        out.append(encode_m0_byte(r[0], r[1]))
        out.append(encode_m0_byte(r[2], r[3]))
    return out


def build_hud_pkg(level_idx, sqv_frames, out_dir=None):
    pal = LEVEL_PALETTES[level_idx]
    p_white = pal.index(0x4B)
    p_pink  = pal.index(0x47)
    p_blue  = pal.index(0x44)
    p_black = pal.index(0x54)
    p_gray  = pal.index(0x40)
    p_lblue = pal.index(0x5F)
    p_bred  = pal.index(0x4C)
    p_dred  = pal.index(0x5C)

    bar_pen = {11: p_black, 4: p_blue, 3: p_gray, 8: p_lblue, 15: p_white, 5: p_pink}
    inst_uncol_pen = {11: p_black, 4: p_blue, 3: p_gray, 8: p_lblue, 15: p_white}
    inst_col_pen = {11: p_black, 4: p_blue, 3: p_gray, 8: p_lblue, 7: p_bred, 5: p_pink, 15: p_white, 2: p_pink}

    _, _, px124 = sqv_frames[124]
    bar_rows = [bar_pen.get(px124[y][10], p_black) for y in range(12)]

    # 0: bar, 1: cap_l, 2: cap_r
    strip_bar = [[bar_rows[y]] * 4 for y in range(12)]
    strip_cap_l = [[bar_pen.get(px124[y][xm * 2], p_black) for xm in range(4)] for y in range(12)]
    strip_cap_r = [[bar_pen.get(px124[y][312 + xm * 2], p_black) for xm in range(4)] for y in range(12)]

    # 3, 4: Jake icon i 39, 40: Elwood icon (8x12 Mode 0 coherents amb jake.png / elwood.png)
    icon_pen = {
        "#": p_black,
        "B": p_blue,
        "P": p_pink,
        "W": p_white,
    }
    jake_ascii = [
        "..B###..",
        ".###B#..",
        ".##BB##.",
        ".######.",
        ".###PPP.",
        "##B####.",
        "###PP##.",
        ".##PPPP.",
        ".#P#PPP.",
        ".#P#PPW.",
        ".###PPP.",
        ".B####..",
    ]
    elwood_ascii = [
        "...##...",
        "..BB#B..",
        ".B#BB#..",
        ".###BB..",
        "#####BB.",
        ".##B##B#",
        ".##BPP..",
        ".#P#PPP.",
        ".#PBPP..",
        "..PPPW..",
        "...PPP..",
        "..#WP#..",
    ]
    jake_grid = [
        [bar_rows[y] if ch == "." else icon_pen[ch] for ch in jake_ascii[y]]
        for y in range(12)
    ]
    elwood_grid = [
        [bar_rows[y] if ch == "." else icon_pen[ch] for ch in elwood_ascii[y]]
        for y in range(12)
    ]

    # 5 slots col.leccionables (un per nivell): gris DOS #135+i, color DOS #140+i.
    # Cada icona 8x12 -> 2 tires de 4x12. Indices: slot i -> gris 19+4i,20+4i;
    # color 21+4i,22+4i.
    inst_grids = []
    for slot in range(5):
        _, _, px_ioff = sqv_frames[135 + slot]
        _, _, px_ion = sqv_frames[140 + slot]
        ioff_grid, ion_grid = [], []
        for y in range(12):
            r_off, r_on = [], []
            for xm in range(8):
                p0, p1 = px_ioff[y][xm * 2], px_ioff[y][xm * 2 + 1]
                val = p0 if p0 != 11 else p1
                r_off.append(inst_uncol_pen.get(val, p_black))

                p0, p1 = px_ion[y][xm * 2], px_ion[y][xm * 2 + 1]
                val = p0 if p0 != 11 else p1
                r_on.append(inst_col_pen.get(val, p_black))
            ioff_grid.append(r_off)
            ion_grid.append(r_on)
        inst_grids.append((ioff_grid, ion_grid))

    # 5, 6: Vinyl icon (8x12 -> 2 strips), basat en el tile de disc del nivell (rodó)
    vinyl_map = {
        "B": p_black,
        "4": p_blue,
        "G": p_gray,
        "L": p_lblue,
        "W": p_white,
    }
    vinyl_ascii = [
        "........",
        "..BBBB..",
        ".B4GBBB.",
        ".BB4BBB.",
        "BBGLLBBB",
        "B4BWWBBB",
        "BBBWWBBB",
        "BBBLLGBB",
        ".BBB4BB.",
        ".BBBB4B.",
        "..BBBB..",
        "........",
    ]
    vinyl_grid = [
        [bar_rows[y] if ch == "." else vinyl_map[ch] for ch in vinyl_ascii[y]]
        for y in range(12)
    ]

    # 7, 8: Heart icon (#120, 8x12 -> 2 strips)
    _, _, px120 = sqv_frames[120]
    heart_grid = []
    for y in range(12):
        row = []
        for xm in range(8):
            p0, p1 = px120[y][xm * 2], px120[y][xm * 2 + 1]
            if y in (3, 4) and xm == 2:
                pen = p_white
            elif 15 in (p0, p1) and 1 < y < 9 and 0 < xm < 6:
                pen = p_bred
            elif 5 in (p0, p1):
                pen = p_pink
            elif 7 in (p0, p1):
                pen = p_dred
            elif 11 in (p0, p1):
                pen = p_black
            else:
                pen = bar_rows[y]
            row.append(pen)
        heart_grid.append(row)

    # 9..18: Digits 0..9 (4x12 cada un): blanc nítid 3x7 sobre caixa negra sense ombra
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
                    pen = bar_rows[y]
                else:
                    gy = y - 2
                    if 0 <= gy < 7 and xm < 3 and g[gy][xm] == "1":
                        pen = p_white
                    else:
                        pen = p_black
                row.append(pen)
            d_grid.append(row)
        digit_strips.append(grid_to_strip24(d_grid))

    strips = [
        ("bar", grid_to_strip24(strip_bar)),
        ("cap_l", grid_to_strip24(strip_cap_l)),
        ("cap_r", grid_to_strip24(strip_cap_r)),
        ("jake_0", grid_to_strip24([r[:4] for r in jake_grid])),
        ("jake_1", grid_to_strip24([r[4:] for r in jake_grid])),
        ("vinyl_0", grid_to_strip24([r[:4] for r in vinyl_grid])),
        ("vinyl_1", grid_to_strip24([r[4:] for r in vinyl_grid])),
        ("heart_0", grid_to_strip24([r[:4] for r in heart_grid])),
        ("heart_1", grid_to_strip24([r[4:] for r in heart_grid])),
    ]
    for d in range(10):
        strips.append((f"digit_{d}", digit_strips[d]))
    # 19..38: slots col.leccionables (gris parell, color imparell per slot).
    for slot in range(5):
        ioff_grid, ion_grid = inst_grids[slot]
        strips.append((f"inst{slot}_off_0", grid_to_strip24([r[:4] for r in ioff_grid])))
        strips.append((f"inst{slot}_off_1", grid_to_strip24([r[4:] for r in ioff_grid])))
        strips.append((f"inst{slot}_on_0", grid_to_strip24([r[:4] for r in ion_grid])))
        strips.append((f"inst{slot}_on_1", grid_to_strip24([r[4:] for r in ion_grid])))
    # 39..40: Elwood icon (8x12 -> 2 strips of 4x12)
    strips.append(("elwood_0", grid_to_strip24([r[:4] for r in elwood_grid])))
    strips.append(("elwood_1", grid_to_strip24([r[4:] for r in elwood_grid])))

    h_lines = [
        "#ifndef HUD_PKG_H",
        "#define HUD_PKG_H",
        "",
        "// Generat automàticament per tools/pack_level.py. NO EDITAR MANUALMENT.",
        "// NON-static a proposit: viu al banc C2 (src/hud_strips.c) via EQU;",
        "// render.c hi accedeix amb bank_set(0xC2) (dieta Bloc 0, 10/26).",
        "// 41 tires de columna CRTC (4x12 px Mode 0 = 24 bytes cadascuna):",
        "//   0: barra, 1..2: extrems, 3..4: Jake, 5..6: vinil, 7..8: cor,",
        "//   9..18: dígits 0..9, 19..38: slots col.leccionables (slot i:",
        "//   gris 19+4i,20+4i; color 21+4i,22+4i), 39..40: Elwood.",
        "const u8 s_hud_strips[41][24] = {",
    ]
    for idx, (label, data) in enumerate(strips):
        hex_s = ", ".join(f"0x{b:02X}" for b in data)
        h_lines.append(f"    {{ {hex_s} }}, // {idx:2d}: {label}")
    h_lines.append("};")
    h_lines.append("")
    h_lines.append("#endif")

    hud_dir = out_dir if out_dir else os.path.join(PROJ, "src")
    os.makedirs(hud_dir, exist_ok=True)
    hud_path = os.path.join(hud_dir, "hud_pkg.h")
    with open(hud_path, "w", encoding="utf-8") as f:
        f.write("\n".join(h_lines) + "\n")
    print(f"Generat {hud_path}: 41 tires Mode 0 (984 B) per al HUD del nivell {level_idx + 1}.")


if __name__ == "__main__":
    lvl = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    out_dir = None
    if "--outdir" in sys.argv:
        out_dir = sys.argv[sys.argv.index("--outdir") + 1]
    build_level_pkg(lvl, out_dir)

