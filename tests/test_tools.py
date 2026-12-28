"""The packer and the update-file tool. Changed data is also unpacked by Korg's own code."""
import hashlib
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import STOCK_SHA256, stock
import sqez
import xdfw
from mainchip import FLASH, Main

VSB = stock()
HEAD, BODY = xdfw.split(VSB)
S = xdfw.check(VSB)


def rebuild(**change):
    p = dict(head=HEAD, main=BODY[:xdfw.MAIN], ext=BODY[xdfw.MAIN:],
             voice=S['voice'], progs=S['progs'], panel=S['panel'])
    p.update(change)
    return xdfw.build(**p)


class KorgUnpacker:
    """Korg's unpacker from the main firmware (0x08027262 opens, 0x080272C0 reads a piece)."""

    def __init__(self):
        self.m = Main(BODY[:xdfw.MAIN], limit=20_000_000)

    def run(self, blob):
        m, src = self.m, 0xC0400000
        m.write(src, blob + bytes(64))
        ctx, a, b = 0x20016000, 0x2001F800, 0x2001F810
        m.write(ctx, bytes(0x8000))
        m.call(0x08027262, ctx, src)
        out, n = b'', struct.unpack_from('<I', blob, 8)[0]
        while len(out) < n:
            r = m.call(0x080272C0, ctx, a, b)
            size = struct.unpack('<H', m.read(b, 2))[0]
            if not r or not size:
                break
            out += m.read(m.u32(a), size)
        return out


class Packer(unittest.TestCase):
    def test_packs_like_korg(self):
        for name, o, data in (('panel', xdfw.PANEL, S['panel']),
                              ('voice', xdfw.ext_table(BODY)[0], S['voice']),
                              ('programs', xdfw.ext_table(BODY)[2], S['progs'])):
            with self.subTest(name):
                self.assertEqual(sqez.pack(data), xdfw.blob_at(BODY, o))

    def test_korg_code_unpacks_our_output(self):
        r = random.Random(1)
        v = bytearray(S['voice'])
        v[0x1F000:0x1F000 + 1500] = r.randbytes(1500)      # about the size of the planned code
        cases = {'one byte': b'x', 'two bytes': b'ab', 'same byte': b'\0' * 70000,
                 'random': r.randbytes(40000), 'few symbols': bytes(r.choices(b'abc', k=50000)),
                 'far repeats': (r.randbytes(8000) * 6)[:45000], 'changed voice': bytes(v),
                 'stock voice': S['voice']}
        for i in range(12):
            n = r.randrange(1, 9000)
            cases['mixed %d' % i] = b''.join(
                r.randbytes(r.randrange(1, 40)) * r.randrange(1, 30) for _ in range(40))[:n]
        k = KorgUnpacker()
        for name, data in cases.items():
            with self.subTest(name):
                blob = sqez.pack(data)
                self.assertEqual(sqez.unpack(blob), data)
                self.assertEqual(k.run(blob), data)

    def test_damage_is_caught(self):
        blob = bytearray(xdfw.blob_at(BODY, xdfw.PANEL))
        blob[5000] ^= 1
        with self.assertRaises(Exception):
            sqez.unpack(bytes(blob))


class UpdateFile(unittest.TestCase):
    def test_source_is_stock(self):
        self.assertEqual(hashlib.sha256(VSB).hexdigest(), STOCK_SHA256)

    def test_unchanged_repack_is_identical(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, 'x')
            xdfw.unpack_to(VSB, d)
            self.assertEqual(xdfw.repack_from(d), VSB)

    def test_changed_voice(self):
        """A larger voice image moves the programs, and both can still be found and unpacked."""
        v = bytearray(S['voice'])
        v[0x1F000:0x1F000 + 1500] = random.Random(2).randbytes(1500)
        out = rebuild(voice=bytes(v))
        got = xdfw.check(out)
        self.assertEqual(got['voice'], bytes(v))
        self.assertEqual(got['progs'], S['progs'])
        body = xdfw.split(out)[1]
        self.assertNotEqual(xdfw.ext_table(body)[2], xdfw.ext_table(BODY)[2])
        moved = [i for i in range(xdfw.MAIN) if body[i] != BODY[i]]
        self.assertEqual(moved, [])                       # the main chip's half is untouched

    def test_changed_main_keeps_sum(self):
        m = bytearray(BODY[:xdfw.MAIN])
        m[0x7B000:0x7B010] = bytes(range(16))
        body = xdfw.split(rebuild(main=bytes(m)))[1]
        self.assertEqual(xdfw.wsum(body[:xdfw.MAIN]), 0)
        diff = {i for i in range(xdfw.BODY) if body[i] != BODY[i]}
        self.assertLessEqual(diff, set(range(0x7B000, 0x7B010)) | {0x7FD00, 0x7FD01})

    def test_refusals(self):
        with self.assertRaises(xdfw.FirmwareError):       # too big for the external flash
            rebuild(voice=random.Random(3).randbytes(0x20000))
        with self.assertRaises(xdfw.FirmwareError):
            rebuild(panel=S['panel'][:-1] + b'\x01')
        bad = bytearray(VSB)
        bad[0x100 + 0x9000] ^= 1
        with self.assertRaises(xdfw.FirmwareError):
            xdfw.check(bytes(bad))
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, 'x')
            xdfw.unpack_to(VSB, d)
            p = os.path.join(d, 'main.bin')
            with open(p, 'r+b') as f:                     # change a byte of the bootloader
                f.seek(0x100)
                f.write(bytes([BODY[0x100] ^ 1]))
            with self.assertRaises(xdfw.FirmwareError):
                xdfw.repack_from(d)


if __name__ == '__main__':
    unittest.main()
