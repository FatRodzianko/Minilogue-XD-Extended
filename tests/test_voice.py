"""LFO2 in the voice chip. Everything is compared with Korg's 1.02 voice code."""
import hashlib
import os
import random
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402,F401  (sets the paths)
import test_main  # noqa: E402
import xdfw  # noqa: E402
from test_mod import MAIN, STOCK, VLIST, VSB, Unit  # noqa: E402
from voicechip import AMOUNT, CTL, GAPS, LFO1, LFOS, OUT, PHASE, SETTINGS, VCO, Chip, amounts, b7, rate  # noqa: E402

OLD, NEW = xdfw.check(STOCK)['voice'], xdfw.check(VSB)['voice']
RATE, AMOUNTS, WAVE, TARGETS, RESTART = 6, 7, 8, 9, 10           # commands
LFO_CMDS = (0x38, 0x39, 0x3A, 0x4D)
ONESHOT, KEYSYNC = 4, 8
SQUARE, TRI, SAW = 0, 1, 2
FAST, SLOW = 60_000_000, 700_000                    # half cycles of about 9 and 770 LFO steps


def voice1(packets):
    return [d for mask, d in packets if mask & 1]


def programs(numbers):
    x = Unit(MAIN)
    return [voice1(x.load(test_main.program(i))) for i in numbers]


def lfo1(c, r, a, wave, targets):
    c.cmd(0x38, rate(r)), c.cmd(0x39, a), c.cmd(0x3A, [wave]), c.cmd(0x4D, [targets])


def lfo2(c, r, a, wave, targets, n=0):
    c.cmd(RATE, [n, *rate(r)]), c.cmd(AMOUNTS, [n, *a])
    c.cmd(WAVE, [n, wave]), c.cmd(TARGETS, [n, targets])


def some_lfo(rng):
    a = amounts(rng.choice((0, rng.randint(-30000, 30000))), rng.choice((0, rng.randint(-4088, 4088))),
                rng.choice((0, rng.randint(-4088, 4088))))
    return rng.choice((FAST, SLOW, rng.randint(2000, 3 * FAST))), a, rng.randint(0, 2), rng.randint(0, 63)


def one_target(rng, s):
    """The same with one amount only: LFO2 moves the pitch, the cutoff or the shape."""
    k = rng.randrange(3)
    a = b''.join(s[1][i:j] if n == k else amounts()[i:j] for n, (i, j) in enumerate(((0, 3), (3, 5), (5, 7))))
    return s[0], a, s[2], s[3]


def base(c, prog):
    """A program without its LFO, engine made audible in every place an LFO can reach."""
    for d in prog:
        if d[1] not in LFO_CMDS:
            c.packet(d)


class Files(unittest.TestCase):
    def test_only_planned_bytes(self):
        ok = set()
        for at, old, new in VLIST:
            o = at - 0x08000000
            self.assertEqual((OLD[o:o + len(old)], NEW[o:o + len(new)]), (old, new))
            ok |= set(range(o, o + len(new)))
        self.assertEqual([i for i in range(len(OLD)) if OLD[i] != NEW[i] and i not in ok], [])
        self.assertEqual(len(NEW), 0x20000)
        self.assertEqual(NEW[0xEA04:0x1EEDC], OLD[0xEA04:0x1EEDC])          # user oscillator interface

    def test_korgs_unpacker(self):
        """The main chip's own code finds and unpacks the new voice image and the factory programs."""
        import test_tools
        body = xdfw.split(VSB)[1]
        v, _, p, _ = xdfw.ext_table(body)
        for o, want in ((v, NEW), (p, xdfw.check(STOCK)['progs'])):
            blob = xdfw.blob_at(body, o)
            self.assertEqual(bytes(test_tools.KorgUnpacker().run(blob)), want)

    def test_versions(self):
        s = xdfw.check(VSB)
        self.assertEqual((s['version'], s['voice version'], s['panel version']), ('2.19', '1.06', '1.02'))


class Identity(unittest.TestCase):
    """While nothing talks to LFO2, all of Korg's RAM and every output must be as in stock after every tick."""

    def run_programs(self, part):
        rng = random.Random(part)
        for prog in programs(range(part, 200, 40)):
            a, b = Chip(OLD), Chip(NEW)
            low = [0x20010000]
            a.u.hook_add(__import__('unicorn').UC_HOOK_MEM_WRITE,
                         lambda uc, t, at, size, v, _: low.__setitem__(0, min(low[0], at)),
                         begin=0x2000DA80, end=0x2000FFFF)
            for d in prog:
                a.packet(d), b.packet(d)
            for step in range(60):
                k = rng.randrange(8)
                if k < 2:
                    args = rng.randint(0, 38000), rng.randrange(0x40), rng.randint(0, 8191)
                    a.note(*args), b.note(*args)
                elif k == 2:
                    a.off(), b.off()
                elif k < 6:
                    s = some_lfo(rng)
                    n = rng.randrange(4)
                    d = ((0x38, rate(s[0])), (0x39, s[1]), (0x3A, [s[2] | rng.choice((0, 0, 4))]), (0x4D, [s[3]]))[n]
                    a.cmd(*d), b.cmd(*d)
                elif k == 6:
                    a.call(0x08001B50, 0xC1), b.call(0x08001B50, 0xC1)      # voice sync restart
                else:
                    d = rng.choice(prog)
                    a.packet(d), b.packet(d)
                for _ in range(rng.randint(1, 12)):
                    a.tick(), b.tick()
                    self.assertEqual(a.out(), b.out())
                    if rng.random() < .3:
                        a.loop(), b.loop()
                self.assertEqual(a.everything(), b.everything())
            # nothing of Korg's comes near the new state, the stack included
            self.assertGreater(low[0], LFOS + 0x1000)

    def test_after_use(self):
        """LFO2 used hard, then its amounts set to 0: the voice ends up where stock is."""
        rng = random.Random(5)
        for prog in programs((3, 60, 111)):
            a, b = Chip(OLD), Chip(NEW)
            for c in (a, b):
                for d in prog:
                    c.packet(d)
                c.note()
            for _ in range(4):
                lfo2(b, *one_target(rng, some_lfo(rng)))
                a.tick(300), b.tick(300)
                b.cmd(AMOUNTS, [0, *amounts()])
                a.tick(4), b.tick(4)                     # two updates of each VCO
                self.assertEqual(a.out(), b.out())
                self.assertEqual(self.settled(a), self.settled(b))

    def settled(self, c):
        """All RAM but the received packets and the rounding remainders the outputs carry along."""
        ram, regs = c.everything()
        ram = bytearray(ram)
        for at, n in ((0x20008B94, 0x1060), (CTL + 0x28, 4), (VCO, 4), (VCO + 0x14, 4), (VCO + 0x60, 4),
                      (VCO + 0x74, 4), *GAPS):
            ram[at - 0x20000000:at - 0x20000000 + n] = bytes(n)
        return bytes(ram)

    def test_programs(self):
        for part in range(8):
            self.run_programs(part)


class Twin(unittest.TestCase):
    """LFO2 alone must do exactly what LFO1 alone does in stock."""

    def pair(self, prog, s, seed):
        rng = random.Random(seed)
        a, b = Chip(OLD), Chip(NEW)
        base(a, prog), base(b, prog)
        lfo1(a, *s), lfo2(b, *s)
        # LFO1 of the modded voice is left at amount 0 with another wave, rate and target
        lfo1(b, rng.randint(1, FAST), amounts(), rng.randint(0, 2), rng.randint(0, 63))
        for c in (a, b):
            c.call(0x08001106)
            c.note(28000)
        b.cmd(RESTART, [0])
        return rng, a, b

    def test_everything_together(self):
        progs = programs(range(0, 200, 9))
        moved = set()
        for i, prog in enumerate(progs):
            s = one_target(random.Random(i), some_lfo(random.Random(1000 + i)))
            rng, a, b = self.pair(prog, s, i)
            still = None
            for step in range(40):
                k, skip = rng.randrange(6), 0
                if k == 0:
                    p = rng.randint(3000, 38000)
                    a.note(p), b.note(p)                 # new pitch while sounding
                elif k == 1:
                    s = one_target(rng, some_lfo(rng))
                    lfo1(a, *s), lfo2(b, *s)
                elif k == 2:
                    d = rng.choice([d for d in prog if d[1] not in LFO_CMDS])
                    a.packet(d), b.packet(d)
                    skip = 2 if d[1] == 0x50 else 0      # engine change: next LFO step puts it right
                elif k == 3:
                    w = [s[2] | ONESHOT]
                    a.cmd(0x3A, w), b.cmd(WAVE, [0] + w)
                for t in range(rng.randint(2, 40)):
                    a.tick(), b.tick()
                    x, y = a.out(), b.out()
                    if t < skip:
                        x, y = x[:7], y[:7]
                    self.assertEqual(x, y, (i, step, s))
                    if still and len(still) == len(x):
                        moved |= {n for n in range(len(x)) if x[n] != still[n]}
                    still = x
                a.loop(), b.loop()
        self.assertEqual(moved, set(range(9)))           # the runs reached every output

    def test_lowest_shape(self):
        """At the very lowest amount LFO1's square overflows in the multi engine. LFO2's doesn't."""
        a, b = Chip(OLD), Chip(NEW)
        low = b7(0, 3) + b7(0x1000, 2) + b7(0, 2)
        for c in (a, b):
            c.cmd(0x50, [0, 0, 0])
        lfo1(a, FAST, low, SQUARE, 32), lfo2(b, FAST, low, SQUARE, 32)
        seen = [set(), set()]
        for c, s in zip((a, b), seen):
            c.note()
            for _ in range(200):
                c.tick()
                s.add(c.multi()[1] > 0)
        self.assertEqual(seen, [{False}, {False, True}])


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class Both(unittest.TestCase):
    """Both at once: the outputs must be the sum of what two stock voices' LFOs make."""

    def curve(self, c, v, x):
        """Korg's shape lookup for VCO v, written out here from the disassembly"""
        row = c.word(v + 0x48)
        lo, slope = struct.unpack('<Hh', c.read(row + 4 * ((x >> 13) + 1), 4))
        y = lo + (slope * (x & 0x1FFF) >> 13)
        if y < 16 or y >= 0x1FF0:
            return c.word(v + (0x54 if y < 16 else 0x58))
        off, scale = struct.unpack('<2I', c.read(v + 0x4C, 8))
        return off + (y * scale >> 5)

    def tune(self, c, v, x):
        t = c.word(v + 0x34) + (x >> 9) * 6
        step, at, slope = struct.unpack('<3H', c.read(t, 6))
        return step, at + ((x & 0x1FF) * slope >> 9)

    def test_sum(self):
        progs = programs(range(4, 200, 14))
        reached = set()
        for i, prog in enumerate(progs):
            rng = random.Random(77 + i)
            one, two = some_lfo(rng), some_lfo(rng)
            if i % 3 == 0:                               # full depth on shape and everything else
                one = (one[0], amounts(30000, 4088, 4088), one[2], 63)
                two = (two[0], amounts(30000, 4088, 4088), two[2], 63)
            if i % 3 == 1:
                one = (one[0], amounts(-30000, -4088, -4088), one[2], 63)
                two = (two[0], amounts(-30000, -4088, -4088), two[2], 63)
            two = one_target(random.Random(i // 3 + i), two)
            s1, s2, m = Chip(OLD), Chip(OLD), Chip(NEW)
            for c in (s1, s2, m):
                base(c, prog)
                if i % 3 == 0:                           # shape knobs all the way up
                    c.cmd(0x12, [0, *b7(8191, 2)]), c.cmd(0x12, [1, *b7(8191, 2)])
            lfo1(s1, *one), lfo1(s2, *two), lfo1(m, *one), lfo2(m, *two)
            for c in (s1, s2, m):
                c.call(0x08001106)
                c.note(20000 + 900 * i)
            m.cmd(RESTART, [0])
            for t in range(500):
                before = [c.read(LFO1 + 0x20, 12) for c in (s1, s2)]
                due = [m.word(v + 0x40) & 1 == 1 for v in (VCO, VCO + 0x60)]
                for c in (s1, s2, m):
                    c.tick()
                (p1, c1, h1), (p2, c2, h2) = [struct.unpack('<3i', x) for x in before]
                for k, v in enumerate((VCO, VCO + 0x60)):
                    if not due[k] or t < 4:
                        continue
                    f1, f2 = one[3] >> k & 1, two[3] >> k & 1
                    x = clamp(m.word(v + 0x30) + p1 * f1 + p2 * f2, 0, 0x95FF)
                    step, at = self.tune(m, v, x)
                    self.assertEqual((m.word(v + 0x1C), m.word(v + 0x24)), (step, at), (i, t, k))
                    f1, f2 = one[3] >> (3 + k) & 1, two[3] >> (3 + k) & 1
                    raw = m.word(v + 0x44) + h1 * f1 + h2 * f2
                    x = max(raw, -8192)
                    self.assertLess(raw, 24576)          # Korg's table ends there
                    reached |= {'below' if raw < -8192 else 'top' if raw > 16383 else 'inside'}
                    self.assertEqual(m.word(v + 0x38), self.curve(m, v, x), (i, t, k, raw))
                (p1, c1, h1), (p2, c2, h2) = [struct.unpack('<3i', c.read(LFO1 + 0x20, 12)) for c in (s1, s2)]
                r4 = m.word(LFO1 + 0x2C)
                free = struct.unpack('<H', m.read(r4 + 0x10, 2))[0]
                f1, f2 = one[3] >> 2 & 1, two[3] >> 2 & 1
                want = clamp(free + p1 * f1 + p2 * f2, 0, 0x95FF) if f1 or f2 else free
                pitch, shape = m.multi()
                self.assertEqual(m.word(LFO1 + 0x24) - c1 - c2 in (0, 1), True)        # below one step
                if m.read(CTL + 2, 1) == b'\0':
                    self.assertEqual(pitch, want)
                    want = clamp(s1.multi()[1] + s2.multi()[1], -2 ** 31, 2 ** 31 - 1)
                    self.assertEqual(shape, want)
        self.assertEqual(reached, {'below', 'inside', 'top'})        # below the table: held at its edge

    def test_shape_curve(self):
        """The clamping or folding curve: only LFOs that move the shape count, any square clamps."""
        m, rng = Chip(NEW), random.Random(9)
        curve = lambda k: m.word(VCO + 0x60 * k + 0x48) & 16
        wave, amount, target = [0, 0], [0, 0], [0, 0]
        lfo1(m, 1, amounts(), 0, 0), lfo2(m, 1, amounts(), 0, 0)
        seen = set()
        for _ in range(3000):                            # one command at a time, in any order
            n, k = rng.randrange(2), rng.randrange(4)
            if k == 0:
                wave[n] = rng.randrange(3)
                m.cmd(*((0x3A, [wave[0]]), (WAVE, [0, wave[1]]))[n])
            elif k == 1:
                amount[n] = rng.randrange(2)
                a = amounts(0, 0, 2000 * amount[n])
                m.cmd(*((0x39, a), (AMOUNTS, [0, *a]))[n])
            elif k == 2:
                target[n] = rng.randrange(4)
                m.cmd(*((0x4D, [target[0] << 3]), (TARGETS, [0, target[1] << 3]))[n])
            else:
                m.cmd(0x13, [n, rng.randrange(3)])       # another VCO wave keeps the choice
            for v in range(2):
                on = [i for i in range(2) if amount[i] and target[i] >> v & 1]
                fold = all(wave[i] for i in on) if 1 in on else wave[0] != 0
                self.assertEqual(curve(v), 16 * fold, (wave, amount, target, v))
                seen.add((tuple(on), wave[0] != 0, wave[1] != 0))
        self.assertEqual(len(seen), 16)


class Timing(unittest.TestCase):
    """Restart, one-shot and silence"""

    def phase(self, c):
        return struct.unpack('<I', c.read(PHASE, 4))[0]

    def test_key_sync(self):
        for sync in (0, KEYSYNC):
            c = Chip(NEW)
            lfo2(c, SLOW, amounts(3000), TRI | sync, 3)
            c.note(), c.tick(50)
            for retrigger in (0, 1):                     # a new note, then one while sounding
                if not retrigger:
                    c.off(), c.tick(30)
                before = self.phase(c)
                self.assertTrue(before)
                one = c.word(LFO1 + 0x18)
                c.note()
                self.assertEqual(self.phase(c), 0 if sync else before)
                self.assertEqual(c.word(LFO1 + 0x18), one)          # LFO1 not restarted by it
                c.tick(20)
            c.cmd(0x3A, [TRI]), c.cmd(0x38, rate(SLOW)), c.tick(9)
            before = self.phase(c)
            c.note(flags=0x30)                           # LFO1's own key sync
            self.assertEqual(c.word(LFO1 + 0x18), 0)
            self.assertEqual(self.phase(c), 0 if sync else before)

    def test_one_shot(self):
        c = Chip(NEW)
        lfo2(c, FAST, amounts(9000), TRI | ONESHOT, 3)
        c.note(), c.cmd(RESTART, [0])

        def run():
            v = []
            for _ in range(60):
                c.tick()
                v.append(c.word(OUT))
            return v
        v = run()
        self.assertGreater(max(v), 3000)
        self.assertGreaterEqual(min(v), 0)
        self.assertEqual(set(v[45:]), {0})
        self.assertEqual(set(run()), {0})
        c.cmd(RESTART, [0])
        self.assertGreater(max(run()), 3000)
        c.note()
        self.assertEqual(set(run()), {0})                # without key sync a note doesn't restart it
        c.cmd(WAVE, [0, TRI | ONESHOT | KEYSYNC]), run()
        c.note()
        self.assertGreater(max(run()), 3000)

    def test_silent_voice_keeps_time(self):
        a, b = Chip(OLD), Chip(NEW)
        a.cmd(0x38, rate(123457)), b.cmd(RATE, [0, *rate(123457)])
        for c in (a, b):
            c.tick(1001)
        self.assertTrue(self.phase(b))
        self.assertEqual(a.read(LFO1 + 0x18, 4), b.read(PHASE, 4))

    def test_rate(self):
        """Full turn at LFO1's fastest setting: the same number of ticks for both"""
        turns = []
        for image, setup, at in ((OLD, lambda c: lfo1(c, FAST, amounts(5), SAW, 3), LFO1 + 0x18),
                                 (NEW, lambda c: lfo2(c, FAST, amounts(5), SAW, 3), PHASE)):
            c = Chip(image)
            setup(c), c.note()
            last, n = 0, []
            for t in range(400):
                c.tick()
                p = struct.unpack('<I', c.read(at, 4))[0]
                if p < last:
                    n.append(t)
                last = p
            turns.append(n)
        self.assertEqual(*turns)


class Commands(unittest.TestCase):
    def test_bad_ones_do_nothing(self):
        c = Chip(NEW)
        lfo2(c, 1234, amounts(100), TRI, 63)
        a = c.everything(), c.read(LFOS, 40)
        c.cmd(RATE, [1, *rate(99)]), c.cmd(AMOUNTS, [1, *amounts(1, 2, 3)]), c.cmd(WAVE, [1, 0])
        c.cmd(TARGETS, [1, 0]), c.cmd(RESTART, [1]), c.cmd(WAVE, [0, 3]), c.cmd(WAVE, [0, 11])
        c.cmd(RATE, [127, *rate(99)])
        b = c.everything(), c.read(LFOS, 40)
        self.assertEqual(a[1], b[1])
        self.assertEqual(a[0][0][VCO - 0x20000000:0x8A10], b[0][0][VCO - 0x20000000:0x8A10])
        self.assertEqual(c.word(LFOS + 40), 0)

    def test_back_to_back_and_other_voices(self):
        """Packets sent without a pause are taken one by one, and only by the voice they're for."""
        c = Chip(NEW)
        d = (bytes([0x81, RATE, 0, *rate(777)]) + bytes([0x82, RATE, 0, *rate(888)])
             + bytes([0x8F, AMOUNTS, 0, *amounts(-5, -6, 7)]) + bytes([0x81, WAVE, 0, SAW | KEYSYNC])
             + bytes([0x81, TARGETS, 0, 9]) + bytes([0x81, 0x38, *rate(555)]))
        for x in d:
            c.call(0x08001B50, x)
        for _ in range(8):
            c.call(0x08001E74)
        self.assertEqual(struct.unpack('<4Bi', c.read(LFOS, 8)), (1, SAW, 9, 3, -10))
        self.assertEqual((c.word(AMOUNT), c.word(PHASE), c.word(PHASE + 4)), (-10, 0, 1554))
        self.assertEqual(c.read(LFO1 + 6, 2), bytes([3, SAW]))
        self.assertEqual([c.read(VCO + a, 2) for a in (0x12, 0x72)], [b'\1\0', b'\0\0'])
        self.assertEqual(c.word(LFO1 + 0x14), 1110)

    def test_stock_voice_ignores_them(self):
        """New main chip, voices not updated yet: no effect, and the next packet is still understood."""
        a, b = Chip(OLD), Chip(OLD)
        lfo2(b, FAST, amounts(3000), TRI, 63), b.cmd(RESTART, [0])
        for _ in range(6):
            b.call(0x08001E74)
        for c in (a, b):
            for d in programs((7,))[0]:
                c.packet(d)
            c.note()
        for _ in range(100):
            a.tick(), b.tick()
            self.assertEqual(a.out(), b.out())

    def test_interrupt_never_sees_half_a_change(self):
        """What belongs together is changed with the control interrupt switched off, then on again."""
        import unicorn
        c, bad, seen = Chip(NEW), [], set()

        def wrote(uc, t, at, size, v, _):
            seen.add(at)
            if struct.unpack('<I', uc.mem_read(0x42200180, 4))[0]:
                bad.append(hex(at))
        for at, n in GAPS:                               # the rate stands alone and isn't changed here
            c.u.hook_add(unicorn.UC_HOOK_MEM_WRITE, wrote, begin=at, end=at + n - 1)
        for row in (VCO + 0x48, VCO + 0xA8):
            c.u.hook_add(unicorn.UC_HOOK_MEM_WRITE, wrote, begin=row, end=row + 3)
        c.write(0x42200180, b'\1\0\0\0')
        for w in range(3):
            c.cmd(AMOUNTS, [0, *amounts(w % 2, 0, w // 2)]), c.cmd(WAVE, [0, w | 4]), c.cmd(TARGETS, [0, 63])
            self.assertEqual(c.word(0x42200180), 1)
        self.assertEqual(bad, [])
        self.assertTrue({AMOUNT, OUT, LFO1 + 6, LFO1 + 7, *(VCO + i for i in (0x12, 0x13, 0x72, 0x73))} <= seen)

    def test_power_on_state(self):
        c = Chip(NEW)
        self.assertEqual(c.read(LFOS, 40), bytes(40))
        self.assertEqual(b''.join(c.read(*g) for g in GAPS), bytes(sum(n for _, n in GAPS)))
        # Korg's start-up clears the RAM it lies in: 0x4000 words from 0x20000000, up to the stack top
        self.assertEqual(hashlib.sha256(NEW[0x200:0x216]).hexdigest()[:16],
                         '0163f31fe64e702b')

    def test_no_pointer_into_the_state(self):
        """No code in stock loads an address between its last variable and the stack."""
        import capstone
        import re
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        for a in range(0x200, 0xD600, 2):
            i = next(md.disasm(OLD[a:a + 4], 0x08000000 + a), None)
            m = i and i.mnemonic.startswith('ldr') and re.search(r'\[pc, #(0x[0-9a-f]+|\d+)\]', i.op_str)
            if m:
                at = (a + 4 & ~3) + int(m[1], 0)
                self.assertFalse(0x2000DA80 <= struct.unpack_from('<I', OLD, at)[0] < 0x2000FF00, hex(a))


class Load(unittest.TestCase):
    """Time of the control interrupt. An estimate: the emulator doesn't count cycles."""
    PERIOD = 1024                                        # cycles between two of them

    @classmethod
    def setUpClass(cls):
        import capstone
        cls.md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        cls.cost = {}

    def cycles(self, image, trace):
        """Cortex-M4 cycles, rounded up: taken branches 3, loads and stores 2, plus 2 wait states for every
        16 bytes of flash read (Korg sets FLASH_ACR to 2: caches and prefetch off), plus entry and exit."""
        total, line = 24, None
        for n, at in enumerate(trace):
            if (image, at) not in self.cost:
                i = next(self.md.disasm(self.chip.read(at, 4), at))
                m, size = i.mnemonic, i.size
                c = 1
                if m.startswith(('pop', 'push', 'ldm', 'stm')):
                    c = 2 + i.op_str.count(',')
                elif m.startswith(('ldrd', 'strd')):
                    c = 3
                elif m.startswith(('ldr', 'str')):
                    c = 4 if '[pc' in i.op_str else 2
                self.cost[image, at] = c, size
            c, size = self.cost[image, at]
            total += c
            if n + 1 < len(trace) and trace[n + 1] != at + size:
                total += 2
            for x in (at >> 4, at + size - 1 >> 4):
                if x != line:
                    total, line = total + 2, x
        return total

    def measure(self, image, one, two):
        """(longest, average) tick in instructions and in cycles, over many settings"""
        rng, n, cy = random.Random(3), [], []
        for prog in PROGS:
            c = Chip(image)
            base(c, prog)
            for _ in range(5):
                s = [(rng.choice((FAST, SLOW)), amounts(rng.randint(1, 30000), rng.randint(1, 4088),
                      rng.randint(1, 4088)), rng.randint(0, 2), 63) for _ in range(2)]
                if one:
                    lfo1(c, *s[0])
                else:
                    lfo1(c, s[0][0], amounts(), s[0][2], 63)
                if two:
                    lfo2(c, *one_target(rng, s[1]))
                c.note(rng.randint(5000, 38000)), c.tick(rng.randint(0, 9))
                for _ in range(8):
                    self.chip = c
                    t = c.count(c.interrupt)
                    n.append(len(t)), cy.append(self.cycles(image, t))
        return max(n), sum(n) / len(n), max(cy), sum(cy) / len(cy)

    def test_interrupt(self):
        global PROGS
        PROGS = programs(range(0, 200, 20))
        r = {}
        for name, a in (('stock, LFO1 off', (OLD, 0, 0)), ('mod, both off', (NEW, 0, 0)),
                        ('stock, LFO1 on', (OLD, 1, 0)), ('mod, LFO1 on', (NEW, 1, 0)),
                        ('mod, LFO2 on', (NEW, 0, 1)), ('mod, both on', (NEW, 1, 1))):
            r[name] = self.measure(*a)
            print('%-16s instructions: longest %3d, average %5.1f   cycles: longest %3d, average %5.1f = %4.1f %%'
                  % (name, *r[name], r[name][3] / self.PERIOD * 100), file=sys.stderr)
        self.assertGreater(r['stock, LFO1 on'][0], 200)
        self.assertLess(r['mod, LFO1 on'][3] - r['stock, LFO1 on'][3], .05 * self.PERIOD)
        self.assertLess(r['mod, both on'][3] - r['stock, LFO1 on'][3], .12 * self.PERIOD)
        self.assertLess(r['mod, both on'][2], .8 * self.PERIOD)


if __name__ == '__main__':
    unittest.main()
