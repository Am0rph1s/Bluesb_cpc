#!/usr/bin/env python3
"""Convert the Concert stage lift (ENEMI6.SQV frame 14) to CPC Mode 0.

ENEMI6.SQV frame 14 is 32x14 DOS px -> 16x14 Mode 0 px (112 B).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "bbdata"))
sys.path.insert(0, HERE)

from sprites import load_sqv_frames  # noqa: E402
from gen_extra_frames import encode_pair, dos_to_cpc_pen  # noqa: E402

SQV = os.path.join(PROJ, "assets", "bbdata", "ENEMI6.SQV")
OUT_BIN = os.path.join(PROJ, "assets", "bbdata", "LIFT6.BIN")


# Grid explicit 16x14 Mode 0 fidel a ENEMI6.SQV[14] amb la paleta real de L6:
#   0=Bright White, 3=Sky Blue, 4=Blue, 7=Pastel Cyan, 8=Cyan, 11=Black, 13=Bright Red, None=transparent.
L6_LIFT_GRID = [
    [None] + [11] * 14 + [None],
    [11] + [0] * 14 + [11],
    [11] + [7] * 14 + [11],
    [11, 8, 0, 8, 8, 8, 0, 8, 8, 0, 8, 8, 8, 0, 8, 11],
    [11, 8, 11, 8, 8, 8, 11, 8, 8, 11, 8, 8, 8, 11, 8, 11],
    [11, 8, 7, 8, 8, 8, 7, 8, 8, 7, 8, 8, 8, 7, 8, 11],
    [11] + [7] * 14 + [11],
    [11] + [4] * 14 + [11],
] + [[None, 11, 3, 11, 13, 11, 3, 11, 11, 13, 11, 3, 11, 13, 11, None] for _ in range(6)]


def build_lift_frame():
    data = bytearray()
    for row in L6_LIFT_GRID:
        assert len(row) == 16
        for bx in range(8):
            inv_mask, image = encode_pair(row[bx * 2], row[bx * 2 + 1])
            data.extend((inv_mask, image))
    return bytes(data)


def main():
    bin_data = build_lift_frame()
    assert len(bin_data) == 224, len(bin_data)
    with open(OUT_BIN, "wb") as f:
        f.write(bin_data)
    print("Exported %s (%d bytes)" % (OUT_BIN, len(bin_data)))


if __name__ == "__main__":
    main()
