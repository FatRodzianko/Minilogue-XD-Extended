"""Runs the modulation EG in Korg's unmodified voice-chip code, fed with the main chip's packets."""
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn import arm_const as A

STOP = 0x30000000


class Voice:
    def __init__(self, image):
        lit = lambda pc, off: struct.unpack_from('<I', image, ((pc + 4) & ~3) + off - 0x08000000)[0]
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(0x08000000, 0x20000)
        u.mem_write(0x08000000, bytes(image))
        for a, n in ((0x20000000, 0x20000), (0x40000000, 0x80000), (0x42000000, 0x1000000),
                     (0xE0000000, 0x100000), (STOP, 0x1000)):
            u.mem_map(a, n)
        base, lfo, self.eg = lit(0x8000836, 0xAD4), lit(0x8001134, 0x21C), lit(0x8000FF2, 0x364)
        for i in range(2):                               # oscillators and outputs: scratch RAM
            for o in (4, 0x18, 0x20, 0x2C, 0x34, 0x48):
                u.mem_write(base + i * 0x60 + o, struct.pack('<I', 0x2000E000))
        u.mem_write(lfo + 0x2C, struct.pack('<I', 0x2000E100))
        u.mem_write(lit(0x80007F0, 0xB08), b'\1')

    def call(self, f, *a):
        u = self.u
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1), a):
            u.reg_write(r, v)
        u.reg_write(A.UC_ARM_REG_SP, 0x2000FF00)
        u.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        u.emu_start(f | 1, STOP, count=200000)

    def feed(self, packets):
        for _, d in packets:
            if 0x34 <= d[1] <= 0x37:
                self.u.mem_write(0x2000F000, bytes(d))
                self.call(0x0800249C, d[1], 0x2000F000)

    def note(self, gate, total, every=500):
        """EG level (0-1) every so many ticks, the key let go at tick `gate`."""
        u, eg = self.u, self.eg
        u.mem_write(eg + 0x34, bytes(u.mem_read(eg + 0x54, 4)))    # sustain has settled
        u.mem_write(eg + 1, b'\0')
        u.mem_write(eg + 0x40, bytes(4) + b'\xFF' * 4)
        u.mem_write(eg + 0x4C, b'\xFF' * 4)
        out = []
        for t in range(total):
            if t == gate:
                self.call(0x08001026)
            self.call(0x080007E4)
            if t % every == every - 1:
                out.append(struct.unpack('<I', u.mem_read(eg + 0x68, 4))[0] / 2 ** 32)
        return out
