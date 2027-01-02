# Minilogue XD Extended

An unofficial mod of Korg's minilogue xd firmware 2.10. There are two versions:

| | 3.00 | 4.16 |
|---|---|---|
| **More envelope types.** The second envelope (EG) can be AR, ADSR or ASR, with its own sustain and release. | Yes | Yes |
| **A second LFO** for each voice, with its own wave, mode, target, rate and intensity | Yes | Yes |
| **A third LFO** for each voice, with the same settings | | Yes |
| **Three more waves** for every LFO: reverse saw, sample & glide, sample & hold | | Yes |
| **An LFO can move another LFO's rate** | | Yes |
| **A mod matrix** with eight slots per program. LFOs, envelopes, velocity, key, aftertouch, joystick, CV, a random value and the voice's number can move pitch, shape, filter, cross mod, levels, LFO rates and the amounts of other slots. | | Yes |
| **A fix of a fault in Korg's firmware:** the short noise at the first notes of some multi engine VPM sounds after power-on | | Yes |

**Choose 3.00** if you want to stay as close to stock as possible, and **4.16** if you want all of it. You can change from one to the other later. [What 3.00 changes in the stock firmware](docs/HOW-IT-WORKS.md#what-300-changes-in-short) has a short overview.

**4.16 is the more involved patch.** It still runs almost all of Korg's original code, but to make room for a third LFO, two time-critical parts of the voice code now run from the voice chips' RAM instead of their slower flash memory. They do the same work, just faster. The mod matrix adds its part inside Korg's own code for pitch, shape, filter, cross mod and levels. Without a slot in use, that part is 0. 4.16 also fixes a short noise in the stock firmware, heard on the first notes of some multi engine VPM sounds after power-on.

Everything has SHIFT shortcuts or menu entries, and is saved with your programs. Programs that don't use it load as before.

> **Use at your own risk.** This is an unofficial modification, not made, approved or supported by Korg. It was tested on one minilogue xd module. Flashing firmware can fail and could permanently damage your unit. Korg doesn't support modified firmware or downgrading. Korg's license agreement for the firmware restricts modifying it. Read it and decide for yourself.

## Status

Both versions passed their tests on one desktop module. The unit shows **system 3.00 with voice 1.06**, or **system 4.16 with voice 1.22**.

**If you have 4.00,** 4.16 adds the mod matrix. Everything else works the same, and your programs sound as before. If you go back to 4.00, programs play without the mod matrix there, and their slots are lost if you save them.

**If you have 2.16, update.** With LFO2 on, notes of heavy sounds could keep playing after you let go. Both new versions fix that. SHIFT + LFO MODE now picks the LFO, no longer SHIFT + LFO WAVE.

| Setup | Status |
|---|---|
| Desktop module, updated from Windows 10 | Tested, on one unit |
| Keyboard version and minilogue xd PW | **Not tested.** Korg uses the same updater for them. |
| Updating from a Mac | **Not tested** |
| Updating from Windows 11 24H2 or later | **Not tested.** Korg has [a notice about its USB driver](https://www.korg.com/news/2026/0312/) and [an article about its updater](https://support.korguser.net/hc/en-us/articles/56477643904921-The-system-updater-does-not-work-on-Windows-11-24H2-or-later) there. |
| Poly Chain | **Not tested** |

Good to know:

- **One thing works differently from stock even if you don't use the new features:** the voice chips' code runs faster, because the mod turns on the chips' flash caches. LFO2 needs that time. On heavy sounds, a few very short smoothing times get shorter, for example from about 1.4 to 0.5 ms.
- **4.16 can bring the voice chips close to their limit.** On the heaviest sound tested, with all three LFOs at their fastest and strongest, they were at up to 94 % of the time available, without clicks. That was measured before the mod matrix was added. In the emulator, eight slots in use made hardly any difference to it. With nonstop MIDI controller messages on top, the voice chips fell behind for moments there, which could be heard as clicks. Stock did that too in the same test.
- Voice Sync of LFO2 and LFO3 works in the emulator, but hasn't been checked by ear.
- Only a few user oscillators and effects were tried.
- The heaviest program measured already used 98 % of the time available for effects, with or without LFO2. Heavier effects could cause clicks.
- The mod only fits Korg's firmware 2.10.

## Getting it

This repository contains no Korg firmware files. You patch your own copy of Korg's 2.10 file.

1. Download **System Updater 2.10** from Korg's page for the [keyboard](https://www.korg.com/us/support/download/product/0/811/) or the [module](https://www.korg.com/us/support/download/product/0/819/), and extract it. The file you need from it is `minilogue_xd_SYSTEM_ver0210.vsb`.
2. Open the **[web patcher](https://fatrodzianko.github.io/Minilogue-XD-Extended/)**, choose that file and a version, and download the patched one. Everything happens in your browser, and nothing is uploaded.
3. Follow [Installing](docs/INSTALL.md) with the new `minilogue_xd_SYSTEM_ver0300.vsb` or `minilogue_xd_SYSTEM_ver0416.vsb`. It also covers backups, going back to stock, and what to do if something goes wrong.

The patcher accepts only Korg's unmodified 2.10 file, and only gives you a file if it's byte for byte the one that was tested. It doesn't change your file.

**With Python instead:** download this repository (**Code > Download ZIP**), extract it, open a terminal in its folder, and run this with the path to your file. It needs only [Python 3](https://www.python.org/downloads/).

```
python tools/patch.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --version 4.16
```

For the other version, write `--version 3.00`. `python tools/patch.py --list` shows both.

You can also [build it from source](docs/BUILDING.md).

Please don't share modified firmware files. They are still mostly Korg's.

## Controls in short

| Control | Does |
|---|---|
| SHIFT + EG TARGET | Envelope type: top AR, middle ADSR, bottom ASR |
| SHIFT + EG ATTACK | Sustain (ADSR and ASR) |
| SHIFT + EG DECAY | Release (ADSR) |
| PROGRAM EDIT, button 8 | EG Type, EG Sustain and EG Release, after the three stock entries |

The LFOs work differently in the two versions:

| Control | 3.00 | 4.16 |
|---|---|---|
| SHIFT + LFO WAVE | | More waves: top reverse saw, middle sample & glide, bottom sample & hold |
| SHIFT + LFO MODE | Which LFO the LFO section sets: top LFO1, middle LFO2 | The same, and bottom LFO3 |
| SHIFT + LFO TARGET | | Move another LFO's rate: top LFO1's, middle LFO2's, bottom LFO3's |
| PROGRAM EDIT | Button 7: all LFO2 settings | Button 2: LFO2, button 3: LFO3, button 7: LFO1's wave |

Only in 4.16:

| Control | Does |
|---|---|
| SHIFT + EDIT MODE | Opens the [mod matrix](docs/CONTROLS.md#the-mod-matrix-in-version-416). Buttons 1 to 8 go to a slot, and the same button again goes to the next column. 13 to 16 go left, down, up and right, and PROGRAM/VALUE changes the marked cell. |
| Any of the sound's knobs, while SRC or DST is marked in the matrix | Chooses that control instead of changing the sound. CUTOFF, for example, chooses the cutoff as the destination. The joystick works for SRC. [How that works](docs/CONTROLS.md#choosing-by-touch) |

More in [Controls](docs/CONTROLS.md), with pictures of the screens. [Example usage](docs/EXAMPLES.md) has six patches to try.

## What's here

| Path | Contents |
|---|---|
| `mod/` | The mod's source, in C and assembly. `mod/voice/` is the part for the voice chips. |
| `patch/` | The compiled mod and its list of changes, as data for the patchers. `versions.json` lists the versions they offer. |
| `web/` | The web page that patches in the browser |
| `tools/` | The patcher, the build script, the update file tools and the leak check |
| `tests/` | Tests that run Korg's own code, with and without the mod, in an emulator. They need your copy of Korg's file. |
| `docs/` | [Installing](docs/INSTALL.md), [Controls](docs/CONTROLS.md), [Example usage](docs/EXAMPLES.md), [How it works](docs/HOW-IT-WORKS.md), [Building](docs/BUILDING.md) |

## Credits

The packer in `tools/sqez.py` follows **ar002** by Haruhiko Okumura, whose source says: "You may copy, distribute, and rewrite this program freely."

The tests use [Unicorn](https://www.unicorn-engine.org/) and [Capstone](https://www.capstone-engine.org/).

## License

The code and documents in this repository are under the [MIT license](LICENSE). It doesn't cover Korg's firmware, which isn't included. The build script and the patch data contain a few short byte sequences from the firmware, to check that each change goes in the right place, and some of the mod's code follows or repeats short pieces of Korg's where it connects to it.

KORG and minilogue are trademarks of their owner. This project is not affiliated with or endorsed by Korg.
