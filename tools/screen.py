"""Draws the Module's screen with Korg's own code, for tests and pictures. Nothing here changes firmware.

The main chip sends drawing commands to the panel chip, which holds the fonts and the
picture. Panel runs the panel chip's code: feed it those commands, then read the picture.
"""
import os
import struct
import sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn import arm_const as A

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tests')]
from xd import Xd  # noqa: E402

STOP = 0x30000000
DISPLAY, INFO = 0x20000F34, 0x20001770


class Panel:
    def __init__(self, image):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(0x08000000, 0x10000)
        u.mem_write(0x08000000, bytes(image))
        u.mem_map(0x20000000, 0x4000)
        u.mem_write(0x20000000, bytes(image[0xC414:0xC414 + 0x2C]))
        for base, size in ((0x40000000, 0x30000), (0x48000000, 0x2000), (0xE0000000, 0x100000),
                           (STOP, 0x1000)):
            u.mem_map(base, size)
        self.pages = {}
        for a in (0x0800281C, 0x080026B4, 0x080029C0, 0x080029FA, 0x08002FF8):
            self.stub(a, 0)
        for a in (0x08002604, 0x08002800):               # the display's DMA is always ready
            self.stub(a, 1)
        self.stub(0x08002A02, self._page)                # a finished 128 x 8 strip
        self.stub(0x080028F8, 0)
        self.stub(0x08000558, 0)
        for a in range(0x0800C404, 0x0800C414, 4):
            f = struct.unpack('<I', self.read(a, 4))[0]
            if 0x08000000 < f < 0x0800C444:
                self.call(f & ~1)
        self.call(0x08002992, DISPLAY)
        self.call(0x08003240)

    def _page(self):
        d = self.read(DISPLAY, 0x100)
        self.pages[self.read(DISPLAY + 0x100, 1)[0]] = d[::2]
        self.u.mem_write(DISPLAY + 0x106, b'\0')
        return 0

    def stub(self, addr, r):
        def hook(uc, *_):
            v = r() if callable(r) else r
            uc.reg_write(A.UC_ARM_REG_R0, v)
            uc.reg_write(A.UC_ARM_REG_PC, uc.reg_read(A.UC_ARM_REG_LR))
        self.u.hook_add(UC_HOOK_CODE, hook, begin=addr, end=addr)

    def read(self, a, n):
        return bytes(self.u.mem_read(a, n))

    def call(self, addr, *args):
        u = self.u
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        u.reg_write(A.UC_ARM_REG_SP, 0x20003F00)
        u.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        try:
            u.emu_start(addr | 1, STOP, count=3_000_000)
        except UcError as e:
            raise RuntimeError('panel: %s at %08x' % (e, u.reg_read(A.UC_ARM_REG_PC)))
        assert u.reg_read(A.UC_ARM_REG_PC) & ~1 == STOP, 'panel code did not return'

    def feed(self, packets):
        for p in packets:
            for b in p:
                self.call(0x08001F3C, b)

    def picture(self):
        """64 rows of 128 pixels, 1 = lit."""
        self.u.mem_write(DISPLAY + 0x109, b'\0')
        self.call(0x08002F4C)                            # every strip needs drawing
        self.pages = {}
        for _ in range(8):
            self.call(0x08002A0C, DISPLAY)
        assert sorted(self.pages) == list(range(8)), sorted(self.pages)
        return [[self.pages[y >> 3][x] >> (y & 7) & 1 for x in range(128)] for y in range(64)]


class Screen(Xd):
    """The main chip, with its drawing commands collected."""

    def __init__(self, image):
        self.draw = []
        super().__init__(image)
        self.stub(0x08024ADC, self._queue)
        self.scratch = 0xC0720000

    def _queue(self, e):
        _, p, n, _ = self.args()
        self.draw.append(self.read(p, n & 0xFF))
        return 1

    def text(self, s):
        a = self.scratch
        self.write(a, s.encode('latin1') + b'\0')
        self.scratch += 64
        return a

    def take(self):
        d, self.draw = self.draw, []
        return d
