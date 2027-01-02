"""Version 2: version 1 plus fixes of Korg's own code. So far: the first note of the VPM engine."""
import json
import os
import random
import struct
import sys
import hashlib
import unittest

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, arm_const as A

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mod as T  # noqa: E402
import test_voice_meter as M  # noqa: E402
import xdfw  # noqa: E402
from voicechip import Chip, b7  # noqa: E402

VSB, PLIST, VLIST = T.build_mod.build(T.STOCK, kind='plus')
STOCK, BASIC, PLUS = [xdfw.check(v)['voice'] for v in (T.STOCK, T.VSB, VSB)]
HOOK, CREEP, DECAY1, ATTACK = 0x08006F24, 14, 12, 0x5D             # 0x40 + 0x1D: the VPM engine's attack
ENGINE, OUT = 0x2000BCB0, struct.unpack('<I', STOCK[0x14F8:0x14FC])[0]


class Files(unittest.TestCase):
    def test_only_planned_bytes(self):
        """Both chips: nothing but the places in the lists, and those held Korg's bytes"""
        for korg, ours, patches in ((STOCK, PLUS, VLIST), (T.STOCK_MAIN, xdfw.split(VSB)[1][:xdfw.MAIN], PLIST)):
            ok = set()
            for at, old, new in patches:
                o = at - 0x08000000
                self.assertEqual((korg[o:o + len(old)], ours[o:o + len(new)]), (old, new), hex(at))
                ok |= set(range(o, o + len(new)))
            if patches is PLIST:
                ok |= {0x7FC0C, 0x7FC0D, 0x7FD00, 0x7FD01}               # the version, as in version 1
            self.assertEqual([hex(i) for i in range(len(korg)) if korg[i] != ours[i] and i not in ok], [])

    def test_version_1_has_none_of_it(self):
        mine = {at for at, _, _ in PLIST + VLIST}
        for at in (0x0802A7C8, 0x0802A996, 0x0802AAE4, 0x08023DEA, HOOK):
            self.assertIn(at, mine)
            self.assertNotIn(at, {a for a, _, _ in T.PLIST + T.VLIST})

    @unittest.skipIf(T.build_mod.TESTED['plus'] is None, 'this version has not been tested on a Module')
    def test_is_the_tested_file(self):
        self.assertEqual(hashlib.sha256(T.build_mod.build(T.STOCK, kind='plus')[0]).hexdigest(), T.build_mod.TESTED['plus'])

    @unittest.skipIf(T.build_mod.TESTED['plus-meter'] is None, 'this version was not on a Module with the meters')
    def test_with_the_meters_it_is_2_27(self):
        """2.27 passed on a Module on 2026-12-30. The release is the same source without the load meters."""
        self.assertEqual(hashlib.sha256(T.build_mod.build(T.STOCK, kind='plus-meter')[0]).hexdigest(), T.build_mod.TESTED['plus-meter'])
        self.assertNotIn('plus', T.build_mod.METERS)

    def test_versions(self):
        s = xdfw.check(VSB)
        self.assertEqual((s['version'], s['voice version'], s['panel version']), ('4.16', '1.22', '1.02'))


class Vpm(Chip):
    def __init__(self, image, preset=CREEP):
        super().__init__(image, before=(0x08009358, 0x08009774, 0x0800B8BC))     # Korg's constructors set the engine up
        self.cmd(0x50, [1, 0, 0])
        self.preset(preset)

    def preset(self, n):
        self.cmd(0x52, [1, n])

    def neutral(self):
        """The six menu settings in the middle. At 0, their power-on value here, the attack is always the shortest."""
        for i in range(6):
            self.param(0x10 + i, 100)

    def param(self, i, v):
        self.cmd(0x4A, [i, *b7(v, 2)])

    def blocks(self, n):
        """n times the audio interrupt: the engine's own output"""
        out = []
        for _ in range(n):
            self.tick(2)
            self.call(0x08001364)
            out += struct.unpack('<16i', self.read(OUT, 64))
        return out

    def play(self, blocks=30):
        self.note()
        self.loop()
        return self.blocks(blocks)

    def envelope(self):
        return self.read(ENGINE + 0x1F4, 0x44)

    def first_attack(self):
        """Starts a note. (what the program asks for, what the note uses): factor and step, once the engine
        has taken its settings in and before the first sample"""
        got = []

        def look(*_):
            w = [self.read(ENGINE + o, 4) for o in (0x1F4, 0x200, 0x21C, 0x218)]
            got.append((w[:2], w[2:]))
        h = self.u.hook_add(UC_HOOK_CODE, look, begin=HOOK + 8, end=HOOK + 8)
        self.u.ctl_flush_tb()
        sound = self.play(1)
        self.u.hook_del(h)
        self.u.ctl_flush_tb()
        assert len(got) == 1 and any(sound)
        return got[0]


class FirstNote(unittest.TestCase):
    def test_power_on(self):
        for image, right in ((STOCK, False), (BASIC, False), (PLUS, True)):
            for preset in range(16):
                c = Vpm(image, preset)
                asked, used = c.first_attack()
                self.assertEqual(asked == used, right, preset)

    def test_sounds_like_the_second(self):
        """The first note's envelope rises as the second one's. In stock it doesn't."""
        def levels(c):
            c.note()
            c.loop()
            r = []
            for _ in range(20):
                c.blocks(1)
                r.append(c.read(ENGINE + 0x220, 4))
            c.off()
            c.loop()
            return r
        for image, same in ((STOCK, False), (PLUS, True)):
            c = Vpm(image)
            self.assertEqual(levels(c) == levels(c), same)

    def test_only_the_attack_is_different(self):
        """The first note is stock's note with the right attack in place before it, sample by sample. For every
        preset, as it is and with the third menu setting up, which makes nearly all of them use this envelope."""
        for setting, faulty in ((None, 7), (1023, 15)):
            wrong = 0
            for preset in range(16):
                probe, ref, new, old = chips = [Vpm(i, preset) for i in (STOCK, STOCK, PLUS, STOCK)]
                for c in chips:
                    if setting is not None:
                        c.param(0x12, setting)
                for o, w in zip((0x1F4, 0x200), probe.first_attack()[0]):
                    ref.write(ENGINE + o, w)
                want = ref.play(40)
                self.assertTrue(new.play(40) == want, (setting, preset))
                wrong += old.play(40) != want
            self.assertEqual(wrong, faulty)                     # stock's fault is there to be seen

    def test_new_attack_between_notes(self):
        """A change of the attack, or of the sound, counts for the next note already."""
        for image, right in ((STOCK, False), (PLUS, True)):
            c = Vpm(image)
            c.neutral()
            c.play()
            c.off()
            c.loop()
            c.param(ATTACK, 700)
            asked, used = c.first_attack()
            self.assertEqual(asked == used, right)
            c.off()
            c.loop()
            c.preset(DECAY1)
            asked, used = c.first_attack()
            self.assertEqual(asked == used, right)

    def test_notes_under_way_stay_as_in_stock(self):
        """Changes while a note rises or falls: the same sound, sample by sample"""
        for seed in range(6):
            rng = random.Random(seed)
            a, b = Vpm(STOCK, seed * 3), Vpm(PLUS, seed * 3)
            for c in (a, b):
                c.neutral()
                c.play(2)                                       # takes the settings in
                c.off()
                c.loop()
            b.write(0x20000000, a.read(0x20000000, 0xDC00))      # the first note is meant to differ, so from here on
            self.assertTrue(a.play(1) == b.play(1))
            for _ in range(60):
                i, v = rng.choice((ATTACK, 0x5C, 0x60, 0x40 + rng.randrange(0x10, 0x18))), rng.randrange(1024)
                do = rng.choice(('param', 'param', 'preset', 'play', 'wait'))
                n = rng.randrange(1, 6)
                r = []
                for c in (a, b):
                    if do == 'param':
                        c.param(i, v)
                    elif do == 'preset':
                        c.param(0, v)
                    elif do == 'play':
                        c.off()
                        c.loop()
                        c.note(20000 + 20 * v)
                        c.loop()
                    r.append((c.blocks(n), c.envelope()))
                self.assertTrue(r[0] == r[1], (seed, do))

    def test_rising_note_keeps_its_attack(self):
        """A slow attack, changed on the way up: the note under way goes on as in stock, the next one gets the change."""
        first = Vpm(STOCK)
        first.neutral()
        first.param(ATTACK, 700)
        first.play(2)
        first.off()
        first.loop()
        rise = {}
        for image in (STOCK, PLUS):
            c = Vpm(image)
            c.write(0x20000000, first.read(0x20000000, 0xDC00))
            r = []
            for v in (700, 100, 900):
                c.note()
                c.loop()
                c.blocks(4)
                self.assertEqual(c.read(ENGINE + 0x234, 1), b'\1')      # still rising
                c.param(ATTACK, v)
                r.append((c.blocks(6), c.envelope()))
                c.off()
                c.loop()
            rise[image] = r
        self.assertTrue(rise[STOCK] == rise[PLUS])

    def test_registers_and_flags(self):
        """Behind the changed place, only r1 and r2 may differ from stock, and only if the note gets the attack."""
        core = [getattr(A, 'UC_ARM_REG_' + n) for n in 'R0 R3 R4 R5 R6 R7 R8 R9 R10 R11 R12 SP LR XPSR FPSCR'.split()]
        core += [getattr(A, 'UC_ARM_REG_S%d' % i) for i in range(32)]
        got = []
        for image in (STOCK, PLUS):
            c, seen = Vpm(image), []
            c.u.hook_add(UC_HOOK_CODE, lambda u, *_: seen.append([u.reg_read(r) for r in core]), begin=HOOK + 4, end=HOOK + 4)
            c.play(1)
            got.append(seen)
        self.assertEqual(len(got[0]), 1)
        self.assertTrue(got[0] == got[1])



TICK, IN_FLASH = 0x080007E4, 0x08000000
RAM_FROM, RAM_TO, ENGINE_RAM, RAM_END = 0x2000DE00, 0x2000EAD8, 0x2000EAE4, 0x2000EECC


class Ram(unittest.TestCase):
    """The control interrupt runs from a copy in RAM. All other tests of the voice chip run that copy as well."""

    def test_what_is_there(self):
        """The same bytes as in the flash, except for the vector and the four jumps to our hooks"""
        c = Chip(PLUS)
        self.assertEqual(c.interrupt, TICK - 0x080007E0 + 0xDFA0)
        for at, to, n in ((0x08000000, 0x2000DE00, 0x194), (0x080007E0, 0x2000DFA0, 0x45C), (0x080012F8, 0x2000EAB8, 0x20)):
            a, b = c.read(at, n), c.read(to, n)
            other = {at + (i & ~3 if at < 0x080007E0 else i) for i in range(n) if a[i] != b[i]}
            jumps = {0x08000880, 0x08000C04, 0x08000AC2, 0x08000B12}
            if at == 0x08000000:
                self.assertEqual(other, {0x080000A4})
            else:
                self.assertTrue(all(any(j <= x < j + 4 for j in jumps) for x in other))
                self.assertEqual({j for j in jumps for x in other if j <= x < j + 4}, jumps if at == 0x080007E0 else set())
        self.assertEqual(c.read(RAM_END, 0xF00), bytes(0xF00))              # room for the stack: 4.3 KB
        self.assertEqual(c.read(0x2000DCD8, RAM_FROM - 0x2000DCD8), bytes(RAM_FROM - 0x2000DCD8))

    def test_only_from_the_ram(self):
        """No instruction of the interrupt comes from the flash anymore, whatever the LFOs do"""
        rng, seen = random.Random(5), set()
        for lfo1 in range(4):
            for lfo2 in (0, 1, 2, 16, 48):
                c = Chip(PLUS)
                self.settings(rng, c, lfo1, lfo2)
                for _ in range(6):
                    seen |= set(c.count(c.interrupt))
        self.assertTrue(all(0xDFA0 <= x < RAM_TO - 0x20000000 for x in seen), [hex(x) for x in seen if x > 0xFFFF][:5])
        self.assertGreater(len(seen), 350)

    @staticmethod
    def settings(rng, c, lfo1, lfo2):
        for d in ((0x38, b7(rng.randrange(1 << 27), 4)), (0x0D, [2, rng.choice((32, 64, 0))]), (0x3A, [lfo1]),
                  (0x39, b7(rng.randrange(1 << 20), 3) + b7(0x1000 + rng.randrange(4000), 2) + b7(0x1000 + rng.randrange(4000), 2)),
                  (0x4D, [rng.randrange(64)]), (0x06, [0, *b7(rng.randrange(1 << 27), 4)]), (0x08, [0, lfo2 | rng.choice((0, 4))]),
                  (0x07, [0, *random_target(rng)]), (0x09, [0, rng.randrange(64)])):
            c.cmd(*d)
        c.note(rng.randint(3000, 38000))

    def test_flash_is_korgs(self):
        """The hooks are only in the copy. The routine in the flash never runs."""
        a, b = 0x7E4, 0xC3C
        self.assertEqual(PLUS[a:b], STOCK[a:b])

    def test_same_as_version_1(self):
        """Version 1's runs from the flash. With LFO3 off and no new wave: all of Korg's RAM, every output and the
        registers, after every interrupt"""
        rng, own = random.Random(11), {0x8910 - 0x64}           # LFO3's flag, in a gap of Korg's records
        for k in range(24):
            state = rng.getstate()
            a, b = Chip(BASIC), Chip(PLUS)
            self.assertEqual(a.interrupt, TICK)
            for c in (a, b):
                rng.setstate(state)
                c.cmd(0x50, [k & 1, 0, 0])
                self.settings(rng, c, k % 3, k // 3 % 3)
            for step in range(120):
                if step == 90:
                    a.off(), b.off()
                a.tick(), b.tick()
                if step % 5 == 0:
                    a.loop(), b.loop()
                self.assertEqual(a.out(), b.out())
            x, y = a.everything(), b.everything()
            self.assertEqual(x[1], y[1])
            self.assertEqual([hex(i) for i in range(len(x[0])) if x[0][i] != y[0][i] and i not in own], [])

    def test_start(self):
        """The sound's interrupt runs already. The table of vectors is never looked for where it isn't."""
        c, seen = Chip(PLUS, in_ram=False), []
        for at in (0xE000ED08, 0x40013800, 0x40023844):
            c.u.hook_add(UC_HOOK_MEM_WRITE, lambda uc, t, a, n, v, _: seen.append((a, v & 0xFFFFFFFF)), begin=at, end=at + 3)
        c.start_ram()
        self.assertEqual(seen, [(0xE000ED08, 0x08000000), (0x40023844, 0x4000), (0x40013800, 3), (0xE000ED08, 0xDE00)])
        self.assertEqual(0xDE00 % 512, 0)                               # 101 vectors: ARM asks for a multiple of 512

    def test_note_without_an_engine(self):
        """Korg's code then takes the engine's function from address 0x14, which was the flash and is the RAM now"""
        for osc in (bytes(0x40), b'UOSC' + bytes(range(1, 61))):
            c = Chip(PLUS)
            c.write(0x20008A30, bytes(4))
            c.write(0x20000000, osc if osc[0] == 0 else bytes(0x40))
            c.call(0x080014D0)
            self.assertEqual(c.word(0x20008A24), 0)                     # none: Korg's audio routine makes silence
            c.write(0x20008A74, b'\x55' * 0x40)
            c.call(0x08001364)
            self.assertEqual(c.read(0x20008A74, 0x40), bytes(0x40))


def random_target(rng):
    k = rng.randrange(3)
    v = rng.randrange(1, 4000)
    return b7(v * 200 if k == 0 else 0, 3) + b7(0x1000 + (v if k == 1 else 0), 2) + b7(0x1000 + (v if k == 2 else 0), 2)


class EngineInRam(unittest.TestCase):
    """The second half of the VPM engine's loop and its wave functions run from a copy in RAM"""
    PIECES = ((0x08006A34, 0x08006BD4, 0), (0x08006C2C, 0x08006C52, 0), (0x08006DF0, 0x08006E14, 0), (0x080055BE, 0x0800568C, 0x08006C56 - 0x080055BE))

    @staticmethod
    def to_ram(at, more=0):
        return at + more - 0x08006A34 + ENGINE_RAM

    @staticmethod
    def as_before(c):
        """The same chip with the engine in the flash, as in 2.25"""
        c.write(0x08006A34, STOCK[0x6A34:0x6A38])
        for at, f in ((0x174, 0x080055BF), (0x190, 0x0800561F), (0x1AC, 0x0800561F), (0x1EC, 0x080055BF)):
            c.write(ENGINE + at, struct.pack('<I', f))
        c.u.ctl_flush_tb()
        return c

    def test_what_is_there(self):
        c = Vpm(PLUS)
        self.assertEqual(c.read(RAM_END - 4, 4), struct.pack('<I', 0x0800673B))
        for a, b, more in self.PIECES:
            got, want = c.read(self.to_ram(a, more), b - a), STOCK[a & 0x1FFFF:b & 0x1FFFF]
            other = {a + i & ~1 for i in range(b - a) if got[i] != want[i]}
            self.assertLessEqual(other, {0x08006BBE, 0x08006BC0} if a == 0x08006A34 else set())
        for at, f in ((0x174, 0x080055BE), (0x190, 0x0800561E), (0x1AC, 0x0800561E), (0x1EC, 0x080055BE)):
            self.assertEqual(struct.unpack('<I', Vpm(STOCK).read(ENGINE + at, 4))[0], f | 1)        # Korg's pointers
            self.assertEqual(c.word(ENGINE + at), self.to_ram(f, 0x08006C56 - 0x080055BE) - 0x20000000 | 1)

    def test_same_sound(self):
        """Every preset, with any settings, pitch, shape and note: sample by sample, and all that the engine keeps"""
        rng, used, sounds = random.Random(3), set(), set()
        for k in range(48):
            a, b = self.as_before(Vpm(PLUS, k % 16)), Vpm(PLUS, k % 16)
            for c in (a, b):
                c.neutral()
            a.note(), b.note(), a.loop(), b.loop()
            for step in range(12):
                do = [('param', rng.choice((0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17)), rng.choice((0, 1023, rng.randrange(1024))))
                      for _ in range(3)]
                lfo = b7(rng.randrange(1 << 20), 3) + b7(0x1000, 2) + b7(rng.choice((0, 0x1000, 0x1FFF)), 2)
                out = []
                for c in (a, b):
                    for _, i, v in do:
                        c.param(i, v)
                    c.cmd(0x4D, [36])                               # LFO1 on the engine's pitch and shape
                    c.cmd(0x3A, [step & 3])
                    c.cmd(0x39, lfo)
                    if step == 5:
                        c.off(), c.loop(), c.note(3000 + 700 * k), c.loop()
                    if step == 10:
                        c.off(), c.loop()
                    if c is b and step % 4 == 1:
                        c.tick()
                        used |= set(c.count(0x08001364))
                    elif step % 4 == 1:
                        c.tick()
                        c.call(0x08001364)
                    out.append(c.blocks(4))
                self.assertTrue(out[0] == out[1], (k, step))
                sounds.add(hash(tuple(out[0])))
            x, y = [bytearray(c.read(ENGINE, 0x250)) for c in (a, b)]
            for at in (0x174, 0x190, 0x1AC, 0x1EC):
                x[at:at + 4] = y[at:at + 4] = bytes(4)
            self.assertEqual(x, y)
        self.assertGreater(len(sounds), 400)
        # it did run there, all of it but the end for a silent engine, and nowhere it shouldn't
        ram = {x for x in used if x < 0x10000}
        ok = set()
        for a, b, more in self.PIECES:
            ok |= set(range(self.to_ram(a, more) - 0x20000000, self.to_ram(b, more) - 0x20000000))
        ok |= {RAM_END - 8 - 0x20000000} | set(range(0xDFA0, 0xEAD8))
        self.assertLessEqual(ram, ok)
        self.assertGreater(len([x for x in ram if x >= 0xEAE4]), 170)
        self.assertFalse({x for x in used if 0x08006A38 <= x < 0x08006BC2 or 0x080055BE <= x < 0x0800568C})


class Meter(unittest.TestCase):
    """The test build's load meter"""

    def test_display(self):
        x = Unit()
        x.look()

        def answers(load, late):
            for k in range(4):
                x.receive_now(M.answer(k, load[k], late))
        answers((1500,) * 4, 0)                                         # the first ones are about the start-up
        x.look()
        self.assertEqual(x.look()[0], 'VCE --')
        answers((410, 777, 500, 640), 0)
        self.assertEqual(x.look(), ('VCE 78%', 'LATE 0'))
        answers((410,) * 4, 2)
        self.assertEqual(x.look(), ('VCE 41%', 'LATE 8'))
        self.assertEqual(x.look(M.KNOB_LEFT)[0][:4], 'CPU ')

    def test_no_answer(self):
        """A voice without time can't tell how many blocks were late, so the display doesn't say 0"""
        for late, shown in ((0, 'LATE --'), (3, 'LATE 3')):
            x = Unit()
            x.write(x.voices, struct.pack('<2H', 100, 990)), x.write(x.voices + 6, [7, 8, 15, 1])
            x.write(x.voices + 12, struct.pack('<I', late))
            self.assertEqual(x.look(), ('VCE FULL', shown))


class Unit(M.Main):
    meter, voices = 0x20015990, 0x200159B8

    def __init__(self):
        super().__init__(xdfw.split(T.build_mod.build(T.STOCK, kind='plus-meter')[0])[1][:xdfw.MAIN])


if __name__ == '__main__':
    unittest.main()
