"""LFO3. In the voice chip it has to be LFO2 once more, and with the others the outputs have to be the sum. On the main
chip LFO1 of stock is what it's compared with, control by control, as LFO2 is in test_lfo2.py."""
import json
import os
import random
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_waves as V2  # noqa: E402
from test_waves import (BASIC_MAIN, BOTTOM, GLIDE, L, LFO1, MIDDLE, PLUS_VOICE, PROGRAM, RANDOM, RSAW, SAW, SG, SH, SQR, T, TOP,  # noqa: E402
                        TRI, Chip, Follower, Two, W, amounts, b7, following, rate, with_bits)
import test_routes as R  # noqa: E402
from test_routes import knob_rate, korg_rate  # noqa: E402
from voicechip import CTL, OUT, PHASE, RATE, VCO  # noqa: E402

with open(os.path.join(V2.common.ROOT, 'tests', 'screens.json')) as _f:
    PICTURES = json.load(_f).get('lfo3')
RECORD, THIRD = 0x2000DC38, 0x20015D00                          # LFO3 in the voice chip and on the main chip
CUTOFF, SHAPE, PITCH = 0, 1, 2
ONESHOT, UNUSED = 4, 64


def random_lfo(r):
    """(rate, amounts, wave, targets) as they are sent"""
    k, a = r.randrange(3), [0, 0, 0]
    a[k] = r.choice((1, -1)) * r.randrange(1, 2000 if k else 200000)
    w = r.choice((SQR, TRI, SAW, TRI | RANDOM, TRI | RANDOM | GLIDE)) | r.choice((0, 0, 0, ONESHOT))
    return r.choice((r.randrange(1, 3_000_000), r.randrange(1, 200_000_000))), a, w, r.choice((63, 27, 18, 36, r.randrange(64)))


class Voice(unittest.TestCase):
    def start(self, osc=(0, 0, 0)):
        c = Chip(PLUS_VOICE)
        c.cmd(0x50, osc)
        c.note(20000)
        c.loop()
        c.cmd(0x4D, [63])
        return c

    @staticmethod
    def send(c, n, s, order=None):
        steps = [lambda: c.cmd(9, [n, s[3]]), lambda: c.cmd(8, [n, s[2]]), lambda: c.cmd(6, [n, *rate(s[0])]),
                 lambda: c.cmd(7, [n, *amounts(*s[1])])]
        for k in order or range(4):
            steps[k]()

    @staticmethod
    def restart(c, n, value=None):
        c.cmd(10, [n]) if value is None else c.cmd(12, [n, *b7(value, 4)])

    def test_alone_it_is_lfo2(self):
        """The same settings, commands and restarts for the one and the other, next to a busy LFO1: the same outputs after
        every interrupt, sounding and silent"""
        r, moved = random.Random(1), set()
        for k in range(60):
            a, b = self.start((k & 1, 0, 0)), self.start((k & 1, 0, 0))
            one, still = random_lfo(r), None
            for c in (a, b):
                W.lfo1(c, one[0], amounts(*one[1]), one[2] & 3, one[3])
            for _ in range(8):
                s, do = random_lfo(r), r.randrange(4)
                value = r.randrange(1 << 28) if s[2] & RANDOM else None
                for c, n in ((a, 0), (b, 1)):
                    self.send(c, n, s)
                    self.restart(c, n, value)
                    c.off() if do == 0 else c.note(4000 + 500 * k) if do == 1 else None
                    c.loop()
                for t in range(60):
                    a.tick(), b.tick()
                    if t % 17 == 16 and do == 2:
                        self.restart(a, 0), self.restart(b, 1)
                    x, y = a.out(), b.out()
                    self.assertEqual(x, y, (k, s, t))
                    moved |= {i for i in range(9) if still and still[i] != x[i]}
                    still = x
        self.assertEqual(moved, set(range(9)))

    def test_all_three(self):
        """Each output is the program's value plus what each LFO makes alone, held at the ends as for one"""
        r, reached = random.Random(2), set()
        for k in range(150):
            sets = [random_lfo(r) for _ in range(3)]
            if k % 3 == 0:                                      # all on the same thing, and far
                for s in sets:
                    q = k // 3 % 3
                    s[1][:] = [0, 0, 0]
                    s[1][q] = (1, -1)[k & 1] * (30000, 4088, 4088)[q]
                sets = [(500000 + 300000 * i, s[1], r.choice((SQR, s[2])), 63) for i, s in enumerate(sets)]
            sets[0] = sets[0][0], sets[0][1], sets[0][2] & 3, sets[0][3]
            alone, all_ = [self.start((0, 0, 0)) for _ in range(3)], self.start((0, 0, 0))
            for c in (*alone, all_):                            # shape knobs at one end or in the middle
                for v in (0, 1):
                    c.cmd(0x12, [v, *b7((0, 8191, 4000)[k % 7 % 3], 2)])
            for i, s in enumerate(sets):
                for c in (alone[i], all_):
                    if i:
                        self.send(c, i - 1, s, r.sample(range(4), 4))
                    else:
                        W.lfo1(c, s[0], amounts(*s[1]), s[2], s[3])
            for i, s in enumerate(sets):
                for c in (alone[i], all_):
                    self.restart(c, i - 1, 0x1234567 * (i + 3) if s[2] & RANDOM else None) if i else c.call(0x08001B50, 0xC1)
                    c.loop()

            def out(i, kind):
                """What this LFO adds now: pitch 0, cutoff 1, shape 2"""
                c, s = alone[i], sets[i]
                if not i:
                    return c.word(LFO1 + 0x20 + 4 * kind) if s[1][kind] else 0
                q = 0 if s[1][0] else 2 if s[1][2] else 1
                if q != kind:
                    return 0
                return c.word(OUT) if q != 1 and i == 1 else c.word(OUT) if q != 1 else None
            for t in range(120):
                before = [[out(i, q) for q in (0, 2)] for i in range(3)]
                due = [all_.word(v + 0x40) & 1 for v in (VCO, VCO + 0x60)]
                for c in (*alone, all_):
                    c.tick()
                if t < 4:
                    continue
                for v in (0, 1):
                    if not due[v]:
                        continue
                    at, both = VCO + 0x60 * v, W.Both()
                    p = sum(before[i][0] for i in range(3) if sets[i][3] >> v & 1)
                    x = W.clamp(all_.word(at + 0x30) + p, 0, 0x95FF)
                    self.assertEqual((all_.word(at + 0x1C), all_.word(at + 0x24)), both.tune(all_, at, x), (k, t, v))
                    h = all_.word(at + 0x44) + sum(before[i][1] for i in range(3) if sets[i][3] >> (3 + v) & 1)
                    reached |= {'below'} if h < -8192 else {'above'} if h > 24575 else {'inside'}
                    self.assertEqual(all_.word(at + 0x38), both.curve(all_, at, W.clamp(h, -8192, 24575)), (k, t, v, h))
                cut = [c.word(LFO1 + 0x24) for c in alone]
                self.assertIn(all_.word(LFO1 + 0x24) - sum(cut), (0, 1, 2, -1, -2))
                if not all_.read(CTL + 2, 1)[0]:
                    free = struct.unpack('<H', all_.read(all_.word(LFO1 + 0x2C) + 0x10 & 0xFFFFFFFF, 2))[0]
                    now = [out(i, 0) for i in range(3)]
                    p = sum(now[i] for i in range(3) if sets[i][3] >> 2 & 1)
                    self.assertEqual(all_.multi()[0], W.clamp(free + p, 0, 0x95FF), (k, t))
                    h = [c.multi()[1] for c in alone]
                    self.assertEqual(all_.multi()[1], W.clamp(W.clamp(h[0] + h[1], -2 ** 31, 2 ** 31 - 1) + h[2], -2 ** 31, 2 ** 31 - 1))
        self.assertEqual(reached, {'below', 'above', 'inside'})

    def test_lfo2_keeps_its_steps(self):
        """LFO1 and LFO2 are the same, interrupt by interrupt, whether LFO3 runs without an amount or not at all."""
        r = random.Random(4)
        for k in range(30):
            a, b = self.start(), self.start()
            one, two = random_lfo(r), random_lfo(r)
            for c in (a, b):
                W.lfo1(c, one[0], amounts(*one[1]), one[2] & 3, one[3])
                self.send(c, 0, two)
            self.send(b, 1, (999999, [0, 0, 0], r.choice((TRI, SAW | ONESHOT, TRI | RANDOM)), 63))
            for _ in range(150):
                a.tick(), b.tick()
                self.assertEqual(a.out(), b.out())

    def test_any_row_of_settings(self):
        """After any row of commands the voice does what one does that got only the last ones."""
        r = random.Random(5)
        for k in range(60):
            a, b = self.start(), self.start()
            sets = [random_lfo(r) for _ in range(2)]
            for _ in range(r.randrange(2, 9)):
                n = r.randrange(2)
                self.send(a, n, random_lfo(r), r.sample(range(4), r.randrange(1, 5)))
                a.tick(r.randrange(5))
            for c in (a, b):
                a_order = r.sample(range(2), 2)
                for n in a_order:
                    self.send(c, n, sets[n], r.sample(range(4), 4))
                for n in (0, 1):
                    c.write(RECORD + 4 if n else 0x2000DC24, bytes(4))
                    self.restart(c, n, 0x7654321) if sets[n][2] & RANDOM else self.restart(c, n)
                    c.write(RECORD + 4 if n else 0x2000DC24, bytes(4))
                c.write(LFO1 + 0x18, bytes(4)), c.write(CTL + 2, b'\0')
                for v in (VCO, VCO + 0x60):
                    c.write(v + 0x40, bytes(4))
            a.tick(6), b.tick(6)
            for _ in range(60):
                a.tick(), b.tick()
                self.assertEqual(a.out()[:6], b.out()[:6], (k, sets))
                self.assertEqual(a.out()[7:], b.out()[7:], (k, sets))
            for q in (0x12, 0x13, 0x72, 0x73):
                self.assertEqual(a.read(VCO + q, 1), b.read(VCO + q, 1))

    def test_not_used(self):
        """The main chip says so: then the interrupt leaves it out, and it costs a few cycles only."""
        n = {}
        for what in ('never', 'off', 'on'):
            c = self.start()
            self.send(c, 0, (1000000, [5000, 0, 0], TRI, 63))
            if what != 'never':
                self.send(c, 1, (1000000, [0, 0, 0], TRI | (UNUSED if what == 'off' else 0), 63))
            c.tick(4)
            n[what] = sum(len(c.count(c.interrupt)) for _ in range(40))
        self.assertEqual(n['never'], n['off'])
        self.assertGreater(n['on'], n['off'] + 100)

    def test_goes_on_in_silence(self):
        """While the voice is silent, LFO3 moves on as LFO2 does, and draws the same random values."""
        for w in (TRI, TRI | RANDOM, TRI | RANDOM | GLIDE):
            c = self.start()
            for n in (0, 1):
                self.send(c, n, (90_000_000, [5000, 0, 0], w, 63))
                self.restart(c, n, 0x1234567 if w & RANDOM else None)
            for flag in (0, 1, 0):
                c.write(CTL, [flag])                            # Korg's flag: 0 is silent
                before = c.word(RECORD + 12)
                c.tick(501)
                self.assertNotEqual(c.word(RECORD + 12), before)
                self.assertEqual(c.word(RECORD + 12), c.word(PHASE))
                self.assertEqual(c.read(RECORD, 8), c.read(0x2000DC20, 8))
            self.assertNotEqual(c.word(RECORD) >> 4 & 0xFFFFFFF, 0x1234567) if w & RANDOM else None

    def test_rates_of_each_other(self):
        """Every LFO can move every other one's rate, two can move one, and in a circle. As with the RATE knobs."""
        r, base = random.Random(6), (400, 600, 800)
        at = LFO1 + 0x14, RATE, RECORD + 16
        for k in range(80):
            c = self.start()
            pairs = [r.choice([t for t in (None, 0, 1, 2) if t != i]) for i in range(3)]
            ints = [r.randrange(-300, 300) for _ in range(3)]
            low = [r.randrange(2) for _ in range(3)]
            c.cmd(0x38, rate(korg_rate(base[0]))), c.cmd(0x3A, [SQR])
            for n in (0, 1):
                self.send(c, n, (korg_rate(base[n + 1]), [0, 0, 0], SQR, 63))
            for a, v in zip((LFO1 + 0x18, PHASE, RECORD + 12), low):
                c.write(a, struct.pack('<I', 0xC0000000 if v else 0x40000000))
            c.cmd(0x0E, b''.join(b7(512 if t is None else ints[i] + 512 | t << 10, 2) for i, t in enumerate(pairs)))
            c.write(0x40000C24, struct.pack('<I', 84 * 1000))
            d = struct.unpack('<2H', c.read(0x0800593C, 4))
            s, j1, j2 = d[0] >> 10 & 1, d[1] >> 13 & 1, d[1] >> 11 & 1
            off = (d[0] & 0x3FF) << 12 | (d[1] & 0x7FF) << 1 | (1 - (j1 ^ s)) << 23 | (1 - (j2 ^ s)) << 22
            c.call(0x08005940 + off - (s << 24))
            for i in range(3):
                turn = sum(-ints[j] if low[j] else ints[j] for j in range(3) if pairs[j] == i)
                got = c.word(at[i]) / 2
                if not turn and not any(p == i for p in pairs):
                    self.assertEqual(got, korg_rate(base[i]))
                else:
                    self.assertTrue(knob_rate(base[i] + turn - 3) * .98 <= got <= knob_rate(base[i] + turn + 3) * 1.02,
                                    (pairs, ints, low, i, got, knob_rate(base[i] + turn)))
            c.cmd(0x0E, b7(512, 2) * 3)
            self.assertEqual([c.word(q) / 2 for q in at], [korg_rate(q) for q in base])        # off: each its own again


# ---- the main chip ----

SWAP = {MIDDLE: BOTTOM, BOTTOM: MIDDLE}


class Stand:
    """LFO3 stands in for LFO2: the tests of LFO2 then drive, see and check LFO3 without knowing."""

    def __init__(self, image=T.MAIN):
        self.modded = image is not T.STOCK_MAIN
        super().__init__(image)

    def lfo2(self, saved=0):
        w, m, t, osc, key, voice, rate_, depth = struct.unpack('<6B2H', self.read(L.LFO + 10 * saved, 10))
        return w, m, t, rate_, depth, osc, key, voice

    def phases(self):
        ran, = struct.unpack('<I', self.read(L.LFO + 24, 4))
        used, rest, again = struct.unpack('<3I', self.read(L.LFO + 40, 12))
        p = list(struct.unpack('<16I', self.read(L.LFO + 56, 64)))
        for i in range(4):
            p[i] = p[i] + (rest + 80920 * ran) // 31250 * used & 0xFFFFFFFF
        return struct.pack('<16I', *(0 if again >> i & 1 else v for i, v in enumerate(p)))

    def switch(self, name, position, shift=0):
        if shift and self.modded:
            if name == 'LFO WAVE' and not isinstance(self, V2.Two):
                name = 'LFO MODE'
            if name != 'LFO WAVE' or isinstance(self, V2.Two):
                position = SWAP.get(position, position)
        return super().switch(name, position, shift)

    def second(self, name, position):
        return super().second(name, position if name == 'LFO WAVE' else SWAP.get(position, position))

    def shown(self, *a):
        k, n, v, q = super().shown(*a)
        for x, y in (('LFO3', 'LFO2'), ('L3 ', 'L2 ')) if self.modded else ():
            n, v = n.replace(x, y), v.replace(x, y)
        return k, n, v, q

    def _send(self, e):
        r = super()._send(e)
        if self.modded and self.packets:
            m, d = self.packets[-1]
            d = bytearray(d)
            if d[1] in (6, 7, 8, 9, 10, 12, 13) and d[2] < 2:   # LFO3 as LFO2, and LFO2 as something else
                d[2] ^= 1
            if d[1] == 14:
                v = [d[i] | d[i + 1] << 7 for i in (2, 6, 4)]
                v = [q & 1023 | (0, 2, 1)[q >> 10] << 10 for q in v]
                d[2:] = b''.join(b7(q, 2) for q in v)
            self.packets[-1] = (m, bytes(d))
        return r

    def call(self, f, *a):
        if self.modded and a and f in (0x08046504, 0x08046A2C) and 0xE3 <= a[0] <= 0xEA:
            old = self.read(0x2001100C, 1)
            self.write(0x2001100C, b'\2')                       # button 3's page has the same numbers
            try:
                return super().call(f, *a)
            finally:
                self.write(0x2001100C, old)
        return super().call(f, *a)

    def write(self, at, data):
        return super().write(self.there(at, len(data)), data)

    def read(self, at, n):
        return super().read(self.there(at, n), n)

    def there(self, at, n):
        """LFO2's settings and counts, but not what the two share"""
        if getattr(self, 'modded', False) and L.LFO <= at and at + n <= L.LFO + 184 and not L.LFO + 20 <= at < L.LFO + 32:
            return at - L.LFO + THIRD
        return at


class Third(Stand, Two):
    pass


class ThirdUnit(Stand, V2.Unit):
    pass


def third_block(lfo=L.OFF, eg=(0, 0, 0, 0), put=None):
    """The stored bytes with LFO3's settings instead of LFO2's: 7 further on"""
    w, m, t, rate_, depth, osc, key, voice = lfo
    b = {} if lfo == L.OFF else dict(enumerate(
        [1, w | m << 2 | t << 4, rate_ & 255, rate_ >> 8, depth & 255, depth >> 8, osc | key << 2 | voice << 3], 15))
    b.update({i + 7 if 8 <= i < 15 else i: v for i, v in (put or {}).items()})
    return T.block(*eg, put=b)


class InPlace:
    """For a class of LFO2's tests"""
    WHERE = ((L, 'Two', Third), (L, 'Unit', ThirdUnit), (L, 'block', third_block), (V2, 'Two', Third), (R, 'Two', Third))

    @classmethod
    def setUpClass(cls):
        cls.old = [(m, n, getattr(m, n)) for m, n, _ in cls.WHERE]
        for m, n, v in cls.WHERE:
            setattr(m, n, v)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        for m, n, v in cls.old:
            setattr(m, n, v)


V1 = V2.V1


class SameAsLfo1(InPlace, V1.Same):
    pass


class Select(InPlace, L.Select):
    test_positions = test_bottom_keeps_the_selection = None     # see test_choosing


class Saving(InPlace, V2.OldSaving):
    def test_older_blocks(self):
        """What a program saved by any earlier version has: zeros"""
        self.x.load(with_bits(PROGRAM(0), T.block(1, 1, 512, 300)))
        self.assertEqual((self.x.eg_state(), self.lfo2()), ((1, 1, 512, 300), L.OFF))


class Waves(InPlace, V2.Main):
    test_menu = test_pictures_match_mockups = test_open_entry_follows_the_panel = None       # see Main
    test_state_fits = test_other_versions = test_plain_programs_are_saved_as_before = None


class Rates(InPlace, R.Main):
    test_pictures = test_open_entry_follows_the_panel = test_other_versions = None

    def aims(self):
        self.assertEqual(self.x.write_program(7), 1)
        b = self.bits(self.x.read_slot(7))
        self.assertIn(b[23], (0, 3, 16, 19))
        return int(b[23] & 3 == 3), b[23] >> 4

    def block(self, byte, lfo=L.OFF, **more):
        return third_block(lfo, put={23: (3 if byte & 2 else 0) | (16 if byte & 4 else 0), **more})


class Main(unittest.TestCase):
    """All three together"""
    IDS = ((0x36, 0x37, 0x3A, 0x38, 0x39), (0xE3, 0xE4, 0xE5, 0xE6, 0xE7))
    POSITION = (TOP, MIDDLE, BOTTOM)

    def setUp(self):
        self.x = Two()
        self.x.watch()

    def get(self, lfo, i):
        self.x.write(0x2001100C, [lfo])
        return self.x.call(0x08046504, i)

    def set(self, lfo, i, v):
        self.x.write(0x2001100C, [lfo])
        self.x.call(0x08046A2C, i, v)

    def lfo(self, i):
        """LFO2's or LFO3's settings"""
        w, m, t, osc, key, voice, rate_, depth = struct.unpack('<6B2H', self.x.read((L.LFO, THIRD)[i - 1], 10))
        return w, m, t, rate_, depth, osc, key, voice

    def bytes(self, slot=7):
        self.assertEqual(self.x.write_program(slot), 1)
        return R.Main.bits(self.x.read_slot(slot))

    def pick(self, lfo):
        self.x.second('LFO MODE', self.POSITION[lfo])

    def test_choosing(self):
        x = self.x
        w = x.working()
        for i in (1, 2, 0, 2, 1, 0):
            x.popups.clear()
            self.pick(i)
            self.assertEqual(x.popups, [(13, 'LFO EDIT', 'LFO%d' % (i + 1), 0)])
            self.assertEqual(x.packets, [])
        self.assertEqual((x.working(), self.lfo(1), self.lfo(2)), (w, L.OFF, L.OFF))

    def test_only_the_chosen_one_changes(self):
        """Every control of the LFO section, for each of the three"""
        x = self.x
        for i in range(3):
            x.load(PROGRAM(0))
            self.pick(i)
            before = x.lfo1(), self.lfo(1), self.lfo(2)
            for n in ('LFO WAVE', 'LFO MODE', 'LFO TARGET'):
                for p in (2, 1, 0):
                    x.popups.clear()
                    x.switch(n, p)
                    self.assertTrue(x.popups[-1][1].startswith('LFO%d' % (i + 1)) if i else 'LFO' in x.popups[-1][1])
            for n in ('LFO RATE', 'LFO INT'):
                for v in (300, 700):
                    x.knob(n, T.raw(v))
                    self.assertTrue(x.popups[-1][1].startswith('LFO%d' % (i + 1)) or not i)
            x.second('LFO WAVE', BOTTOM)
            now = x.lfo1(), self.lfo(1), self.lfo(2)
            self.assertEqual([a != b for a, b in zip(before, now)], [k == i for k in range(3)])
            b = self.bytes()
            self.assertEqual(b[22], 1 << i)
            self.assertEqual((b[8], b[15]), (int(i == 1), int(i == 2)))

    def test_catch_between_two_and_three(self):
        """In Catch mode, a knob turned for LFO3 lets go of LFO2's value, and the other way around."""
        x = self.x
        x.write(L.KNOB_MODE, [1])
        for a, b in ((1, 2), (2, 1)):
            for knob, i in (('LFO RATE', 3), ('LFO INT', 4)):
                x.load(PROGRAM(0))
                self.set(1, 0xE6, 500), self.set(2, 0xE6, 500), self.set(1, 0xE7, 749), self.set(2, 0xE7, 749)
                self.pick(a)
                for v in (0, 1023, 700):
                    x.knob(knob, T.raw(v))
                self.pick(b)
                for v in (100, 90, 80):
                    x.knob(knob, T.raw(v))
                still = self.lfo(a)[i]
                self.pick(a)
                x.knob(knob, T.raw(90))
                self.assertEqual(self.lfo(a)[i], still, (a, knob))       # far from its value: not caught

    def test_every_rate_target(self):
        """SHIFT + LFO TARGET: top LFO1's, middle LFO2's, bottom LFO3's rate. An LFO's own does nothing."""
        x = self.x
        for i in range(3):
            for to in range(3):
                x.load(PROGRAM(0))
                self.pick(i)
                x.popups.clear(), x.packets.clear()
                x.second('LFO TARGET', self.POSITION[to])
                b = self.bytes()
                if i == to:
                    self.assertEqual((x.popups, x.packets, b[23]), ([], [], 0))
                    continue
                self.assertEqual(x.popups, [(13, 'LFO%d TO' % (i + 1), 'L%d RATE' % (to + 1), 0)])
                self.assertEqual(b[23], (to + 1) << 2 * i)
                self.assertEqual({d[1] for _, d in x.packets} >= {0x0E}, True)
                x.load(x.read_slot(7))
                self.pick(i)
                x.popups.clear()
                x.second('LFO TARGET', self.POSITION[to])
                self.assertEqual(x.popups[-1][3], 1)            # * at the saved one
                x.switch('LFO TARGET', SHAPE)
                self.assertEqual(self.bytes()[23], 0)

    def test_menu_target(self):
        """The fourth and fifth value are the two other LFOs"""
        for i, others in ((1, (0, 2)), (2, (0, 1))):
            for k, to in enumerate(others):
                self.x.load(PROGRAM(0))
                self.set(i, 0xE5, 3 + k)
                self.assertEqual((self.get(i, 0xE5), self.bytes()[23]), (3 + k, (to + 1) << 2 * i))
                self.set(i, 0xE5, SHAPE)
                self.assertEqual((self.get(i, 0xE5), self.bytes()[23], self.lfo(i)[2]), (SHAPE, 0, SHAPE))

    def expected(self, s):
        """What the voices should have, from the settings: per LFO wave 0-5, one-shot, target 0-5 (3-5 LFO1's to LFO3's rate), INT"""
        out, route = [], []
        for i, (w, shot, t, v) in enumerate(s):
            if i and w == RSAW:
                v = 1024 - v
            p = self.x.call(0x0802A4B2, v) & 0xFFFFFFFF
            p -= p >> 31 << 32
            out.append((p if t == PITCH else 0, v * 8 - 0x1000 if t == CUTOFF else 0, v * 8 - 0x1000 if t == SHAPE else 0))
            route.append((max(-511, min(511, v - 512)), t - 3) if t > 2 and v != 512 else (0, 0))
        return out, route

    def test_everything_at_random(self):
        """Any row of actions on the panel, in the menu, and of saving and loading: the voices always have what the settings say."""
        x, r = self.x, random.Random(21)
        fresh = lambda: [[x.lfo1()[0], x.lfo1()[1] == 0, x.lfo1()[2], x.lfo1()[4]], [TRI, False, PITCH, 512], [TRI, False, PITCH, 512]]
        s, saved, at, heard = fresh(), [], 0, {}
        for k in range(1800):
            a = r.randrange(9)
            if a == 0:
                at = r.randrange(3)
                self.pick(at)
            elif a == 1:
                to = r.randrange(3)
                x.second('LFO TARGET', self.POSITION[to])
                if to != at:
                    s[at][2] = 3 + to
            elif a == 2:
                s[at][2] = r.randrange(3)
                x.switch('LFO TARGET', s[at][2])
            elif a == 3:
                v, shift = r.choice((0, 1023, r.randrange(1024))), r.randrange(2)
                x.knob('LFO INT', T.raw(v), shift)
                s[at][3] = 512 - v // 2 if shift else 512 + v // 2
            elif a == 4:
                w = r.randrange(6)
                x.second('LFO WAVE', w - 3) if w > 2 else x.switch('LFO WAVE', w)
                s[at][0] = w
            elif a == 5:
                i = r.choice((1, 2))
                w, t = r.randrange(6), r.randrange(5)
                self.set(i, 0xE3, w), self.set(i, 0xE5, t)
                s[i][0], s[i][2] = w, t if t < 3 else 3 if t == 3 else 6 - i
            elif a == 6:
                m = r.randrange(3)
                x.switch('LFO MODE', m)
                s[at][1] = m == 0
            elif a == 7 or not saved:
                self.assertEqual(x.write_program(7), 1)
                saved.append((x.read_slot(7), [list(q) for q in s]))
            else:
                p, q = r.choice([*saved, (PROGRAM(0), None)])
                x.load(p)
                s, at = [list(z) for z in q] if q else fresh(), 0
            for _, d in x.packets:
                if d[1] == 0x39:
                    heard[0, 'to'] = d[2:]
                elif d[1] == 7:
                    heard[d[2] + 1, 'to'] = d[3:]
                elif d[1] == 8:
                    heard[d[2] + 1, 'wave'] = d[3]
                elif d[1] == 14:
                    heard['routes'] = d[2:]
            x.packets.clear()
            want, routes = self.expected(s)
            for i in range(3):
                d = heard.get((i, 'to'))
                if d is None:                                   # LFO1's comes with the first change, and never used ones not at all
                    self.assertTrue(not i or want[i] == (0, 0, 0))
                    continue
                p = d[0] | d[1] << 7 | d[2] << 14
                got = p - (p >> 20 << 21), (d[3] | d[4] << 7) - 0x1000, (d[5] | d[6] << 7) - 0x1000
                self.assertEqual(got, want[i], (k, a, i, s))
                if i:
                    w, shot = s[i][:2]
                    unused = heard[i, 'wave'] & UNUSED
                    self.assertEqual(heard[i, 'wave'] & ~UNUSED, {SH: TRI | RANDOM, SG: TRI | RANDOM | GLIDE, RSAW: SAW}.get(w, w) | shot * 4)
                    if unused:                                  # said only when nothing needs it
                        self.assertEqual((i, want[2], [t for v, t in routes if v and t == 2]), (2, (0, 0, 0), []))
                        self.assertEqual(routes[2][0], 0)
            d = heard.get('routes', b7(512, 2) * 3)
            got = [(q & 1023, q >> 10) for q in (d[j] | d[j + 1] << 7 for j in (0, 2, 4))]
            self.assertEqual([(q - 512, t) if q != 512 else (0, 0) for q, t in got], routes, (k, a, s))

    def test_restarts_side_by_side(self):
        """LFO2 and LFO3 restart at the same timer interrupts as each would alone, and LFO3 as LFO2 does with the same settings."""
        r, count = random.Random(3), 0
        for k in range(8):
            sets = [(r.randrange(3), 2 if k & 1 and i else 1, r.randrange(3), r.randrange(900, 1024), r.choice((300, 900)), 0, 1,
                     r.randrange(2)) for i in range(2)]
            both, a, b, c = [Two() for _ in range(4)]
            two, three = L.block(sets[0]), third_block(sets[1])
            mixed = L.block(sets[0], put={15 + j: v for j, v in enumerate(
                [1, sets[1][0] | sets[1][1] << 2 | sets[1][2] << 4, sets[1][3] & 255, sets[1][3] >> 8, sets[1][4] & 255, sets[1][4] >> 8,
                 sets[1][5] | sets[1][6] << 2 | sets[1][7] << 3])})
            for x, p in ((both, mixed), (a, two), (b, three), (c, L.block(sets[1]))):
                x.load(with_bits(PROGRAM(0), p))
            for t in range(2500):
                do = r.random()
                for x in (both, a, b, c):
                    x.packets.clear()
                    x.note(0, 1 << t % 4) if do < .002 else x.clock() if do < .4 else x.tick()
                got = [sorted((d[2], m) for m, d in x.packets if d[1] == 10) for x in (both, a, b, c)]
                self.assertEqual(got[0], sorted(got[1] + got[2]), (k, t))
                self.assertEqual([m for _, m in got[2]], [m for _, m in got[3]], (k, t))
                count += len(got[0])
        self.assertGreater(count, 100)

    def test_other_versions(self):
        """Version 1 and stock leave LFO3 out and play the rest. What a later version wrote is off."""
        x, one, stock = self.x, L.Two(BASIC_MAIN), L.Two(L.STOCK_MAIN)
        s = (1, 1, 2, 321, 222, 2, 1, 1)
        p = with_bits(PROGRAM(5), L.block(s, put={15: 1, 16: 2 | 1 << 2 | 0 << 4, 17: 9, 18: 1, 19: 7, 20: 3, 21: 6, 22: 7, 23: 2 << 4 | 3}))
        one.load(p), stock.load(p), x.load(p)
        self.assertEqual((one.lfo2(), self.lfo(1), self.lfo(2)), (s, s, (2, 1, 0, 265, 775, 2, 1, 0)))
        self.assertEqual((x.lfo1(), one.lfo1()), (stock.lfo1(), stock.lfo1()))
        self.assertEqual(self.bytes()[22:24], bytes([7, 2 << 4 | 3]))
        for byte in range(256):
            x.load(with_bits(PROGRAM(5), L.block(s, put={23: byte})))
            good = byte < 64 and byte & 3 != 1 and byte >> 2 & 3 != 2 and byte >> 4 != 3
            self.assertEqual(self.bytes()[23], byte if good else 0)
            self.assertEqual(self.lfo(1), s)

    def test_menu_page(self):
        """Button 3 has LFO3's page, button 2 still LFO2's. Every entry from end to end, with its texts. Their
        names are in the pictures."""
        x, drawn = self.x, []
        waves = ['SQR', 'TRI', 'SAW', 'Sample & Hold', 'Sample & Glide', 'Reverse Saw']
        off, number, signs = ['Off', 'On'], [str(v) for v in range(1024)], ['%+d' % v if v else '0' for v in range(-511, 512)]
        x.stub(0x08025D88, lambda e: drawn.append(e.read(e.u32(e.u.reg_read(L.A.UC_ARM_REG_SP) + 12), 24)))
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])

        def texts():
            drawn.clear()
            x.call(0x0804AD38)
            return [q.split(b'\0')[0].decode() for q in drawn]
        for page, other in ((2, 'LFO2 Rate'), (1, 'LFO3 Rate')):
            x.load(with_bits(PROGRAM(0), (L.block, third_block)[page - 1]((0, 1, 0, 0, 1, 0, 0, 0))))
            still = self.lfo(3 - page)
            x.write(T.SCREEN_ID + 4, [0, 0])
            for n, (entry, values) in enumerate((
                    (' Wave', waves), (' Mode', ['1-Shot', 'Normal', 'BPM']), (' Target', ['Cutoff', 'Shape', 'Pitch', 'LFO1 Rate', other]),
                    (' Rate', number), (' Int', signs), (' Target Osc', ['All', 'VCO1+2', 'VCO2', 'Multi']), (' Key Sync', off),
                    (' Voice Sync', off))):
                x.button(page)
                self.assertEqual(x.entry()[:2], (page, n))
                for _ in range(20):
                    x.encoder(-63)
                for v in range(len(values) + 1):
                    v = min(v, len(values) - 1)
                    self.assertEqual(x.entry()[2], v, entry)
                    if v < 8 or v > len(values) - 3 or v == 511:
                        self.assertIn(values[v], texts())
                    x.encoder(1)
                x.call(0x08046A2C, 0xE4, 1)
            x.button(page)
            self.assertEqual(x.entry()[:2], (page, 0))
            self.assertEqual(self.lfo(3 - page), still)
            self.assertEqual(self.lfo(page), (2, 1, PITCH, 1023, 1023, 3, 1, 1))     # the last normal target is kept

    def test_open_entry_follows_the_panel(self):
        x = self.x
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        self.pick(2)
        x.write(T.SCREEN_ID + 4, [2, 7])
        x.button(2)
        self.assertEqual(x.entry()[:2], (2, 0))
        for p in (TOP, MIDDLE, BOTTOM):
            x.second('LFO WAVE', p)
            self.assertEqual(x.entry()[2], p + 3)
        x.button(2), x.button(2)
        x.second('LFO TARGET', MIDDLE)
        self.assertEqual(x.entry()[2], 4)
        x.second('LFO TARGET', TOP)
        self.assertEqual(x.entry()[2], 3)
        x.button(2)
        x.knob('LFO RATE', T.raw(345))
        self.assertEqual(x.entry()[1:], (3, 345))

    def test_stack(self):
        """The new code's deepest use of the stack with all three LFOs busy: the sending task has 712 bytes, of which
        stock uses 104."""
        from unicorn import UC_HOOK_CODE
        x, low, used = self.x, [], []
        for i in range(3):
            self.set(i, 0xEB if not i else 0xE3, SH), self.set(i, 0x39 if not i else 0xE7, 900)
        x.u.hook_del(x.stubs.pop(0x0802840C))
        x.u.hook_add(UC_HOOK_CODE, lambda u, *_: low.append(u.reg_read(L.A.UC_ARM_REG_SP)))
        x.u.ctl_flush_tb()
        for where in ((0x080278EC, 0x080278F0, dict(r0=1)), (0x0802B0FC, 0x0802B100, dict(r5=0x2000BF14))):
            x.write(L.PENDING, [15]), x.write(THIRD + 52, [15]), x.write(L.LFO + 188, [15]), x.write(L.LFO + 28, bytes(4))
            low.clear()
            x.at(where[0], where[1], **where[2])
            used.append(0x20015100 - min(low))
        print('stack: sending task %d, timer %d' % tuple(used), file=sys.stderr)
        self.assertLess(used[0], 250)
        self.assertLess(used[1], 100)

    def test_pictures(self):
        """Every new screen"""
        x, got = Two(), {}
        x.second('LFO MODE', TOP)
        got['edit'] = x.popup(lambda: x.second('LFO MODE', BOTTOM)), T.scope()
        for n, act in (('wave', lambda: x.switch('LFO WAVE', 2)), ('wave 2', lambda: x.second('LFO WAVE', 1)),
                       ('mode', lambda: x.switch('LFO MODE', 2)), ('target', lambda: x.switch('LFO TARGET', 0)),
                       ('to 1', lambda: x.second('LFO TARGET', TOP)), ('to 2', lambda: x.second('LFO TARGET', MIDDLE)),
                       ('int', lambda: x.knob('LFO INT', T.raw(511))), ('rate', lambda: x.knob('LFO RATE', T.raw(511)))):
            got[n] = x.popup(act), T.scope()
        for i in (0, 1):
            self.x = x
            self.pick(i)
            got['%d to 3' % (i + 1)] = x.popup(lambda: x.second('LFO TARGET', BOTTOM)), T.scope()
        x.load(with_bits(PROGRAM(0), third_block((1, 1, 2, 511, 767, 0, 0, 0))))
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        for i in range(8):
            x.write(0x20009ACF, b'\0')
            x.take()
            x.button(2)
            got['menu %d' % (i + 1)] = x.take(), ()
        shots = {k: T.picture(*v) for k, v in got.items()}
        if os.environ.get('XD_PICTURES'):                       # to look at them
            with open(os.environ['XD_PICTURES'], 'w') as f:
                json.dump(shots, f)
        self.assertEqual({k: T.shot(v) for k, v in shots.items()}, PICTURES)


if __name__ == '__main__':
    unittest.main()
