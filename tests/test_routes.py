"""Version 2: another LFO's rate as a target. Here LFO1 and LFO2, and with LFO3 in test_lfo3.py."""
import json
import os
import random
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_waves as V2  # noqa: E402
from test_waves import (BASIC_MAIN, BOTTOM, GLIDE, L, LFO1, MIDDLE, ONE, PLUS_VOICE, PROGRAM, RANDOM, REVERSE, RSAW, SAW, SG,  # noqa: E402
                        SH, SQR, T, TOP, TRI, Chip, Two, amounts, b7, rate, signed, with_bits)
from voicechip import OUT, PHASE, RATE  # noqa: E402

with open(os.path.join(V2.common.ROOT, 'tests', 'screens.json')) as _f:
    PICTURES = json.load(_f).get('routes')
P_INT, P_TARGET, INT2, TARGET2 = 0x39, 0x3A, 0xE7, 0xE5            # menu numbers, LFO1 and LFO2
CUTOFF, SHAPE, PITCH, OTHER, THIRD = range(5)                   # OTHER: the other LFO's rate, THIRD: LFO3's
FULL = 511


def packet(on1, on2):          # LFO2 on LFO1, LFO1 on LFO2, and nothing for LFO3
    return b7(on2 + 512 | 1 << 10, 2) + b7(on1 + 512, 2) + b7(512, 2)


def korg_rate(knob):
    """What Korg's code sends for this position of the RATE knob"""
    a, b = struct.unpack_from('<2I', L.STOCK_MAIN, 0x68EE8 + 4 * (knob >> 3))
    return (a + ((knob & 7) * (b - a) >> 3)) // 81


def knob_rate(knob):
    """The same in between, and with the knob's ends"""
    k = max(0, min(1022.999, knob))
    a, b = korg_rate(int(k)), korg_rate(int(k) + 1)
    return a + (b - a) * (k % 1)


def stored(program):
    """The mod's bits in a program's sequence"""
    return [program[0xA0 + 0x3C + (i >> 2) * 0x34 + (i & 3) * 7] >> 2 for i in range(64)]


class Voice(unittest.TestCase):
    """The voice chip against the definition: the rate is what Korg's RATE knob gives, turned by INT times the wave."""
    RATES = LFO1 + 0x14, RATE
    CLOSE, STEPS = .02, 3                                       # the mod has its own, simpler lines for the knob's curve

    def chip(self, w1=TRI, w2=TRI, k1=600, k2=600, shot=0, target='pitch', int1=1, int2=1):
        c = Chip(PLUS_VOICE)
        c.note()
        c.loop()
        self.k = dict(pitch=1048575, cutoff=4000, shape=4095)[target]
        at = c.read(0x0800593C, 4)                              # the main loop's call
        a, b = struct.unpack('<2H', at)
        d = (a & 0x3FF) << 12 | (b & 0x7FF) << 1
        s, j1, j2 = a >> 10 & 1, b >> 13 & 1, b >> 11 & 1
        d |= (1 - (j1 ^ s)) << 23 | (1 - (j2 ^ s)) << 22
        self.job, self.time = 0x08005940 + (d - (s << 24)), 0
        c.cmd(0x39, amounts(**{target: int1 * self.k})), c.cmd(0x4D, [0x3F])
        self.knob(c, 0, k1), self.knob(c, 1, k2)
        if w1 > 2:
            c.cmd(0x0D, [2, {SH: 0, SG: GLIDE, RSAW: REVERSE}[w1]])
        c.cmd(0x3A, [min(w1, 3) | shot])
        c.cmd(7, [0, *amounts(**{target: int2 * self.k})]), c.cmd(9, [0, 0x3F])
        c.cmd(8, [0, (TRI | RANDOM | (GLIDE if w2 == SG else 0) if w2 in (SH, SG) else w2) | shot])
        for n in (0, 2):
            c.cmd(0x0C, [n, *b7(0x3456789 + n, 4)]) if (w2, w1)[n // 2] in (SH, SG) else None
        return c

    @staticmethod
    def knob(c, n, k):
        c.cmd(6, [0, *rate(korg_rate(k))]) if n else c.cmd(0x38, rate(korg_rate(k)))

    def turn(self, c, ticks=0, us=100):
        """Time passes, and the main loop comes by"""
        c.tick(ticks)
        self.time += 84 * us
        c.write(0x40000C24, struct.pack('<I', self.time & 0xFFFFFFFF))
        c.call(self.job)

    def rates(self, c):
        return [c.word(a) / 2 for a in self.RATES]

    def near(self, got, knob, *why):
        low, high = knob_rate(knob - self.STEPS) * (1 - self.CLOSE), knob_rate(knob + self.STEPS) * (1 + self.CLOSE)
        self.assertTrue(low <= got <= high, (knob, got, knob_rate(knob), *why))

    def test_knob(self):
        """With a square at its top and bottom: as if the RATE knob stood INT steps further up or down"""
        r = random.Random(3)
        for n in (0, 1):
            c = self.chip(SQR, SQR)
            for i in range(700):
                k, d, low = r.choice((0, 1023, r.randrange(1024))), r.choice((FULL, -FULL, 1, r.randrange(-FULL, FULL + 1))), r.randrange(2)
                self.knob(c, n, k)
                c.write((PHASE, LFO1 + 0x18)[n], struct.pack('<I', 0xC0000000 if low else 0x40000000))
                c.cmd(0x0E, packet(*((d, 0) if n == 0 else (0, d))))
                self.turn(c)
                self.near(self.rates(c)[n], k + (-d if low else d), k, d) if d else None
                self.assertGreaterEqual(self.rates(c)[n], korg_rate(0))
                self.assertLessEqual(self.rates(c)[n], korg_rate(1023))

    def test_follows_every_wave(self):
        """The wave that turns the knob is the one that the control interrupt makes, for every pair and both ways."""
        for w1 in range(6):
            for w2 in (SQR, TRI, SAW, SH, SG):
                for n in (0, 1):
                    c, d = self.chip(w1, w2, 990, 1010), (-1) ** w1 * 200
                    c.cmd(0x0E, packet(*((d, 0) if n == 0 else (0, d))))
                    seen = set()
                    for _ in range(40):
                        self.turn(c, 60)
                        x = c.word((OUT, LFO1 + 0x20)[n]) / self.k
                        seen.add(round(x, 2))
                        self.near(self.rates(c)[n], (990, 1010)[n] + d * x, w1, w2, n, x)
                    if (w1 if n else w2) in (TRI, SAW, RSAW, SG):
                        self.assertGreater(len(seen), 10)

    def test_both_at_once(self):
        """Each one turns the other's knob. Nothing leaves the knob's range, and both keep running."""
        r = random.Random(4)
        for _ in range(12):
            c = self.chip(r.randrange(6), r.choice((SQR, TRI, SAW, SH, SG)), r.randrange(1024), r.randrange(1024))
            c.cmd(0x0E, packet(r.choice((FULL, -FULL)), r.choice((FULL, -FULL))))
            for _ in range(60):
                self.turn(c, 30)
                for v in self.rates(c):
                    self.assertTrue(korg_rate(0) <= v <= korg_rate(1023))

    def test_center_is_exact(self):
        """No turn, no change: what the main chip sent, to the last bit when it's off, and very nearly while it's on"""
        r = random.Random(8)
        for n in (0, 1):
            c = self.chip(TRI, TRI)
            for _ in range(300):
                k = r.randrange(1024)
                self.knob(c, n, k)
                c.write((PHASE, LFO1 + 0x18)[n], bytes(4))      # a triangle starts at 0
                c.cmd(0x0E, packet(*((FULL, 0) if n == 0 else (0, FULL))))
                self.turn(c)
                self.assertLessEqual(abs(self.rates(c)[n] / korg_rate(k) - 1), .001, k)
                c.cmd(0x0E, packet(0, 0))
                self.assertEqual(self.rates(c)[n], korg_rate(k))

    def test_new_rate_while_it_moves(self):
        """A new rate from the main chip counts at once"""
        for n in (0, 1):
            c = self.chip(SQR, SQR, 300, 300)
            c.cmd(0x0E, packet(*((100, 0) if n == 0 else (0, 100))))
            for k in (300, 700, 450):
                self.knob(c, n, k)
                self.turn(c)
                self.near(self.rates(c)[n], k + 100)

    def test_tempo_rates_beyond_the_knob(self):
        """In BPM mode a rate can be faster than the knob's. Off: untouched."""
        for n in (0, 1):
            c = self.chip(SQR, TRI if n else SQR)
            c.cmd(6, [0, *rate(2_000_000)]) if n else c.cmd(0x38, rate(2_000_000))
            self.turn(c)
            self.assertEqual(self.rates(c)[n], 2_000_000)
            c.cmd(0x0E, packet(100, 100))
            self.turn(c)
            self.assertLessEqual(self.rates(c)[n], korg_rate(1023))

    def test_modulator_needs_nothing_else(self):
        """An LFO that only turns the other's knob has no amount of its own."""
        for w in (SQR, TRI, SAW, SH, SG):
            for n in (0, 1):
                c = self.chip(w, w, *((600, 1000) if n == 0 else (1000, 600)), int1=not n, int2=n)
                c.cmd(0x0E, packet(*((300, 0) if n == 0 else (0, 300))))
                seen = set()
                for _ in range(60):
                    self.turn(c, 60)
                    seen.add(self.rates(c)[n])
                self.assertGreater(len(seen), 1 if w in (SQR, SH) else 20, (w, n))

    def test_one_shot(self):
        """A triangle's first half only: the rate goes up and back to the knob's, and never below."""
        for n in (0, 1):
            c = self.chip(TRI, TRI, 500, 500, shot=4)
            self.knob(c, 1 - n, 1023)
            c.cmd(0x3A if n else 8, [TRI | 4] if n else [0, TRI | 4])
            c.cmd(0x0E, packet(*((300, 0) if n == 0 else (0, 300))))
            top = 0
            for _ in range(60):
                self.turn(c, 60)
                v = self.rates(c)[n]
                top = max(top, v)
                self.assertGreater(v, korg_rate(500) * .99)
            self.assertGreater(top, korg_rate(780))
            self.assertLess(abs(self.rates(c)[n] / korg_rate(500) - 1), .001)

    def test_off_is_exactly_as_before(self):
        for w in ((TRI, TRI), (SH, SG), (RSAW, SQR)):
            for target in ('pitch', 'shape', 'cutoff'):
                a, b = self.chip(*w, target=target), self.chip(*w, target=target)
                b.cmd(0x0E, packet(300, -300)), self.turn(b), b.cmd(0x0E, packet(0, 0))
                for _ in range(300):
                    a.tick(), self.turn(b, 1)
                    self.assertEqual(a.out(), b.out())

    def test_not_in_every_pass(self):
        """At most every 0.1 ms, also when the counter starts over. Korg's own job comes every time."""
        c = self.chip(SQR, SQR)
        c.cmd(0x0E, packet(200, 0))
        self.time = 0xFFFFFFFF - 84 * 250
        done = 0
        for _ in range(100):
            c.write(LFO1 + 0x14, bytes(4))
            seen, h = [], c.u.hook_add(4, lambda uc, at, size, _: seen.append(at), begin=0x08001774, end=0x08001774)
            self.turn(c, us=20)
            c.u.hook_del(h)
            self.assertEqual(len(seen), 1)
            done += c.word(LFO1 + 0x14) != 0
        self.assertIn(done, (19, 20, 21))

    def test_wrong_packets(self):
        c = self.chip()
        c.cmd(0x0E, packet(100, -100))
        before = c.read(0x2000DC00, 0x60)
        off = b7(512, 2)
        for d in (b7(0, 2) + off * 2, off + b7(1024, 2) + off, b7(3 << 10 | 700, 2) + off * 2, b7(16383, 2) * 3):
            c.cmd(0x0E, d)
            self.assertEqual(c.read(0x2000DC00, 0x60), before)

    def test_nothing_else_is_touched(self):
        c = self.chip()
        c.write(0x2000DC5C, b'\xA5' * 0x64)
        c.cmd(0x0E, packet(FULL, FULL))
        for _ in range(20):
            self.turn(c, 5)
        self.assertEqual(c.read(0x2000DC5C, 0x64), b'\xA5' * 0x64)


class Main(unittest.TestCase):
    """Controls, saving and what is sent"""

    def setUp(self):
        self.x = Two()
        self.x.watch()
        self.voices = {}

    def get(self, i):
        return self.x.call(0x08046504, i)

    def set(self, i, v):
        self.x.call(0x08046A2C, i, v)

    def pick(self, lfo):
        self.x.second('LFO MODE', TOP if lfo == 1 else MIDDLE)

    def aim(self, lfo):
        """SHIFT + LFO TARGET, at the other LFO's position"""
        self.pick(lfo)
        self.x.popups.clear()
        self.x.second('LFO TARGET', MIDDLE if lfo == 1 else TOP)

    def hear(self):
        """What the voices have now: LFO1's and LFO2's amounts (pitch, cutoff, shape), and the INT each gives the other"""
        for _, d in self.x.packets:
            if d[1] in (0x39, 7):
                q = d[2 if d[1] == 0x39 else 3:]
                pitch = q[0] | q[1] << 7 | q[2] << 14
                self.voices[d[1]] = (pitch - (pitch >> 20 << 21), (q[3] | q[4] << 7) - 0x1000, (q[5] | q[6] << 7) - 0x1000)
            elif d[1] == 0x0E:
                v = [d[i] | d[i + 1] << 7 for i in (2, 4, 6)]
                assert v[2] == 512 and v[0] >> 10 in (0, 1) and v[1] >> 10 == 0
                self.voices[d[1]] = tuple((q & 1023) - 512 for q in v[:2])
        self.x.packets.clear()
        return self.voices.get(0x39), self.voices.get(7, (0, 0, 0)), self.voices.get(0x0E, (0, 0))

    def want(self, t1, int1, t2, int2, rsaw2=0):
        """The same from the settings. INT 0-1023, 512 is none"""
        out, to = [], []
        for t, v, turn in ((t1, int1, 0), (t2, int2, rsaw2)):
            if turn:
                v = 1024 - v
            n = v * 8 - 0x1000
            pitch = self.x.call(0x0802A4B2, v) & 0xFFFFFFFF
            pitch -= pitch >> 31 << 32
            out.append((pitch if t == PITCH else 0, n if t == CUTOFF else 0, n if t == SHAPE else 0))
            to.append(max(-511, min(511, v - 512)) if t == OTHER else 0)
        return out[0], out[1], tuple(to)

    def test_switch(self):
        """SHIFT + LFO TARGET at the other LFO's position. Its own does nothing."""
        x = self.x
        for lfo, own, other in ((1, TOP, MIDDLE), (2, MIDDLE, TOP)):
            for normal in (PITCH, SHAPE, CUTOFF):
                x.load(PROGRAM(0))
                self.pick(lfo)
                x.switch('LFO TARGET', normal)
                x.popups.clear()
                x.packets.clear()
                before = x.lfo1(), x.lfo2()
                x.second('LFO TARGET', own)
                self.assertEqual((x.popups, x.packets), ([], []))
                x.second('LFO TARGET', other)
                self.assertEqual(x.popups, [(13, 'LFO%d TO' % lfo, 'L%d RATE' % (3 - lfo), 0)])
                x.popups.clear()
                x.second('LFO TARGET', own)
                self.assertEqual((x.popups, self.aims()[lfo - 1]), ([], 1))
                self.assertEqual((x.lfo1(), x.lfo2()), before)  # the normal target is kept for older versions

    def aims(self):
        """As it would be saved"""
        self.assertEqual(self.x.write_program(7), 1)
        b = self.bits(self.x.read_slot(7))
        assert b[23] in (0, 2, 4, 6)
        return b[23] >> 1 & 1, b[23] >> 2 & 1

    @staticmethod
    def bits(program):
        b, s = bytearray(), stored(program)
        for i in range(0, 64, 4):
            n = s[i] << 18 | s[i + 1] << 12 | s[i + 2] << 6 | s[i + 3]
            b += bytes((n >> 16, n >> 8 & 255, n & 255))
        return b

    def test_int_sets_how_much(self):
        """LFO INT does for this target what it does for the others, over its whole way and with SHIFT below 0.
        Its number on the screen and in the menu is the usual one."""
        x = self.x
        self.set(INT2, 511), self.set(P_INT, 512)
        for lfo in (1, 2):
            self.aim(lfo)
            for shift in (0, 1):
                for v in range(0, 1024, 7):
                    x.popups.clear()
                    x.knob('LFO INT', T.raw(v), shift)
                    now = self.get(P_INT) if lfo == 1 else self.get(INT2) + 1
                    self.assertEqual(now, 512 - v // 2 if shift else 512 + v // 2)
                    a, b, to = self.hear()
                    self.assertEqual(to[lfo - 1], max(-511, now - 512))
                    self.assertEqual((a, b)[lfo - 1] or (0, 0, 0), (0, 0, 0))
                    if lfo == 2:
                        self.assertEqual(x.popups[-1][:3], (12, 'LFO2 INT', '%+d' % (now - 512) if now != 512 else '0'))

    def test_target_goes_back(self):
        """LFO TARGET without SHIFT: every position, also the one that Korg's code thinks is set already"""
        x = self.x
        for lfo in (1, 2):
            for normal in (PITCH, SHAPE, CUTOFF):
                for back in (PITCH, SHAPE, CUTOFF):
                    self.pick(lfo)
                    self.set(P_INT, 900), self.set(INT2, 800)
                    x.switch('LFO TARGET', normal)
                    self.aim(lfo)
                    self.hear()
                    x.popups.clear()
                    x.switch('LFO TARGET', back)
                    self.assertEqual(self.aims()[lfo - 1], 0)
                    self.assertEqual((x.lfo1() if lfo == 1 else x.lfo2())[2], back)
                    s = [x.lfo1(), x.lfo2()]
                    self.assertEqual(self.hear()[lfo - 1], self.want(s[0][2], s[0][4], s[1][2], s[1][4])[lfo - 1])
                    self.assertEqual(self.voices[0x0E][lfo - 1], 0)
                    self.assertEqual(len(x.popups), 1)

    def test_menu(self):
        """LFO2's Target has it as a fourth value, and LFO3's rate as the fifth. LFO1 has no such entry, as in stock."""
        x = self.x
        self.set(TARGET2, OTHER)
        self.assertEqual((self.get(TARGET2), self.aims()), (3, (0, 1)))
        for v in (5, 255, 0x7FFF, 0xFFFFFFFF):
            self.set(TARGET2, v)
            self.assertEqual(self.get(TARGET2), 3)
        self.set(TARGET2, SHAPE)
        self.assertEqual((self.get(TARGET2), self.aims()), (SHAPE, (0, 0)))
        for i in range(0xEC, 0xF0):                             # 2.22 had more entries
            self.set(i, 1)
            self.assertEqual(self.get(i), 0)
        self.assertEqual(self.aims(), (0, 0))

    def test_open_entry_follows_the_panel(self):
        x = self.x
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        self.pick(2)
        x.write(T.SCREEN_ID + 4, [1, 1])
        x.button(1)
        self.assertEqual(x.entry()[:2], (1, 2))
        x.second('LFO TARGET', TOP)
        self.assertEqual(x.entry()[2], 3)
        x.switch('LFO TARGET', MIDDLE)
        self.assertEqual(x.entry()[2], SHAPE)

    def test_midi(self):
        """INT by MIDI still counts, a target by MIDI ends it"""
        x = self.x
        self.aim(1)
        for v in (100, 512, 1000):
            x.call(0x0804528C, P_INT, 4, v, 1)
            self.assertEqual(self.hear()[2][0], v - 512)
        x.call(0x0804528C, P_TARGET, 4, SHAPE, 1)
        s = x.lfo1()
        self.assertEqual((s[2], self.aims()[0], self.hear()[2][0]), (SHAPE, 0, 0))
        self.assertEqual(self.voices[0x39], self.want(SHAPE, 1000, 0, 512)[0])

    def with_lane(self, param):
        """A sequence with a motion for this parameter on step 1 only"""
        x = self.x
        p = bytearray(PROGRAM(0))
        p[172:174], p[174:176], p[182:184] = b'\1\0', bytes([3, param]), b'\1\0'
        p[0xDB] = p[0xDB] & 0xFC | 1
        x.load(bytes(p))
        self.assertEqual(x.call(0x08050438, 0, 0, 0, 0), 1)
        self.set(P_INT, 700)
        self.hear()

    def test_target_motion_only_borrows_it(self):
        """The step plays its normal target, the next one the program's again. Saving in between keeps the program's."""
        x = self.x
        for aimed in (0, 1):
            self.with_lane(P_TARGET)
            x.switch('LFO TARGET', PITCH)
            if aimed:
                self.aim(1)
            program = self.want(OTHER if aimed else PITCH, 700, PITCH, 512)
            self.assertEqual(self.hear(), program)
            for _ in range(3):
                x.call(0x080208B0, 0, 0, 0)
                self.assertEqual(self.hear(), self.want(SHAPE, 700, PITCH, 512))
                self.assertEqual(self.aims(), (aimed, 0))
                x.call(0x080208B0, 1, 0, 0)
                self.assertEqual(self.hear(), program)
        for act, t in ((lambda: x.switch('LFO TARGET', CUTOFF), CUTOFF), (lambda: x.call(0x0804528C, P_TARGET, 4, CUTOFF, 1), CUTOFF),
                       (lambda: x.switch('LFO TARGET', PITCH), PITCH)):
            self.with_lane(P_TARGET)                            # a choice while the step plays counts
            x.switch('LFO TARGET', SHAPE), x.switch('LFO TARGET', PITCH)
            self.aim(1)
            x.call(0x080208B0, 0, 0, 0)
            act()
            x.call(0x080208B0, 1, 0, 0)
            self.assertEqual((self.aims()[0], self.hear()), (0, self.want(t, 700, PITCH, 512)))

    def test_int_motion(self):
        """An INT motion turns the other LFO's rate, and then the program's INT counts again."""
        x = self.x
        self.with_lane(P_INT)
        self.aim(1)
        self.assertEqual(self.hear()[2], (188, 0))
        for _ in range(3):
            x.call(0x080208B0, 0, 0, 0)
            a, _, to = self.hear()
            self.assertNotEqual(to[0], 188)
            self.assertEqual(a, (0, 0, 0))
            x.call(0x080208B0, 1, 0, 0)
            self.assertEqual(self.hear()[2], (188, 0))

    def test_recording_and_held_steps(self):
        """A motion can't hold it: nothing is recorded, and a held step leaves the program alone."""
        x, told = self.x, []
        x.stub(0x08044D2C, lambda e: told.append(e.args()[0]))
        self.aim(1)
        self.assertEqual(told, [])
        x.stub(0x0802071C, lambda e: 1)
        self.hear()
        for p in (TOP, MIDDLE, BOTTOM):
            x.switch('LFO TARGET', p)
            x.second('LFO TARGET', p)                           # LFO3's too
        self.assertEqual((self.aims()[0], self.hear()[2][0]), (1, x.lfo1()[4] - 512))
        x.stub(0x0802071C, lambda e: 0)
        x.switch('LFO TARGET', TOP), x.switch('LFO TARGET', BOTTOM)
        x.stub(0x0802071C, lambda e: 1)
        self.pick(1)
        x.second('LFO TARGET', MIDDLE)
        self.assertEqual(self.aims()[0], 0)

    def test_everything_at_random(self):
        """Any row of actions on panel, menu, MIDI and with programs: the voices always have what the settings say."""
        x, r = self.x, random.Random(11)
        s = [x.lfo1()[2], x.lfo1()[4], PITCH, 512, 0]                         # target and INT of LFO1 and LFO2, reverse saw
        saved, picked, used = {}, 1, False
        for k in range(1500):
            a = r.randrange(9)
            if a == 0:
                picked = r.choice((1, 2))
                self.pick(picked)
            elif a == 1:
                self.aim(picked)
                s[2 * picked - 2] = OTHER
            elif a == 2:
                t = r.randrange(3)
                x.switch('LFO TARGET', t)
                s[2 * picked - 2] = t
            elif a == 3:
                v, shift = r.choice((0, 1023, r.randrange(1024))), r.randrange(2)
                x.knob('LFO INT', T.raw(v), shift)
                s[2 * picked - 1] = 512 - v // 2 if shift else 512 + v // 2
            elif a == 4:
                v = r.randrange(1, 1024)
                self.set(INT2, v - 1)
                s[3] = v
            elif a == 5:
                s[4] = r.randrange(2)
                self.set(0xE3, RSAW if s[4] else r.choice((SQR, TRI, SAW, SH, SG)))
            elif a == 6:
                v = r.choice((0, 5, 1023))
                x.call(0x0804528C, P_INT, 4, v, 1)
                s[1] = v
            elif a == 7 or not saved:
                self.assertEqual(x.write_program(7), 1)
                saved[r.randrange(4)] = x.read_slot(7), list(s)
            else:
                p, q = r.choice(list(saved.values()))
                x.load(p)
                s, picked = list(q), 1
            got, want = self.hear(), self.want(*s)
            used = used or 7 in self.voices
            self.assertEqual(got[0], want[0], (k, a, s)) if got[0] else None
            self.assertEqual(got[2], want[2], (k, a, s))
            self.assertEqual(got[1], want[1], (k, a, s))
        self.assertTrue(used)

    def block(self, byte, lfo=L.OFF, **more):
        return L.block(lfo, put={23: byte, **more})

    def restarts(self, lfo, ticks=4000):
        """Restarts of this LFO in the timer interrupts: Korg's bytes for LFO1, the mod's packets for LFO2, or both for
        random waves"""
        x = self.x
        x.bytes.clear(), x.packets.clear()
        for _ in range(ticks):
            x.tick()
        n = 2 if lfo == 1 else 0
        return sum(1 for _ in x.bytes) * (lfo == 1) + sum(1 for _, d in x.packets if d[1] in (0x0A, 0x0C) and d[2] == n)

    def test_cycles_are_the_voices_own(self):
        """While an LFO's rate moves, the main chip doesn't know when its cycles end, so it must not restart it then. The
        other one's go on. A note still restarts it. Afterwards all is as before."""
        x = self.x
        ids = {1: (0x37, 0x38, 0x5A), 2: (0xE4, 0xE6, 0xE9)}
        for lfo in (1, 2):
            for wave in (TRI, SH):
                for mode in (1, 2):
                    x.load(PROGRAM(0))
                    for k in (1, 2):
                        for i, v in zip(ids[k], (1, 1023, 1)):
                            self.set(i, v)
                    self.set(INT2, 900), self.set(P_INT, 900)
                    self.set(0xEB if lfo == 1 else 0xE3, wave)
                    self.set(ids[lfo][0], mode)

                    def count():
                        a = self.restarts(lfo)
                        for _ in range(100 if mode == 2 else 0):
                            x.clock()
                        return a + self.restarts(lfo, 3), self.restarts(3 - lfo)
                    before = count()
                    self.assertGreater(before[0], 0), self.assertGreater(before[1], 2)
                    self.aim(3 - lfo)
                    self.restarts(lfo, 3)
                    now = count()
                    self.assertEqual(now[0], 0, (lfo, wave, mode))
                    self.assertGreater(now[1], 2)
                    x.bytes.clear(), x.packets.clear()
                    x.note(0, 3)
                    self.assertGreater(self.restarts(lfo, 3) + sum(d[1] == 0x0C for _, d in x.packets), 0) if wave == TRI else None
                    self.pick(3 - lfo)
                    x.switch('LFO TARGET', CUTOFF), x.switch('LFO TARGET', PITCH)
                    self.assertEqual(self.aims(), (0, 0))
                    self.assertGreater(count()[0], 0)

    def test_arpeggiator_still_restarts(self):
        x = self.x
        for lfo in (1, 2):
            x.load(PROGRAM(0))
            self.set(INT2, 900)
            self.set(0x37 if lfo == 1 else 0xE4, 2)
            self.aim(3 - lfo)
            self.restarts(lfo, 3)
            x.start(1)
            self.assertEqual(self.restarts(lfo, 3), 1)

    def test_saving_and_loading(self):
        x = self.x
        for lfo in (L.OFF, (2, 0, 1, 900, 700, 2, 1, 0)):
            for byte in (0, 2, 4, 6):
                p = with_bits(PROGRAM(4), self.block(byte, lfo)) if byte or lfo != L.OFF else PROGRAM(4)
                x.load(PROGRAM(9))
                self.hear()
                x.load(p)
                s = x.lfo1()
                t = [OTHER if byte & 2 else s[2], s[4], OTHER if byte & 4 else lfo[2], lfo[4]]
                self.assertEqual((self.hear(), x.lfo2()), (self.want(*t), lfo))
                self.assertEqual(x.write_program(6), 1)
                self.assertEqual(stored(x.read_slot(6)), stored(p))
                x.load(PROGRAM(9))
                s = x.lfo1()
                self.assertEqual(self.hear(), self.want(s[2], s[4], PITCH, 512))

    def test_other_versions(self):
        """Version 1 and stock play the normal target. What a later version wrote is off."""
        x, one, stock = self.x, L.Two(BASIC_MAIN), L.Two(L.STOCK_MAIN)
        s = (1, 1, 2, 321, 222, 2, 1, 1)
        p = with_bits(PROGRAM(5), self.block(6, s))
        one.load(p), stock.load(p), x.load(p)
        self.assertEqual((one.lfo2(), x.lfo2()), (s, s))
        self.assertEqual(one.lfo1(), stock.lfo1())
        self.assertEqual(x.lfo1(), stock.lfo1())
        self.assertEqual(self.aims(), (1, 1))
        for byte in range(256):
            if byte >> 6 or byte & 3 == 1 or byte >> 2 & 3 == 2 or byte >> 4 & 3 == 3:
                x.load(with_bits(PROGRAM(5), self.block(byte, s)))
                self.assertEqual((self.hear()[2], x.lfo2()), ((0, 0), s))

    def test_load_panel(self):
        """The panel counts for LFO1, so its switch's target comes back. LFO2 keeps its own."""
        for first, second in ((1, 1), (0, 1), (1, 0), (0, 0)):
            self.x.load(with_bits(PROGRAM(5), self.block(first * 2 + second * 4, (1, 1, 2, 321, 222, 2, 1, 1))))
            T.Envelope.panel(self, self.x)
            self.assertEqual(self.aims(), (0, second))
            self.assertEqual(self.hear()[2], (0, 222 - 512 if second else 0))

    def test_marks(self):
        """* at the saved value, as beside the other settings"""
        x = self.x
        for lfo, byte in ((1, 2), (2, 4)):
            x.load(with_bits(PROGRAM(4), self.block(byte, (1, 1, SHAPE, 321, 222, 2, 1, 1))))
            x.switch('LFO TARGET', BOTTOM)
            self.pick(lfo)
            x.popups.clear()
            for t in (TOP, MIDDLE, BOTTOM):
                x.switch('LFO TARGET', t)
            self.assertEqual([p[3] for p in x.popups if 'LFO2' in p[1]], [0] * 3 if lfo == 2 else [])
            self.aim(lfo)
            self.assertEqual(x.popups[-1][3], 1)

    def test_pictures(self):
        """Every new screen"""
        x, got = Two(), {}
        for lfo, own, other in ((1, TOP, MIDDLE), (2, MIDDLE, TOP)):
            x.second('LFO MODE', own)
            got['popup %d' % lfo] = x.popup(lambda: x.second('LFO TARGET', other)), T.scope()
        x.load(with_bits(PROGRAM(0), self.block(4)))
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        for _ in range(3):
            x.write(0x20009ACF, b'\0')
            x.take()
            x.button(1)
            got['menu 2 3'] = x.take(), ()
        shots = {k: T.picture(*v) for k, v in got.items()}
        if os.environ.get('XD_PICTURES'):                       # to look at them
            with open(os.environ['XD_PICTURES'], 'w') as f:
                json.dump(shots, f)
        self.assertEqual({k: T.shot(v) for k, v in shots.items()}, PICTURES)


if __name__ == '__main__':
    unittest.main()
