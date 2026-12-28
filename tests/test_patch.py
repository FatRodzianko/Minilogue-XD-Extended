"""tools/patch.py: the right file gives the tested one, and everything else gives a message and no file."""
import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, stock  # noqa: E402
import build_mod  # noqa: E402
import patch  # noqa: E402
import patching  # noqa: E402
import sqez  # noqa: E402
import xdfw  # noqa: E402

STOCK = stock()
NAME = 'minilogue_xd_SYSTEM_ver0216.vsb'
FAULT = 'This is a fault in the patcher'
with open(patch.DATA, encoding='utf-8') as _f:
    DATA = json.load(_f)


def changed(at, b=None):
    d = bytearray(STOCK)
    d[at] = d[at] ^ 1 if b is None else b
    return bytes(d)


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.out = os.path.join(self.dir, 'out')
        os.mkdir(self.out)

    def run_it(self, content=STOCK, *more):
        path = os.path.join(self.dir, 'input')
        with open(path, 'wb') as f:
            f.write(content)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = patch.main([path, *(more or (self.out,))])
        with open(path, 'rb') as f:
            self.assertEqual(f.read(), content)                 # the input is never changed
        return code, text.getvalue()

    def refused(self, content, message):
        code, text = self.run_it(content)
        self.assertEqual(code, 1, text)
        self.assertIn(message, text)
        self.assertEqual(os.listdir(self.out), [])


class RightFile(Case):
    def test_makes_the_tested_file(self):
        code, text = self.run_it()
        self.assertEqual(code, 0, text)
        self.assertNotIn('WARNING', text)
        with open(os.path.join(self.out, NAME), 'rb') as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), build_mod.TESTED[False])

    def test_warns_about_a_second_file(self):
        with open(os.path.join(self.out, 'other.VSB'), 'wb'):
            pass
        code, text = self.run_it(STOCK, os.path.join(self.out, 'mine.vsb'))
        self.assertEqual(code, 0, text)
        self.assertIn('WARNING: this folder also holds other.VSB', text)
        self.assertEqual(sorted(os.listdir(self.out)), ['mine.vsb', 'other.VSB'])

    def test_never_overwrites(self):
        with open(os.path.join(self.out, NAME), 'wb') as f:
            f.write(b'mine')
        code, text = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn('already exists', text)
        with open(os.path.join(self.out, NAME), 'rb') as f:
            self.assertEqual(f.read(), b'mine')

    def test_folder_that_does_not_exist(self):
        code, text = self.run_it(STOCK, os.path.join(self.out, 'no', 'x.vsb'))
        self.assertEqual(code, 1)
        self.assertIn("can't write", text)


class WrongFile(Case):
    def test_one_changed_byte(self):
        for at in (0x30, 0x100, 0x100 + 0x9000, 0x100 + 0x42044, 0x100 + 0x90000, len(STOCK) - 1):
            with self.subTest(hex(at)):
                self.refused(changed(at), "isn't Korg's original")

    def test_size(self):
        for d in (STOCK[:-1], STOCK[:5000], STOCK[:0x2C], STOCK + b'\0'):
            self.refused(d, 'incomplete or damaged')

    def test_other_versions(self):
        for v, m in (((2, 1), 'This is version 2.01. The patch only fits 2.10. Download'),
                     ((1, 11), 'This is version 1.11. The patch only fits 2.10. Download'),
                     ((2, 11), 'This is version 2.11.'), ((3, 0), 'This is version 3.00.')):
            d = xdfw.with_version(STOCK, *v)
            self.refused(d, m)
            if v > (2, 10):
                self.refused(d, "doesn't support it yet")
        self.refused(xdfw.with_version(STOCK, 2, 11)[:9999], 'This is version 2.11.')

    def test_already_patched(self):
        self.run_it()
        with open(os.path.join(self.out, NAME), 'rb') as f:
            new = f.read()
        os.remove(os.path.join(self.out, NAME))
        self.refused(new, 'already patched')

    def test_other_kinds(self):
        for d, m in ((b'', "isn't a minilogue xd firmware file"), (b'hello' * 99, "isn't a minilogue xd firmware file"),
                     (STOCK[:20], "isn't a minilogue xd firmware file"), (b'PK\3\4' + STOCK, 'This is a zip file. Extract it first'),
                     (bytes(4096) + b'koly' + bytes(508), 'This is a disk image'),
                     (STOCK[:16] + b'prologue\0\0\0\0' + STOCK[28:], 'not for the minilogue xd'),
                     (STOCK[:16] + b'minilogue\0\0\0' + STOCK[28:], 'not for the minilogue xd')):
            self.refused(d, m)

    def test_missing_file_and_no_arguments(self):
        for a, code, m in (([os.path.join(self.dir, 'none')], 1, "can't read"), ([self.dir], 1, "can't read"),
                           ([], 2, 'KORG_FILE'), (['-h'], 2, 'KORG_FILE'), (['a', 'b', 'c'], 2, 'KORG_FILE')):
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(patch.main(a), code)
            self.assertIn(m, text.getvalue())


class PatchData(Case):
    def test_is_up_to_date(self):
        """The data in the repository is what the source gives. If not: build_mod.py KORG_FILE --data"""
        self.assertEqual(DATA['source_sha256'], build_mod.source_hash())
        vsb, plist, vlist = build_mod.build(STOCK)
        self.assertEqual(json.loads(json.dumps(build_mod.patch_data(vsb, plist, vlist))), DATA)
        self.assertEqual(DATA['output']['sha256'], build_mod.TESTED[False])
        d = patching.load(patch.DATA)
        self.assertEqual((d['changes']['main'], d['changes']['voice']), (plist, vlist))

    def broken(self, edit, message):
        d = copy.deepcopy(DATA)
        d = edit(d) or d
        path = os.path.join(self.dir, 'data.json')
        with open(path, 'w') as f:
            f.write(d if isinstance(d, str) else json.dumps(d))
        with mock.patch.object(patch, 'DATA', path):
            self.refused(STOCK, message)
            self.refused(STOCK, FAULT)

    def test_unusable(self):
        self.broken(lambda d: '{"format": 1', 'damaged or missing')
        self.broken(lambda d: '[]', 'damaged or missing')
        self.broken(lambda d: d.pop('voice') and None, 'damaged or missing')
        self.broken(lambda d: d.update(format=2), 'format 2')
        self.broken(lambda d: d['main'][0].update(new='xyz'), 'damaged or missing')

    def test_wrong_place(self):
        self.broken(lambda d: d['main'][3].update(old='00000000'), 'unexpected bytes at 08045fb6')
        self.broken(lambda d: d['voice'][3].update(old='00000000'), 'unexpected bytes at')
        self.broken(lambda d: d['main'][3].update(new='00'), 'not allowed')                     # other length
        self.broken(lambda d: d['main'][3].update(at='08007ffe'), 'not allowed')                # bootloader
        self.broken(lambda d: d['main'][3].update(at='0807fbfe'), 'not allowed')                # past the gap
        self.broken(lambda d: d['voice'][3].update(at='0800f000'), 'not allowed')               # user oscillators
        self.broken(lambda d: d['voice'][3].update(at='0801fffe'), 'not allowed')               # past the end
        self.broken(lambda d: d['main'].append(d['main'][3]), 'not allowed')                    # twice

    def test_other_result(self):
        self.broken(lambda d: d['main'][3].update(new='00000000'), "isn't the tested file")

    def test_missing_change(self):
        self.broken(lambda d: d['voice'].pop(0) and None, "isn't the tested file")

    def test_other_version(self):
        self.broken(lambda d: d.update(version='2.17'), "isn't the tested file")


class Faults(Case):
    """Mistakes planted in the patcher's own steps"""

    def planted(self, where, name, new, message):
        with mock.patch.object(where, name, new):
            self.refused(STOCK, message)
            self.refused(STOCK, FAULT)

    def test_unpacking(self):
        self.planted(sqez, 'crc16', lambda d: 0, 'CRC mismatch')

    def test_packing(self):
        real, voice = sqez.pack, xdfw.check(STOCK)['voice']

        def bad(d):                                             # the stock voice image instead of the new one
            return real(voice if len(d) == len(voice) else d)
        self.planted(sqez, 'pack', bad, 'came out wrong')

    def test_sums(self):
        self.planted(xdfw, '_balance', lambda *a: None, 'sum is not zero')

    def test_something_else_changed(self):
        real = xdfw.build

        def bad(head, main, *a):
            m = bytearray(main)
            m[0x100] ^= 1
            return real(head, bytes(m), *a)
        self.planted(xdfw, 'build', bad, 'something else changed')

    def test_crash(self):
        self.planted(xdfw, 'with_version', lambda *a: 1 / 0, 'ZeroDivisionError')

    def test_disk_full(self):
        real = open

        def full(path, mode='r', *a, **k):
            f = real(path, mode, *a, **k)
            if mode == 'xb':
                f.write(b'part')

                def fail(_):
                    raise OSError(28, 'No space left on device')
                m = mock.MagicMock()
                m.__enter__.return_value.write = fail
                m.__exit__.side_effect = lambda *_: f.close()
                return m
            return f
        with mock.patch('builtins.open', full):
            code, text = self.run_it()
        self.assertEqual((code, os.listdir(self.out)), (1, []), text)
        self.assertIn('No space left', text)


if __name__ == '__main__':
    unittest.main()
