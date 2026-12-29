"""Builds the mod from Korg's 2.10 update file. Nothing is flashed, and Korg's file isn't changed.

  python tools/build_mod.py KORG_FILE            writes build/minilogue_xd_SYSTEM_ver0219.vsb
  python tools/build_mod.py KORG_FILE --meter    the 2.18 test build: the same with the load meters
  python tools/build_mod.py KORG_FILE --data     also writes patch/extended-2.19.json, for patch.py

KORG_FILE is Korg's minilogue_xd_SYSTEM_ver0210.vsb. It can also be given in XD_VSB.

Every place that is changed is listed in patches() for the main chip and voice_patches() for the
voice chips, with the stock bytes it must hold. The
build stops if anything else would differ. Needs the Arm GNU toolchain, installed in its usual folder
on Windows, on the PATH, or with its bin folder in ARM_GCC. The tested files were made with 15.2.Rel1.
"""
import glob
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tests')]
from common import STOCK_SHA256, stock  # noqa: E402
import patching  # noqa: E402
import xdfw  # noqa: E402
from patching import BASE, CODE_END, V_CODE  # noqa: E402

CODE = 0x0807CAC0
TX_TASK = 0x20015A00                                # to 0x20015CFF. The mod's variables are at 0x20015800 to 0x200159FF
VERSION, METER_VERSION = (2, 19), (2, 18)          # with the load meters it's the 2.18 test build
V_VERSION, V_METER_VERSION = (1, 6), (1, 5)         # stock is 1.02
# SHA-256 of the two builds after they were flashed and tested on a Module. None: not tested yet.
TESTED = {False: '27fbabc63180638387ed888ab1c1a6076461129db396f12a5deae16aa53338a0',   # 2.19, 2026-12-29
          True: '27a31a4eecc1e27eba941530d94be0bfdf32482eedb85e4b1dc3d7f1489e405b'}   # 2.18, with the load meters, 2026-12-29
V_LENGTHS, V_COMMANDS = 0x0800D646, 0x0800D748      # packet lengths and handlers by command number
V_NEW = ((0x06, 7, 'lfo_rate'), (0x07, 10, 'lfo_amounts'), (0x08, 4, 'lfo_wave'),
         (0x09, 4, 'lfo_targets'), (0x0A, 3, 'lfo_restart'))
V_LABELS = dict(stock_pitch_on=0x08000884, stock_pitch_add=0x0800088C, stock_pitch_off=0x080008C6,
                stock_shape_on=0x080008CA, stock_shape_add=0x080008D6, stock_shape_off=0x0800091A,
                stock_lfo_done=0x08000B58, stock_idle=0x08000C08, stock_flash=0x080057D6,
                stock_set_pitch_on=0x08000E42, stock_set_pitch_off=0x08000E4A,
                stock_set_shape_on=0x08000EB2, stock_set_shape_off=0x08000EBA)
LABELS = dict(korg_tick=0x0802AA74, korg_wait=0x080091B2, korg_clock=0x0802AB7C, korg_tempo=0x0802AD00,
              korg_start=0x0802AD30, korg_note=0x08026E9C)
METER_LABELS, V_METER_LABELS = dict(korg_asked=0x0804E87A), dict(stock_audio=0x08001364)
# PROGRAM EDIT pages with three stock entries, and what they get: names and numbers
PAGES = ((0x0806F7EC, (('EG Type', 0xE0), ('EG Sustain', 0xE1), ('EG Release', 0xE2))),
         (0x0806F778, (('LFO2 Wave', 0xE3), ('LFO2 Mode', 0xE4), ('LFO2 Target', 0xE5), ('LFO2 Rate', 0xE6),
                       ('LFO2 Int', 0xE7), ('LFO2 Target Osc', 0xE8), ('LFO2 Key Sync', 0xE9),
                       ('LFO2 Voice Sync', 0xEA))))


class BuildError(Exception):
    pass


def tool(name):
    d = os.environ.get('ARM_GCC')
    hit = shutil.which(name, path=d) if d else (
        glob.glob(r'C:\Program Files (x86)\Arm\*\bin\%s.exe' % name) or [shutil.which(name)])[-1]
    if not hit:
        raise BuildError('%s not found: install the Arm GNU toolchain, or set ARM_GCC to its bin folder' % name)
    return hit


def run(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    # The linker notes that it takes Korg's addresses (V_LABELS) as Thumb code, which they are.
    said = [x for x in r.stderr.splitlines() if x.strip() and 'Forcing branch to absolute symbol in Thumb mode' not in x]
    if r.returncode or said:
        raise BuildError(r.stdout + r.stderr)
    return r.stdout


def compile_mod(src=os.path.join(ROOT, 'mod'), files=('hooks.s', 'eg.c', 'lfo2.c'), base=CODE, labels=LABELS, meter=False):
    """Returns (bytes at base, {name: address})."""
    with tempfile.TemporaryDirectory() as t:
        elf, out = os.path.join(t, 'mod.elf'), os.path.join(t, 'mod.bin')
        ld = os.path.join(t, 'mod.ld')
        with open(ld, 'w') as f:
            for n, a in labels.items():
                f.write('%s = 0x%08X;\n' % (n, a | 1))
            f.write('SECTIONS { . = 0x%08X; .text : { *(.text*) *(.rodata*) }\n'
                    '.data : { *(.data*) *(.bss*) *(COMMON) }\n'
                    'ASSERT(SIZEOF(.data) == 0, "variables must use the State struct")\n'
                    '/DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) } }\n' % base)
        run(tool('arm-none-eabi-gcc'), '-mcpu=cortex-m4', '-mthumb', '-mgeneral-regs-only', '-Os',
            '-ffreestanding', '-fno-builtin', '-fno-tree-loop-distribute-patterns', '-nostdlib',
            '-Wall', '-Wextra', '-Werror', '-Wl,--no-warn-rwx-segments', '-Wl,-e,0', '-T', ld, '-o', elf,
            '-I', src, *(('-DMETER', '-Wa,--defsym,METER=1') if meter else ()),
            *(os.path.join(src, n) for n in files + (('meter.c',) if meter else ())))
        run(tool('arm-none-eabi-objcopy'), '-O', 'binary', elf, out)
        syms = {n: int(a, 16) for a, _, n in
                (line.split() for line in run(tool('arm-none-eabi-nm'), '--defined-only', elf).splitlines())}
        with open(out, 'rb') as f:
            return f.read(), syms


def branch(at, to, link=False):
    """b.w or bl"""
    d = (to & ~1) - (at + 4)
    if not -(1 << 24) <= d < 1 << 24:
        raise BuildError('branch too far')
    s = d >> 24 & 1
    j1, j2 = (d >> 23 & 1) ^ s ^ 1, (d >> 22 & 1) ^ s ^ 1
    return struct.pack('<HH', 0xF000 | s << 10 | d >> 12 & 0x3FF,
                       (0xD000 if link else 0x9000) | j1 << 13 | j2 << 11 | d >> 1 & 0x7FF)


METER_PATCHES = (
    (0x0801291A, '114a114c', 'h_block_in', 1),
    (0x0801297A, '114a114c', 'h_block_out', 1),
    (0x080125AA, '88f81c30', 'h_block_done', 1),
    (0x0802A318, '24f0affa', 'h_ask', 1),
    (0x08029FA0, '4b78703b', 'h_answer', 0))


def patches(code, syms):
    """(address, stock bytes, new bytes)"""
    p = [(at, bytes.fromhex(old), branch(at, syms[name], link)) for at, old, name, link in ((
        (0x08042044, '9df80340', 'h_knob', 0),
        (0x08041B7E, '0c4b02ae', 'h_switch', 0),
        (0x0802A71A, 'fff7debf', 'h_decay', 0),
        (0x08045FB6, 'fff7e9fe', 'h_load', 1),
        (0x0805062C, '01f062fe', 'h_seq_loaded', 1),
        (0x08043E98, '0ef02cfa', 'h_seq_write', 1),
        (0x0801579C, '3cf0aafd', 'h_seq_dump', 1),
        (0x08048484, 'fcf742f9', 'h_popup', 1),
        (0x08046514, '00207047', 'h_get', 0),
        (0x08046520, '85289bbf', 'h_max', 0),
        (0x08046A2C, '85280a46', 'h_set', 0),
        (0x0804AECE, '691c09b2', 'h_text', 0),
        (0x0802B0FC, 'fff7bafc', 'h_tick', 1),
        (0x080278EC, 'e1f761fc', 'h_wait', 1),
        (0x0801D460, '0df08cfb', 'h_clock', 1),
        (0x08018190, '12f0b6bd', 'h_tempo', 0),
        (0x08018DF2, '11f085ff', 'h_tempo', 1),
        (0x0801B1B2, '0ff0bdfd', 'h_start', 1),
        (0x08023DD0, '03f064f8', 'h_note', 1)) + (METER_PATCHES if 'h_block_in' in syms else ()))]
    # The task that sends to the voices had 400 bytes of stack and came within 32 of the end with
    # h_wait's work on it (stock: 104). It gets 712, in RAM that nothing uses.
    p += [(0x080280F0, bytes.fromhex('4ff4e471'), bytes.fromhex('4ff44071')),              # size: 0x300, was 0x1C8
          (0x08028128, struct.pack('<I', 0x2000BA08), struct.pack('<I', TX_TASK))]
    names = b''
    for page, entries in PAGES:
        ptrs = []
        for n, _ in entries:
            ptrs.append(CODE + len(code) + len(names))
            names += n.encode() + b'\0'
        k = len(entries)
        p.append((page + 4, struct.pack('<I', 3), struct.pack('<I', 3 + k)))
        p.append((page + 8 + 12, bytes(4 * k), struct.pack('<%dI' % k, *ptrs)))
        p.append((page + 0x38 + 3, bytes(k), bytes(i for _, i in entries)))
    p.append((CODE, b'\xFF' * len(code + names), code + names))
    return p


def compile_voice(src=os.path.join(ROOT, 'mod'), meter=False):
    return compile_mod(os.path.join(src, 'voice'), ('hooks.s', 'lfo.c'), V_CODE,
                       {**V_LABELS, **(V_METER_LABELS if meter else {})}, meter=meter)


def voice_patches(code, syms):
    """(address, stock bytes, new bytes)"""
    p = [(at, bytes.fromhex(old), branch(at, syms[name], link)) for at, old, name, link in (
        (0x08000880, '387c00b3', 'h_vco', 0),
        (0x08000B54, '07f19005', 'h_lfo', 0),
        (0x080057D0, '204a0221', 'h_flash', 0),
        (0x08000C04, '07f16005', 'h_idle', 0),
        (0x08000E3E, '187c18b1', 'h_set_pitch', 0),
        (0x08000EAE, '587c18b1', 'h_set_shape', 0),
        (0x08000F06, '022806d2', 'lfo_row', 0),
        (0x08002746, 'b4f88c30', 'h_note', 1),
        (0x0800344C, 'b4f88c30', 'h_note', 1))]
    meter = 'h_audio' in syms
    for n, size, name in V_NEW + (((0x0B, 2, 'load_ask'),) if meter else ()):
        p.append((V_LENGTHS + 2 * n, bytes(2), struct.pack('<H', size)))
        p.append((V_COMMANDS + 4 * n, bytes(4), struct.pack('<I', syms[name] | 1)))
    for n, old, name in ((0x39, 0x0800236D, 'lfo1_amounts'), (0x4D, 0x0800243D, 'lfo1_targets')):
        p.append((V_COMMANDS + 4 * n, struct.pack('<I', old), struct.pack('<I', syms[name] | 1)))
    if meter:                                        # the audio interrupt's entry in the vector table
        p.append((0x0800007C, struct.pack('<I', 0x08001365), struct.pack('<I', syms['h_audio'] | 1)))
    p.append((0x080001FC, b'\1\2', bytes(V_METER_VERSION if meter else V_VERSION)))
    p.append((V_CODE, b'\xFF' * len(code), code))
    return p


def build(vsb, src=os.path.join(ROOT, 'mod'), meter=False):
    plist = patches(*compile_mod(src, labels={**LABELS, **(METER_LABELS if meter else {})}, meter=meter))
    vlist = voice_patches(*compile_voice(src, meter))
    new = patching.make(vsb, plist, vlist, METER_VERSION if meter else VERSION)
    boot = [xdfw.split(d)[1][:xdfw.BOOT_END] for d in (vsb, new)]
    if boot[0] != boot[1]:                           # the way back after a failed update is in there
        sys.exit('ERROR: the first 32 KB differ from stock')
    return new, plist, vlist


def source_hash():
    """Of everything the patch data is made from, whatever the line endings"""
    files = sorted(glob.glob(os.path.join(ROOT, 'mod', '*.*')) + glob.glob(os.path.join(ROOT, 'mod', 'voice', '*.*')))
    h = hashlib.sha256()
    for f in files + [os.path.abspath(__file__)]:
        with open(f, 'rb') as g:
            h.update(os.path.relpath(f, ROOT).replace(os.sep, '/').encode() + b'\0' + g.read().replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()


def patch_data(vsb, plist, vlist):
    """What patch.py needs, so that users need no compiler"""
    return {'format': patching.FORMAT, 'name': 'Minilogue XD Extended',
            'version': '%d.%02d' % VERSION, 'voice_version': '%d.%02d' % V_VERSION,
            'stock': {'file': 'minilogue_xd_SYSTEM_ver0210.vsb', 'sha256': STOCK_SHA256},
            'output': {'file': 'minilogue_xd_SYSTEM_ver%02d%02d.vsb' % VERSION, 'sha256': hashlib.sha256(vsb).hexdigest()},
            'source_sha256': source_hash(), 'compiler': run(tool('arm-none-eabi-gcc'), '-dumpfullversion').strip(),
            'main': patching.to_json(plist), 'voice': patching.to_json(vlist)}


if __name__ == '__main__':
    args = sys.argv[1:]
    meter = '--meter' in args
    data = '--data' in args
    args = [a for a in args if a not in ('--meter', '--data')]
    if len(args) > 1 or meter + data > 1 or any(a.startswith('-') for a in args):
        sys.exit(__doc__)
    if args:
        os.environ['XD_VSB'] = args[0]
    try:
        vsb, plist, vlist = build(stock(), meter=meter)
    except (BuildError, patching.PatchError) as e:
        sys.exit('ERROR: %s' % e)
    d = os.path.join(ROOT, 'build')
    os.makedirs(d, exist_ok=True)
    name = os.path.join(d, 'minilogue_xd_SYSTEM_ver%02d%02d.vsb' % (METER_VERSION if meter else VERSION))
    with open(name, 'wb') as f:
        f.write(vsb)
    with open(os.path.join(d, 'main.bin'), 'wb') as f:
        f.write(xdfw.split(vsb)[1][:xdfw.MAIN])
    with open(os.path.join(d, 'voice.bin'), 'wb') as f:
        f.write(xdfw.check(vsb)['voice'])
    for part, at, old, new in [('main', *p) for p in plist] + [('voice', *p) for p in vlist]:
        print(part, '%08x %4d bytes' % (at, len(new)), (old.hex() + ' -> ' + new.hex()) if len(new) < 16 else '')
    print('wrote', name)
    if hashlib.sha256(vsb).hexdigest() == TESTED[meter]:
        print('It is byte for byte the file that was tested on a Module.')
    else:
        print('WARNING: this is not a file that was tested on a Module.' if TESTED[meter] is None else
              'WARNING: this is not the file that was tested on a Module. The source or the compiler differs.')
        if data:
            sys.exit('ERROR: patch data is only made from the tested file')
    if data:
        name = os.path.join(ROOT, 'patch', 'extended-%d.%02d.json' % VERSION)
        os.makedirs(os.path.dirname(name), exist_ok=True)
        with open(name, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(patch_data(vsb, plist, vlist), f, indent=1)
            f.write('\n')
        print('wrote', name)
