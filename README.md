# Minilogue XD Extended

An unofficial mod of Korg's minilogue xd firmware 2.10. It adds:

- **More envelope types.** The second envelope (EG) can be AR, ADSR or ASR, with its own sustain and release. AR, the stock envelope, is the default.
- **A second LFO** for each voice, with its own wave, mode, target, rate and intensity.

Both have SHIFT shortcuts and menu entries, and are saved with your programs. Programs that don't use them load as before.

> **Use at your own risk.** This is an unofficial modification, not made, approved or supported by Korg. It was tested on one minilogue xd module. Flashing firmware can fail and could permanently damage your unit. Korg doesn't support modified firmware or downgrading. Korg's license agreement for the firmware restricts modifying it. Read it and decide for yourself.

## Status

The current version shows as **system 2.19 with voice 1.06**. It passed its test on one desktop module on 2026-12-29.

**If you have 2.16, update.** With LFO2 on, notes of heavy sounds could keep playing after you let go. 2.19 fixes that.

| Setup | Status |
|---|---|
| Desktop module, updated from Windows 10 | Tested, on one unit |
| Keyboard version and minilogue xd PW | **Not tested.** Korg uses the same updater for them. |
| Updating from a Mac | **Not tested** |
| Updating from Windows 11 24H2 or later | **Not tested.** Korg has [a notice about its USB driver](https://www.korg.com/news/2026/0312/) and [an article about its updater](https://support.korguser.net/hc/en-us/articles/56477643904921-The-system-updater-does-not-work-on-Windows-11-24H2-or-later) there. |
| Poly Chain | **Not tested** |

Good to know:

- **One thing works differently from stock even if you don't use the new features:** the voice chips' code runs faster, because the mod turns on the chips' flash caches. LFO2 needs that time. On heavy sounds, a few very short smoothing times get shorter, for example from about 1.4 to 0.5 ms.
- Korg's own firmware can make a short noise at the first notes of some multi engine VPM sounds after power-on. This version leaves that as it is.
- LFO2's Voice Sync works in the emulator, but hasn't been checked by ear.
- Only a few user oscillators and effects were tried.
- The heaviest program measured already used 98 % of the time available for effects, with or without LFO2. Heavier effects could cause clicks.
- The mod only fits Korg's firmware 2.10.

## Getting it

This repository contains no Korg firmware files. You patch your own copy of Korg's 2.10 file.

1. Download **System Updater 2.10** from Korg's page for the [keyboard](https://www.korg.com/us/support/download/product/0/811/) or the [module](https://www.korg.com/us/support/download/product/0/819/), and extract it. The file you need from it is `minilogue_xd_SYSTEM_ver0210.vsb`.
2. Open the **[web patcher](https://fatrodzianko.github.io/Minilogue-XD-Extended/)**, choose that file, and download the patched one. Everything happens in your browser, and nothing is uploaded.
3. Follow [Installing](docs/INSTALL.md) with the new `minilogue_xd_SYSTEM_ver0219.vsb`. It also covers backups, going back to stock, and what to do if something goes wrong.

The patcher accepts only Korg's unmodified 2.10 file, and only gives you a file if it's byte for byte the one that was tested. It doesn't change your file.

**With Python instead:** download this repository (**Code > Download ZIP**), extract it, open a terminal in its folder, and run this with the path to your file. It needs only [Python 3](https://www.python.org/downloads/).

```
python tools/patch.py path/to/minilogue_xd_SYSTEM_ver0210.vsb
```

If there's more than one version to choose from, the web page asks which one you want, and the Python patcher needs `--version`, for example `--version 2.19`. `--list` shows them all.

You can also [build it from source](docs/BUILDING.md).

Please don't share modified firmware files. They are still mostly Korg's.

## Controls in short

| Control | Does |
|---|---|
| SHIFT + EG TARGET | Envelope type: top AR, middle ADSR, bottom ASR |
| SHIFT + EG ATTACK | Sustain (ADSR and ASR) |
| SHIFT + EG DECAY | Release (ADSR) |
| SHIFT + LFO WAVE | Which LFO the LFO section sets: top LFO1, middle LFO2 |
| PROGRAM EDIT, button 7 | All LFO2 settings, after the three stock entries |
| PROGRAM EDIT, button 8 | EG Type, EG Sustain and EG Release, after the three stock entries |

More in [Controls](docs/CONTROLS.md).

## What's here

| Path | Contents |
|---|---|
| `mod/` | The mod's source, in C and assembly. `mod/voice/` is the part for the voice chips. |
| `patch/` | The compiled mod and its list of changes, as data for the patchers. `versions.json` lists the versions they offer. |
| `web/` | The web page that patches in the browser |
| `tools/` | The patcher, the build script, the update file tools and the leak check |
| `tests/` | Tests that run Korg's own code, with and without the mod, in an emulator. They need your copy of Korg's file. |
| `docs/` | [Installing](docs/INSTALL.md), [Controls](docs/CONTROLS.md), [How it works](docs/HOW-IT-WORKS.md), [Building](docs/BUILDING.md) |

## Credits

The packer in `tools/sqez.py` follows **ar002** by Haruhiko Okumura, whose source says: "You may copy, distribute, and rewrite this program freely."

The tests use [Unicorn](https://www.unicorn-engine.org/) and [Capstone](https://www.capstone-engine.org/).

## License

The code and documents in this repository are under the [MIT license](LICENSE). It doesn't cover Korg's firmware, which isn't included. The build script and the patch data contain a few short byte sequences from the firmware, to check that each change goes in the right place, and some of the mod's code follows or repeats short pieces of Korg's where it connects to it.

KORG and minilogue are trademarks of their owner. This project is not affiliated with or endorsed by Korg.
