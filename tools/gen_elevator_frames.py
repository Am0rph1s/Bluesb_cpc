#!/usr/bin/env python3
"""Convert the Magasin lift (ENEMI1.SQV frame 0) to CPC Mode 0.

NOTA (criteri Amiga): el DOS anima l'ascensor alternant dos frames
(l'ENEMI1.SQV 0 i 1: son la mateixa peça amb diferent fase de la banda
del motor, pen 11/pen 4). A la versio Amiga el grafic es identic pero
SENSE cap animacio. Aqui exportem NOMES el frame 0 (estalvia 224 B al
banc C0 i treu l'swap per frame de moving_bank.c). Es una desviacio
deliberada respecte al DOS, documentada a ESTAT.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "bbdata"))
sys.path.insert(0, HERE)

from sprites import load_sqv_frames  # noqa: E402
from gen_extra_frames import encode_pair, dos_to_cpc_pen  # noqa: E402

SQV = os.path.join(PROJ, "assets", "bbdata", "ENEMI1.SQV")
OUT = os.path.join(PROJ, "src", "elevator_frames.h")
OUT_BIN = os.path.join(PROJ, "assets", "bbdata", "ELEV.BIN")


# Grid explicit 16x14 Mode 0 fidel a ENEMI1.SQV[0] amb la paleta real de L1:
#   0=Bright White, 2=Gray, 4=Blue, 5=Pastel Yellow, 6=Pastel Cyan,
#   8=Sky Blue, 11=Black, 13=Red, None=transparent.
L1_ELEV_GRID = [
    [None] + [11] * 14 + [None],
    [11] + [0] * 14 + [11],
    [11] + [6] * 14 + [11],
    [11] + [2] * 14 + [11],
    [11, 5, 5, 11, 11, 5, 5, 11, 11, 5, 5, 11, 11, 5, 5, 11],
    [11, 11, 5, 5, 11, 11, 5, 5, 11, 11, 5, 5, 11, 11, 5, 11],
    [11, 11, 0, 5, 11, 11, 0, 5, 11, 11, 0, 5, 11, 11, 0, 11],
    [11] * 16,
    [11, 4, 11, 4, 11, 4, 11, 13, 13, 11, 4, 11, 4, 11, 4, 11],
    [11, 8, 11, 8, 11, 8, 11, 13, 13, 11, 8, 11, 8, 11, 8, 11],
    [11, 6, 11, 6, 11, 6, 11, 0, 0, 11, 6, 11, 6, 11, 6, 11],
    [11, 6, 11, 6, 11, 6, 11, 6, 6, 11, 6, 11, 6, 11, 6, 11],
    [11, 8, 11, 8, 11, 8, 11, 13, 13, 11, 8, 11, 8, 11, 8, 11],
    [11, 4, 11, 4, 11, 4, 11, 13, 13, 11, 4, 11, 4, 11, 4, 11],
]


def build_lift_frame():
    data = bytearray()
    for row in L1_ELEV_GRID:
        assert len(row) == 16
        for bx in range(8):
            inv_mask, image = encode_pair(row[bx * 2], row[bx * 2 + 1])
            data.extend((inv_mask, image))
    return bytes(data)


def main():
    converted = [build_lift_frame()]          # criteri Amiga: 1 sol frame
    lines = [
        "#ifndef ELEVATOR_FRAMES_H",
        "#define ELEVATOR_FRAMES_H",
        "",
        '#include "cpctelera.h"',
        "",
        "#define ELEVATOR_SPR_W_BYTES 8",
        "#define ELEVATOR_SPR_H 14",
        "",
    ]
    for frame_no, data in enumerate(converted):
        lines.append("static const u8 g_elevator_frame_%d[%d] = {" %
                     (frame_no, len(data)))
        for i in range(0, len(data), 12):
            lines.append("    " + ",".join("0x%02X" % b
                                           for b in data[i:i + 12]) + ",")
        lines.extend(("};", ""))
    lines.extend(("#endif", ""))
    with open(OUT, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines))
    print("Generated %s" % OUT)

    raw_bin = converted[0]
    assert len(raw_bin) == 224
    with open(OUT_BIN, "wb") as f:
        f.write(raw_bin)
    print("Generated %s (%d bytes)" % (OUT_BIN, len(raw_bin)))


if __name__ == "__main__":
    main()
