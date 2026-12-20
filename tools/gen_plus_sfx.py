#!/usr/bin/env python3
"""
gen_plus_sfx.py - Generador d'efectes de so DMA ASIC (Canal 0, PSG Canal C) per a CPC Plus / GX4000.

Escriu assets/plus/SFX_P.BIN (<= 1792 B):
  - Bytes 0..43 : taula d'11 entrades x 4 B: (u16 addr_ram_base_parell, u8 prescaler, u8 flags)
                  flags: bits 4..0 = durada en frames a 50 Hz (bloqueig canal C a PLY_AKG),
                         bit 5 (0x20) = 1 si to pur (sense soroll), 0 si to + soroll.
  - Streams DMA : seqüencies de comandes 16-bit LE (LOAD 0x0Rvv, PAUSE 0x1NNN, STOP 0x4020)
                  copiades a RAM base 0xC100..0xC7FF sota la Upper ROM.
"""
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT_DIR = os.path.join(PROJ, "assets", "plus")
OUT_BIN = os.path.join(OUT_DIR, "SFX_P.BIN")

SFX_RAM_BASE = 0xC100
SFX_MAX_BYTES = 1792  # 0xC100..0xC7FF

R_TONE_C_LO = 4
R_TONE_C_HI = 5
R_NOISE = 6
R_VOL_C = 10


def dma_load(reg, val):
    return bytes((val & 0xFF, reg & 0x0F))


def dma_pause(ticks):
    assert 1 <= ticks <= 4095, ticks
    return bytes((ticks & 0xFF, 0x10 | ((ticks >> 8) & 0x0F)))


def dma_stop():
    return bytes((0x20, 0x40))


def tone_words(period):
    p = max(1, min(4095, int(period)))
    return dma_load(R_TONE_C_LO, p & 0xFF) + dma_load(R_TONE_C_HI, (p >> 8) & 0x0F)


def end_sfx():
    # Silencia canal C; R7 es restaura netament per PLY_AKG en acabar els frames
    return dma_load(R_VOL_C, 0) + dma_stop()


def build_sfx_streams():
    # Prescaler 15 -> 16 scanlines (~1.024 ms/tick a 15.625 kHz)
    # AY-3-8912 a 1 MHz: freq = 62500 / period (C5=119, E5=95, G5=80, B5=63, C6=60, E6=47)
    P = 15
    TONE_ONLY = 0x20
    TONE_NOISE = 0x00

    # 0: SFX_JUMP (DOS SOUND_4) - sweep ascendent arcade 260 Hz -> 920 Hz (~100 ms)
    s_jump = bytearray()
    for i in range(16):
        per = 240 - i * 11
        vol = 15 if i < 12 else max(5, 15 - (i - 11) * 3)
        s_jump += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(6)
    s_jump += end_sfx()

    # 1: SFX_SPRING (DOS SOUND_16) - rebot elastic agut (~180 ms)
    s_spring = bytearray()
    for i in range(22):
        per = 310 - i * 11 + (28 if (i & 2) else -20)
        vol = 15 if i < 16 else max(4, 15 - (i - 15) * 2)
        s_spring += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(8)
    s_spring += end_sfx()

    # 2: SFX_BONK (DOS SOUND_14) - cop al cap comic + soroll curt (~80 ms)
    s_bonk = bytearray(dma_load(R_NOISE, 18))
    for i in range(8):
        per = 220 + i * 42
        vol = max(2, 15 - i * 2)
        s_bonk += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(10)
    s_bonk += end_sfx()

    # 3: SFX_GRAB (DOS SOUND_5) - agafar caixa agil (~75 ms)
    s_grab = bytearray()
    for per, vol, t in ((142, 15, 24), (95, 15, 28), (75, 10, 22)):
        s_grab += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(t)
    s_grab += end_sfx()

    # 4: SFX_THROW (DOS SOUND_3) - llancar caixa descendent (~110 ms)
    s_throw = bytearray(dma_load(R_NOISE, 8))
    for i in range(12):
        per = 85 + i * 17
        vol = 15 if i < 8 else max(4, 15 - (i - 7) * 3)
        s_throw += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(9)
    s_throw += end_sfx()

    # 5: SFX_VINYL (DOS SOUND_6/7) - moneda / vinil brillant B5 -> E6 (~155 ms)
    s_vinyl = bytearray()
    s_vinyl += tone_words(63) + dma_load(R_VOL_C, 15) + dma_pause(45)
    s_vinyl += tone_words(47) + dma_load(R_VOL_C, 15) + dma_pause(70)
    s_vinyl += tone_words(47) + dma_load(R_VOL_C, 9) + dma_pause(40)
    s_vinyl += end_sfx()

    # 6: SFX_BAD (DOS SOUND_8) - penalitzacio / ball descendent (~180 ms)
    s_bad = bytearray()
    for per, vol, t in ((190, 15, 45), (225, 15, 45), (268, 14, 45), (318, 10, 45)):
        s_bad += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(t)
    s_bad += end_sfx()

    # 7: SFX_HURT (DOS SOUND_11) - dany greu amb soroll (~190 ms)
    s_hurt = bytearray(dma_load(R_NOISE, 24))
    for i in range(16):
        per = 300 + i * 35
        vol = 15 if i < 10 else max(3, 15 - (i - 9) * 2)
        s_hurt += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(11)
    s_hurt += end_sfx()

    # 8: SFX_POWERUP (DOS SOUND_12) - arpegi major C5-E5-G5-C6 (~250 ms)
    s_powerup = bytearray()
    for per, vol, t in ((119, 15, 55), (95, 15, 55), (80, 15, 55), (60, 15, 85)):
        s_powerup += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(t)
    s_powerup += end_sfx()

    # 9: SFX_COMPLETE (DOS SOUND_13) - fanfarria 6 notes (~435 ms)
    s_complete = bytearray()
    for per, vol, t in (
        (119, 15, 60), (95, 15, 60), (80, 15, 60),
        (60, 15, 90), (80, 15, 55), (60, 15, 110),
    ):
        s_complete += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(t)
    s_complete += end_sfx()

    # 10: SFX_DOOR (DOS SOUND_15) - toc de porta curt (~95 ms)
    s_door = bytearray()
    for per, vol, t in ((180, 15, 28), (280, 12, 30), (130, 14, 36)):
        s_door += tone_words(per) + dma_load(R_VOL_C, vol) + dma_pause(t)
    s_door += end_sfx()

    return [
        ("SFX_JUMP",     P, TONE_ONLY | 6,  bytes(s_jump)),
        ("SFX_SPRING",   P, TONE_ONLY | 10, bytes(s_spring)),
        ("SFX_BONK",     P, TONE_NOISE | 5, bytes(s_bonk)),
        ("SFX_GRAB",     P, TONE_ONLY | 5,  bytes(s_grab)),
        ("SFX_THROW",    P, TONE_NOISE | 6, bytes(s_throw)),
        ("SFX_VINYL",    P, TONE_ONLY | 9,  bytes(s_vinyl)),
        ("SFX_BAD",      P, TONE_ONLY | 10, bytes(s_bad)),
        ("SFX_HURT",     P, TONE_NOISE | 10, bytes(s_hurt)),
        ("SFX_POWERUP",  P, TONE_ONLY | 14, bytes(s_powerup)),
        ("SFX_COMPLETE", P, TONE_ONLY | 23, bytes(s_complete)),
        ("SFX_DOOR",     P, TONE_ONLY | 6,  bytes(s_door)),
    ]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sfx_list = build_sfx_streams()
    header_size = len(sfx_list) * 4  # 44 B (ja parell!)

    body = bytearray()
    entries = []
    for name, presc, flags, stream in sfx_list:
        assert len(stream) % 2 == 0, name
        addr = SFX_RAM_BASE + header_size + len(body)
        assert addr % 2 == 0
        entries.append((addr, presc, flags))
        body += stream

    header = bytearray()
    for addr, presc, flags in entries:
        header += struct.pack("<HBB", addr, presc, flags)

    blob = bytes(header) + bytes(body)
    assert len(blob) <= SFX_MAX_BYTES, f"SFX_P.BIN overflow: {len(blob)} > {SFX_MAX_BYTES}"
    with open(OUT_BIN, "wb") as f:
        f.write(blob)
    print(f"SFX_P.BIN: {len(blob)} B / {SFX_MAX_BYTES} B ({len(sfx_list)} efectes DMA)")
    return blob


if __name__ == "__main__":
    main()
