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
FAULT = 'This is a fault in the patcher'
with open(patch.LIST, encoding='utf-8') as _f:
    ENTRIES = json.load(_f)
DATA_FILE = os.path.join(os.path.dirname(patch.LIST), ENTRIES[0]['data'])
with open(DATA_FILE, encoding='utf-8') as _f:
    DATA = json.load(_f)
NAME, FIRST = DATA['output']['file'], DATA['version']


def two_versions(folder):
    """A list with the real version and a made-up second one, which differs only in its number"""
    second = copy.deepcopy(DATA)
    out = patching.make(STOCK, patching.from_json(DATA['main']), patching.from_json(DATA['voice']), (2, 90))
    second.update(version='2.90', output={'file': 'minilogue_xd_SYSTEM_ver0290.vsb', 'sha256': hashlib.sha256(out).hexdigest()})
    path = os.path.join(folder, 'versions.json')
    for name, d in (('first.json', DATA), ('second.json', second),
                    ('versions.json', [{**ENTRIES[0], 'data': 'first.json'},
                                       {'version': '2.90', 'title': 'Second', 'about': 'Made up.', 'data': 'second.json'}])):
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
            json.dump(d, f)
    return path, out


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
            code = patch.main([path, *(more or (self.out, '--version', FIRST))])
        with open(path, 'rb') as f:
            self.assertEqual(f.read(), content)                 # the input is never changed
        return code, text.getvalue()

    def refused(self, content, message, version=FIRST):
        code, text = self.run_it(content, self.out, '--version', version)
        self.assertEqual(code, 1, text)
        self.assertIn(message, text)
        self.assertEqual(os.listdir(self.out), [])


class RightFile(Case):
    def test_makes_the_tested_file(self):
        code, text = self.run_it()
        self.assertEqual(code, 0, text)
        self.assertNotIn('WARNING', text)
        with open(os.path.join(self.out, NAME), 'rb') as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), DATA['output']['sha256'])

    def test_warns_about_a_second_file(self):
        with open(os.path.join(self.out, 'other.VSB'), 'wb'):
            pass
        code, text = self.run_it(STOCK, os.path.join(self.out, 'mine.vsb'), '--version', FIRST)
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
        code, text = self.run_it(STOCK, os.path.join(self.out, 'no', 'x.vsb'), '--version', FIRST)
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
        self.refused(new, 'already patched, to version %s of this mod' % FIRST)

    def test_other_kinds(self):
        for d, m in ((b'', "isn't a minilogue xd firmware file"), (b'hello' * 99, "isn't a minilogue xd firmware file"),
                     (STOCK[:20], "isn't a minilogue xd firmware file"), (b'PK\3\4' + STOCK, 'This is a zip file. Extract it first'),
                     (bytes(4096) + b'koly' + bytes(508), 'This is a disk image'),
                     (STOCK[:16] + b'prologue\0\0\0\0' + STOCK[28:], 'not for the minilogue xd'),
                     (STOCK[:16] + b'minilogue\0\0\0' + STOCK[28:], 'not for the minilogue xd')):
            self.refused(d, m)

    def test_missing_file_and_no_arguments(self):
        for a, code, m in (([os.path.join(self.dir, 'none'), '--version', FIRST], 1, "can't read"),
                           ([self.dir, '--version', FIRST], 1, "can't read"),
                           ([], 2, 'KORG_FILE'), (['-h'], 2, 'KORG_FILE'), (['a', '--version'], 2, 'KORG_FILE'),
                           (['a', '--other'], 2, 'KORG_FILE'), (['a', '--list'], 2, 'KORG_FILE'), (['a', 'b', 'c'], 2, 'KORG_FILE')):
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(patch.main(a), code)
            self.assertIn(m, text.getvalue())


class Versions(Case):
    def test_only_one(self):
        """No question while there's nothing to choose. Naming it works too, and a wrong one is refused."""
        path, _ = two_versions(self.dir)
        with open(path, encoding='utf-8') as f:
            one = json.load(f)[:1]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(one, f)
        with mock.patch.object(patch, 'LIST', path):
            self.only_one()

    def only_one(self):
        code, text = self.run_it(STOCK, self.out)
        self.assertEqual((code, os.listdir(self.out)), (0, [NAME]), text)
        os.remove(os.path.join(self.out, NAME))
        code, text = self.run_it(STOCK, '--version', FIRST, self.out)
        self.assertEqual((code, os.listdir(self.out)), (0, [NAME]), text)
        code, text = self.run_it(STOCK, self.out, '--version', '2.16')
        self.assertEqual(code, 2)
        self.assertIn("there's no version 2.16", text)

    def test_two(self):
        path, second = two_versions(self.dir)
        with mock.patch.object(patch, 'LIST', path):
            code, text = self.run_it(STOCK, self.out)           # never guesses
            self.assertEqual((code, os.listdir(self.out)), (2, []), text)
            for m in ('choose a version', FIRST, '2.90  Second. Made up.', '--version ' + FIRST):
                self.assertIn(m, text)
            code, text = self.run_it(STOCK, self.out, '--version', FIRST)
            self.assertEqual((code, os.listdir(self.out)), (0, [NAME]), text)
            with open(os.path.join(self.out, NAME), 'rb') as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), DATA['output']['sha256'])
            os.remove(os.path.join(self.out, NAME))
            code, text = self.run_it(STOCK, '--version', '2.90', self.out)
            self.assertEqual((code, os.listdir(self.out)), (0, ['minilogue_xd_SYSTEM_ver0290.vsb']), text)
            with open(os.path.join(self.out, 'minilogue_xd_SYSTEM_ver0290.vsb'), 'rb') as f:
                self.assertEqual(f.read(), second)
            os.remove(os.path.join(self.out, 'minilogue_xd_SYSTEM_ver0290.vsb'))
            code, text = self.run_it(second, self.out, '--version', FIRST)     # the other version's file
            self.assertEqual((code, os.listdir(self.out)), (1, []), text)
            self.assertIn('already patched, to version 2.90', text)

    def test_list(self):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            self.assertEqual(patch.main(['--list']), 0)
        self.assertIn(FIRST + '  ' + ENTRIES[0]['title'], text.getvalue())

    def test_bad_list(self):
        path, _ = two_versions(self.dir)
        with open(path, encoding='utf-8') as f:
            good = json.load(f)
        for bad in BAD_LISTS(good):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(bad)
            with mock.patch.object(patch, 'LIST', path):
                self.refused(STOCK, 'the list of versions is damaged or missing')


def BAD_LISTS(good):
    a, b = good
    return ['[', 'null', '[]', '{}', json.dumps([{**a, 'version': '2.20'}]), json.dumps([a, a]), json.dumps([{**a, 'about': ''}]),
            json.dumps([{k: v for k, v in a.items() if k != 'title'}]), json.dumps([{**a, 'data': '../first.json'}]), json.dumps([a, 'x'])]


class PatchData(Case):
    @unittest.skipIf(None in (build_mod.TESTED['basic'], build_mod.TESTED['plus']), 'the source is ahead of the published patches until it was tested on a Module')
    def test_is_up_to_date(self):
        """Both versions are on offer, and their data is what the source gives. If not: build_mod.py KORG_FILE --data,
        and once more with --plus"""
        self.assertEqual([e['version'] for e in ENTRIES], ['%d.%02d' % build_mod.BUILDS[k]['version'] for k in ('basic', 'plus')])
        for e, kind in zip(ENTRIES, ('basic', 'plus')):
            name = os.path.join(os.path.dirname(patch.LIST), e['data'])
            with open(name, encoding='utf-8') as f:
                data = json.load(f)
            self.assertEqual(data['source_sha256'], build_mod.source_hash())
            vsb, plist, vlist = build_mod.build(STOCK, kind=kind)
            self.assertEqual(json.loads(json.dumps(build_mod.patch_data(vsb, plist, vlist, kind))), data)
            self.assertEqual(data['output']['sha256'], build_mod.TESTED[kind])
            d = patching.load(name)
            self.assertEqual((d['changes']['main'], d['changes']['voice']), (plist, vlist))

    def test_both_with_the_patcher(self):
        """Every version on offer, made as a user makes it"""
        for e in ENTRIES:
            code, text = self.run_it(STOCK, self.out, '--version', e['version'])
            self.assertEqual(code, 0, text)
            self.assertIn('System %s' % e['version'], text)

    def broken(self, edit, message):
        d = copy.deepcopy(DATA)
        d = edit(d) or d
        with open(os.path.join(self.dir, 'data.json'), 'w') as f:
            f.write(d if isinstance(d, str) else json.dumps(d))
        path = os.path.join(self.dir, 'versions.json')
        version = d['version'] if isinstance(d, dict) else FIRST
        with open(path, 'w') as f:
            json.dump([{**ENTRIES[0], 'version': version, 'data': 'data.json'}], f)
        with mock.patch.object(patch, 'LIST', path):
            self.refused(STOCK, message, version)
            self.refused(STOCK, FAULT, version)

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
