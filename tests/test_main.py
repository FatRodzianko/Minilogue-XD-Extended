"""Program load, save and the panel controls, run through Korg's main-chip code.

stock_baseline.json records what stock 2.10 does. With XD_IMAGE set to another 512 KB main
image, the same tests show what a mod changes. Record again only from stock:
  python -I test_main.py --record
"""
import hashlib
import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, stock  # noqa: E402
import xdfw  # noqa: E402
from xd import KNOB, SPARE, SWITCH, Xd  # noqa: E402

VSB = stock()
STOCK_MAIN = xdfw.split(VSB)[1][:xdfw.MAIN]
PROGS = xdfw.check(VSB)['progs']
BASE = os.path.join(HERE, 'stock_baseline.json')
IMAGE = STOCK_MAIN
if os.environ.get('XD_IMAGE'):
    with open(os.environ['XD_IMAGE'], 'rb') as _f:
        IMAGE = _f.read()
N = 200


def program(n):
    return PROGS[n * 1024:n * 1024 + 1024]


def digest(packets):
    return hashlib.sha256(repr(packets).encode()).hexdigest()[:16]


def controls(x):
    """Every switch position and five knob positions, with and without SHIFT, from a fixed start."""
    out = {}
    for shift in (0, 1):
        for name in SWITCH:
            for v in (1, 0, 2, 1):
                x.load(program(0))
                x.switch(name, (v + 1) % 3, shift)
                out['%s%s=%d' % ('SHIFT+' * shift, name, v)] = x.switch(name, v, shift)
        for name in KNOB:
            x.load(program(0))
            for raw in (0x1000, 0, 0x1FFF, 0x2000, 0x3000, 0x3FFF):
                out['%s%s@%04x' % ('SHIFT+' * shift, name, raw)] = x.knob(name, raw, shift)
    return json.loads(json.dumps(out))


def observe(image):
    x = Xd(image)
    r = {'load packets': [], 'loaded': []}
    for n in range(N):
        r['load packets'].append(digest(x.load(program(n))))
        r['loaded'].append(hashlib.sha256(x.working()).hexdigest()[:16])
    r['init packets'] = digest(x.init_program())
    r['init'] = hashlib.sha256(x.working()).hexdigest()[:16]
    r['controls'] = controls(x)
    return r


class Baseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(BASE) as f:
            cls.want = json.load(f)
        cls.got = observe(IMAGE)

    def same(self, key):
        self.assertEqual(self.got[key], self.want[key])

    def test_load_all_200(self):
        self.same('load packets')
        self.same('loaded')

    def test_init_program(self):
        self.same('init packets')
        self.same('init')

    def test_controls(self):
        self.assertEqual(self.got['controls'].keys(), self.want['controls'].keys())
        for k, v in self.want['controls'].items():
            with self.subTest(k):
                self.assertEqual(self.got['controls'][k], v)

    def test_decay_also_sends_release(self):
        """Stock fact the EG design rests on: release (0x37) always copies decay (0x35)."""
        packets = [bytes.fromhex(d) for _, d in self.got['controls']['EG DECAY@3000'][1]]
        self.assertEqual([p[1] for p in packets], [0x35, 0x37])
        self.assertEqual(packets[0][2:], packets[1][2:])


class Storage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x = Xd(IMAGE)

    def tearDown(self):
        self.assertEqual(self.x.flash_errors, [])

    def test_write_and_reload_all_200(self):
        x, r = self.x, random.Random(4)
        # Loading converts older programs: a version byte, the sequence mark and two end bytes.
        allowed = {0x9B, 0xA1, 0xA2, 0xA3, 0x3FE, 0x3FF}
        saved = {}
        for n in range(N):
            x.load(program(n))
            w = x.working()
            p = bytearray(program(n))
            p[4:16] = bytes(p[4:16]).rstrip(b' \0').ljust(12, b'\0')   # stock trims the name
            changed = {i for i in range(1024) if w[i] != p[i]}
            self.assertLessEqual(changed, allowed, n)
            slot = n * 2 + r.randrange(2)
            self.assertEqual(x.write_program(slot), 1)
            saved[slot] = w
        for slot, w in saved.items():
            self.assertEqual(x.read_slot(slot), w, slot)
            x.load(x.read_slot(slot))
            self.assertEqual(x.working(), w, slot)

    def test_receive_keeps_neighbors_and_edit(self):
        x = self.x
        for n in range(8, 12):
            x.load(program(n))
            x.write_program(n)
        before = [x.read_slot(n) for n in range(8, 12)]
        x.load(program(50))
        w = x.working()
        self.assertEqual(x.receive_program(program(99), 10), 1)
        self.assertEqual(x.working(), w)
        self.assertEqual(x.read_slot(10), program(99))
        for n in (8, 9, 11):
            self.assertEqual(x.read_slot(n), before[n - 8])

    def test_spare_motion_bits(self):
        """The planned storage: unused in every factory program, kept by load, WRITE and receive."""
        x, r = self.x, random.Random(5)
        self.assertFalse(any(program(n)[o] & 0xFC for n in range(N) for o in SPARE))
        for n in (0, 92, 150):
            p = bytearray(program(n))
            plain = x.load(bytes(p))
            for o in SPARE:
                p[o] |= r.randrange(64) << 2
            self.assertEqual(x.load(bytes(p)), plain)     # the voices get exactly the same
            for o in SPARE:
                self.assertEqual(x.working()[o], p[o])
            x.write_program(300 + n)
            self.assertEqual([x.read_slot(300 + n)[o] for o in SPARE], [p[o] for o in SPARE])
            x.receive_program(bytes(p), 400)
            self.assertEqual(x.read_slot(400), bytes(p))

    def test_damaged_program_becomes_init(self):
        x = self.x
        x.load(b'\xFF' * 1024)
        self.assertEqual(x.working()[4:16], b'Init Program')


if __name__ == '__main__':
    if sys.argv[1:] == ['--record']:
        with open(BASE, 'w', newline='\n') as f:
            json.dump(observe(STOCK_MAIN), f, indent=0)
        print('recorded stock 2.10')
    else:
        unittest.main()
