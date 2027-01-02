"""Puts a list of changes into Korg's 2.10 update file. Used by build_mod.py and patch.py.

The changes are (address, bytes that must be there, new bytes), one list for the main chip and
one for the voice chips. Nothing here needs the compiler.
"""
import hashlib
import json
import os
import re

import sqez
import xdfw

BASE = 0x08000000
CODE_END = 0x0807FC00                               # end of the gap for the main chip's code
V_CODE, V_END = 0x0801EEE0, 0x08020000              # unused end of the voice chip's flash
V_USER = 0x0800F000                                 # from here to V_CODE: the user oscillators' part. Unused from 0x0800EA04
FORMAT = 1


class PatchError(Exception):
    """A check failed. No file may be written."""


class WrongFile(Exception):
    """The user chose a file that can't be patched. The text is for them."""


# ---- applying the changes ----

def _apply(image, changes, allowed, part):
    out, done = bytearray(image), set()
    for at, old, new in changes:
        o, where = at - BASE, set(range(at, at + len(new)))
        if not new or len(old) != len(new) or not allowed(at, at + len(new)) or done & where:
            raise PatchError('%s: a change at %08x is not allowed' % (part, at))
        if bytes(out[o:o + len(old)]) != old:
            raise PatchError('%s: unexpected bytes at %08x: %s' % (part, at, bytes(out[o:o + len(old)])[:16].hex()))
        out[o:o + len(new)] = new
        done |= where
    return bytes(out)


def make(vsb, main_changes, voice_changes, version):
    """The finished update file. Raises PatchError if any check fails."""
    try:
        head, body = xdfw.split(vsb)
        s = xdfw.check(vsb)
        main = _apply(body[:xdfw.MAIN], main_changes,
                      lambda a, b: BASE + xdfw.BOOT_END <= a and b <= CODE_END, 'main')
        voice = _apply(s['voice'], voice_changes,
                       lambda a, b: BASE <= a and b <= V_END and (b <= V_USER or a >= V_CODE), 'voice')
        out = xdfw.build(head, main, body[xdfw.MAIN:], voice, s['progs'], s['panel'])
        out = xdfw.with_version(out, *version)
        ok = {0x2A, 0x2B} | {xdfw.HDR + o for a in (xdfw.MARK + 12, xdfw.MAIN_SUM) for o in (a, a + 1)}
        for at, old, _ in main_changes:
            ok.update(range(xdfw.HDR + at - BASE, xdfw.HDR + at - BASE + len(old)))
        if any(i not in ok for i in range(xdfw.HDR + xdfw.MAIN) if out[i] != vsb[i]):
            raise PatchError('something else changed')
        s2 = xdfw.check(out)
    except (xdfw.FirmwareError, sqez.SqezError) as e:
        raise PatchError(str(e)) from e
    if s2['voice'] != voice or s2['progs'] != s['progs'] or s2['panel'] != s['panel']:
        raise PatchError('the packed voice image or factory programs came out wrong')
    return out


# ---- the data file ----

def to_json(changes):
    """Blank places are written as the byte they're filled with."""
    out = []
    for at, old, new in changes:
        blank = len(set(old)) == 1 and old[0] in (0, 0xFF)
        out.append({'at': '%08x' % at, **({'blank': '%02x' % old[0]} if blank else {'old': old.hex()}), 'new': new.hex()})
    return out


def from_json(entries):
    out = []
    for e in entries:
        new = bytes.fromhex(e['new'])
        old = bytes.fromhex(e['blank']) * len(new) if 'blank' in e else bytes.fromhex(e['old'])
        out.append((int(e['at'], 16), old, new))
    return out


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        if d['format'] != FORMAT:
            raise PatchError('the patch data has format %s, this patcher reads %d' % (d['format'], FORMAT))
        d['changes'] = {k: from_json(d[k]) for k in ('main', 'voice')}
        for k in ('stock', 'output'):
            d[k]['sha256'], d[k]['file']
        d['number'] = tuple(int(x) for x in d['version'].split('.'))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise PatchError('the patch data is damaged or missing (%s)' % e) from e
    return d


def load_all(path):
    """The versions on offer, from patch/versions.json, each with its patch data. The first is the default."""
    try:
        with open(path, encoding='utf-8') as f:
            entries = json.load(f)
        out = []
        for e in entries:
            if not all(isinstance(e[k], str) and e[k] for k in ('version', 'title', 'about', 'data')):
                raise ValueError('an entry is incomplete')
            if not re.fullmatch(r'[\w-][\w.-]*', e['data'], re.ASCII):
                raise ValueError('not a file name: %s' % e['data'])
            d = load(os.path.join(os.path.dirname(path), e['data']))
            if d['version'] != e['version']:
                raise ValueError('%s is %s, not %s' % (e['data'], d['version'], e['version']))
            out.append({**d, 'title': e['title'], 'about': e['about']})
        if not out or len({d['version'] for d in out}) < len(out) or len({d['stock']['sha256'] for d in out}) > 1:
            raise ValueError('the versions do not fit together')
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise PatchError('the list of versions is damaged or missing (%s)' % e) from e
    return out


def patch(vsb, data):
    """Korg's file to the tested file, byte for byte, or PatchError."""
    if hashlib.sha256(vsb).hexdigest() != data['stock']['sha256']:
        raise PatchError("the input isn't Korg's file")
    out = make(vsb, data['changes']['main'], data['changes']['voice'], data['number'])
    if hashlib.sha256(out).hexdigest() != data['output']['sha256']:
        raise PatchError("the result isn't the tested file")
    return out


# ---- which file did the user choose? ----

def identify(b, versions):
    """Returns if b is Korg's unmodified file. Otherwise raises WrongFile with a message that helps."""
    want = versions[0]['stock']['file']
    digest = hashlib.sha256(b).hexdigest()
    if digest == versions[0]['stock']['sha256']:
        return
    for d in versions:
        if digest == d['output']['sha256']:
            raise WrongFile("This file is already patched, to version %s of this mod. It's ready to install." % d['version'])
    if b[:4] == b'PK\3\4':
        raise WrongFile('This is a zip file. Extract it first, then choose %s from the extracted folder.' % want)
    if b[-512:-508] == b'koly':
        raise WrongFile("This is a disk image, not the firmware file. The patcher needs %s." % want)
    if b[:16] != b'KORG SYSTEM FILE' or len(b) < 0x2C:
        raise WrongFile("This isn't a minilogue xd firmware file. Download the 2.10 updater from Korg and choose %s." % want)
    if b[16:32].rstrip(b'\0') != b'minilogue xd':
        raise WrongFile('This is a Korg firmware file, but not for the minilogue xd.')
    version = tuple(b[0x2A:0x2C])
    text = 'This is version %d.%02d. ' % version
    if version < (2, 10):
        raise WrongFile(text + 'The patch only fits 2.10. Download 2.10 from Korg.')
    if version > (2, 10):
        raise WrongFile(text + "The patch only fits Korg's 2.10. If Korg has released a newer version, "
                               "this patch doesn't support it yet.")
    if len(b) != xdfw.HDR + xdfw.BODY:
        raise WrongFile('This file is incomplete or damaged. Download it again from Korg.')
    raise WrongFile("This file says 2.10 but isn't Korg's original. It may be damaged or modified. "
                    'Download it again from Korg.')
