"""web/patcher.js must do exactly what the Python patcher does. Needs Node.js."""
import copy
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, stock  # noqa: E402
import build_mod  # noqa: E402
import patch  # noqa: E402
import patching  # noqa: E402
import sqez  # noqa: E402
import xdfw  # noqa: E402

STOCK = stock()
with open(patch.DATA, encoding='utf-8') as _f:
    DATA = json.load(_f)


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.n = 0

    def write(self, content):
        self.n += 1
        path = os.path.join(self.dir, str(self.n))
        with open(path, 'wb') as f:
            f.write(content)
        return path

    def js(self, jobs, script=os.path.join(ROOT, 'web', 'patcher.js')):
        node = shutil.which('node')
        self.assertTrue(node, 'the web tests need Node.js')
        p = subprocess.run([node, os.path.join(ROOT, 'tests', 'web.js'), script], text=True, encoding='utf-8',
                           input=''.join(json.dumps(j) + '\n' for j in jobs), capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = [json.loads(x) for x in p.stdout.splitlines()]
        self.assertEqual(len(out), len(jobs))
        self.assertTrue(all(r['untouched'] for r in out))
        return out


class Same(Case):
    def test_makes_the_tested_file(self):
        out = os.path.join(self.dir, 'out')
        self.assertTrue(self.js([{'do': 'patch', 'input': self.write(STOCK), 'data': patch.DATA, 'out': out}])[0].get('ok'))
        with open(out, 'rb') as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), build_mod.TESTED[False])

    def test_same_message_for_every_file(self):
        def flip(at):
            return STOCK[:at] + bytes([STOCK[at] ^ 1]) + STOCK[at + 1:]
        data = patching.load(patch.DATA)
        new = patching.patch(STOCK, data)
        cases = [STOCK, new, new[:-1], b'', b'x', b'hello' * 99, STOCK[:4], STOCK[:20], STOCK[:0x2B], STOCK[:0x2C], STOCK[:-1],
                 STOCK + b'\0', b'PK\3\4' + STOCK, bytes(4096) + b'koly' + bytes(508), b'koly' + bytes(508), b'koly' + bytes(300),
                 STOCK[:16] + b'prologue\0\0\0\0' + STOCK[28:], STOCK[:16] + b'minilogue\0\0\0' + STOCK[28:],
                 STOCK[:28] + b'\0x\0\0' + STOCK[32:]]
        cases += [flip(a) for a in (0x30, 0x100, 0x9100, 0x90100, len(STOCK) - 1)]
        cases += [xdfw.with_version(STOCK, *v) for v in ((2, 9), (2, 1), (1, 99), (0, 0), (2, 11), (2, 16), (3, 0), (9, 99))]
        got = self.js([{'do': 'identify', 'input': self.write(c), 'data': patch.DATA} for c in cases])
        seen = set()
        for c, r in zip(cases, got):
            try:
                patching.identify(c, data)
                want = {'ok': True}
            except patching.WrongFile as e:
                want = {'kind': 'WrongFile', 'message': str(e)}
            r.pop('untouched')
            self.assertEqual(r, want)
            seen.add(re.sub(r'\d\.\d\d\. ', '', want.get('message', '')))
        self.assertEqual(len(seen), 10)                         # every message, and the right file

    def test_packs_like_python(self):
        rnd = random.Random(1)
        voice = xdfw.check(STOCK)['voice']
        cases = [b'\0', b'ab', b'a' * 5000, bytes(range(256)) * 40, rnd.randbytes(20000), bytes(rnd.choices(b'abcd', k=30000)),
                 bytes(rnd.choices(range(256), [1 / (i + 1) ** 3 for i in range(256)], k=40000)), voice[:50000], voice]
        jobs = [{'do': 'pack', 'input': self.write(c), 'out': os.path.join(self.dir, 'p%d' % i)} for i, c in enumerate(cases)]
        for c, j, r in zip(cases, jobs, self.js(jobs)):
            self.assertTrue(r.get('ok'), r)
            with open(j['out'], 'rb') as f:
                self.assertEqual(f.read(), sqez.pack(c))


class Faults(Case):
    def test_bad_data(self):
        """A damaged data file never gives a firmware file"""
        def d(f):
            x = copy.deepcopy(DATA)
            f(x)
            return json.dumps(x)
        no, other = 'not allowed', "isn't the tested file"
        cases = [('{"format": 1', 'damaged or missing'), ('[]', 'format undefined'), ('null', 'damaged or missing'),
                 (d(lambda x: x.pop('voice')), 'damaged or missing'), (d(lambda x: x.update(format=2)), 'format 2'),
                 (d(lambda x: x.update(version='2')), 'damaged or missing'),
                 (d(lambda x: x['main'][0].update(new='xyz')), 'damaged or missing'),
                 (d(lambda x: x['main'][3].update(old='00000000')), 'unexpected bytes at 08045fb6'),
                 (d(lambda x: x['voice'][3].update(old='00000000')), 'unexpected bytes at'),
                 (d(lambda x: x['main'][3].update(new='00')), no), (d(lambda x: x['main'][3].update(at='08007ffe')), no),
                 (d(lambda x: x['main'][3].update(at='0807fbfe')), no), (d(lambda x: x['voice'][3].update(at='0800f000')), no),
                 (d(lambda x: x['voice'][3].update(at='0801fffe')), no), (d(lambda x: x['main'].append(x['main'][3])), no),
                 (d(lambda x: x['main'][3].update(new='00000000')), other), (d(lambda x: x['voice'].pop(0)), other),
                 (d(lambda x: x.update(version='2.17')), other)]
        got = self.js([{'do': 'patch', 'input': self.write(STOCK), 'data': self.write(c.encode()),
                        'out': os.path.join(self.dir, 'never')} for c, _ in cases])
        for (c, m), r in zip(cases, got):
            self.assertEqual(r.get('kind'), 'PatchError', r)
            self.assertIn(m, r['message'])
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'never')))

    def test_mistakes_in_the_patcher(self):
        with open(os.path.join(ROOT, 'web', 'patcher.js'), encoding='utf-8') as f:
            s = f.read()
        for a, b in (('balance(body, 0, MAIN, MAIN_SUM);', ''), ('balance(body, MAIN, BODY, EXT_SUM);', ''),
                     ('size + 4 - MAIN);', 'size - MAIN);'), ('body.fill(0xff, at);', ''), ('BUFSIZ = 16384', 'BUFSIZ = 8192'),
                     ('0xa001', '0xa003'), ('out.set(data.number, 0x2a);', ''), ('(i - 3) & 3', '(i - 2) & 3')):
            self.assertEqual(s.count(a), 1, a)
            script = os.path.join(self.dir, 'patcher.mjs')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(s.replace(a, b))
            out = os.path.join(self.dir, 'never')
            r = self.js([{'do': 'patch', 'input': self.write(STOCK), 'data': patch.DATA, 'out': out}], script)[0]
            self.assertNotIn('ok', r, a)
            self.assertFalse(os.path.exists(out))


if __name__ == '__main__':
    unittest.main()
