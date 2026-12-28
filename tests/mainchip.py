"""Runs Korg's unmodified main-chip code in an emulator (Unicorn).

Only the hardware edges are replaced: packets to the voice chips are recorded instead of
sent, sleeping returns at once, and the flash chip is a block of memory.
"""
import struct
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn import arm_const as A

FLASH, RAM = 0x08000000, 0x20000000
STOP = 0x30000000
DATA_LOAD, DATA_END = 0x08075750, 0x20003AF0
SEND, SLEEP = 0x0802840C, 0x080089FA


class EmuError(Exception):
    pass


class Main:
    def __init__(self, main_image, limit=3_000_000):
        assert len(main_image) == 0x80000
        self.limit = limit
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(FLASH, 0x100000)
        u.mem_write(FLASH, bytes(main_image))
        u.mem_map(0, 0x80000)                            # address 0 mirrors the flash
        u.mem_write(0, bytes(main_image))
        u.mem_map(RAM, 0x20000)
        for base, size in ((0x10000000, 0x10000), (0x40000000, 0x100000), (0x42000000, 0x2000000),
                           (0x50000000, 0x100000), (0x90000000, 0x1000000), (0xA0000000, 0x10000),
                           (0xC0000000, 0x800000), (0xE0000000, 0x100000), (STOP, 0x1000)):
            u.mem_map(base, size)
        n = DATA_END - RAM
        u.mem_write(RAM, bytes(main_image[DATA_LOAD - FLASH:DATA_LOAD - FLASH + n]))
        u.reg_write(A.UC_ARM_REG_C1_C0_2, 0xF << 20)
        u.reg_write(A.UC_ARM_REG_FPEXC, 1 << 30)
        self.stubs, self.packets, self.trace = {}, [], None
        self.flash, self.flash_errors = bytearray(b'\xFF' * 0x400000), []
        self.stub(SLEEP, self._sleep)
        self.stub(SEND, self._send)
        for a in (0x08008EF0, 0x08008F34, 0x0800914E):   # lock, unlock, wake another task
            self.stub(a, lambda e: 0)
        self.stub(0x08016F5C, self._flash_read)
        self.stub(0x08017024, self._flash_write)
        self.stub(0x080170E0, self._flash_erase)
        self.ctor_errors = []
        for a in range(0x080081C0, 0x080081F8, 4):       # start-up constructors
            f = self.u32(a)
            try:
                self.call(f & ~1)
            except EmuError as e:
                self.ctor_errors.append('%08x: %s' % (f, e))

    def _sleep(self, e):
        # The effects task would report "parameter taken" here (0x08012850, 0x08012874 wait for it).
        self.write(0x20000162, [self.read(0x20000162, 1)[0] | 1])
        return 0

    def _send(self, e):
        """(voice mask, packet pointer, length)"""
        mask, p, n, _ = self.args()
        self.packets.append((mask, self.read(p, n)))
        return 1

    def _flash_read(self, e):
        a, dst, n, _ = self.args()
        self.write(dst, self.flash[a & 0x3FFFFF:(a & 0x3FFFFF) + n])
        return 0

    def _flash_write(self, e):
        a, src, n, _ = self.args()
        a &= 0x3FFFFF
        d = self.read(src, n)
        if any(o & v != v for o, v in zip(self.flash[a:a + n], d)):
            self.flash_errors.append('write to unerased flash at %06x' % a)
        self.flash[a:a + n] = d
        return 0

    def _flash_erase(self, e):
        s = self.args()[0]
        self.flash[s << 12:(s + 1) << 12] = b'\xFF' * 4096
        return 0

    def args(self):
        return [self.u.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1,
                                             A.UC_ARM_REG_R2, A.UC_ARM_REG_R3)]

    def stub(self, addr, fn):
        """Replace a firmware function. fn(emulator) returns r0."""
        def hook(uc, a, size, _):
            v = fn(self)
            if v is not None:
                uc.reg_write(A.UC_ARM_REG_R0, v & 0xFFFFFFFF)
            uc.reg_write(A.UC_ARM_REG_PC, uc.reg_read(A.UC_ARM_REG_LR))
        self.stubs[addr] = self.u.hook_add(UC_HOOK_CODE, hook, begin=addr, end=addr)

    def call(self, addr, *args):
        u = self.u
        sp = 0x20015200
        for i, v in enumerate(args[4:]):
            u.mem_write(sp + 4 * i, struct.pack('<I', v & 0xFFFFFFFF))
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(A.UC_ARM_REG_SP, sp)
        u.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        try:
            u.emu_start(addr | 1, STOP, count=self.limit)
        except UcError as e:
            raise EmuError('%s at %08x, lr %08x' % (e, u.reg_read(A.UC_ARM_REG_PC),
                                                    u.reg_read(A.UC_ARM_REG_LR)))
        if u.reg_read(A.UC_ARM_REG_PC) & ~1 != STOP:
            raise EmuError('did not return: pc %08x lr %08x' % (u.reg_read(A.UC_ARM_REG_PC),
                                                                u.reg_read(A.UC_ARM_REG_LR)))
        return u.reg_read(A.UC_ARM_REG_R0)

    def read(self, a, n):
        return bytes(self.u.mem_read(a, n))

    def write(self, a, d):
        self.u.mem_write(a, bytes(d))

    def u32(self, a):
        return struct.unpack('<I', self.read(a, 4))[0]
