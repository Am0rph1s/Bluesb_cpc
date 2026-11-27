"""Captura d'evidència QA per al flux CPCSE.

Usage:
    py -3 tools/qa_capture.py L1-003 --note "el policia no gira"

Requereix CPCSyntaxError en marxa amb l'API activa (port 6128 per defecte).
Desa scratch/qa/<ID>.png i scratch/qa/<ID>.json i imprimeix una fila Markdown.
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpcse_dbg import CpcseClient, export_symbols, PROJ  # noqa: E402


def u16s(v):
    return v - 65536 if v >= 32768 else v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('id', help='ID de QA, p. ex. L1-003')
    ap.add_argument('--port', type=int, default=6128)
    ap.add_argument('--note', default='')
    args = ap.parse_args()

    qa_id = args.id.strip().upper()
    if not qa_id or not qa_id[0].isalnum():
        raise SystemExit('ID de QA no valid')

    syms = export_symbols()
    outdir = os.path.join(PROJ, 'scratch', 'qa')
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, qa_id + '.png')
    js = os.path.join(outdir, qa_id + '.json')

    c = CpcseClient(port=args.port)
    try:
        status = c.status()
        regs = c.regs()

        def r8(name):
            a = syms.get(name)
            return c.r8(a) if a is not None else None

        def r16(name, signed=False):
            a = syms.get(name)
            if a is None:
                return None
            return c.r16s(a) if signed else c.r16(a)

        lv = syms.get('_s_lv')
        lvl = c.r8(lv + 13) if lv is not None else None
        state = {
            'level_id': lvl,
            'px8': r16('_s_px8', True),
            'py8': r16('_s_py8', True),
            'cam_x4': r16('_g_cam_x4'),
            'cam_row': r16('_g_cam_row'),
            'vx': r16('_s_vx', True),
            'vy': r16('_s_vy', True),
            'lives': r8('_g_lives_count'),
            'has_instrument': r8('_g_has_instrument'),
            'dying': r8('_s_dying_timer'),
            'invuln': r8('_s_invuln_timer'),
            'carry': r8('_s_carry_kind'),
            'on_ground': r8('_s_on_ground'),
            'climb': r8('_s_climb_prev'),
            'ticks': r8('_g_ticks'),
            'conveyor_phase': r8('_s_conveyor_phase'),
        }
        shot = c.shot(png)
    finally:
        c.close()

    data = {
        'id': qa_id,
        'timestamp': datetime.datetime.now().isoformat(timespec='seconds'),
        'port': args.port,
        'note': args.note,
        'status': status,
        'registers': regs,
        'state': state,
        'screenshot': os.path.relpath(png, PROJ).replace('\\', '/'),
        'symbols': {name: hex(syms[name]) for name in (
            '_s_lv', '_s_px8', '_s_py8', '_g_cam_x4', '_g_cam_row', '_s_vx',
            '_s_vy', '_g_lives_count', '_g_has_instrument', '_s_dying_timer',
            '_s_invuln_timer', '_s_carry_kind', '_s_on_ground', '_s_climb_prev',
            '_g_ticks', '_s_conveyor_phase')
            if name in syms},
    }
    with open(js, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    px = state.get('px8')
    py = state.get('py8')
    px_px = px >> 3 if px is not None else None
    py_px = py >> 3 if py is not None else None
    level_num = state.get('level_id') + 1 if state.get('level_id') is not None else None
    print('QA %s: level=L%s px=%s py=%s lives=%s instrument=%s dying=%s climb=%s' % (
        qa_id, level_num, px_px, py_px, state.get('lives'),
        state.get('has_instrument'), state.get('dying'), state.get('climb')))
    print('Evidència: %s + %s' % (data['screenshot'], os.path.relpath(js, PROJ)))
    print('| %s | L%s | %s | %s | %s | per investigar | OBERTA |' % (
        qa_id, level_num, args.note or '—', data['screenshot'], '—'))


if __name__ == '__main__':
    main()
