#!/usr/bin/env python3
"""
build_plus.py - Empaquetador natiu 64K ROM-first (GX4000 / CPC 464+ / CPC 6128+).

Genera tots els artefactes intermedis sota obj/plus/ (sense tocar bluesb.dsk ni
obj/) i escriu el cartutx RIFF 'AMS!' final a bluesb_plus.cpr (32 slots x 16 KiB).
"""
import os
import re
import sys
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import akg_rasm2sdas  # noqa: E402
import build  # noqa: E402
from ihx2bin import convert_ihx  # noqa: E402
from zx0pkg.zx0 import zx0_compress  # noqa: E402

SLOT_SIZE = 16384
ROM_SLOTS = 32
ROM_SIZE = ROM_SLOTS * SLOT_SIZE  # 524288 B (512 KiB)

# Mapa fix de slots ROM (.CPR)
ROM_SLOT_BOOT = 0
ROM_SLOT_FRONT = 1
ROM_SLOT_FSPLASH = 2
ROM_SLOT_FMAP = 3
ROM_SLOT_PLAYERS = 4
ROM_SLOT_MUS0 = 5
ROM_SLOT_MUS1 = 6
ROM_SLOT_TILES_BASE = 7    # 7..12
ROM_SLOT_ENEMI_BASE = 13   # 13..18
ROM_SLOT_BANK5_BASE = 19   # 19..24
ROM_SLOT_SFX = 29          # Slot 29: SFX_P.BIN (taula + llistes DMA ASIC)

# Adreces fixes en Upper ROM (0xC000..0xFFFF)
ADDR_GAME_IN_SLOT0 = 0x0400  # 0xC400 via Upper ROM slot 0

FRONT_CODE_LOC = 0xC000
FRONT_DATA_LOC = 0x7D80
FRONT_DANCE_LOC = 0xCA00
FRONT_STICK_LOC = 0xF000

FSPLASH_ADDR = 0xC000
FSELECT_ADDR = 0xD200
FMAP_ADDR = 0xC000

JAKE_ROM_ADDR = 0xC000
ELWOOD_ROM_ADDR = 0xDC00
EXTRA_ROM_ADDR = 0xF800

MUS_PLAYER_LOC = 0xC000
MUS_PLAYER_RAM_BUF = 0x7E80
HUD_CODE_LOC = 0xD400
HUD_DATA_LOC = 0x7500
HUD_STRIPS_ADDR = 0xD800
SONG_INTRO_ADDR = 0xDC00
SONG_MAIN_ADDR = 0xE820
SONG_THEME1_ADDR = 0xEE80
SONG_THEME2_ADDR = 0xDC00

ENEMY_CODE_LOC = 0xC000
ENEMY_DATA_LOC = 0x7580
ENEMY_FRAMES_ADDR = 0xE000
ENEMY_SPAWN_ADDR = 0xF000
LEVELCODE_LOC = 0xF100
LEVELCODE_DATA_LOC = 0x7780
MACHINERY_ADDR = 0xF680
GAMEOVER_ROM_ADDR = 0xFA00

BANK5_CODE_LOC = 0xC000
BANK5_DATA_LOC = 0x7480
LV_PARM_ADDR = 0xE000
LV_BGPAL_ADDR = 0xE0A0
LV_SPRPAL_ADDR = 0xE0C0
LV_RTZX_PTR_ADDR = 0xE0E0
LV_DOORS_ADDR = 0xE100
LV_RESTORE_ADDR = 0xE180
LV_ROOMREST_ADDR = 0xE540
LV_MAPZX_ADDR = 0xE600

PLUS_OBJ = os.path.join(PROJ, "obj", "plus")
CFLAGS_ENEMY_PLUS = ["-mz80", "--opt-code-speed", "--max-allocs-per-node", "40000", "--disable-warning", "110"]
CFLAGS_BANK5_PLUS = ["-mz80", "--opt-code-speed", "--max-allocs-per-node", "40000", "--disable-warning", "110"]
PLUS_ASSETS = os.path.join(PROJ, "assets", "plus")
BBDATA = os.path.join(PROJ, "assets", "bbdata")

GAME_ASM = [
    "engine/cpc_hardware_plus.s",
    "engine/zx0_decompress.s",
    "engine/video_plus.s",
    "engine/isr_plus.s",
    "engine/sprite_plus.s",
    "engine/plus_asic.s",
    "engine/moving_blit_plus.s",
    "engine/tile_blit_plus.s",
    "engine/mus_plus.s",
]
GAME_C = [
    "src/render.c",
    "src/moving.c",
    "src/main.c",
]


def ensure_plus_assets():
    need = [
        "SPLASH_P.BIN", "SPLASH_P.PAL12",
        "SELECT_P.BIN", "SELECT_P.PAL12", "DANCE20_P.BIN",
        "MAP_P.BIN", "MAP_P.PAL12", "MAPSTICK_P.BIN",
        "JAKE_P.BIN", "ELWOOD_P.BIN", "EXTRA_P.BIN",
        "HUD_P.BIN", "HUD_P.PAL12",
        "ELEV_P.BIN", "PRESS_P.BIN", "SCAFFOLD_P.BIN", "LIFT6_P.BIN",
    ]
    for l in range(6):
        need += [
            f"TILESETP{l}.BIN", f"LEVEL_BG_{l}.PAL12", f"LEVEL_SPR_{l}.PAL12",
            f"ENEMIP{l+1}.BIN", f"GAMEOVER_P{l}.BIN",
        ]
    if any(not os.path.exists(os.path.join(PLUS_ASSETS, n)) for n in need):
        print("[PLUS] Generant assets/plus/* amb gen_plus_assets.py...")
        import gen_plus_assets
        gen_plus_assets.main()
    sfx_p = os.path.join(PLUS_ASSETS, "SFX_P.BIN")
    sfx_gen = os.path.join(HERE, "gen_plus_sfx.py")
    if not os.path.exists(sfx_p) or os.path.getmtime(sfx_gen) > os.path.getmtime(sfx_p):
        import gen_plus_sfx
        gen_plus_sfx.main()


def write_if_changed(path, text):
    old = open(path, "r", encoding="latin1").read() if os.path.exists(path) else None
    if old != text:
        open(path, "w", encoding="latin1").write(text)
        return True
    return False


def assemble_rel(src_rel_path, out_name, force=False):
    src = os.path.join(PROJ, src_rel_path)
    rel = os.path.join(PLUS_OBJ, out_name)
    if force or build.is_stale(rel, [src]):
        build.run([build.SDASZ80, "-plosgff", rel, src])
        build.mark_fresh(rel, [src])
    return rel


def zx0_cached(raw_bytes, cache_path, deps, quick=True):
    if build.is_stale(cache_path, deps):
        z, _ = zx0_compress(bytes(raw_bytes), classic=True, quick=quick)
        open(cache_path, "wb").write(bytes(z))
        build.mark_fresh(cache_path, deps)
    return open(cache_path, "rb").read()


def gen_hud_pal_header():
    raw = open(os.path.join(PLUS_ASSETS, "HUD_P.PAL12"), "rb").read()
    assert len(raw) == 32, len(raw)
    lines = ["#ifndef PLUS_HUD_PAL_H", "#define PLUS_HUD_PAL_H",
             "static const u8 s_plus_hud_pal12[32] = {"]
    for i in range(0, 32, 8):
        lines.append("    " + ", ".join("0x%02X" % b for b in raw[i:i + 8]) + ",")
    lines += ["};", "#endif"]
    write_if_changed(os.path.join(PLUS_OBJ, "plus_hud_pal.h"), "\n".join(lines) + "\n")


def gen_plus_rom_addrs_header():
    lines = [
        "#ifndef PLUS_ROM_ADDRS_H",
        "#define PLUS_ROM_ADDRS_H",
        "#define PLUS_FSPLASH_ADDR     0x%04Xu" % FSPLASH_ADDR,
        "#define PLUS_FSELECT_ADDR     0x%04Xu" % FSELECT_ADDR,
        "#define PLUS_FMAP_ADDR        0x%04Xu" % FMAP_ADDR,
        "#define PLUS_SONG_INTRO_ADDR  0x%04Xu" % SONG_INTRO_ADDR,
        "#define PLUS_SONG_MAIN_ADDR   0x%04Xu" % SONG_MAIN_ADDR,
        "#define PLUS_SONG_THEME1_ADDR 0x%04Xu" % SONG_THEME1_ADDR,
        "#define PLUS_SONG_THEME2_ADDR 0x%04Xu" % SONG_THEME2_ADDR,
    ]
    for tag, fn in (("fsplash", "SPLASH_P.PAL12"), ("fselect", "SELECT_P.PAL12"), ("fmap", "MAP_P.PAL12")):
        pal = open(os.path.join(PLUS_ASSETS, fn), "rb").read()
        assert len(pal) == 32
        lines.append("static const u8 g_pal_%s[32] = {%s};" % (
            tag, ",".join("0x%02X" % b for b in pal)))
    lines.append("#endif")
    write_if_changed(os.path.join(PLUS_OBJ, "plus_rom_addrs.h"), "\n".join(lines) + "\n")


def gen_plus_crt_addrs(map_path):
    if not os.path.exists(map_path):
        return ("#ifndef PLUS_CRT_ADDRS_H\n#define PLUS_CRT_ADDRS_H\n"
                "#define CRT_DATA_START 0x3800\n#define CRT_DATA_LEN 0x0500\n"
                "#define CRT_IDATA_SRC 0x3800\n#define CRT_IDATA_DST 0x3800\n"
                "#define CRT_IDATA_LEN 0\n#endif\n")
    s_data, l_data = build.map_area(map_path, "DATA")
    s_init, l_init = build.map_area(map_path, "INITIALIZER")
    s_idst, _ = build.map_area(map_path, "INITIALIZED")
    return ("#ifndef PLUS_CRT_ADDRS_H\n#define PLUS_CRT_ADDRS_H\n"
            "#define CRT_DATA_START 0x%04X\n#define CRT_DATA_LEN %d\n"
            "#define CRT_IDATA_SRC 0x%04X\n#define CRT_IDATA_DST 0x%04X\n"
            "#define CRT_IDATA_LEN %d\n#endif\n" % (
                s_data or 0x3800, l_data or 0, s_init or 0x3800, s_idst or 0x3800, l_init or 0))


def link_rom_bin(rel_path, tag, code_loc, out_bin, extra_labels=()):
    ihx = os.path.join(PLUS_OBJ, tag + ".ihx")
    mp = os.path.join(PLUS_OBJ, tag + ".map")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % code_loc, rel_path, "-o", ihx,
    ])
    cs, cl = build.map_area(mp, "CODE")
    assert cs == code_loc and cl is not None
    convert_ihx(ihx, out_bin, start_addr=code_loc, max_length=cl)
    labels = {}
    if extra_labels:
        lst = os.path.splitext(rel_path)[0] + ".lst"
        want = set(extra_labels)
        for line in open(lst, "r", encoding="latin1"):
            m = re.match(r"^\s*([0-9A-Fa-f]{4,8})\s+\d+\s+(\w+):\s*$", line)
            if m and m.group(2) in want:
                labels[m.group(2)] = code_loc + int(m.group(1), 16)
        if len(labels) < len(want):
            syms = build.map_symbols(mp)
            for k in want:
                if k not in labels and k in syms:
                    labels[k] = syms[k]
    return cl, labels


def build_music_rom(force=False):
    conv = os.path.join(PROJ, "tools", "akg_rasm2sdas.py")
    psrc_orig = os.path.join(PROJ, build.MUS_PLAYER_SRC)
    ps_gen = os.path.join(PLUS_OBJ, "player_akg_rom.s")
    prel = os.path.join(PLUS_OBJ, "player_akg_rom.rel")
    pbin = os.path.join(PLUS_OBJ, "player_akg_rom.bin")

    if force or build.is_stale(ps_gen, [psrc_orig, conv]):
        raw_txt = open(psrc_orig, "rb").read().decode("latin1")
        # Patch Channel C SFX arbitration (0x7FF0 = frames left, 0x7FF1 = Ch C mixer bits)
        # strictly for player_akg_rom (Classic DSK PlayerAkg.asm untouched).
        r45_old = (
            "        ;Register 4 and 5.\r\n"
            "        IFNDEF PLY_AKG_Rom\r\n"
            "dknr3 (void):\r\n"
            "PLY_AKG_PSGReg45_Instr: ld hl,0\r\n"
            "        ELSE\r\n"
            "        ld hl,(PLY_AKG_PSGReg45_Instr)\r\n"
            "        ENDIF\r\n"
            "        inc c\r\n"
            "        out (c),c                       ;#f400 + register.\r\n"
            "        exx\r\n"
            "                out (c),0               ;#f600.\r\n"
            "        exx\r\n"
            "        out (c),l                       ;#f400 + value.\r\n"
            "        exx\r\n"
            "                out (c),c               ;#f680.\r\n"
            "                out (c),e               ;#f6c0.\r\n"
            "        exx\r\n"
            "\r\n"
            "        inc c\r\n"
            "        out (c),c                       ;#f400 + register.\r\n"
            "        exx\r\n"
            "                out (c),0               ;#f600.\r\n"
            "        exx\r\n"
            "        out (c),h                       ;#f400 + value.\r\n"
            "        exx\r\n"
            "                out (c),c               ;#f680.\r\n"
            "                out (c),e               ;#f6c0.\r\n"
            "        exx"
        )
        # Normalize CRLF -> LF for reliable matching across platforms
        raw_txt = raw_txt.replace("\r\n", "\n")
        r45_old_lf = r45_old.replace("\r\n", "\n")
        assert r45_old_lf in raw_txt, "PlayerAkg R45 block not found"
        r45_new = (
            "        ;Register 4 and 5 (skip if DMA SFX active on Ch C).\n"
            "        push af\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        jr z,PLY_AKG_SendR45\n"
            "        pop af\n"
            "        inc c\n"
            "        inc c\n"
            "        jr PLY_AKG_AfterR45\n"
            "PLY_AKG_SendR45:\n"
            "        pop af\n"
            + r45_old_lf +
            "\nPLY_AKG_AfterR45:"
        )
        raw_txt = raw_txt.replace(r45_old_lf, r45_new, 1)

        r6_old = (
            "        ;Register 6.\n"
            "                        IFDEF PLY_AKG_Use_NoiseRegister         ;CONFIG SPECIFIC\n"
            "        IFNDEF PLY_AKG_Rom\n"
            "dknr3 (void):\n"
            "PLY_AKG_PSGReg6_8_Instr: ld hl,0          ;L is R6, H is R8. Faster to set a 16 bits register than 2 8-bit.\n"
            "PLY_AKG_PSGReg6 equ PLY_AKG_PSGReg6_8_Instr + 1\n"
            "PLY_AKG_PSGReg8 equ PLY_AKG_PSGReg6_8_Instr + 2\n"
            "        ELSE\n"
            "        ld hl,(PLY_AKG_PSGReg6_8_Instr)\n"
            "        ENDIF\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),l                       ;#f400 + value.\n"
            "        exx\n"
            "                out (c),c               ;#f680.\n"
            "                out (c),e               ;#f6c0.\n"
            "        exx"
        )
        assert r6_old in raw_txt, "PlayerAkg R6 block not found"
        r6_new = (
            "        ;Register 6 (skip if noise DMA SFX active on Ch C).\n"
            "                        IFDEF PLY_AKG_Use_NoiseRegister         ;CONFIG SPECIFIC\n"
            "        ld hl,(PLY_AKG_PSGReg6_8_Instr)\n"
            "        inc c\n"
            "        push af\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        jr z,PLY_AKG_SendR6\n"
            "        ld a,(#7FF1)\n"
            "        bit 5,a\n"
            "        jr z,PLY_AKG_SkipR6\n"
            "PLY_AKG_SendR6:\n"
            "        pop af\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),l                       ;#f400 + value.\n"
            "        exx\n"
            "                out (c),c               ;#f680.\n"
            "                out (c),e               ;#f6c0.\n"
            "        exx\n"
            "        jr PLY_AKG_AfterR6\n"
            "PLY_AKG_SkipR6:\n"
            "        pop af\n"
            "PLY_AKG_AfterR6:"
        )
        raw_txt = raw_txt.replace(r6_old, r6_new, 1)

        r7_old = (
            "        ;Register 7. The value is A.\n"
            "        inc c"
        )
        assert r7_old in raw_txt, "PlayerAkg R7 block not found"
        r7_new = (
            "        ;Register 7. The value is A (arbitrate Ch C bits during DMA SFX).\n"
            "        inc c\n"
            "        push hl\n"
            "        ld l,a\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        ld a,l\n"
            "        jr z,PLY_AKG_SendR7\n"
            "        and #DB\n"
            "        ld hl,#7FF1\n"
            "        or (hl)\n"
            "PLY_AKG_SendR7:\n"
            "        pop hl"
        )
        raw_txt = raw_txt.replace(r7_old, r7_new, 1)

        r10_old = (
            "        ;Register 10.\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),h                       ;#f400 + value.\n"
            "        exx\n"
            "                out (c),c               ;#f680.\n"
            "                out (c),e               ;#f6c0.\n"
            "        exx"
        )
        assert r10_old in raw_txt, "PlayerAkg R10 block not found"
        r10_new = (
            "        ;Register 10 (skip if DMA SFX active on Ch C).\n"
            "        inc c\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        jr nz,PLY_AKG_SkipR10\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),h                       ;#f400 + value.\n"
            "        exx\n"
            "                out (c),c               ;#f680.\n"
            "                out (c),e               ;#f6c0.\n"
            "        exx\n"
            "PLY_AKG_SkipR10:"
        )
        raw_txt = raw_txt.replace(r10_old, r10_new, 1)

        r8_old = (
            "        ;Register 8. The value is loaded above via HL.\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),h                       ;#f400 + value."
        )
        assert r8_old in raw_txt, "PlayerAkg R8 block not found"
        r8_new = (
            "        ;Register 8 (duck -3 steps when DMA SFX active on Ch C).\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        jr z,PLY_AKG_SendR8\n"
            "        ld a,h\n"
            "        bit 4,a\n"
            "        jr nz,PLY_AKG_SendR8\n"
            "        sub 3\n"
            "        jr nc,PLY_AKG_SetR8\n"
            "        xor a\n"
            "PLY_AKG_SetR8:\n"
            "        ld h,a\n"
            "PLY_AKG_SendR8:\n"
            "        out (c),h                       ;#f400 + value."
        )
        raw_txt = raw_txt.replace(r8_old, r8_new, 1)

        r9_old = (
            "        ;Register 9.\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        out (c),l                       ;#f400 + value."
        )
        assert r9_old in raw_txt, "PlayerAkg R9 block not found"
        r9_new = (
            "        ;Register 9 (duck -3 steps when DMA SFX active on Ch C).\n"
            "        inc c\n"
            "        out (c),c                       ;#f400 + register.\n"
            "        exx\n"
            "                out (c),0               ;#f600.\n"
            "        exx\n"
            "        ld a,(#7FF0)\n"
            "        or a\n"
            "        jr z,PLY_AKG_SendR9\n"
            "        ld a,l\n"
            "        bit 4,a\n"
            "        jr nz,PLY_AKG_SendR9\n"
            "        sub 3\n"
            "        jr nc,PLY_AKG_SetR9\n"
            "        xor a\n"
            "PLY_AKG_SetR9:\n"
            "        ld l,a\n"
            "PLY_AKG_SendR9:\n"
            "        out (c),l                       ;#f400 + value."
        )
        raw_txt = raw_txt.replace(r9_old, r9_new, 1)

        hdr = (
            "PLY_AKG_HARDWARE_CPC = 1\n"
            "PLY_AKG_Rom = 1\n"
            "PLY_AKG_ROM_Buffer = #%04X\n" % MUS_PLAYER_RAM_BUF
        )
        out_s, _, _ = akg_rasm2sdas.convert(hdr + raw_txt, module="player_akg_rom")
        open(ps_gen, "w", encoding="latin1").write(out_s)
        build.mark_fresh(ps_gen, [psrc_orig, conv])

    if force or build.is_stale(prel, [ps_gen]):
        build.run([build.SDASZ80, "-plosgff", prel, ps_gen])
        build.mark_fresh(prel, [ps_gen])

    psize, plabels = link_rom_bin(
        prel, "musplayer_rom", MUS_PLAYER_LOC, pbin,
        extra_labels=("PLY_AKG_Init", "PLY_AKG_Play", "PLY_AKG_Stop"),
    )
    assert MUS_PLAYER_LOC + psize <= HUD_CODE_LOC, (hex(MUS_PLAYER_LOC + psize), hex(HUD_CODE_LOC))
    for k in ("PLY_AKG_Init", "PLY_AKG_Play", "PLY_AKG_Stop"):
        assert k in plabels, (k, plabels)

    mus_ext_s = os.path.join(PLUS_OBJ, "plus_mus_ext.s")
    mus_ext_txt = (
        "    .module plus_mus_ext\n"
        "    .globl _akg_init\n_akg_init = 0x%04X\n"
        "    .globl _akg_play\n_akg_play = 0x%04X\n"
        "    .globl _akg_stop\n_akg_stop = 0x%04X\n"
        "    .globl _g_rom_song_intro_addr\n_g_rom_song_intro_addr = 0x%04X\n" % (
            plabels["PLY_AKG_Init"], plabels["PLY_AKG_Play"],
            plabels["PLY_AKG_Stop"], SONG_INTRO_ADDR,
        )
    )
    write_if_changed(mus_ext_s, mus_ext_txt)
    mus_ext_rel = os.path.join(PLUS_OBJ, "plus_mus_ext.rel")
    if force or build.is_stale(mus_ext_rel, [mus_ext_s]):
        build.run([build.SDASZ80, "-plosgff", mus_ext_rel, mus_ext_s])
        build.mark_fresh(mus_ext_rel, [mus_ext_s])

    song_specs = (
        ("intro", build.MUS_INTRO_SRC, SONG_INTRO_ADDR),
        ("main", build.MUS_MAIN_SRC, SONG_MAIN_ADDR),
        ("theme1", build.MUS_THEME1_SRC, SONG_THEME1_ADDR),
        ("theme2", build.MUS_THEME2_SRC, SONG_THEME2_ADDR),
    )
    songs = {}
    for tag, src_rel, addr in song_specs:
        src_p = os.path.join(PROJ, src_rel)
        s_s = os.path.join(PLUS_OBJ, f"song_plus_{tag}.s")
        s_rel = os.path.join(PLUS_OBJ, f"song_plus_{tag}.rel")
        s_bin = os.path.join(PLUS_OBJ, f"song_plus_{tag}.bin")
        if force or build.is_stale(s_s, [src_p, conv]):
            txt, _, _ = akg_rasm2sdas.convert(open(src_p, "rb").read().decode("latin1"), module="song_" + tag)
            open(s_s, "w", encoding="latin1").write(txt)
            build.mark_fresh(s_s, [src_p, conv])
        if force or build.is_stale(s_rel, [s_s]):
            build.run([build.SDASZ80, "-plosgff", s_rel, s_s])
            build.mark_fresh(s_rel, [s_s])
        slen, _ = link_rom_bin(s_rel, f"mussong_plus_{tag}", addr, s_bin)
        assert addr + slen <= 0x10000, (tag, hex(addr + slen))
        songs[tag] = open(s_bin, "rb").read()

    print("AKG ROM: player=%d B (0x%04X..0x%04X), songs=%s" % (
        psize, MUS_PLAYER_LOC, MUS_PLAYER_LOC + psize,
        {k: len(v) for k, v in songs.items()},
    ))
    return open(pbin, "rb").read(), songs, mus_ext_rel


def build_plus_bank_equ(resident_map):
    syms = build.map_symbols(resident_map)
    lines = [".module plus_bank_equ"]
    bank_local = (
        "moving_bank_", "_bc_update", "_bc_restore", "_bc_draw",
        "_bc_push", "_bc_find", "_bc_init", "_bc_conveyor",
        "_en2_", "_en_", "_s_hud_strips", "_s_enemies", "_s_bg_",
    )
    for name in sorted(syms):
        if name.startswith(("s__", "l__", "FRONT_")):
            continue
        if name.startswith(bank_local):
            continue
        lines.append(".globl %s\n%s = 0x%04X" % (name, name, syms[name]))
    lines.append(".area _CODE")
    p = os.path.join(PLUS_OBJ, "plus_bank_equ.s")
    equ_chg = write_if_changed(p, "\n".join(lines) + "\n")
    rel = os.path.join(PLUS_OBJ, "plus_bank_equ.rel")
    if equ_chg or not os.path.exists(rel):
        build.run([build.SDASZ80, "-plosgff", rel, p])
    return p, rel


def compile_and_link_game(mus_ext_rel, force=False):
    objs = []
    for s in GAME_ASM:
        b = os.path.splitext(os.path.basename(s))[0]
        objs.append(assemble_rel(s, b + ".rel", force=force))
    for c in GAME_C:
        src = os.path.join(PROJ, c)
        b = os.path.splitext(os.path.basename(c))[0]
        rel = os.path.join(PLUS_OBJ, b + "_plus.rel")
        deps = [
            src,
            os.path.join(PROJ, "engine", "plus_asic.h"),
            os.path.join(PROJ, "engine", "front.h"),
            os.path.join(PLUS_OBJ, "plus_rom_addrs.h"),
            os.path.join(PLUS_OBJ, "plus_crt_addrs.h"),
        ]
        if force or c == "src/main.c" or build.is_stale(rel, deps):
            build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                      build.INCLUDES + build.CFLAGS + ["-c", src, "-o", rel])
            build.mark_fresh(rel, deps)
        objs.append(rel)

    objs.append(mus_ext_rel)
    objs.append(os.path.join(PLUS_OBJ, "plus_hud_ext.rel"))

    ihx = os.path.join(PLUS_OBJ, "bluesb_plus.ihx")
    build.run([build.SDCC] + build.LINKARGS + objs + ["-o", ihx])
    mp = os.path.join(PLUS_OBJ, "bluesb_plus.map")
    build.report_and_assert_memory_budget(mp)
    mlen = build.image_length(mp, 0x0100)
    bp = os.path.join(PLUS_OBJ, "GAME_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=0x0100, max_length=mlen)
    assert ADDR_GAME_IN_SLOT0 + os.path.getsize(bp) <= SLOT_SIZE, os.path.getsize(bp)
    syms = build.map_symbols(mp)
    return open(bp, "rb").read(), syms, mp


def build_hud_bank_plus(equ_rel, force=False):
    hb_src = os.path.join(PROJ, "src", "hud_bank.c")
    hb_rel = os.path.join(PLUS_OBJ, "hud_bank_plus.rel")
    hdrs = [
        os.path.join(PROJ, "engine", "plus_asic.h"),
        os.path.join(PLUS_OBJ, "plus_hud_pal.h"),
        os.path.join(PROJ, "src", "moving.h"),
    ]
    if force or build.is_stale(hb_rel, [hb_src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                  build.INCLUDES + build.CFLAGS + ["-c", hb_src, "-o", hb_rel])
        build.mark_fresh(hb_rel, [hb_src] + hdrs)
    ihx = os.path.join(PLUS_OBJ, "hudbank_plus.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % HUD_CODE_LOC, "--data-loc", "0x%04X" % HUD_DATA_LOC,
        hb_rel, equ_rel, "-o", ihx,
    ])
    mp = os.path.join(PLUS_OBJ, "hudbank_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= HUD_STRIPS_ADDR, (hex(cs + cl), hex(HUD_STRIPS_ADDR))
    assert ds is not None and ds + dl <= 0x7580, (hex(ds + dl), "0x7580")
    bp = os.path.join(PLUS_OBJ, "hud_bank_plus.bin")
    convert_ihx(ihx, bp, start_addr=HUD_CODE_LOC, max_length=cl)
    hb_syms = {}
    for line in open(hb_rel, encoding="latin1"):
        m = re.match(r"S (\S+) Def([0-9A-Fa-f]+)", line.strip())
        if m:
            hb_syms[m.group(1)] = HUD_CODE_LOC + int(m.group(2), 16)
    need = {
        "_hud_init_o": "_hud_init_b", "_hud_render_o": "_hud_render_b",
        "_gameover_o": "_gameover_banner_b", "_acid_hurt_o": "_acid_hurt_b",
        "_game_pause_o": "_game_pause_b",
    }
    txt = "    .module plus_hud_ext\n" + "".join(
        "    .globl %s\n%s = 0x%04X\n" % (o, o, hb_syms[n]) for o, n in need.items()
    )
    ext_s = os.path.join(PLUS_OBJ, "plus_hud_ext.s")
    chg = write_if_changed(ext_s, txt)
    ext_rel = os.path.join(PLUS_OBJ, "plus_hud_ext.rel")
    if chg or not os.path.exists(ext_rel):
        build.run([build.SDASZ80, "-plosgff", ext_rel, ext_s])
    return open(bp, "rb").read(), chg


def build_plus_enemycode(equ_rel, force=False):
    et_rel = assemble_rel("engine/enemy_table_plus.s", "enemy_table_plus.rel", force=force)
    vdir = os.path.join(PROJ, "obj", "lvl0")
    src = os.path.join(PROJ, "src", "enemy.c")
    rel = os.path.join(PLUS_OBJ, "enemy_plus.rel")
    hdrs = [
        os.path.join(PROJ, "engine", "plus_asic.h"),
        os.path.join(vdir, "level_pkg.h"),
        os.path.join(vdir, "enemy_spawn.h"),
        os.path.join(PROJ, "src", "enemy.h"),
    ]
    if force or build.is_stale(rel, [src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + vdir] +
                  build.INCLUDES + CFLAGS_ENEMY_PLUS + ["-c", src, "-o", rel])
        build.mark_fresh(rel, [src] + hdrs)
    ihx = os.path.join(PLUS_OBJ, "enemybank_plus.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % ENEMY_CODE_LOC, "--data-loc", "0x%04X" % ENEMY_DATA_LOC,
        et_rel, rel, equ_rel, "-o", ihx,
    ])
    mp = os.path.join(PLUS_OBJ, "enemybank_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert ds is not None and ds + dl <= 0x7780, (hex(ds), hex(ds + dl), "0x7780")
    assert cs is not None and cs + cl <= ENEMY_FRAMES_ADDR, (hex(cs), hex(cs + cl), hex(ENEMY_FRAMES_ADDR))
    bp = os.path.join(PLUS_OBJ, "ENEMYCODE_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=ENEMY_CODE_LOC, max_length=cl)
    print("ENEMYCODE_PLUS: %d B codi (0x%04X..0x%04X), %d B dades (0x%04X..0x%04X)" % (
        cl, cs, cs + cl, dl, ds, ds + dl,
    ))
    return open(bp, "rb").read()


def build_plus_levelcode(lid, equ_rel, force=False):
    obj = os.path.join(PROJ, "obj")
    vdir = os.path.join(obj, "lvl%d" % lid)
    pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
    os.makedirs(pdir, exist_ok=True)
    b1_rel = os.path.join(obj, "bank1_table.rel")
    c_src = os.path.join(PROJ, "src", "level_code.c")
    c_rel = os.path.join(pdir, "level_code_plus.rel")
    if force or build.is_stale(c_rel, [c_src]):
        build.run([build.SDCC, "-DPLUS_BUILD", f"-DLEVEL_ID={lid}", "-I" + vdir] +
                  build.INCLUDES + CFLAGS_BANK5_PLUS + ["-c", c_src, "-o", c_rel])
        build.mark_fresh(c_rel, [c_src])
    ihx = os.path.join(pdir, "levelcode_plus.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % LEVELCODE_LOC, "--data-loc", "0x%04X" % LEVELCODE_DATA_LOC,
        b1_rel, c_rel, equ_rel, "-o", ihx,
    ])
    mp = os.path.join(pdir, "levelcode_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= MACHINERY_ADDR, (lid, hex(cs + cl), hex(MACHINERY_ADDR))
    assert ds is not None and ds + dl <= 0x7800, (lid, hex(ds + dl), "0x7800")
    bp = os.path.join(pdir, "LEVELCODE_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=LEVELCODE_LOC, max_length=cl)
    return open(bp, "rb").read()


def build_plus_bank5(lid, equ_rel, force=False):
    vdir = os.path.join(PROJ, "obj", "lvl%d" % lid)
    pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
    os.makedirs(pdir, exist_ok=True)
    tbl_rel = assemble_rel("engine/bank5_table_plus.s", "bank5_table_plus.rel", force=force)

    c_src = os.path.join(pdir, "moving_bank.c")
    hdr_dst = os.path.join(pdir, "level_pkg.h")
    src_orig = os.path.join(PROJ, "src", "moving_bank.c")
    hdr_src = os.path.join(PROJ, "src", "level_pkg.h") if lid == 0 else os.path.join(vdir, "level_pkg.h")
    for a, b in ((src_orig, c_src), (hdr_src, hdr_dst)):
        data = open(a, "rb").read()
        if not os.path.exists(b) or open(b, "rb").read() != data:
            open(b, "wb").write(data)

    c_rel = os.path.join(pdir, "moving_bank_plus.rel")
    hdrs = [hdr_dst, os.path.join(PROJ, "engine", "plus_asic.h"), os.path.join(PROJ, "src", "moving.h")]
    if force or build.is_stale(c_rel, [c_src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + pdir] +
                  build.INCLUDES + build.CFLAGS + ["-c", c_src, "-o", c_rel])
        build.mark_fresh(c_rel, [c_src] + hdrs)

    ihx = os.path.join(pdir, "bank5_plus.ihx")
    mp = os.path.join(pdir, "bank5_plus.map")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % BANK5_CODE_LOC, "--data-loc", "0x%04X" % BANK5_DATA_LOC,
        tbl_rel, c_rel, equ_rel, "-o", ihx,
    ])
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= LV_PARM_ADDR, (lid, hex(cs + cl), hex(LV_PARM_ADDR))
    assert ds is not None and ds + dl <= 0x7500, (lid, hex(ds + dl), "0x7500")
    syms = build.map_symbols(mp)
    assert syms.get("_bc_update") == BANK5_CODE_LOC, (lid, syms.get("_bc_update"))
    assert syms.get("_bc_respawn") == BANK5_CODE_LOC + 21, (lid, syms.get("_bc_respawn"))
    bp = os.path.join(pdir, "BANK5_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=BANK5_CODE_LOC, max_length=cl)
    return open(bp, "rb").read()


def build_front_plus(front_syms, force=False):
    obj = os.path.join(PROJ, "obj")
    need = (
        "_mus_play", "_mus_init", "_mus_stop",
        "_g_ticks", "_g_mus_hold", "_g_player_choice", "_g_map_level",
        "_plus_set_bg_pal", "_plus_set_pen12", "_plus_spr_hide_all",
        "_plus_set_split", "_plus_set_pri", "_plus_set_scroll",
        "_g_plus_hud_split", "_g_plus_pri_phase", "_plus_rom_zx0",
        "_g_rom_mus_slot", "_g_rom_song_addr",
    )
    lines = ["    .module plus_front_ext"]
    for k in need:
        if k not in front_syms:
            print("[FATAL] FRONT_PLUS: falta simbol %s a GAME_PLUS!" % k)
            sys.exit(1)
        lines.append("    .globl %s\n%s = 0x%04X" % (k, k, front_syms[k]))

    for k, v in (
        ("_fsplash_zx", 0x8000), ("_fsel_zx", 0x8000), ("_fmap_zx", 0x8000),
        ("_f_bg0", 0x4000), ("_f_bg1", 0x4200),
        ("_fselect_dance_base", FRONT_DANCE_LOC), ("_fmap_stick_base", FRONT_STICK_LOC),
    ):
        lines.append("    .globl %s\n%s = 0x%04X" % (k, k, v))
    ext_s = os.path.join(PLUS_OBJ, "plus_front_ext.s")
    chg = write_if_changed(ext_s, "\n".join(lines) + "\n")
    ext_rel = os.path.join(PLUS_OBJ, "plus_front_ext.rel")
    if chg or not os.path.exists(ext_rel):
        build.run([build.SDASZ80, "-plosgff", ext_rel, ext_s])

    f_src = os.path.join(PROJ, "engine", "front.c")
    f_rel = os.path.join(PLUS_OBJ, "front_plus.rel")
    hdrs = [
        os.path.join(PROJ, "engine", "plus_asic.h"),
        os.path.join(PROJ, "engine", "front.h"),
        os.path.join(PLUS_OBJ, "plus_rom_addrs.h"),
    ]
    if force or build.is_stale(f_rel, [f_src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                  build.INCLUDES + build.CFLAGS + ["-c", f_src, "-o", f_rel])
        build.mark_fresh(f_rel, [f_src] + hdrs)

    ftab = os.path.join(obj, "front_table.rel")
    ihx = os.path.join(PLUS_OBJ, "front_plus.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % FRONT_CODE_LOC, "--data-loc", "0x%04X" % FRONT_DATA_LOC,
        ftab, f_rel, ext_rel, "-o", ihx,
    ])
    mp = os.path.join(PLUS_OBJ, "front_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= FRONT_DANCE_LOC, (hex(cs + cl), hex(FRONT_DANCE_LOC))
    assert ds is not None and ds + dl <= MUS_PLAYER_RAM_BUF, (hex(ds + dl), hex(MUS_PLAYER_RAM_BUF))
    bp = os.path.join(PLUS_OBJ, "FRONT_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=FRONT_CODE_LOC, max_length=cl)
    print("FRONT_PLUS: %d B codi (0x%04X..0x%04X), %d B dades (0x%04X..0x%04X)" % (
        cl, cs, cs + cl, dl, ds, ds + dl,
    ))
    return open(bp, "rb").read()


def place_in_slot(slot_buf, rom_addr, payload, label):
    off = rom_addr - 0xC000
    assert off >= 0 and off + len(payload) <= SLOT_SIZE, (label, hex(rom_addr), len(payload))
    assert all(b == 0xFF for b in slot_buf[off:off + len(payload)]), (
        f"Overlap placing {label} @ 0x{rom_addr:04X} ({len(payload)} B)"
    )
    slot_buf[off:off + len(payload)] = payload


def build_cpr_slot0(game_raw, game_start, hold_addr):
    tramp_s = os.path.join(PROJ, "engine", "plus_tramp.s")
    boot_s = os.path.join(PROJ, "engine", "plus_boot.s")
    tramp_rel = os.path.join(PLUS_OBJ, "plus_tramp.rel")
    boot_rel = os.path.join(PLUS_OBJ, "plus_boot.rel")
    equ_rel = os.path.join(PLUS_OBJ, "plus_boot_equ.rel")

    def write_equ(tramp_len):
        txt = (
            "    .module plus_boot_equ\n"
            "    .globl PLUS_TRAMP_LEN\nPLUS_TRAMP_LEN = 0x%04X\n"
            "    .globl GAME_START\nGAME_START = 0x%04X\n"
            "    .globl MUS_HOLD_ADDR\nMUS_HOLD_ADDR = 0x%04X\n"
            "    .globl PLUS_GAME_SLOT\nPLUS_GAME_SLOT = 0x%04X\n"
            "    .globl PLUS_GAME_SRC\nPLUS_GAME_SRC = 0x%04X\n"
            "    .globl PLUS_GAME_LEN\nPLUS_GAME_LEN = 0x%04X\n" % (
                tramp_len, game_start, hold_addr, ROM_SLOT_BOOT,
                0xC000 + ADDR_GAME_IN_SLOT0, len(game_raw),
            )
        )
        ep = os.path.join(PLUS_OBJ, "plus_boot_equ.s")
        open(ep, "w").write(txt)
        build.run([build.SDASZ80, "-plosgff", equ_rel, ep])

    write_equ(0)
    build.run([build.SDASZ80, "-plosgff", tramp_rel, tramp_s])
    t_ihx = os.path.join(PLUS_OBJ, "plus_tramp.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0", "--code-loc", "0xB000",
               "--data-loc", "0xBFF0", tramp_rel, equ_rel, "-o", t_ihx])
    t_map = os.path.join(PLUS_OBJ, "plus_tramp.map")
    t_bin = os.path.join(PLUS_OBJ, "plus_tramp.bin")
    cs, cl = build.map_area(t_map, "CODE")
    convert_ihx(t_ihx, t_bin, start_addr=0xB000, max_length=(cs + cl) - 0xB000)
    tramp_raw = open(t_bin, "rb").read()
    assert 0x0100 + len(tramp_raw) <= ADDR_GAME_IN_SLOT0, len(tramp_raw)

    write_equ(len(tramp_raw))
    build.run([build.SDASZ80, "-plosgff", boot_rel, boot_s])
    b_ihx = os.path.join(PLUS_OBJ, "plus_boot.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0", "--code-loc", "0x0000",
               "--data-loc", "0xBFF8", boot_rel, equ_rel, "-o", b_ihx])
    b_map = os.path.join(PLUS_OBJ, "plus_boot.map")
    b_bin = os.path.join(PLUS_OBJ, "plus_boot.bin")
    cs2, cl2 = build.map_area(b_map, "CODE")
    convert_ihx(b_ihx, b_bin, start_addr=0x0000, max_length=cs2 + cl2)
    boot_raw = open(b_bin, "rb").read()
    assert len(boot_raw) <= 0x0100, len(boot_raw)

    slot0 = bytearray(b"\xFF" * SLOT_SIZE)
    slot0[0:len(boot_raw)] = boot_raw
    slot0[0x0100:0x0100 + len(tramp_raw)] = tramp_raw
    slot0[ADDR_GAME_IN_SLOT0:ADDR_GAME_IN_SLOT0 + len(game_raw)] = game_raw
    return bytes(slot0)


def write_cpr(slots, out_path):
    assert len(slots) == ROM_SLOTS
    chunks = bytearray(b"AMS!")
    for idx in range(ROM_SLOTS):
        s = slots[idx]
        assert len(s) == SLOT_SIZE
        cid = ("cb%02d" % idx).encode("ascii")
        chunks += cid + struct.pack("<I", SLOT_SIZE) + s
    with open(out_path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(chunks)) + chunks)



def expand_player_frames_exp(raw, flip):
    out = bytearray()
    assert len(raw) == 29 * 240
    for f in range(29):
        fr = raw[f * 240:(f + 1) * 240]
        for half_off, nrows in ((0, 16), (128, 14)):
            for r in range(16):
                row = fr[half_off + r * 8:half_off + r * 8 + 8] if r < nrows else bytes(8)
                if flip:
                    for b in reversed(row):
                        out.append(b & 0x0F)
                        out.append(b >> 4)
                else:
                    for b in row:
                        out.append(b >> 4)
                        out.append(b & 0x0F)
    assert len(out) == 29 * 512
    return bytes(out)

def build_all(force=False):
    os.makedirs(PLUS_OBJ, exist_ok=True)
    ensure_plus_assets()
    gen_hud_pal_header()
    gen_plus_rom_addrs_header()
    write_if_changed(os.path.join(PLUS_OBJ, "plus_crt_addrs.h"), gen_plus_crt_addrs(""))

    ext_s = os.path.join(PLUS_OBJ, "plus_hud_ext.s")
    if not os.path.exists(ext_s):
        open(ext_s, "w").write(
            "    .module plus_hud_ext\n" +
            "".join("    .globl %s\n%s = 0x%04X\n" % (x, x, HUD_CODE_LOC)
                    for x in ("_hud_init_o", "_hud_render_o", "_gameover_o",
                              "_acid_hurt_o", "_game_pause_o")))
    build.run([build.SDASZ80, "-plosgff", os.path.join(PLUS_OBJ, "plus_hud_ext.rel"), ext_s])

    akg_rom_bin, songs, mus_ext_rel = build_music_rom(force=force)

    # Pantalla FRONT ZX0 (sense cua: DANCE20 i MAPSTICK viuen a Slot 1)
    splash_zx = zx0_cached(open(os.path.join(PLUS_ASSETS, "SPLASH_P.BIN"), "rb").read(),
                           os.path.join(PLUS_OBJ, "FSPLASH_P.ZX0"),
                           [os.path.join(PLUS_ASSETS, "SPLASH_P.BIN")])
    select_zx = zx0_cached(open(os.path.join(PLUS_ASSETS, "SELECT_P.BIN"), "rb").read(),
                           os.path.join(PLUS_OBJ, "FSELECT_SCR_P.ZX0"),
                           [os.path.join(PLUS_ASSETS, "SELECT_P.BIN")])
    map_scr_zx = zx0_cached(open(os.path.join(PLUS_ASSETS, "MAP_P.BIN"), "rb").read(),
                            os.path.join(PLUS_OBJ, "FMAP_SCR_P.ZX0"),
                            [os.path.join(PLUS_ASSETS, "MAP_P.BIN")])
    assert FSPLASH_ADDR + len(splash_zx) <= FSELECT_ADDR
    assert FSELECT_ADDR + len(select_zx) <= 0x10000

    prev_syms = None
    game_raw = None
    final_syms = None
    equ_rel = None
    hud_bin = None

    for it in range(5):
        cf = (force and it == 0)
        game_raw, syms, mp = compile_and_link_game(mus_ext_rel, force=cf)
        crt_chg = write_if_changed(os.path.join(PLUS_OBJ, "plus_crt_addrs.h"), gen_plus_crt_addrs(mp))
        _, equ_rel = build_plus_bank_equ(mp)
        hud_bin, hud_chg = build_hud_bank_plus(equ_rel, force=cf)
        key_syms = {k: syms[k] for k in sorted(syms) if k.startswith(("_", "GAME"))}
        if not crt_chg and not hud_chg and prev_syms == key_syms:
            final_syms = syms
            print("[PLUS 64K] Convergit en %d iteracions!" % (it + 1))
            break
        prev_syms = key_syms
    else:
        print("[FATAL] No ha convergit build_plus en 5 iteracions!")
        sys.exit(1)

    front_bin = build_front_plus(final_syms, force=force)
    enemy_code = build_plus_enemycode(equ_rel, force=force)

    slots = [bytearray(b"\xFF" * SLOT_SIZE) for _ in range(ROM_SLOTS)]

    # Slot 0: boot + tramp + GAME_PLUS
    slots[ROM_SLOT_BOOT] = bytearray(build_cpr_slot0(game_raw, final_syms["_start"], final_syms["_g_mus_hold"]))

    # Slot 1: FRONT + DANCE20 + MAPSTICK
    place_in_slot(slots[ROM_SLOT_FRONT], FRONT_CODE_LOC, front_bin, "FRONT_PLUS")
    place_in_slot(slots[ROM_SLOT_FRONT], FRONT_DANCE_LOC,
                  open(os.path.join(PLUS_ASSETS, "DANCE20_P.BIN"), "rb").read(), "DANCE20_P")
    place_in_slot(slots[ROM_SLOT_FRONT], FRONT_STICK_LOC,
                  open(os.path.join(PLUS_ASSETS, "MAPSTICK_P.BIN"), "rb").read(), "MAPSTICK_P")

    # Slot 2 & 3: pantalles FRONT ZX0
    place_in_slot(slots[ROM_SLOT_FSPLASH], FSPLASH_ADDR, splash_zx, "FSPLASH_P")
    place_in_slot(slots[ROM_SLOT_FSPLASH], FSELECT_ADDR, select_zx, "FSELECT_SCR_P")
    place_in_slot(slots[ROM_SLOT_FMAP], FMAP_ADDR, map_scr_zx, "FMAP_SCR_P")

    # Slot 4: JAKE_P + ELWOOD_P + EXTRA_P
    place_in_slot(slots[ROM_SLOT_PLAYERS], JAKE_ROM_ADDR,
                  open(os.path.join(PLUS_ASSETS, "JAKE_P.BIN"), "rb").read(), "JAKE_P")
    place_in_slot(slots[ROM_SLOT_PLAYERS], ELWOOD_ROM_ADDR,
                  open(os.path.join(PLUS_ASSETS, "ELWOOD_P.BIN"), "rb").read(), "ELWOOD_P")
    place_in_slot(slots[ROM_SLOT_PLAYERS], EXTRA_ROM_ADDR,
                  open(os.path.join(PLUS_ASSETS, "EXTRA_P.BIN"), "rb").read(), "EXTRA_P")

    # Slot 29: SFX_P.BIN (taula + streams DMA ASIC)
    place_in_slot(slots[ROM_SLOT_SFX], 0xC000,
                  open(os.path.join(PLUS_ASSETS, "SFX_P.BIN"), "rb").read(), "SFX_P")

    # Slots 25..28: pre-expanded player frames (normal/flipped; direct ASIC copy)
    jake_raw = open(os.path.join(PLUS_ASSETS, "JAKE_P.BIN"), "rb").read()
    elwood_raw = open(os.path.join(PLUS_ASSETS, "ELWOOD_P.BIN"), "rb").read()
    for k, (raw, flip, nm) in enumerate((
        (jake_raw, 0, "JAKE_EXP_N"), (jake_raw, 1, "JAKE_EXP_F"),
        (elwood_raw, 0, "ELWOOD_EXP_N"), (elwood_raw, 1, "ELWOOD_EXP_F"),
    )):
        exp = expand_player_frames_exp(raw, flip)
        place_in_slot(slots[25 + k], 0xC000, exp, nm)

    # Slot 5 & 6: AKG ROM player + HUD + songs
    place_in_slot(slots[ROM_SLOT_MUS0], MUS_PLAYER_LOC, akg_rom_bin, "AKG_ROM_M0")
    place_in_slot(slots[ROM_SLOT_MUS0], HUD_CODE_LOC, hud_bin, "HUD_BANK_P")
    place_in_slot(slots[ROM_SLOT_MUS0], HUD_STRIPS_ADDR,
                  open(os.path.join(PLUS_ASSETS, "HUD_P.BIN"), "rb").read(), "HUD_P")
    place_in_slot(slots[ROM_SLOT_MUS0], SONG_INTRO_ADDR, songs["intro"], "SONG_INTRO")
    place_in_slot(slots[ROM_SLOT_MUS0], SONG_MAIN_ADDR, songs["main"], "SONG_MAIN")
    place_in_slot(slots[ROM_SLOT_MUS0], SONG_THEME1_ADDR, songs["theme1"], "SONG_THEME1")

    place_in_slot(slots[ROM_SLOT_MUS1], MUS_PLAYER_LOC, akg_rom_bin, "AKG_ROM_M1")
    place_in_slot(slots[ROM_SLOT_MUS1], SONG_THEME2_ADDR, songs["theme2"], "SONG_THEME2")

    # Slots 7..24: L1..L6 TILES / ENEMI+LEVELCODE / BANK5+MAP+PARMS
    mach_map = {
        0: "ELEV_P.BIN",
        1: "PRESS_P.BIN",
        4: "SCAFFOLD_P.BIN",
        5: "LIFT6_P.BIN",
    }
    for lv in build.LEVELS:
        lid = lv["id"]
        obj = os.path.join(PROJ, "obj")
        vdir = os.path.join(obj, "lvl%d" % lid)
        pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
        os.makedirs(pdir, exist_ok=True)

        # Slot 7+lid: TILESETP
        ts_raw = open(os.path.join(PLUS_ASSETS, "TILESETP%d.BIN" % lid), "rb").read()
        place_in_slot(slots[ROM_SLOT_TILES_BASE + lid], 0xC000, ts_raw, f"TILESETP{lid}")

        # Slot 13+lid: ENEMYCODE + ENEMIP + s_spawn + LEVELCODE + machinery + GAMEOVER_P
        eslot = slots[ROM_SLOT_ENEMI_BASE + lid]
        place_in_slot(eslot, ENEMY_CODE_LOC, enemy_code, f"L{lid+1}_ENEMYCODE")
        place_in_slot(eslot, ENEMY_FRAMES_ADDR,
                      open(os.path.join(PLUS_ASSETS, f"ENEMIP{lid+1}.BIN"), "rb").read(),
                      f"ENEMIP{lid+1}")
        # First five 16x32 enemy cells per level, two ASIC-ready orientations.
        # Keep in sync with plus_asic.s: 10 pages of 256 bytes per level.
        runs = [(lid * 0xA00, eslot[0x2000:0x2500])]
        if lid == 0:  # Police aim and projectile (cells 14 and 15).
            runs.append((0x3C00, eslot[0x2E00:0x3000]))
        for offset, packed in runs:
            for flip in range(2):
                expanded = bytearray()
                for start in range(0, len(packed), 8):
                    row = [pixel for b in packed[start:start+8] for pixel in (b >> 4, b & 15)]
                    expanded.extend(row[::-1] if flip else row)
                place_in_slot(slots[30 + flip], 0xC000 + offset,
                              bytes(expanded), f"L{lid+1}_ENEMY_EXP_{flip}")
        # L1 cells 11..13, both orientations in spare space after theme2.
        if lid == 0:
            if SONG_THEME2_ADDR + len(songs["theme2"]) > 0xF000:
                raise ValueError("theme2 overlaps expanded L1 sprites")
            for flip in range(2):
                expanded = bytearray()
                for start in range(0x2B00, 0x2E00, 8):
                    row = [v for b in eslot[start:start+8] for v in (b >> 4, b & 15)]
                    expanded.extend(row[::-1] if flip else row)
                place_in_slot(slots[ROM_SLOT_MUS1], 0xF000 + flip * 0x600,
                              bytes(expanded), f"L1_EXTRA_EXP_{flip}")
        sp_bin = build.parse_spawn_header(os.path.join(vdir, "enemy_spawn.h"))
        place_in_slot(eslot, ENEMY_SPAWN_ADDR, sp_bin, f"L{lid+1}_SPAWN")
        if lv["has_code"]:
            lcode = build_plus_levelcode(lid, equ_rel, force=force)
            place_in_slot(eslot, LEVELCODE_LOC, lcode, f"L{lid+1}_LEVELCODE")
        if lv["has_elev"] and lid in mach_map:
            m_raw = open(os.path.join(PLUS_ASSETS, mach_map[lid]), "rb").read()
            place_in_slot(eslot, MACHINERY_ADDR, m_raw, f"L{lid+1}_{mach_map[lid]}")
        go_raw = open(os.path.join(PLUS_ASSETS, f"GAMEOVER_P{lid}.BIN"), "rb").read()
        assert len(go_raw) == 1360
        place_in_slot(eslot, GAMEOVER_ROM_ADDR, go_raw, f"GAMEOVER_P{lid}")

        # Slot 19+lid: BANK5 + LEVELPARM + PAL12 + DOORS + RESTORE + ROOMRESTORE + map.zx0 + rt.zx0
        bslot = slots[ROM_SLOT_BANK5_BASE + lid]
        b5_raw = build_plus_bank5(lid, equ_rel, force=force)
        place_in_slot(bslot, BANK5_CODE_LOC, b5_raw, f"L{lid+1}_BANK5")

        map_src = os.path.join(BBDATA, f"MAPC{lid}.BIN")
        rooms_src = os.path.join(BBDATA, f"ROOMSC{lid}.BIN")
        trig_src = os.path.join(BBDATA, f"TRIGC{lid}.BIN")
        map_raw = open(map_src, "rb").read()
        rooms_raw = open(rooms_src, "rb").read()
        trig_raw = open(trig_src, "rb").read()
        rooms_off = 0x4000 + len(map_raw)
        trig_off = rooms_off + len(rooms_raw)
        assert trig_off + len(trig_raw) <= BANK5_DATA_LOC, (lid, hex(trig_off + len(trig_raw)))

        doors_raw = open(os.path.join(BBDATA, f"DOORS{lid}.BIN"), "rb").read()
        rest_raw = open(os.path.join(BBDATA, f"RESTORE{lid}.BIN"), "rb").read()
        rrest_raw = open(os.path.join(BBDATA, f"ROOMRESTORE{lid}.BIN"), "rb").read()

        parm = bytearray(open(os.path.join(BBDATA, f"LEVELPARM{lid}.BIN"), "rb").read())
        assert len(parm) == build.LVLPARM_SIZE, len(parm)
        for fld, val in (
            (build.LVLPARM_ROOMS, rooms_off),
            (build.LVLPARM_TRIG, trig_off),
            (build.LVLPARM_CODE_EXC, LEVELCODE_LOC if lv["has_code"] else 0),
            (build.LVLPARM_HUD, HUD_STRIPS_ADDR),
            (build.LVLPARM_GAMEOVER, GAMEOVER_ROM_ADDR),
            (build.LVLPARM_DOORS, LV_DOORS_ADDR),
            (build.LVLPARM_RESTORE, LV_ROOMREST_ADDR),
        ):
            parm[fld] = val & 0xFF
            parm[fld + 1] = (val >> 8) & 0xFF

        place_in_slot(bslot, LV_PARM_ADDR, bytes(parm), f"L{lid+1}_PARM")
        place_in_slot(bslot, LV_BGPAL_ADDR,
                      open(os.path.join(PLUS_ASSETS, f"LEVEL_BG_{lid}.PAL12"), "rb").read(),
                      f"L{lid+1}_BGPAL")
        place_in_slot(bslot, LV_SPRPAL_ADDR,
                      open(os.path.join(PLUS_ASSETS, f"LEVEL_SPR_{lid}.PAL12"), "rb").read(),
                      f"L{lid+1}_SPRPAL")
        if doors_raw:
            place_in_slot(bslot, LV_DOORS_ADDR, doors_raw, f"L{lid+1}_DOORS")
        place_in_slot(bslot, LV_RESTORE_ADDR, rest_raw, f"L{lid+1}_RESTORE")
        place_in_slot(bslot, LV_ROOMREST_ADDR, rrest_raw, f"L{lid+1}_ROOMRESTORE")

        map_zx = zx0_cached(map_raw, os.path.join(pdir, "map_p.zx0"), [map_src])
        rt_zx = zx0_cached(rooms_raw + trig_raw, os.path.join(pdir, "rt_p.zx0"), [rooms_src, trig_src])
        rt_addr = LV_MAPZX_ADDR + len(map_zx)
        place_in_slot(bslot, LV_RTZX_PTR_ADDR, struct.pack("<H", rt_addr), f"L{lid+1}_RTPTR")
        place_in_slot(bslot, LV_MAPZX_ADDR, map_zx, f"L{lid+1}_MAPZX")
        place_in_slot(bslot, rt_addr, rt_zx, f"L{lid+1}_RTZX")

    out_cpr = os.path.join(PROJ, "bluesb_plus.cpr")
    write_cpr(slots, out_cpr)

    used_bytes = sum(sum(1 for b in s if b != 0xFF) for s in slots)
    used_slots = sum(1 for s in slots if any(b != 0xFF for b in s))
    print("\nOK: bluesb_plus.cpr (%d KiB cartutx 64K ROM-first, %d/32 slots usats, %.1f KiB dades reals)" % (
        ROM_SIZE // 1024, used_slots, used_bytes / 1024.0,
    ))
    return out_cpr


if __name__ == "__main__":
    build_all(force=("--force" in sys.argv or "-f" in sys.argv))
