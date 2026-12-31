"""EG Type, EG Sustain and EG Release, saved with programs, run in Korg's 2.10 code with the mod built in."""
import binascii
import hashlib
import json
import os
import pickle
import random
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, stock  # noqa: E402
import build_mod  # noqa: E402
import test_main  # noqa: E402
import xdfw  # noqa: E402
from screen import Panel, Screen  # noqa: E402
from voice import Voice  # noqa: E402
from xd import PROG, SPARE  # noqa: E402

STOCK = stock()
if os.environ.get('XD_MOD_BUILT'):                  # run_all.py built it moments ago
    with open(os.environ['XD_MOD_BUILT'], 'rb') as _f:
        VSB, PLIST, VLIST = pickle.load(_f)
else:
    VSB, PLIST, VLIST = build_mod.build(STOCK, os.environ.get('XD_MOD_SRC') or os.path.join(ROOT, 'mod'))
MAIN = xdfw.split(VSB)[1][:xdfw.MAIN]
STOCK_MAIN = test_main.STOCK_MAIN
PROGRAM = test_main.program
SEND = {0x34: 'attack', 0x35: 'decay', 0x36: 'sustain', 0x37: 'release'}
AR, ADSR, ASR = 0, 1, 2
TOP, MIDDLE, BOTTOM = 2, 1, 0                       # switch positions as firmware values
MODE, LOAD_PANEL, KNOB_MODE, SCREEN_ID = 0x20010A88, 0x20010982, 0x20010E12, 0x20011008
STATE, INFO = 0x20015800, 0x20010FA0


def raw(v):
    """A knob position whose stock conversion (0x08041D44) gives v."""
    return next(r for r in range(0x40, 0x4000) if min(r - 0x40, 0x3F7F) * 0x408 >> 14 == v)


class Unit(Screen):
    """A unit in play mode, program 1 loaded."""

    def __init__(self, image=MAIN):
        super().__init__(image)
        run = self.u32(0x0801013C)
        self.write(run, [3])                        # normal running, not a start-up screen
        self.load(PROGRAM(0))
        self.write(MODE, [1])
        self.decay = self.call(0x08046504, 0x33)

    def eg(self):
        """What the last action sent for the EG, as (name, value 0-1023)."""
        out = []
        for _, d in self.packets:
            if d[1] in SEND:
                v = d[2] | d[3] << 7 | d[4] << 14
                n = SEND[d[1]]
                out.append((n, v >> 11 if n == 'sustain' else (v << 10) // 0x1FFFFF + (v % 0x7FF != 0)
                            if n != 'attack' else v))
        return out

    def type(self, position):
        return self.switch('EG TARGET', position, 1)

    def eg_state(self, saved=0):
        """type, release set, sustain, release"""
        return struct.unpack('<BBHH', self.read(STATE + 6 * saved, 6))

    def popup(self, act):
        self.write(0x20009ACF, b'\0')
        self.write(0x20010FA4, b'\0')
        self.take()
        act()
        return self.take()

    def button(self, n):
        self.write(0x20009ACF, b'\0')
        self.write(0x20010A8C, [0])                 # SHIFT let go (with SHIFT the menu goes back)
        self.call(0x08043020, n, 1)
        self.call(0x08043020, n, 0)

    def encoder(self, d):
        self.packets.clear()
        self.write(0xC0730000, [1, 1, d & 0x7F])
        self.call(0x08026564, 0xC0730000)

    def entry(self):
        return tuple(self.read(SCREEN_ID + 4, 2)) + struct.unpack('<H', self.read(INFO + 0x28, 2))


def sub():
    return xdfw.check(STOCK)['panel']


def picture(packets, before=()):
    p = Panel(sub())
    p.feed(list(before) + packets)
    return p.picture()


def scope():
    wave = [int(64 + 34 * (1 - 2 * ((x % 43) / 43)) * min(1, (x % 43) / 4 + .2)) for x in range(128)]
    return [bytes([0x85, 4, 4, 1])] + [bytes([0x85, 0x45, 3, x, 63] + wave[x:x + 64]) for x in (0, 64)]


def shot(p):
    """A picture's hash. screens.json holds the approved ones: the pictures themselves show Korg's font."""
    return hashlib.sha256(bytes(v for row in p for v in row)).hexdigest()[:16]


with open(os.path.join(ROOT, 'tests', 'screens.json')) as _f:
    MOCK = json.load(_f)['eg']


class Build(unittest.TestCase):
    def test_only_planned_bytes(self):
        ok = {0x2A, 0x2B, 0x100 + 0x7FC0C, 0x100 + 0x7FC0D, 0x100 + 0x7FD00, 0x100 + 0x7FD01}      # the version and its sum
        for at, old, new in PLIST:
            o = at - 0x08000000
            self.assertEqual(STOCK_MAIN[o:o + len(old)], old)
            ok |= set(range(0x100 + o, 0x100 + o + len(old)))
        self.assertEqual([i for i in range(0x100 + xdfw.MAIN) if STOCK[i] != VSB[i] and i not in ok], [])

    def test_parts(self):
        self.assertEqual(MAIN[:xdfw.BOOT_END], STOCK_MAIN[:xdfw.BOOT_END])
        a, b = xdfw.check(VSB), xdfw.check(STOCK)
        self.assertEqual((a['version'], b['version']), ('3.00', '2.10'))
        self.assertEqual((a['panel'], a['progs']), (b['panel'], b['progs']))   # voice: test_voice.py

    @unittest.skipIf(build_mod.TESTED['basic'] is None, 'this version has not been tested on a Module')
    def test_is_the_file_that_was_flashed(self):
        self.assertEqual(hashlib.sha256(VSB).hexdigest(), build_mod.TESTED['basic'])

    def test_same_as_2_19_but_for_the_number_and_a_switch(self):
        """2.19 passed on a Module on 2026-12-29. Since then version 1 has another number, and SHIFT + LFO MODE
        picks the LFO instead of SHIFT + LFO WAVE. With both put back, it's that file."""
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(build_mod.BUILDS['basic'], version=(2, 19)):
            src = shutil.copytree(os.path.join(ROOT, 'mod'), os.path.join(t, 'mod'))
            with open(os.path.join(src, 'lfo2.c')) as f:
                s = f.read()
            self.assertEqual(s.count('SW_PICK = SW_MODE'), 1)
            with open(os.path.join(src, 'lfo2.c'), 'w') as f:
                f.write(s.replace('SW_PICK = SW_MODE', 'SW_PICK = SW_WAVE'))
            old = build_mod.build(STOCK, src)[0]
        self.assertEqual(hashlib.sha256(old).hexdigest(), '27fbabc63180638387ed888ab1c1a6076461129db396f12a5deae16aa53338a0')
        self.assertEqual(xdfw.check(old)['voice'], xdfw.check(VSB)['voice'])

    def test_ram_is_unused_in_stock(self):
        """No pointer in stock leads into the 2.5 KB the state lives in."""
        words = struct.unpack('<%dI' % (len(STOCK_MAIN) // 4), STOCK_MAIN)
        self.assertFalse([hex(w) for w in words if 0x20015610 <= w < 0x20016000])


class StockBehavior(unittest.TestCase):
    """At EG Type AR the unit must do exactly what stock does."""

    @classmethod
    def setUpClass(cls):
        with open(test_main.BASE) as f:
            cls.want = json.load(f)
        cls.got = test_main.observe(MAIN)

    def test_programs(self):
        for k in ('load packets', 'loaded', 'init packets', 'init'):
            self.assertEqual(self.got[k], self.want[k], k)

    def test_controls(self):
        mine = ('SHIFT+EG TARGET', 'SHIFT+EG ATTACK', 'SHIFT+EG DECAY', 'SHIFT+LFO MODE')
        self.assertEqual(self.got['controls'].keys(), self.want['controls'].keys())
        for k, v in self.want['controls'].items():
            with self.subTest(k):
                if k.startswith(mine):
                    self.assertEqual(self.got['controls'][k][0], {})       # program untouched
                else:
                    self.assertEqual(self.got['controls'][k], v)


class ModStorage(test_main.Storage):
    @classmethod
    def setUpClass(cls):
        cls.x = Unit()


class Accessors(unittest.TestCase):
    def test_other_numbers_and_registers(self):
        """The hooked small functions: stock results for stock numbers, and no register lost."""
        from unicorn import arm_const as A
        regs = (A.UC_ARM_REG_R2, A.UC_ARM_REG_R12)
        a, b = Unit(STOCK_MAIN), Unit()
        for fn in (0x08046504, 0x08046520, 0x08046538):
            for i in list(range(0xE0)) + list(range(0xEB, 0x100)):
                for x in (a, b):
                    x.u.reg_write(regs[1], 0x1234)
                r = [(x.call(fn, i, 0x111, 0x222, 0x333), *[x.u.reg_read(q) for q in regs]) for x in (a, b)]
                self.assertEqual(r[0], r[1], (hex(fn), hex(i)))
        for i in range(0x86, 0x100):                # changes to unknown numbers are ignored
            if not 0xE0 <= i <= 0xEA:
                before = b.working()
                b.packets.clear()
                b.call(0x08046A2C, i, 1)
                self.assertEqual((b.working(), b.packets), (before, []))


class Envelope(unittest.TestCase):
    def setUp(self):
        self.x = Unit()

    def test_types(self):
        x = self.x
        d = x.decay
        x.type(TOP)
        self.assertEqual(x.packets, [])                                    # already AR
        x.type(MIDDLE)
        self.assertEqual(x.eg(), [('release', d)])                         # same sound until changed
        x.knob('EG ATTACK', raw(512), 1)
        self.assertEqual(x.eg(), [('sustain', 512)])
        x.knob('EG DECAY', raw(300), 1)
        self.assertEqual(x.eg(), [('release', 300)])
        x.type(BOTTOM)
        self.assertEqual(x.eg(), [('release', d)])
        x.type(TOP)
        self.assertEqual(x.eg(), [('sustain', 0), ('release', d)])
        x.type(MIDDLE)                                                     # both were kept
        self.assertEqual(x.eg(), [('sustain', 512), ('release', 300)])

    def test_decay_knob(self):
        x = self.x
        for pos, want in ((TOP, ['decay', 'release']), (BOTTOM, ['decay', 'release']), (MIDDLE, ['decay'])):
            x.type(pos)
            x.knob('EG DECAY', raw(100 + pos), 0)
            self.assertEqual(x.eg(), [(n, 100 + pos) for n in want])

    def test_decay_from_midi_and_motion(self):
        x = self.x
        x.type(MIDDLE)
        for source in (3, 4):
            x.packets.clear()
            x.call(0x0804528C, 0x33, source, 200 + source, 1)
            self.assertEqual(x.eg(), [('decay', 200 + source)])
        x.packets.clear()
        x.call(0x0802A6F4, 0, 77)                                          # the handler itself
        self.assertEqual(x.eg(), [('decay', 77)])

    def test_nothing_else_changes(self):
        """No target, attack or decay change, and no parameter marked for motion or MIDI."""
        x = self.x
        x.stub(0x08044D2C, lambda e: self.fail('stock was told about a change'))
        x.stub(0x08041E04, lambda e: self.fail('motion recording was told'))
        before = x.working(), x.read(0x20010AD8 + 0xC4, 0x86)
        for pos in (MIDDLE, BOTTOM, MIDDLE, TOP, BOTTOM, MIDDLE):
            self.assertEqual(x.type(pos)[0], {})
            for k in ('EG ATTACK', 'EG DECAY'):
                for v in (0, 700, 1023):
                    self.assertEqual(x.knob(k, raw(v), 1)[0], {})
        self.assertTrue(all(d[1] in (0x36, 0x37) for _, d in x.packets))
        self.assertEqual((x.working(), x.read(0x20010AD8 + 0xC4, 0x86)), before)

    def test_unused_knobs(self):
        x = self.x
        for pos, knobs in ((TOP, ('EG ATTACK', 'EG DECAY')), (BOTTOM, ('EG DECAY',))):
            x.type(pos)
            for k in knobs:
                state = x.eg_state()
                self.assertEqual(x.knob(k, raw(600), 1), ({}, []))
                self.assertEqual(x.eg_state(), state)

    def test_load_returns_to_ar(self):
        x = self.x
        for again in (lambda: x.load(PROGRAM(5)), x.init_program):
            x.type(MIDDLE)
            x.knob('EG ATTACK', raw(512), 1)
            x.knob('EG DECAY', raw(900), 1)
            again()
            d = x.call(0x08046504, 0x33)
            self.assertEqual([e for e in x.eg() if e[0] != 'attack'],
                             [('sustain', 0), ('decay', d), ('release', d)])
            x.type(MIDDLE)
            self.assertEqual(x.eg(), [('release', d)])                     # values started over

    def test_load_panel_keeps(self):
        x = self.x
        x.type(MIDDLE)
        x.knob('EG ATTACK', raw(512), 1)
        x.knob('EG DECAY', raw(300), 1)
        self.panel(x)
        self.assertEqual(x.read(LOAD_PANEL, 1), b'\0')                     # it finished
        self.assertEqual(x.call(0x08046504, 0x33), 640)                    # and took the knobs
        self.assertEqual([e for e in x.eg() if e[0] != 'attack'], [('decay', 640)])
        x.type(TOP)
        x.type(MIDDLE)
        self.assertEqual(x.eg(), [('sustain', 512), ('release', 300)])

    def panel(self, x):
        """What Load Panel (SHIFT + WRITE) starts: every switch, then every knob, reported while SHIFT is held."""
        x.write(LOAD_PANEL, [7])
        x.write(0x2001097C + 0x48, bytes(8))
        x.write(0x20010A8C, [1])
        for sw in range(0x11):
            x.call(0x08041ABC, 0, sw, 1)
        x.packets.clear()
        for k in range(2, 0x1C):
            if x.read(LOAD_PANEL, 1) == b'\7':
                x.call(0x08041E70, 0, k, raw(640))

    def test_write_and_receive_keep_settings(self):
        x = self.x
        x.type(MIDDLE)
        x.knob('EG ATTACK', raw(512), 1)
        x.knob('EG DECAY', raw(300), 1)
        state, w = x.eg_state(), x.working()
        x.packets.clear()
        self.assertEqual(x.write_program(7), 1)
        x.receive_program(PROGRAM(99), 8)
        self.assertEqual((x.eg_state(), x.working(), x.eg()), (state, w, []))

    def test_queue_full(self):
        """A sustain the voices didn't take is sent again with the next change."""
        x = self.x
        x.type(MIDDLE)
        x.stub(0x0802840C, lambda e: 0)
        x.knob('EG ATTACK', raw(400), 1)
        x.u.hook_del(x.stubs.pop(0x0802840C))
        x.stub(0x0802840C, x._send)
        x.type(BOTTOM)
        self.assertIn(('sustain', 400), x.eg())

    def test_catch_and_scale_match_stock(self):
        """SHIFT + ATTACK follows like stock's DECAY knob, in all three Knob Modes."""
        r, a, b = random.Random(6), Unit(STOCK_MAIN), self.x
        for mode in (0, 1, 2):
            for trial in range(12):
                start = r.choice((0, 1, 500, 1023, r.randrange(1024)))
                a.call(0x0804528C, 0x33, 2, start, 1)
                a.write(0x20010CF0 + 0x66, b'\xFF\xFF')
                b.load(PROGRAM(0))
                b.type(MIDDLE)
                b.call(0x08046A2C, 0xE1, start)
                for x in (a, b):
                    x.write(KNOB_MODE, [mode])
                pos = r.randrange(1024)
                for _ in range(25):
                    pos = max(0, min(1023, pos + r.choice((-200, -30, -3, 0, 3, 30, 200))))
                    a.knob('EG DECAY', raw(pos), 0)
                    b.knob('EG ATTACK', raw(pos), 1)
                    self.assertEqual(b.eg_state()[2],
                                     a.call(0x08046504, 0x33), (mode, trial, start, pos))

    def test_catch_after_the_other_layer(self):
        """In Catch mode, using a knob on one layer lets go of the value on the other."""
        x = self.x
        x.type(MIDDLE)
        x.write(KNOB_MODE, [1])
        attack = x.call(0x08046504, 0x32)
        for v in (0, 1023):
            x.knob('EG ATTACK', raw(v), 0)
        self.assertNotEqual(x.call(0x08046504, 0x32), attack)              # caught
        x.knob('EG ATTACK', raw(500), 0)
        for v in (300, 200):
            x.knob('EG ATTACK', raw(v), 1)
        self.assertEqual(x.eg_state()[2], 0)                    # sustain not caught yet
        x.knob('EG ATTACK', raw(0), 1)
        x.knob('EG ATTACK', raw(100), 1)
        self.assertEqual(x.eg_state()[2], 100)
        x.knob('EG ATTACK', raw(110), 0)
        self.assertEqual(x.call(0x08046504, 0x32), 500)                    # attack did not jump
        x.knob('EG ATTACK', raw(300), 1)
        self.assertEqual(x.eg_state()[2], 100)                  # nor sustain


class Popups(unittest.TestCase):
    def test_both_settings_match_mockups(self):
        x = Unit()
        for setting in (1, 2):                                             # Normal, All
            x.load(PROGRAM(0))
            x.call(0x0804472C, 0x16, setting, 0)
            steps = (('type ADSR', lambda: x.type(MIDDLE)), ('type ASR', lambda: x.type(BOTTOM)),
                     ('type AR', lambda: x.type(TOP)), ('type AR', lambda: x.knob('EG ATTACK', raw(9), 1)),
                     (None, lambda: x.type(MIDDLE)),
                     ('sustain', lambda: x.knob('EG ATTACK', raw(512), 1)),
                     ('release', lambda: x.knob('EG DECAY', raw(300), 1)),
                     (None, lambda: x.type(BOTTOM)),
                     ('type ASR', lambda: x.knob('EG DECAY', raw(9), 1)))
            for name, act in steps:
                got = x.popup(act)
                if name:
                    with self.subTest(name, setting=setting):
                        self.assertEqual(shot(picture(got, scope())), MOCK[name])
            self.assertEqual(x.read(STATE + 18, 1), b'\0')

    def test_stock_popups_unchanged(self):
        """At Normal the stock EG controls still show nothing. At All they look the same."""
        a, b = Unit(STOCK_MAIN), Unit()
        for setting in (1, 2):
            for x in (a, b):
                x.call(0x0804472C, 0x16, setting, 0)
            for k in ('EG ATTACK', 'EG DECAY', 'EG INT', 'LFO RATE'):
                r = [x.popup(lambda: x.knob(k, raw(333), 0)) for x in (a, b)]
                self.assertEqual(r[0], r[1])
                self.assertEqual(bool(r[0]), setting == 2, k)
            for p in (2, 0, 1):
                r = [x.popup(lambda: x.switch('EG TARGET', p, 0)) for x in (a, b)]
                self.assertEqual(r[0], r[1])

    def test_marks(self):
        x, seen = Unit(), []
        x.stub(0x080482AC, lambda e: seen.append(e.args()[3]))
        x.type(MIDDLE)
        d = x.decay
        for v in (d, d + 2, d + 10, d + 40, d - 10, d - 40):
            if 0 <= v <= 1023:
                seen.clear()
                x.write(0x20010FA4, b'\0')
                x.knob('EG DECAY', raw(v), 1)
                want = 1 if abs(v - d) <= 2 else 0 if abs(v - d) > 30 else 3 if v > d else 2
                self.assertEqual([m % 15 for m in seen], [want], v - d)     # 15 is also 'no mark'

    def test_only_on_the_play_screen(self):
        x = Unit()
        for mode in (6, 7, 8, 9, 10, 11):
            x.write(MODE, [mode])
            self.assertEqual(x.popup(lambda: x.type(MIDDLE)), [], mode)
            self.assertEqual(x.popup(lambda: x.type(TOP)), [], mode)


class Menu(unittest.TestCase):
    def setUp(self):
        x = self.x = Unit()
        x.write(SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 6, 0, 16))
        x.write(MODE, [5])                                                 # PROGRAM EDIT

    def shown(self, act):
        self.x.write(0x20009ACF, b'\0')
        self.x.take()
        act()
        return picture(self.x.take())

    def test_walk_and_change(self):
        """Button 8 through all six entries and round again, changing the new ones with the knob."""
        x, d = self.x, self.x.decay
        for i, name in enumerate(('velocity', 'amp', 'aftertouch')):
            x.button(7)
            self.assertEqual(x.entry()[:2], (7, i))
        x.button(7)
        self.assertEqual(x.entry(), (7, 3, 0))
        x.encoder(1)
        self.assertEqual((x.entry()[2], x.eg()), (1, [('release', d)]))
        x.encoder(1)
        x.encoder(1)
        self.assertEqual(x.entry()[2], 2)                                  # stops at ASR
        x.encoder(-1)
        x.button(7)
        self.assertEqual(x.entry(), (7, 4, 0))
        x.encoder(-1)
        self.assertEqual((x.entry()[2], x.eg()), (0, []))
        for _ in range(18):
            x.encoder(63)
        self.assertEqual((x.entry()[2], x.eg()), (1023, []))               # at the top already
        x.encoder(-23)
        self.assertEqual((x.entry()[2], x.eg()), (1000, [('sustain', 1000)]))
        x.button(7)
        self.assertEqual(x.entry(), (7, 5, d))
        x.encoder(5)
        self.assertEqual(x.eg(), [('release', d + 5)])
        x.button(7)
        self.assertEqual(x.entry()[:2], (7, 0))

    def test_pictures_match_mockups(self):
        x = self.x
        for _ in range(4):
            x.button(7)
        for value, name in ((0, 'AR'), (1, 'ADSR'), (2, 'ASR')):
            x.call(0x08046A2C, 0xE0, value)
            x.call(0x0804D4AE)
            self.assertEqual(shot(self.shown(lambda: x.call(0x0804B240))), MOCK['menu ' + name], name)
        x.call(0x08046A2C, 0xE1, 512)
        x.call(0x08046A2C, 0xE2, 300)
        self.assertEqual(shot(self.shown(lambda: x.button(7))), MOCK['menu sustain'])
        self.assertEqual(shot(self.shown(lambda: x.button(7))), MOCK['menu release'])

    def test_stock_pages_unchanged(self):
        """Every other PROGRAM EDIT page draws the same. On MODULATION and LFO only the dots differ."""
        a, b = Unit(STOCK_MAIN), self.x
        a.write(SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 6, 0, 16))
        a.write(MODE, [5])
        pages = 0
        for page in range(3, 16):
            count = a.u32(0x0806F4C0 + page * 0x74 + 4)
            for entry in range(count):
                d = []
                for x in (a, b):
                    x.write(SCREEN_ID + 4, [page, entry])
                    x.write(0x20009ACF, b'\0')
                    x.take()
                    x.call(0x0804D4AE)
                    x.call(0x0804B240)
                    d.append(x.take())
                if page in (6, 7):
                    d = [picture(q)[:0x32] for q in d]
                self.assertEqual(d[0], d[1], (page, entry))
                pages += 1
        self.assertGreater(pages, 40)

    def test_plain_number_fallback(self):
        """Korg's code for numbers without their own text, which the new entries branch off from."""
        d = []
        for x in (Unit(STOCK_MAIN), self.x):
            x.write(0x0806F7EC + 0x38, [0x66])                             # emulator memory only
            x.write(SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 7, 0, 16))
            x.write(MODE, [5])
            x.write(INFO + 0x28, [41, 0])
            x.write(0x20009ACF, b'\0')
            x.take()
            x.call(0x0804AD38)
            d.append(x.take())
        self.assertEqual(d[0], d[1])
        self.assertTrue(any(b'42' in q for q in d[0]))

    def test_panel_updates_open_entry(self):
        x = self.x
        for _ in range(4):
            x.button(7)
        x.type(MIDDLE)
        self.assertEqual(self.x.entry(), (7, 3, 1))
        x.button(7)
        x.knob('EG ATTACK', raw(512), 1)
        self.assertEqual(x.entry(), (7, 4, 512))
        x.encoder(1)
        self.assertEqual(x.eg(), [('sustain', 513)])                       # goes on from there


def block(kind, release_set, sustain, release, **change):
    """The 48 stored bytes, written from the design and not from the mod's code."""
    b = bytearray(48)
    b[:8] = struct.pack('<BBBBHH', 0xE6, 1, kind, release_set, sustain, release)
    for at, v in change.get('put', {}).items():
        b[at] = v
    b[46:] = struct.pack('<H', binascii.crc_hqx(bytes(b[:46]), 0xFFFF))
    return bytes(b)


def with_bits(p, b):
    """Program p with 48 bytes in the spare step bits."""
    p, bits = bytearray(p), ''.join('{:08b}'.format(v) for v in b)
    for i, o in enumerate(SPARE):
        p[o] = p[o] & 3 | int(bits[6 * i:6 * i + 6], 2) << 2
    return bytes(p)


CASES = [(k, r, s, v if r else 0) for k in (AR, ADSR, ASR) for r in (0, 1)
         for s, v in ((0, 0), (1023, 1023), (1, 1022), (512, 300)) if (k or r or s) and (r or k != ADSR)]


class Saving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x, cls.stock = Unit(), Unit(STOCK_MAIN)

    def tearDown(self):
        self.assertEqual(self.x.flash_errors + self.stock.flash_errors, [])

    def set(self, x, case):
        """Dial settings in from AR, through the menu's code."""
        k, release_set, s, r = case
        if release_set:
            x.call(0x08046A2C, 0xE2, r)
        x.call(0x08046A2C, 0xE1, s)
        x.call(0x08046A2C, 0xE0, k)

    def test_write_all_200_and_load_again(self):
        """Each factory program saved with settings: only the spare bits differ from stock's save."""
        x, a, r = self.x, self.stock, random.Random(7)
        for n in range(200):
            k = r.randrange(3)
            case = (k, 1, r.randrange(1024), r.randrange(1024))
            for u in (x, a):
                u.load(PROGRAM(n))
            self.set(x, case)
            w = x.working()
            self.assertEqual(w, a.working(), n)
            for u in (x, a):
                self.assertEqual(u.write_program(n), 1)
            self.assertEqual(x.working(), w, n)
            self.assertEqual(x.read_slot(n), with_bits(a.read_slot(n), block(*case)), (n, case))
            x.load(PROGRAM((n + 1) % 200))
            self.assertEqual(x.eg_state(), (0, 0, 0, 0))
            x.load(x.read_slot(n))
            self.assertEqual((x.eg_state(), x.eg_state(1)), (case, case))
            self.assertEqual(x.working(), w, n)                            # the bits are taken out

    def test_what_the_voices_get(self):
        """A saved program sends what stock sends, plus its own sustain and release."""
        x = self.x
        for case in CASES:
            k, release_set, s, r = case
            for before in (PROGRAM(1), with_bits(PROGRAM(2), block(ADSR, 1, 700, 900))):
                self.stock.load(PROGRAM(1) if before == PROGRAM(1) else PROGRAM(2))
                plain = self.stock.load(PROGRAM(3))
                x.load(before)
                got = x.load(with_bits(PROGRAM(3), block(*case)))
                self.assertEqual(x.eg_state(), case)
                d = x.call(0x08046504, 0x33)
                v = {}
                for name, value in x.eg():
                    v[name] = value                                        # the last one counts
                self.assertEqual((v['decay'], v['release']), (d, r if k == ADSR else d), case)
                had = 0 if before == PROGRAM(1) else 700
                self.assertEqual(v.get('sustain', had), s if k else 0, case)
                rest = lambda q: [e for e in q if e[1][1] not in (0x36, 0x37)]
                self.assertEqual(rest(got), rest(plain))

    def test_no_settings_saves_as_stock(self):
        x, a = self.x, self.stock
        for u in (x, a):
            u.load(PROGRAM(9))
        x.type(BOTTOM)
        x.type(TOP)
        for u in (x, a):
            u.write_program(9)
        self.assertEqual(x.read_slot(9), a.read_slot(9))

    def test_stock_firmware_keeps_the_bits(self):
        """On stock 2.10 a saved program plays as AR, and WRITE there doesn't lose the settings."""
        a, case = self.stock, (ADSR, 1, 512, 300)
        p = with_bits(PROGRAM(4), block(*case))
        a.load(PROGRAM(4))
        plain = a.load(PROGRAM(4))                                         # what's sent depends on the last one
        self.assertEqual(a.load(p), plain)
        a.write_program(20)
        self.x.load(a.read_slot(20))
        self.assertEqual(self.x.eg_state(), case)

    def test_any_damage_means_no_settings(self):
        """One wrong bit anywhere, and the program loads as plain AR and is otherwise unchanged."""
        x, good = self.x, block(ADSR, 1, 512, 300)
        plain = x.load(PROGRAM(0)) and x.load(PROGRAM(0))
        for bit in range(384):
            b = bytearray(good)
            b[bit >> 3] ^= 1 << (bit & 7)
            self.assertEqual(x.load(with_bits(PROGRAM(0), b)), plain, bit)
            self.assertEqual(x.eg_state(), (0, 0, 0, 0), bit)
        for put in ({2: 3}, {3: 2}, {3: 0}, {5: 4}, {7: 4}, {0: 0xE7}):            # right check bits, wrong values
            x.load(with_bits(PROGRAM(0), block(ADSR, 1, 512, 300, put=put)))
            self.assertEqual(x.eg_state(), (0, 0, 0, 0), put)

    def test_later_versions_can_add_settings(self):
        x = self.x
        x.load(with_bits(PROGRAM(0), block(ADSR, 1, 512, 300, put={1: 2, 15: 99, 45: 1})))
        self.assertEqual(x.eg_state(), (ADSR, 1, 512, 300))

    def test_damaged_program_or_sequence(self):
        """Stock swaps the damaged part for the init program's. Its settings must not survive."""
        p = with_bits(PROGRAM(0), block(ADSR, 1, 512, 300))
        for damage in (0, 0x9C, 0xA0, 0xA1, 0xA3):
            q = bytearray(p)
            q[damage] ^= 0xFF
            self.x.load(p)
            self.x.load(bytes(q))
            self.stock.load(with_bits(q, bytes(48)))
            self.assertEqual(self.x.eg_state(), (0, 0, 0, 0), damage)
            self.assertEqual(self.x.working(), self.stock.working(), damage)

    def test_init_program(self):
        x = self.x
        x.load(with_bits(PROGRAM(0), block(ADSR, 1, 512, 300)))
        x.init_program()
        self.assertEqual((x.eg_state(), x.eg_state(1)), ((0,) * 4,) * 2)
        x.write_program(30)
        self.assertEqual(x.read_slot(30), x.working())

    def test_program_from_an_editor(self):
        """The unit's current-program dump, made by Korg's MIDI task code, and loading it back."""
        x, case = self.x, (ADSR, 1, 1000, 77)
        for settings in (case, None):
            x.load(PROGRAM(6))
            if settings:
                self.set(x, settings)
            w = x.working()
            d = self.dump(x)
            self.assertEqual(d, with_bits(w, block(*case)) if settings else w)
            self.assertEqual((x.working(), x.eg_state()), (w, settings or (0,) * 4))
            self.assertEqual(x.eg_state(1), (0,) * 4)                      # a dump doesn't save anything
            x.load(PROGRAM(7))
            x.write(0xC078D9B8, d)
            x.stub(0x0804B764, lambda e: 0)                                # redraws the play screen
            x.stub(0x08020FE4, lambda e: 0)                                # stops the sequencer
            x.stub(0x0804C7B0, lambda e: 0)
            self.assertEqual(x.call(0x08045FDC, 0xC078D9B8), 1)
            self.assertEqual((x.working(), x.eg_state()), (w, settings or (0,) * 4))

    def dump(self, x):
        """Runs the 'send the current program' case, 0x08015782 to 0x080157A0."""
        from unicorn import arm_const as A
        x.write(0xC078D9B8, bytes(1024))
        x.u.reg_write(A.UC_ARM_REG_SP, 0x20015100)
        x.u.emu_start(0x08015782 | 1, 0x080157A0, count=100000)
        self.assertEqual(x.u.reg_read(A.UC_ARM_REG_PC), 0x080157A0)
        self.assertEqual(x.u.reg_read(A.UC_ARM_REG_SP), 0x20015100)
        return x.read(0xC078D9B8, 1024)

    def test_receive_leaves_neighbors_and_edit(self):
        """A program arriving over MIDI: four slots with their own settings, and one being edited."""
        x = self.x
        kept = [with_bits(PROGRAM(n), block(ADSR, 1, 100 + n, 200 + n)) for n in range(4)]
        for n, p in enumerate(kept):
            x.load(p)
            x.write_program(40 + n)
        kept = [x.read_slot(40 + n) for n in range(4)]
        x.load(PROGRAM(50))
        self.set(x, (ASR, 0, 333, 0))
        w = x.working()
        new = with_bits(PROGRAM(60), block(ADSR, 1, 5, 6))
        self.assertEqual(x.receive_program(new, 42), 1)
        self.assertEqual((x.working(), x.eg_state()), (w, (ASR, 0, 333, 0)))
        self.assertEqual([x.read_slot(40 + n) for n in range(4)], [kept[0], kept[1], new, kept[3]])

    def test_sequence_clear_and_undo(self):
        """Stock's clear button (0x08050828) with settings loaded: the same as stock without them."""
        x, a = self.x, self.stock
        a.init_program()
        empty = a.working()
        for p in (empty, PROGRAM(0)):
            x.load(with_bits(p, block(ADSR, 1, 512, 300)))
            a.load(p)
            for _ in range(4):
                for u in (x, a):
                    u.r = u.call(0x08050828, 1)
                self.assertEqual((x.r, x.working()), (a.r, a.working()))
            self.assertEqual(x.eg_state(), (ADSR, 1, 512, 300))

    def test_marks_follow_the_saved_program(self):
        """The * is on the saved values after a load, and on the new ones after WRITE."""
        x, seen = Unit(), []
        x.stub(0x08048798, lambda e: seen.append(e.args()[3]))

        def marks(sustain, release):
            seen.clear()
            for k, v in (('EG ATTACK', sustain), ('EG DECAY', release)):
                x.knob(k, raw(v), 1)
            return seen[:]
        x.load(with_bits(PROGRAM(0), block(ADSR, 1, 512, 300)))
        self.assertEqual(marks(600, 400), [0, 0])
        self.assertEqual(marks(512, 300), [1, 1])
        self.assertEqual(marks(500, 310), [2, 3])
        self.assertEqual(marks(600, 400), [0, 0])
        x.write(0x20010A9C, [1])                                           # flash busy: WRITE is refused
        self.assertEqual(x.call(0x08043E38, 31), 0)
        self.assertEqual(marks(600, 400), [0, 0])
        x.write(0x20010A9C, [0])
        self.assertEqual(x.write_program(31), 1)
        self.assertEqual(marks(600, 400), [1, 1])
        self.assertEqual(marks(512, 300), [0, 0])
        seen.clear()
        x.type(BOTTOM)
        x.type(MIDDLE)
        self.assertEqual(seen, [0, 1])

    def test_load_panel_on_a_saved_program(self):
        x = Unit()
        x.load(with_bits(PROGRAM(0), block(ADSR, 1, 512, 300)))
        Envelope.panel(self, x)
        self.assertEqual(x.call(0x08046504, 0x33), 640)
        self.assertEqual(x.eg_state(), (ADSR, 1, 512, 300))


class Sound(unittest.TestCase):
    """The mod's packets, fed to Korg's unmodified voice chip code."""

    def test_loaded_program(self):
        """A program saved as ADSR sounds the same after loading, and the next one is plain again."""
        x = Unit()
        v = Voice(xdfw.check(VSB)['voice'])
        x.knob('EG ATTACK', raw(0), 0)
        x.knob('EG DECAY', raw(100), 0)
        x.write_program(1)
        plain = x.read_slot(1)
        v.feed(x.load(plain))
        ar = v.note(6000, 12000)
        x.type(MIDDLE)
        x.knob('EG ATTACK', raw(512), 1)
        x.knob('EG DECAY', raw(450), 1)
        x.write_program(2)
        for _ in range(2):
            v.feed(x.load(x.read_slot(2)))
            e = v.note(6000, 12000)
            self.assertAlmostEqual(e[11], 0.5, 2)
            self.assertGreater(e[14], 0.05)
            v.feed(x.load(plain))
            self.assertEqual(v.note(6000, 12000), ar)

    def play(self, act):
        x = Unit()
        v = Voice(xdfw.check(VSB)['voice'])
        x.packets.clear()
        for k, n in (('EG ATTACK', 0), ('EG DECAY', 100)):
            x.knob(k, raw(n), 0)
            v.feed(x.packets)
        for a in act:
            a(x)
            v.feed(x.packets)
        return v.note(6000, 12000)

    def test_envelopes(self):
        sus, rel = (lambda x: x.knob('EG ATTACK', raw(512), 1)), (lambda x: x.knob('EG DECAY', raw(450), 1))
        t = lambda p: (lambda x: x.type(p))
        ar = self.play([])
        self.assertLess(ar[11], 0.02)
        self.assertEqual(self.play([t(MIDDLE), sus, rel, t(TOP)]), ar)     # back to AR is stock again
        asr = self.play([t(BOTTOM), sus])
        adsr = self.play([t(MIDDLE), sus, rel])
        for e in (asr, adsr):
            self.assertAlmostEqual(e[11], 0.5, 2)                          # held at sustain
        self.assertEqual(asr[:12], adsr[:12])
        self.assertLess(asr[14], adsr[14] - 0.05)                          # own, longer release
        self.assertLess(adsr[23], adsr[12])


if __name__ == '__main__':
    unittest.main()
