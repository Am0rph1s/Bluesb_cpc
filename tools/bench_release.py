"""CPCSyntaxError 0.22.0. Compare release snapshots without changing the game.

Supported layouts: classic-sfx 72c562f (DSK or ROM), dandanator c7b5190.
See docs/PERF_RELEASE.md. Probes and experimental Z80 instructions are applied
to disposable copies of a running level only. Never save them as a release.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EMU = ROOT / "tools/CPCSyntaxError-win64-v0.22.0/cpcse.exe"
HEX = bytes.fromhex
CANARY = HEX("55 aa") * 8
MODES = ("base", "tile", "ldi", "filter", "both", "tilefilter", "all", "trim", "full")
# Both builds have the same C6 code layout. Several resident globals move by 1 B.
LAYOUT = {
    0x3739: (0, "63fdf1d534d5f6a43ecf98f69c1e31344324fbf2f626e75b4af113f31b97e488"),
    0x3677: (1, "e9a1a6fb002ad01ad228d89c04190bd5bb3fcb87acdef6086d39eba591c53783"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def word(n):
    return struct.pack("<H", n)


def instrument(sna, mode, frames):
    require(len(sna) == 256 + 131072 and sna.startswith(b"MV - SNA"), "Need a raw 128 KiB CPC SNA")
    ram = bytearray(sna[256:])
    pc = ram.find(HEX("cd c2 03 21"), 0x100, 0x3800)
    require(pc in LAYOUT, "Unsupported main loop")
    shift, digest = LAYOUT[pc]
    lv = 0x3C4B - shift
    level = ram[lv + 13] + 1
    require(ram[lv] == 0xB0 and 1 <= level <= 6, "Not in a level")
    require(ram[0x3D80:0x3D90] == CANARY, "Bad initial stack canary")
    require(not any(ram[0x50:0x100]), "Low RAM in use")
    require(ram[pc+20:pc+23] == b"\x32" + word(0x3D09-shift), "Unexpected timing code")
    # Replace LD (last_ticks),A immediately after both VSYNC waits. Perform
    # that same store, then log A into the next byte. Stop with DI/HALT after
    # the specified number of intervals. The next frame redefines HL and AF.
    logger = (ram[pc+20:pc+23] + HEX("21 8000 77 2c 22 5400 7d fe")
              + bytes([0x81 + frames]) + HEX("c0 f3 76 18 fd"))
    ram[0x50:0x50+len(logger)] = logger
    ram[pc+20:pc+23] = HEX("cd 5000")

    if mode in ("tile", "both", "tilefilter", "all", "full"):
        # The 4x8 subcell never crosses the 256-byte page of its 64-byte tile.
        tile = HEX("7e12231c7e122323231d7ac60857") * 7 + HEX("7e12231c7e121d")
        require(ram[0xB0C:0xB0C+len(tile)] == tile, "Tile code mismatch")
        ram[0xB0C:0xB0C+len(tile)] = tile.replace(b"\x23", b"\x2c")  # INC HL -> INC L

    # Physical C6 starts at SNA RAM offset 0x18000 and maps to 0x4000.
    bank = memoryview(ram)[0x18000:0x1C000]
    if mode in ("filter", "tilefilter", "all", "full"):
        # In-place experiment for SDCC's specific IX frame, not portable code.
        before = bytes(bank[0x2371:0x23CB]) + bytes(bank[0x3076:0x309E])
        require(hashlib.sha256(before).hexdigest() == digest, "Enemy filter mismatch")
        # HL = spawn, DE = xmin, C = index. Reject unsigned dx > 300.
        init = HEX("dd6efe 264b ed5b") + word(0x3BA8-shift) + HEX("dd4efd")
        check = HEX("7e 93 47 2c 7e 9a 2821 3d 2005 78 fe2d 3819")
        # Increment index, enemy (+13) and spawn (+9 including INC L above).
        # At 0x4BFE the 26 records are exhausted. Go to the projectile code.
        skip = HEX("0c dd7efb c60d dd77fb 3003 dd34fc 7d c608 6f fefe 20da c39b70")
        # Materialize sp, index and &sp->y8, then original unsigned dy <= 3600.
        found = (HEX("2d dd75fe dd71fd 2c 2c dd75f5 dd74f6 4e 2c 46 21")
                 + word(0x3BAA-shift) + HEX("79 96 23 4f 78 9e 47 3e10 b9 3e0e 98 da7670"))
        bank[0x2371:0x23CB] = init + check + skip + found

    if mode in ("ldi", "both", "all", "full"):
        require(bytes(bank[0x1A87:0x1A96]) == HEX("015000edb001b00709eb09ebc110f0"), "HUD mismatch")
        offset = 0x397D if mode == "full" else 0x3980
        require(not any(bank[offset:offset+84]), "C6 HUD test area in use")
        # Only the no-wrap path. BC is saved by the original PUSH/POP.
        bank[offset:offset+84] = HEX("cd") + word(0x4003+offset) + HEX("eda0") * 40 + HEX("c9")
        bank[0x1A87:0x1A8C] = HEX("cd") + word(0x4000+offset) + HEX("0000")

    if mode in ("trim", "full"):
        require(not any(bank[0x20:0x30]) and not any(bank[0x39D1:0x3A00]), "No trim space")
        require(bytes(bank[0x36BC:0x36BF]) == HEX("cd975d"), "Cell call mismatch")
        raw = (ROOT / f"assets/bbdata/ENEMI{level}.BIN").read_bytes()
        require(len(raw) == 8192, "Unexpected enemy cells")
        # Only skip leading rows entirely made of transparent mask/image pairs.
        for j in range(16):
            rows = struct.iter_unpack("16s", raw[j*512:(j+1)*512])
            bank[0x20+j] = next((r for r, (row,) in enumerate(rows) if row != HEX("ff00")*8), 0)
        # Adjust start_row, row_count and clip_y0 together before en2_cell.
        # If already clipped or the whole visible span is blank, keep the old path.
        code = (HEX("e5f5 e60f f620 6f 2640 7e 21") + word(0x3BC0-shift)
                + HEX("96 3819 2817 47 23 7e 90 3811 280f 77 2b 78 86 77 2a")
                + word(0x3BBA-shift) + HEX("48 0600 09 22") + word(0x3BBA-shift)
                + HEX("f1e1 c3975d"))
        bank[0x39D1:0x39D1+len(code)] = code
        bank[0x36BC:0x36BF] = HEX("cdd179")
    return sna[:256] + ram, shift


def emulate(folder, args):
    out = folder / "result.sna"
    out.unlink(missing_ok=True)
    subprocess.run([EMU, "--model", "cpc6128", *args, "--shot", folder / "shot.bmp",
                    "--savesna", out], cwd=ROOT, timeout=100, check=True)
    return out.read_bytes()


def measure(sna, shift, frames):
    ram = sna[256:]
    require(ram[0x54] == 0x81 + frames and struct.unpack_from("<H", sna, 35)[0] == 0x60,
            "Probe did not reach its stop")
    require(ram[0x3D80:0x3D90] == CANARY, "Stack canary changed")
    ticks = ram[0x80:0x81+frames]
    delta = [(b-a) % 256 for a, b in zip(ticks, ticks[1:])]
    require(all(t >= 11 and abs(t - 6*round(t/6)) <= 1 for t in delta), "Unexpected tick interval")
    state = tuple(struct.unpack_from("<h", ram, a-shift)[0] for a in (0x3BE9, 0x3BEB, 0x3BEE, 0x3BF0))
    return [round(t/6) for t in delta], state, ram[0x8000:0x10000]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sna", type=Path, help="Unmodified start of a level. Default boots bluesb.dsk")
    parser.add_argument("--compare-build", action="store_true",
                        help="Replace tile routine and C6 code with compiled objects in a copy of the old SNA")
    parser.add_argument("--frames", type=int, default=122)
    parser.add_argument("--joy", type=int, default=8, help="CPCSE joystick mask (0 for idle)")
    parser.add_argument("--modes", nargs="+", choices=MODES[1:], default=[],
                        help="Optional RAM prototypes for the original unoptimized snapshots only")
    args = parser.parse_args()
    require(1 <= args.frames <= 126 and 0 <= args.joy < 64, "Invalid frame count or input")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        start = args.sna.read_bytes() if args.sna else emulate(folder, [
            "--disk", "bluesb.dsk", "--type", 'RUN"BLUESB\n', "--frames", "2800",
            "--mouse", "kSpace;w150;kSpace;w130;kSpace;w1500;w42"])
        print("SNA SHA256", hashlib.sha256(start).hexdigest())
        duration = 8 * args.frames + 40
        action = f"j{args.joy},{duration}" if args.joy else f"w{duration}"
        if args.compare_build:
            require(not args.modes, "Compare the compiled build separately from prototypes")
            require(start[256+0x3C4B] == 0xB0, "Expected classic-sfx level snapshot")
            # Validate the original loop, tile block and C6 layout before replacing either.
            instrument(start, "tilefilter", args.frames)
            tile = (ROOT / "obj/GAME.BIN").read_bytes()[0xA0C:0xA0C+105]
            code = (ROOT / "obj/ENEMYCODE_0.BIN").read_bytes()
            require(len(code) <= 8192 and code[:1] == b"\xc3", "Invalid C6 image")
            require(len(tile) == 105 and tile.count(0x2C) == 29, "Expected optimized tile block")
            compiled = bytearray(start)
            compiled[0xC0C:0xC0C+105] = tile
            compiled[0x19B00:0x19B00+len(code)] = code
            args.modes.append("compiled")
        if args.modes:
            require(start[256+0xB0C:256+0xB10] == HEX("7e12231c"),
                    "Use --modes only with a pre-optimization snapshot")
        for mode in ["base", *args.modes]:
            if mode == "compiled":
                data, shift = instrument(compiled, "base", args.frames)
            else:
                data, shift = instrument(start, mode, args.frames)
            source = folder / "test.sna"
            source.write_bytes(data)
            out = emulate(folder, ["--sna", source, "--frames", "1", "--mouse", action])
            steps, state, video = measure(out, shift, args.frames)
            if mode == "base":
                control = state, video
                enemies = out[0x19900:0x19A52]  # 26 records of 13 bytes
            if mode == "compiled":
                require(enemies == out[0x19900:0x19A52], "Enemy state changed")
            print(mode, sum(steps), "VBL", round(50*args.frames/sum(steps), 3), "fps", state, flush=True)
            require((state, video) == control, f"{mode}: position, camera or VRAM changed")


if __name__ == "__main__":
    main()
