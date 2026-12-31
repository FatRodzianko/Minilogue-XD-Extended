"""Runs every test, at most 4 at a time, each in its own process. Exit code 0 means all passed.

Needs the packages unicorn and capstone, the Arm GNU toolchain, and Korg's 2.10 file in XD_VSB."""
import glob
import importlib.util
import os
import pickle
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))


def jobs():
    """One job per test where they're independent and slow, one per class elsewhere."""
    for f in sorted(glob.glob(os.path.join(HERE, 'test_*.py'))):
        cls = None
        with open(f) as src:
            for line in src:
                m = re.match(r'class (\w+)\((?:unittest|test_main|V1|InPlace|Case\))', line)
                if m:
                    cls = m.group(1)
                    split = any(n in f for n in ('test_tools', 'test_timing', 'test_patch'))
                    seen = 'unittest' not in line            # one that inherits its tests runs in any case
                    if seen and not split:
                        yield f, cls
                m = re.match(r'    def (test_\w+)', line)
                if m and cls and split:
                    yield f, cls + '.' + m.group(1)
                elif m and cls and not seen:             # a plain class without tests is only a helper
                    yield f, cls
                    seen = True


def run(job):
    p = subprocess.run([sys.executable, '-I', *job], capture_output=True, text=True)
    out = p.stdout + p.stderr
    ran = re.search(r'Ran (\d+) test', out)
    return job, p.returncode == 0 and ran is not None, int(ran.group(1)) if ran else 0, out


t = time.time()
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'tools')]
missing = [m for m in ('unicorn', 'capstone') if importlib.util.find_spec(m) is None]
if missing:
    sys.exit('ERROR: the tests need the Python packages unicorn and capstone. Missing: ' + ', '.join(missing))
import build_mod  # noqa: E402
from common import stock  # noqa: E402
fd, built = tempfile.mkstemp(suffix='.pickle')       # the mod is built once, now, for this run only
with os.fdopen(fd, 'wb') as f:
    pickle.dump(build_mod.build(stock()), f)
os.environ['XD_MOD_BUILT'] = built
todo = sorted(jobs(), key=lambda j: 'timing' not in j[0] and j[1] not in ('Baseline', 'Storage', 'ModStorage', 'StockBehavior', 'Envelope',
                                                     'Popups', 'Menu', 'Saving', 'Same', 'SameAsLfo1'))
with ThreadPoolExecutor(4) as pool:                  # leaves the computer usable
    results = list(pool.map(run, todo))
os.remove(built)
for (f, name), ok, n, out in results:
    print('PASS' if ok else 'FAIL', os.path.basename(f), name, '(%d)' % n)
    if not ok:
        print(out)
bad = sum(not r[1] for r in results)
print('%s: %d tests in %.0f s' % ('ALL PASS' if not bad else '%d FAILED' % bad,
                                  sum(r[2] for r in results), time.time() - t))
sys.exit(bool(bad))
