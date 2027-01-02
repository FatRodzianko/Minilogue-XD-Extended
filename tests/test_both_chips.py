"""Version 2: the main chip and a voice chip together. The main chip's timer and the voice's control interrupt run side by side,
and everything the main chip sends arrives there. For what neither of them gets wrong alone."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_waves as W  # noqa: E402    first: it makes the others take version 2
import test_lfo2 as L  # noqa: E402
import test_matrix as M  # noqa: E402
import test_matrix_voice as V  # noqa: E402
from test_waves import RSAW, SG, SH, SAW, SQR, TRI  # noqa: E402
from voicechip import CTL, LFO1, VCO  # noqa: E402

PHASES, RATES = (LFO1 + 0x18, CTL + 4, 0x2000DC44), (LFO1 + 0x14, CTL + 8, 0x2000DC48)
OUTS = LFO1 + 0x20, CTL + 12, CTL + 12                          # what its own target gets. LFO3 alone goes with LFO2's
NORMAL, BPM = 1, 2
FAST = 1023                                                     # RATE: 27.7 Hz
WAVE1, MODE1, RATE1, INT1, TARGET1, KEYSYNC1 = 0xEB, 0x37, 0x38, 0x39, 0x3A, 0x5A      # menu numbers


class Main(W.Two):
    hide = False

    def __init__(self):
        super().__init__()
        for a in (0x08025D88, 0x0804A606, 0x0802606C, 0x08025F3C, 0x08026156, 0x08049BE4):       # the screen and the lights
            self.stub(a, lambda e: 0)


class Pair:
    def __init__(self):
        self.main, self.voice, self.t = Main(), V.Voice(), 0
        self.relay()

    def relay(self):
        """What the main chip has sent arrives at voice 1"""
        m, c = self.main, self.voice
        for mask, d in m.packets:
            if mask & 1:
                c.packet(bytes([0x81]) + d[1:])
        for _, b in m.bytes:                                    # LFO1's restart: Korg's single byte with the voices in it
            if b & 1:
                c.call(0x08001B50, b)
        m.packets.clear(), m.bytes.clear()

    def load(self, slots=(), lfos=(None, None, None), **more):
        """lfos: wave, mode, rate, INT and target of each"""
        m, put, second = self.main, {}, 0
        for i, s in enumerate(lfos):
            if s:
                second |= (s[0] > 2) << i
        for at, s in ((8, lfos[1]), (15, lfos[2])):
            if s:
                w, mode, rate, depth, target = s
                put.update(zip(range(at, at + 7), (1, w % 3 | mode << 2 | target << 4, rate & 255, rate >> 8, depth & 255, depth >> 8, 0)))
        bits = sum((s | d << 4 | (a & 1023) << 9) << 20 * i for i, (s, d, a) in enumerate(slots))
        put.update({22: second, **dict(enumerate(bits.to_bytes(20, 'little'), 24)), **more.get('put', {})})
        m.load(W.with_bits(W.PROGRAM(0), L.block(put=put)))
        if lfos[0]:
            w, mode, rate, depth, target = lfos[0]
            for i, v in ((MODE1, mode), (RATE1, rate), (INT1, depth), (WAVE1, w), (KEYSYNC1, 0)) + (() if 'put' in more else ((TARGET1, target),)):
                m.call(0x08046A2C, i, v)
        self.keep()

    def keep(self):
        """load() clears what was sent before, so this has to come after each step"""
        sent = list(self.main.packets)
        self.relay()
        return sent

    def slot(self, n, source, to, amount):
        """Chosen with the encoder in the matrix"""
        m = self.main
        m.write(M.SCREEN, [14])
        s = list(struct.unpack('<BBh', m.read(M.SLOTS + 4 * n, 4)))
        for column, want in ((0, source), (1, amount), (2, to)):
            m.write(M.SLOTS + 32, [n, column, 0])
            m.call(M.ENCODER, 0, 1, want - s[(0, 2, 1)[column]])
        m.write(M.SCREEN, [1])
        assert struct.unpack('<BBh', m.read(M.SLOTS + 4 * n, 4)) == (source, to, amount)
        self.relay()

    def outside(self, source, v):
        """The joystick or CV IN, as Korg's code brings it"""
        self.voice.outside(source, v)

    def run(self, ms, lfo, clock=0, each=None):
        """Returns how many cycles of this LFO the voice has finished, and how many were cut short. clock: a step of the
        tempo clock every so many 0.1 ms"""
        c, m, done, cut = self.voice, self.main, 0, 0
        at = lambda: c.word(PHASES[lfo]) & 0xFFFFFFFF
        old = at()
        for _ in range(10 * ms):
            self.t += 1
            for _ in range(3 + (self.t % 8 == 0)):              # 31,250 a second
                m.tick()
            if clock and self.t % clock == 0:
                m.clock()
            self.relay()
            for _ in range(8 + (self.t % 11 == 0)):             # 80,920 a second, the LFOs in every second one
                c.tick()
            c.time += 8400
            c.write(0x40000C24, struct.pack('<I', c.time & 0xFFFFFFFF))
            c.call(0x08003580), c.call(c.job)
            new = at()
            if new < old:
                if old + 40 * c.word(RATES[lfo]) >= 1 << 32:
                    done += 1
                else:
                    cut += 1
            old = new
            if each:
                each()
        return done, cut


class Rates(unittest.TestCase):
    """A slot moves an LFO's rate. Only the voices know then when a cycle ends, so the main chip must not start one over."""

    def lfo(self, n, wave=TRI, mode=NORMAL, rate=FAST - 60):
        s = [None] * 3
        s[n] = (wave, mode, rate, 700, 0)
        return s

    def test_no_cycle_is_cut(self):
        for n in range(3):
            for wave, amount in ((TRI, -100), (SAW, 30), (SH, -100), (RSAW, 30)):
                with self.subTest(lfo=n + 1, wave=wave, amount=amount):
                    p = Pair()
                    p.load([(M.S_JOY_Y, M.D_RATE + n, amount)], self.lfo(n, wave))
                    p.outside(M.S_JOY_Y, 8191), p.voice.play(), p.run(5, n)
                    done, cut = p.run(200, n)
                    self.assertEqual(cut, 0), self.assertGreater(done, 0)

    def test_in_time_with_the_tempo(self):
        for n in range(3):
            with self.subTest(lfo=n + 1):
                p = Pair()
                p.load([], self.lfo(n, mode=BPM, rate=1023))
                p.voice.play(), p.outside(M.S_JOY_Y, 8191)
                self.assertGreater(p.run(60, n, 5)[1], 0)       # the clock is faster than the tempo: it does restart
                p.slot(3, M.S_JOY_Y, M.D_RATE + n, -60), p.run(5, n, 5)
                self.assertEqual(p.run(150, n, 5)[1], 0)
                p.slot(3, 0, M.D_RATE + n, -60), p.run(5, n, 5)
                self.assertGreater(p.run(60, n, 5)[1], 0)

    def test_slots_come_and_go(self):
        """In the matrix, by another slot that moves the amount, and with a program. Afterwards the two are in step again."""
        for n in range(3):
            with self.subTest(lfo=n + 1):
                p = Pair()
                rate = lambda: p.voice.word(RATES[n])

                def moved(yes):
                    """The main chip sends its own joystick, at rest, with a slot that needs it. So it's pushed again here."""
                    p.outside(M.S_JOY_Y, 8191), p.run(3, n)
                    (self.assertLess if yes else self.assertEqual)(rate(), usual)
                p.load([], self.lfo(n)), p.voice.play(), p.run(45, n)
                usual = rate()
                self.assertEqual(p.run(90, n)[1], 0)
                p.slot(0, M.S_JOY_Y, M.D_RATE + n, -100), moved(True)
                self.assertEqual(p.run(120, n)[1], 0)
                p.slot(0, M.S_JOY_Y, M.D_RATE + n, 0), moved(False)     # does nothing any longer
                self.assertLessEqual(p.run(90, n)[1], 1)
                self.assertEqual(p.run(90, n)[1], 0)
                p.slot(1, M.S_JOY_Y, M.AMOUNT, -100), moved(True)       # until another slot moves its amount
                self.assertEqual(p.run(120, n)[1], 0)
                p.load([], self.lfo(n)), moved(False), p.run(45, n)
                self.assertEqual(p.run(90, n)[1], 0)
                p.load([(M.S_JOY_Y, M.D_RATE + n, -100)], self.lfo(n)), moved(True)
                self.assertEqual(p.run(120, n)[1], 0)

    def test_together_with_an_lfo_on_the_rate(self):
        """LFO1 moves LFO2's rate with its own target, and a slot does as well. Each can go alone."""
        p = Pair()
        p.load([(M.S_JOY_Y, M.D_RATE + 1, -60)], [(SQR, NORMAL, 300, 500, 0), (TRI, NORMAL, 960, 700, 0), None], put={23: 2})
        p.voice.play(), p.outside(M.S_JOY_Y, 8191), p.run(3, 1)
        self.assertEqual(p.main.read(MOVED, 1), b'\2')
        self.assertEqual(p.run(100, 1)[1], 0)
        p.slot(0, 0, M.D_RATE + 1, -60)
        self.assertEqual(p.main.read(MOVED, 1), b'\2')
        p.slot(0, M.S_JOY_Y, M.D_RATE + 1, -60)
        p.main.call(0x08046A2C, TARGET1, 1), p.relay()
        self.assertEqual(p.main.read(MOVED, 1), b'\2')
        p.slot(0, 0, 0, 0)
        self.assertEqual(p.main.read(MOVED, 1), b'\0')

    def test_an_unused_lfo_stays_unused(self):
        """Only a slot on its rate doesn't make LFO2 or LFO3 run"""
        p = Pair()
        p.load([(M.S_JOY_Y, M.D_RATE + 1, 100), (M.S_JOY_Y, M.D_RATE + 2, 100)])
        p.slot(2, M.S_JOY_X, M.D_RATE + 2, 50)
        self.assertEqual((p.main.read(L.LFO + 22, 1), p.main.read(0x20015D00 + 22, 1)), (b'\0', b'\0'))


MOVED = L.LFO + 329                                             # bit per LFO whose rate moves


class Shapes(unittest.TestCase):
    def test_as_on_its_own_target(self):
        """Every wave of each LFO moves the pitch through a slot as it does as the LFO's own target"""
        for n in range(3):
            for wave in (SQR, TRI, SAW, SH, SG, RSAW):
                with self.subTest(lfo=n + 1, wave=wave):
                    p, seen = Pair(), []
                    s = [None] * 3
                    s[n] = (wave, NORMAL, 900, 612, 2)          # INT +100 on PITCH
                    p.load([(M.S_LFO1 + n, M.D_PITCH, 200)], s)
                    c = p.voice
                    c.play(60), c.slot(0, 0, 0, 0), c.turn()
                    plain = c.word(VCO + 0x30)
                    c.slot(0, M.S_LFO1 + n, M.D_PITCH, 200)

                    def look():
                        base = c.word(VCO + 0x30)
                        c.tick(4)
                        seen.append((base - plain, c.word(OUTS[n])))
                    p.run(150, n, each=look)
                    k = max(abs(a) for a, _ in seen) / max(abs(b) for _, b in seen)
                    far = sum(abs(a - b * k) > .05 * k * max(abs(b) for _, b in seen) for a, b in seen)
                    self.assertGreater(max(abs(a) for a, _ in seen), 100)
                    self.assertLess(far, len(seen) * .03, (k, seen[::50]))
    def test_reverse_saw_comes_and_goes(self):
        """From the menu, with a program, and with a slot that moves the amount: the saw's other way in each case"""
        def falls(p, n):
            c, got = p.voice, []
            for phase in (0x10000000, 0xD0000000):
                c.write(PHASES[n], struct.pack('<I', phase)), c.turn(0)
                got.append(c.got()[0][V.CUTOFF])
            return got[0] > got[1]
        for n in range(3):
            with self.subTest(lfo=n + 1):
                def load(wave):
                    s = [None] * 3
                    s[n] = (wave, NORMAL, 0, 512, 0)
                    p.load([(M.S_LFO1 + n, M.D_CUTOFF, 0), (M.S_JOY_Y, M.AMOUNT, 200)], s)
                    p.voice.outside(M.S_JOY_Y, 8191), p.voice.play(), p.voice.turn(0)
                p = Pair()
                load(SAW), self.assertTrue(falls(p, n))
                load(RSAW), self.assertFalse(falls(p, n))
                load(SAW), self.assertTrue(falls(p, n))
                for wave in (RSAW, SAW, RSAW, TRI, SAW):
                    p.main.write(0x20010A88, [5]), p.main.write(0x2001100C, [n])     # the menu, LFO2's or LFO3's page
                    p.main.call(0x08046A2C, 0xE3 if n else WAVE1, wave), p.relay(), p.voice.turn(0)
                    if wave != TRI:
                        self.assertEqual(falls(p, n), wave == SAW)


if __name__ == '__main__':
    unittest.main()
