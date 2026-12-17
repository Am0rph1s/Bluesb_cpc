#!/usr/bin/env python3
"""
build_plus.py - Empaquetador CPC 6128 Plus ("Full ASIC", cartutx .CPR 512 KiB).

Genera tots els artefactes intermedis a obj/plus/ (sense tocar bluesb.dsk ni
obj/) i escriu el cartutx RIFF 'AMS!' final a bluesb_plus.cpr.
"""
import os
import re
import sys
import shutil
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build  # noqa: E402
import build_dandanator as bddn  # noqa: E402
from ihx2bin import convert_ihx  # noqa: E402
from zx0pkg.zx0 import zx0_compress  # noqa: E402

SLOT_SIZE = 16384
ROM_SLOTS = 32
ROM_SIZE = ROM_SLOTS * SLOT_SIZE  # 524288 B

PLUS_OBJ = os.path.join(PROJ, "obj", "plus")
PLUS_ASSETS = os.path.join(PROJ, "assets", "plus")
BBDATA = os.path.join(PROJ, "assets", "bbdata")
TARGET_LOADER_LEN = 785
LVLCHS_MB_OFF = 0x1D00
LVLCHS_LEN = 862
DANCE_LEN = 9600
STICK_LEN = 1184
LC1_DATA_BASE = 0x7700

GAME_ASM = [
    "engine/cpc_hardware.s",
    "engine/zx0_decompress.s",
    "engine/video_plus.s",
    "engine/isr_plus.s",
    "engine/sprite_plus.s",
    "engine/plus_asic.s",
    "engine/moving_blit.s",
    "engine/tile_blit.s",
    "engine/mus.s",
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
        need += [f"TILESETP{l}.BIN", f"LEVEL_BG_{l}.PAL12", f"LEVEL_SPR_{l}.PAL12",
                 f"ENEMIP{l+1}.BIN", f"GAMEOVER_P{l}.BIN"]
    if any(not os.path.exists(os.path.join(PLUS_ASSETS, n)) for n in need):
        print("[PLUS] Generant assets/plus/* amb gen_plus_assets.py...")
        import gen_plus_assets
        gen_plus_assets.main()


def write_if_changed(path, text):
    old = open(path, "r", encoding="latin1").read() if os.path.exists(path) else None
    if old != text:
        open(path, "w", encoding="latin1").write(text)
        return True
    return False


def gen_hud_pal_header():
    raw = open(os.path.join(PLUS_ASSETS, "HUD_P.PAL12"), "rb").read()
    assert len(raw) == 32, len(raw)
    lines = ["#ifndef PLUS_HUD_PAL_H", "#define PLUS_HUD_PAL_H",
             "static const u8 s_plus_hud_pal12[32] = {"]
    for i in range(0, 32, 8):
        lines.append("    " + ", ".join("0x%02X" % b for b in raw[i:i + 8]) + ",")
    lines += ["};", "#endif"]
    write_if_changed(os.path.join(PLUS_OBJ, "plus_hud_pal.h"), "\n".join(lines) + "\n")


def assemble_rel(src_rel_path, out_name, force=False):
    src = os.path.join(PROJ, src_rel_path)
    rel = os.path.join(PLUS_OBJ, out_name)
    if force or build.is_stale(rel, [src]):
        build.run([build.SDASZ80, "-plosgff", rel, src])
        build.mark_fresh(rel, [src])
    return rel


def build_plus_loader(equ_map_path=None, force=False):
    rel_ap = assemble_rel("engine/assets_plus.s", "assets_plus.rel", force=force)
    obj = os.path.join(PROJ, "obj")
    fdc_rel = os.path.join(obj, "fdc.rel")
    if not os.path.exists(fdc_rel):
        build.build_fdcbank(force)
    g_mus_hold = 0x380E
    g_bank = 0x3800
    if equ_map_path and os.path.exists(equ_map_path):
        syms = build.map_symbols(equ_map_path)
        g_mus_hold = syms.get("_g_mus_hold", g_mus_hold)
        g_bank = syms.get("_g_bank", g_bank)
    hold_s = os.path.join(PLUS_OBJ, "plus_fdc_hold.s")
    hold_rel = os.path.join(PLUS_OBJ, "plus_fdc_hold.rel")
    hold_txt = (
        "    .module fdc_hold\n"
        "    .globl MUS_HOLD\n"
        "    .globl GBANK_ADDR\n"
        "MUS_HOLD = 0x%04X\n"
        "GBANK_ADDR = 0x%04X\n" % (g_mus_hold, g_bank)
    )
    hold_chg = write_if_changed(hold_s, hold_txt)
    if force or hold_chg or not os.path.exists(hold_rel):
        build.run([build.SDASZ80, "-plosgff", hold_rel, hold_s])
    ihx = os.path.join(PLUS_OBJ, "plus_loader.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % build.FDC_BANK_BASE,
        "--data-loc", "0x%04X" % build.FDC_BANK_DATA,
        fdc_rel, rel_ap, hold_rel, "-o", ihx,
    ])
    mp = os.path.join(PLUS_OBJ, "plus_loader.map")
    syms = build.map_symbols(mp)
    if syms.get("_fdc_load_file") != build.FDC_BANK_BASE:
        print("[FATAL] PLUS_LOADER _fdc_load_file=0x%04X != 0x%04X" % (
            syms.get("_fdc_load_file", 0), build.FDC_BANK_BASE))
        sys.exit(1)
    bp = os.path.join(PLUS_OBJ, "PLUS_LOADER.BIN")
    mlen = build.image_length(mp, build.FDC_BANK_BASE)
    convert_ihx(ihx, bp, start_addr=build.FDC_BANK_BASE, max_length=mlen)
    raw = open(bp, "rb").read()
    if len(raw) > TARGET_LOADER_LEN:
        print("[FATAL] PLUS_LOADER.BIN (%d B) > %d B!" % (len(raw), TARGET_LOADER_LEN))
        sys.exit(1)
    padded = raw + b"\x00" * (TARGET_LOADER_LEN - len(raw))
    open(bp, "wb").write(padded)
    print("PLUS_LOADER: %d B codi+dades (pad %d B)" % (len(raw), len(padded)))
    return padded


def pack_front_and_players(force=False):
    out = {}
    for tag, fname in (("JAKE", "JAKE_P.BIN"), ("ELWOOD", "ELWOOD_P.BIN")):
        src = os.path.join(PLUS_ASSETS, fname)
        dst = os.path.join(PLUS_OBJ, tag + "_P.ZX0")
        if force or build.is_stale(dst, [src]):
            z, _ = zx0_compress(open(src, "rb").read(), classic=True, quick=True)
            open(dst, "wb").write(bytes(z))
            build.mark_fresh(dst, [src])
        out[tag] = open(dst, "rb").read()

    for tag, bname, tail in (
        ("FSPLASH", "SPLASH_P.BIN", None),
        ("FSELECT", "SELECT_P.BIN", "DANCE20_P.BIN"),
        ("FMAP", "MAP_P.BIN", "MAPSTICK_P.BIN"),
    ):
        src = os.path.join(PLUS_ASSETS, bname)
        deps = [src] + ([os.path.join(PLUS_ASSETS, tail)] if tail else [])
        dst = os.path.join(PLUS_OBJ, tag + "_P.ZX0")
        if force or build.is_stale(dst, deps):
            z, _ = zx0_compress(open(src, "rb").read(), classic=True, quick=True)
            blob = bytes(z)
            if tail:
                blob += open(os.path.join(PLUS_ASSETS, tail), "rb").read()
            open(dst, "wb").write(blob)
            build.mark_fresh(dst, deps)
        out[tag] = open(dst, "rb").read()
    return out


def gen_plus_disk_tables(entries, fdc_crc=0):
    lines = ["#ifndef PLUS_DISK_TABLES_H", "#define PLUS_DISK_TABLES_H", '#include "fdc.h"',
             "#define CRC_FDC 0x%04X" % fdc_crc, ""]
    names = ("JAKE", "ELWOOD", "FRONT", "MUSBANK", "FSPLASH", "FSELECT", "FMAP")
    for n in names:
        if n in entries:
            slot, foff, plen, crc = entries[n]
            var = n.lower()
            lines.append("static const u8 g_%s_chs[3] = {0x%02X, 0x%02X, 0x%02X};" % (
                var, slot, foff & 0xFF, (foff >> 8) & 0xFF))
            lines.append("static const DiskFileDesc g_file_%s = { %d, 2, g_%s_chs };" % (
                var, plen + 128, var))
            lines.append("#define CRC_%s 0x%04X" % (n, crc))
        else:
            var = n.lower()
            lines.append("static const u8 g_%s_chs[3] = {1, 0, 0};" % var)
            lines.append("static const DiskFileDesc g_file_%s = { 128, 2, g_%s_chs };" % (var, var))
            lines.append("#define CRC_%s 0x0000" % n)
    lines.append("#endif")
    return "\n".join(lines) + "\n"


def gen_plus_front_tables(entries):
    lines = ["#ifndef PLUS_FRONT_TABLES_H", "#define PLUS_FRONT_TABLES_H", '#include "fdc.h"', ""]
    pals = {
        "FSPLASH": "SPLASH_P.PAL12",
        "FSELECT": "SELECT_P.PAL12",
        "FMAP": "MAP_P.PAL12",
    }
    for n in ("MUSBANK", "FSPLASH", "FSELECT", "FMAP"):
        if n in entries:
            slot, foff, plen, crc = entries[n]
        else:
            slot, foff, plen, crc = (1, 0, 0, 0)
        var = n.lower()
        lines.append("static const u8 g_%s_chs[3] = {0x%02X, 0x%02X, 0x%02X};" % (
            var, slot, foff & 0xFF, (foff >> 8) & 0xFF))
        lines.append("static const DiskFileDesc g_file_%s = { %d, 2, g_%s_chs };" % (
            var, plen + 128, var))
        lines.append("#define CRC_%s 0x%04X" % (n, crc))
        if n in pals:
            pal = open(os.path.join(PLUS_ASSETS, pals[n]), "rb").read()
            lines.append("static const u8 g_pal_%s[32] = {%s};" % (
                var, ",".join("0x%02X" % b for b in pal)))
    lines.append("#endif")
    return "\n".join(lines) + "\n"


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


def build_plus_bank_equ(resident_map):
    syms = build.map_symbols(resident_map)
    lines = [".module plus_bank_equ"]
    bank_local = ("moving_bank_", "_bc_update", "_bc_restore", "_bc_draw",
                  "_bc_push", "_bc_find", "_bc_init", "_bc_conveyor",
                  "_en2_", "_en_", "_s_hud_strips", "_s_enemies", "_s_bg_")
    for name in sorted(syms):
        if name.startswith(("s__", "l__", "FRONT_")):
            continue
        if name.startswith(bank_local):
            continue
        lines.append(".globl %s\n%s = 0x%04X" % (name, name, syms[name]))
    if "_hud_try_copy" not in syms:
        lines.append(".globl _hud_try_copy\n_hud_try_copy = 0x0000")
    lines.append(".area _CODE")
    p = os.path.join(PLUS_OBJ, "plus_bank_equ.s")
    equ_chg = write_if_changed(p, "\n".join(lines) + "\n")
    rel = os.path.join(PLUS_OBJ, "plus_bank_equ.rel")
    if equ_chg or not os.path.exists(rel):
        build.run([build.SDASZ80, "-plosgff", rel, p])
    return p, rel


def compile_and_link_game(force=False):
    obj = os.path.join(PROJ, "obj")
    objs = []
    for s in GAME_ASM:
        b = os.path.splitext(os.path.basename(s))[0]
        objs.append(assemble_rel(s, b + ".rel", force=force))
    for c in GAME_C:
        src = os.path.join(PROJ, c)
        b = os.path.splitext(os.path.basename(c))[0]
        rel = os.path.join(PLUS_OBJ, b + "_plus.rel")
        deps = [src, os.path.join(PROJ, "engine", "plus_asic.h"),
                os.path.join(PLUS_OBJ, "plus_disk_tables.h"),
                os.path.join(PLUS_OBJ, "plus_crt_addrs.h")]
        if force or c == "src/main.c" or build.is_stale(rel, deps):
            build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                      build.INCLUDES + build.CFLAGS + ["-c", src, "-o", rel])
            build.mark_fresh(rel, deps)
        objs.append(rel)

    for eq in ("mus_ext.rel", "enemy_ext.rel"):
        objs.append(os.path.join(obj, eq))
    objs.append(os.path.join(PLUS_OBJ, "plus_hud_ext.rel"))

    ihx = os.path.join(PLUS_OBJ, "bluesb_plus.ihx")
    build.run([build.SDCC] + build.LINKARGS + objs + ["-o", ihx])
    mp = os.path.join(PLUS_OBJ, "bluesb_plus.map")
    build.report_and_assert_memory_budget(mp)
    mlen = build.image_length(mp, 0x0100)
    bp = os.path.join(PLUS_OBJ, "GAME_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=0x0100, max_length=mlen)
    syms = build.map_symbols(mp)
    return bp, syms, mp


def build_hud_bank_plus(equ_rel, force=False):
    obj = os.path.join(PROJ, "obj")
    hb_base, hb_data = 0x4C01, 0x4FCB
    hb_src = os.path.join(PROJ, "src", "hud_bank.c")
    hb_rel = os.path.join(PLUS_OBJ, "hud_bank_plus.rel")
    hdrs = [os.path.join(PROJ, "engine", "plus_asic.h"),
            os.path.join(PLUS_OBJ, "plus_hud_pal.h"),
            os.path.join(PROJ, "src", "moving.h")]
    if force or build.is_stale(hb_rel, [hb_src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                  build.INCLUDES + build.CFLAGS + ["-c", hb_src, "-o", hb_rel])
        build.mark_fresh(hb_rel, [hb_src] + hdrs)
    ihx = os.path.join(PLUS_OBJ, "hudbank_plus.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0",
               "--code-loc", "0x%04X" % hb_base, "--data-loc", "0x%04X" % hb_data,
               hb_rel, equ_rel, os.path.join(obj, "enemy_ext.rel"), "-o", ihx])
    mp = os.path.join(PLUS_OBJ, "hudbank_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= hb_data, (hex(cs), hex(cs + cl), hex(hb_data))
    assert ds is not None and ds + dl <= 0x5000, (hex(ds), hex(ds + dl))
    bp = os.path.join(PLUS_OBJ, "hud_bank_plus.bin")
    convert_ihx(ihx, bp, start_addr=hb_base, max_length=cl)
    hb_syms = {}
    for line in open(hb_rel, encoding="latin1"):
        m = re.match(r"S (\S+) Def([0-9A-Fa-f]+)", line.strip())
        if m:
            hb_syms[m.group(1)] = hb_base + int(m.group(2), 16)
    need = {"_hud_init_o": "_hud_init_b", "_hud_render_o": "_hud_render_b",
            "_gameover_o": "_gameover_banner_b", "_acid_hurt_o": "_acid_hurt_b",
            "_game_pause_o": "_game_pause_b"}
    txt = "    .module plus_hud_ext\n" + "".join(
        "    .globl %s\n%s = 0x%04X\n" % (o, o, hb_syms[n]) for o, n in need.items())
    ext_s = os.path.join(PLUS_OBJ, "plus_hud_ext.s")
    write_if_changed(ext_s, txt)
    ext_rel = os.path.join(PLUS_OBJ, "plus_hud_ext.rel")
    build.run([build.SDASZ80, "-plosgff", ext_rel, ext_s])
    return bp, ext_rel


def build_plus_bank5(lid, equ_rel, force=False):
    vdir = os.path.join(PROJ, "obj", "lvl%d" % lid)
    pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
    os.makedirs(pdir, exist_ok=True)
    tbl_s = os.path.join(vdir, "bank5_table.s")
    if not os.path.exists(tbl_s):
        tbl_s = os.path.join(PROJ, "engine", "bank5_table.s")
    tbl_rel = os.path.join(pdir, "bank5_table.rel")
    if force or build.is_stale(tbl_rel, [tbl_s]):
        build.run([build.SDASZ80, "-plosgff", tbl_rel, tbl_s])
        build.mark_fresh(tbl_rel, [tbl_s])

    # Copia moving_bank.c + level_pkg.h del nivell dins pdir (SDCC resol "" des del dir del .c)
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

    base = build.c5_code_base(lid)
    ihx = os.path.join(pdir, "bank5_plus.ihx")
    mp = os.path.join(pdir, "bank5_plus.map")

    def link_b5(dloc):
        build.run([build.SDCC, "-mz80", "--no-std-crt0",
                   "--code-loc", "0x%04X" % base, "--data-loc", "0x%04X" % dloc,
                   tbl_rel, c_rel, equ_rel, "-o", ihx])
        return build.map_area(mp, "CODE")

    cs, cl = link_b5(0x7F80)
    if cs is not None:
        dloc = (cs + cl + 7) & 0xFFF8
        assert dloc < build.BANK5_TABLE, (lid, hex(cs + cl), hex(build.BANK5_TABLE))
        cs, cl = link_b5(dloc)
    ds, dl = build.map_area(mp, "DATA")
    assert ds + dl <= build.BANK5_TABLE, (lid, hex(ds + dl), hex(build.BANK5_TABLE))
    bp = os.path.join(pdir, "BANK5_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=base, max_length=0x8000 - base)
    return bp, base


def build_plus_levelcode(lid, equ_rel, mus_len, force=False):
    obj = os.path.join(PROJ, "obj")
    vdir = os.path.join(PROJ, "obj", "lvl%d" % lid)
    pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
    os.makedirs(pdir, exist_ok=True)
    b1_rel = os.path.join(obj, "bank1_table.rel")
    c_src = os.path.join(PROJ, "src", "level_code.c")
    c_rel = os.path.join(pdir, "level_code_plus.rel")
    if force or build.is_stale(c_rel, [c_src]):
        build.run([build.SDCC, "-DPLUS_BUILD", f"-DLEVEL_ID={lid}", "-I" + vdir] +
                  build.INCLUDES + build.CFLAGS + ["-c", c_src, "-o", c_rel])
        build.mark_fresh(c_rel, [c_src])
    base = (0x5000 + mus_len + 7) & 0xFFF8
    ihx = os.path.join(pdir, "levelcode_plus.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0",
               "--code-loc", "0x%04X" % base, "--data-loc", "0x%04X" % LC1_DATA_BASE,
               b1_rel, c_rel, equ_rel, "-o", ihx])
    mp = os.path.join(pdir, "levelcode_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert ds + dl <= 0x7780, "levelcode_plus DATA (%s+%s) overlaps 0x7780!" % (hex(ds), hex(dl))
    code_bp = os.path.join(pdir, "LEVELCODE_PLUS.BIN")
    data_bp = os.path.join(pdir, "LEVELDATA_PLUS.BIN")
    convert_ihx(ihx, code_bp, start_addr=base, max_length=cl)
    convert_ihx(ihx, data_bp, start_addr=LC1_DATA_BASE, max_length=dl)
    return code_bp, data_bp, base


def build_plus_enemybank(equ_rel, force=False):
    et_rel = assemble_rel("engine/enemy_table_plus.s", "enemy_table_plus.rel", force=force)
    vdir = os.path.join(PROJ, "obj", "lvl0")
    src = os.path.join(PROJ, "src", "enemy.c")
    rel = os.path.join(PLUS_OBJ, "enemy_plus.rel")
    hdrs = [os.path.join(PROJ, "engine", "plus_asic.h"),
            os.path.join(vdir, "level_pkg.h"),
            os.path.join(vdir, "enemy_spawn.h"),
            os.path.join(PROJ, "src", "enemy.h")]
    if force or build.is_stale(rel, [src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + vdir] +
                  build.INCLUDES + build.CFLAGS_ENEMY + ["-c", src, "-o", rel])
        build.mark_fresh(rel, [src] + hdrs)
    ihx = os.path.join(PLUS_OBJ, "enemybank_plus.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0",
               "--code-loc", "0x5A00", "--data-loc", "0x5800",
               et_rel, rel, equ_rel, "-o", ihx])
    mp = os.path.join(PLUS_OBJ, "enemybank_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert ds is not None and ds + dl <= 0x5A00, (hex(ds), hex(ds + dl))
    assert cs is not None and cs + cl <= 0x8000, (hex(cs), hex(cs + cl))
    bp = os.path.join(PLUS_OBJ, "ENEMYCODE_PLUS.BIN")
    convert_ihx(ihx, bp, start_addr=0x5A00, max_length=cl)
    print("ENEMYCODE_PLUS: %d B codi (0x5A00..0x%04X), %d B dades (0x5800..0x%04X)" % (
        cl, cs + cl, dl, ds + dl))
    return bp


def zx0_cached(raw_bytes, cache_path, deps, quick=True):
    if build.is_stale(cache_path, deps):
        z, _ = zx0_compress(bytes(raw_bytes), classic=True, quick=quick)
        open(cache_path, "wb").write(bytes(z))
        build.mark_fresh(cache_path, deps)
    return open(cache_path, "rb").read()


def build_level_paks_plus(equ_rel, force=False):
    paks = {}
    extra_path = os.path.join(PLUS_ASSETS, "EXTRA_P.BIN")
    extra_raw = open(extra_path, "rb").read()
    extra_zx = zx0_cached(extra_raw, os.path.join(PLUS_OBJ, "EXTRA_P.ZX0"), [extra_path])

    hud_p_raw = open(os.path.join(PLUS_ASSETS, "HUD_P.BIN"), "rb").read()
    assert len(hud_p_raw) == 984

    en_code_bp = build_plus_enemybank(equ_rel, force=force)
    en_code_raw = open(en_code_bp, "rb").read()
    en_code_zx = zx0_cached(en_code_raw, os.path.join(PLUS_OBJ, "ENEMYCODE_P.ZX0"), [en_code_bp])

    mach_map = {
        0: ("ELEV_P.BIN", 0x6900),
        1: ("PRESS_P.BIN", 0x6900),
        4: ("SCAFFOLD_P.BIN", 0x6BC0),
        5: ("LIFT6_P.BIN", 0x7000),
    }

    for lv in build.LEVELS:
        lid = lv["id"]
        tag = "L%d" % (lid + 1)
        obj = os.path.join(PROJ, "obj")
        vdir = os.path.join(obj, "lvl%d" % lid)
        pdir = os.path.join(PLUS_OBJ, "lvl%d" % lid)
        os.makedirs(pdir, exist_ok=True)

        t_src = os.path.join(PLUS_ASSETS, "TILESETP%d.BIN" % lid)
        t_raw = open(t_src, "rb").read()
        t_zx = zx0_cached(t_raw, os.path.join(pdir, "tiles_p.zx0"), [t_src])

        map_src = os.path.join(BBDATA, "MAPC%d.BIN" % lid)
        rooms_src = os.path.join(BBDATA, "ROOMSC%d.BIN" % lid)
        trig_src = os.path.join(BBDATA, "TRIGC%d.BIN" % lid)
        map_raw = open(map_src, "rb").read()
        rooms_raw = open(rooms_src, "rb").read()
        trig_raw = open(trig_src, "rb").read()
        rooms_off = 0x4000 + len(map_raw)
        trig_off = rooms_off + len(rooms_raw)
        c5_bp, c5_base = build_plus_bank5(lid, equ_rel, force=force)
        c5_code = open(c5_bp, "rb").read()
        assert c5_base + len(c5_code) <= 0x8000, (lid, hex(c5_base), len(c5_code))
        if lid == 5:
            si_raw = open(os.path.join(obj, "song_intro.bin"), "rb").read()
            si_off = 0x7000 - c5_base
            buf = bytearray(c5_code)
            buf[si_off:si_off + len(si_raw)] = si_raw
            c5_code = bytes(buf)

        map_zx = zx0_cached(map_raw, os.path.join(pdir, "map_p.zx0"), [map_src])
        rt_zx = zx0_cached(rooms_raw + trig_raw, os.path.join(pdir, "rt_p.zx0"), [rooms_src, trig_src])
        c5_zx = zx0_cached(c5_code, os.path.join(pdir, "c5_p.zx0"), [c5_bp])

        mus_path = os.path.join(obj, "MUSMAIN_%d.BIN" % lid)
        mus_raw = bytearray(open(mus_path, "rb").read())
        lay = build.read_c1_layout(lid)
        go_p_raw = open(os.path.join(PLUS_ASSETS, "GAMEOVER_P%d.BIN" % lid), "rb").read()
        assert len(go_p_raw) == 1360
        mus_raw[lay["hud_off"] - 0x5000:lay["hud_off"] - 0x5000 + 984] = hud_p_raw
        mus_raw[lay["gameover_off"] - 0x5000:lay["gameover_off"] - 0x5000 + 1360] = go_p_raw

        c1_code_base = lay["code_base"]
        m_data = bytearray(mus_raw)
        parm_path = os.path.join(BBDATA, "LEVELPARM%d.BIN" % lid)
        c1_deps = [mus_path, parm_path,
                   os.path.join(PLUS_ASSETS, "LEVEL_BG_%d.PAL12" % lid),
                   os.path.join(PLUS_ASSETS, "LEVEL_SPR_%d.PAL12" % lid)]
        if lv["has_code"]:
            lcode_bp, ldata_bp, got_base = build_plus_levelcode(lid, equ_rel, len(mus_raw), force=force)
            assert got_base == c1_code_base
            m_data += bytes(c1_code_base - 0x5000 - len(m_data))
            m_data += open(lcode_bp, "rb").read()
            c1_deps += [lcode_bp, ldata_bp]

        rt_bin = open(os.path.join(BBDATA, "RESTORE%d.BIN" % lid), "rb").read()
        anchor = lv.get("frames_base", 0x6900) if lv["has_elev"] else 0x7680
        table_off = (0x5000 + len(m_data) + 7) & 0xFFF8
        assert len(rt_bin) <= anchor - table_off, (lid, len(rt_bin), anchor - table_off)
        m_data += bytes(table_off - (0x5000 + len(m_data))) + rt_bin

        if lv["has_elev"] and lid in mach_map:
            mfile, fb = mach_map[lid]
            m_data += bytes(fb - 0x5000 - len(m_data))
            m_data += open(os.path.join(PLUS_ASSETS, mfile), "rb").read()

        m_data += bytes(0x7680 - 0x5000 - len(m_data))
        parm = bytearray(open(parm_path, "rb").read())
        assert len(parm) == build.LVLPARM_SIZE, len(parm)
        for fld, val in ((build.LVLPARM_ROOMS, rooms_off),
                         (build.LVLPARM_TRIG, trig_off),
                         (build.LVLPARM_CODE_EXC, c1_code_base if lv["has_code"] else 0),
                         (build.LVLPARM_HUD, lay["hud_off"]),
                         (build.LVLPARM_GAMEOVER, lay["gameover_off"]),
                         (build.LVLPARM_DOORS, lay["doors_off"]),
                         (build.LVLPARM_RESTORE, lay["restore_off"])):
            parm[fld] = val & 0xFF
            parm[fld + 1] = (val >> 8) & 0xFF
        m_data += parm
        m_data += bytes(LC1_DATA_BASE - 0x5000 - len(m_data))
        if lv["has_code"]:
            m_data += open(ldata_bp, "rb").read()
        if 0x77BE - 0x5000 > len(m_data):
            m_data += bytes(0x77BE - 0x5000 - len(m_data))
        m_data[0x76E0 - 0x5000:0x76E2 - 0x5000] = struct.pack("<H", table_off)
        bg_pal = open(os.path.join(PLUS_ASSETS, "LEVEL_BG_%d.PAL12" % lid), "rb").read()
        spr_pal = open(os.path.join(PLUS_ASSETS, "LEVEL_SPR_%d.PAL12" % lid), "rb").read()
        assert len(bg_pal) == 32 and len(spr_pal) == 30
        m_data[0x7780 - 0x5000:0x77A0 - 0x5000] = bg_pal
        m_data[0x77A0 - 0x5000:0x77BE - 0x5000] = spr_pal
        assert len(m_data) <= (0x7800 - 0x5000), len(m_data)
        m_zx = zx0_cached(m_data, os.path.join(pdir, "c1_p.zx0"), c1_deps)

        w_secs_base = [
            (0xC4, True, 0x4000, t_zx, len(t_raw)),
            (0xC5, True, 0x4000, map_zx, len(map_raw)),
            (0xC5, True, rooms_off, rt_zx, len(rooms_raw) + len(trig_raw)),
            (0xC5, True, c5_base, c5_zx, len(c5_code)),
            (0xC7, True, 0x7A20, extra_zx, len(extra_raw)),
        ]
        est_with_c1 = 16 + (len(w_secs_base) + 1) * 8 + sum(len(s[3]) for s in w_secs_base) + len(m_zx)
        ext_c1 = bool(lv.get("external_c1", False) or est_with_c1 > 13800)
        flags = ((1 if lv["has_code"] else 0) | (2 if lv["has_elev"] else 0) |
                 (4 if lv["has_rooms"] else 0) | 8 | (16 if ext_c1 else 0))
        w_secs = list(w_secs_base)
        if not ext_c1:
            w_secs.append((0xC1, True, 0x5000, m_zx, len(m_data)))
        wpak = os.path.join(PLUS_OBJ, tag + "WORLD.PAK")
        build.write_package(wpak, lid, flags, w_secs)
        assert os.path.getsize(wpak) <= 14048, (wpak, os.path.getsize(wpak))
        paks[tag + "WORLD"] = open(wpak, "rb").read()
        if ext_c1:
            c1pak = os.path.join(PLUS_OBJ, tag + "C1.PAK")
            build.write_package(c1pak, lid, flags, [(0xC1, True, 0x5000, m_zx, len(m_data))])
            assert os.path.getsize(c1pak) <= 14048
            paks[tag + "C1"] = open(c1pak, "rb").read()

        en_src = os.path.join(PLUS_ASSETS, "ENEMIP%d.BIN" % (lid + 1))
        sp_src = os.path.join(vdir, "enemy_spawn.h")
        en_frames = open(en_src, "rb").read()
        assert len(en_frames) == 4096
        sp_bin = build.parse_spawn_header(sp_src)
        en_img = bytearray(0x1100)
        en_img[0:4096] = en_frames
        en_img[0x1000:0x1000 + len(sp_bin)] = sp_bin
        ez1 = zx0_cached(bytes(en_img), os.path.join(pdir, "en_dat_p.zx0"), [en_src, sp_src])
        e_secs = [(0xC6, True, 0x4000, ez1, len(en_img))]
        if lid == 0:
            e_secs.append((0xC6, True, 0x5A00, en_code_zx, len(en_code_raw)))
        epak = os.path.join(PLUS_OBJ, tag + "ENEMI.PAK")
        build.write_package(epak, lid, 0, e_secs)
        assert os.path.getsize(epak) <= 14048
        paks[tag + "ENEMI"] = open(epak, "rb").read()
    return paks


def build_musbank_plus(hb_bin_path, flash_entries):
    obj = os.path.join(PROJ, "obj")
    orig = open(os.path.join(obj, "MUSBANK.BIN"), "rb").read()
    buf = bytearray(orig)
    hb_raw = open(hb_bin_path, "rb").read()
    assert 0x0C01 + len(hb_raw) <= 0x0FCA, len(hb_raw)
    buf[0x0C01:0x0C01 + len(hb_raw)] = hb_raw

    # Replace LVLCHS (0x1D00..0x205E) with CPR flash descriptors matching assets_plus.s
    lvl_payload = bytearray(b"LV\x01\x06")
    lvl_pool = bytearray(6 * (56 + 40 + 32))
    for lvl in range(6):
        for typ, suffix, off_base in ((0, "WORLD", 0), (1, "ENEMI", 56), (2, "C1", 96)):
            name = "L%d%s" % (lvl + 1, suffix)
            if name in flash_entries:
                slot, foff, plen, crc = flash_entries[name]
                lvl_payload += struct.pack("<HBH", plen + 128, 2, crc)
                poff = lvl * 128 + off_base
                lvl_pool[poff:poff + 4] = struct.pack("<BHB", slot, foff, 0)
            else:
                lvl_payload += struct.pack("<HBH", 0, 0, 0)
    lvl_payload += lvl_pool
    assert len(lvl_payload) == LVLCHS_LEN
    buf[LVLCHS_MB_OFF:LVLCHS_MB_OFF + LVLCHS_LEN] = lvl_payload
    out = bytes(buf)
    open(os.path.join(PLUS_OBJ, "MUSBANK_PLUS.BIN"), "wb").write(out)
    return out


def build_front_plus(front_syms, front_sizes, force=False):
    obj = os.path.join(PROJ, "obj")
    need = ("_fdc_load_file", "_fdc_motor_off", "_mus_play", "_mus_init", "_mus_stop",
            "_g_ticks", "_g_mus_hold", "_g_player_choice", "_g_map_level",
            "_plus_set_bg_pal", "_plus_set_pen12", "_plus_spr_hide_all",
            "_plus_set_split", "_plus_set_pri", "_plus_set_scroll",
            "_g_plus_hud_split", "_g_plus_pri_phase")
    lines = ["    .module plus_front_ext"]
    for k in need:
        if k not in front_syms:
            print("[FATAL] FRONT_PLUS: falta simbol %s a GAME_PLUS!" % k)
            sys.exit(1)
        lines.append("    .globl %s\n%s = 0x%04X" % (k, k, front_syms[k]))

    splash_zx = 0x8400
    sel_zx = 0x4A00
    map_zx = splash_zx + front_sizes["FSPLASH"]
    bg0 = sel_zx + front_sizes["FSELECT"]
    bg1 = bg0 + 240
    assert bg1 + 240 <= 0x8000, "SELECT_P+bg > 0x8000 (0x%04X)" % (bg1 + 240)
    assert map_zx + front_sizes["FMAP"] <= 0xBC00, "FMAP_P > 0xBC00 (0x%04X)" % (map_zx + front_sizes["FMAP"])
    dance_base = sel_zx + (front_sizes["FSELECT"] - DANCE_LEN)
    stick_base = map_zx + (front_sizes["FMAP"] - STICK_LEN)
    for k, v in (("_fsplash_zx", splash_zx), ("_fsel_zx", sel_zx), ("_fmap_zx", map_zx),
                 ("_f_bg0", bg0), ("_f_bg1", bg1),
                 ("_fselect_dance_base", dance_base), ("_fmap_stick_base", stick_base)):
        lines.append("    .globl %s\n%s = 0x%04X" % (k, k, v))
    ext_s = os.path.join(PLUS_OBJ, "plus_front_ext.s")
    write_if_changed(ext_s, "\n".join(lines) + "\n")
    ext_rel = os.path.join(PLUS_OBJ, "plus_front_ext.rel")
    build.run([build.SDASZ80, "-plosgff", ext_rel, ext_s])

    f_src = os.path.join(PROJ, "engine", "front.c")
    f_rel = os.path.join(PLUS_OBJ, "front_plus.rel")
    hdrs = [os.path.join(PROJ, "engine", "plus_asic.h"),
            os.path.join(PLUS_OBJ, "plus_front_tables.h")]
    if force or build.is_stale(f_rel, [f_src] + hdrs):
        build.run([build.SDCC, "-DPLUS_BUILD", "-I" + PLUS_OBJ] +
                  build.INCLUDES + build.CFLAGS + ["-c", f_src, "-o", f_rel])
        build.mark_fresh(f_rel, [f_src] + hdrs)

    ftab = os.path.join(obj, "front_table.rel")
    zx0r = os.path.join(obj, "zx0_decompress.rel")
    ihx = os.path.join(PLUS_OBJ, "front_plus.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0",
               "--code-loc", "0x4000", "--data-loc", "0x4980",
               ftab, f_rel, zx0r, ext_rel, "-o", ihx])
    mp = os.path.join(PLUS_OBJ, "front_plus.map")
    cs, cl = build.map_area(mp, "CODE")
    ds, dl = build.map_area(mp, "DATA")
    assert cs is not None and cs + cl <= 0x4980, (hex(cs), hex(cs + cl))
    assert ds is not None and ds + dl <= sel_zx, (hex(ds), hex(ds + dl), hex(sel_zx))
    bp = os.path.join(PLUS_OBJ, "FRONT_PLUS.BIN")
    mlen = build.image_length(mp, 0x4000)
    assert mlen <= 0x1000, "FRONT_PLUS (%d B) > 4096 B!" % mlen
    convert_ihx(ihx, bp, start_addr=0x4000, max_length=mlen)
    print("FRONT_PLUS: %d B (max 4096 B)" % os.path.getsize(bp))
    return open(bp, "rb").read()


def write_plus_boot_equ(tramp_len, game_start, hold_addr, entries):
    lines = ["    .module plus_boot_equ"]
    pairs = [
        ("PLUS_TRAMP_LEN", tramp_len),
        ("GAME_START", game_start),
        ("MUS_HOLD_ADDR", hold_addr),
        ("PLUS_GAME_SLOT", entries["GAME"][0]),
        ("PLUS_GAME_SRC", 0xC000 + entries["GAME"][1]),
        ("PLUS_GAME_LEN", entries["GAME"][2]),
        ("PLUS_LOADER_SLOT", entries["FDC"][0]),
        ("PLUS_LOADER_SRC", 0xC000 + entries["FDC"][1]),
        ("PLUS_LOADER_LEN", entries["FDC"][2]),
        ("PLUS_FRONT_SLOT", entries["FRONT"][0]),
        ("PLUS_FRONT_SRC", 0xC000 + entries["FRONT"][1]),
        ("PLUS_FRONT_LEN", entries["FRONT"][2]),
    ]
    for n, v in pairs:
        lines.append("    .globl %s\n%s = 0x%04X" % (n, n, v))
    p = os.path.join(PLUS_OBJ, "plus_boot_equ.s")
    open(p, "w").write("\n".join(lines) + "\n")
    return p


def build_cpr_slot0(game_start, hold_addr, entries):
    tramp_s = os.path.join(PROJ, "engine", "plus_tramp.s")
    boot_s = os.path.join(PROJ, "engine", "plus_boot.s")
    tramp_rel = os.path.join(PLUS_OBJ, "plus_tramp.rel")
    boot_rel = os.path.join(PLUS_OBJ, "plus_boot.rel")
    equ_rel = os.path.join(PLUS_OBJ, "plus_boot_equ.rel")

    equ_s = write_plus_boot_equ(0, game_start, hold_addr, entries)
    build.run([build.SDASZ80, "-plosgff", equ_rel, equ_s])
    build.run([build.SDASZ80, "-plosgff", tramp_rel, tramp_s])
    t_ihx = os.path.join(PLUS_OBJ, "plus_tramp.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0", "--code-loc", "0xB000",
               "--data-loc", "0xBFF0", tramp_rel, equ_rel, "-o", t_ihx])
    t_map = os.path.join(PLUS_OBJ, "plus_tramp.map")
    t_bin = os.path.join(PLUS_OBJ, "plus_tramp.bin")
    cs, cl = build.map_area(t_map, "CODE")
    convert_ihx(t_ihx, t_bin, start_addr=0xB000, max_length=(cs + cl) - 0xB000)
    tramp_raw = open(t_bin, "rb").read()

    equ_s = write_plus_boot_equ(len(tramp_raw), game_start, hold_addr, entries)
    build.run([build.SDASZ80, "-plosgff", equ_rel, equ_s])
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
    return bytes(slot0)


def write_cpr(rom_bytes, out_path):
    assert len(rom_bytes) == ROM_SIZE
    chunks = bytearray(b"AMS!")
    for idx in range(ROM_SLOTS):
        cid = ("cb%02d" % idx).encode("ascii")
        chunks += cid + struct.pack("<I", SLOT_SIZE)
        chunks += rom_bytes[idx * SLOT_SIZE:(idx + 1) * SLOT_SIZE]
    with open(out_path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(chunks)) + chunks)


def build_all(force=False):
    os.makedirs(PLUS_OBJ, exist_ok=True)
    ensure_plus_assets()
    gen_hud_pal_header()

    loader_raw = build_plus_loader(force=force)
    fp_blobs = pack_front_and_players(force=force)

    # Seed placeholders before convergence loop
    fdc_crc = build.crc16_ccitt(loader_raw)
    write_if_changed(os.path.join(PLUS_OBJ, "plus_disk_tables.h"), gen_plus_disk_tables({}, fdc_crc))
    write_if_changed(os.path.join(PLUS_OBJ, "plus_front_tables.h"), gen_plus_front_tables({}))
    write_if_changed(os.path.join(PLUS_OBJ, "plus_crt_addrs.h"), gen_plus_crt_addrs(""))
    ext_s = os.path.join(PLUS_OBJ, "plus_hud_ext.s")
    if not os.path.exists(ext_s):
        open(ext_s, "w").write(
            "    .module plus_hud_ext\n" +
            "".join("    .globl %s\n%s = 0x4C01\n" % (x, x)
                    for x in ("_hud_init_o", "_hud_render_o", "_gameover_o",
                              "_acid_hurt_o", "_game_pause_o")))
    build.run([build.SDASZ80, "-plosgff", os.path.join(PLUS_OBJ, "plus_hud_ext.rel"), ext_s])

    prev_syms = None
    final_entries = None
    final_packer = None
    final_syms = None
    f_sizes = {k: len(fp_blobs[k]) for k in ("FSPLASH", "FSELECT", "FMAP")}

    for it in range(5):
        cf = (force and it == 0)
        game_bp, syms, mp = compile_and_link_game(force=cf)
        crt_changed = write_if_changed(os.path.join(PLUS_OBJ, "plus_crt_addrs.h"), gen_plus_crt_addrs(mp))
        new_loader = build_plus_loader(mp, force=cf)
        loader_chg = (new_loader != loader_raw)
        if loader_chg:
            loader_raw = new_loader
            fdc_crc = build.crc16_ccitt(loader_raw)
        _, equ_rel = build_plus_bank_equ(mp)
        hb_bin, _ = build_hud_bank_plus(equ_rel, force=cf)
        paks = build_level_paks_plus(equ_rel, force=cf)

        packer = bddn.FlashPacker()
        for tag in ("JAKE", "ELWOOD", "FSPLASH", "FSELECT", "FMAP"):
            packer.add(tag, fp_blobs[tag])
        for name in sorted(paks):
            packer.add(name, paks[name])
        mb_raw = build_musbank_plus(hb_bin, packer.entries)
        packer.add("MUSBANK", mb_raw)
        packer.add("FDC", loader_raw)
        front_raw = build_front_plus(syms, f_sizes, force=cf)
        packer.add("FRONT", front_raw)

        dt_chg = write_if_changed(os.path.join(PLUS_OBJ, "plus_disk_tables.h"),
                                  gen_plus_disk_tables(packer.entries, fdc_crc))
        ft_chg = write_if_changed(os.path.join(PLUS_OBJ, "plus_front_tables.h"),
                                  gen_plus_front_tables(packer.entries))

        key_syms = {k: syms[k] for k in sorted(syms) if k.startswith(("_", "GAME"))}
        if not crt_changed and not loader_chg and not dt_chg and not ft_chg and prev_syms == key_syms:
            packer.add("GAME", open(game_bp, "rb").read())
            final_entries = packer.entries
            final_packer = packer
            final_syms = syms
            print("[PLUS] Convergit en %d iteracions!" % (it + 1))
            break
        prev_syms = key_syms
    else:
        print("[FATAL] No ha convergit build_plus en 5 iteracions!")
        sys.exit(1)

    slot0 = build_cpr_slot0(final_syms["_start"], final_syms["_g_mus_hold"], final_entries)
    final_packer.buf[0:SLOT_SIZE] = slot0
    out_cpr = os.path.join(PROJ, "bluesb_plus.cpr")
    write_cpr(bytes(final_packer.buf), out_cpr)
    used_kb = final_packer.cursor / 1024.0
    print("\nOK: bluesb_plus.cpr (%d KiB cartutx, %.1f KiB usats / 512 KiB, darrera pos=0x%05X)" % (
        ROM_SIZE // 1024, used_kb, final_packer.cursor))
    return out_cpr


if __name__ == "__main__":
    build_all(force=("--force" in sys.argv or "-f" in sys.argv))
