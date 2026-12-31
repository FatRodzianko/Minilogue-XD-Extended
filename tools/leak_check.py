"""Looks for things that must not be published. Run it before every commit and push.

  python tools/leak_check.py [FOLDER]

Checks what git has staged or committed and any new files, or every file that .gitignore's folders don't cover if
FOLDER isn't a git repository. It refuses:
  - any file that isn't one of the expected kinds, isn't plain text, or is unusually large
  - the user name and home folder of whoever runs it, and e-mail addresses
  - long runs of Korg's firmware, also when written as hex or base64. This part needs Korg's
    2.10 file in XD_VSB, and says so when it's skipped.
Exit code 0 means nothing was found and nothing was skipped.
"""
import base64
import binascii
import getpass
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tests')]
KINDS = {'.c', '.h', '.s', '.inc', '.py', '.json', '.md', '.html', '.css', '.js', '.yml', '.svg'}
NAMES = {'LICENSE', '.gitignore', '.gitattributes'}
SKIP = {'.git', '__pycache__', 'build', 'mockups', 'flash', 'research', 'backup', 'samples', '.venv', 'venv'}
BIGGEST = 100_000
RUN = 16                                                # shorter ones are menu words and single instructions
# Texts that are the same in Korg's firmware: one the tests look for, and the words of our own menu
KNOWN = (b'Update complete!', b'\0All\0VCO1+2\0VCO2\0Multi\0',
         b'\0EG Sustain\0EG Release\0')


def files(root):
    """(name, content)"""
    if os.path.exists(os.path.join(root, '.git')):
        def git(*a):
            return subprocess.run(['git', '-C', root, *a], capture_output=True, check=True).stdout
        for n in git('ls-files', '-z').decode().split('\0')[:-1]:
            yield n, git('show', ':' + n)
        for n in git('ls-files', '-z', '--others', '--exclude-standard').decode().split('\0')[:-1]:
            with open(os.path.join(root, n), 'rb') as f:
                yield n, f.read()
        return
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for n in names:
            p = os.path.join(d, n)
            with open(p, 'rb') as f:
                yield os.path.relpath(p, root).replace(os.sep, '/'), f.read()


def personal():
    words = {getpass.getuser(), os.path.basename(os.path.expanduser('~'))}
    found = [('user name', re.compile(r'(?<![a-z0-9])' + re.escape(w), re.I)) for w in words if len(w) > 2]
    return found + [('home folder', re.compile(r'[a-z]:[\\/]+users[\\/]|/(?:c/)?users/|/hom[e]/', re.I)),
                    ('e-mail address', re.compile(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', re.I))]


def korg():
    """Korg's unpacked firmware, or None"""
    if not os.environ.get('XD_VSB'):
        return None
    from common import stock
    import xdfw
    s = xdfw.check(stock())
    return [xdfw.split(stock())[1][:xdfw.MAIN], s['voice'], s['panel'], s['progs'], xdfw.split(stock())[1][xdfw.MAIN:]]


def hidden(raw):
    """The content itself, and what its hex and base64 parts stand for"""
    yield raw
    joined = re.sub(rb'[\s"\',\\]+|0x', b'', raw)       # hex split over strings, lines or lists
    for text in (raw, joined):
        for m in re.finditer(rb'(?:[0-9a-fA-F]{2}){%d,}' % RUN, text):
            for start in (0, 1):
                h = m[0][start:]
                yield binascii.unhexlify(h[:len(h) & ~1])
        for m in re.finditer(rb'[A-Za-z0-9+/]{%d,}' % (RUN * 2), text):
            for start in range(4):
                b = m[0][start:]
                yield base64.b64decode(b[:len(b) & ~3])


def main(a):
    root = os.path.abspath(a[0]) if a else ROOT
    images, bad, count = korg(), [], 0
    grams = {i[o:o + RUN] for i in images for o in range(len(i) - RUN + 1)} if images else set()
    grams = {g for g in grams if len(set(g)) > 4 and not any(g in k for k in KNOWN)}    # not blank or regular filler
    who = personal()
    for name, raw in files(root):
        count += 1
        base = os.path.basename(name)
        if base not in NAMES and os.path.splitext(base)[1].lower() not in KINDS:
            bad.append((name, 'not an expected kind of file'))
        if len(raw) > BIGGEST:
            bad.append((name, 'larger than %d bytes' % BIGGEST))
        try:
            text = raw.decode('utf-8')
            if '\0' in text:
                raise ValueError
        except ValueError:
            bad.append((name, 'not plain text'))
            text = raw.decode('latin1')
        for what, rx in who:
            for n, line in enumerate((name + '\n' + text).split('\n')):
                if rx.search(line):
                    bad.append(('%s:%d' % (name, n), what))
        for data in hidden(raw) if grams else ():
            hit = next((o for o in range(len(data) - RUN + 1) if data[o:o + RUN] in grams), None)
            if hit is not None:
                bad.append((name, "Korg's bytes: %s..." % data[hit:hit + RUN].hex()))
                break
    for where, what in bad:
        print('FOUND', where, '-', what)
    if not images:
        print("SKIPPED: the search for Korg's bytes, because XD_VSB isn't set")
    print('%d files checked, %d problems' % (count, len(bad)))
    return 1 if bad or not images or not count else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
