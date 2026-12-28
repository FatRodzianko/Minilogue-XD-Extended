import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
STOCK_SHA256 = 'e99b46209279c784ffb2413e04f24f05ab7e66fa57712f2a50eaa8120918cefe'


def stock():
    """Korg's unmodified 2.10 file. It isn't part of this repository: XD_VSB says where yours is."""
    path = os.environ.get('XD_VSB')
    if not path:
        sys.exit("ERROR: set XD_VSB to the path of Korg's minilogue_xd_SYSTEM_ver0210.vsb")
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except OSError as e:
        sys.exit("ERROR: can't read Korg's file: %s" % e)
    if hashlib.sha256(data).hexdigest() != STOCK_SHA256:
        sys.exit("ERROR: %s isn't Korg's unmodified 2.10 file" % path)
    return data
