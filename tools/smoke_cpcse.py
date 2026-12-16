"""Boot the DSK in CPCSyntaxError and compare two level-one runs."""
from pathlib import Path
import struct
import subprocess

from smoke_test import symbols

ROOT = Path(__file__).resolve().parents[1]
EMU = ROOT / "tools/CPCSyntaxError-win64-v0.22.0/cpcse.exe"


def boot(name, controls=None):
    base = Path("obj") / name
    script = "sobj/l1_boot.bmp;kSpace;w150;sobj/l1_select.bmp;kSpace;w130"
    if controls:
        script += ";kSpace;w1500;" + controls + ";w10"
    subprocess.run([EMU, "--model", "cpc6128", "--disk", "bluesb.dsk",
                    "--type", 'RUN"BLUESB\n', "--frames", "2800",
                    "--mouse", script, "--shot", base.with_suffix(".bmp"),
                    "--savesna", base.with_suffix(".sna")],
                   cwd=ROOT, check=True, timeout=60)
    sna = (ROOT / base.with_suffix(".sna")).read_bytes()
    ram = sna[256:]
    if not controls:
        expected = bytearray((ROOT / "assets/bbdata/MAP.BIN").read_bytes())
        note = (ROOT / "assets/bbdata/MAPSTICK.BIN").read_bytes()
        for r in range(34):
            y = 136 + r
            for col in range(16):
                dst = (y % 8) * 2048 + (y // 8) * 80 + 56 + col
                src = r * 32 + col * 2
                expected[dst] = (expected[dst] & note[src]) | note[src+1]
        diff = [i for i, b in enumerate(expected) if ram[0xC000+i] != b]
        assert not diff, f"Map differs at {len(diff)} bytes, first {diff[:5]}"
        print("Map and note match VRAM")
        return
    syms = symbols()
    lv = syms["_s_lv"]
    x = struct.unpack_from("<h", ram, syms["_s_px8"])[0]
    y = struct.unpack_from("<h", ram, syms["_s_py8"])[0]
    print(f"{name}: PC={int.from_bytes(sna[35:37], 'little'):04X} "
          f"magic={ram[lv]:02X} level={ram[lv+13]} x8={x} y8={y}")
    assert ram[lv] == 0xB0 and ram[lv+13] == 0 and y > 0
    return x


if __name__ == "__main__":
    boot("l1_map")
    idle = boot("l1_idle", "w32")
    moved = boot("l1_right", "j8,32")
    assert moved > idle, "Player did not move right"
