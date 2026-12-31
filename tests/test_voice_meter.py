"""The voice chips' load meter (2.18 test build): the voices measure, the main chip asks and shows."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn import arm_const as A  # noqa: E402
from test_timing import Two, main_part  # noqa: E402
import test_mod as T  # noqa: E402
import test_voice as V  # noqa: E402
from voicechip import LFOS, STACK, STOP, Chip, b7  # noqa: E402
import xdfw  # noqa: E402

VSB, PLIST, VLIST = T.build_mod.build(T.STOCK, kind='meter')
MAIN, VOICE = main_part(VSB), xdfw.check(VSB)['voice']
CYCLES, CYCLES_ON, DMA_FLAGS, AUDIO, BLOCK = 0xE0001004, 0xE0001000, 0x40026004, 0x08001364, 27648
UART, UART_DATA, METER = 0x40011000, 0x40011004, 0x2000DCC0
KEPT = [getattr(A, 'UC_ARM_REG_R%d' % i) for i in range(4, 12)]
PORT, BUSY, PAUSE, READY, ENDING = 0x2000A420, 0x2000BDED, 0x2000BDF2, 0x2000BE04, 0x2000BDFC
PICTURE = 'ae9da7b307faa4e8'                          # of the approved mockup, VCE 83%  LATE 0
VOICES, KNOB_LEFT, KNOB_RIGHT = 0x20015980, T.raw(100), T.raw(900)


class Voice(Chip):
    """A voice chip after Korg's whole start-up. `taken` is how many cycles its audio routine takes."""

    def __init__(self, image, number=0):
        self.booted = False
        super().__init__(image)
        self.write(0x20008B94, [1 << number, number])
        self.number, self.now, self.taken, self.bytes = number, 0xFFF00000, 0, b''
        self.u.hook_add(UC_HOOK_CODE, self._passes, begin=AUDIO, end=AUDIO)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self._sent, begin=UART_DATA, end=UART_DATA)

    def call(self, f, *a):
        if not self.booted:
            self.booted = True
            self.u.reg_write(A.UC_ARM_REG_SP, STACK)
            self.u.emu_start(0x08000201, 0x08005860, count=400000)
        return super().call(f, *a)

    def clock(self, at):
        self.write(CYCLES, struct.pack('<I', at & 0xFFFFFFFF))

    def _passes(self, *_):
        self.clock(self.now + self.taken)

    def _sent(self, uc, kind, at, size, v, _):
        self.bytes += bytes([v & 0xFF])

    def audio(self, taken=5000, late=False):
        """The audio interrupt, by way of the vector table"""
        self.now += BLOCK
        self.taken = taken
        self.clock(self.now)
        self.write(DMA_FLAGS, [0x10 if late else 0])
        self.call(self.vector(0x7C))

    def ask(self):
        self.bytes = b''
        self.cmd(0x0B, mask=1 << self.number)
        self.main_loop(9)
        return self.bytes

    def main_loop(self, n=1):
        """Korg's code sends one byte each time round, once the last one is gone"""
        for _ in range(n):
            self.write(UART, struct.pack('<I', 0xC0))
            self.call(0x08001E74)

    def reading(self):
        d = self.ask()
        assert len(d) == 7 and d[:2] == bytes([0x80 | self.number, 0x71]) and max(d[2:]) < 128, d.hex()
        return d[2] | d[3] << 7, d[4] | d[5] << 7


class VoiceSide(unittest.TestCase):
    def test_only_planned_bytes(self):
        ok = set()
        for at, _, new in VLIST:
            ok |= set(range(at - 0x08000000, at - 0x08000000 + len(new)))
        self.assertEqual([i for i in range(len(V.OLD)) if V.OLD[i] != VOICE[i] and i not in ok], [])
        self.assertEqual(VOICE[AUDIO - 0x08000000:0x1438], V.OLD[AUDIO - 0x08000000:0x1438])
        s = xdfw.check(VSB)
        self.assertEqual((s['version'], s['voice version'], s['panel version']), ('2.18', '1.05', '1.02'))

    def test_measures(self):
        c = Voice(VOICE, 2)
        self.assertEqual(c.reading(), (0, 0))                           # nothing measured yet
        for _ in range(600):
            c.audio()
        self.assertEqual(c.word(METER + 16), BLOCK)                     # cycles per block, found by itself
        c.reading()
        c.audio(5000), c.audio(22948), c.audio(9000)                    # 83.0 %
        self.assertEqual(c.reading(), (831, 0))                         # rounded up
        c.audio(5000)
        self.assertEqual(c.reading(), (181, 0))                         # each question starts a new one
        c.audio(30000, late=True), c.audio(20000, late=True), c.audio(100)
        self.assertEqual(c.reading(), (1086, 2))
        self.assertEqual(c.reading(), (0, 2))                           # late blocks add up

    def test_overload_does_not_hide_itself(self):
        """Lost interrupts make blocks look longer. The shortest average counts."""
        c = Voice(VOICE)
        for _ in range(520):
            c.audio()
        for _ in range(520):
            c.now += BLOCK // 2
            c.audio(26000)
        self.assertEqual(c.word(METER + 16), BLOCK)

    def test_other_voices_stay_silent(self):
        c = Voice(VOICE, 1)
        c.bytes = b''
        c.cmd(0x0B, mask=1)
        c.main_loop(5)
        self.assertEqual(c.bytes, b'')

    def test_registers(self):
        """An interrupt gets r0-r3, ip and lr saved for it, and must keep the rest."""
        c = Voice(VOICE)
        for i, r in enumerate(KEPT):
            c.u.reg_write(r, 0x1000 + i)
        c.audio(), c.audio()
        self.assertEqual([c.u.reg_read(r) for r in KEPT], [0x1000 + i for i in range(8)])

    def test_cost(self):
        c = Voice(VOICE)
        for _ in range(3):
            c.audio()
        n = [len(c.count(f)) for f in (struct.unpack('<I', c.read(0x7C, 4))[0] & ~1, AUDIO)]
        print('voice meter: %d instructions per audio block' % (n[0] - n[1]), file=sys.stderr)
        self.assertLess(n[0] - n[1], 45)

    def sound(self, part):
        """Korg's RAM, sound included, and all registers, against the voice code without the meter after every block."""
        seen = 0
        for prog in V.programs(range(part, 200, 50)):
            a, b = Voice(V.NEW), Voice(VOICE)
            for d in prog:
                a.packet(d), b.packet(d)
            for x in (a, b):
                V.lfo2(x, V.FAST, V.amounts(9000), V.SAW, 63)
            for k, note in enumerate((30000, 21000, 36000)):
                for x in (a, b):
                    x.note(note)
                for _ in range(6):
                    for x in (a, b):
                        x.tick(5), x.audio(), x.loop()
                    if k == 1:
                        b.reading(), a.main_loop()
                    (ra, pa), (rb, pb) = a.everything(), b.everything()
                    link = slice(0x8B94, 0x9C90)                        # what came and went on the link
                    self.assertEqual(ra[:link.start] + ra[link.stop:], rb[:link.start] + rb[link.stop:])
                    self.assertEqual(a.read(LFOS, 40), b.read(LFOS, 40))
                    seen += any(ra[0x8A74:0x8B74])
        self.assertGreater(seen, 0)

    def test_same_sound_a(self):
        self.sound(3)

    def test_same_sound_b(self):
        self.sound(21)

    def test_same_sound_c(self):
        self.sound(38)


class Main(Two):
    """The main chip with a voice link that works, up to the serial port's queues."""
    arriving, turns, meter, voices = b'', None, 0x20015940, VOICES

    def __init__(self, image=MAIN):
        super().__init__(image)
        self.watch()
        self.write(0x20014BF0, [1]), self.write(0x2000B518 + 0x4D8, [1])
        self.write(READY, [15]), self.write(ENDING, [0]), self.write(BUSY, [0]), self.write(PAUSE, [0, 0])
        self.asked = []
        self.stub(0x08009D36, lambda e: 0)
        self.stub(0x0802818C, self._question)
        self.stub(0x08009DD8, self._port)
        self.stub(0x0802766C, lambda e: 0)

    def _question(self, e):
        self.asked.append((self.u.reg_read(A.UC_ARM_REG_R0), self.read(self.args()[1], self.args()[2])))
        return 1

    def round(self, n=1):
        """What the control task does about the voices, n times"""
        out = []
        for _ in range(n):
            self.asked = []
            self.call(0x0802A248)
            out += self.asked
        return out

    def first_question(self):
        for _ in range(130):
            q = self.round()
            if q:
                assert q == [(0, b'\x81\x0B')], q
                return
        raise AssertionError('nothing asked')

    def _port(self, e):
        _, to, n, _ = self.args()
        got = self.arriving[:min(n, 3)]                                 # in pieces, as a voice sends them
        self.arriving = self.arriving[len(got):]
        self.write(to, got)
        return len(got)

    def _sleep(self, e):
        if self.turns is not None and not self.arriving:
            self.turns -= 1
            if not self.turns:
                self.u.reg_write(A.UC_ARM_REG_LR, STOP | 1)             # the task itself never ends
        return super()._sleep(e)

    def receive(self, d):
        """Bytes from the serial port, through Korg's receiving task"""
        for a in (0x20013EB4, 0x20013E34, 0x20013FB4, 0x20014034):
            self.write(a + 8, [2])
        self.arriving, self.turns = bytes(d), 6
        self.u.reg_write(A.UC_ARM_REG_SP, 0x20015200)
        self.u.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(0x0802768C | 1, STOP, count=self.limit)
        assert self.u.reg_read(A.UC_ARM_REG_PC) & ~1 == STOP and not self.arriving
        self.turns = None

    def receive_now(self, d, asked=True):
        """One whole answer, where the receiving task hands it over"""
        if asked:                                                       # as if this voice's turn had come
            self.write(self.voices + 4, [d[0] & 3, 1])
        self.write(PORT + 0x500, d)
        self.call(0x08029F88, 0, PORT + 0x500)

    def look(self, knob=KNOB_RIGHT, wait=True):
        if wait:
            self.write(self.meter + 20, struct.pack('<I', self.u32(self.meter + 20) + 2000))
        self.popups.clear()
        self.knob('EG INT', knob, 1)
        return self.popups[-1][1:3]


def answer(voice, load, late):
    return bytes([0x80 | voice, 0x71]) + b7(load, 2) + b7(late, 2) + b'\0'


class MainSide(unittest.TestCase):
    def test_asks_in_turn(self):
        x = Main()
        for k in (0, 1, 2, 3, 0):
            q = []
            for _ in range(130):
                q += x.round()
                if q:
                    break
            self.assertEqual(q, [(0, bytes([0x80 | 1 << k, 0x0B]))])
            self.assertEqual((x.read(BUSY, 1)[0], x.read(PORT + 0x548, 2)), (1, b'\1\7'))
            self.assertEqual(x.round(20), [])                           # one question at a time
            x.receive(answer(k, 700, 0))
            self.assertEqual((x.read(BUSY, 1)[0], x.read(PORT + 0x548, 1)[0]), (0, 0))

    def test_shows_the_highest_voice(self):
        x = Main()
        x.look()
        for k in range(4):                                              # the first ones are about the start-up
            x.receive_now(answer(k, 1500, 0))
        self.assertEqual(x.look(), ('VCE 0%', 'LATE 0'))
        for k, (load, late) in enumerate(((410, 0), (830, 0), (500, 0), (640, 0))):
            x.receive_now(answer(k, load, late))
        self.assertEqual(x.look(), ('VCE 83%', 'LATE 0'))
        self.assertEqual(x.look(wait=False), ('VCE 83%', 'LATE 0'))     # the knob is still turning
        self.assertEqual(x.look(), ('VCE --', 'LATE 0'))                # nobody has answered since
        for k in range(4):
            x.receive_now(answer(k, 1012 if k == 2 else 300, 5 if k == 2 else 0))
        self.assertEqual(x.look(), ('VCE 102%', 'LATE 5'))
        for k in range(4):
            x.receive_now(answer(k, 16383, 16383))
        self.assertEqual(x.look(), ('VCE 199%', 'LATE 99'))
        x.receive_now(answer(1, 999, 50), asked=False)                  # too late, the question was withdrawn
        self.assertEqual(x.look(), ('VCE --', 'LATE 0'))
        for k in range(4):                                              # the voices' count wraps
            x.receive_now(answer(k, 300, 1))
        self.assertEqual(x.look(), ('VCE 30%', 'LATE 8'))

    def test_left_half_is_the_main_chip(self):
        x = Main()
        self.assertEqual(x.look(KNOB_LEFT)[0][:4], 'CPU ')
        self.assertEqual(x.look(KNOB_RIGHT)[0][:4], 'VCE ')

    def test_picture_matches_the_mockup(self):
        x = Two(MAIN)
        x.write(VOICES + 2, struct.pack('<H', 825)), x.write(VOICES + 6, [15, 0, 15, 1])
        d = x.popup(lambda: x.knob('EG INT', KNOB_RIGHT, 1))
        self.assertEqual(T.shot(T.picture(d, T.scope())), PICTURE)

    def test_voices_without_the_meter(self):
        """Voice firmware without the meter, or a voice with no time left, doesn't answer. Korg's own questions must still get through."""
        x, q = Main(), []
        for _ in range(700):
            q += x.round()
        self.assertEqual(q, [(0, b'\x81\x0B')])
        self.assertEqual((x.read(BUSY, 1)[0], x.read(PORT + 0x548, 3)), (0, bytes(3)))
        x.write(ENDING, [2])                                            # voice 2's note has ended
        self.assertEqual(x.round(20)[0], (0, b'\x82\x67'))
        x.receive(bytes([0x81, 0x78, 0, 1, 2, 3, 4]))
        self.assertEqual((x.read(BUSY, 1)[0], x.read(ENDING, 1)[0]), (0, 0))
        self.assertEqual(x.look(), ('VCE FULL', 'LATE 0'))
        q = [d[0] for _, d in x.round(12000) if d[1] == 0x0B]
        self.assertEqual(q, [0x82, 0x84, 0x88, 0x81, 0x82][:len(q)])         # the others get their turn
        self.assertIn(len(q), (4, 5))

    def test_korgs_question_stays_open(self):
        """A voice without time doesn't answer Korg either. Ours has to wait, but the display tells."""
        x = Main()
        x.write(0x20015980 + 9, [1]), x.write(BUSY, [1])
        x.round(1900)
        self.assertEqual(x.look(), ('VCE --', 'LATE 0'))
        self.assertEqual([d for _, d in x.round(200) if d[1] == 0x0B], [])
        self.assertEqual(x.look(), ('VCE FULL', 'LATE 0'))

    def test_damaged_answer(self):
        """Korg's code gives the question up. The meter must not withdraw Korg's next one instead."""
        x = Main()
        x.first_question(), x.call(0x08029F88, 0, 0)                    # as the receiving task does then
        self.assertGreater(x.read(PAUSE, 1)[0], 5)                      # so Korg asks nothing for some rounds
        x.write(ENDING, [2])
        self.assertEqual(x.round(3), [])
        for _ in range(520):
            x.write(ENDING, [2]), x.write(BUSY, [0]), x.write(PORT + 0x548, [0, 0, 0]), x.write(PAUSE, [0, 0])
            q = [d for _, d in x.round()]
            if b'\x82\x67' in q:                                        # Korg's question stays open
                self.assertEqual((x.read(BUSY, 1)[0], x.read(PORT + 0x548, 2)), (1, b'\1\7'))
        self.assertEqual(x.look(), ('VCE --', 'LATE 0'))                # not FULL

    def test_late_answer_is_thrown_away(self):
        """It must not be taken for the answer to Korg's next question."""
        x, dropped = Main(), []
        x.first_question(), x.round(500)                                # no answer, withdrawn
        self.assertEqual(x.read(BUSY, 1)[0], 0)
        x.stub(0x08009D36, lambda e: dropped.append(1) or 0)
        x.round(5)
        self.assertEqual(len(dropped), 5)
        dropped.clear(), x.write(BUSY, [1])                             # but not while Korg waits for one
        x.round(5)
        self.assertEqual(dropped, [])

    def test_not_before_the_voices_are_ready(self):
        x = Main()
        x.write(READY, [7])
        self.assertEqual([d for _, d in x.round(300) if d[1] == 0x0B], [])
        x.write(READY, [15]), x.write(BUSY, [0]), x.write(PORT + 0x548, [0, 0, 0])      # Korg's own question was answered
        self.assertEqual([d for _, d in x.round(20)], [b'\x81\x0B'])
        x.receive(answer(0, 1, 0))
        x.write(READY, [3])                                             # the background tuning has two of them
        q = []
        for _ in range(130):
            q += [d for _, d in x.round() if d[1] == 0x0B]
            if not q:                                                   # Korg's own questions get their answers
                x.write(BUSY, [0]), x.write(PORT + 0x548, [0, 0, 0])
        self.assertEqual(q, [b'\x82\x0B'])

    def test_korgs_questions_and_answers(self):
        """All of Korg's answers leave the same behind as without the mod's hook."""
        out = []
        for image in (T.MAIN, MAIN):
            x, got = Main(image), []
            for d in (b'\x82\x78\0\1\2\3\4', b'\x82\x78\1\5\6\7\1', b'\x83\x7B\x21', b'\x80\x74', b'\x81\x7C\0\0'):
                x.write(ENDING, [15]), x.write(BUSY, [1]), x.write(READY, [0 if d[1] == 0x7B else 15])
                x.write(PORT + 0x500, d)
                x.call(0x08029F88, 0, PORT + 0x500)
                got.append((x.read(0x2000BDA0, 0xC0), x.read(0x20001408 + 0x2D0, 0x100)))
            out.append(got)
        self.assertEqual(*out)

    def test_only_planned_bytes(self):
        ok = {o for a in (xdfw.MARK + 12, xdfw.MAIN_SUM) for o in (a, a + 1)}
        for at, _, new in PLIST:
            ok |= set(range(at - 0x08000000, at - 0x08000000 + len(new)))
        self.assertEqual([i for i in range(len(MAIN)) if MAIN[i] != T.STOCK_MAIN[i] and i not in ok], [])
        self.assertNotIn(b'VCE ', T.MAIN)


class Together(unittest.TestCase):
    def test_from_voice_to_screen(self):
        x, chips = Main(), [Voice(VOICE, k) for k in range(4)]
        for c, taken in zip(chips, (9000, 12000, 20000, 11000)):
            for _ in range(520):
                c.audio()
        for n in range(920):
            if n == 460:                                                # each has answered once
                self.assertEqual(x.look(), ('VCE 0%', 'LATE 0'))
                for c, taken in zip(chips, (9000, 12000, 20000, 11000)):
                    c.audio(taken)
            for _, d in x.round():
                for c in chips:
                    c.bytes = b''
                    c.packet(d)
                    c.main_loop(9)
                    if c.bytes:
                        x.receive(c.bytes)
        self.assertEqual(x.look(), ('VCE 73%', 'LATE 0'))               # 20000 of 27648


if __name__ == '__main__':
    unittest.main()
