#!/usr/bin/env python3
"""
build_dandanator.py - Empaquetador de Blues Brothers CPC per a CPC Dandanator Mini (512 KiB ROM).

Reutilitza els paquets precompilats de nivells (.PAK / .ZX0) sense alterar cap
fitxer de bluesb.dsk ni obj/, generant tots els artefactes intermedis a obj/dandanator/
i la ROM final a bluesb_dandanator.rom (32 slots de 16 KiB = 524.288 bytes).
"""
import os
import re
import sys
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build  # noqa: E402
from ihx2bin import convert_ihx  # noqa: E402

ROM_SLOTS = 32
SLOT_SIZE = 16384
ROM_SIZE = ROM_SLOTS * SLOT_SIZE  # 524288 B

LVLCHS_MB_OFF = 0x1D00
LVLCHS_LEN = 862
TARGET_FDC_LEN = 785


def parse_disk_chs_lengths():
    """Llegeix les mides exactes de g_*_chs a src/disk_tables.h per mantenir
    ZERO delta d'adreces entre obj/bluesb.map i obj/dandanator/bluesb_ddn.map."""
    txt = open(os.path.join(PROJ, "src", "disk_tables.h"), "r").read()
    lens = {}
    for m in re.finditer(r"static const u8 g_([a-z0-9_]+)_chs\[(\d+)\]", txt):
        lens[m.group(1).upper()] = int(m.group(2))
    return lens


def parse_front_chs_lengths():
    txt = open(os.path.join(PROJ, "engine", "front_tables.h"), "r").read()
    lens = {}
    for m in re.finditer(r"static const u8 g_([a-z0-9_]+)_chs\[(\d+)\]", txt):
        lens[m.group(1).upper()] = int(m.group(2))
    return lens


class FlashPacker:
    """Empaqueta payloads raw a partir de l'Slot 1 (0x4000..0x7FFFF)."""

    def __init__(self):
        self.buf = bytearray(b"\xFF" * ROM_SIZE)
        self.cursor = SLOT_SIZE  # Slot 0 (0x0000..0x3FFF) reservat per boot+trampoli
        self.entries = {}        # name -> (slot, off_in_slot, payload_len, crc)

    def add(self, name, data):
        pos = self.cursor
        end = pos + len(data)
        if end > ROM_SIZE:
            print("[FATAL] Dandanator ROM overflow a %s (%d > %d)!" % (name, end, ROM_SIZE))
            sys.exit(1)
        self.buf[pos:end] = data
        slot = pos // SLOT_SIZE
        off = pos % SLOT_SIZE
        self.cursor = end
        crc = build.crc16_ccitt(data)
        self.entries[name] = (slot, off, len(data), crc)
        return self.entries[name]


def build_ddn_loader(ddn_dir, force=False):
    """Compila+enllaca engine/assets_ddn.s + obj/fdc.rel + obj/fdc_hold.rel
    a 0x8000 (mida <= 785 B, paddejat a 785 B per paritat amb g_len_fdc)."""
    obj = os.path.join(PROJ, "obj")
    src = os.path.join(PROJ, "engine", "assets_ddn.s")
    rel = os.path.join(ddn_dir, "assets_ddn.rel")
    if force or build.is_stale(rel, [src]):
        build.run([build.SDASZ80, "-plosgff", rel, src])
        build.mark_fresh(rel, [src])

    fdc_rel = os.path.join(obj, "fdc.rel")
    hold_rel = os.path.join(obj, "fdc_hold.rel")
    ihx = os.path.join(ddn_dir, "ddn_loader.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % build.FDC_BANK_BASE,
        "--data-loc", "0x%04X" % build.FDC_BANK_DATA,
        fdc_rel, rel, hold_rel, "-o", ihx,
    ])
    map_path = os.path.join(ddn_dir, "ddn_loader.map")
    syms = build.map_symbols(map_path)
    if syms.get("_fdc_load_file") != build.FDC_BANK_BASE:
        print("[FATAL] _fdc_load_file=0x%04X != 0x%04X" % (
            syms.get("_fdc_load_file", 0), build.FDC_BANK_BASE))
        sys.exit(1)
    bin_path = os.path.join(ddn_dir, "DDN_LOADER.BIN")
    mlen = build.image_length(map_path, build.FDC_BANK_BASE)
    convert_ihx(ihx, bin_path, start_addr=build.FDC_BANK_BASE, max_length=mlen)
    raw = open(bin_path, "rb").read()
    if len(raw) > TARGET_FDC_LEN:
        print("[FATAL] DDN_LOADER.BIN (%d B) > %d B!" % (len(raw), TARGET_FDC_LEN))
        sys.exit(1)
    padded = raw + b"\x00" * (TARGET_FDC_LEN - len(raw))
    open(bin_path, "wb").write(padded)
    print("DDN_LOADER: %d B codi+dades (paddejat a %d B)" % (len(raw), len(padded)))
    return padded


def build_musbank_ddn(ddn_dir, flash_entries):
    """Genera obj/dandanator/MUSBANK_DDN.BIN substituint el bloc LVLCHS
    (0x1D00..0x1D00+862) amb descriptors Dandanator (slot, off_lo, off_hi, 0)."""
    obj = os.path.join(PROJ, "obj")
    orig = open(os.path.join(obj, "MUSBANK.BIN"), "rb").read()
    assert len(orig) == LVLCHS_MB_OFF + LVLCHS_LEN + 162, len(orig)

    lvl_payload = bytearray(b"LV\x01\x06")
    lvl_pool = bytearray(6 * (56 + 40 + 32))
    for lvl in range(6):
        for typ, suffix, off_base in ((0, "WORLD", 0), (1, "ENEMI", 56), (2, "C1", 96)):
            name = "L%d%s" % (lvl + 1, suffix)
            if name in flash_entries:
                slot, foff, plen, crc = flash_entries[name]
                obytes = plen + 128
                scount = 2  # load_level_file copia n*2 = 4 bytes -> [slot, off_lo, off_hi, 0]
                lvl_payload += struct.pack("<HBH", obytes, scount, crc)
                poff = lvl * 128 + off_base
                lvl_pool[poff:poff + 4] = struct.pack("<BHB", slot, foff, 0)
            else:
                lvl_payload += struct.pack("<HBH", 0, 0, 0)
    lvl_payload += lvl_pool
    assert len(lvl_payload) == LVLCHS_LEN, len(lvl_payload)

    out_buf = bytearray(orig)
    out_buf[LVLCHS_MB_OFF:LVLCHS_MB_OFF + LVLCHS_LEN] = lvl_payload
    out_bytes = bytes(out_buf)
    open(os.path.join(ddn_dir, "MUSBANK_DDN.BIN"), "wb").write(out_bytes)
    return out_bytes


def gen_ddn_disk_tables(entries, dsk_chs_lens):
    """Genera obj/dandanator/ddn_disk_tables.h amb longituds identiques a disk_tables.h."""
    lines = ["#ifndef DISK_TABLES_H", "#define DISK_TABLES_H", '#include "fdc.h"', ""]
    for name8, _, _ in build.DATA_FILES:
        if name8 not in entries:
            print("[FATAL] Falta '%s' a FlashPacker!" % name8)
            sys.exit(1)
        slot, foff, plen, crc = entries[name8]
        if name8 in build.GAME_TABLE_SKIP:
            lines.append("#define CRC_%s 0x%04X" % (name8, crc))
            lines.append("")
            continue
        var = name8.lower()
        target_len = max(3, dsk_chs_lens.get(name8, 4))
        arr = [slot, foff & 0xFF, (foff >> 8) & 0xFF] + [0] * (target_len - 3)
        lines.append("static const u8 g_%s_chs[%d] = {" % (var, len(arr)))
        for i in range(0, len(arr), 12):
            lines.append("    " + ",".join("0x%02X" % b for b in arr[i:i + 12]) + ",")
        lines.append("};")
        lines.append("static const DiskFileDesc g_file_%s = { %d, 2, g_%s_chs };" % (
            var, plen + 128, var))
        lines.append("#define CRC_%s 0x%04X" % (name8, crc))
        if name8 in build.FRONT_TAGS:
            pal = open(os.path.join(PROJ, "assets", "bbdata", build.FRONT_FILES[name8] + ".PALHW"), "rb").read()
            lines.append("static const u8 g_pal_%s[16] = {%s};" % (
                var, ",".join("0x%02X" % b for b in pal)))
        lines.append("")
    lines.append("#endif")
    return "\n".join(lines) + "\n"


def gen_ddn_front_tables(entries, front_chs_lens):
    """Genera obj/dandanator/ddn_front_tables.h per FRONT_DDN."""
    lines = ["#ifndef FRONT_TABLES_H", "#define FRONT_TABLES_H", '#include "fdc.h"', ""]
    for name in ("MUSBANK", "FSPLASH", "FSELECT", "FMAP"):
        slot, foff, plen, crc = entries[name]
        var = name.lower()
        target_len = max(3, front_chs_lens.get(name, 4))
        arr = [slot, foff & 0xFF, (foff >> 8) & 0xFF] + [0] * (target_len - 3)
        lines.append("static const u8 g_%s_chs[%d] = {" % (var, len(arr)))
        for i in range(0, len(arr), 12):
            lines.append("    " + ",".join("0x%02X" % b for b in arr[i:i + 12]) + ",")
        lines.append("};")
        lines.append("static const DiskFileDesc g_file_%s = { %d, 2, g_%s_chs };" % (
            var, plen + 128, var))
        lines.append("#define CRC_%s 0x%04X" % (name, crc))
        if name in build.FRONT_TAGS:
            pal = open(os.path.join(PROJ, "assets", "bbdata", build.FRONT_FILES[name] + ".PALHW"), "rb").read()
            lines.append("static const u8 g_pal_%s[16] = {%s};" % (
                var, ",".join("0x%02X" % b for b in pal)))
        lines.append("")
    lines.append("#endif")
    return "\n".join(lines) + "\n"


def build_front_ddn(ddn_dir, front_ext_s, force=False):
    """Compila+enllaca engine/front.c amb DANDANATOR_BUILD -> FRONT_DDN.BIN."""
    obj = os.path.join(PROJ, "obj")
    src = os.path.join(PROJ, build.FRONT_C_SOURCE)
    rel = os.path.join(ddn_dir, "front_ddn.rel")
    hdrs = [os.path.join(PROJ, "engine", "cpctelera.h"),
            os.path.join(PROJ, "engine", "fdc.h"),
            os.path.join(PROJ, "engine", "front.h"),
            os.path.join(ddn_dir, "ddn_front_tables.h")]
    if force or build.is_stale(rel, [src] + hdrs):
        build.run([build.SDCC, "-DDANDANATOR_BUILD", "-I" + ddn_dir] +
                  build.INCLUDES + build.CFLAGS + ["-c", src, "-o", rel])
        build.mark_fresh(rel, [src] + hdrs)

    fext_rel = os.path.join(ddn_dir, "ddn_front_ext.rel")
    build.run([build.SDASZ80, "-plosgff", fext_rel, front_ext_s])

    ftab_rel = os.path.join(obj, "front_table.rel")
    zx0_rel = os.path.join(obj, "zx0_decompress.rel")
    ihx = os.path.join(ddn_dir, "front_ddn.ihx")
    build.run([
        build.SDCC, "-mz80", "--no-std-crt0",
        "--code-loc", "0x%04X" % build.FRONT_BASE,
        "--data-loc", "0x%04X" % build.FRONT_DATA,
        ftab_rel, rel, zx0_rel, fext_rel, "-o", ihx,
    ])
    map_path = os.path.join(ddn_dir, "front_ddn.map")
    bin_path = os.path.join(ddn_dir, "FRONT_DDN.BIN")
    mlen = build.image_length(map_path, build.FRONT_BASE)
    if mlen > build.FRONT_MAXLEN:
        print("[FATAL] FRONT_DDN.BIN (%d B) > %d B!" % (mlen, build.FRONT_MAXLEN))
        sys.exit(1)
    convert_ihx(ihx, bin_path, start_addr=build.FRONT_BASE, max_length=mlen)
    raw = open(bin_path, "rb").read()
    print("FRONT_DDN: %d B (max %d B)" % (len(raw), build.FRONT_MAXLEN))
    return raw


def build_game_ddn(ddn_dir, force=False, debug=False):
    """Compila src/main.c amb -DDANDANATOR_BUILD i enllaca GAME_DDN.BIN
    reutilitzant els altres .rel d'obj/."""
    obj = os.path.join(PROJ, "obj")
    objs = []
    for rel_src in build.ASM_SOURCES:
        if rel_src in build.GAME_LINK_SKIP:
            continue
        objs.append(os.path.join(obj, os.path.splitext(os.path.basename(rel_src))[0] + ".rel"))
    for rel_src in build.C_SOURCES:
        if rel_src in build.GAME_LINK_SKIP:
            continue
        if rel_src == "src/main.c":
            src = os.path.join(PROJ, rel_src)
            rel = os.path.join(ddn_dir, "main_ddn.rel")
            hdrs = [os.path.join(PROJ, h) for h in build.C_HEADERS["src/main.c"]
                    if h != "src/disk_tables.h"] + [os.path.join(ddn_dir, "ddn_disk_tables.h")]
            extra_defs = ["-DDANDANATOR_BUILD"] + (["-DDEBUG_LEVEL_SELECT"] if debug else [])
            if force or build.is_stale(rel, [src] + hdrs):
                build.run([build.SDCC] + extra_defs + ["-I" + ddn_dir] +
                          build.INCLUDES + build.CFLAGS + ["-c", src, "-o", rel])
                build.mark_fresh(rel, [src] + hdrs)
            objs.append(rel)
        else:
            objs.append(os.path.join(obj, os.path.splitext(os.path.basename(rel_src))[0] + ".rel"))
    for eq in ("mus_ext.rel", "hud_ext.rel", "enemy_ext.rel"):
        objs.append(os.path.join(obj, eq))

    ihx = os.path.join(ddn_dir, "bluesb_ddn.ihx")
    linkargs = list(build.LINKARGS)
    if debug and "0x3820" in linkargs:
        linkargs[linkargs.index("0x3820")] = "0x3858"
    build.run([build.SDCC] + linkargs + objs + ["-o", ihx])
    map_path = os.path.join(ddn_dir, "bluesb_ddn.map")
    bin_path = os.path.join(ddn_dir, "GAME_DDN.BIN")
    mlen = build.image_length(map_path, 0x0100)
    convert_ihx(ihx, bin_path, start_addr=0x0100, max_length=mlen)

    # Verifica 0 drift contra obj/bluesb.map per a tots els simbols clau
    dsk_syms = build.map_symbols(os.path.join(obj, build.PROGNAME + ".map"))
    ddn_syms = build.map_symbols(map_path)
    check_names = (
        "_start", "_main", "_g_mus_hold", "_g_bank", "_s_lv", "_g_ticks",
        "_fdc_load_file", "_fdc_motor_off", "_mus_init", "_mus_play", "_mus_stop",
        "_g_player_choice", "_g_map_level", "_g_boot_spin",
    )
    diffs = []
    for sym in check_names:
        if dsk_syms.get(sym) != ddn_syms.get(sym):
            diffs.append("%s: DSK=0x%04X vs DDN=0x%04X" % (
                sym, dsk_syms.get(sym, -1), ddn_syms.get(sym, -1)))
    if diffs:
        print("[FATAL] Deriva de simbols vs obj/bluesb.map: " + ", ".join(diffs))
        sys.exit(1)

    raw = open(bin_path, "rb").read()
    print("GAME_DDN: %d B (entry=_start=0x%04X, 0 deriva vs bluesb.map)" % (
        len(raw), ddn_syms["_start"]))
    return raw, ddn_syms


def write_front_ext_for_ddn(ddn_dir, ddn_syms):
    """Copia obj/front_ext.s substituint els simbols residents des de ddn_syms."""
    src_txt = open(os.path.join(PROJ, "obj", "front_ext.s"), "r").read()
    out_lines = []
    for line in src_txt.splitlines():
        m = re.match(r"^(_\w+)\s*=\s*0x([0-9A-Fa-f]+)\s*$", line.strip())
        if m and m.group(1) in ddn_syms:
            out_lines.append("%s = 0x%04X" % (m.group(1), ddn_syms[m.group(1)]))
        else:
            out_lines.append(line)
    out_path = os.path.join(ddn_dir, "ddn_front_ext.s")
    open(out_path, "w").write("\n".join(out_lines) + "\n")
    return out_path


def write_boot_equ(ddn_dir, tramp_len, game_start, hold_addr, entries):
    lines = ["    .module ddn_boot_equ"]
    pairs = [
        ("DDN_TRAMP_LEN", tramp_len),
        ("GAME_START", game_start),
        ("MUS_HOLD_ADDR", hold_addr),
        ("DDN_GAME_SLOT", entries["GAME"][0]),
        ("DDN_GAME_SRC", 0xC000 + entries["GAME"][1]),
        ("DDN_GAME_LEN", entries["GAME"][2]),
        ("DDN_LOADER_SLOT", entries["FDC"][0]),
        ("DDN_LOADER_SRC", 0xC000 + entries["FDC"][1]),
        ("DDN_LOADER_LEN", entries["FDC"][2]),
        ("DDN_FRONT_SLOT", entries["FRONT"][0]),
        ("DDN_FRONT_SRC", 0xC000 + entries["FRONT"][1]),
        ("DDN_FRONT_LEN", entries["FRONT"][2]),
    ]
    for name, val in pairs:
        lines.append("    .globl %s" % name)
        lines.append("%s = 0x%04X" % (name, val))
    path = os.path.join(ddn_dir, "ddn_boot_equ.s")
    open(path, "w").write("\n".join(lines) + "\n")
    return path


def build_slot0_boot(ddn_dir, game_start, hold_addr, entries):
    """Assembla+enllaca engine/ddn_tramp.s (0xB000) i engine/ddn_boot.s (0x0000)."""
    tramp_src = os.path.join(PROJ, "engine", "ddn_tramp.s")
    boot_src = os.path.join(PROJ, "engine", "ddn_boot.s")
    tramp_rel = os.path.join(ddn_dir, "ddn_tramp.rel")
    boot_rel = os.path.join(ddn_dir, "ddn_boot.rel")
    equ_rel = os.path.join(ddn_dir, "ddn_boot_equ.rel")

    # Pass 1: ddn_tramp (no depen de DDN_TRAMP_LEN)
    equ_s = write_boot_equ(ddn_dir, 0, game_start, hold_addr, entries)
    build.run([build.SDASZ80, "-plosgff", equ_rel, equ_s])
    build.run([build.SDASZ80, "-plosgff", tramp_rel, tramp_src])
    tramp_ihx = os.path.join(ddn_dir, "ddn_tramp.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0", "--code-loc", "0xB000",
               "--data-loc", "0xBFF0", tramp_rel, equ_rel, "-o", tramp_ihx])
    tramp_map = os.path.join(ddn_dir, "ddn_tramp.map")
    tramp_bin_path = os.path.join(ddn_dir, "ddn_tramp.bin")
    cs, cl = build.map_area(tramp_map, "CODE")
    tramp_mlen = (cs + cl) - 0xB000
    convert_ihx(tramp_ihx, tramp_bin_path, start_addr=0xB000, max_length=tramp_mlen)
    tramp_raw = open(tramp_bin_path, "rb").read()
    assert 0 < len(tramp_raw) <= 0x3F00, len(tramp_raw)

    # Pass 2: ddn_boot amb DDN_TRAMP_LEN exacte
    equ_s = write_boot_equ(ddn_dir, len(tramp_raw), game_start, hold_addr, entries)
    build.run([build.SDASZ80, "-plosgff", equ_rel, equ_s])
    build.run([build.SDASZ80, "-plosgff", boot_rel, boot_src])
    boot_ihx = os.path.join(ddn_dir, "ddn_boot.ihx")
    build.run([build.SDCC, "-mz80", "--no-std-crt0", "--code-loc", "0x0000",
               "--data-loc", "0xBFF8", boot_rel, equ_rel, "-o", boot_ihx])
    boot_map = os.path.join(ddn_dir, "ddn_boot.map")
    boot_bin_path = os.path.join(ddn_dir, "ddn_boot.bin")
    cs, cl = build.map_area(boot_map, "CODE")
    boot_mlen = (cs + cl)
    convert_ihx(boot_ihx, boot_bin_path, start_addr=0x0000, max_length=boot_mlen)
    boot_raw = open(boot_bin_path, "rb").read()
    assert 0 < len(boot_raw) <= 0x0100, (
        "ddn_boot.bin (%d B) supera 0x0100!" % len(boot_raw))
    print("BOOT Slot 0: ddn_boot=%d B @ 0x0000, ddn_tramp=%d B @ 0x0100 (run 0xB000)" % (
        len(boot_raw), len(tramp_raw)))
    return boot_raw, tramp_raw


def check_fdfdfd_guards(bins):
    """Comprova que cap binari contingui sequencies \xFD\xFD\xFD accidentals
    que puguin disparar ordres Dandanator mentre config_2 bit 5 == 0."""
    pat = b"\xFD\xFD\xFD"
    for label, data, expected_max in bins:
        cnt = 0
        idx = 0
        offs = []
        while True:
            pos = data.find(pat, idx)
            if pos < 0:
                break
            cnt += 1
            offs.append("0x%04X" % pos)
            idx = pos + 1
        if cnt > expected_max:
            print("[FATAL] Sequencies 0xFDFDFD a %s: trobades %d (max esperat %d) a %s" % (
                label, cnt, expected_max, offs))
            sys.exit(1)
        print("GUARD 0xFDFDFD %-14s: %d / %d OK" % (label, cnt, expected_max))


def build_all(force=False, debug=False):
    ddn_dir = os.path.join(PROJ, "obj", "dandanator")
    os.makedirs(ddn_dir, exist_ok=True)
    obj = os.path.join(PROJ, "obj")
    mode_file = os.path.join(ddn_dir, "build_mode.txt")
    want_mode = "debug" if debug else "release"
    prev_mode = open(mode_file).read().strip() if os.path.isfile(mode_file) else None
    if prev_mode != want_mode:
        main_ddn_rel = os.path.join(ddn_dir, "main_ddn.rel")
        if os.path.isfile(main_ddn_rel):
            os.remove(main_ddn_rel)
        open(mode_file, "w").write(want_mode)

    # Assegura prerequisits (.ZX0 / .PAK / obj/bluesb.map / obj/*.rel)
    need_files = [
        os.path.join(obj, "bluesb.map"),
        os.path.join(obj, "MUSBANK.BIN"),
        os.path.join(obj, "FRONT.BIN"),
        os.path.join(obj, "front_ext.s"),
    ]
    if any(not os.path.exists(p) for p in need_files):
        print("[DANDANATOR] Falten artefactes base a obj/: executant build base primer...")
        build.main()

    dsk_chs_lens = parse_disk_chs_lengths()
    front_chs_lens = parse_front_chs_lengths()

    packer = FlashPacker()

    # 1. Fitxers de mida fixa (excloent FDC, FRONT, MUSBANK)
    for name8, _, path in build.DATA_FILES:
        if name8 in ("FDC", "FRONT", "MUSBANK"):
            continue
        packer.add(name8, open(path, "rb").read())

    # 2. MUSBANK_DDN.BIN (LVLCHS actualitzat amb slots/offsets de L1..L6 ja coneguts!)
    musbank_bytes = build_musbank_ddn(ddn_dir, packer.entries)
    packer.add("MUSBANK", musbank_bytes)

    # 3. DDN_LOADER.BIN (mida fixa 785 B)
    loader_bytes = build_ddn_loader(ddn_dir, force=force)
    packer.add("FDC", loader_bytes)

    # 4. FRONT_DDN.BIN (usa ddn_front_tables + symbols residents; no depen de GAME posicio)
    fhdr_txt = gen_ddn_front_tables(packer.entries, front_chs_lens)
    fhdr_path = os.path.join(ddn_dir, "ddn_front_tables.h")
    if not os.path.exists(fhdr_path) or open(fhdr_path).read() != fhdr_txt:
        open(fhdr_path, "w").write(fhdr_txt)
    dsk_syms = build.map_symbols(os.path.join(obj, build.PROGNAME + ".map"))
    fext_s = write_front_ext_for_ddn(ddn_dir, dsk_syms)
    front_bytes = build_front_ddn(ddn_dir, fext_s, force=force)
    packer.add("FRONT", front_bytes)

    # 5. GAME_DDN.BIN (usa ddn_disk_tables amb padding == disk_tables -> 0 deriva vs bluesb.map!)
    dhdr_txt = gen_ddn_disk_tables(packer.entries, dsk_chs_lens)
    dhdr_path = os.path.join(ddn_dir, "ddn_disk_tables.h")
    if not os.path.exists(dhdr_path) or open(dhdr_path).read() != dhdr_txt:
        open(dhdr_path, "w").write(dhdr_txt)
    game_bytes, ddn_syms = build_game_ddn(ddn_dir, force=force, debug=debug)
    packer.add("GAME", game_bytes)

    # 6. Slot 0 boot + trampoli
    boot_raw, tramp_raw = build_slot0_boot(
        ddn_dir, ddn_syms["_start"], ddn_syms["_g_mus_hold"], packer.entries)
    packer.buf[0:len(boot_raw)] = boot_raw
    packer.buf[0x0100:0x0100 + len(tramp_raw)] = tramp_raw

    # Guard rail anti-triggers accidentals
    check_fdfdfd_guards([
        ("ddn_boot.bin", boot_raw, 0),
        ("ddn_tramp.bin", tramp_raw, 5),
        ("DDN_LOADER.BIN", loader_bytes, 2),
        ("FRONT_DDN.BIN", front_bytes, 0),
        ("GAME_DDN.BIN", game_bytes, 0),
    ])

    # Escriptura atomica de bluesb_dandanator.rom (o _debug.rom)
    rom_name = "bluesb_dandanator_debug.rom" if debug else "bluesb_dandanator.rom"
    rom_path = os.path.join(PROJ, rom_name)
    tmp_path = rom_path + ".tmp"
    open(tmp_path, "wb").write(bytes(packer.buf))
    if os.path.exists(rom_path):
        os.remove(rom_path)
    os.replace(tmp_path, rom_path)

    used_slots = (packer.cursor + SLOT_SIZE - 1) // SLOT_SIZE
    print("\n=== DANDANATOR ROM MAP ===")
    print("  %-10s slot  0  off 0x0000  (%d + %d B boot/tramp)" % ("BOOT", len(boot_raw), len(tramp_raw)))
    for k, (sl, of, ln, cr) in packer.entries.items():
        print("  %-10s slot %2d  off 0x%04X  len %5d B  crc 0x%04X" % (k, sl, of, ln, cr))
    print("ROM: %s (%d B, %d/%d slots usats, %d KiB lliures)" % (
        rom_path, ROM_SIZE, used_slots, ROM_SLOTS, (ROM_SLOTS - used_slots) * 16))
    return rom_path


def main():
    force = "-f" in sys.argv or "--force" in sys.argv
    debug = "--debug" in sys.argv
    build_all(force=force, debug=debug)


if __name__ == "__main__":
    main()
