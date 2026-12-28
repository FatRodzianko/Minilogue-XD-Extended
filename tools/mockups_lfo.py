"""Mockups of the LFO2 screens, drawn by Korg's own code. Writes mockups/lfo_screens.json.

  python tools/mockups_lfo.py      then      python tools/mockups_sheet.py

Needs Korg's file in XD_VSB. The pictures show Korg's font, so mockups/ isn't in the repository.
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tests')]
from common import stock  # noqa: E402
import xdfw  # noqa: E402
from screen import Panel, Screen  # noqa: E402

SUB = xdfw.check(stock())['panel']
MODE, POPUP, DRAW, PAGES, ENTRY = 0x20010A88, 0x20010FA4, 0x20009ACF, 0x0806F4C0, 0x20011008
LFO_PAGE = PAGES + 6 * 0x74
SAME, UP, DOWN = 1, 2, 3
ENTRIES = ('LFO2 Wave', 'LFO2 Mode', 'LFO2 Target', 'LFO2 Rate', 'LFO2 Int', 'LFO2 Target Osc',
           'LFO2 Key Sync', 'LFO2 Voice Sync')
s = Screen(xdfw.split(stock())[1][:xdfw.MAIN])
s.load(xdfw.check(stock())['progs'][:1024])
s.call(0x0804472C, 0x16, 2, 0)                  # Parameter Disp: All


def reset(mode):
    s.write(DRAW, b'\0')
    s.write(POPUP, b'\0')
    s.write(MODE, [mode])
    s.take()


def scope():
    wave = [int(64 + 34 * (1 - 2 * ((x % 43) / 43)) * min(1, (x % 43) / 4 + .2)) for x in range(128)]
    return [bytes([0x85, 4, 4, 1])] + [bytes([0x85, 0x45, 3, x, 63] + wave[x:x + 64]) for x in (0, 64)]


def picture(d):
    p = Panel(SUB)
    p.feed(d)
    return p.picture()


def popup(name, value, mark=0, kind=13):
    reset(1)
    s.call(0x08048798, kind, s.text(name), s.text(value), mark)
    return picture(scope() + s.take())


def stock_popup(act):
    act()
    reset(1)
    act()
    return picture(scope() + s.take())


def menu(index, value=None, new=True):
    """PROGRAM EDIT, button 7. New entries are added to the emulator's copy of Korg's table."""
    s.write(LFO_PAGE + 4, struct.pack('<I', 11 if new else 3))
    for i, n in enumerate(ENTRIES):
        s.write(LFO_PAGE + 8 + 4 * (3 + i), struct.pack('<I', s.text(n) if new else 0))
        s.write(LFO_PAGE + 0x38 + 3 + i, [0x5C if new else 0])
    reset(5)
    s.write(ENTRY, struct.pack('<IBBB', PAGES, 6, index, 16))
    s.call(0x0804D4AE)
    s.call(0x0804B240)
    d = s.take()
    if value is not None:
        at = [i for i, x in enumerate(d) if x[2] == 0 and x[5] == 0x23]
        assert len(at) == 1
        s.call(0x08025D88, 0, 4, 3, 0, 0x23, 0x80, 0x12, s.text(value))
        d[at[0]:at[0] + 1] = s.take()
    return picture(d)


def width(text):
    p = Panel(SUB)
    p.call(0x080036E4, 2)
    p.u.mem_write(0x20002000, text.encode() + b'\0')
    p.call(0x0800384C, 0x20002000)
    return p.u.reg_read(__import__('unicorn').arm_const.UC_ARM_REG_R0)


POPUPS = {'edit 2': ('LFO EDIT', 'LFO2'), 'edit 1': ('LFO EDIT', 'LFO1'),
          'wave': ('LFO2 WAVE', 'TRI'), 'mode normal': ('LFO2 MODE', 'NORM'), 'mode bpm': ('LFO2 MODE', 'BPM'),
          'mode 1-shot': ('LFO2 MODE', '1SHOT'),
          'target': ('LFO2 TRGT', 'CUTOFF'), 'rate': ('LFO2 RATE', ' 511', UP, 12),
          'rate bpm': ('LFO2 RATE', '1/4', DOWN, 12), 'int': ('LFO2 INT', '+255', UP, 12),
          'int minus': ('LFO2 INT', '-511', UP, 12)}
out = {k: popup(*v) for k, v in POPUPS.items()}
out['stock mode'] = stock_popup(lambda: s.switch('LFO MODE', 1))
for i, n in enumerate(('osc', 'key', 'voice')):
    out['stock menu ' + n] = menu(i, new=False)
for i, v in enumerate(('TRI', 'Normal', 'Pitch', '511', '+255', 'All', 'Off', 'Off')):
    out['menu ' + ENTRIES[i]] = menu(3 + i, v)
out['menu rate bpm'], out['menu minus'] = menu(6, '1/4'), menu(7, '-511')
os.makedirs(os.path.join(ROOT, 'mockups'), exist_ok=True)
with open(os.path.join(ROOT, 'mockups', 'lfo_screens.json'), 'w') as f:
    json.dump(out, f)

print('popup strip: name + value must fit 116 pixels')
for n, v in sorted({x[:2] for x in POPUPS.values()} | {('LFO2 MODE', 'NORMAL'), ('LFO2 MODE', '1-SHOT'), ('LFO2 RATE', '1023'),
                                                      ('LFO2 RATE', '1/64'), ('LFO2 TRGT', 'SHAPE')}):
    w = width(n) + width(v)
    print('  %-10s %-7s %3d  %s' % (n, v, w, 'fits' if w + 4 <= 116 else 'TOO WIDE'))
