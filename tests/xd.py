"""Named calls into the main chip, shared by the tests."""
import struct

from mainchip import Main

PROG, SEQ, SHIFT = 0x20010ADC, 0x2001325C, 0x20010A8C
BUF = 0xC0700000
SWITCH = {'LFO WAVE': 12, 'LFO MODE': 8, 'EG TARGET': 13, 'LFO TARGET': 1}
KNOB = {'EG ATTACK': 22, 'EG DECAY': 23, 'EG INT': 17, 'LFO RATE': 24, 'LFO INT': 25}
# Data byte 6 of every motion step. Its top 6 bits are unused in stock.
SPARE = [0xA0 + 0x3C + s * 0x34 + k * 7 for s in range(16) for k in range(4)]


class Xd(Main):
    def __init__(self, image):
        super().__init__(image)
        assert not self.ctor_errors, self.ctor_errors
        self.call(0x080445AC)        # global settings to default
        self.call(0x08043A9C, 0)     # program store idle
        self.call(0x08046EE8)        # allowed characters for names
        # Four settings blocks (start mark, end mark, getter, size) are kept in a journal in
        # flash. Give each its marks, then mark the journal full so Korg's code lays it out.
        for i in range(4):
            first, last, getter, size = struct.unpack('<4I', self.read(0x0806EFEC + 16 * i, 16))
            block = self.call(getter & ~1)
            self.write(block, self.read(first, 4))
            self.write(block + (size & 0xFFFF) - 4, self.read(last, 4))
        self.write(0xC0682E04, struct.pack('<I', 0x1A2000) * 4)
        assert self.call(0x08043D80) == 1
        self.call(0x08043C4C)
        assert self.flash_errors == [], self.flash_errors

    def working(self):
        return self.read(PROG, 0xA0) + self.read(SEQ, 0x360)

    def load(self, data):
        """Load a program as the unit does, from a buffer. Returns the voice packets."""
        self.write(BUF, data)
        self.packets.clear()
        assert self.call(0x08045FB0, BUF, 0) == 1
        return list(self.packets)

    def init_program(self):
        self.packets.clear()
        self.call(0x08045BB0, 3)
        assert self.call(0x08045FB0, PROG, SEQ) == 1
        return list(self.packets)

    def write_program(self, slot):
        """What the WRITE button runs. The second call is the main loop noticing it's done."""
        r = self.call(0x08043E38, slot)
        self.call(0x08043C4C)
        return r

    def receive_program(self, data, slot):
        """What a program arriving over MIDI runs, then the delayed flush."""
        self.write(BUF, data)
        r = self.call(0x08044074, BUF, slot)
        self.call(0x08043C4C)
        self.call(0x08044130)
        self.call(0x08043C4C)
        return r

    def read_slot(self, slot):
        self.call(0x08043B1C, slot, BUF + 0x1000)
        return self.read(BUF + 0x1000, 1024)

    def _event(self, fn, *a):
        before = self.working()
        self.packets.clear()
        self.call(fn, 0, *a)
        after = self.working()
        return ({'%03x' % i: after[i] for i in range(1024) if after[i] != before[i]},
                [[mask, d.hex()] for mask, d in self.packets])

    def switch(self, name, value, shift=0):
        self.write(SHIFT, [shift])
        return self._event(0x08041ABC, SWITCH[name], value)

    def knob(self, name, raw, shift=0):
        self.write(SHIFT, [shift])
        return self._event(0x08041E70, KNOB[name], raw)
