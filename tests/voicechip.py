"""A whole voice chip for the LFO tests: packets arrive byte by byte through Korg's receiver and
main loop, and the control interrupt is run tick by tick. Tuning tables hold made-up values."""
import ctypes
import struct

from unicorn import Uc, UC_PROT_ALL, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn import arm_const as A

STOP, STACK = 0x30000000, 0x20010000
VCO, CTL, LFO1, LFOS, SETTINGS = 0x20008850, 0x20008910, 0x20008970, 0x2000DC00, 0x20009E40
WAVE_POINTERS = 0xBE24, 0xBE40, 0xBE5C, 0xBE9C
REGS = [(0x40000000, 0x1000), (0x40010000, 0x5000)]


# LFO2's settings for the main loop are at LFOS, what the control interrupt needs in gaps of Korg's records
AMOUNT, PHASE, RATE, OUT, KIND = CTL - 4, CTL + 4, CTL + 8, CTL + 12, LFO1 + 6
GAPS = [(AMOUNT, 4), (PHASE, 12), (KIND, 2), (VCO + 0x12, 2), (VCO + 0x72, 2)]


def b7(v, n):
    return bytes(v >> 7 * i & 0x7F for i in range(n))


def rate(v):
    return b7(v, 4)


def amounts(pitch=0, cutoff=0, shape=0):
    """Signed: pitch +-2^20, cutoff and shape +-4095, the ranges the main chip can send."""
    return b7(pitch & 0x1FFFFF, 3) + b7(cutoff + 0x1000, 2) + b7(shape + 0x1000, 2)


class Chip:
    def __init__(self, image, in_ram=True, before=()):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(0x08000000, 0x20000)
        u.mem_write(0x08000000, bytes(image))
        u.mem_map(0, 0x20000)                            # address 0 mirrors the flash
        u.mem_write(0, bytes(image))
        self.ram = ctypes.create_string_buffer(0x11000)
        self.ram_at = ctypes.addressof(self.ram) + 0xFFF & ~0xFFF
        u.mem_map_ptr(0x20000000, 0x10000, UC_PROT_ALL, self.ram_at)
        for a, n in ((0x1FFF0000, 0x10000), (0x40000000, 0x80000), (0x42000000, 0x1000000),
                     (0xE0000000, 0x100000), (STOP, 0x1000)):
            u.mem_map(a, n)
        u.reg_write(A.UC_ARM_REG_C1_C0_2, 0xF << 20)
        u.reg_write(A.UC_ARM_REG_FPEXC, 1 << 30)
        self.call(0x08000C3A)                            # Korg's start-up of the control interrupt
        self.call(0x080032B8)                            # and of the settings
        for v in range(2):                               # tuning: a curve per VCO
            t = b''.join(struct.pack('<3H', 3 + i // 8 + v, 60000 - 700 * i - 9 * v, 700) for i in range(78))
            self.write(0x2000D6CC + 0x1D4 * v, t)
            self.call(0x08000F1A, v, 2000 + 50 * v, 41 - v)          # shape: start and slope
            self.call(0x08000F30, v, 900 + v, 15000 + v)             # and the values at both ends
        self.write(0x2000D244, b''.join(struct.pack('<I', 65000 - 200 * i - i * i // 12) for i in range(258)))
        self.write(0x2000AA78, b'\3')                    # tuned, so notes are accepted
        self.write(0x20008B94, b'\1\0')                  # this is voice 1
        self.call(0x08001160, 1, 1, 0)                   # default LFO targets
        self.call(0x08001170, 1, 1, 0)
        for f in before:                                 # what runs before Korg's start-up, such as constructors
            self.call(f)
        if in_ram and bytes(image[0x58F6:0x58FA]) != bytes.fromhex('fbf7fbff'):
            self.start_ram()
        else:
            self.call(0x080018F0)                        # the timers, which start_ram starts as well

    def start_ram(self):
        """The mod's start-up of the control interrupt in RAM, and from then on the RAM at address 0, as the chip
        does it. All the tests of the interrupt then run the copy that also runs on the unit."""
        d = self.read(0x080058F6, 4)
        a, b = struct.unpack('<HH', d)
        s, j1, j2 = a >> 10 & 1, b >> 13 & 1, b >> 11 & 1
        v = s << 24 | (j1 ^ s ^ 1) << 23 | (j2 ^ s ^ 1) << 22 | (a & 0x3FF) << 12 | (b & 0x7FF) << 1
        self.call(0x080058FA + v - (s << 25))
        assert self.word(0x40013800) == 3 and self.word(0x40023844) & 0x4000
        self.u.mem_unmap(0, 0x20000)
        self.u.mem_map_ptr(0, 0x10000, UC_PROT_ALL, self.ram_at)
        self.u.ctl_flush_tb()

    def vector(self, offset):
        """An interrupt's address, from the table of vectors in use"""
        return self.word((self.word(0xE000ED08) & 0xFFFFFFFF) + offset) & 0xFFFFFFFE

    @property
    def interrupt(self):
        """The control interrupt"""
        return self.vector(0xA4)

    def read(self, a, n):
        return bytes(self.u.mem_read(a, n))

    def write(self, a, d):
        self.u.mem_write(a, bytes(d))

    def word(self, a):
        return struct.unpack('<i', self.read(a, 4))[0]

    def call(self, f, *a):
        u = self.u
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), a):
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(A.UC_ARM_REG_SP, STACK)
        u.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        u.emu_start(f | 1, STOP, count=2_000_000)
        assert u.reg_read(A.UC_ARM_REG_PC) & ~1 == STOP, 'stuck at %08x' % u.reg_read(A.UC_ARM_REG_PC)
        assert u.reg_read(A.UC_ARM_REG_SP) == STACK
        return u.reg_read(A.UC_ARM_REG_R0)

    def packet(self, d):
        for x in d:
            self.call(0x08001B50, x)                     # receive interrupt
        self.call(0x08001E74)                            # main loop: one packet

    def cmd(self, n, d=b'', mask=1):
        self.packet(bytes([0x80 | mask, n]) + bytes(d))

    def note(self, pitch=30000, flags=0x20, vel=8000):
        self.cmd(0, b7(pitch, 3) + b7(vel, 2) + b7(0, 2) + b7(flags, 2) + b7(8191, 2))

    def off(self):
        self.cmd(1)

    def loop(self):
        self.call(0x08003580)

    def tick(self, n=1):
        for _ in range(n):
            self.call(self.interrupt)

    def out(self):
        """What the interrupt makes: both VCO pitches and shapes, cutoff, multi engine pitch and shape."""
        r = []
        for v in (VCO, VCO + 0x60):
            r += [self.word(v + 0x1C), self.word(v + 0x24), self.word(v + 0x38)]
        return r + [self.word(CTL + 0x2C), *self.multi()]

    def multi(self):
        p = self.word(LFO1 + 0x2C) & 0xFFFFFFFF
        return (struct.unpack('<H', self.read(p + 4, 2))[0], self.word(p)) if p else (0, 0)

    def everything(self):
        """All of Korg's RAM and the output registers"""
        r = [bytearray(self.read(a, n)) for a, n in REGS]
        r[1][0x3800] = 0                                 # what's at address 0
        ram = bytearray(self.read(0x20000000, LFOS - 0x20000000))
        for at in WAVE_POINTERS:                         # version 2 leads them to a copy in RAM, see EngineInRam
            if struct.unpack_from('<I', ram, at)[0] in (0xED07, 0xED67):
                ram[at:at + 4] = bytes(4)
        return bytes(ram), [bytes(x) for x in r]

    def count(self, f, *a):
        """Addresses of all instructions run by one call"""
        seen = []
        h = self.u.hook_add(UC_HOOK_CODE, lambda uc, at, size, _: seen.append(at))
        self.u.ctl_flush_tb()                            # code translated before has no hook in it
        self.call(f, *a)
        self.u.hook_del(h)
        self.u.ctl_flush_tb()
        return seen
