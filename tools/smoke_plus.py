#!/usr/bin/env python3
"""
smoke_plus.py - Verificacio automatica end-to-end de bluesb_plus.cpr a CPCSyntaxError
(suporta cpc6128plus, cpc464plus 64K i gx4000 64K).
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CPCSE = os.path.join(HERE, "CPCSyntaxError-win64-v0.22.0", "cpcse.exe")
CPR_PATH = os.path.join(PROJ, "bluesb_plus.cpr")
MAP_PATH = os.path.join(PROJ, "obj", "plus", "bluesb_plus.map")
OUT_DIR = r"C:\Users\esquerra\.gemini\antigravity\brain\edd25c6d-94fb-496b-9aeb-a98e5b81ac6c\scratch"
PORT = 6130


def load_map_syms():
    syms = {}
    with open(MAP_PATH, "r", encoding="latin1") as f:
        for line in f:
            m = re.match(r"\s*([0-9A-Fa-f]{8})\s+(_[A-Za-z]\w*)", line)
            if m:
                syms[m.group(2)] = int(m.group(1), 16)
    return syms


class CpcseClient:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=15)
        self.fp = self.sock.makefile("r", encoding="utf-8")
        self.next_id = 1

    def cmd(self, payload):
        req = dict(payload)
        req["id"] = self.next_id
        self.next_id += 1
        self.sock.sendall((json.dumps(req) + "\n").encode("utf-8"))
        while True:
            line = self.fp.readline()
            if not line:
                raise RuntimeError("EOF from cpcse API")
            resp = json.loads(line)
            if resp.get("id") == req["id"]:
                if not resp.get("ok", False):
                    raise RuntimeError(f"cpcse error for {req}: {resp}")
                return resp

    def frames(self, n):
        return self.cmd({"cmd": "frames", "n": n})

    def key(self, k, wait_frames=8):
        self.cmd({"cmd": "key", "key": k})
        if wait_frames:
            self.frames(wait_frames)

    def read_u16(self, addr):
        r = self.cmd({"cmd": "read", "addr": addr, "len": 2, "format": "bytes"})
        b = r["bytes"]
        return b[0] | (b[1] << 8)

    def read_u8(self, addr):
        r = self.cmd({"cmd": "read", "addr": addr, "len": 1, "format": "bytes"})
        return r["bytes"][0]

    def write_u8(self, addr, val):
        self.cmd({"cmd": "write", "addr": addr, "data": [val & 0xFF]})

    def screenshot(self, path):
        self.cmd({"cmd": "screenshot", "path": path})

    def quit(self):
        try:
            self.cmd({"cmd": "quit"})
        except Exception:
            pass
        self.sock.close()


def crop_cpc_display(im):
    """Retalla la zona activa del frame CPCSE si inclou overscan/marca."""
    w, h = im.size
    # CPCSE captura 768x272 o similar; mantenim aspect ratio net sense perdre cap fila.
    return im


def main():
    parser = argparse.ArgumentParser(description="Smoke test end-to-end per a bluesb_plus.cpr")
    parser.add_argument(
        "--model",
        choices=["cpc6128plus", "cpc464plus", "gx4000"],
        default="cpc6128plus",
        help="Model a emular a CPCSyntaxError",
    )
    parser.add_argument(
        "--out-prefix",
        default=None,
        help="Prefix dels fitxers de sortida (defecte: 'plus' per cpc6128plus, nom del model altrament)",
    )
    args = parser.parse_args()
    prefix = args.out_prefix or ("plus" if args.model == "cpc6128plus" else args.model)
    fire_key = "ControlLeft" if args.model == "gx4000" else "Space"

    os.makedirs(OUT_DIR, exist_ok=True)
    syms = load_map_syms()

    ini_path = os.path.join(OUT_DIR, f"cpcse_prof_{args.model}.ini")
    ram_kb = 128 if args.model == "cpc6128plus" else 64
    with open(ini_path, "w", encoding="utf-8") as f:
        f.write(f"model={args.model}\nram={ram_kb}\ngx4000ram128=0\njoystick=1\n")

    proc = subprocess.Popen(
        [CPCSE, "--machine", ini_path, "--api=%d" % PORT, "--load", CPR_PATH],
        cwd=PROJ,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cli = None
    try:
        for _ in range(40):
            try:
                cli = CpcseClient(PORT)
                cli.cmd({"cmd": "ping"})
                break
            except Exception:
                time.sleep(0.25)
        if cli is None:
            raise RuntimeError("No s'ha pogut connectar a CPCSyntaxError")

        st = cli.cmd({"cmd": "status"})
        print("CPCSE Status:", st.get("model"), "pc=0x%04X" % st.get("pc", 0))
        assert st.get("model") == args.model, f"Expected model={args.model}, got {st.get('model')}"

        # Wait for cartridge boot -> Splash screen (F1 load + mus_init)
        cli.frames(130)
        p_splash = os.path.join(OUT_DIR, f"{prefix}_shot_splash.png")
        cli.screenshot(p_splash)

        # Fire/Space -> Select (wait 60f past zx0_decompress(SELECT_P) + f_save_bg)
        cli.key(fire_key, 60)
        p_sel_j = os.path.join(OUT_DIR, f"{prefix}_shot_sel_jake.png")
        cli.screenshot(p_sel_j)

        # ArrowRight -> Select (Elwood spotlight gold)
        cli.key("ArrowRight", 15)
        p_sel_e = os.path.join(OUT_DIR, f"{prefix}_shot_sel_elwood.png")
        cli.screenshot(p_sel_e)
        im_sj = Image.open(p_sel_j).convert("RGB")
        im_se = Image.open(p_sel_e).convert("RGB")
        # Spotlight center pixel at left (230,220) vs right (410,220) must differ!
        assert im_sj.getpixel((230, 220)) != im_se.getpixel((230, 220)), "Select spotlight did not toggle to Elwood!"

        # ArrowLeft -> back to Jake, Fire/Space -> Map L1
        cli.key("ArrowLeft", 15)
        cli.key(fire_key, 50)
        p_map = os.path.join(OUT_DIR, f"{prefix}_shot_map.png")
        cli.screenshot(p_map)
        choice = cli.read_u8(syms["_g_player_choice"])
        print("Map L1 player_choice:", choice)
        assert choice == 0, f"Expected Jake (0), got {choice}"

        # Fire/Space -> Load L1 (wait dynamically for g_plus_hud_split == 1)
        cli.key(fire_key, 0)
        for _ in range(45):
            cli.frames(10)
            if cli.read_u8(syms["_g_plus_hud_split"]) == 1:
                break
        assert cli.read_u8(syms["_g_plus_hud_split"]) == 1, "Failed to enter L1!"
        p_l1 = os.path.join(OUT_DIR, f"{prefix}_shot_l1.png")
        cli.screenshot(p_l1)

        px0 = cli.read_u16(syms["_s_px8"]) >> 3
        cx0 = cli.read_u16(syms["_g_cam_x_px"])
        cy0 = cli.read_u16(syms["_g_cam_y_px"])
        print("L1 init: px=%d cam=(%d,%d) sscr=0x%02X pc=0x%04X" % (
            px0, cx0, cy0, cli.read_u8(syms["_g_plus_sscr"]), cli.cmd({"cmd": "status"})["pc"]))

        # Walk Right across DEAD_R (88 px) to exercise inverted HSCR + 0x80 mask + HW sprites
        cxn = 0
        for step_idx in range(200):
            cli.key("ArrowRight", 1)
            if (step_idx + 1) % 5 == 0:
                cxn = cli.read_u16(syms["_g_cam_x_px"])
                if cxn >= 16:
                    break
        pxn = cli.read_u16(syms["_s_px8"]) >> 3
        cxn = cli.read_u16(syms["_g_cam_x_px"])
        p_scroll = os.path.join(OUT_DIR, f"{prefix}_shot_scroll.png")
        cli.screenshot(p_scroll)
        print("  L1 Mid-Scroll: px=%d cam_x_px=%d sscr=0x%02X" % (
            pxn, cxn, cli.read_u8(syms["_g_plus_sscr"])))
        assert cxn >= 16, f"Expected L1 walk to scroll g_cam_x_px >= 16, got {cxn} (px={pxn})"

        # Test sequential L1->Map->L2->L3->L4->L5->L6 transitions
        lvl_shots = [p_l1]
        p_map2 = None
        for lvl in range(1, 6):
            cli.write_u8(syms["_g_map_level"], lvl - 1)
            cli.write_u8(syms["_g_level_complete"], 1)
            for _ in range(70):
                cli.frames(2)
                if cli.read_u8(syms["_g_plus_hud_split"]) == 0:
                    break
            assert cli.read_u8(syms["_g_plus_hud_split"]) == 0, f"L{lvl} did not enter FRONT_MAP!"
            cli.frames(50)
            if lvl == 1:
                p_map2 = os.path.join(OUT_DIR, f"{prefix}_shot_map_l2.png")
                cli.screenshot(p_map2)
            cli.key(fire_key, 0)
            for _ in range(45):
                cli.frames(10)
                if cli.read_u8(syms["_g_plus_hud_split"]) == 1:
                    break
            assert cli.read_u8(syms["_g_plus_hud_split"]) == 1, f"Failed to enter L{lvl+1}!"
            got_lvl = cli.read_u8(syms["_g_map_level"])
            assert got_lvl == lvl, f"Expected map_level={lvl}, got {got_lvl}"
            lp = os.path.join(OUT_DIR, f"{prefix}_shot_l{lvl+1}.png")
            cli.screenshot(lp)
            lvl_shots.append(lp)
            print("Loaded L%d: cam=(%d,%d) sscr=0x%02X hud_split=%d" % (
                lvl + 1,
                cli.read_u16(syms["_g_cam_x_px"]),
                cli.read_u16(syms["_g_cam_y_px"]),
                cli.read_u8(syms["_g_plus_sscr"]),
                cli.read_u8(syms["_g_plus_hud_split"])))

        # Composite verify_<prefix>_all.png (3x4 grid: Splash, SelJ, SelE, Map L1, Map L2, L1..L6)
        grid_imgs = [
            ("SPLASH", p_splash),
            ("SELECT JAKE", p_sel_j),
            ("SELECT ELWOOD", p_sel_e),
            ("MAP L1", p_map),
            ("MAP L2", p_map2),
        ] + [(f"L{i+1}", lvl_shots[i]) for i in range(6)]
        sample = Image.open(p_splash)
        tw, th = 384, int(384 * sample.height / sample.width)
        cols, rows = 3, 4
        canvas = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 22) + 8), (18, 20, 26))
        dr = ImageDraw.Draw(canvas)
        for idx, (lbl, path) in enumerate(grid_imgs):
            im = Image.open(path).convert("RGB").resize((tw, th), Image.NEAREST)
            r, c = divmod(idx, cols)
            x, y = 8 + c * (tw + 8), 8 + r * (th + 22)
            canvas.paste(im, (x, y + 14))
            dr.text((x + 4, y), lbl, fill=(240, 230, 120))
        out_all = os.path.join(OUT_DIR, f"verify_{prefix}_all.png")
        canvas.save(out_all)

        # Closeup composite: L1 full, Scroll shot, L3, L6
        close_srcs = [
            ("L1 Initial (15c HW Sprites + Split HUD)", p_l1),
            ("L1 Mid-Scroll (HSCR +0x80)", p_scroll),
            ("L3 Prison", lvl_shots[2]),
            ("L6 Concert", lvl_shots[5]),
        ]
        cw, ch = sample.width, sample.height
        c2 = Image.new("RGB", (cw * 2 + 12, ch * 2 + 44), (18, 20, 26))
        dr2 = ImageDraw.Draw(c2)
        for idx, (lbl, path) in enumerate(close_srcs):
            im = Image.open(path).convert("RGB")
            r, c = divmod(idx, 2)
            x, y = 4 + c * (cw + 4), 4 + r * (ch + 20)
            c2.paste(im, (x, y + 16))
            dr2.text((x + 4, y), lbl, fill=(140, 230, 255))
        out_close = os.path.join(OUT_DIR, f"verify_{prefix}_closeup.png")
        c2.save(out_close)
        print("OK:", out_all, out_close)
    finally:
        if cli is not None:
            cli.quit()
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
