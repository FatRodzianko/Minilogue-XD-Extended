"""Version 2: the mod matrix in the voice chip, against its definition."""
import os
import random
import struct
import sys
import unittest

from unicorn import UC_HOOK_CODE, arm_const as A

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import build_mod  # noqa: E402
import xdfw  # noqa: E402
from voicechip import CTL, LFO1, SETTINGS, VCO, Chip, amounts, b7, rate  # noqa: E402

VSB, PLIST, VLIST = build_mod.build(common.stock(), kind='plus')
VOICE = xdfw.check(VSB)['voice']
HOOKS = (0x0800258E, 0x08000E9A, 0x080024D2, 0x0800432C, 0x080051B8, 0x08001438, 0x08002586, 0x0800268C, 0x080033B8, 0x08002A08, 0x0800250A, 0x080014AC)
NONE, LFO_1, LFO_2, LFO_3, ENV1, ENV2, VELO, KEY, JOY_X, JOY_Y, CV1, CV2, RND, AT, NUMBER = range(15)
PITCH, P1, P2, S1, S2, CUTOFF, RESO, CROSS, R1, R2, R3, V1, V2, ML, MP, MS, AMP, AMOUNT = range(1, 19)
SHIFT_S = AMOUNT + 8
FULL = 32767


def without_hooks():
    """The same build, but Korg's own bytes where the matrix comes in"""
    v = bytearray(VOICE)
    for at, old, _ in VLIST:
        if at in HOOKS:
            v[at - 0x08000000:at - 0x08000000 + len(old)] = old
    return bytes(v)


class Voice(Chip):
    time = 0

    def __init__(self, image=VOICE):
        super().__init__(image)
        a, b = struct.unpack('<2H', self.read(0x0800593C, 4))   # the main loop's call
        s = a >> 10 & 1
        v = s << 24 | (1 ^ (b >> 13 & 1) ^ s) << 23 | (1 ^ (b >> 11 & 1) ^ s) << 22 | (a & 0x3FF) << 12 | (b & 0x7FF) << 1
        self.job = 0x08005940 + v - (s << 25)
        for n in (0x30, 0x31, 0x33, 0x34, 0x35, 0x37):
            self.cmd(n, b7(1500, 3))
        self.cmd(0x32, b7(0x100000, 3)), self.cmd(0x36, b7(0x100000, 3))
        for k, (shape, wave) in enumerate(((3000, 1), (5000, 0))):
            self.cmd(0x13 + 4 * k, [k, wave]), self.cmd(0x12 + 4 * k, [k, *b7(shape, 2)])
        self.cmd(0x21, b7(4000, 2)), self.cmd(0x22, b7(3500, 2)), self.cmd(0x20, b7(4000, 2))

    def slot(self, i, source, to, amount):
        self.cmd(0x0F, [i, source, to, *b7(amount + 512, 2)])

    def outside(self, source, v):
        self.cmd(0x0F, [source, *b7(v + 0x2000, 2), 0, 0])     # slots 8 to 13

    def levels(self):
        """VCO 1, VCO 2, 0 to 1024, and the multi engine, 16 bits: where the glides lead"""
        return self.word(VCO + 0xC) >> 16, self.word(VCO + 0x6C) >> 16, self.word(0x20008A1C) & 0xFFFFFFFF

    def multi_pitch(self):
        self.tick(4)                                            # not every interrupt works out the LFOs
        n = self.read(SETTINGS + 0x74, 1)[0]
        return struct.unpack('<H', self.read(0x2000D1D8 + 0x14 * n + 0x10, 2))[0]

    def rates(self):
        return [self.word(a) / 2 for a in (LFO1 + 0x14, CTL + 8, 0x2000DC38 + 16)]

    def play(self, semitone=60, velocity=100, legato=1):
        self.note(pitch=semitone << 8, flags=legato << 5 | velocity << 7)

    def turn(self, ticks=9):
        """The control interrupt runs, then the main loop once"""
        self.tick(ticks)
        self.time += 1040 * max(ticks, 9)
        self.write(0x40000C24, struct.pack('<I', self.time & 0xFFFFFFFF))
        self.call(0x08003580)
        self.call(self.job)

    def got(self):
        """What Korg's code works with: pitches, shapes, cutoff, resonance, cross modulation at the pin"""
        return dict(zip((P1, P2, S1, S2, CUTOFF, RESO), (self.word(a) for a in (
            VCO + 0x30, VCO + 0x90, VCO + 0x44, VCO + 0xA4, CTL + 0x44, 0x2000D238)))), self.read(0x40000000, 0xC00)


def gain(to, amount):
    """At the source's full value: 4 octaves with a square curve, or the whole of the knob"""
    return round(abs(amount) * amount / 511 ** 2 * 12288) if to <= P2 or to == MP else round(amount / 511 * 8192)


class Slots(unittest.TestCase):
    PLAIN = {P1: 60 << 8, P2: 60 << 8, S1: 3000, S2: 5000, CUTOFF: 4000 * 8, RESO: 3500}
    TOP = {P1: 1 << 30, P2: 1 << 30, S1: 8192, S2: 8192, CUTOFF: 8191 * 8, RESO: 8191}

    def expect(self, c, moved, close=2):
        """moved: {destination: how far}. The others must be exactly as without the matrix."""
        got, _ = c.got()
        for to, plain in self.PLAIN.items():
            step = 8 if to == CUTOFF else 1
            want = plain + moved.get(to, 0) * step
            if moved.get(to):
                want = min(want, self.TOP[to]) if to in (P1, P2) else max(0, min(want, self.TOP[to]))
                self.assertLessEqual(abs(got[to] - want), close * step, (to, moved))
            else:
                self.assertEqual(got[to], want, (to, moved))

    def test_velocity_moves_each_destination(self):
        """A source that stands still: every destination, many amounts, right from the note's start"""
        for to in range(PITCH, CROSS):
            c = Voice()
            for amount in (511, -511, 1, -1, 50, 200, -300, 0):
                for velocity in (127, 64, 1):
                    c.slot(3, VELO, to, amount)
                    c.play(velocity=velocity)
                    far = gain(to, amount) * velocity * 258 / 32768
                    for _ in range(2):                          # at the start, and later
                        self.expect(c, {P1: far, P2: far} if to == PITCH else {to: far})
                        c.turn()

    def test_cross_modulation(self):
        """The pin gets what Korg's code makes of the sum"""
        for amount in (511, 100, -100, -511):
            for wave in range(3):
                c, plain = Voice(), Voice()
                for x in (c, plain):
                    x.cmd(0x13, [0, wave])
                c.slot(0, VELO, CROSS, amount)
                plain.cmd(0x20, b7(max(0, min(8192, 4000 + gain(CROSS, amount) * 127 * 258 // 32768)), 2))
                for x in (c, plain):
                    x.play(velocity=127)
                self.assertEqual(c.got(), plain.got())

    def test_key(self):
        c = Voice()
        c.slot(0, KEY, RESO, 300)
        for semitone in (12, 48, 60, 61, 72, 120, 127):
            c.play(semitone)
            far = max(-FULL, min(FULL, (semitone - 60) * 512)) / 32768 * gain(RESO, 300)
            self.assertLessEqual(abs(c.got()[0][RESO] - max(0, min(8191, 3500 + far))), 2)
        c.cmd(0x2A, b7(66 << 8, 3))                             # a glide or a bend: Korg sends the pitch again
        c.turn()
        self.assertLessEqual(abs(c.got()[0][RESO] - (3500 + 6 * 512 / 32768 * gain(RESO, 300))), 2)

    def test_envelopes(self):
        """From nothing to full, down to sustain, and to nothing. ENV2 is the EG as Korg's own targets get it."""
        c, peak = Voice(), {}
        for n in (0x30, 0x34):
            c.cmd(n, b7(120000, 3))
        c.slot(0, ENV1, RESO, 200), c.slot(1, ENV2, P1, 300)
        c.play(legato=0)
        got = c.got()[0]
        self.assertEqual((got[RESO], got[P1]), (3500, 60 << 8))
        for i in range(1200):
            if i == 800:
                c.off()
            c.turn(27)
            if not c.read(SETTINGS + 0x69, 1)[0]:
                break
            amp, eg = c.word(0x200089C8) & 0xFFFFFFFF, c.call(0x080011B4, FULL)
            one, two = max(0, (amp - 2 ** 30) / (3 * 2 ** 30)), eg / 32768
            got = c.got()[0]
            self.assertLessEqual(abs(got[RESO] - 3500 - one * gain(RESO, 200)), 2)
            self.assertLessEqual(abs(got[P1] - (60 << 8) - two * gain(P1, 300)), 2)
            peak = {k: max(v, peak.get(k, 0)) for k, v in (('one', one), ('two', two))}
            if i == 799:
                self.assertAlmostEqual(one, .5, 2), self.assertAlmostEqual(two, .5, 2)
        self.assertGreater(peak['one'], .97), self.assertGreater(peak['two'], .97)
        self.assertGreater(i, 800), self.assertLess(one, .05), self.assertLess(two, .05)

    def test_lfos(self):
        """Each LFO's whole wave, whatever its own INT and target"""
        for n in range(3):
            c = Voice()
            c.slot(0, LFO_1 + n, CUTOFF, 200)
            c.play()
            if n:
                c.cmd(8, [n - 1, 1]), c.cmd(6, [n - 1, *rate(3_000_000)])
            else:
                c.cmd(0x3A, [1]), c.cmd(0x38, rate(3_000_000))
            seen = []
            for _ in range(500):
                c.turn(9)
                seen.append(c.got()[0][CUTOFF] / 8 - 4000)
            top = gain(CUTOFF, 200)
            self.assertTrue(.95 * top < max(seen) <= top + 1 and -top - 1 <= min(seen) < -.95 * top, (n, max(seen), min(seen), top))
            self.assertLess(max(abs(a - b) for a, b in zip(seen, seen[1:])), top / 10)

    def test_slots_add_up(self):
        r = random.Random(1)
        for _ in range(60):
            c, far = Voice(), {}
            velocity, key = r.randrange(1, 128), r.randrange(24, 100)
            for i in range(8):
                source, to, amount = r.choice((VELO, KEY)), r.randrange(PITCH, CROSS), r.randrange(-120, 121)
                c.slot(i, source, to, amount)
                v = (velocity * 258 if source == VELO else (key - 60) * 512) / 32768 * gain(to, amount)
                for t in (P1, P2) if to == PITCH else (to,):
                    far[t] = far.get(t, 0) + v
            c.play(key, velocity)
            c.turn()
            got = c.got()[0]
            for to, v in far.items():
                step, plain = 8 if to == CUTOFF else 1, key << 8 if to <= P2 else self.PLAIN[to] // (8 if to == CUTOFF else 1)
                want = plain + v if to <= P2 else max(0, min(self.TOP[to] // step, plain + v))
                self.assertLessEqual(abs(got[to] / step - want), 9, (to, far))

    def test_emptied(self):
        """While a note sounds: all as without the matrix again, for each way to empty a slot"""
        for empty in (lambda c, i: c.slot(i, 0, 0, 0), lambda c, i: c.slot(i, VELO, 0, 100), lambda c, i: c.slot(i, 0, 3, 100),
                      lambda c, i: c.slot(i, VELO, i + 1, 0), lambda c, i: c.cmd(0x0F, [0x7F, 0, 0, 0, 0]) if i == 7 else None,
                      lambda c, i: c.slot(i, 15, i + 1, 100), lambda c, i: c.slot(i, VELO, SHIFT_S + 1, 100), lambda c, i: c.slot(i, VELO, 30, 100)):
            c, plain = Voice(), Voice()
            for i in range(8):
                c.slot(i, VELO, i + 1, 150)
            for x in (c, plain):
                x.play()
                x.turn()
            self.assertNotEqual(c.got(), plain.got())
            for i in range(8):
                empty(c, i)
            for x in (c, plain):
                x.turn(0)
            self.assertEqual(c.got()[0], plain.got()[0])

    def test_stays_when_korg_sets_a_value(self):
        """A knob, or Korg's own EG on the pitch: the matrix's part is still there, without waiting for its next turn"""
        c = Voice()
        for i, to in enumerate((PITCH, S1, S2, CUTOFF, RESO)):
            c.slot(i, VELO, to, 100)
        c.play(velocity=127)
        n, p = (gain(t, 100) * 127 * 258 / 32768 for t in (RESO, PITCH))
        c.cmd(0x21, b7(2000, 2)), c.cmd(0x22, b7(2500, 2))
        c.cmd(0x12, [0, *b7(1000, 2)]), c.cmd(0x10, [0, *b7(512, 3)])
        c.cmd(0x4E, b7(300, 2))
        got = c.got()[0]
        for to, want in ((CUTOFF, (2300 + n) * 8), (RESO, 2500 + n), (S1, 1000 + n), (P1, 62 * 256 + p), (P2, 60 * 256 + p)):
            self.assertLessEqual(abs(got[to] - want), 16, to)
        c.cmd(0x4B, [1]), c.cmd(0x19, [0, *b7(3000, 3)])        # stock: EG INT on VCO 1's pitch
        c.play(velocity=127)
        for _ in range(40):
            c.turn(20)
            eg = struct.unpack('<h', c.read(SETTINGS + 0xE, 2))[0]
            self.assertLessEqual(abs(c.got()[0][P1] - 62 * 256 - p - eg), 2)
        self.assertNotEqual(eg, 0)

    def test_first_slot_while_a_note_sounds(self):
        c = Voice()
        c.play(velocity=90), c.turn()
        c.slot(0, VELO, RESO, 200), c.turn()
        self.assertLessEqual(abs(c.got()[0][RESO] - 3500 - 90 * 258 / 32768 * gain(RESO, 200)), 2)

    def plain_levels(self, c, one=3000, two=5000, multi=500):
        c.cmd(0x11, [0, *b7(one, 2)]), c.cmd(0x15, [1, *b7(two, 2)]), c.cmd(0x26, b7(multi, 2))

    def test_levels(self):
        """The same as if the level itself had been set there, at the note's start and later"""
        for to in (V1, V2, ML):
            for amount in (511, -511, 200, -200, 30, 0):
                c, plain = Voice(), Voice(without_hooks())
                far = (127 * 258 * gain(to, amount)) // 32768
                at = {V1: 3000, V2: 5000, ML: 500}
                self.plain_levels(c)
                at[to] = max(0, min(8192, at[to] + far)) if to != ML else at[to]
                self.plain_levels(plain, at[V1], at[V2], at[ML])
                c.slot(2, VELO, to, amount)
                for x in (c, plain):
                    x.play(velocity=127)
                for _ in range(3):
                    a, b = c.levels(), plain.levels()
                    self.assertLessEqual(max(abs(a[i] - b[i]) for i in (0, 1)), 1, (to, amount))
                    want = max(0, min(65535, (500 << 6 | 500 >> 4) + far * 8)) if to == ML else b[2]
                    self.assertLessEqual(abs(a[2] - want), 8, (to, amount))
                    c.turn(), plain.turn()
                for k in (0, 1):                                # the note starts there, without a glide
                    self.assertEqual(c.word(VCO + 0x60 * k + 8) >> 16, c.levels()[k])

    def test_level_moves_while_a_note_sounds(self):
        c = Voice()
        self.plain_levels(c)
        for i, to in enumerate((V1, V2, ML)):
            c.slot(i, JOY_X, to, 300)
        c.play()
        for v in (0, 8191, -8192, 3000, 0):
            c.outside(JOY_X, v), c.turn()
            one, two, multi = c.levels()
            far = v / 8192 * gain(V1, 300)
            self.assertLessEqual(abs(one - max(0, min(8192, 3000 + far)) / 8), 2)
            self.assertLessEqual(abs(two - max(0, min(8192, 5000 + far)) / 8), 2)
            self.assertLessEqual(abs(multi - max(0, min(65535, 32031 + far * 8))), 32)
        c.cmd(0x11, [0, *b7(1000, 2)])                          # the knob, with the matrix's part on top
        c.outside(JOY_X, 4000), c.turn()
        self.assertLessEqual(abs(c.levels()[0] - (1000 + 4000 / 8192 * gain(V1, 300)) / 8), 2)

    def test_silence_stays_silent(self):
        """Korg's command that turns both VCOs off (0x05) isn't undone by a slot"""
        c = Voice()
        self.plain_levels(c)
        c.slot(0, VELO, V1, 511), c.play(velocity=127), c.turn()
        c.cmd(5)
        self.assertEqual((c.word(0x4000083C), c.word(0x40000840)), (0, 0))

    def test_multi_pitch(self):
        for semitone in (20, 60, 100):
            for amount in (511, -511, 100, -100, 1, 0):
                c = Voice()
                c.write(LFO1 + 0x2C, struct.pack('<I', 0x2000D1D8))      # the engine that plays
                c.slot(0, VELO, MP, amount), c.play(semitone, 127)
                plain = Voice()
                plain.play(semitone, 127)
                self.assertEqual(c.got()[0], plain.got()[0])    # the VCOs stay where they are
                for _ in range(2):
                    want = max(0, min(0x95FF, plain.multi_pitch() + 127 * 258 / 32768 * gain(MP, amount)))
                    self.assertLessEqual(abs(c.multi_pitch() - want), 2, (semitone, amount))
                    self.assertLessEqual(abs(c.multi()[0] - want), 2)     # what the engine gets
                    c.turn()

    def test_rates(self):
        """As if the RATE knob stood further up or down, for each LFO, and exactly the old rate again afterwards"""
        from test_routes import knob_rate, korg_rate
        for n in range(3):
            for knob in (0, 100, 512, 900, 1023):
                for amount in (511, -511, 150, -150):
                    c = Voice()
                    c.cmd(6, [n - 1, *rate(korg_rate(knob))]) if n else c.cmd(0x38, rate(korg_rate(knob)))
                    base = c.rates()
                    c.slot(0, JOY_Y, R1 + n, amount), c.outside(JOY_Y, 5000), c.play(), c.turn()
                    k = knob + 5000 / 8192 * amount / 511 * 1024
                    low, high = knob_rate(k - 4) * .98, knob_rate(k + 4) * 1.02
                    self.assertTrue(low <= c.rates()[n] <= high, (n, knob, amount, c.rates()[n], knob_rate(k)))
                    self.assertEqual([r for i, r in enumerate(c.rates()) if i != n], [r for i, r in enumerate(base) if i != n])
                    other = 1023 - knob                         # the knob moves meanwhile
                    c.cmd(6, [n - 1, *rate(korg_rate(other))]) if n else c.cmd(0x38, rate(korg_rate(other)))
                    k += other - knob
                    self.assertTrue(knob_rate(k - 4) * .98 <= c.rates()[n] <= knob_rate(k + 4) * 1.02, (n, knob, amount))
                    c.outside(JOY_Y, 0), c.turn()
                    self.assertEqual(c.rates()[n], int(korg_rate(other)))

    def test_rate_together_with_an_lfo_on_it(self):
        """LFO 1 on LFO 2's rate as its target, a square at its top, and a slot on the same rate"""
        from test_routes import knob_rate, korg_rate, packet
        c = Voice()
        c.cmd(0x3A, [0]), c.cmd(0x38, rate(1)), c.cmd(6, [0, *rate(korg_rate(400))])
        c.slot(0, JOY_X, R2, 200), c.outside(JOY_X, 4096), c.play()
        c.write(LFO1 + 0x18, struct.pack('<I', 0x1000))
        c.cmd(0x0E, packet(0, 150))
        for _ in range(3):
            c.turn()
        k = 400 + 150 + 200 / 511 * 512
        self.assertTrue(knob_rate(k - 5) * .98 <= c.rates()[1] <= knob_rate(k + 5) * 1.02, (c.rates()[1], knob_rate(k)))
        c.cmd(0x0E, packet(0, 0))                               # only the slot is left
        k -= 150
        self.assertTrue(knob_rate(k - 5) * .98 <= c.rates()[1] <= knob_rate(k + 5) * 1.02)
        c.slot(0, 0, 0, 0), c.turn()
        self.assertEqual(c.rates()[1], korg_rate(400))

    def test_joystick_and_cv(self):
        for source in (JOY_X, JOY_Y, CV1, CV2):
            c = Voice()
            c.slot(5, source, RESO, 200), c.play()
            self.assertEqual(c.got()[0][RESO], 3500)
            for v in (8191, 100, -8192, 0):
                for other in range(JOY_X, RND):
                    if other != source:
                        c.outside(other, 5000)
                c.outside(source, v), c.turn()
                self.assertLessEqual(abs(c.got()[0][RESO] - 3500 - v / 8192 * gain(RESO, 200)), 2)

    def test_aftertouch(self):
        """From 0 on, so it moves only one way"""
        c = Voice()
        c.slot(5, AT, RESO, 200), c.play()
        for v in (0, 8191, 100, 4000, 0):
            c.outside(AT, v), c.turn()
            self.assertLessEqual(abs(c.got()[0][RESO] - 3500 - v / 8192 * gain(RESO, 200)), 2)

    def test_voice_number(self):
        """Always the same for a voice, from -1 to 1 at equal distances"""
        for number in range(4):
            c = Voice()
            c.write(0x20008B95, bytes([number]))
            c.slot(0, NUMBER, RESO, 200), c.slot(1, NUMBER, P1, 300)
            for _ in range(3):
                c.play(), c.turn()
                for to, plain, amount in ((RESO, 3500, 200), (P1, 60 << 8, 300)):
                    self.assertLessEqual(abs(c.got()[0][to] - plain - (number * 2 - 3) / 3 * gain(to, amount)), 2)

    def test_amp_level(self):
        """At the control interrupt, on top of Korg's own level and never outside its range"""
        amp = lambda c: c.word(0x2000895C)
        for velocity in (0x2000, 0xC00):
            for level in (0x2000, 0x1000):
                plain = Voice(without_hooks())
                plain.cmd(0x28, b7(level, 2)), plain.note(pitch=60 << 8, flags=0x20 | 127 << 7, vel=velocity)
                base = amp(plain)
                self.assertGreater(base, 0)
                for amount in (511, 100, -100, -511, 0):
                    c = Voice()
                    c.cmd(0x28, b7(level, 2)), c.slot(0, JOY_X, AMP, amount), c.outside(JOY_X, 8191)
                    c.note(pitch=60 << 8, flags=0x20 | 127 << 7, vel=velocity)
                    for far in (8191, 8191, -8192, 3000, 0):
                        c.outside(JOY_X, far) if far != 8191 else None
                        want = max(0, min(65535, base + far / 8192 * gain(AMP, amount) * 8))
                        c.turn() if far != 8191 else None
                        self.assertLessEqual(abs(amp(c) - want), 16, (velocity, level, amount, far))
                        c.turn()
                    c.cmd(0x28, b7(level // 2, 2))              # Korg's own level changes meanwhile
                    plain.cmd(0x28, b7(level // 2, 2))
                    self.assertEqual(amp(c), amp(plain))
                    plain.cmd(0x28, b7(level, 2))

    def multi_shape(self, c):
        c.tick(4)
        return struct.unpack('<i', c.read(0x2000D1D8 + 0x14 * c.read(SETTINGS + 0x74, 1)[0], 4))[0] / 2 ** 31

    def test_multi_shift_shape(self):
        """What the engines are told: the program's value and the matrix's part, 0 to 1023, for each of them"""
        for engine in (0, 1):
            for base in (0, 300, 1023):
                for amount in (511, -511, 120, -60):
                    c, told = Voice(), []
                    c.u.hook_add(UC_HOOK_CODE, lambda u, *a: told.append((u.reg_read(A.UC_ARM_REG_R0), u.reg_read(A.UC_ARM_REG_R1))),
                                 begin=0x080014B0, end=0x080014B0)
                    last = lambda: [v for n, v in told if n == 7][-1]
                    c.cmd(0x50, [engine, 0, 0]), c.cmd(0x4A, [engine << 4 | 7, *b7(base, 2)])
                    self.assertEqual(last(), base)
                    c.slot(0, VELO, SHIFT_S, amount), c.play(velocity=127)
                    want = max(0, min(1023, base + 127 * 258 / 32768 * gain(SHIFT_S, amount) / 8))
                    self.assertLessEqual(abs(last() - want), 2)     # from the note's start on
                    c.cmd(0x4A, [engine << 4 | 7, *b7(500, 2)])     # the knob moves meanwhile
                    self.assertLessEqual(abs(last() - max(0, min(1023, 500 + 127 * 258 / 32768 * gain(SHIFT_S, amount) / 8))), 2)
                    c.cmd(0x4A, [engine << 4 | 6, *b7(200, 2)])     # SHAPE isn't touched
                    self.assertEqual(told[-1], (6, 200))
                    c.cmd(0x50, [1 - engine, 0, 0]), c.cmd(0x50, [engine, 0, 0])    # the engine gets all its values again
                    self.assertLessEqual(abs(last() - max(0, min(1023, 500 + 127 * 258 / 32768 * gain(SHIFT_S, amount) / 8))), 2)
                    c.slot(0, 0, 0, 0)
                    for _ in range(12):
                        c.turn()
                    self.assertEqual(last(), 500)

    def test_multi_shift_shape_at_most_every_ms(self):
        c, told = Voice(), []
        c.u.hook_add(UC_HOOK_CODE, lambda u, *a: told.append(c.time), begin=0x080014B0, end=0x080014B0)
        c.cmd(0x3A, [1]), c.cmd(0x38, rate(3_000_000)), c.slot(0, LFO_1, SHIFT_S, 511), c.play()
        told.clear()
        for _ in range(600):
            c.turn()
        self.assertGreater(len(told), 30)
        self.assertGreaterEqual(min(b - a for a, b in zip(told, told[1:])), 84000)

    def test_multi_shape(self):
        """As much as an LFO with all its INT, and together with one"""
        for amount in (511, -511, 100, 0):
            c = Voice()
            c.write(LFO1 + 0x2C, struct.pack('<I', 0x2000D1D8))
            c.slot(0, VELO, MS, amount), c.play(velocity=127)
            far = 127 * 258 / 32768 * gain(MS, amount) / 8192
            for _ in range(3):
                self.assertAlmostEqual(self.multi_shape(c), far, 2)
                c.turn()
            self.assertEqual(c.got()[0], Voice.got(self.played())[0])
            c.slot(0, 0, 0, 0), c.turn()
            self.assertEqual(self.multi_shape(c), 0)
        for n in (0, 1, 2):                                     # a square at its top, INT at half
            for amount in (100, 400, -400):
                c = Voice()
                c.write(LFO1 + 0x2C, struct.pack('<I', 0x2000D1D8))
                if n:
                    c.cmd(8, [n - 1, 0]), c.cmd(6, [n - 1, *rate(1)]), c.cmd(7, [n - 1, *b7(0, 3), *b7(0x1000, 2), *b7(0x1000 + 0x800, 2)]), c.cmd(9, [n - 1, 0x20])
                else:
                    c.cmd(0x3A, [0]), c.cmd(0x38, rate(1)), c.cmd(0x39, amounts(0, 0, 0x800)), c.cmd(0x4D, [0x20])
                plain = None
                c.play(velocity=127), c.turn()
                plain = self.multi_shape(c)
                self.assertAlmostEqual(plain, .5, 2)
                c.slot(0, VELO, MS, amount), c.turn()
                self.assertAlmostEqual(self.multi_shape(c), max(-1, min(1, plain + 127 * 258 / 32768 * gain(MS, amount) / 8192)), 2)

    def played(self):
        c = Voice()
        c.play(velocity=127)
        for _ in range(3):
            c.tick(4), c.turn()
        return c

    def test_multi_shape_never_turns_over(self):
        """Several slots add up to more than the whole way, and a source is at its very lowest: it stays at the end"""
        for a, b, x, y in ((300, 300, 8191, 8191), (511, 511, 8191, 8191), (-300, -300, 8191, 8191), (511, -511, 8191, -8192),
                           (-511, 0, -8192, 0), (511, 0, -8192, 0), (200, 200, 8191, 8191), (511, -300, 8191, 8191)):
            c = Voice()
            c.write(LFO1 + 0x2C, struct.pack('<I', 0x2000D1D8))
            c.slot(0, JOY_X, MS, a), c.slot(1, JOY_Y, MS, b), c.outside(JOY_X, x), c.outside(JOY_Y, y), c.play()
            for _ in range(2):
                self.assertAlmostEqual(self.multi_shape(c), max(-1, min(1, (a * x + b * y) / 511 / 8192)), 2, (a, b, x, y))
                c.turn()

    def test_rates_move_in_silence(self):
        """A silent voice's LFOs go at the same speed as a sounding one's, or Voice Sync couldn't keep them together.
        The rest waits for the next note."""
        for n in range(3):
            loud, silent = Voice(), Voice()
            for c in (loud, silent):
                c.cmd(0x38, rate(400000)), c.cmd(6, [0, *rate(400000)]), c.cmd(6, [1, *rate(400000)])
                c.slot(0, JOY_Y, R1 + n, 50), c.slot(1, JOY_Y, CUTOFF, 200), c.slot(2, JOY_Y, AMOUNT, -150)
            loud.play()
            plain = silent.got()
            for at in (8191, 3000, -8192, 0):
                for c in (loud, silent):
                    c.outside(JOY_Y, at)
                    for _ in range(3):
                        c.turn()
                self.assertEqual(loud.rates(), silent.rates())
                (self.assertNotEqual if at else self.assertEqual)(silent.rates()[n], 400000)
                self.assertEqual(silent.got(), plain)
            silent.outside(JOY_Y, 8191), silent.turn()
            for i in range(3):
                silent.slot(i, 0, 0, 0)
            silent.turn()
            self.assertEqual(silent.rates()[n], 400000)          # the slots are gone: at once
            silent.play()
            self.assertEqual(silent.got()[0][CUTOFF], 4000 * 8)

    def test_reversed(self):
        """Number 14: bits 0 and 1 turn LFO2 and LFO3 around as sources. The slots stay, and emptying them doesn't change it."""
        for n, bit in ((1, 1), (2, 2)):
            for bits in range(4):
                for first in (0, 1):
                    c = Voice()
                    c.outside(14, bits) if first else None
                    c.cmd(0x0F, [0x7F, 0, 0, 0, 0]) if first else None
                    c.slot(0, LFO_1 + n, RESO, 100), c.cmd(8, [n - 1, 2]), c.cmd(6, [n - 1, *rate(1)])
                    c.outside(14, bits) if not first else None
                    c.play(), c.turn()
                    far = c.got()[0][RESO] - 3500
                    self.assertGreater(-far if bits & bit else far, 1500)

    def test_slot_amounts(self):
        """A slot with the other's amount on top works as one with that amount, from the note's start on"""
        for to in (RESO, S1, P1, MP):
            for own, more, velocity in ((0, 200, 127), (100, 300, 64), (200, -400, 127), (-50, -100, 90), (400, 511, 127), (-300, -511, 127), (0, 0, 127)):
                moved = max(-511, min(511, own + velocity * 258 / 32768 * gain(RESO, more) / 8192 * 511))
                for first in (0, 1):                            # whichever of the two comes first
                    c = Voice()
                    c.write(LFO1 + 0x2C, struct.pack('<I', 0x2000D1D8))
                    c.slot(1 - first, VELO, AMOUNT + first, more), c.slot(first, JOY_X, to, own), c.outside(JOY_X, 8191)
                    c.play(velocity=20), c.turn(), c.play(velocity=velocity)
                    for _ in range(3):
                        if to == MP:
                            self.assertLessEqual(abs(c.multi_pitch() - min(0x95FF, max(0, (60 << 8) + gain(MP, moved)))), 30, (to, own, more))
                        else:
                            self.assertLessEqual(abs(c.got()[0][to] - max(0, min(8191 if to != P1 else 1 << 30, self.PLAIN[to] + gain(to, moved)))), 30 if to == P1 else 12, (to, own, more))
                        c.turn()

    def test_vibrato_fades_in(self):
        """An LFO slot with 0, and the joystick moves its amount. The other way round it turns the wave over."""
        c = Voice()
        c.slot(0, LFO_1, P1, 0), c.slot(1, JOY_Y, AMOUNT, 200)
        c.cmd(0x3A, [1]), c.cmd(0x38, rate(3_000_000))
        c.play()
        for v in (0, 2000, 8191, -8192, 0):
            c.outside(JOY_Y, v), c.turn()
            seen = []
            for _ in range(500):
                c.turn(9), seen.append(c.got()[0][P1] - (60 << 8))
            top = abs(gain(P1, v / 8192 * 200))
            self.assertLessEqual(abs(max(seen) - top), top * .05 + 2), self.assertLessEqual(abs(min(seen) + top), top * .05 + 2)
            if not v:
                self.assertEqual(set(seen), {0})

    def test_amounts_in_a_row_and_in_a_ring(self):
        """Slot 3 moves 2, which moves 1. And slots that move each other stay within their limits."""
        for order in ((0, 1, 2), (2, 1, 0)):
            c = Voice()
            a, b, d = order
            c.slot(a, VELO, RESO, 0), c.slot(b, VELO, AMOUNT + a, 0), c.slot(d, VELO, AMOUNT + b, 200), c.play(velocity=127)
            for _ in range(3):
                c.turn()
            full = 127 * 258 / 32768
            self.assertLessEqual(abs(c.got()[0][RESO] - 3500 - full ** 3 * gain(RESO, 200)), 15)
        r = random.Random(4)
        for _ in range(30):
            c = Voice()
            for i in range(8):
                c.slot(i, r.choice((VELO, LFO_1, NUMBER, RND, KEY)), r.randrange(PITCH, SHIFT_S + 1), r.randrange(-511, 512))
            for _ in range(5):
                c.play(r.randrange(128), r.randrange(1, 128))
                for _ in range(5):
                    c.turn(20)
                    now = struct.unpack('<24h', c.read(0x2000DD20 + 40, 48))
                    self.assertLessEqual(max(map(abs, now)), FULL)
                    g = c.got()[0]
                    self.assertTrue(0 <= g[RESO] <= 8192 and 0 <= g[S1] <= 8192 and 0 <= g[CUTOFF] <= 65536)

    def test_random(self):
        """A new value for each note, the same while it sounds, over the whole range, and not the same in each voice"""
        seen = []
        for number in range(4):
            c = Voice()
            c.write(0x20008B95, bytes([number]))
            c.cmd(0x22, b7(4096, 2)), c.slot(0, RND, RESO, 255)
            row = []
            for _ in range(150):
                c.play(), c.turn()
                row.append(c.got()[0][RESO])
                c.turn(), c.turn()
                self.assertEqual(c.got()[0][RESO], row[-1])
            self.assertGreater(len(set(row)), 140)
            self.assertLess(min(row), 300), self.assertGreater(max(row), 7900)
            self.assertLess(abs(sum(row) / len(row) - 4096), 700)
            seen.append(row)
        for a in range(4):
            for b in range(a):
                self.assertLess(sum(abs(x - y) < 40 for x, y in zip(seen[a], seen[b])), 15)

    def test_korgs_amp_and_eg_velocity_dont_matter(self):
        """Notes with the same velocity but other levels, as AMP VELOCITY and EG VELOCITY make them"""
        c, seen = Voice(), set()
        c.slot(0, VELO, RESO, 200)
        for level in (100, 5120, 8000):
            c.note(pitch=60 << 8, flags=0x20 | 90 << 7, vel=level)
            seen.add(c.got()[0][RESO])
        self.assertEqual(len(seen), 1)


class Nothing(unittest.TestCase):
    """Without slots, the same as with Korg's own bytes in the places where the matrix comes in"""
    def run_both(self, seed, slots_before=False):
        r = random.Random(seed)
        chips = [Voice(), Voice(without_hooks())]
        if slots_before:                                        # used and emptied: all as if it had never been
            for i in range(8):
                chips[0].slot(i, VELO, i + 1, 200)
            chips[0].play(), chips[0].turn(), chips[0].cmd(0x0F, [0x7F, 0, 0, 0, 0]), chips[0].turn()
            chips = [chips[0], Voice(without_hooks())]
            chips[1].play(), chips[1].turn(), chips[1].turn()
        for _ in range(60):
            n = r.randrange(9)
            d = {0: (0x21, b7(r.randrange(8192), 2)), 1: (0x22, b7(r.randrange(8192), 2)), 2: (0x20, b7(r.randrange(8193), 2)),
                 3: (0x12, [0, *b7(r.randrange(8193), 2)]), 4: (0x16, [1, *b7(r.randrange(8193), 2)]),
                 5: (0x10, [r.randrange(3), *b7(r.randrange(-3000, 3000) & 0x1FFFFF, 3)]),
                 6: (0x39, amounts(*r.choice(((r.randrange(-9999, 9999),), (0, r.randrange(-4000, 4000)), (0, 0, r.randrange(-4000, 4000)))))),
                 7: (0x4E, b7(r.randrange(-4000, 4000) & 0x3FFF, 2)), 8: (0x13, [0, r.randrange(3)])}[n]
            flags, what, ticks, pitch = r.choice((0, 0x20)), r.randrange(5), r.randrange(30), r.randrange(38000)
            for c in chips:
                c.cmd(*d)
                if what == 0:
                    c.note(pitch=pitch, flags=flags)
                elif what == 1:
                    c.off()
                c.turn(ticks)
            if not slots_before:
                a, b = (c.everything() for c in chips)
                self.assertEqual(a[1], b[1])
                self.assertEqual(a[0], b[0])
            else:
                self.assertEqual(*(c.got() for c in chips)) if chips[0].read(SETTINGS + 0x69, 1)[0] and what == 0 else None

    def test_never_used(self):
        for seed in range(12):
            self.run_both(seed)

    def test_no_work(self):
        """The main loop's pass costs a few instructions more"""
        c, d = Voice(), Voice(without_hooks())
        c.play()
        self.assertLess(len(c.count(c.job)), 60)


if __name__ == '__main__':
    unittest.main()
