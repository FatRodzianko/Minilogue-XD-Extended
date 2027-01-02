"""Version 2: the mod matrix in the main chip: its place in a program, what the voices get, its controls and screen."""
import os
import random
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402,F401
import build_mod  # noqa: E402
import test_mod as T  # noqa: E402
import xdfw  # noqa: E402
from unicorn import arm_const as A  # noqa: E402
from xd import SHIFT, SPARE, Xd  # noqa: E402

VSB, PLIST, VLIST = build_mod.build(T.STOCK, kind='plus')
MAIN = xdfw.split(VSB)[1][:xdfw.MAIN]
SLOTS, SCREEN, STATE, KNOB_LAST, KNOB_MODE = 0x20015E00, 0x20010A88, 0x20010982, 0x20010CF0, 0x20010E12
BUTTON, ENCODER, KNOB = 0x080265AE, 0x080265F6, 0x08026662       # where Korg's code goes to the controls
EMPTY = [(0, 0, 0)] * 8
SOURCES, DESTINATIONS, AMOUNT = 15, 27, 18                           # AMOUNT: destination, the amount of slot 1, and so on
S_LFO1, S_JOY_X, S_JOY_Y, D_PITCH, D_CUTOFF, D_RATE = 1, 8, 9, 1, 6, 9    # D_RATE: LFO1's, then the others
OUTSIDE, USES = SLOTS + 92, SLOTS + 104
CLOCK, LIGHTS, SWITCH = 0x40000C24, 0x20010EB8, 0x080266C2           # microseconds, the steady layer, where Korg's code goes to the switches


def program():
    """Korg's default program"""
    x = Xd(xdfw.split(T.STOCK)[1][:xdfw.MAIN])
    x.init_program()
    return x.working()


PLAIN = program()


def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8):
            c = (c << 1 ^ (0x1021 if c & 0x8000 else 0)) & 0xFFFF
    return c


def block(slots=EMPTY, raw=None):
    """The mod's 48 bytes"""
    bits = 0
    for i, (s, d, a) in enumerate(slots):
        bits |= (s | d << 4 | (a & 1023) << 9) << 20 * i
    b = bytearray(48)
    b[0], b[1] = 0xE6, 1
    b[24:44] = raw if raw is not None else bits.to_bytes(20, 'little')
    b[46:48] = struct.pack('<H', crc(b[:46]))
    return bytes(b)


def with_block(p, b):
    p, v = bytearray(p), int.from_bytes(b, 'big')
    for i, at in enumerate(SPARE):
        p[at] = p[at] & 3 | (v >> 378 - 6 * i & 63) << 2
    return bytes(p)


def block_of(p):
    v = 0
    for at in SPARE:
        v = v << 6 | p[at] >> 2
    return v.to_bytes(48, 'big')


class Unit(Xd):
    def __init__(self, image=MAIN):
        super().__init__(image)
        self.texts, self.korg = {}, []
        self.stub(0x08025D88, self._text)
        self.stub(0x0804A606, lambda e: self.texts.clear() or 0)
        for a in (0x0802606C, 0x08025F3C, 0x08026156):
            self.stub(a, lambda e: 0)
        for a, name in ((0x08041BC0, 'button'), (0x08041CF0, 'encoder'), (0x08041E70, 'knob')):
            self.stub(a, lambda e, n=name: self.korg.append((n, *self.args()[1:3])) or 0)
        self.write(SCREEN, [1])

    def _text(self, e):
        sp = self.u.reg_read(A.UC_ARM_REG_SP)
        y, w, h, at = struct.unpack('<4I', self.read(sp, 16))
        how, x = self.args()[2:4]
        t = self.read(at, 32).split(b'\0')[0].decode()
        self.texts[y, x] = ('[%s]' if how == 2 else '%s') % t
        assert x + w <= 128 and y + h <= 64
        return 0

    def jump(self, at, *a):
        """Runs Korg's jump to a control, with the mod's in place"""
        self.call(at, *a)

    def shift(self, on):
        self.write(SHIFT, [on])

    def press(self, b, up=True):
        self.jump(BUTTON, 0, b, 1)
        if up:
            self.jump(BUTTON, 0, b, 0)

    def turn(self, n):
        self.jump(ENCODER, 0, 1, n)

    def knob_to(self, k, *values):
        for v in values:
            self.jump(KNOB, 0, k, v)

    def open(self):
        self.shift(1), self.press(0x10), self.shift(0)

    @property
    def slots(self):
        return [struct.unpack('<BBh', self.read(SLOTS + 4 * i, 4)) for i in range(8)]

    def set_slots(self, s):
        self.write(SLOTS, b''.join(struct.pack('<BBh', *t) for t in s))

    def sent(self):
        """The matrix's packets since the last time: (slot, source, destination, amount)"""
        r = [(d[2], d[3], d[4], (d[5] | d[6] << 7) - 512) for m, d in self.packets if d[1] == 0x0F and d[0] == 0x8F and not 8 <= d[2] < 15]
        self.packets.clear()
        return r

    def rows(self):
        ys = sorted({y for y, _ in self.texts})
        return [' '.join(self.texts[y, x] for x in (0, 39, 78)) for y in ys]


class Storage(unittest.TestCase):
    def test_there_and_back(self):
        r = random.Random(2)
        x = Unit()
        for k in range(40):
            s = [(r.randrange(SOURCES), r.randrange(DESTINATIONS), r.choice((r.randrange(-511, 512), 0, 511, -511))) if r.random() < .8
                 else (0, 0, 0) for _ in range(8)]
            p = with_block(PLAIN, block(s))
            x.load(p)
            self.assertEqual(x.slots, s)
            x.write_program(k)
            self.assertEqual(block_of(x.read_slot(k)), block(s) if any(map(any, s)) else bytes(48))
            on = [(i, *t) for i, t in enumerate(s) if t[0] and t[1] and (t[2] or any(u[0] and u[1] == AMOUNT + i for u in s))]
            x.packets.clear()
            x.load(PLAIN)
            self.assertEqual((x.slots, x.sent()), (EMPTY, [(127, 0, 0, 0)] if on else []))
            x.load(x.read_slot(k))
            self.assertEqual((x.slots, x.sent()), (s, on))

    def test_beside_the_other_settings(self):
        """EG type, LFO2, LFO3 and the slots don't touch each other's bytes"""
        r = random.Random(5)
        x = Unit()
        for _ in range(20):
            b = bytearray(block([(r.randrange(1, 8), r.randrange(1, 9), r.randrange(1, 512)) for _ in range(8)]))
            b[2:8] = [1, 1, *struct.pack('<2H', r.randrange(1024), r.randrange(1024))]
            for o in (8, 15):
                b[o:o + 7] = [1, r.choice((0, 1, 2)) | r.randrange(3) << 2 | r.randrange(3) << 4, *struct.pack('<2H', r.randrange(1024), r.randrange(1, 1024)), r.randrange(16)]
            b[22] = r.randrange(8)
            b[46:48] = struct.pack('<H', crc(b[:46]))
            x.load(with_block(PLAIN, b))
            x.write_program(3)
            self.assertEqual(block_of(x.read_slot(3)), bytes(b))

    def test_from_a_later_version(self):
        """A slot with something unknown counts as empty, and the others are kept"""
        x = Unit()
        for bad in (15 | 1 << 4 | 100 << 9, 1 | 27 << 4 | 100 << 9, 15 | 31 << 4 | 1 << 9, 1 | 1 << 4 | 100 << 9 | 1 << 19, 1 | 1 << 4 | 512 << 9):
            for i in range(8):
                v = sum((bad if k == i else 4 | 6 << 4 | 77 << 9) << 20 * k for k in range(8))
                x.load(with_block(PLAIN, block(raw=v.to_bytes(20, 'little'))))
                self.assertEqual(x.slots, [(0, 0, 0) if k == i else (4, 6, 77) for k in range(8)])

    def test_version_1_and_4_00_ignore_them(self):
        """Version 3.00 plays the program as without slots: the same packets, and no slot is taken for something else"""
        full = with_block(PLAIN, block([(4, 6, 300)] * 8))
        x = Xd(T.MOD_MAIN if hasattr(T, 'MOD_MAIN') else xdfw.split(T.VSB)[1][:xdfw.MAIN])
        x.load(PLAIN)
        self.assertEqual(x.load(with_block(PLAIN, block())), x.load(full))

    def test_factory_programs(self):
        """All 200, loaded and saved without slots: byte for byte what Korg's own firmware saves"""
        x, stock = Unit(), Xd(xdfw.split(T.STOCK)[1][:xdfw.MAIN])
        for n in range(200):
            for u in (x, stock):
                u.load(T.PROGRAM(n))
                u.write_program(n)
            self.assertEqual((x.read_slot(n), x.slots), (stock.read_slot(n), EMPTY), n)

    def test_an_unused_matrix_changes_nothing(self):
        x = Unit()
        x.load(PLAIN)
        x.write_program(7)
        self.assertEqual(block_of(x.read_slot(7)), bytes(48))


class Controls(unittest.TestCase):
    def setUp(self):
        self.x = Unit()
        self.x.load(PLAIN)
        self.x.packets.clear()

    def test_open_and_leave(self):
        x = self.x
        x.press(0x10)
        self.assertEqual((x.korg, x.read(SCREEN, 1)), ([('button', 0x10, 1), ('button', 0x10, 0)], b'\1'))
        for screen in range(14):
            x.write(SCREEN, [screen])
            x.shift(1), x.press(0x10), x.shift(0)
            self.assertEqual(x.read(SCREEN, 1)[0], 14 if screen in (1, 12) else screen)
        for leave in (0x10, 0x11):
            x.write(SCREEN, [1]), x.open()
            self.assertEqual(x.rows()[:2], ['[SRC] [AMT] [DST]', '[---] 0 ---'])
            x.korg.clear(), x.press(leave)
            self.assertEqual((x.korg[0], x.read(SCREEN, 1)[0]), (('button', 0x11, 1), 5))       # Korg's EXIT from a page
            self.assertIn(('button', 0x11, 0), x.korg)          # and it's not held forever
        x.write(SCREEN, [1]), x.open(), x.korg.clear(), x.press(0x12)
        self.assertEqual(x.korg, [('button', 0x11, 1), ('button', 0x11, 0), ('button', 0x12, 1), ('button', 0x12, 0)])
        x.write(SCREEN, [1]), x.write(0x200109CC, [4]), x.open(), x.korg.clear()     # button 3 is held already
        x.press(2)
        self.assertEqual(x.korg, [('button', 2, 0)])
        x.write(0x200109CC, [0])
        x.write(SCREEN, [1]), x.write(STATE, [7]), x.open()     # Load Panel is running
        self.assertEqual(x.read(SCREEN, 1)[0], 1)

    def test_way_around(self):
        x, r = self.x, random.Random(3)
        START = 0xFFFFFFFF - 20000000                           # the clock runs over on the way
        x.write(CLOCK, struct.pack('<I', START))
        x.open()
        row = col = now_ms = 0
        chosen = -1000                                          # no slot was chosen yet
        for n in range(600):
            if n % 50 == 0:
                now = [(r.randrange(SOURCES), r.randrange(DESTINATIONS), r.randrange(-511, 512)) for _ in range(8)]
                x.load(with_block(PLAIN, block(now))), x.packets.clear()
            b = r.choice((12, 13, 14, 15, r.randrange(12), row))
            now_ms += r.choice((30, 120, 249, 250, 400))
            x.write(CLOCK, struct.pack('<I', now_ms * 1000 + START & 0xFFFFFFFF))
            x.press(b)
            if b == row:                                        # the slot's own button: the next column, and round
                col = (col + (now_ms - chosen >= 250)) % 3
            elif b < 8:
                row, chosen = b, now_ms
            col = max(0, min(2, col + {12: -1, 15: 1}.get(b, 0)))
            row = max(0, min(7, row + {13: 1, 14: -1}.get(b, 0)))
            shown = x.rows()
            self.assertEqual(len(shown), 6)
            marked = [(i, k) for i, t in enumerate(shown[1:]) for k, c in enumerate(self.cells(t)) if c[0] == '[']
            self.assertEqual(len(marked), 1)
            self.assertEqual(marked[0][1], col)
            top = row - marked[0][0]
            self.assertTrue(0 <= top <= 3)
            names = ['---', 'LFO1', 'LFO2', 'LFO3', 'ENV1', 'ENV2', 'VELO', 'KEY', 'JOY X', 'JOY Y', 'CV1', 'CV2', 'RND', 'AT', 'VOICE'], [
                '---', 'PITCH', 'VCO1 P', 'VCO2 P', 'VCO1 S', 'VCO2 S', 'CUTOFF', 'RESO', 'X MOD',
                'L1 RT', 'L2 RT', 'L3 RT', 'VCO1 L', 'VCO2 L', 'MULTI L', 'MULTI P', 'MULTI S', 'AMP'] + ['AMT %d' % i for i in range(1, 9)] + ['SHIFT S']
            for i, t in enumerate(shown[1:]):
                k = top + i
                self.assertEqual([c.strip('[]') for c in self.cells(t)], [names[0][now[k][0]], '%+d' % now[k][2] if now[k][2] else '0', names[1][now[k][1]]])
        self.assertEqual((x.sent(), [k for k in x.korg if k[0] == 'button' and k[1] < 16]), ([], []))

    def test_slot_button_again(self):
        x, t = self.x, 1000
        def press(b, ms):
            nonlocal t
            t += ms
            x.write(CLOCK, struct.pack('<I', t * 1000)), x.press(b)
            return tuple(x.read(SLOTS + 32, 2))
        x.open()
        self.assertEqual([press(1, 500), press(15, 500)], [(1, 0), (1, 1)])     # slot 2, AMT
        self.assertEqual([press(0, 500) for _ in range(5)], [(0, 1), (0, 2), (0, 0), (0, 1), (0, 2)])
        self.assertEqual([press(4, 500), press(4, 249), press(4, 1), press(4, 30)], [(4, 2), (4, 2), (4, 0), (4, 1)])
        self.assertEqual([press(3, 30), press(4, 30), press(4, 30)], [(3, 1), (4, 1), (4, 1)])
        self.assertEqual([press(14, 30), press(3, 300)], [(3, 1), (3, 2)])      # there with an arrow: selected as well

    def test_lights(self):
        """Only the buttons that do something are lit, and Korg's code gets its own back"""
        x = self.x
        lit = lambda: struct.unpack('<H', x.read(LIGHTS, 2))[0]
        blinks = lambda: struct.unpack('<H', x.read(LIGHTS + 16, 2))[0]
        for a, v in ((0x08050790, 0xFFFF), (0x080258EC, 1), (0x08010134, 3), (0x08048284, 0), (0x08017DC4, 0), (0x0804E900, 0)):
            x.stub(a, lambda e, v=v: v)                         # all steps are on, and it's a Module that's running
        x.call(0x0804B6E8, 0)
        before = lit()
        x.open()
        self.assertEqual((before, lit(), blinks()), (0xFFFF, 0xF0FF, 1))
        row = 0
        for b in (*range(16), 13, 14, 14, 14, 7, 13, 0, 14):    # the slot's own button blinks, also after an arrow
            x.press(b)
            row = b if b < 8 else max(0, min(7, row + {13: 1, 14: -1}.get(b, 0)))
            self.assertEqual((lit(), blinks()), (0xF0FF, 1 << row), b)
        for leave in (0x10, 0x11, 0x12):
            x.press(leave)
            self.assertEqual(blinks(), 0)
            x.write(SCREEN, [1]), x.open()
            self.assertEqual(blinks(), 1)
        x.load(PLAIN), x.call(0x0804B764)                       # as after a program load
        self.assertEqual(lit(), 0xF0FF)
        for position in (1, 0):
            x.jump(SWITCH, 0, 0x11, position)                   # KEYBOARD
            self.assertEqual((lit(), blinks()), (0xF0FF, 1))
        x.write(SCREEN, [1]), x.jump(SWITCH, 0, 0x11, 1)
        keyboard = lit()
        x.jump(SWITCH, 0, 0x11, 0)
        self.assertEqual((keyboard, lit()), (0xD5AD, 0xFFFF))

    def cells(self, t):
        """The three texts of a row. Names can have a space in them."""
        return re.fullmatch(r'(\S+|JOY .|\[JOY .\]) (\[?[-+]?\d+\]?) (.+)', t).groups()

    def test_program_value(self):
        x = self.x
        x.open()
        x.turn(1), x.press(15), x.turn(5), x.shift(1), x.turn(4), x.shift(0), x.press(15), x.turn(6)
        self.assertEqual(x.slots, [(1, 6, 105)] + EMPTY[1:])
        self.assertEqual(x.sent()[-1], (0, 1, 6, 105))
        x.turn(99), x.press(12), x.shift(1), x.turn(99), x.shift(0)
        self.assertEqual(x.slots[0], (1, 26, 511))
        x.turn(-2000), x.press(12), x.turn(99)
        self.assertEqual(x.slots[0], (14, 26, -511))
        x.sent(), x.turn(-99)
        self.assertEqual((x.slots[0], x.sent()), ((0, 26, -511), [(0, 0, 0, 0)]))
        self.assertEqual([k for k in x.korg if k[0] == 'encoder'], [])
        x.press(0x11), x.write(SCREEN, [1]), x.turn(1)
        self.assertEqual(x.korg[-1][0], 'encoder')

    WAY = {0: {17: 5, 18: 4, 19: 4, 20: 4, 21: 4, 22: 5, 23: 5, 24: 'LFO', 25: 'LFO'},
           2: {6: 2, 7: 4, 8: 3, 9: 5, 10: 8, 11: 16, 12: 12, 13: 13, 14: 14, 15: 6, 16: 7, 24: 'LFO'}}

    def test_touch(self):
        """Every knob on both columns: it chooses or does nothing, and never reaches Korg's code"""
        x = self.x
        for col in (0, 2):
            x.write(SCREEN, [1]), x.open()                      # forgets where the knobs were
            for _ in range(col):
                x.press(15)
            for k in range(3, 28):
                x.set_slots(EMPTY), x.korg.clear()
                x.knob_to(k, 5000, 5100, 5390)                  # not far enough
                self.assertEqual(x.slots, EMPTY)
                before = x.working()
                x.knob_to(k, 5400)
                want = self.WAY[col].get(k, 0)
                want = (9 if col else 1) if want == 'LFO' else want
                self.assertEqual(x.slots[0], (0, want, 0) if col else (want, 0, 0), (col, k))
                self.assertEqual((x.korg, x.working()), ([], before))
                self.assertEqual(x.slots[1:], EMPTY[1:])
            x.set_slots(EMPTY), x.korg.clear(), x.knob_to(2, 100, 9000)      # volume
            self.assertEqual((x.korg, x.slots), ([('knob', 2, 100), ('knob', 2, 9000)], EMPTY))

    def test_touch_with_shift(self):
        """SHIFT only matters for the multi engine's SHAPE, as on the panel"""
        x = self.x
        for col in (0, 2):
            x.write(SCREEN, [1]), x.open()
            for _ in range(col):
                x.press(15)
            x.shift(1)
            for k in range(3, 28):
                x.set_slots(EMPTY), x.korg.clear(), x.knob_to(k, 5000, 5400)
                want = 26 if (col, k) == (2, 11) else self.WAY[col].get(k, 0)
                want = (9 if col else 1) if want == 'LFO' else want
                self.assertEqual((x.slots[0], x.korg), ((0, want, 0) if col else (want, 0, 0), []), (col, k))
            x.shift(0)

    def test_shift_and_buttons(self):
        """WRITE, MOTION, PLAY, REC and REST do nothing with SHIFT, so no Load Panel. EDIT and EXIT leave, 1 to 16 move."""
        x = self.x
        x.open(), x.turn(1), x.sent(), x.korg.clear()
        slots = x.slots
        for b in (0x12, 0x14, 0x15, 0x16, 0x17):
            for shift_first in (0, 1):                          # which of the two is let go first
                x.shift(1), x.press(b, up=False)
                if shift_first:
                    x.shift(0)
                x.jump(BUTTON, 0, b, 0), x.shift(0)
                self.assertEqual((x.korg, x.read(SCREEN, 1), x.slots, x.sent()), ([], bytes([14]), slots, []), b)
        for b in (0x14, 0x15, 0x16, 0x17):                      # without SHIFT as ever, and what went down comes up
            x.korg.clear(), x.press(b, up=False), x.write(0x200109CC, struct.pack('<I', 1 << b))
            x.shift(1), x.jump(BUTTON, 0, b, 0), x.shift(0), x.write(0x200109CC, bytes(4))
            self.assertEqual(x.korg, [('button', b, 1), ('button', b, 0)])
        x.korg.clear(), x.press(0x13, up=False)                 # SHIFT itself
        self.assertEqual(x.korg, [('button', 0x13, 1)])
        x.shift(1), x.press(3), x.press(15), x.shift(0)
        self.assertIn('[0]', x.rows()[4])
        for b in (0x10, 0x11):
            x.write(SCREEN, [1]), x.open(), x.shift(1), x.press(b), x.shift(0)
            self.assertEqual(x.read(SCREEN, 1)[0], 5)

    def test_joystick(self):
        """It chooses on SRC once it's far enough, and always bends as well"""
        x = self.x
        x.open()
        for k, far in ((0, 16383), (0, 0), (1, 16383), (1, 0)):
            x.set_slots(EMPTY), x.korg.clear()
            x.knob_to(k, 8192, 8192 + 4000 * (1 if far else -1))
            self.assertEqual(x.slots, EMPTY)
            x.knob_to(k, far, 8192)
            self.assertEqual(x.slots, [(8 + k, 0, 0)] + EMPTY[1:])
            self.assertEqual(len(x.korg), 4)
        x.knob_to(0, 16000), x.knob_to(1, 13000, 13010, 12990)  # at an angle: mostly sideways
        self.assertEqual(x.slots[0][0], 8)
        x.knob_to(1, 16300)
        self.assertEqual(x.slots[0][0], 9)
        x.knob_to(0, 8192), x.knob_to(1, 8192), x.press(15), x.press(15), x.set_slots(EMPTY), x.korg.clear()
        x.knob_to(0, 16383, 8192), x.knob_to(1, 0, 8192)        # on DST it only bends
        self.assertEqual((x.slots, len(x.korg)), (EMPTY, 4))

    def outside(self):
        r = [(d[2], (d[3] | d[4] << 7) - 8192) for m, d in self.x.packets if d[1] == 0x0F and d[0] == 0x8F and 8 <= d[2] < 14]
        self.x.packets.clear()
        return r

    def test_outside_values_go_out_only_while_used(self):
        x = self.x
        control, bend = lambda v, k: x.call(0x08046BD0, v, k, 1), lambda v: x.call(0x08021E14, 3, v, 0)
        every = ((lambda: bend(16000), 8, 16000 - 8192), (lambda: bend(0), 8, -8192), (lambda: control(16383, 0), 9, 8191),
                 (lambda: control(0, 0), 9, 0), (lambda: control(16383, 1), 9, -8192), (lambda: control(0, 1), 9, 0),
                 (lambda: control(12000, 2), 10, 12000 - 8192), (lambda: control(3, 3), 11, 3 - 8192),
                 (lambda: control(16383, 4), 13, 8191), (lambda: control(5000, 4), 13, 2500))
        for f, _, _ in every:
            f()
            self.assertEqual(self.outside(), [])
        where = {8: -8192, 9: 0, 10: 12000 - 8192, 11: 3 - 8192, 13: 2500}
        for source in where:
            x.load(with_block(PLAIN, block([(0, 0, 0), (source, 6, 100)] + EMPTY[2:])))
            got = [(d[2], (d[3] | d[4] << 7) - 8192) for m, d in x.packets if d[:2] == b'\x8f\x0f' or list(d[:2]) == [0x8F, 0x0F]]
            self.assertIn((source, where[source]), got)         # first where it is, then the slot
            self.assertLess(got.index((source, where[source])), [g[0] for g in got].index(1))
            x.packets.clear()
            for f, who, v in every:
                f()
                changed = where[who] != v
                where[who] = v
                self.assertEqual(self.outside(), [(who, v)] if who == source and changed else [])
        x.load(PLAIN), x.packets.clear(), bend(9000)
        self.assertEqual(self.outside(), [])

    def test_joystick_through_the_middle(self):
        """Korg's code reports both halves of up and down. The half at 0 mustn't undo the other."""
        x = self.x
        x.load(with_block(PLAIN, block([(9, 6, 100)] + EMPTY[1:]))), x.packets.clear()
        for v, k in ((9000, 0), (0, 1), (0, 0), (5000, 1), (0, 0), (0, 1)):
            x.call(0x08046BD0, v, k, 1)
        self.assertEqual(self.outside(), [(9, 4500), (9, 0), (9, -2500), (9, 0)])

    def test_joystick_lets_go(self):
        """From the panel's message on, as far as Korg's code goes: back in the middle is exactly the middle"""
        x = self.x
        x.load(with_block(PLAIN, block([(9, 6, 100)] + EMPTY[1:]))), x.packets.clear()
        for which, sign in ((0, 1), (1, -1)):
            x.call(0x08043890, 0x123, which, 1, 1)
            self.assertEqual(self.outside(), [(9, sign * 0x123 // 2)])
            noted = 0x20010AD8 + 0xAC + 2 * which
            x.call(0x08043890, 0, which, 1, 1)
            self.assertEqual((self.outside(), x.read(noted, 2)), ([(9, 0)], bytes(2)))

    def test_a_slot_moves_another_ones_amount(self):
        """A slot with an amount of 0 goes to the voices as soon as another one moves its amount, and not any longer than that"""
        x = self.x
        x.open(), x.turn(1), x.press(15), x.press(15), x.turn(1)    # LFO1, 0, PITCH
        self.assertEqual((x.slots[0], [s for s in x.sent() if any(s[1:])]), ((1, 1, 0), []))
        x.press(1), x.turn(AMOUNT), x.press(12), x.turn(100), x.press(12)
        self.assertEqual([s for s in x.sent() if any(s[1:])], [])
        x.turn(9)                                               # JOY Y, +100, AMT 1
        self.assertEqual(x.sent(), [(0, 1, 1, 0), (1, 9, AMOUNT, 100)])
        x.press(15), x.turn(1)
        self.assertEqual(x.sent(), [(1, 9, AMOUNT, 101)])       # the first one didn't change
        x.press(15), x.turn(1)                                  # AMT 2: its own
        self.assertEqual(x.sent(), [(0, 0, 0, 0), (1, 9, AMOUNT + 1, 101)])
        x.turn(-1)
        self.assertEqual(x.sent(), [(0, 1, 1, 0), (1, 9, AMOUNT, 101)])
        x.press(12), x.press(12), x.turn(-9)
        self.assertEqual(x.sent(), [(0, 0, 0, 0), (1, 0, 0, 0)])

    def test_an_lfo_only_used_here_runs(self):
        """LFO2 and LFO3 as in the init program don't run, until a slot has them as its source"""
        x = self.x
        waves = lambda: {d[2] for m, d in x.packets if d[1] == 8}   # command 8: wave of LFO2 (0) or LFO3 (1)
        self.assertEqual(waves(), set())
        x.open(), x.turn(1)
        self.assertEqual(waves(), set())
        x.turn(1)
        self.assertEqual(waves(), {0})
        x.packets.clear(), x.turn(1)
        self.assertEqual(waves(), {1})
        x.load(PLAIN), x.packets.clear()
        for source in (2, 3):
            x.load(with_block(PLAIN, block([(source, 6, 100)] + EMPTY[1:])))
            self.assertIn(source - 2, waves())
            last = [d for m, d in x.packets if d[1] == 8 and d[2] == source - 2][-1]
            self.assertFalse(last[3] & 64)                      # and isn't marked as unused
            x.packets.clear(), x.load(PLAIN), x.packets.clear()

    def later(self, ms):
        x = self.x
        x.write(0x40000C24, struct.pack('<I', struct.unpack('<I', x.read(0x40000C24, 4))[0] + 1000 * ms & 0xFFFFFFFF))

    def test_end_of_a_turn_is_never_heard(self):
        """Its last values come after the button for AMT, or after EXIT. Later the knob works as always."""
        x = self.x
        for button in (15, 0x11):
            for start in (1000, 0xFFFFFFFF - 50000):            # also when the clock starts over
                x.write(0x40000C24, struct.pack('<I', start)), x.write(SCREEN, [1]), x.open(), x.press(12), x.press(12)
                x.knob_to(22, 1000, 6000), x.press(button), x.korg.clear()
                before = x.working()
                self.later(20), x.knob_to(22, 7000), self.later(60), x.knob_to(22, 7300)
                self.assertEqual((x.korg, x.working()), ([], before))
                x.knob_to(15, 4000)                             # another knob isn't held up
                self.assertEqual(x.korg, [('knob', 15, 4000)])
                self.later(150), x.korg.clear(), x.knob_to(22, 7400)
                self.assertEqual(x.korg, [('knob', 22, 7400)])
                x.write(SCREEN, [1])

    def test_end_of_a_turn_after_a_button(self):
        x = self.x
        x.open(), x.press(15), x.press(15)
        x.knob_to(15, 5000, 6000), x.press(1), x.knob_to(15, 6300, 7600)
        self.assertEqual(x.slots[:2], [(0, 6, 0), (0, 0, 0)])
        self.later(250), x.knob_to(15, 7600, 7950)
        self.assertEqual(x.slots[:2], [(0, 6, 0), (0, 0, 0)])
        x.knob_to(15, 8000)
        self.assertEqual(x.slots[:2], [(0, 6, 0), (0, 6, 0)])

    def test_edited_lfo(self):
        x = self.x
        x.open()
        for lfo in range(3):
            x.write(0x20015840 + 20, [lfo])
            x.knob_to(24, 0, 1000 + lfo, 3000)
            self.assertEqual(x.slots[0][0], 1 + lfo)
            x.press(15), x.press(15), self.later(250), x.knob_to(24, 0, 1000 + lfo, 3000)
            self.assertEqual(x.slots[0][1], 9 + lfo)
            x.press(12), x.press(12), self.later(250), x.set_slots(EMPTY)

    def test_amount_leaves_the_knobs_alone(self):
        x = self.x
        x.open(), x.press(15)
        for k in range(28):
            x.korg.clear(), x.knob_to(k, 1000, 9000)
            self.assertEqual((x.korg, x.slots), ([('knob', k, 1000), ('knob', k, 9000)], EMPTY))

    def test_knobs_are_picked_up_again(self):
        """After a knob chose, Catch and Scale treat it as after a program load"""
        x = self.x
        params = {4: [0x0F], 6: [0x14], 11: [0x21, 0x22, 0x23], 15: [0x2A], 18: [0x2E], 26: [0x42, 0x46, 0x4A], 27: [0x43, 0x47, 0x4B], 3: [0]}
        x.open()
        for k, ps in params.items():
            x.write(KNOB_LAST, b'\xFE\xFF' * 0x80)
            x.knob_to(k, 5000, 9000)
            now = struct.unpack('<128H', x.read(KNOB_LAST, 256))
            self.assertEqual([i for i, v in enumerate(now) if v == 0xFFFF], ps)

    def test_knob_table_is_korgs(self):
        """The parameters above, from Korg's own code: a knob moves, and this parameter's place is noted"""
        x = Xd(MAIN)
        x.load(PLAIN)
        x.write(KNOB_MODE, [1])
        for k in (4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25):
            x.write(KNOB_LAST, b'\xFF\xFF' * 0x80)
            x.call(0x08041E70, 0, k, 3000)
            now = struct.unpack('<128H', x.read(KNOB_LAST, 256))
            got = [i for i, v in enumerate(now) if v != 0xFFFF]
            want = {4: 0x0F, 5: 0x10, 6: 0x14, 7: 0x15, 8: 0x18, 9: 0x19, 10: 0x1C, 12: 0x27, 13: 0x28, 14: 0x29, 15: 0x2A, 16: 0x2B,
                    17: 0x34, 18: 0x2E, 19: 0x2F, 20: 0x30, 21: 0x31, 22: 0x32, 23: 0x33, 24: 0x38, 25: 0x39}[k]
            self.assertEqual(got, [want], k)

    def test_a_program_loads_while_open(self):
        x = self.x
        x.open()
        s = [(4, 6, 500), (1, 2, -100)] + EMPTY[2:]
        x.load(with_block(PLAIN, block(s)))
        self.assertEqual(x.rows()[1:3], ['[ENV1] +500 CUTOFF', 'LFO1 -100 VCO1 P'])

    def test_velocity_goes_along_only_with_slots(self):
        x = self.x
        at = next(struct.unpack('<HH', new) for a, _, new in PLIST if a == 0x08023FB4)
        s = at[0] >> 10 & 1
        d = s << 24 | (1 ^ (at[1] >> 13 & 1) ^ s) << 23 | (1 ^ (at[1] >> 11 & 1) ^ s) << 22 | (at[0] & 0x3FF) << 12 | (at[1] & 0x7FF) << 1
        hook = 0x08023FB8 + d - (s << 25)
        for slots, live in ((EMPTY, 0), ([(6, 6, 100)] + EMPTY[1:], 1)):
            x.load(with_block(PLAIN, block(slots)))
            for velocity in (1, 80, 127):
                x.write(0x20015200, struct.pack('<17i', *[0] * 9, 0x20, 0, 0, (velocity - 80) << 13, 0, 0, 0, velocity))
                x.call(hook)
                self.assertEqual(struct.unpack('<I', x.read(0x20015200, 4))[0], 0x20 | (velocity << 7 if live else 0))


class WhileItLoads(unittest.TestCase):
    """Loading a program can be interrupted by what brings the joystick, CV IN and aftertouch"""

    def test_a_controller_moves(self):
        """At each packet that is sent meanwhile. What the voices hold in the end is where it is."""
        slots = [(8, 6, 100), (9, 6, 100), (10, 6, 100), (11, 6, 100), (13, 6, 100)] + [(0, 0, 0)] * 3
        program = with_block(PLAIN, block(slots))
        sizes = {0: 5, 1: 2, 2: 2, 3: 3, 4: 4}                  # by Korg's numbers: BEND, joystick, CV IN, aftertouch
        for source, at, to in ((8, 5, 0x1234), (9, 0, 0x1234), (10, 2, 0x1234), (11, 3, 0x1234), (13, 4, 0x1234)):
            x = Unit()
            x.load(program)
            total = len(x.packets)
            for when in range(total):
                x = Unit()
                plain, count = x._send, [0]

                def send(e):
                    count[0] += 1
                    if count[0] == when + 1:                    # the movement comes just before this packet is in the queue
                        v = {5: to - 0x2000, 0: to >> 1, 2: to - 0x2000, 3: to - 0x2000, 4: to >> 1}[at]
                        uses = x.read(USES, 1)[0]
                        x.write(OUTSIDE + 2 * (source - 8), struct.pack('<h', v))
                        if uses >> source - 8 & 1:              # as matrix_control does
                            x.packets.append((15, bytes([0x8F, 0x0F, source, v + 0x2000 & 127, v + 0x2000 >> 7, 0, 0])))
                    return plain(e)
                x.stub(0x0802840C, send)
                x.load(program)
                want = struct.unpack('<h', x.read(OUTSIDE + 2 * (source - 8), 2))[0]
                sent = [(d[3] | d[4] << 7) - 0x2000 for _, d in x.packets if d[1] == 0x0F and d[2] == source]
                self.assertEqual(sent[-1:], [want], (source, when, total))


if __name__ == '__main__':
    unittest.main()
