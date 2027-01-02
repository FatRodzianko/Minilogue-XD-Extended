"""Builds the mod from Korg's 2.10 update file. Nothing is flashed, and Korg's file isn't changed.

  python tools/build_mod.py KORG_FILE            version 1: writes build/minilogue_xd_SYSTEM_ver0300.vsb
  python tools/build_mod.py KORG_FILE --plus     version 2: ver0415.vsb, with LFO3, the mod matrix and more
  python tools/build_mod.py KORG_FILE --meter    the test builds with the load meters: 2.18, and with --plus 4.09
  python tools/build_mod.py KORG_FILE --data     also writes the patch data for patch.py. With --plus, version 2's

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
from patching import BASE, CODE_END, V_CODE, V_END  # noqa: E402

CODE = 0x0807CAC0
TX_TASK = 0x20015A00                                # to 0x20015CFF. The mod's variables are at 0x20015800 to 0x200159FF
# What can be built. Stock is 2.10 with voice 1.02. tested: SHA-256 of the build after it was flashed and tested on a
# Module, or None.
#   basic       version 1: the envelopes and LFO2. 2.19, which passed on 2026-12-29, with a new number, and SHIFT + MODE picks the LFO.
#   plus        version 2: also a fix of Korg's own code, LFO3, more waves, an LFO's rate as a target, and the mod matrix
#   meter, plus-meter   the same two with the load meters, for tests
BUILDS = {
    'basic': dict(version=(3, 0), voice=(1, 6), tested='9aa5c86a9e6a3eeae8ae290b87a89d97846c0a5b2df431e7187e677351cf1f9d'),
    'plus': dict(version=(4, 16), voice=(1, 22),
                 tested='dc08efe89e102425e555e251c56c365e05803c98b16f85bda9fe5806a3c038a5'),
    'meter': dict(version=(2, 18), voice=(1, 5), tested='27a31a4eecc1e27eba941530d94be0bfdf32482eedb85e4b1dc3d7f1489e405b'),
    'plus-meter': dict(version=(4, 9), voice=(1, 17), tested=None)}
METERS = ('meter', 'plus-meter')
PLUS = ('plus', 'plus-meter')
TESTED = {k: b['tested'] for k, b in BUILDS.items()}
V_LENGTHS, V_COMMANDS = 0x0800D646, 0x0800D748      # packet lengths and handlers by command number
V_NEW = ((0x06, 7, 'lfo_rate'), (0x07, 10, 'lfo_amounts'), (0x08, 4, 'lfo_wave'),
         (0x09, 4, 'lfo_targets'), (0x0A, 3, 'lfo_restart'))
V_LABELS = dict(stock_pitch_on=0x08000884, stock_pitch_add=0x0800088C, stock_pitch_off=0x080008C6,
                stock_shape_on=0x080008CA, stock_shape_add=0x080008D6, stock_shape_off=0x0800091A,
                stock_lfo_done=0x08000B58, stock_idle=0x08000C08, stock_flash=0x080057D6,
                stock_set_pitch_on=0x08000E42, stock_set_pitch_off=0x08000E4A,
                stock_set_shape_on=0x08000EB2, stock_set_shape_off=0x08000EBA)
LABELS = dict(stock_control=0x08046BD4, stock_noted=0x08046BBE, stock_bend=0x08021E18,
              korg_tick=0x0802AA74, korg_wait=0x080091B2, korg_clock=0x0802AB7C, korg_tempo=0x0802AD00,
              korg_start=0x0802AD30, korg_note=0x08026E9C)
METER_LABELS, V_METER_LABELS = dict(korg_asked=0x0804E87A), dict(stock_audio=0x08001364)
V_PLUS_LABELS = dict(stock_attack=0x08006F28, stock_lfo1_wave=0x08000AFC, korg_vco_pitch=0x08000E2A, stock_shape=0x08000E9E,
                     stock_cutoff=0x080024D6, stock_resonance=0x08004330, stock_cross=0x080051BC, korg_level_out=0x080019E8,
                     korg_amp_level=0x08000FA2, korg_parameter=0x080014B0)
# Version 2 has more code than fits there: the mod matrix is in a second blank part of each chip's flash (start, end).
CODE_2, V_CODE_2 = (0x08079240, 0x0807B000), (0x0800EA10, 0x0800F000)
# Version 2: the control interrupt's copy in the voice chip's RAM, see mod/voice/ram.c. Its table of vectors needs a
# multiple of 512. Korg's routine and the constants it reads keep their distance, and our hooks fit in between.
R_VECTORS, R_TICK = 0x2000DE00, 0x2000DFA0
TICK, TICK_END, POOL, POOL_END, VECTORS = 0x080007E0, 0x08000C3C, 0x080012F8, 0x08001318, 0x194
# The part of the VPM engine that runs from RAM: the second half of its loop, with the constants it reads, and the
# functions that look up a wave, which go into a part of the copy that nothing reaches. The pointers to them.
R_ENGINE = 0x2000EAE4
ENGINE, ENGINE_END, LOOP, LOOP_BACK = 0x08006A34, 0x08006E14, 0x0800673A, 0x08006BBE
WAVES, WAVES_END, WAVES_AT = 0x080055BE, 0x0800568C, 0x08006C56
WAVE_POINTERS = ((0x2000BE24, 0x080055BE), (0x2000BE40, 0x0800561E), (0x2000BE5C, 0x0800561E), (0x2000BE9C, 0x080055BE))
V_NEW_PLUS = ((0x0C, 7, 'lfo_random'), (0x0D, 4, 'lfo1_shape'), (0x0E, 8, 'lfo_routes'), (0x0F, 7, 'matrix_slot'))
# PROGRAM EDIT pages with three stock entries, and what they get: names and numbers
PAGES = ((0x0806F7EC, (('EG Type', 0xE0), ('EG Sustain', 0xE1), ('EG Release', 0xE2))),
         (0x0806F778, (('LFO2 Wave', 0xE3), ('LFO2 Mode', 0xE4), ('LFO2 Target', 0xE5), ('LFO2 Rate', 0xE6),
                       ('LFO2 Int', 0xE7), ('LFO2 Target Osc', 0xE8), ('LFO2 Key Sync', 0xE9),
                       ('LFO2 Voice Sync', 0xEA))))
# Version 2: LFO2 and LFO3 have pages of their own, steps 2 and 3, which stock leaves empty (address, entries, title).
# Their entries have the same numbers, see lfo_of_page in mod/lfos.c.
PLUS_PAGES = (PAGES[0], (0x0806F778, (('LFO1 Wave', 0xEB),)),
              (0x0806F534, PAGES[1][1], 'LFO2'),
              (0x0806F5A8, tuple((n.replace('LFO2', 'LFO3'), i) for n, i in PAGES[1][1]), 'LFO3'))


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


def compile_mod(src=os.path.join(ROOT, 'mod'), files=None, base=CODE, labels=LABELS, kind='basic', data=(), second=None):
    """Returns (bytes at base, {name: address}). data: labels of data. second: (files, (start, end)) for the second
    part of the flash, its bytes are then in the names as 'second part': (start, bytes)"""
    files = files or ('hooks.s', 'eg.c', 'lfos.c' if kind in PLUS else 'lfo2.c')
    meter = kind in METERS and files != ('tick.s',)
    with tempfile.TemporaryDirectory() as t:
        elf, out = os.path.join(t, 'mod.elf'), os.path.join(t, 'mod.bin')
        ld = os.path.join(t, 'mod.ld')
        with open(ld, 'w') as f:
            for n, a in labels.items():
                f.write('%s = 0x%08X;\n' % (n, a | 1))
            for n, a in dict(data).items():
                f.write('%s = 0x%08X;\n' % (n, a))
            if second:
                f.write('SECTIONS { .second 0x%08X : { *second_*.o(.text* .rodata*) } }\n' % second[1][0])
            f.write('SECTIONS { . = 0x%08X; .text : { *(.text*) *(.rodata*) }\n'
                    '.data : { *(.data*) *(.bss*) *(COMMON) }\n'
                    'ASSERT(SIZEOF(.data) == 0, "variables must use the State struct")\n'
                    '/DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) *(checks) } }\n' % base)
        gcc = (tool('arm-none-eabi-gcc'), '-mcpu=cortex-m4', '-mthumb', '-mgeneral-regs-only', '-Os',
               '-ffreestanding', '-fno-builtin', '-fno-tree-loop-distribute-patterns', '-Wall', '-Wextra', '-Werror',
               '-I', src, *(('-DMETER', '-Wa,--defsym,METER=1') if meter else ()),
               *(('-DPLUS', '-Wa,--defsym,PLUS=1') if kind in PLUS else ()))
        objects = []
        for n in second[0] + (('meter.c',) if meter else ()) if second else ():
            objects.append(os.path.join(t, 'second_%s.o' % n))
            run(*gcc, '-c', '-o', objects[-1], os.path.join(src, n))
        run(*gcc, '-nostdlib', '-Wl,--no-warn-rwx-segments', '-Wl,-e,0', '-T', ld, '-o', elf,
            *(os.path.join(src, n) for n in files + (('meter.c',) if meter and not second else ())), *objects)
        run(tool('arm-none-eabi-objcopy'), '-O', 'binary', '-j', '.text', elf, out)
        syms = {n: int(a, 16) for a, _, n in
                (line.split() for line in run(tool('arm-none-eabi-nm'), '--defined-only', elf).splitlines())}
        if second:
            run(tool('arm-none-eabi-objcopy'), '-O', 'binary', '-j', '.second', elf, out + '2')
            with open(out + '2', 'rb') as f:
                syms['second part'] = (second[1][0], f.read())
            if second[1][0] + len(syms['second part'][1]) > second[1][1]:
                raise BuildError('the second part is too long')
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


def branch_if_not_equal(at, to):
    d = to - (at + 4)
    if not -(1 << 20) <= d < 1 << 20:
        raise BuildError('branch too far')
    return struct.pack('<HH', 0xF040 | (d >> 20 & 1) << 10 | d >> 12 & 0x3F,
                       0x8000 | (d >> 18 & 1) << 13 | (d >> 19 & 1) << 11 | d >> 1 & 0x7FF)


METER_PATCHES = (
    (0x0801291A, '114a114c', 'h_block_in', 1),
    (0x0801297A, '114a114c', 'h_block_out', 1),
    (0x080125AA, '88f81c30', 'h_block_done', 1),
    (0x0802A318, '24f0affa', 'h_ask', 1),
    (0x08029FA0, '4b78703b', 'h_answer', 0))
PLUS_PATCHES = (
    (0x0802A7C8, 'fff734ba', 'h_wave1', 0),
    (0x0802A996, 'fff74db9', 'h_shot1', 0),
    (0x0802AAE4, 'fff78eff', 'h_lfo1_end', 1),
    (0x08023DEA, '06f0a1fe', 'h_lfo1_note', 1),
    (0x08047492, '987d9047', 'h_motion', 1),
    (0x08047582, '987d9047', 'h_motion_end', 1),
    (0x08045328, 'fff700fd', 'h_record', 1),
    (0x08045078, 'e5f754bb', 'h_target1', 0),
    (0x08045090, 'e5f748bb', 'h_int1', 0),
    (0x08023FB4, '099b0093', 'h_velocity', 1),
    (0x08046BD0, '2de9f04f', 'h_control', 0),
    (0x08046BB8, '044b03eb', 'h_control_noted', 0),
    (0x08021E14, 'f8b5334c', 'h_bend', 0),
    (0x080265AE, '1bf007bb', 'matrix_button', 0),
    (0x080265F6, '1bf07bbb', 'matrix_encoder', 0),
    (0x080266C2, '1bf0fbb9', 'matrix_switch', 0),
    (0x08026652, '1bf00dbc', 'matrix_knob', 0),
    (0x08026662, '1bf005bc', 'matrix_knob', 0))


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
        (0x08023DD0, '03f064f8', 'h_note', 1)) + (METER_PATCHES if 'h_block_in' in syms else ()) + (PLUS_PATCHES if 'h_wave1' in syms else ()))]
    # The task that sends to the voices had 400 bytes of stack and came within 32 of the end with
    # h_wait's work on it (stock: 104). It gets 712, in RAM that nothing uses.
    p += [(0x080280F0, bytes.fromhex('4ff4e471'), bytes.fromhex('4ff44071')),              # size: 0x300, was 0x1C8
          (0x08028128, struct.pack('<I', 0x2000BA08), struct.pack('<I', TX_TASK))]
    names = b''
    for page, entries, *title in PLUS_PAGES if 'h_wave1' in syms else PAGES:
        ptrs = []
        for n, _ in entries:
            ptrs.append(CODE + len(code) + len(names))
            names += n.encode() + b'\0'
        k, had = len(entries), 0 if title else 3
        if title:
            p.append((page, bytes(4), struct.pack('<I', CODE + len(code) + len(names))))
            names += title[0].encode() + b'\0'
        p.append((page + 4, struct.pack('<I', had), struct.pack('<I', had + k)))
        p.append((page + 8 + 4 * had, bytes(4 * k), struct.pack('<%dI' % k, *ptrs)))
        p.append((page + 0x38 + had, bytes(k), bytes(i for _, i in entries)))
    p.append((CODE, b'\xFF' * len(code + names), code + names))
    if 'second part' in syms:
        at, part = syms['second part']
        p.append((at, b'\xFF' * len(part), part))
    return p


def compile_voice(src=os.path.join(ROOT, 'mod'), kind='basic'):
    more = {**(V_METER_LABELS if kind in METERS else {}), **(V_PLUS_LABELS if kind in PLUS else {})}
    d, files = os.path.join(src, 'voice'), ('hooks.s', 'lfo.c')
    if kind not in PLUS:
        return compile_mod(d, files, V_CODE, {**V_LABELS, **more}, kind)
    size = len(ram_part(src, 0))
    at = V_END - (size + 15 & ~15)
    code, syms = compile_mod(d, ('hooks2.s', 'lfos.c', 'fixes.s', 'ram.c', 'matrix2.s'), V_CODE, {**V_LABELS, **more}, kind,
                             dict(ram_pieces=at, ram_vectors=R_VECTORS - 0x20000000, ram_engine=R_ENGINE - 0x20000000),
                             (('matrix.s', 'matrix.c'), V_CODE_2))
    syms['ram part'] = (at, ram_part(src, at))
    return code, syms


def ram_part(src, at):
    """What ram.c needs in the flash at this address: its list of pieces, our hooks for the RAM, and what is
    different there from Korg's own bytes. Code in RAM runs at 0x0000xxxx, but is written at 0x2000xxxx."""
    to = lambda a: a - TICK + R_TICK
    labels = {n: to(a) - 0x20000000 if TICK <= a < TICK_END else a for n, a in {**V_LABELS, **V_PLUS_LABELS}.items()}
    hooks = to(TICK_END) + 15 & ~15
    code, syms = compile_mod(os.path.join(src, 'voice'), ('tick.s',), hooks - 0x20000000, labels, 'plus')
    if hooks + len(code) > to(POOL):
        raise BuildError('the hooks for the RAM are too long')
    own = [(hooks, code + bytes(-len(code) % 4))]
    for a, _, name in TICK_HOOKS:
        own.append((to(a), branch(to(a) - 0x20000000, syms[name])))
    own.append((R_VECTORS + 0xA4, struct.pack('<I', to(0x080007E4) - 0x20000000 | 1)))
    pieces = [(R_VECTORS, BASE, VECTORS), (to(TICK), TICK, TICK_END - TICK), (to(POOL), POOL, POOL_END - POOL)]
    # The engine. Its loop goes back to the flash by way of "ldr.w pc" at the end of the copy.
    to = lambda a: a - ENGINE + R_ENGINE
    back = to(ENGINE_END)
    pieces += [(R_ENGINE, ENGINE, ENGINE_END - ENGINE), (to(WAVES_AT), WAVES, WAVES_END - WAVES)]
    own.append((R_ENGINE, bytes.fromhex(ENGINE_HAD)))
    own.append((to(LOOP_BACK), branch_if_not_equal(to(LOOP_BACK), back)))
    own.append((back, struct.pack('<HHI', 0xF8DF, 0xF000, LOOP | 1)))
    own += [(p, struct.pack('<I', to(WAVES_AT) - 0x20000000 + f - WAVES | 1)) for p, f in WAVE_POINTERS]
    data, start = b'', at + 12 * (len(pieces) + len(own) + 1)
    for a, d in own:
        pieces.append((a, start + len(data), len(d)))
        data += d
    return b''.join(struct.pack('<3I', a, b, n // 2) for a, b, n in pieces) + bytes(12) + data


ENGINE_HAD = 'd4f8b011'                             # Korg's instruction where h_engine takes over
# The places in Korg's control interrupt that lead to ours
TICK_HOOKS = ((0x08000880, '387c00b3', 'h_vco'), (0x08000C04, '07f16005', 'h_idle'), (0x08000AC2, 'd21824bf', 'h_lfo1'),
              (0x08000B12, 'ec6aa868', 'h_lfo1_out'))


def voice_patches(code, syms, kind='basic'):
    """(address, stock bytes, new bytes)"""
    p = [(at, bytes.fromhex(old), branch(at, syms[name], link)) for at, old, name, link in (
        (0x080057D0, '204a0221', 'h_flash', 0),
        (0x08000E3E, '187c18b1', 'h_set_pitch', 0),
        (0x08000EAE, '587c18b1', 'h_set_shape', 0),
        (0x08000F06, '022806d2', 'lfo_row', 0),
        (0x08002746, 'b4f88c30', 'h_note', 1),
        (0x0800344C, 'b4f88c30', 'h_note', 1)) + (() if kind in PLUS else (   # version 2: in the RAM's copy, see ram_part
        (0x08000880, '387c00b3', 'h_vco', 0),
        (0x08000C04, '07f16005', 'h_idle', 0),
        (0x08000B54, '07f19005', 'h_lfo', 0)))]
    meter = 'h_audio' in syms
    for n, size, name in V_NEW + (((0x0B, 2, 'load_ask'),) if meter else ()) + (V_NEW_PLUS if kind in PLUS else ()):
        p.append((V_LENGTHS + 2 * n, bytes(2), struct.pack('<H', size)))
        p.append((V_COMMANDS + 4 * n, bytes(4), struct.pack('<I', syms[name] | 1)))
    for n, old, name in ((0x39, 0x0800236D, 'lfo1_amounts'), (0x4D, 0x0800243D, 'lfo1_targets')):
        p.append((V_COMMANDS + 4 * n, struct.pack('<I', old), struct.pack('<I', syms[name] | 1)))
    if meter:                                        # the audio interrupt's entry in the vector table
        p.append((0x0800007C, struct.pack('<I', 0x08001365), struct.pack('<I', syms['h_audio'] | 1)))
    if kind in PLUS:
        p.append((V_COMMANDS + 4 * 0x38, struct.pack('<I', 0x08002343), struct.pack('<I', syms['lfo1_rate'] | 1)))
        p.append((0x0800593C, bytes.fromhex('fbf71aff'), branch(0x0800593C, syms['lfo_rates'], 1)))
        p.append((0x08006F24, bytes.fromhex('67ee807a'), branch(0x08006F24, syms['h_attack'])))
        p.append((ENGINE, bytes.fromhex(ENGINE_HAD), branch(ENGINE, syms['h_engine'])))
        p.append((0x080058F6, bytes.fromhex('fbf7fbff'), branch(0x080058F6, syms['ram_start'], 1)))
        for at, old, name in ((0x0800258E, 'fef74cbc', 'h_m_pitch'), (0x08000E9A, '022832d2', 'h_m_shape'),
                              (0x080024D2, '80f30d00', 'h_m_cutoff'), (0x0800432C, '114b10b5', 'h_m_resonance'),
                              (0x080051B8, 'b1f5005f', 'h_m_cross'), (0x08001438, '2e4bd860', 'h_m_mlevel'),
                              (0x08002586, '198203e0', 'h_m_mpitch'), (0x0800250A, 'fef74abd', 'h_m_amp'),
                              (0x080014AC, '134b1b68', 'h_m_param')):
            if name in syms:                            # the last one isn't in the build with the load meters
                p.append((at, bytes.fromhex(old), branch(at, syms[name])))
        for at, old in ((0x0800268C, 'fff7acf9'), (0x080033B8, 'fef716fb'), (0x08002A08, 'fef7eeff')):
            p.append((at, bytes.fromhex(old), branch(at, syms['h_m_level'], 1)))
        for at, part in (syms['ram part'], syms['second part']):
            p.append((at, b'\xFF' * len(part), part))
    p.append((0x080001FC, b'\1\2', bytes(BUILDS[kind]['voice'])))
    p.append((V_CODE, b'\xFF' * len(code), code))
    return p


def build(vsb, src=os.path.join(ROOT, 'mod'), kind='basic'):
    plist = patches(*compile_mod(src, labels={**LABELS, **(METER_LABELS if kind in METERS else {})}, kind=kind,
                                 second=(('matrix.c',), CODE_2) if kind in PLUS else None))
    vlist = voice_patches(*compile_voice(src, kind), kind)
    new = patching.make(vsb, plist, vlist, BUILDS[kind]['version'])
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


def patch_data(vsb, plist, vlist, kind='basic'):
    """What patch.py needs, so that users need no compiler"""
    return {'format': patching.FORMAT, 'name': 'Minilogue XD Extended',
            'version': '%d.%02d' % BUILDS[kind]['version'], 'voice_version': '%d.%02d' % BUILDS[kind]['voice'],
            'stock': {'file': 'minilogue_xd_SYSTEM_ver0210.vsb', 'sha256': STOCK_SHA256},
            'output': {'file': 'minilogue_xd_SYSTEM_ver%02d%02d.vsb' % BUILDS[kind]['version'], 'sha256': hashlib.sha256(vsb).hexdigest()},
            'source_sha256': source_hash(), 'compiler': run(tool('arm-none-eabi-gcc'), '-dumpfullversion').strip(),
            'main': patching.to_json(plist), 'voice': patching.to_json(vlist)}


if __name__ == '__main__':
    args = sys.argv[1:]
    kind = '-'.join(k for k in ('plus', 'meter') if '--' + k in args) or 'basic'
    data = '--data' in args
    args = [a for a in args if a not in ('--meter', '--plus', '--data')]
    if len(args) > 1 or kind in METERS and data or any(a.startswith('-') for a in args):
        sys.exit(__doc__)
    if args:
        os.environ['XD_VSB'] = args[0]
    try:
        vsb, plist, vlist = build(stock(), kind=kind)
    except (BuildError, patching.PatchError) as e:
        sys.exit('ERROR: %s' % e)
    d = os.path.join(ROOT, 'build')
    os.makedirs(d, exist_ok=True)
    name = os.path.join(d, 'minilogue_xd_SYSTEM_ver%02d%02d.vsb' % BUILDS[kind]['version'])
    with open(name, 'wb') as f:
        f.write(vsb)
    with open(os.path.join(d, 'main.bin'), 'wb') as f:
        f.write(xdfw.split(vsb)[1][:xdfw.MAIN])
    with open(os.path.join(d, 'voice.bin'), 'wb') as f:
        f.write(xdfw.check(vsb)['voice'])
    for part, at, old, new in [('main', *p) for p in plist] + [('voice', *p) for p in vlist]:
        print(part, '%08x %4d bytes' % (at, len(new)), (old.hex() + ' -> ' + new.hex()) if len(new) < 16 else '')
    print('wrote', name)
    if hashlib.sha256(vsb).hexdigest() == TESTED[kind]:
        print('It is byte for byte the file that was tested on a Module.')
    else:
        print('WARNING: this is not a file that was tested on a Module.' if TESTED[kind] is None else
              'WARNING: this is not the file that was tested on a Module. The source or the compiler differs.')
        if data:
            sys.exit('ERROR: patch data is only made from the tested file')
    if data:
        name = os.path.join(ROOT, 'patch', 'extended-%d.%02d.json' % BUILDS[kind]['version'])
        os.makedirs(os.path.dirname(name), exist_ok=True)
        with open(name, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(patch_data(vsb, plist, vlist, kind), f, indent=1)
            f.write('\n')
        print('wrote', name)
