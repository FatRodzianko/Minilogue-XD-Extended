"""Unpack and repack Korg's minilogue xd 2.10 update file (.vsb).

  python -I xdfw.py unpack FILE.vsb FOLDER
  python -I xdfw.py repack FOLDER OUT.vsb
  python -I xdfw.py check  FILE.vsb
  python -I xdfw.py version FILE.vsb 2.11 OUT.vsb     same firmware, other version number

The tool never edits Korg's file, and never writes over an existing one.

File: 256-byte header, then 0xC0000 bytes:
  0x00000  main chip flash (512 KB): bootloader, program, packed panel image at 0x621D0
  0x7FC00  KORG mark, size, version. 0x7FD00: word that makes the 512 KB add up to 0
  0x80000  external flash (256 KB): table, packed voice image, packed factory programs
           word at 0x8000E makes the 256 KB add up to 0
"""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sqez  # noqa: E402

HDR, BODY, MAIN = 0x100, 0xC0000, 0x80000
BOOT_END = 0x8000
PANEL = 0x621D0
MAIN_SUM, EXT_SUM = 0x7FD00, 0x8000E
MARK = 0x7FC00


class FirmwareError(Exception):
    pass


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def wsum(b):
    return sum(struct.unpack('<%dH' % (len(b) // 2), b)) & 0xFFFF


def blob_at(body, o):
    return bytes(body[o:o + sqez.HEADER + u32(body, o + 4)])


def ext_table(body):
    """Offsets of (voice image, its size word, programs, program count word) in the body."""
    if body[MAIN:MAIN + 12] != b'KORGEXT_DATA':
        raise FirmwareError('no external-flash table')
    return [MAIN + u32(body, MAIN + o) for o in (0x10, 0x14, 0x20, 0x28)]


def split(vsb):
    if len(vsb) != HDR + BODY or vsb[:16] != b'KORG SYSTEM FILE' or vsb[16:28] != b'minilogue xd':
        raise FirmwareError('not a minilogue xd update file')
    return vsb[:HDR], vsb[HDR:]


def check(vsb):
    """Raise if anything in the file is inconsistent. Returns a summary."""
    head, body = split(vsb)
    if u32(head, 0x34) != BODY or u32(head, 0x3C) != BODY:
        raise FirmwareError('header size is wrong')
    if wsum(body[:MAIN]) or wsum(body[MAIN:]):
        raise FirmwareError('a 16-bit sum is not zero')
    if head[0x2A:0x2C] != body[MARK + 12:MARK + 14]:
        raise FirmwareError('version in the header and in the program differ')
    voice_o, vsize_o, prog_o, pcount_o = ext_table(body)
    voice = sqez.unpack(blob_at(body, voice_o))
    progs = sqez.unpack(blob_at(body, prog_o))
    panel = sqez.unpack(blob_at(body, PANEL))
    if u32(body, vsize_o) != len(voice) or voice[0x1F0:0x1F4] != b'KORG':
        raise FirmwareError('voice image is wrong')
    if u32(body, pcount_o) * 1024 != len(progs):
        raise FirmwareError('factory program count is wrong')
    if panel[0x100:0x104] != b'KORG':
        raise FirmwareError('panel image is wrong')
    return {'version': '%d.%02d' % tuple(head[0x2A:0x2C]),
            'voice version': '%d.%02d' % tuple(voice[0x1FC:0x1FE]),
            'panel version': '%d.%02d' % tuple(panel[0x10C:0x10E]),
            'programs': len(progs) // 1024,
            'voice': voice, 'progs': progs, 'panel': panel}


def _balance(body, lo, hi, at):
    struct.pack_into('<H', body, at, 0)
    struct.pack_into('<H', body, at, -wsum(body[lo:hi]) & 0xFFFF)


def build(head, main, ext, voice, progs, panel):
    """Put the parts together. ext is Korg's external-flash region, used as the template."""
    if len(head) != HDR or len(main) != MAIN or len(ext) != BODY - MAIN:
        raise FirmwareError('a part has the wrong size')
    body = bytearray(main + ext)
    if sqez.pack(panel) != blob_at(body, PANEL):
        raise FirmwareError('changing the panel image is not supported')
    v_o, vs_o, p_o, pc_o = ext_table(body)
    old_v, old_p = blob_at(body, v_o), blob_at(body, p_o)
    new_v, new_p = sqez.pack(voice), sqez.pack(progs)
    if (new_v, new_p) != (old_v, old_p):
        if len(voice) != 0x20000 or len(progs) % 1024:
            raise FirmwareError('voice or program data has the wrong size')
        body[v_o:] = b'\xFF' * (BODY - v_o)

        def place(at, blob, word):
            body[at:at + len(blob)] = blob
            w = (at + len(blob) + 3 & ~3) + 4
            if w + 4 > BODY:
                raise FirmwareError('does not fit in the external flash')
            struct.pack_into('<I', body, w, word)
            return w

        vs_o = place(v_o, new_v, len(voice))
        p_o = vs_o + 4
        pc_o = place(p_o, new_p, len(progs) // 1024)
        for f, o in ((0x14, vs_o), (0x20, p_o), (0x28, pc_o)):
            struct.pack_into('<I', body, MAIN + f, o - MAIN)
    if len(body) != BODY:
        raise FirmwareError('wrong total size')
    _balance(body, 0, MAIN, MAIN_SUM)
    _balance(body, MAIN, BODY, EXT_SUM)
    out = bytes(head) + bytes(body)
    check(out)
    return out


def with_version(vsb, major, minor):
    """The same firmware with another version number, and nothing else changed."""
    if not (0 <= major <= 9 and 0 <= minor <= 99):
        raise FirmwareError('version must be 0.00 to 9.99')
    check(vsb)
    out = bytearray(vsb)
    out[0x2A:0x2C] = out[HDR + MARK + 12:HDR + MARK + 14] = bytes([major, minor])
    body = bytearray(out[HDR:])
    _balance(body, 0, MAIN, MAIN_SUM)
    out[HDR:] = body
    check(bytes(out))
    return bytes(out)


PARTS = ('header', 'main', 'ext', 'voice', 'programs', 'panel')


def unpack_to(vsb, folder):
    s = check(vsb)
    head, body = split(vsb)
    data = dict(header=head, main=body[:MAIN], ext=body[MAIN:],
                voice=s['voice'], programs=s['progs'], panel=s['panel'])
    os.makedirs(folder, exist_ok=False)
    for n in PARTS:
        with open(os.path.join(folder, n + '.bin'), 'xb') as f:
            f.write(data[n])
    info = {k: s[k] for k in ('version', 'voice version', 'panel version', 'programs')}
    info['sha256'] = hashlib.sha256(vsb).hexdigest()
    info['bootloader sha256'] = hashlib.sha256(body[:BOOT_END]).hexdigest()
    with open(os.path.join(folder, 'info.json'), 'x') as f:
        json.dump(info, f, indent=1)
    return info


def _read(path):
    with open(path, 'rb') as f:
        return f.read()


def repack_from(folder):
    d = {n: _read(os.path.join(folder, n + '.bin')) for n in PARTS}
    info = json.loads(_read(os.path.join(folder, 'info.json')))
    if hashlib.sha256(d['main'][:BOOT_END]).hexdigest() != info['bootloader sha256']:
        raise FirmwareError('the bootloader area (first 32 KB) changed: refusing')
    return build(d['header'], d['main'], d['ext'], d['voice'], d['programs'], d['panel'])


def main(a):
    if len(a) == 3 and a[0] == 'unpack':
        print(json.dumps(unpack_to(_read(a[1]), a[2]), indent=1))
    elif len(a) == 3 and a[0] == 'repack':
        out = repack_from(a[1])
        with open(a[2], 'xb') as f:
            f.write(out)
        print('wrote', a[2], 'sha256', hashlib.sha256(out).hexdigest())
    elif len(a) == 2 and a[0] == 'check':
        s = check(_read(a[1]))
        print({k: v for k, v in s.items() if not isinstance(v, bytes)})
    elif len(a) == 4 and a[0] == 'version':
        major, minor = a[2].split('.')
        if len(minor) != 2:
            raise FirmwareError('write the version like 2.11')
        out = with_version(_read(a[1]), int(major), int(minor))
        with open(a[3], 'xb') as f:
            f.write(out)
        print('wrote', a[3], 'sha256', hashlib.sha256(out).hexdigest())
    else:
        print(__doc__)
        return 2


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (FirmwareError, sqez.SqezError, OSError) as e:
        sys.exit('ERROR: %s' % e)
