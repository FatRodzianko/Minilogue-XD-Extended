"""Puts the web page together: python web/stage.py FOLDER

FOLDER must not exist yet. To try the page: python -m http.server --directory FOLDER
"""
import json
import os
import re
import shutil
import sys

WEB = os.path.dirname(os.path.abspath(__file__))
FILES = ('index.html', 'style.css', 'app.js', 'patcher.js')


def main(args):
    if len(args) != 1 or args[0].startswith('-'):
        print(__doc__)
        return 2
    with open(os.path.join(WEB, 'app.js'), encoding='utf-8') as f:
        name = re.search(r'const DATA = "([\w.-]+)"', f.read())[1]
    data = os.path.join(os.path.dirname(WEB), 'patch', name)
    with open(data, encoding='utf-8') as f:
        d = json.load(f)
    with open(os.path.join(WEB, 'index.html'), encoding='utf-8') as f:
        page = f.read()
    for text in (d['stock']['file'], 'SYSTEM ' + d['version'], 'VOICE ' + d['voice_version']):
        if text not in page:
            sys.exit("ERROR: the page doesn't mention %s, but the patch data does" % text)
    os.makedirs(args[0])
    for p in [os.path.join(WEB, f) for f in FILES] + [data]:
        shutil.copy(p, args[0])
    print('%d files in %s' % (len(os.listdir(args[0])), args[0]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
