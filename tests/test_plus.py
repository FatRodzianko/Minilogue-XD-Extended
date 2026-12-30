"""Version 2: version 1 plus fixes of Korg's own code. So far: the first note of the VPM engine."""
import os
import random
import struct
import sys
import hashlib
import unittest

from unicorn import UC_HOOK_CODE, arm_const as A

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mod as T  # noqa: E402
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
                ok |= {0x7FC0D, 0x7FD00, 0x7FD01}               # the version, as in version 1
            self.assertEqual([hex(i) for i in range(len(korg)) if korg[i] != ours[i] and i not in ok], [])

    def test_version_1_has_none_of_it(self):
        mine = {at for at, _, _ in PLIST + VLIST}
        for at in (0x0802A7C8, 0x0802A996, 0x0802AAE4, 0x08023DEA, 0x08000AC2, HOOK):
            self.assertIn(at, mine)
            self.assertNotIn(at, {a for a, _, _ in T.PLIST + T.VLIST})

    @unittest.skipIf(T.build_mod.TESTED['plus'] is None, 'this version has not been tested on a Module')
    def test_is_the_tested_file(self):
        self.assertEqual(hashlib.sha256(T.build_mod.build(T.STOCK, kind='plus')[0]).hexdigest(), T.build_mod.TESTED['plus'])

    def test_versions(self):
        s = xdfw.check(VSB)
        self.assertEqual((s['version'], s['voice version'], s['panel version']), ('2.24', '1.10', '1.02'))


class Vpm(Chip):
    def __init__(self, image, preset=CREEP):
        super().__init__(image)
        for f in (0x08009358, 0x08009774, 0x0800B8BC):              # Korg's constructors set the engine up
            self.call(f)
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
            b.write(0x20000000, a.read(0x20000000, 0xFF00))      # the first note is meant to differ, so from here on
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
            c.write(0x20000000, first.read(0x20000000, 0xFF00))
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


if __name__ == '__main__':
    unittest.main()
