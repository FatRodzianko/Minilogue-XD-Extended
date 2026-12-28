"""Patches your copy of Korg's minilogue xd firmware 2.10. Needs only Python.

  python tools/patch.py KORG_FILE [OUTPUT]

KORG_FILE is minilogue_xd_SYSTEM_ver0210.vsb from Korg's System Updater 2.10. OUTPUT is a file or
a folder. Without it, the patched file goes into the current folder. Korg's file isn't changed,
and no existing file is overwritten.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import patching  # noqa: E402

DATA = os.path.join(ROOT, 'patch', 'extended-2.16.json')
MOST = 16 << 20                                     # enough to recognize any file


def main(args):
    if not 1 <= len(args) <= 2 or args[0].startswith('-'):
        print(__doc__)
        return 2
    try:
        data = patching.load(DATA)
        try:
            with open(args[0], 'rb') as f:
                vsb = f.read(MOST)
                if f.read(1):                       # too big to fit: its end still tells what it is
                    f.seek(-512, 2)
                    vsb = vsb[:-512] + f.read()
        except OSError as e:
            print("ERROR: can't read %s (%s)" % (args[0], e.strerror))
            return 1
        patching.identify(vsb, data)
        print("This is Korg's unmodified minilogue xd 2.10 file.")
        out = args[1] if len(args) == 2 else '.'
        if os.path.isdir(out):
            out = os.path.join(out, data['output']['file'])
        out = os.path.abspath(out)
        if os.path.exists(out):
            print('ERROR: %s already exists. Choose another name.' % out)
            return 1
        print('Patching...')
        new = patching.patch(vsb, data)
    except patching.WrongFile as e:
        print('ERROR:', e)
        return 1
    except Exception as e:                          # nothing has been written
        print('Something went wrong, so no file was made. This is a fault in the patcher. '
              'Please report it with this text:\n  %s: %s' % (type(e).__name__, e))
        return 1
    try:
        with open(out, 'xb') as f:
            made = True
            f.write(new)
        with open(out, 'rb') as f:
            if f.read() != new:
                raise OSError(0, 'the file on disk is not what was written')
    except OSError as e:
        if 'made' in locals():
            os.remove(out)
        print("ERROR: can't write %s (%s)" % (out, e.strerror))
        return 1
    print('Wrote %s\nSystem %s, voice %s. SHA-256 %s' % (out, data['version'], data['voice_version'], data['output']['sha256']))
    print('It is byte for byte the file that was tested on a Module.')
    folder = os.path.dirname(out)
    others = [n for n in os.listdir(folder) if n.lower().endswith('.vsb') and n != os.path.basename(out)]
    if others:
        print("WARNING: this folder also holds %s. Korg's updater uses the first .vsb file it finds,\n"
              'so its folder must hold only the one you want to install.' % ', '.join(others))
    print('Next: docs/INSTALL.md')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
