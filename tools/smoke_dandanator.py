#!/usr/bin/env python3
"""
smoke_dandanator.py - Verificacio end-to-end headless de bluesb_dandanator.rom a ZEsarUX 13.0.

Comprova en arrencada freda sense disc (CPC 6128 + Dandanator):
  1) Arrencada Slot 0 -> trampoli RAM -> GAME_DDN -> FRONT_DDN -> Splash (ISR + musica).
  2) Splash -> Character Select -> Map -> Nivell 1 (magic=0xB0, start pos, canary intacte).
  3) Moviment horitzontal a Nivell 1 (Key_S -> s_px8 avancat).
  4) Transicio completa L1 -> L2 -> L3 (L3C1.PAK) -> L4 -> L5 (L5C1.PAK) -> L6,
     exercitant load_front_bank() (recarrega de FRONT_DDN.BIN a C4) i FRONT_MAP()
     a cada canvi de nivell.
  5) Captures retallades i mosaic 3x3 a scratch/verify_dandanator_all.png.
"""
import os
import re
import subprocess
import sys
import time
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
EMU = os.path.join(PROJ, "tools", "ZEsarUX_windows-13.0", "zesarux.exe")
ROM = os.path.join(PROJ, "bluesb_dandanator.rom")
MAP = os.path.join(PROJ, "obj", "dandanator", "bluesb_ddn.map")
SHOT_DIR = os.path.join(PROJ, "obj", "dandanator", "shots")
DEFAULT_OUT = (
    r"C:\Users\esquerra\.gemini\antigravity\brain"
    r"\edd25c6d-94fb-496b-9aeb-a98e5b81ac6c\scratch\verify_dandanator_all.png"
)

PORT = 10014
MAGIC = 0xB0
CANARY_ADDR = 0x3D80


def load_symbols():
    txt = open(MAP, encoding="utf-8", errors="replace").read()
    out = {}
    for m in re.finditer(r"^\s*([0-9A-Fa-f]{8})\s+(\S+)", txt, re.M):
        out[m.group(2)] = int(m.group(1), 16)
    return out


class Zrcp:
    KEY_SPACE = 128
    KEY_RIGHT = 143  # Key_CursorRight = move right in main.c

    def __init__(self, port):
        import socket
        self.s = socket.socket()
        self.s.settimeout(10)
        self.s.connect(("127.0.0.1", port))
        time.sleep(0.2)
        try:
            self.s.recv(4096)
        except Exception:
            pass

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    def cmd(self, line, wait=0.12):
        self.s.sendall(line.encode() + b"\r\n")
        time.sleep(wait)
        buf = b""
        try:
            while True:
                d = self.s.recv(65536)
                if not d:
                    break
                buf += d
                if buf.rstrip().endswith(b">"):
                    break
        except Exception:
            pass
        t = buf.decode("latin1")
        for marker in ("command@cpu-step> ", "command> "):
            if marker in t:
                t = t.split(marker)[0]
        return t.strip("\r\n ")

    def rbytes(self, addr, count):
        # IMPORTANT (AGENTS.md): ZRCP read-memory utilitza atoi decimal -> %d
        out = []
        for i in range(count):
            raw = self.cmd("read-memory %d 1" % (addr + i), wait=0.015)
            toks = [int(x, 16) for x in raw.split() if re.fullmatch(r"[0-9A-Fa-f]{2}", x)]
            if not toks:
                return []
            out.append(toks[0])
        return out

    def r8(self, addr):
        b = self.rbytes(addr, 1)
        return b[0] if b else -1

    def r16(self, addr):
        b = self.rbytes(addr, 2)
        if len(b) < 2:
            return 0
        v = b[0] | (b[1] << 8)
        return v - 65536 if v >= 32768 else v

    def w8(self, addr, val):
        # Address in decimal (%d); value 1 or >=50 works equivalently in dec/hex check
        self.cmd("write-memory %d %d" % (addr, val), wait=0.05)

    def pc(self):
        regs = self.cmd("get-registers", wait=0.05)
        m = re.search(r"PC=([0-9A-Fa-f]+)", regs)
        return int(m.group(1), 16) if m else -1

    def press(self, key, dur=0.14):
        self.cmd("send-keys-event %d 1" % key, wait=0.02)
        time.sleep(dur)
        self.cmd("send-keys-event %d 0" % key, wait=0.02)

    def hold_start(self, key):
        self.cmd("send-keys-event %d 1" % key, wait=0.02)

    def hold_end(self, key):
        self.cmd("send-keys-event %d 0" % key, wait=0.02)

    def shot(self, path):
        path = os.path.abspath(path)
        if os.path.exists(path):
            os.remove(path)
        self.cmd("save-screen %s" % path.replace("\\", "/"), wait=0.35)
        return os.path.exists(path)


def check_canary(z):
    vals = z.rbytes(CANARY_ADDR, 16)
    want = [0x55, 0xAA] * 8
    if vals != want:
        raise RuntimeError("Stack canary corrupte a 0x%04X: %s" % (CANARY_ADDR, vals))


def wait_ticks_alive(z, a_ticks, timeout=15.0):
    t0 = time.time()
    first = z.r8(a_ticks)
    while time.time() - t0 < timeout:
        time.sleep(0.25)
        cur = z.r8(a_ticks)
        if first >= 0 and cur >= 0 and cur != first:
            return True
    return False


def wait_front_waitkey(z, timeout=15.0):
    """Espera fins que PC estigui executant a C4 (0x4000..0x4FFF)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        pc = z.pc()
        if 0x4000 <= pc < 0x5000:
            return True
        time.sleep(0.15)
    return False


def crop_shot(bmp_path):
    im = Image.open(bmp_path).convert("RGB")
    w, h = im.size
    if w >= 768 and h >= 512:
        im = im.crop(((w - 768) // 2, (h - 512) // 2,
                      (w - 768) // 2 + 768, (h - 512) // 2 + 512))
    return im


def stitch_grid(shots, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cols, rows = 3, 3
    cw, ch = 384, 256
    pad = 8
    hdr = 22
    canvas = Image.new("RGB", (cols * (cw + pad) + pad, rows * (ch + hdr + pad) + pad), (20, 22, 28))
    draw = ImageDraw.Draw(canvas)
    for idx, (label, im) in enumerate(shots[:9]):
        r = idx // cols
        c = idx % cols
        x = pad + c * (cw + pad)
        y = pad + r * (ch + hdr + pad)
        draw.text((x + 4, y + 4), label, fill=(235, 235, 240))
        thumb = im.resize((cw, ch), Image.NEAREST)
        canvas.paste(thumb, (x, y + hdr))
    canvas.save(out_path)
    print("MOSAIC: %s (%dx%d)" % (out_path, canvas.width, canvas.height), flush=True)


def run_smoke(out_path):
    if not os.path.exists(ROM) or os.path.getsize(ROM) != 524288:
        print("[FATAL] Falta bluesb_dandanator.rom (524288 B).", flush=True)
        return 1

    sym = load_symbols()
    a_ticks = sym["_g_ticks"]
    a_hold = sym["_g_mus_hold"]
    a_lvl = sym["_g_map_level"]
    a_magic = sym["_s_lv"]
    a_px8 = sym["_s_px8"]
    a_py8 = sym["_s_py8"]
    a_comp = sym["_g_level_complete"]

    os.makedirs(SHOT_DIR, exist_ok=True)
    subprocess.run(["powershell", "-Command",
                    "Stop-Process -Name zesarux -Force -ErrorAction SilentlyContinue"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)

    proc = subprocess.Popen(
        [EMU, "--noconfigfile", "--vo", "null", "--ao", "null",
         "--machine", "CPC6128", "--enable-dandanator", "--dandanator-rom", ROM,
         "--enable-remoteprotocol", "--remoteprotocol-port", str(PORT)],
        cwd=os.path.dirname(EMU),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    z = None
    shots = []
    try:
        time.sleep(2.5)
        z = Zrcp(PORT)

        # 1. Cold boot -> Splash
        t0 = time.time()
        while time.time() - t0 < 15.0:
            if z.r8(a_hold) == 0 and wait_ticks_alive(z, a_ticks, 3.0):
                break
            time.sleep(0.2)
        assert z.r8(a_hold) == 0, "g_mus_hold no s'ha alliberat al Splash (PC=0x%04X)" % z.pc()
        assert wait_front_waitkey(z, 5.0), "PC fora de FRONT_DDN al Splash (PC=0x%04X)" % z.pc()
        check_canary(z)
        time.sleep(0.4)
        p_splash = os.path.join(SHOT_DIR, "splash.bmp")
        assert z.shot(p_splash), "Falla captura Splash"
        shots.append(("1. Splash (Slot0->Flash)", crop_shot(p_splash)))
        print("  [OK] Cold boot -> Splash (PC=0x%04X)" % z.pc(), flush=True)

        # 2. Splash -> Character Select
        z.press(Zrcp.KEY_SPACE, 0.2)
        time.sleep(1.8)
        assert wait_ticks_alive(z, a_ticks, 3.0), "ISR parada a Select"
        p_sel = os.path.join(SHOT_DIR, "select.bmp")
        assert z.shot(p_sel), "Falla captura Select"
        im_splash = shots[-1][1]
        im_sel = crop_shot(p_sel)
        assert im_sel.tobytes() != im_splash.tobytes(), "La pantalla no ha canviat de Splash a Select"
        shots.append(("2. Character Select", im_sel))
        print("  [OK] Splash -> Select", flush=True)

        # 3. Select -> Map
        z.press(Zrcp.KEY_SPACE, 0.2)
        time.sleep(1.8)
        assert wait_ticks_alive(z, a_ticks, 3.0), "ISR parada a Map"
        p_map = os.path.join(SHOT_DIR, "map.bmp")
        assert z.shot(p_map), "Falla captura Map"
        im_map = crop_shot(p_map)
        assert im_map.tobytes() != im_sel.tobytes(), "La pantalla no ha canviat de Select a Map"
        shots.append(("3. World Map", im_map))
        print("  [OK] Select -> Map", flush=True)

        # 4. Map -> Level 1
        t0 = time.time()
        while time.time() - t0 < 25.0:
            if z.r8(a_magic) == MAGIC and z.r8(a_lvl) == 0 and z.r16(a_px8) != 0 and z.r16(a_py8) != 0:
                break
            z.press(Zrcp.KEY_SPACE, 0.16)
            time.sleep(0.8)
        assert z.r8(a_magic) == MAGIC, "L1 magic=0x%02X (PC=0x%04X)" % (z.r8(a_magic), z.pc())
        spx = z.r16(a_magic + 34)
        spy = z.r16(a_magic + 36)
        px0 = z.r16(a_px8)
        py0 = z.r16(a_py8)
        assert abs(px0 - spx * 8) <= 64 and abs(py0 - spy * 8) <= 1024, (px0, py0, spx * 8, spy * 8)
        check_canary(z)
        time.sleep(0.4)
        p_l1 = os.path.join(SHOT_DIR, "l1.bmp")
        assert z.shot(p_l1), "Falla captura L1"
        shots.append(("4. Level 1 (Chicago)", crop_shot(p_l1)))
        print("  [OK] Level 1 carregat: px8=%d py8=%d (start=%d,%d)" % (px0, py0, spx * 8, spy * 8), flush=True)

        # 5. Level 1 horizontal movement check
        z.hold_start(Zrcp.KEY_RIGHT)
        time.sleep(0.75)
        z.hold_end(Zrcp.KEY_RIGHT)
        time.sleep(0.15)
        px1 = z.r16(a_px8)
        assert z.r8(a_magic) == MAGIC and px1 > px0 + 16, "Moviment L1 insuficient (%d -> %d)" % (px0, px1)
        check_canary(z)
        print("  [OK] Level 1 moviment dreta: px8 %d -> %d" % (px0, px1), flush=True)

        # 6. L2..L6 sequential level completion -> load_front_bank() -> FRONT_MAP() -> next level
        names = {1: "5. Level 2 (Factory)", 2: "6. Level 3 (Prison+L3C1)",
                 3: "7. Level 4 (Sewers)", 4: "8. Level 5 (Building+L5C1)",
                 5: "9. Level 6 (Concert)"}
        for target_lvl in range(1, 6):
            # Trigger level completion countdown (50 frames) in main.c
            z.w8(a_comp, 1)
            # Clear stale magic=0xB0 so we detect fresh load_level_file for target_lvl cleanly?
            # Wait for g_map_level == target_lvl (happens when s_complete_wait finishes and calls load_front_bank -> front_map)
            t0 = time.time()
            while time.time() - t0 < 20.0:
                if z.r8(a_lvl) == target_lvl:
                    break
                time.sleep(0.2)
            assert z.r8(a_lvl) == target_lvl, "No ha arribat a map level %d (cur=%d, PC=0x%04X)" % (
                target_lvl, z.r8(a_lvl), z.pc())
            # Wait until load_front_bank() + FRONT_MAP() is actually executing inside C4 (0x4000..0x4FFF)
            assert wait_front_waitkey(z, 10.0), "No ha entrat a FRONT_MAP a C4 per L%d (PC=0x%04X)" % (
                target_lvl + 1, z.pc())
            # Clear stale magic=0xB0 while in FRONT_MAP so MAGIC proves new level's C1 loaded
            z.w8(a_magic, 0)
            time.sleep(0.8)
            t0 = time.time()
            while time.time() - t0 < 25.0:
                if (z.r8(a_lvl) == target_lvl and z.r8(a_magic) == MAGIC and
                        z.r8(a_hold) == 0 and z.pc() < 0x4000):
                    break
                z.press(Zrcp.KEY_SPACE, 0.16)
                time.sleep(0.8)
            else:
                raise RuntimeError("Timeout carregant L%d (PC=0x%04X magic=0x%02X hold=%d)" % (
                    target_lvl + 1, z.pc(), z.r8(a_magic), z.r8(a_hold)))

            # Wait for moving_init + enemy_init + repaint_both_buffers to finish
            time.sleep(1.2)
            spx = z.r16(a_magic + 34)
            spy = z.r16(a_magic + 36)
            px = z.r16(a_px8)
            py = z.r16(a_py8)
            assert px != 0 and py != 0, "L%d posicio zero (%d,%d)" % (target_lvl + 1, px, py)
            assert abs(px - spx * 8) <= 128 and abs(py - spy * 8) <= 1024, (
                "L%d posicio fora de rang: (%d,%d) vs (%d,%d)" % (target_lvl + 1, px, py, spx * 8, spy * 8))
            check_canary(z)
            assert z.r8(a_hold) == 0, "g_mus_hold enganxat a L%d" % (target_lvl + 1)
            p_lv = os.path.join(SHOT_DIR, "l%d.bmp" % (target_lvl + 1))
            assert z.shot(p_lv), "Falla captura L%d" % (target_lvl + 1)
            shots.append((names[target_lvl], crop_shot(p_lv)))
            print("  [OK] Level %d carregat via load_front_bank+FRONT_MAP: px8=%d py8=%d (start=%d,%d)" % (
                target_lvl + 1, z.r16(a_px8), z.r16(a_py8),
                z.r16(a_magic + 34) * 8, z.r16(a_magic + 36) * 8), flush=True)

        stitch_grid(shots, out_path)
        print("DANDANATOR SMOKE PASS: tots els 6 nivells, moviment i FRONT reload verificats.", flush=True)
        return 0
    finally:
        if z is not None:
            z.close()
        proc.kill()
        subprocess.run(["powershell", "-Command",
                        "Stop-Process -Name zesarux -Force -ErrorAction SilentlyContinue"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    out_path = DEFAULT_OUT
    if "--out" in sys.argv:
        i = sys.argv.index("--out")
        if i + 1 < len(sys.argv):
            out_path = sys.argv[i + 1]
    sys.exit(run_smoke(out_path))


if __name__ == "__main__":
    main()
