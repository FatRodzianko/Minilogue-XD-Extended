"""Puts the web page together: python web/stage.py FOLDER

FOLDER must not exist yet. To try the page: python -m http.server --directory FOLDER
"""
import json
import os
import shutil
import sys

WEB = os.path.dirname(os.path.abspath(__file__))
PATCH = os.path.join(os.path.dirname(WEB), 'patch')
sys.path.insert(0, os.path.join(os.path.dirname(WEB), 'tools'))
import patching  # noqa: E402

FILES = ('index.html', 'style.css', 'app.js', 'patcher.js')


def main(args):
    if len(args) != 1 or args[0].startswith('-'):
        print(__doc__)
        return 2
    versions = os.path.join(PATCH, 'versions.json')
    try:
        d = patching.load_all(versions)[0]              # the page's own text is for the first one
        with open(versions, encoding='utf-8') as f:
            data = [os.path.join(PATCH, e['data']) for e in json.load(f)]
    except patching.PatchError as e:
        sys.exit('ERROR: %s' % e)
    with open(os.path.join(WEB, 'index.html'), encoding='utf-8') as f:
        page = f.read()
    for text in (d['stock']['file'], 'SYSTEM ' + d['version'], 'VOICE ' + d['voice_version']):
        if text not in page:
            sys.exit("ERROR: the page doesn't mention %s, but the patch data does" % text)
    os.makedirs(args[0])
    for p in [os.path.join(WEB, f) for f in FILES] + [versions] + data:
        shutil.copy(p, args[0])
    print('%d files in %s' % (len(os.listdir(args[0])), args[0]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
