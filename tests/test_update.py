"""Korg's voice update ([13] + [REC] + [REST] at power-on), run on the mod's update file."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import stock  # noqa: E402
import test_mod as T  # noqa: E402
import xdfw  # noqa: E402
from screen import Screen  # noqa: E402


class Updating(Screen):
    """The voice chips are replaced by ones that accept everything. What they get is kept."""

    def __init__(self, vsb):
        block = xdfw.split(vsb)[1]
        super().__init__(block[:xdfw.MAIN])
        at = self.u32(self.u32(0x08027C1C))                     # RAM copy of the separate flash chip
        assert at == 0xC0000000, hex(at)
        self.write(at, block[0x80000:])
        self.sent, self.erased, self.texts = [], [], []
        everyone = lambda e: e.args()[0]
        for a in (0x080279E0, 0x080282A0):                       # wait for answers: all voices answer
            self.stub(a, everyone)
        self.stub(0x08028268, lambda e: self.sent.append(('bytes', e.args()[0], e.read(*e.args()[1:3]))) or 0)
        self.stub(0x0802818C, lambda e: self.sent.append(('one', e.args()[0], e.read(*e.args()[1:3]))) or 0)
        self.stub(0x08028308, lambda e: self.sent.append(('image', e.args()[0], e.read(*e.args()[1:3]))) or e.args()[0])
        self.stub(0x08027CA0, lambda e: self.texts.append(e.read(e.args()[0], 20).split(b'\0')[0].decode()) or 0)
        self.stub(0x080280E4, lambda e: 1)                       # starts the sending tasks
        for a in (0x08008E7C, 0x08029058, 0x0802905A, 0x080290D8, 0x08028390, 0x080283BE, 0x08027C28, 0x0800FFD0):
            self.stub(a, lambda e: 0)
        self.limit = 60_000_000


class VoiceUpdate(unittest.TestCase):
    def run_it(self, vsb):
        x = Updating(vsb)
        self.ok = x.call(0x080289A4)
        return x

    def test_sends_the_new_voice_image(self):
        for vsb, version in ((T.VSB, b'\1\6'), (stock(), b'\1\2')):
            x = self.run_it(vsb)
            voice = xdfw.check(vsb)['voice']
            image = b''.join(d for k, m, d in x.sent if k == 'image')
            self.assertEqual({m for k, m, _ in x.sent if k == 'image'}, {15})
            self.assertEqual(x.texts[-1], 'Update complete!')
            self.assertEqual(len(image), -(-len(voice) // 4096) * 4096)
            self.assertEqual(image[:len(voice)], voice)
            self.assertIn(version, (image[0x1FC:0x1FE], image[0x1FC:0x1FE][::-1]))
        self.assertTrue(self.ok)

    def test_only_the_image_differs_from_stock(self):
        a, b = [[(k, m, d) for k, m, d in self.run_it(v).sent if k != 'image'] for v in (stock(), T.VSB)]
        self.assertGreater(len(a), 5)
        self.assertEqual(a, b)

    def test_damaged_file_erases_nothing(self):
        """Damage in the packed image is found before the first byte goes out."""
        v = bytearray(T.VSB)
        v[0x100 + 0x80030 + 0x4000] ^= 0x10
        x = self.run_it(bytes(v))
        self.assertEqual((self.ok, x.sent), (0, []))


if __name__ == '__main__':
    unittest.main()
