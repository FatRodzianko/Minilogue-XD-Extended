"""What LFO2 costs in the timer interrupt, and the load meter of the test build."""
import hashlib
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_lfo2 import Two as Unit  # noqa: E402
import test_mod as T  # noqa: E402
import xdfw  # noqa: E402

CYCLES, STATE, FLAGS, METER = 0xE0001004, 0x20000160, 0x2000017C, 0x20015940


def main_part(vsb):
    return xdfw.split(vsb)[1][:xdfw.MAIN]


class Two(Unit):
    def lfo_set(self, number, v):
        """A menu entry changes"""
        self.call(0x08046A2C, number, v)


class Cost(unittest.TestCase):
    """This interrupt comes 31,250 times a second, in the middle of the effects."""

    def test_instructions(self):
        x, n = Two(), []
        x.u.hook_add(4, lambda *_: n.append(1)), x.u.ctl_flush_tb()

        def cost(ticks=1500):
            r = []
            for _ in range(ticks):
                n.clear()
                x.at(0x0802B0FC, 0x0802B100, r5=0x2000BF14)
                r.append(len(n))
                x.signals.clear()
            return sum(r) / ticks, max(r)
        off = cost()
        x.lfo_set(0xE7, 900)
        on = cost()
        x.lfo_set(0xE6, 1022)
        fast = cost(4000)
        print('timer interrupt, LFO part: unused %.1f, used %.1f, fastest %.1f (longest %d) instructions; stock 80'
              % (off[0], on[0], fast[0], fast[1]), file=sys.stderr)
        self.assertLess(off[0], 87)
        self.assertLess(on[0], 95)
        self.assertLess(fast[0], 97)


class Meter(unittest.TestCase):
    """The 2.18 test build, which has the load meters"""

    @classmethod
    def setUpClass(cls):
        cls.vsb = T.build_mod.build(T.STOCK, kind='meter')[0]
        cls.main = main_part(cls.vsb)

    @unittest.skipIf(T.build_mod.TESTED['meter'] is None, 'this version has not been tested on a Module')
    def test_is_the_file_that_was_flashed(self):
        self.assertEqual(hashlib.sha256(self.vsb).hexdigest(), T.build_mod.TESTED['meter'])

    def test_not_in_the_final_version(self):
        """Korg's audio routines and SHIFT + EG INT are stock's."""
        a, b = 0x080120A8 - 0x08000000, 0x080129CC - 0x08000000
        self.assertEqual(T.MAIN[a:b], T.STOCK_MAIN[a:b])
        self.assertNotEqual(self.main[a:b], T.STOCK_MAIN[a:b])
        self.assertNotIn(b'LATE ', T.MAIN)
        self.assertIn(b'LATE ', self.main)

    def setUp(self):
        self.x = x = Two(self.main)
        x.watch()
        x.write(STATE, [2])
        self.now = 0xFFFF0000                                   # the counter wraps during the test
        x.write(FLAGS, [0x4C])

    def arrive(self, bit, at):
        x = self.x
        x.write(CYCLES, struct.pack('<I', (self.now + at) & 0xFFFFFFFF))
        x.call({1: 0x08012918, 2: 0x08012978}[bit], 0x20012340 + bit)

    def done(self, at):
        x = self.x
        x.write(CYCLES, struct.pack('<I', (self.now + at) & 0xFFFFFFFF))
        x.at(0x0801259A, 0x0801228E, r8=STATE)

    def look(self):
        self.x.popups.clear()
        self.x.knob('EG INT', T.raw(100), 1)
        return self.x.popups[-1][1:3]

    def test_blocks(self):
        x, B = self.x, 240000
        for k in range(20):                                     # finished in time: 50 %, once 99 %
            self.arrive(1, k * B), self.arrive(2, k * B + 900)
            self.assertEqual(x.read(FLAGS, 1)[0], 0x4F)
            self.done(k * B + (int(B * .985) if k == 7 else B // 2))
            self.assertEqual(x.read(FLAGS, 1)[0], 0x4C)
        self.assertEqual(self.look(), ('CPU 99%', 'LATE 0'))
        self.assertEqual(self.look(), ('CPU 99%', 'LATE 0'))   # the knob is still turning
        x.write(METER + 20, struct.pack('<I', x.u32(METER + 20) + 2000))
        self.arrive(1, 0), self.arrive(2, 900)
        self.arrive(1, B)                                       # the next block is here already
        self.arrive(2, B + 900)
        self.done(int(B * 1.2))
        self.assertEqual(self.look(), ('CPU 120%', 'LATE 1'))
        self.assertEqual(x.u32(METER + 16), 0)
        x.write(METER + 12, struct.pack('<3I', 9 * B, 5000, x.u32(METER + 20) + 2000))
        self.assertEqual(self.look(), ('CPU 199%', 'LATE 99'))

    def test_korgs_part_is_unchanged(self):
        """What Korg's three routines leave behind, with and without the meter."""
        def left(x):
            got = []
            x.write(STATE, [2]), x.write(FLAGS, [0x4C]), x.write(0x20003E20 + 0x1C, struct.pack('<I', 0x20001538))
            x.write(0x20013E08 + 12, struct.pack('<I', 0x20003000))
            for a, r0 in ((0x08012918, 0x20012340), (0x08012978, 0x20012740)):
                x.signals.clear()
                x.call(a, r0)
                got.append((x.read(STATE, 0x20), list(x.signals)))
            x.at(0x0801259A, 0x0801228E, r8=STATE)
            return got + [x.read(STATE, 0x20)]
        self.assertEqual(left(Two(self.main)), left(Two(T.STOCK_MAIN)))

    def test_not_running(self):
        """Blocks that Korg skips while the effects are muted aren't late."""
        self.x.write(STATE, [0])
        for k in range(5):
            self.arrive(1, k * 240000), self.arrive(2, k * 240000 + 900)
        self.assertEqual(self.x.read(METER, 20)[4:], bytes(16))


if __name__ == '__main__':
    unittest.main()
