"""Version 2's LFO waves: sample & hold, sample & glide and reverse saw, for LFO1 and LFO2.

First version 1's own LFO tests again, on version 2: whatever doesn't use a new wave has to stay as it was."""
import json
import os
import pickle
import random
import struct
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import build_mod  # noqa: E402
import xdfw  # noqa: E402

BASIC = build_mod.build(common.stock())[0]
_built = build_mod.build(common.stock(), kind='plus')
_fd, _name = tempfile.mkstemp(suffix='.pickle')
with os.fdopen(_fd, 'wb') as _f:
    pickle.dump(_built, _f)
_old = os.environ.get('XD_MOD_BUILT')
os.environ['XD_MOD_BUILT'] = _name                              # the imported tests take version 2 for the mod
import test_mod as T  # noqa: E402
import test_lfo2 as L  # noqa: E402
import test_voice as W  # noqa: E402
os.remove(_name)
os.environ.pop('XD_MOD_BUILT') if _old is None else os.environ.__setitem__('XD_MOD_BUILT', _old)
from test_mod import BOTTOM, MIDDLE, PROGRAM, TOP, with_bits  # noqa: E402
from voicechip import CTL, LFO1, OUT, PHASE, Chip, amounts, b7, rate  # noqa: E402

BASIC_MAIN, BASIC_VOICE = xdfw.split(BASIC)[1][:xdfw.MAIN], xdfw.check(BASIC)['voice']
PLUS_VOICE = xdfw.check(_built[0])['voice']
SECOND, PENDING1, VALUES = L.LFO + 184, L.LFO + 188, L.LFO + 192
SQR, TRI, SAW = 0, 1, 2
with open(os.path.join(common.ROOT, 'tests', 'screens.json')) as _f:
    PICTURES = json.load(_f).get('waves')
SH, SG, RSAW = 3, 4, 5                                          # as in the menu: the wave each belongs to + 3
RANDOM, GLIDE, REVERSE, ONESHOT = 16, 32, 64, 4
HALF, ONE = 1 << 31, 1 << 32


def signed(v):
    return (v & 0xFFFFFFFF) - (ONE if v & HALF else 0)


def following(v):
    """The next value of a voice's row, 28 bits"""
    return (v * 1664525 + 1013904223) & 0xFFFFFFF


NOT_REVERSED = b'\x8F\x0F\x0E\0\x40\0\0'                     # for the mod matrix, goes with each wave: neither LFO2 nor LFO3 is


class Two(L.Two):
    hide = True                                                 # that packet: LFO1 has nothing like it

    def _send(self, e):
        r = super()._send(e)
        if self.hide and self.packets and self.packets[-1][1] == NOT_REVERSED:
            self.packets.pop()
        return r

    def tick(self):
        self.at(0x0802B0FC, 0x0802B100, r5=0x2000BF14)
        if self.signals:                                        # both LFOs may have something to send
            assert set(self.signals) == {(0x20003F40, 1)}
            self.signals.clear()
            self.at(0x080278EC, 0x080278F0, r0=1)

    def second(self, name, position):
        return super().switch(name, position, 1)


class Unit(T.Unit):
    pass


L.Two, L.Unit = Two, Unit
V1 = types.SimpleNamespace(**{k: getattr(m, k) for m, ks in (
    (L, ('Same', 'Unused', 'Popups', 'Saving', 'Room')), (W, ('Identity', 'Twin', 'Both', 'Timing', 'Commands')),
    (T, ('Envelope', 'ModStorage', 'Sound', 'StockBehavior'))) for k in ks})
del L.Same.test_loading_restarts                                # has a class of its own below


class StockBehavior(V1.StockBehavior):
    def test_controls(self):
        meter = ('SHIFT+EG INT',) if 'plus' in build_mod.METERS else ()              # a test build shows its load there
        for k, v in self.want['controls'].items():
            if not k.startswith(meter + ('SHIFT+EG TARGET', 'SHIFT+EG ATTACK', 'SHIFT+EG DECAY', 'SHIFT+LFO WAVE', 'SHIFT+LFO MODE',
                                    'SHIFT+LFO TARGET', 'SHIFT+LFO RATE')):
                self.assertEqual(self.got['controls'][k], v, k)


class SameAsLfo1(V1.Same):
    pass


class Unused(V1.Unused):
    pass


class OldPopups(V1.Popups):
    pass


class OldSaving(V1.Saving):
    def test_what_loading_sends(self):
        """As in version 1, plus one packet for the modulation, and with each wave one for the matrix"""
        load, own = self.x.load, []

        def without(*a):
            got = load(*a)
            own.append([bytes(d[2:]) for _, d in got if d[1] == 0x0E])
            return [p for p in got if p[1][1] != 0x0E and p[1] != NOT_REVERSED]
        self.x.load = without
        super().test_what_loading_sends()
        self.assertEqual(own[-5:], [[], [bytes([0, 4] * 3)], [bytes([0, 4] * 3)], [bytes([0, 4] * 3)], []])


class Room(V1.Room):
    pass


class Identity(V1.Identity):
    pass


class Twin(V1.Twin):
    pass


class Both(V1.Both):
    pass


class OldTiming(V1.Timing):
    pass


class Commands(V1.Commands):
    def test_bad_ones_do_nothing(self):
        """As in version 1, but LFO 1 is there now"""
        c = Chip(PLUS_VOICE)
        W.lfo2(c, 1234, amounts(100), TRI, 63)
        a = c.everything()[0], c.read(0x2000DC00, 0x60)
        for n in (2, 3, 127):
            for command, d in ((6, rate(99)), (7, amounts(1, 2, 3)), (8, [0]), (9, [0]), (10, [])):
                c.cmd(command, [n, *d]) if (command, n) != (10, 2) else None
        for n in (0, 1):
            c.cmd(8, [n, 3]), c.cmd(8, [n, 11])
        b = c.everything()[0], c.read(0x2000DC00, 0x60)
        self.assertEqual(a[1], b[1])
        self.assertEqual(a[0][W.VCO - 0x20000000:0x8A10], b[0][W.VCO - 0x20000000:0x8A10])


class Envelope(V1.Envelope):
    pass


class EnvelopeStorage(V1.ModStorage):
    pass


class EnvelopeSound(V1.Sound):
    pass


class Voice(unittest.TestCase):
    """The waves in the voice chip, against their definition."""
    AMOUNT = 1 << 20                                            # the largest for the pitch, sent as this, used doubled

    def chip(self, lfo, wave, step, shot=0, value=0x1234567):
        c = Chip(PLUS_VOICE)
        c.note()
        c.loop()
        if lfo == 1:
            c.cmd(0x38, rate(step // 2)), c.cmd(0x39, amounts(pitch=self.AMOUNT - 1)), c.cmd(0x4D, [0x3F])
            c.cmd(0x0D, [2, {SH: 0, SG: GLIDE, RSAW: REVERSE}[wave]]), c.cmd(0x3A, [3 | shot * ONESHOT])
        else:
            c.cmd(6, [0, *rate(step // 2)]), c.cmd(7, [0, *amounts(pitch=self.AMOUNT - 1)]), c.cmd(9, [0, 0x3F])
            c.cmd(8, [0, TRI | RANDOM | (GLIDE if wave == SG else 0) | shot * ONESHOT])
        self.at = (LFO1 + 0x18, LFO1 + 0x20) if lfo == 1 else (PHASE, OUT)
        self.n = 2 if lfo == 1 else 0
        if wave != RSAW:
            c.cmd(0x0C, [self.n, *b7(value, 4)])
        return c

    def steps(self, c, n):
        """n steps of the LFO: (phase, output). It moves with every second interrupt."""
        out = []
        for _ in range(n):
            c.tick(2)
            out.append((c.word(self.at[0]) & 0xFFFFFFFF, c.word(self.at[1])))
        return out

    def level(self, v):
        """The output for a wave value of -2^31 to 2^31"""
        return v * (self.AMOUNT - 1) * 2 / ONE

    def test_sample_and_hold(self):
        for lfo in (1, 2):
            c, v, last = self.chip(lfo, SH, 100_000_000), 0x1234567, 0
            for phase, out in self.steps(c, 400):
                if phase < last:
                    v = following(v)
                last = phase
                self.assertLessEqual(abs(out - self.level(signed(v << 4))), 1)

    def test_sample_and_glide(self):
        """A straight line that ends at each value when the next cycle begins"""
        for lfo in (1, 2):
            c = self.chip(lfo, SG, 100_000_000)
            old, v, last = None, 0x1234567, 0
            for phase, out in self.steps(c, 600):
                if phase < last:
                    old, v = v, following(v)
                last = phase
                if old is not None:
                    a, b = signed(old << 4), signed(v << 4)
                    self.assertLessEqual(abs(out - self.level(a + (b - a) * phase / ONE)), 2)

    def test_extreme_values(self):
        """The lowest and highest values there are, both ways: nothing overflows."""
        for lfo in (1, 2):
            for a, b in ((0x8000000, 0x7FFFFFF), (0x7FFFFFF, 0x8000000), (0x8000000, 0x8000000)):
                c = self.chip(lfo, SG, 8_000_000, 1, a)
                self.steps(c, 600)                              # over: it stays at a
                self.assertLessEqual(abs(self.steps(c, 1)[0][1] - self.level(signed(a << 4))), 1)
                c.cmd(0x0C, [self.n, *b7(b, 4)])
                x, y = signed(a << 4), signed(b << 4)
                for phase, out in self.steps(c, 535):
                    self.assertLessEqual(abs(out - self.level(x + (y - x) * phase / ONE)), 2)

    def test_one_shot(self):
        """One value, for good. A glide takes one cycle to get there."""
        for lfo in (1, 2):
            for wave in (SH, SG):
                c = self.chip(lfo, wave, 50_000_000, 1, 0x7654321)
                want = self.level(signed(0x76543210))
                got = [o for _, o in self.steps(c, 400)]
                self.assertTrue(all(abs(o - want) <= 1 for o in (got if wave == SH else got[86:])), (lfo, wave))
                if wave == SG:
                    self.assertTrue(all(p <= q for p, q in zip(got, got[1:86])))
                    self.assertLess(got[0], want / 20)

    def test_no_short_step_at_a_restart(self):
        """The main chip's restart comes a little after or before the voice's own cycle end. Either way every
        cycle has one value, and a glide has no jump."""
        r = random.Random(3)
        for lfo in (1, 2):
            for wave in (SH, SG):
                c, v, all_ = self.chip(lfo, wave, 40_000_000), 0x1234567, []       # 107 steps a cycle
                for _ in range(12):
                    n = 107 + r.randrange(-4, 5)
                    all_ += self.steps(c, n)
                    v = following(v)
                    c.cmd(0x0C, [self.n, *b7(v, 4)])
                out = [o for _, o in all_]
                if wave == SH:
                    runs = [0]
                    for p, q in zip(out, out[1:]):
                        runs.append(0) if p != q else None
                        runs[-1] += 1
                    self.assertEqual(len(runs), 12 + (n > 107))         # the last cycle ended, or not
                    self.assertGreater(min(runs[:12]), 80)
                else:                                           # early by up to 4 of 107 steps: that much of the way is cut
                    self.assertLess(max(abs(p - q) for p, q in zip(out, out[1:])), 2 * self.level(HALF) / 107 * 1.1)

    def test_cycle_ended(self):
        """The short message: a cycle has one value, whether the voice's own end or the message comes first."""
        r = random.Random(4)
        for lfo in (1, 2):
            for wave in (SH, SG):
                c, v, all_ = self.chip(lfo, wave, 40_000_000), 0x1234567, []       # 107 steps a cycle
                record = 0x2000DC2C if lfo == 1 else 0x2000DC20
                for _ in range(30):
                    all_ += self.steps(c, 107 + r.randrange(-12, 13))
                    v = following(v)
                    c.cmd(0x0A, [self.n])
                    self.assertEqual(c.word(record) >> 4 & 0xFFFFFFF, v)
                    self.assertEqual(c.word(self.at[0]), 0)
                out = [o for _, o in all_]
                if wave == SG:
                    self.assertLess(max(abs(p - q) for p, q in zip(out, out[1:])), 2 * self.level(HALF) / 107 * 1.3)

    def test_interrupt_never_sees_half_a_change(self):
        """While the value, the start of a glide and the phase change, Korg's switch holds the interrupt off."""
        import unicorn
        for lfo in (1, 2):
            record = 0x2000DC2C if lfo == 1 else 0x2000DC20
            for command in ([0x0A], [0x0C, *b7(0x7654321, 4)]):
                c = self.chip(lfo, SG, 40_000_000)
                self.steps(c, 60)
                seen = []

                def wrote(uc, t, at, size, v, _):
                    seen.append(struct.unpack('<I', uc.mem_read(0x42200180, 4))[0])
                hooks = [c.u.hook_add(unicorn.UC_HOOK_MEM_WRITE, wrote, begin=b, end=e) for b, e in (
                    (record, record + 7), (self.at[0], self.at[0] + 3))]
                c.cmd(command[0], [self.n, *command[1:]])
                for h in hooks:
                    c.u.hook_del(h)
                self.assertEqual((seen, c.word(0x42200180)), ([0, 0, 0], 1))

    def test_silent_voice_keeps_up(self):
        """All voices draw the same values, whether they sound or not."""
        for lfo in (1, 2):
            a, b = self.chip(lfo, SG, 90_000_000), self.chip(lfo, SG, 90_000_000)
            at = self.at
            b.write(CTL, b'\0')                                 # Korg's flag: this voice is silent
            for c in (a, b):
                c.tick(2000)
            b.write(CTL, b'\1')
            for c in (a, b):
                c.tick(4)
            pa, pb = (c.word(at[0]) & 0xFFFFFFFF for c in (a, b))
            self.assertLess(abs(pa - pb), 200_000_000)
            record = 0x2000DC2C if lfo == 1 else 0x2000DC20
            self.assertEqual(a.read(record, 8), b.read(record, 8))

    def test_reverse_saw(self):
        """LFO1's is the saw upside down, one-shot too. LFO2's is the saw itself with INT turned around."""
        for shot in (0, 1):
            c, s = self.chip(1, RSAW, 40_000_000, shot), Chip(PLUS_VOICE)
            s.note()
            s.loop()
            s.cmd(0x38, rate(20_000_000)), s.cmd(0x39, amounts(pitch=self.AMOUNT - 1)), s.cmd(0x4D, [0x3F])
            s.cmd(0x3A, [SAW | shot * ONESHOT])
            for x in (c, s):
                x.call(0x08001B50, 0xC1)
                x.loop()
            for (p, a), (q, b) in zip(self.steps(c, 300), self.steps(s, 300)):
                self.assertEqual(p, q)
                self.assertLessEqual(abs(a + b), 1)

    def test_back_to_korgs_waves(self):
        """After a new wave, a plain one is the same as if nothing had been."""
        for lfo in (1, 2):
            for wave in (SH, SG, RSAW)[:3 if lfo == 1 else 2]:
                for shot in (0, 1):
                    a, b = self.chip(lfo, wave, 60_000_000, shot), self.chip(lfo, wave, 60_000_000, shot)
                    b = Chip(BASIC_VOICE)
                    b.note()
                    b.loop()
                    cmd = (0x38, 0x39, 0x3A, 0x4D) if lfo == 1 else (6, 7, 8, 9)
                    n = [] if lfo == 1 else [0]
                    a.tick(1000)
                    for c in (a, b):
                        c.cmd(cmd[0], [*n, *rate(30_000_000)]), c.cmd(cmd[1], [*n, *amounts(pitch=9999)])
                        c.cmd(cmd[3], [*n, 0x3F]), c.cmd(cmd[2], [*n, TRI | shot * ONESHOT])
                        if lfo == 1:
                            c.call(0x08001B50, 0xC1), c.loop()
                        else:
                            c.cmd(10, [0])
                    self.assertEqual([o for _, o in self.steps(a, 200)], [o for _, o in self.steps(b, 200)], (lfo, wave, shot))

    def test_every_target(self):
        """Pitch, cutoff and shape: LFO1 and LFO2 do the same with the same values."""
        seen = {}
        for lfo in (1, 2):
            for k, a in (('cutoff', amounts(cutoff=3000)), ('shape', amounts(shape=2500)), ('pitch', amounts(pitch=-7000))):
                c = self.chip(lfo, SH, 2000)
                c.cmd(0x39 if lfo == 1 else 7, ([] if lfo == 1 else [0]) + [*a])
                c.tick(4)
                seen[lfo, k] = out = []
                for v in (0x7FFFFFF, 0x4000000, 0, 0xC000000, 0x8000000):
                    c.cmd(0x0C, [self.n, *b7(v, 4)])
                    c.tick(6)
                    out.append(tuple(c.out()))
        for k in ('cutoff', 'shape', 'pitch'):
            self.assertEqual(seen[1, k], seen[2, k])
            self.assertGreaterEqual(len(set(seen[1, k])), 3)

    def test_wrong_packets(self):
        c = Chip(PLUS_VOICE)
        c.note()
        for d in ((0x0C, [3, 1, 2, 3, 4]), (0x0C, [127, 1, 2, 3, 4]), (0x0D, [0, 64]), (0x0D, [1, 32])):
            before = c.read(0x2000DC00, 0x60), c.read(LFO1, 0x30)
            c.cmd(*d)
            self.assertEqual((c.read(0x2000DC00, 0x60), c.read(LFO1, 0x30)), before)


class Follower:
    """The random values of four voices, as the voice chips have them"""

    def __init__(self):
        self.v, self.drawn = [None] * 4, [0] * 4

    def take(self, packets, n):
        """Returns [(voices, value)] of LFO n's restarts"""
        got = []
        for mask, d in packets:
            if d[1] == 0x0C and d[2] == n:
                x = d[3] | d[4] << 7 | d[5] << 14 | d[6] << 21
                got.append((mask, x))
                for i in range(4):
                    if mask >> i & 1:
                        self.v[i] = x
            elif d[1] == 0x0A and d[2] == n:                    # "cycle ended": they draw the next one themselves
                got.append((mask, None))
                for i in range(4):
                    if mask >> i & 1:
                        self.v[i] = following(self.v[i])
        return got


class Main(unittest.TestCase):
    """Settings, timing and values on the main chip"""

    def setUp(self):
        self.x = Two()
        self.x.watch()

    def state(self):
        """(LFO1's wave, LFO2's wave) as in the menu"""
        return self.x.call(0x08046504, 0xEB), self.x.call(0x08046504, 0xE3)

    def saved(self):
        self.assertEqual(self.x.write_program(7), 1)
        return self.x.read_slot(7)

    def choose(self, lfo, wave):
        self.x.packets.clear()
        self.x.call(0x08046A2C, 0xEB if lfo == 1 else 0xE3, wave)

    def set(self, lfo, **k):
        ids = dict(mode=(0x37, 0xE4), rate=(0x38, 0xE6), depth=(0x39, 0xE7), key=(0x5A, 0xE9), voice=(0x5B, 0xEA))
        for n, v in k.items():
            self.x.call(0x08046A2C, ids[n][lfo - 1], v)

    def test_switch_and_popups(self):
        """SHIFT + LFO WAVE: the new wave of that position, for the LFO that is selected."""
        x = self.x
        for lfo, select in ((1, TOP), (2, MIDDLE)):
            x.popups.clear()
            x.second('LFO MODE', select)
            self.assertEqual(x.popups, [(13, 'LFO EDIT', 'LFO%d' % lfo, 0)])
            for p, text in ((TOP, 'RSAW'), (MIDDLE, 'S&G'), (BOTTOM, 'S&H')):
                x.popups.clear()
                x.second('LFO WAVE', p)
                self.assertEqual(self.state()[lfo - 1], p + 3)
                self.assertEqual(x.popups, [(13, 'LFO%d WAVE' % lfo, text, 0)])
            x.popups.clear()
            x.switch('LFO WAVE', BOTTOM)                        # the plain wave of the same position
            self.assertEqual(self.state()[lfo - 1], SQR)
            self.assertEqual(len(x.popups), 1)

    def test_mode_without_shift_is_the_mode(self):
        x = self.x
        for p in (0, 1, 2):
            x.switch('LFO MODE', p)
            self.assertEqual(x.call(0x08046504, 0x37), p)

    def test_what_the_voices_get(self):
        kind = {SH: 0, SG: GLIDE, RSAW: REVERSE}
        for shot in (0, 1):
            self.set(1, mode=1 - shot), self.set(2, mode=1 - shot, depth=700)
            for w in (SH, SG, RSAW):
                self.choose(1, w)
                p = [bytes(d) for _, d in self.x.packets if d[1] in (0x0D, 0x3A)]
                self.assertEqual(p, [bytes([0x8F, 0x0D, 2, kind[w]]), bytes([0x8F, 0x3A, 3 | shot * 4])])
                self.choose(2, w)
                p = {d[1]: bytes(d[3:]) for _, d in self.x.packets}
                self.assertEqual(p[8][0], (SAW if w == RSAW else TRI | RANDOM | kind[w]) | shot * 4)
            turned = p[7]
            self.choose(2, SAW)
            plain = {d[1]: bytes(d[3:]) for _, d in self.x.packets}[7]
            pitch = [struct.unpack('<i', struct.pack('<I', (q[0] | q[1] << 7 | q[2] << 14) << 11 & 0xFFFFFFFF))[0] >> 11 for q in (plain, turned)]
            self.assertEqual(pitch[0], -pitch[1])
            self.assertNotEqual(pitch[0], 0)
            self.choose(1, TRI)
            self.assertEqual([bytes(d) for _, d in self.x.packets if d[1] == 0x3A], [bytes([0x8F, 0x3A, TRI | shot * 4])])

    def test_one_shot_switch_keeps_the_wave(self):
        x = self.x
        self.choose(1, SH)
        for mode, want in ((0, 7), (1, 3), (2, 3), (0, 7)):
            x.packets.clear()
            self.set(1, mode=mode)
            sent = [d[2] for _, d in x.packets if d[1] == 0x3A]
            self.assertTrue(all(v == want for v in sent), (mode, sent))
            self.assertEqual(self.state()[0], SH)

    def test_midi_ends_it(self):
        x = self.x
        for source in (3, 4):
            self.choose(1, SH), self.choose(2, SG)
            x.call(0x0804528C, 0x36, source, TRI, 1)
            self.assertEqual(self.state(), (TRI, SG))

    def with_lane(self, wave):
        """LFO1's wave, and a sequence that has an LFO WAVE motion (triangle) on step 1 only"""
        x = self.x
        p = bytearray(PROGRAM(0))
        p[172:174], p[174:176], p[182:184] = b'\1\0', bytes([3, 0x36]), b'\1\0'
        p[0xDB] = p[0xDB] & 0xFC | 1                            # the first of the step's five points: 1
        x.load(bytes(p))
        self.assertEqual(x.call(0x08050438, 0, 0, 0, 0), 1)
        self.choose(1, wave)

    def sent1(self):
        return [d[2] for _, d in self.x.packets if d[1] == 0x3A]

    def test_motion_only_borrows_it(self):
        """Korg's step player: the step plays the triangle, the next one the program's wave again."""
        x = self.x
        for sync in (0, 1):
            for wave in range(6):
                self.with_lane(wave)
                self.set(1, voice=sync)
                for _ in range(3):
                    x.packets.clear()
                    x.call(0x080208B0, 0, 0, 0)
                    self.assertEqual(set(self.sent1()) - {TRI}, set())
                    self.assertTrue(self.sent1() or wave == TRI)
                    self.assertEqual(self.state()[0], wave)
                    x.packets.clear()
                    x.call(0x080208B0, 1, 0, 0)
                    for _ in range(3):
                        x.tick()
                    self.assertEqual(set(self.sent1()), {min(wave, 3)})
                    self.assertEqual(any(d[1] == 0x0C for _, d in x.packets), wave in (SH, SG))
                x.call(0x080208B0, 0, 0, 0)                     # saved while the motion plays
                p = self.saved()
                x.load(PROGRAM(3))
                x.load(p)
                self.assertEqual(self.state()[0], wave)

    def test_a_choice_during_motion_counts(self):
        """While the step's triangle plays: the panel's normal waves, the new ones, MIDI and Load Panel"""
        x = self.x
        for act, want in ((lambda: x.switch('LFO WAVE', BOTTOM), SQR), (lambda: x.switch('LFO WAVE', TOP), SAW),
                          (lambda: x.second('LFO WAVE', TOP), RSAW), (lambda: x.second('LFO WAVE', MIDDLE), SG),
                          (lambda: x.call(0x0804528C, 0x36, 4, SAW, 1), SAW)):
            self.with_lane(SH)
            x.call(0x080208B0, 0, 0, 0)
            act()
            self.assertEqual(self.state()[0], want)
            x.packets.clear()
            x.call(0x080208B0, 1, 0, 0)
            self.assertEqual(self.state()[0], want)
            self.assertEqual(set(self.sent1()) - {min(want, 3)}, set())

    def test_recording_and_held_steps(self):
        """A motion can't hold a new wave: nothing is recorded, and a held step leaves the program alone."""
        x, told = self.x, []
        x.stub(0x08044D2C, lambda e: told.append(e.args()[0]))
        for p in (TOP, MIDDLE, BOTTOM):
            x.second('LFO WAVE', p)
        self.assertNotIn(0x36, told)
        x.switch('LFO WAVE', TOP)
        self.assertIn(0x36, told)
        self.choose(1, SH)
        x.stub(0x0802071C, lambda e: 1)
        x.packets.clear()
        for shift in (0, 1):
            for p in (MIDDLE, BOTTOM, TOP):
                x.switch('LFO WAVE', p) if not shift else x.second('LFO WAVE', p)
                self.assertEqual((self.state()[0], self.sent1()), (SH, []))

    def timing(self, lfo, sync, mode=1):
        """Runs the timer for some cycles. Every restart has to bring the voices the value they have drawn
        themselves, and nothing else may be sent."""
        x, n, f = self.x, 2 if lfo == 1 else 0, Follower()
        self.set(lfo, mode=mode, rate=1023, voice=sync, key=1, depth=900)
        self.choose(lfo, SH)
        for _ in range(3):
            x.tick()
        start = f.take(x.packets, n)
        if sync:                                                # one packet, or all would step twice
            self.assertEqual([m for m, _ in start], [15])
        else:                                                   # a value for each, then the restart
            self.assertEqual([(m, v is None) for m, v in start], [(1 << i, False) for i in range(4)] + [(15, True)])
        x.bytes.clear()
        if not sync:                                            # apart from now on
            for i in range(4):
                x.packets.clear()
                x.note(0, 1 << i)
                f.take(x.packets, n)
                for _ in range(37):
                    x.tick()
        x.bytes.clear()
        cycles = 0
        for _ in range(5000):
            x.packets.clear()
            x.tick()
            if x.packets:
                want = [following(v) for v in f.v]
                got = f.take(x.packets, n)
                self.assertEqual(len(got), 1)                   # short: the voices are busy
                self.assertEqual(got[0][1] is None, not sync)
                self.assertEqual(len(x.packets), 1)
                self.assertTrue(all(f.v[i] == want[i] for m, _ in got for i in range(4) if m >> i & 1))
                cycles += len(got)
        self.assertGreater(cycles, 3)
        self.assertEqual([b for b in x.bytes if lfo == 1], [])  # none of Korg's own restarts for LFO1
        if sync:
            self.assertEqual(len(set(f.v)), 1)
        else:
            self.assertEqual(len(set(f.v)), 4)

    def test_cycles_lfo1_sync(self):
        self.timing(1, 1)

    def test_cycles_lfo1_apart(self):
        self.timing(1, 0)

    def test_cycles_lfo2_sync(self):
        self.timing(2, 1)

    def test_cycles_lfo2_apart(self):
        self.timing(2, 0)

    def test_voice_sync_on_and_off(self):
        """On: all voices get one value. Off: each goes its own way from the next cycle on."""
        x, f = self.x, Follower()
        for lfo in (1, 2):
            n = 2 if lfo == 1 else 0
            self.set(lfo, mode=1, rate=1023, voice=0, key=0, depth=900)
            self.choose(3 - lfo, TRI)
            self.choose(lfo, SH)
            for sync in (0, 1, 0, 1):
                self.set(lfo, voice=sync)
                for _ in range(3000):
                    x.tick()
                f.take(x.packets, n)
                x.packets.clear()
                self.assertEqual(len(set(f.v)), 1 if sync else 4)

    def test_same_moments_as_a_plain_wave(self):
        """The restarts of S&H come at the same timer interrupts as stock's for LFO1's triangle."""
        a, b, moments = Two(L.STOCK_MAIN), self.x, [[], []]
        for x in (a, b):
            for p, v in ((0x37, 1), (0x38, 1010), (0x5A, 1), (0x5B, 0)):
                x.call(0x08046A2C, p, v)
        self.choose(1, SH)
        b.packets.clear()
        for x in (a, b):
            x.write(L.L1 + 0x18, bytes(4))
            x.call(0x0802AB30, 0, 15)
        for i in range(4000):
            if i == 100:
                a.note(0, 5), b.note(0, 5)
                b.packets.clear()
            for k, x in enumerate((a, b)):
                x.bytes.clear()
                x.packets.clear()
                x.tick()
                m = sum(v & 15 for _, v in x.bytes) if x is a else sum(m for m, d in x.packets if d[1] in (0x0A, 0x0C))
                if m and i != 100:
                    moments[k].append((i, m))
        self.assertGreater(len(moments[0]), 2)
        self.assertEqual(*moments)

    def test_key_sync(self):
        """A note brings a new value, once, and the voice has it before the note."""
        x, order = self.x, []
        send = x._send

        def packet(e):
            r = send(e)
            if x.packets[-1][1][1] == 0x0C:
                order.append(x.packets[-1])
            return r
        x.u.hook_del(x.stubs[0x0802840C])
        x.stub(0x0802840C, packet)
        x.stub(0x08026E9C, lambda e: order.append('note'))
        for lfo in (1, 2):
            other = 3 - lfo
            self.choose(other, TRI)
            for sync in (0, 1):
                self.set(lfo, key=1, voice=sync, depth=900, rate=0, mode=1)
                self.choose(lfo, SH)
                for _ in range(3):
                    x.tick()
                old = set()
                for voices in (1, 4, 2):
                    order.clear()
                    x.note(0, voices)
                    for _ in range(40):
                        x.tick()
                    self.assertEqual([o == 'note' for o in order], [False, True], (lfo, sync, voices))
                    self.assertEqual(order[0][0], 15 if sync else voices)
                    old.add(bytes(order[0][1]))
                self.assertEqual(len(old), 3)
            self.set(lfo, key=0)
            order.clear()
            x.note(0, 2)
            for _ in range(40):
                x.tick()
            self.assertEqual(order, ['note'])

    def test_bpm(self):
        for lfo in (1, 2):
            x = self.x
            self.choose(3 - lfo, TRI)
            self.set(lfo, mode=2, rate=1023, voice=1, depth=900)
            self.choose(lfo, SG)
            x.tick(), x.tick()
            x.packets.clear()
            x.bytes.clear()
            for _ in range(3000):
                x.clock()
            for _ in range(3):
                x.tick()
            self.assertEqual([m for m, d in x.packets if d[1] == 0x0C and d[2] == (2 if lfo == 1 else 0)], [15])

    def test_loading(self):
        """Each pair of waves, saved, loaded again after another one, and sent."""
        x = self.x
        saved = {}
        for a in range(6):
            for b in range(6):
                self.choose(1, a), self.choose(2, b)
                saved[a, b] = self.saved()
                self.assertEqual(self.state(), (a, b))
        r = random.Random(1)
        order = list(saved) * 2
        r.shuffle(order)
        for want in order:
            x.packets.clear()
            x.load(saved[want])
            self.assertEqual(self.state(), want)
            waves = [d[2] for _, d in x.packets if d[1] == 0x3A]
            self.assertEqual(waves[-1] & 3, want[0] if want[0] < 3 else 3) if waves else None
            x.last1 = waves[-1] & 3 if waves else x.last1
            self.assertEqual(x.last1, min(want[0], 3), want)    # what LFO1's voices have now
            self.assertEqual([d[2] for _, d in x.packets if d[1] == 0x3A and d[2] & 3 != min(want[0], 3)], [])

    def test_random_programs_start_at_once(self):
        x = self.x
        self.choose(1, SH), self.choose(2, SG)
        p = self.saved()
        x.load(PROGRAM(3))
        x.packets.clear()
        x.load(p)
        for _ in range(3):
            x.tick()
        self.assertEqual({d[2] for _, d in x.packets if d[1] == 0x0C}, {0, 2})

    def test_other_versions(self):
        """Version 1 plays the wave a new one belongs to and keeps the rest. So does stock with LFO1."""
        x, one, stock = self.x, L.Two(BASIC_MAIN), L.Two(L.STOCK_MAIN)
        for a, b in ((SH, RSAW), (SG, SH), (RSAW, SG), (TRI, SH), (SG, TRI)):
            x.load(with_bits(PROGRAM(5), L.block((1, 0, 1, 321, 222, 2, 1, 1))))
            self.choose(1, a), self.choose(2, b)
            p = self.saved()
            one.load(p)
            self.assertEqual(one.lfo2(), (b % 3, 0, 1, 321, 222, 2, 1, 1))
            self.assertEqual(one.lfo1()[0], a % 3)
            stock.load(p)
            self.assertEqual(stock.lfo1()[0], a % 3)

    def test_plain_programs_are_saved_as_before(self):
        x, one = self.x, L.Two(BASIC_MAIN)
        for s in (L.OFF, (2, 1, 0, 900, 800, 1, 1, 0)):
            p = with_bits(PROGRAM(8), L.block(s)) if s != L.OFF else PROGRAM(8)
            x.load(p), one.load(p)
            self.assertEqual(x.write_program(5), 1), self.assertEqual(one.write_program(5), 1)
            self.assertEqual(x.read_slot(5), one.read_slot(5))

    def test_load_panel(self):
        """The panel counts for LFO1, so its new wave ends. LFO2 keeps its own."""
        x = self.x
        self.choose(1, SH), self.choose(2, SG)
        send = x._send

        def packet(e):
            r = send(e)
            if x.packets[-1][1][1] == 0x3A:
                x.sent_wave1 = x.packets[-1][1][2] & 3
            return r
        x.u.hook_del(x.stubs[0x0802840C])
        x.stub(0x0802840C, packet)
        T.Envelope.panel(self, x)
        self.assertLess(self.state()[0], 3)
        self.assertEqual(x.sent_wave1, self.state()[0])
        self.assertEqual(self.state()[1], SG)

    def test_menu(self):
        """LFO2 has its own page on button 2, LFO1's wave is the fourth entry of button 7. Every entry goes from
        end to end and shows the right texts."""
        x, drawn = self.x, []
        waves = ['SQR', 'TRI', 'SAW', 'Sample & Hold', 'Sample & Glide', 'Reverse Saw']
        off, number, signs = ['Off', 'On'], [str(v) for v in range(1024)], ['%+d' % v if v else '0' for v in range(-511, 512)]
        pages = {1: ('LFO2', (('LFO2 Wave', waves), ('LFO2 Mode', ['1-Shot', 'Normal', 'BPM']),
                              ('LFO2 Target', ['Cutoff', 'Shape', 'Pitch', 'LFO1 Rate', 'LFO3 Rate']), ('LFO2 Rate', number), ('LFO2 Int', signs),
                              ('LFO2 Target Osc', ['All', 'VCO1+2', 'VCO2', 'Multi']), ('LFO2 Key Sync', off),
                              ('LFO2 Voice Sync', off))),
                 6: ('LFO', (('LFO Target Osc', ['All', 'VCO1+2', 'VCO2', 'Multi']), ('LFO Key Sync', off),
                             ('LFO Voice Sync', off), ('LFO1 Wave', waves)))}
        x.stub(0x08025D88, lambda e: drawn.append(e.read(e.u32(e.u.reg_read(L.A.UC_ARM_REG_SP) + 12), 24)))
        x.load(with_bits(PROGRAM(0), L.block((0, 1, 0, 0, 1, 0, 0, 0))))
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])

        def texts():
            drawn.clear()
            x.call(0x0804AD38)
            return [q.split(b'\0')[0].decode() for q in drawn]
        for page, (_, entries) in pages.items():
            x.write(T.SCREEN_ID + 4, [0, 0])
            for n, (name, values) in enumerate(entries):
                x.button(page)
                self.assertEqual(x.entry()[:2], (page, n))
                for _ in range(20):
                    x.encoder(-63)
                for v in range(len(values) + 1):
                    v = min(v, len(values) - 1)
                    self.assertEqual(x.entry()[2], v, name)
                    if v < 8 or v > len(values) - 3 or v == 511:
                        self.assertIn(values[v], texts())
                    x.encoder(1)
                x.call(0x08046A2C, 0xE4, 1)                     # in BPM mode Rate has 16 steps
            x.button(page)
            self.assertEqual(x.entry()[:2], (page, 0))
        self.assertEqual(self.state(), (RSAW, RSAW))

    def test_pictures_match_mockups(self):
        """Titles, names, texts and the row of dots of every new screen"""
        x, got = Two(), {}
        for lfo, select in ((1, TOP), (2, MIDDLE)):
            got['popup edit %d' % lfo] = x.popup(lambda: x.second('LFO MODE', select)), T.scope()
            for p, n in ((TOP, 'rsaw'), (MIDDLE, 's&g'), (BOTTOM, 's&h')):
                got['popup %d %s' % (lfo, n)] = x.popup(lambda: x.second('LFO WAVE', p)), T.scope()
        x.load(with_bits(PROGRAM(0), L.block((1, 1, 2, 511, 767, 0, 0, 0))))
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        for page, n in ((1, 8), (6, 4)):
            for i in range(n):
                x.write(0x20009ACF, b'\0')
                x.take()
                x.button(page)
                got['menu %d %d' % (page + 1, i + 1)] = x.take(), ()
        self.assertEqual(L.MOCK['edit 1'], T.shot(T.picture(*got['popup edit 1'])))
        self.assertEqual(L.MOCK['edit 2'], T.shot(T.picture(*got['popup edit 2'])))
        self.assertEqual({k: T.shot(T.picture(*v)) for k, v in got.items()}, PICTURES)

    def test_open_entry_follows_the_panel(self):
        x = self.x
        x.write(T.SCREEN_ID, struct.pack('<IBBB', 0x0806F4C0, 5, 0, 16))
        x.write(T.MODE, [5])
        for lfo, page, entry, position in ((1, 6, 3, TOP), (2, 1, 0, MIDDLE)):
            x.second('LFO MODE', position)
            x.write(T.SCREEN_ID + 4, [page, entry - 1 if entry else 7])
            x.button(page)
            self.assertEqual(x.entry()[:2], (page, entry))
            for p in (TOP, MIDDLE, BOTTOM):
                x.second('LFO WAVE', p)
                self.assertEqual(x.entry()[2], p + 3)

    def test_wrong_numbers(self):
        for i in (0xE3, 0xEB):
            self.x.call(0x08046A2C, i, 4)
            for v in (6, 255, 0x7FFF, 0xFFFFFFFF):
                self.x.call(0x08046A2C, i, v)
                self.assertEqual(self.x.call(0x08046504, i), 4)

    def test_state_fits(self):
        """Nothing else in the mod's RAM is touched."""
        x = self.x
        x.write(L.LFO + 0x150, b'\xA5' * 0x70)
        x.write(0x20015E50, b'\xA5' * 0x1B0)
        self.choose(1, SH), self.choose(2, SH)
        x.second('LFO MODE', BOTTOM), x.second('LFO WAVE', BOTTOM), x.knob('LFO INT', T.raw(900)), x.second('LFO TARGET', TOP)
        x.write(L.L1 + 0x1C, [4])
        for _ in range(50):
            x.note(0, 15), x.tick()
        self.assertEqual(x.read(L.LFO + 0x150, 0x70), b'\xA5' * 0x70)
        self.assertEqual(x.read(0x20015E50, 0x1B0), b'\xA5' * 0x1B0)


if __name__ == '__main__':
    unittest.main()
