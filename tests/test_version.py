"""The version number: what changing it changes, and what the unit then shows."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mod as T  # noqa: E402
import xdfw  # noqa: E402
from xd import Xd  # noqa: E402

STOCK = T.STOCK


class VersionFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new = xdfw.with_version(STOCK, 2, 11)

    def test_only_version_and_sum_differ(self):
        diff = [i for i in range(len(STOCK)) if self.new[i] != STOCK[i]]
        self.assertEqual(len(self.new), len(STOCK))
        self.assertEqual(diff, [0x2B, 0x100 + 0x7FC0D, 0x100 + 0x7FD01])
        self.assertEqual((STOCK[0x2B], self.new[0x2B]), (10, 11))
        self.assertEqual(xdfw.with_version(self.new, 2, 10), STOCK)     # and it undoes exactly

    def test_bootloader_identical(self):
        for vsb in (self.new, T.VSB):
            self.assertEqual(vsb[0x100:0x100 + xdfw.BOOT_END], STOCK[0x100:0x100 + xdfw.BOOT_END])

    def test_version_screen(self):
        """Korg's own version screen (0x0804B3A4) shows the version of each file."""
        for vsb, want in ((STOCK, b'2.10'), (self.new, b'2.11'), (T.VSB, b'3.00'), (T.build_mod.build(T.STOCK, kind='plus')[0], b'4.16')):
            x, text = Xd(xdfw.split(vsb)[1][:xdfw.MAIN]), []

            def draw(e):
                sp = e.u.reg_read(__import__('unicorn').arm_const.UC_ARM_REG_SP)
                text.append(e.read(e.u32(sp + 12), 20).split(b'\0')[0])
            x.stub(0x08025D88, draw)
            x.call(0x0804B3A4, 0)
            self.assertEqual(text[:3], [b'minilogue xd', b'SYSTEM', want])


if __name__ == '__main__':
    unittest.main()
