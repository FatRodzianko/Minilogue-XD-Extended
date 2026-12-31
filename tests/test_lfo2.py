"""LFO2's controls, menu, timing and saving on the main chip.

The main test runs stock's LFO1 and the mod's LFO2 side by side and expects the same of both."""
import json
import os
import random
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT  # noqa: E402
import test_mod as T  # noqa: E402
from test_mod import (BOTTOM, KNOB_MODE, LOAD_PANEL, MIDDLE, MODE, PROGRAM, SCREEN_ID, STOCK_MAIN, TOP, Unit,  # noqa: E402
                      picture, raw, scope, shot, with_bits)
from unicorn import arm_const as A  # noqa: E402
import voicechip  # noqa: E402
import xdfw  # noqa: E402

LFO, L1, SEQ, SENDER = 0x20015840, 0x2000BE64, 0x200081F4, 0x20003E28
PENDING = LFO + 52
OFF = (1, 1, 2, 680, 512, 0, 0, 0)                  # wave, mode, target, rate, int, osc, key sync, voice sync
MENU = (0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA)
STOCK = (0x36, 0x37, 0x3A, 0x38, 0x39, 0x5C, 0x5A, 0x5B)
COMMAND = {0x38: 6, 0x39: 7, 0x3A: 8, 0x4D: 9}
SHOT, NORMAL, BPM = 0, 1, 2
with open(os.path.join(ROOT, 'tests', 'screens.json')) as _f:
    MOCK = json.load(_f)['lfo']


def block(lfo=OFF, eg=(0, 0, 0, 0), put=None):
    """The 48 stored bytes, written from the design and not from the mod's code."""
    w, m, t, rate, depth, osc, key, voice = lfo
    b = {} if lfo == OFF else dict(enumerate(
        [1, w | m << 2 | t << 4, rate & 255, rate >> 8, depth & 255, depth >> 8, osc | key << 2 | voice << 3], 8))
    b.update(put or {})
    return T.block(*eg, put=b)


def some(r):
    return (r.randrange(3), r.randrange(3), r.randrange(3), r.choice((0, 1023, r.randrange(1024))),
            r.choice((1, 1023, r.randrange(1, 1024))), r.randrange(4), r.randrange(2), r.randrange(2))


class Two(Unit):
    """A unit whose popups, restarts and LFO2 can be watched."""

    def __init__(self, image=T.MAIN):
        super().__init__(image)
        self.write(0x20014BF0, [1])                             # one voice chip, and its
        self.write(L1 + 0x1C, [4])                              # voices, counted at start-up
        self.write(L1 + 1, [4])
        self.write(SEQ + 0x2DC, [4])
        self.load(PROGRAM(0))
        self.call(0x0804472C, 0x16, 2, 0)                       # Parameter Disp: All
        self.modded = image is not STOCK_MAIN
        self.popups, self.bytes, self.signals = [], [], []
        self.stub(0x08028138, lambda e: self.bytes.append(tuple(e.args()[:2])))
        self.stub(0x080090FC, lambda e: self.signals.append(tuple(e.args()[:2])))
        self.stub(0x08026E9C, lambda e: None)
        self.stub(0x080091B2, lambda e: None)
        self.write(SENDER, struct.pack('<I', 0x20003F40))

    def watch(self):
        self.stub(0x08048798, lambda e: self.popups.append(self.shown(*e.args())))

    def shown(self, kind, name, value, mark):
        t = [self.read(p, 24).split(b'\0')[0].decode() for p in (name, value)]
        return kind, *t, mark

    def lfo2(self, saved=0):
        w, m, t, osc, key, voice, rate, depth = struct.unpack('<6B2H', self.read(LFO + 10 * saved, 10))
        return w, m, t, rate, depth, osc, key, voice

    def lfo1(self):
        return tuple(self.call(0x08046504, p) for p in STOCK)

    def phases(self):
        """Where LFO2's cycles are now: the mod's last sums, and what it has counted since."""
        ran, _, _, _, used, rest, again = struct.unpack('<7I', self.read(LFO + 24, 28))
        p = list(struct.unpack('<16I', self.read(LFO + 56, 64)))
        for i in range(4):
            p[i] = p[i] + (rest + 80920 * ran) // 31250 * used & 0xFFFFFFFF
        return struct.pack('<16I', *(0 if again >> i & 1 else v for i, v in enumerate(p)))

    def at(self, start, stop, stack=(), **regs):
        """Runs Korg's code from start until stop is reached, and says if the stack came back."""
        u, sp = self.u, 0x20015100
        self.write(sp, struct.pack('<%dI' % len(stack), *stack))
        for n, v in regs.items():
            u.reg_write(getattr(A, 'UC_ARM_REG_' + n.upper()), v)
        u.reg_write(A.UC_ARM_REG_SP, sp)
        u.emu_start(start | 1, stop, count=100000)
        assert u.reg_read(A.UC_ARM_REG_PC) == stop, hex(u.reg_read(A.UC_ARM_REG_PC))
        assert u.reg_read(A.UC_ARM_REG_SP) == sp

    # Korg's timing code at the places the mod hooks
    def tick(self):
        self.at(0x0802B0FC, 0x0802B100, r5=0x2000BF14)
        if self.modded and self.signals:
            assert self.signals == [(0x20003F40, 1)]
            self.signals.clear()
            self.at(0x080278EC, 0x080278F0, r0=1)

    def clock(self):
        self.at(0x0801D460, 0x0801D464)

    def tempo(self, a, b):
        self.at(0x08018DF2, 0x08018DF6, r0=a, r1=b)

    def tempo2(self, a, b):
        self.at(0x08018190, 0x08018DF6, r0=a, r1=b, lr=0x08018DF7)

    def start(self, flags):
        self.at(0x0801B1B2, 0x0801B1B6, r0=flags)

    def note(self, timbre, voices):
        self.at(0x08023DD0, 0x08023DEE, (0, 0, 0, 0, timbre, 0, 0, 0), r5=SEQ, r6=voices)

    def restarts(self):
        """Voices restarted, by LFO: stock's single bytes, and the mod's packets."""
        one = [b & 0xF for _, b in self.bytes]
        assert all(b & 0xF0 == 0xC0 and c == 0 for c, b in self.bytes)
        two = [(m, d) for m, d in self.packets if d[1] == 0x0A]
        assert all(d[1:] == b'\x0A\0' and d[0] == 0x80 for m, d in two)
        self.bytes.clear()
        return one, [m for m, _ in two]


def as_lfo2(packets):
    """LFO1's packets the way LFO2's should look"""
    return [(m, bytes([d[0], COMMAND[d[1]], 0]) + d[2:]) for m, d in packets if d[1] in COMMAND]


def lfo2_only(packets):
    return [(m, bytes(d)) for m, d in packets if 6 <= d[1] <= 9]


class Same(unittest.TestCase):
    """a: stock, driving LFO1. b: the mod, driving LFO2 the same way. c: stock, with b's LFO1 left alone."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b, cls.c = Two(STOCK_MAIN), Two(), Two(STOCK_MAIN)
        cls.pos = 0
        for x in (cls.a, cls.b):
            x.watch()

    def begin(self, r):
        a, b, c = self.a, self.b, self.c
        s, n = some(r), r.randrange(200)
        if s == OFF:
            s = s[:3] + (5,) + s[4:]
        a.load(PROGRAM(n))
        for p, v in zip(STOCK, s):
            a.call(0x08046A2C, p, v)
        self.assertEqual(a.lfo1(), s)
        a.load(a.working())
        b.load(with_bits(PROGRAM(n), block(s)))
        c.load(PROGRAM(n))
        self.assertEqual(b.lfo2(), s)
        self.last = {d[1]: d for _, d in lfo2_only(b.packets)}
        self.assertEqual(self.last, {d[1]: d for _, d in as_lfo2(a.packets)})
        for x in (a, b, c):
            x.write(KNOB_MODE, [r.randrange(3) if x is a else a.read(KNOB_MODE, 1)[0]])
            x.write(0x20010A90, bytes(4))
        a.write(L1 + 0x24, struct.pack('<16I', *(r.randrange(1 << 32) for _ in range(16))))
        a.write(L1 + 0x68, struct.pack('<16I', *(r.randrange(20) for _ in range(16))))
        rate, rest = a.read(L1 + 0xA8, 4), a.read(L1 + 0x18, 4)
        b.write(LFO + 24, bytes(8))                             # nothing counted, sums due
        b.write(LFO + 36, rate + rate + rest + bytes(4) + a.read(L1 + 0x64, 4)
                + a.read(L1 + 0x24, 64) + a.read(L1 + 0x68, 64))
        b.switch('LFO MODE', MIDDLE, 1)
        for x in (a, b, c):
            x.popups.clear()
            x.bytes.clear()
            x.packets.clear()

    def step(self, r):
        """One random action on all three. Returns its name for the messages."""
        a, b, c = self.a, self.b, self.c
        k = r.random()
        for x in (a, b, c):
            x.packets.clear()
        if k < .3:
            n, p = r.choice(('LFO WAVE', 'LFO MODE', 'LFO TARGET')), r.randrange(3)
            a.switch(n, p)
            b.switch(n, p)
            return n, p
        if k < .55:
            n = r.choice(('LFO RATE', 'LFO INT'))
            shift = n == 'LFO INT' and r.randrange(2)
            to = r.choice((r.randrange(1024), self.pos + r.choice((-30, -2, 2, 30)), r.choice((0, 1, 1022, 1023))))
            self.pos = max(0, min(1023, to))
            a.knob(n, raw(self.pos), shift)
            b.knob(n, raw(self.pos), shift)
            return n, self.pos, shift
        if k < .65:
            i = r.randrange(5, 8)
            v = r.randrange(4 if i == 5 else 2)
            a.call(0x08046A2C, STOCK[i], v)
            b.call(0x08046A2C, MENU[i], v)
            return 'menu', i, v
        if k < .7:
            n, v = r.choice(('tempo', 'tempo2')), (r.randrange(1, 5000), r.randrange(100, 3000))
        elif k < .75:
            n, v = 'start', (r.randrange(4),)
        elif k < .82:
            n, v = 'note', (r.randrange(2), r.randrange(1, 5))
        else:
            n, v = r.choice(('tick', 'clock')), ()
        times = 1 if v else r.randrange(1, 60)
        for x in (a, b, c):
            for _ in range(times):
                getattr(x, n)(*v)
        return n, *v, times

    def walk(self, seed, rounds, steps):
        r, a, b, c = random.Random(seed), self.a, self.b, self.c
        restarts = popups = marks = 0
        for _ in range(rounds):
            self.begin(r)
            program = b.working()
            trail = []
            for _ in range(steps):
                trail.append(self.step(r))
                m = (seed, trail)
                self.assertEqual(lfo2_only(b.packets), as_lfo2(a.packets), m)
                self.assertEqual(b.lfo2(), a.lfo1(), m)
                (ra, none), (r1, rb), (rc, _) = a.restarts(), b.restarts(), c.restarts()
                self.assertEqual((ra, none), (rb, []), m)
                self.assertEqual(r1, rc, m)                     # b's LFO1 goes on as if LFO2 wasn't there
                self.assertEqual(b.read(PENDING, 4), a.read(L1 + 0x64, 4), m)
                self.assertEqual(b.phases(), a.read(L1 + 0x24, 64), m)
                self.assertEqual(b.read(LFO + 120, 64), a.read(L1 + 0x68, 64), m)
                self.assertEqual(b.read(L1, 0xB0), c.read(L1, 0xB0), m)
                self.assertEqual([p for p in b.packets if not 6 <= p[1][1] <= 10], c.packets, m)
                want = [(k, n.replace('LFO', 'LFO2').replace('TARGET', 'TRGT'),
                         {'NORMAL': 'NORM', '1-SHOT': '1SHOT'}.get(v, v), q) for k, n, v, q in a.popups]
                self.assertEqual(b.popups, want, m)
                restarts += len(ra)
                popups += len(want)
                marks += sum(p[3] % 16 != 0 for p in want)
                a.popups.clear()
                b.popups.clear()
            self.assertEqual(b.working(), program)
        self.assertGreater(restarts, 20)
        self.assertGreater(popups, 20)
        self.assertGreater(marks, 5)


    def test_loading_restarts(self):
        """Loading a program restarts the cycle only when it turns voice sync on."""
        a, b, programs = self.a, self.b, []
        a.load(PROGRAM(0))
        for v in (0, 1):
            a.call(0x08046A2C, 0x5B, v)
            programs.append(a.working())
        for v in (0, 1, 1, 0, 0, 1):
            a.write(L1 + 0x64, bytes(4))
            old = b.lfo2()[7]
            b.load(with_bits(PROGRAM(0), block((2, 1, 0, 900, 900, 0, 0, old))))      # in use
            b.write(PENDING, bytes(4))
            a.load(programs[old])
            a.write(L1 + 0x64, bytes(4))
            a.load(programs[v])
            b.load(with_bits(PROGRAM(0), block((2, 1, 0, 900, 900, 0, 0, v))))
            self.assertEqual((a.u32(L1 + 0x64), b.u32(PENDING)), (15 * (v > old),) * 2, (old, v))


for _i in range(6):                                             # run_all.py runs each on its own
    setattr(Same, 'test_walk_%d' % _i, lambda self, i=_i: self.walk(i, 24, 40))


class Unused(unittest.TestCase):
    def test_nothing_is_sent_and_timing_is_stocks(self):
        """While LFO2 isn't used, every call at the hooked places does what stock's does."""
        a, b, r = Two(STOCK_MAIN), Two(), random.Random(5)
        for n in (0, 7, 100):
            for x in (a, b):
                x.load(PROGRAM(n))
            self.assertEqual([q for q in b.packets], a.packets)
            for _ in range(150):
                k, v = r.choice((('tick', ()), ('tick', ()), ('clock', ()), ('start', (r.randrange(4),)),
                                 ('tempo', (r.randrange(1, 5000), r.randrange(100, 3000))),
                                 ('note', (r.randrange(2), r.randrange(1, 16)))))
                for x in (a, b):
                    x.packets.clear()
                    getattr(x, k)(*v)
                self.assertEqual((b.packets, b.bytes, b.signals), (a.packets, a.bytes, []))
                self.assertEqual(b.read(L1, 0xB0), a.read(L1, 0xB0))

    def test_hooks_keep_registers(self):
        """With LFO2 busy: r0 to r12 and lr come out of every hooked call as they do in stock."""
        regs = ['r%d' % i for i in range(13)] + ['lr']
        a, b = Two(STOCK_MAIN), Two()
        for mode in (0, 1, 2):
            lfo = (1, mode, 0, 900, 900, 0, 1, 1)
            for start, stop, own in ((0x0802B0FC, 0x0802B100, {}), (0x080278EC, 0x080278F0, {}),
                                     (0x0801D460, 0x0801D464, {}), (0x08018DF2, 0x08018DF6, {'r0': 900, 'r1': 1200}),
                                     (0x08018190, 0x08018DF6, {'r0': 900, 'r1': 1200, 'lr': 0x08018DF7}),
                                     (0x0801B1B2, 0x0801B1B6, {'r0': 1}), (0x08023DD0, 0x08023DD4, {'r5': SEQ})):
                got = []
                for x in (a, b):
                    x.load(with_bits(PROGRAM(0), block(lfo)))
                    x.write(PENDING, [15]) if x is b else None
                    x.at(start, stop, (0,) * 8, **{**{n: 0x100 + i for i, n in enumerate(regs)}, **own})
                    got.append([x.u.reg_read(getattr(A, 'UC_ARM_REG_' + n.upper())) for n in regs])
                self.assertEqual(got[0][4:12], got[1][4:12], hex(start))
                if start != 0x08018190:                         # there r0-r3 and r12 are free
                    self.assertEqual(got[0][:13], got[1][:13], hex(start))


class Select(unittest.TestCase):
    def setUp(self):
        self.x = Two()
        self.x.watch()

    def panel(self, x):
        """Every LFO control once. Returns the changes to the program."""
        out = {}
        for n in ('LFO WAVE', 'LFO MODE', 'LFO TARGET'):
            for p in (0, 1, 2, 0):
                out.update(x.switch(n, p)[0])
        for n, s in (('LFO RATE', 0), ('LFO INT', 0), ('LFO INT', 1)):
            for v in (300, 700):
                out.update(x.knob(n, raw(v), s)[0])
        return out

    def test_positions(self):
        x = self.x
        w = x.working()
        for p, want in ((MIDDLE, 'LFO2'), (BOTTOM, None), (MIDDLE, 'LFO2'), (TOP, 'LFO1'), (BOTTOM, None), (TOP, 'LFO1')):
            x.popups.clear()
            self.assertEqual(x.switch('LFO MODE', p, 1), ({}, []))
            self.assertEqual(x.popups, [(13, 'LFO EDIT', want, 0)] if want else [])
        self.assertEqual((x.working(), x.lfo2()), (w, OFF))

    def test_bottom_keeps_the_selection(self):
        x = self.x
        x.switch('LFO MODE', MIDDLE, 1)
        x.switch('LFO MODE', BOTTOM, 1)
        x.switch('LFO WAVE', TOP)
        self.assertEqual(x.lfo2()[0], 2)

    def test_shift_and_wave_only_sets_the_wave(self):
        """SHIFT + LFO WAVE does what LFO WAVE does, and the selection stays."""
        x = self.x
        for lfo in (MIDDLE, TOP):
            x.switch('LFO MODE', lfo, 1)
            for p in (MIDDLE, BOTTOM, TOP, BOTTOM, MIDDLE):
                got = []
                for shift in (0, 1):
                    x.switch('LFO WAVE', (p + 1) % 3)
                    x.popups.clear()
                    got.append((x.switch('LFO WAVE', p, shift), x.popups[:], x.lfo2(), x.call(0x08046504, 0x36)))
                self.assertEqual(got[0], got[1])
                self.assertEqual(got[1][2][0] if lfo == MIDDLE else got[1][3], p)

    def test_only_the_selected_one_changes(self):
        x = self.x
        self.assertTrue(self.panel(x))                          # LFO1 at power-on
        self.assertEqual(x.lfo2(), OFF)
        x.switch('LFO MODE', MIDDLE, 1)
        x.stub(0x08044D2C, lambda e: self.fail('stock was told about a change'))
        x.stub(0x08041E04, lambda e: self.fail('motion recording was told'))
        self.assertEqual(self.panel(x), {})
        self.assertNotEqual(x.lfo2(), OFF)

    def test_back_to_lfo1(self):
        """Loading, the init program and Load Panel select LFO1 again."""
        x = self.x
        for again in (lambda: x.load(PROGRAM(3)), x.init_program, lambda: T.Envelope.panel(self, x)):
            x.switch('LFO MODE', MIDDLE, 1)
            again()
            s = x.lfo2()
            self.assertTrue(self.panel(x))
            self.assertEqual(x.lfo2(), s)

    def test_load_panel_keeps_lfo2(self):
        x, s = self.x, (2, 1, 0, 900, 800, 1, 1, 0)
        x.load(with_bits(PROGRAM(0), block(s)))
        x.switch('LFO MODE', MIDDLE, 1)
        T.Envelope.panel(self, x)
        self.assertEqual(x.read(LOAD_PANEL, 1), b'\0')
        self.assertEqual(x.lfo2(), s)
        self.assertEqual(x.call(0x08046504, 0x38), 640)         # LFO1 took the knob

    def test_midi_and_motion_stay_with_lfo1(self):
        x = self.x
        x.switch('LFO MODE', MIDDLE, 1)
        s = x.lfo2()
        for source in (3, 4):
            for p, v in ((0x36, 0), (0x36, 2), (0x37, 0), (0x38, 100 * source), (0x39, 100 * source), (0x3A, 0), (0x3A, 1)):
                x.packets.clear()
                x.call(0x0804528C, p, source, v, 1)
                self.assertEqual(x.call(0x08046504, p), v)
                self.assertFalse(lfo2_only(x.packets))
        self.assertEqual(x.lfo2(), s)

    def test_catch_after_the_other_lfo(self):
        """In Catch mode, turning a knob for one LFO lets go of the other one's value."""
        x = self.x
        x.load(with_bits(PROGRAM(0), block((1, 1, 2, 500, 512, 0, 0, 0))))
        x.write(KNOB_MODE, [1])
        for v in (0, 1023, 700):
            x.knob('LFO RATE', raw(v), 0)
        self.assertEqual(x.call(0x08046504, 0x38), 700)
        x.switch('LFO MODE', MIDDLE, 1)
        x.knob('LFO RATE', raw(600), 0)
        self.assertEqual(x.lfo2()[3], 500)                      # not caught yet
        x.knob('LFO RATE', raw(400), 0)
        x.knob('LFO RATE', raw(300), 0)
        self.assertEqual(x.lfo2()[3], 300)
        x.switch('LFO MODE', TOP, 1)
        x.knob('LFO RATE', raw(310), 0)
        self.assertEqual(x.call(0x08046504, 0x38), 700)
        x.switch('LFO MODE', MIDDLE, 1)
        x.knob('LFO RATE', raw(100), 0)
        self.assertEqual(x.lfo2()[3], 300)

    def test_through_zero(self):
        """INT through 0 on a program that has only INT set: no restart, as LFO1."""
        x = self.x
        x.switch('LFO MODE', MIDDLE, 1)
        x.knob('LFO INT', raw(200))
        self.assertEqual(x.u32(PENDING), 15)                   # it comes into use
        x.write(PENDING, bytes(4))
        for v, depth in ((0, 512), (200, 612)):
            x.knob('LFO INT', raw(v))
            self.assertEqual(x.lfo2()[4], depth)
            self.assertEqual([d[1] for _, d in x.packets], [7])
            self.assertEqual(x.u32(PENDING), 0)


class Popups(unittest.TestCase):
    def test_match_mockups_in_both_settings(self):
        x = Unit()
        sel = lambda: x.switch('LFO MODE', MIDDLE, 1)
        base = with_bits(PROGRAM(0), block((1, 1, 2, 520, 776, 0, 0, 0)))
        for setting in (1, 2):                                  # Parameter Disp Normal, All
            x.call(0x0804472C, 0x16, setting, 0)
            for name, setup, act in (
                    ('edit 2', None, sel), ('edit 1', None, lambda: x.switch('LFO MODE', TOP, 1)),
                    ('mode bpm', None, lambda: x.switch('LFO MODE', 2)),
                    ('mode 1-shot', None, lambda: x.switch('LFO MODE', 0)),
                    ('target', None, lambda: x.switch('LFO TARGET', 0)),
                    ('rate', None, lambda: x.knob('LFO RATE', raw(511))),
                    ('int', None, lambda: x.knob('LFO INT', raw(511)))):
                x.load(base)
                sel()
                got = picture(x.popup(act), scope())
                with self.subTest(name, setting=setting):
                    self.assertEqual(shot(got), MOCK[name])
            for name, act, back in (('wave', lambda: x.switch('LFO WAVE', 1), lambda: x.switch('LFO WAVE', 2)),
                                    ('mode normal', lambda: x.switch('LFO MODE', 1), lambda: x.switch('LFO MODE', 2))):
                x.load(with_bits(PROGRAM(0), block((0, 0, 2, 520, 776, 0, 0, 0))))
                sel()
                back()
                with self.subTest(name, setting=setting):
                    self.assertEqual(shot(picture(x.popup(act), scope())), MOCK[name])
            for name, lfo, act in (
                    ('rate bpm', (1, 2, 2, 480, 600, 0, 0, 0), lambda: x.knob('LFO RATE', raw(490))),
                    ('int minus', (1, 1, 2, 600, 11, 0, 0, 0), lambda: x.knob('LFO INT', raw(1023), 1))):
                x.load(with_bits(PROGRAM(0), block(lfo)))
                sel()
                got = picture(x.popup(act), scope())
                with self.subTest(name, setting=setting):
                    self.assertEqual(shot(got), MOCK[name])

    def test_only_on_the_play_screen(self):
        x = Unit()
        for mode in (6, 7, 8, 9, 10, 11):
            x.write(MODE, [mode])
            for act in (lambda: x.switch('LFO MODE', MIDDLE, 1), lambda: x.switch('LFO MODE', 2),
                        lambda: x.knob('LFO RATE', raw(9)), lambda: x.switch('LFO MODE', 1)):
                self.assertEqual(x.popup(act), [], mode)


class Menu(unittest.TestCase):
    def setUp(self):
        x = self.x = Two()
        x.write(SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(MODE, [5])
        x.write(SCREEN_ID + 4, [6, 2])                          # LFO, stock's last entry

    def shown(self, act):
        self.x.write(0x20009ACF, b'\0')
        self.x.take()
        act()
        return picture(self.x.take())

    def test_pictures_match_mockups(self):
        x = self.x
        x.load(with_bits(PROGRAM(0), block((1, 1, 2, 511, 767, 0, 0, 0))))
        for i, name in enumerate(('Wave', 'Mode', 'Target', 'Rate', 'Int', 'Target Osc', 'Key Sync', 'Voice Sync')):
            self.assertEqual(shot(self.shown(lambda: x.button(6))), MOCK['menu LFO2 ' + name], name)
            self.assertEqual(x.entry()[:2], (6, 3 + i))
        x.button(6)
        self.assertEqual(x.entry()[:2], (6, 0))
        x.load(with_bits(PROGRAM(0), block((1, 2, 2, 480, 1, 0, 0, 0))))
        for entry, name in ((6, 'menu rate bpm'), (7, 'menu minus')):
            x.write(SCREEN_ID + 4, [6, entry - 1])
            self.assertEqual(shot(self.shown(lambda: x.button(6))), MOCK[name])

    def test_every_value(self):
        """The knob goes from end to end of each entry and shows the right texts."""
        x = self.x
        words = {0xE3: ['SQR', 'TRI', 'SAW'], 0xE4: ['1-Shot', 'Normal', 'BPM'], 0xE5: ['Cutoff', 'Shape', 'Pitch'],
                 0xE8: ['All', 'VCO1+2', 'VCO2', 'Multi'], 0xE9: ['Off', 'On'], 0xEA: ['Off', 'On']}
        drawn = []
        x.stub(0x08025D88, lambda e: drawn.append(e.read(e.u32(e.u.reg_read(A.UC_ARM_REG_SP) + 12), 16)))
        for i, id_ in enumerate(MENU):
            x.load(with_bits(PROGRAM(0), block((0, 1, 0, 0, 1, 0, 0, 0))))
            x.write(SCREEN_ID + 4, [6, 2 + i])
            x.button(6)
            for _ in range(18):
                x.encoder(-63)
            seen = []
            for _ in range(1023 if id_ in (0xE6, 0xE7) else 5):
                seen.append((x.entry()[2], x.lfo2()[i]))
                if len(seen) in (1, 2, 511, 512, 513, 1023) or id_ in words:
                    drawn.clear()
                    x.call(0x0804AD38)
                    t = [q.split(b'\0')[0].decode() for q in drawn]
                    v = seen[-1][0]
                    want = words[id_][v] if id_ in words else str(v) if id_ == 0xE6 else '%+d' % (v - 511) if v != 511 else '0'
                    self.assertIn(want, t, (hex(id_), v))
                x.encoder(1)
            top = len(words[id_]) - 1 if id_ in words else 1022
            self.assertEqual([v for v, _ in seen], [min(k, top) for k in range(len(seen))], hex(id_))
            self.assertEqual([k for _, k in seen], [v + (id_ == 0xE7) for v, _ in seen], hex(id_))
        self.assertEqual(x.lfo2()[7], 1)

    def test_rate_in_bpm_mode(self):
        """16 steps, each the start of one of the knob's 16 ranges."""
        x = self.x
        x.load(with_bits(PROGRAM(0), block((0, 2, 0, 700, 900, 0, 0, 0))))
        x.write(SCREEN_ID + 4, [6, 5])
        x.button(6)
        self.assertEqual(x.entry(), (6, 6, 10))
        self.assertEqual(x.lfo2()[3], 700)                      # looking doesn't change it
        x.encoder(1)
        self.assertEqual((x.entry()[2], x.lfo2()[3]), (11, 704))
        x.encoder(20)
        self.assertEqual((x.entry()[2], x.lfo2()[3]), (15, 960))
        x.encoder(-20)
        self.assertEqual((x.entry()[2], x.lfo2()[3]), (0, 0))

    def test_panel_updates_open_entry(self):
        """Mode changed on the panel while Rate is open: the entry changes range at once."""
        x = self.x
        x.load(with_bits(PROGRAM(0), block((0, 1, 0, 700, 900, 0, 0, 0))))
        x.write(SCREEN_ID + 4, [6, 5])
        x.button(6)
        self.assertEqual(x.entry()[2], 700)
        x.switch('LFO MODE', MIDDLE, 1)
        x.switch('LFO MODE', 2)
        self.assertEqual(x.entry()[2], 10)
        x.encoder(63)
        self.assertEqual((x.entry()[2], x.lfo2()[3]), (15, 960))
        x.switch('LFO MODE', 1)
        self.assertEqual(x.entry()[2], 960)
        x.encoder(1)
        self.assertEqual(x.lfo2()[3], 961)
        x.knob('LFO RATE', raw(100), 0)
        self.assertEqual(x.entry()[2], 100)
        x.load(PROGRAM(0))

    def test_wrong_numbers(self):
        x = self.x
        s = x.lfo2()
        for id_, v in zip(MENU, (3, 3, 3, 1024, 1023, 4, 2, 2)):
            for q in (v, 0x7FFF, 0xFFFFFFFF):
                x.call(0x08046A2C, id_, q)
        self.assertEqual(x.lfo2(), s)


class Saving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x, cls.stock = Unit(), Unit(STOCK_MAIN)
        cls.lfo2 = lambda self, saved=0: Two.lfo2(self.x, saved)

    def dial(self, s, eg=(0, 0, 0, 0)):
        x = self.x
        T.Saving.set(self, x, eg)
        for i, v in enumerate(s):
            if i == 3 and s[1] == BPM:                          # the menu's 16 steps don't reach every value
                x.call(0x08046A2C, MENU[1], NORMAL)
                x.call(0x08046A2C, MENU[3], v)
                x.call(0x08046A2C, MENU[1], BPM)
            else:
                x.call(0x08046A2C, MENU[i], v - (i == 4))

    def every(self, part):
        x, a, r = self.x, self.stock, random.Random(part)
        for n in range(part, 200, 4):
            s = some(r)
            eg = r.choice(((0, 0, 0, 0), (r.randrange(3), 1, r.randrange(1024), r.randrange(1024))))
            for u in (x, a):
                u.load(PROGRAM(n))
            self.dial(s, eg)
            self.assertEqual(self.lfo2(), s)
            w = x.working()
            self.assertEqual(w, a.working(), n)
            for u in (x, a):
                self.assertEqual(u.write_program(n), 1)
            self.assertEqual(x.read_slot(n), with_bits(a.read_slot(n), block(s, eg)), (n, s, eg))
            self.assertEqual(self.lfo2(1), s)
            x.load(PROGRAM((n + 1) % 200))
            self.assertEqual((self.lfo2(), self.lfo2(1)), (OFF, OFF))
            x.load(x.read_slot(n))
            self.assertEqual((self.lfo2(), self.lfo2(1), x.eg_state()), (s, s, eg))
            self.assertEqual(x.working(), w, n)
        self.assertEqual(x.flash_errors, [])

    def test_off_saves_as_stock(self):
        """LFO2 used and put back to its defaults: byte for byte stock's save."""
        x, a = self.x, self.stock
        for u in (x, a):
            u.load(PROGRAM(9))
        self.dial((2, 0, 1, 5, 900, 3, 1, 1))
        self.dial(OFF)
        for u in (x, a):
            u.write_program(9)
        self.assertEqual(x.read_slot(9), a.read_slot(9))

    def test_older_blocks(self):
        """Programs saved by an early version have zeros where LFO2 is now."""
        x = self.x
        x.load(with_bits(PROGRAM(0), T.block(1, 1, 512, 300)))
        self.assertEqual((x.eg_state(), self.lfo2()), ((1, 1, 512, 300), OFF))

    def test_any_damage_means_no_settings(self):
        x, good = self.x, block((2, 0, 1, 5, 900, 3, 1, 1), (1, 1, 512, 300))
        for bit in range(384):
            b = bytearray(good)
            b[bit >> 3] ^= 1 << (bit & 7)
            x.load(with_bits(PROGRAM(0), b))
            self.assertEqual((x.eg_state(), self.lfo2()), ((0,) * 4, OFF), bit)
        # right check bits, wrong values: use, wave, mode, target, rate, int, int 0, osc
        for put in ({8: 2}, {9: 0x23}, {9: 0x2D}, {9: 0x35}, {11: 4}, {13: 4}, {12: 0, 13: 0}, {14: 0x10}):
            x.load(with_bits(PROGRAM(0), block((1, 1, 2, 5, 900, 0, 0, 0), (1, 1, 512, 300), put)))
            self.assertEqual((x.eg_state(), self.lfo2()), ((0,) * 4, OFF), put)

    def test_dump_and_receive(self):
        x, s = self.x, (2, 2, 1, 77, 900, 3, 1, 1)
        x.load(PROGRAM(6))
        self.dial(s)
        w = x.working()
        d = T.Saving.dump(self, x)
        self.assertEqual(d, with_bits(w, block(s)))
        self.assertEqual((self.lfo2(), self.lfo2(1)), (s, OFF))
        x.load(PROGRAM(50))
        self.dial((0, 1, 0, 1, 2, 0, 0, 1))
        now, w = self.lfo2(), x.working()
        self.assertEqual(x.receive_program(d, 42), 1)
        self.assertEqual((x.working(), self.lfo2(), x.read_slot(42)), (w, now, d))

    def test_what_loading_sends(self):
        """Stock's packets, plus LFO2's four when it is used now or was before."""
        x, a, s = self.x, self.stock, (2, 0, 1, 5, 900, 3, 0, 0)
        for u in (x, a):
            u.load(PROGRAM(1))
        for lfo, n in ((OFF, 0), (s, 4), (s, 4), (OFF, 4), (OFF, 0)):
            plain = a.load(PROGRAM(3))
            got = x.load(with_bits(PROGRAM(3), block(lfo)) if lfo != OFF else PROGRAM(3))
            own = lfo2_only(got)
            self.assertEqual(len(own), n, lfo)
            self.assertEqual({d[1] for _, d in own}, {6, 7, 8, 9} if n else set())
            rest = lambda q: [d for _, d in q if not 6 <= d[1] <= 9 and d[1] not in (0x36, 0x37)]
            self.assertEqual(rest(got), rest(plain))


for _i in range(4):
    setattr(Saving, 'test_write_all_200_part_%d' % _i, lambda self, i=_i: self.every(i))


class Sound(unittest.TestCase):
    """Main chip and voice chip together: LFO2 does what the same settings do on LFO1."""

    def play(self, x, act, ticks=400):
        """Runs both chips' code. The voice chip gets every packet and restart byte of voice 1."""
        c = voicechip.Chip(xdfw.check(T.VSB)['voice'])

        def feed():
            for m, d in x.packets:
                if m & 1:
                    c.packet(bytes([d[0] & 0x80 | 1]) + bytes(d[1:]))
            for _, b in x.bytes:
                if b & 1:
                    c.call(0x08001B50, b)
            x.packets.clear()
            x.bytes.clear()
        act(x)
        out = []
        x.bytes.clear()
        feed()
        c.note()
        for i in range(ticks):
            x.tick()
            feed()
            c.tick(3)
            c.loop()
            out.append(c.out())
        return out

    def program(self, s):
        x = Two(STOCK_MAIN)
        x.load(PROGRAM(0))
        for p, v in zip(STOCK, s):
            x.call(0x08046A2C, p, v)
        return x.working()

    def test_like_lfo1(self):
        off = self.program(OFF)
        flat = self.play(Two(), lambda x: x.load(off))
        for s in ((1, 1, 2, 900, 1000, 0, 0, 0), (2, 1, 0, 950, 100, 0, 0, 0), (0, 1, 1, 1000, 900, 2, 0, 0),
                  (1, 0, 2, 1000, 200, 0, 1, 0)):
            one = self.play(Two(), lambda x: x.load(self.program(s)))
            two = self.play(Two(), lambda x: x.load(with_bits(off, block(s))))
            self.assertNotEqual(one, flat, s)
            self.assertNotEqual(two, flat, s)
            # Settings glide in at first. LFO1's cycle starts at power-on and LFO2's when it comes into use.
            for i in range(len(flat[0])):
                p, q = [[t[i] for t in o[100:]] for o in (one, two)]
                size = max(p) - min(p)
                self.assertLessEqual(abs(max(p) - max(q)), size / 20 + 2, (s, i))
                self.assertLessEqual(abs(min(p) - min(q)), size / 20 + 2, (s, i))

    def test_panel_to_sound(self):
        """SHIFT + LFO MODE to the middle, TARGET to PITCH and INT up: the pitch moves."""
        def act(x):
            x.load(self.program(OFF))
            sent = list(x.packets)
            x.switch('LFO MODE', MIDDLE, 1)
            for go in (lambda: x.switch('LFO TARGET', 2), lambda: x.knob('LFO RATE', raw(1000)), lambda: x.knob('LFO INT', raw(900))):
                go()
                sent += x.packets
            x.packets[:] = sent
        out = self.play(Two(), act)
        self.assertGreater(len({t[1] for t in out[100:]}), 50)


class Room(unittest.TestCase):
    def test_stack(self):
        """Deepest stack use of the new code in the timer interrupt and in the sending task (456 bytes)."""
        x, low = Two(), []
        x.load(with_bits(PROGRAM(0), block((1, 1, 0, 1000, 900, 0, 1, 1))))
        x.u.hook_del(x.stubs.pop(0x0802840C))
        from unicorn import UC_HOOK_CODE
        x.u.hook_add(UC_HOOK_CODE, lambda u, *_: low.append(u.reg_read(A.UC_ARM_REG_SP)))
        x.u.ctl_flush_tb()
        x.write(PENDING, [15])
        x.at(0x080278EC, 0x080278F0, r0=1)
        task = 0x20015100 - min(low)
        low.clear()
        x.write(PENDING, [15])
        x.at(0x0802B0FC, 0x0802B100, r5=0x2000BF14)
        timer = 0x20015100 - min(low)
        print('stack: sending task %d, timer %d' % (task, timer), file=sys.stderr)
        self.assertLess(task, 180)
        self.assertLess(timer, 80)


if __name__ == '__main__':
    unittest.main()
