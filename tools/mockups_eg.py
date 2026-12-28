"""Mockups of the EG screens, drawn by Korg's own code. Writes mockups/eg_screens.json.

  python tools/mockups_eg.py      then      python tools/mockups_sheet.py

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
MODULATION = PAGES + 7 * 0x74
s = Screen(xdfw.split(stock())[1][:xdfw.MAIN])
s.load(xdfw.check(stock())['progs'][:1024])
s.call(0x0804472C, 0x16, 2, 0)                  # Parameter Disp: All


def reset(mode):
    s.write(DRAW, b'\0')
    s.write(POPUP, b'\0')
    s.write(MODE, [mode])
    s.take()


def scope():
    """An example waveform behind the popup: a filtered saw."""
    wave = [int(64 + 34 * (1 - 2 * ((x % 43) / 43)) * min(1, (x % 43) / 4 + .2)) for x in range(128)]
    return [bytes([0x85, 4, 4, 1])] + [bytes([0x85, 0x45, 3, x, 63] + wave[x:x + 64]) for x in (0, 64)]


def popup(name, value, mark=0, kind=13):
    reset(1)
    s.call(0x08048798, kind, s.text(name), s.text(value), mark)
    p = Panel(SUB)
    p.feed(scope() + s.take())
    return p.picture()


def stock_switch():
    reset(1)
    s.switch('EG TARGET', 2)
    reset(1)
    s.switch('EG TARGET', 1)
    p = Panel(SUB)
    p.feed(scope() + s.take())
    return p.picture()


def menu(index, value=None, new=True):
    """PROGRAM EDIT, button 8. New entries are added to the emulator's copy of Korg's table."""
    count = 6 if new else 3
    s.write(MODULATION + 4, struct.pack('<I', count))
    for i, n in enumerate(('EG Type', 'EG Sustain', 'EG Release')):
        s.write(MODULATION + 8 + 4 * (3 + i), struct.pack('<I', s.text(n) if new else 0))
        s.write(MODULATION + 0x38 + 3 + i, [0x5D if new else 0])
    reset(5)
    s.write(ENTRY, struct.pack('<IBBB', PAGES, 7, index, 16))
    s.call(0x0804D4AE)
    s.call(0x0804B240)
    d = s.take()
    if value is not None:
        at = [i for i, x in enumerate(d) if x[2] == 0 and x[5] == 0x23]
        assert len(at) == 1
        s.call(0x08025D88, 0, 4, 3, 0, 0x23, 0x80, 0x12, s.text(value))
        d[at[0]:at[0] + 1] = s.take()
    p = Panel(SUB)
    p.feed(d)
    return p.picture()


def width(text, font):
    p = Panel(SUB)
    p.call(0x080036E4, font)
    p.u.mem_write(0x20002000, text.encode() + b'\0')
    p.call(0x0800384C, 0x20002000)
    return p.u.reg_read(__import__('unicorn').arm_const.UC_ARM_REG_R0)


out = {'EG TARGET stock': stock_switch(),
       'type AR': popup('EG TYPE', 'AR', 1), 'type ADSR': popup('EG TYPE', 'ADSR'),
       'type ASR': popup('EG TYPE', 'ASR'), 'sustain': popup('EG SUSTAIN', ' 512', kind=12),
       'release': popup('EG RELEASE', ' 300', kind=12)}
for i, n in enumerate(('velocity', 'amp', 'aftertouch')):
    out['stock ' + n] = menu(i, new=False)
for v in ('AR', 'ADSR', 'ASR'):
    out['menu ' + v] = menu(3, v)
out['menu sustain'], out['menu release'] = menu(4, '512'), menu(5, '300')
os.makedirs(os.path.join(ROOT, 'mockups'), exist_ok=True)
with open(os.path.join(ROOT, 'mockups', 'eg_screens.json'), 'w') as f:
    json.dump(out, f)

print('popup strip: name + value must fit 116 pixels')
for n, v in (('EG TYPE', 'ADSR'), ('EG SUSTAIN', '1023'), ('EG RELEASE', '1023'), ('LFO EDIT', 'LFO2'),
             ('LFO2 WAVE', 'SQR'), ('LFO2 MODE', 'NORMAL'), ('LFO2 TARGET', 'CUTOFF'), ('LFO2 TRGT', 'CUTOFF'),
             ('LFO2 RATE', '1023'), ('LFO2 INT', '-511')):
    w = width(n, 2), width(v, 2)
    print('  %-12s %-7s %3d + %2d = %3d  %s' % (n, v, *w, sum(w), 'fits' if sum(w) + 4 <= 116 else 'TOO WIDE'))
