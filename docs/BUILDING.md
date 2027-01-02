# Building

You only need this to change or check the mod. To install it, the [patcher](../README.md#getting-it) is enough.

## What you need

- **Python 3.** 3.15 was used. Older versions haven't been tried.
- **The Arm GNU toolchain** for `arm-none-eabi`. The tested files were made with **15.2.Rel1** on Windows. Another version may give a different file.
- **Korg's `minilogue_xd_SYSTEM_ver0210.vsb`**, from Korg's System Updater 2.10. Its SHA-256 is `e99b46209279c784ffb2413e04f24f05ab7e66fa57712f2a50eaa8120918cefe`.

The build script finds the toolchain in its usual folder on Windows or on the PATH. Otherwise, set `ARM_GCC` to its `bin` folder. Linux and Mac haven't been tried.

## Build

```
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --plus
```

The first one writes `build/minilogue_xd_SYSTEM_ver0300.vsb`, the second one `build/minilogue_xd_SYSTEM_ver0415.vsb`. The script doesn't change Korg's file, and it never touches the unit. It stops if Korg's file isn't exactly 2.10, if a place to be changed doesn't hold the expected bytes, or if anything else would change.

**The last line must say:**

> It is byte for byte the file that was tested on a Module.

The files' SHA-256 values are in `BUILDS` in `tools/build_mod.py`. If you get a warning instead, nobody has tested your file on a unit.

Next: [Installing](INSTALL.md).

## Tests

The tests run Korg's own code in an emulator, with and without the mod. They need the Python packages `unicorn` and `capstone`. Versions 2.1.4 and 5.0.7 were used. The tests of the web page also need [Node.js](https://nodejs.org/), version 22 or later. Version 24 was used.

`XD_VSB` tells them where Korg's file is. In PowerShell:

```
$env:XD_VSB = "C:\path\to\minilogue_xd_SYSTEM_ver0210.vsb"
python tests/run_all.py
```

On Linux or Mac:

```
XD_VSB=/path/to/minilogue_xd_SYSTEM_ver0210.vsb python3 tests/run_all.py
```

All 473 tests should pass. After you change the mod, those that need the new version tested on a unit are skipped as long as its `tested` in `tools/build_mod.py` is `None`. It takes about six minutes. A few of them fail if your compiler gives a different file than the tested one.

The emulator doesn't cover sound, real timing, the real panel, or the transfer to the unit.

`tests/stock_baseline.json` holds what stock does, as hashes and short messages. `tests/screens.json` holds hashes of the approved screens.

## The patch data

`tools/patch.py` doesn't compile anything. It reads `patch/extended-3.00.json` or `patch/extended-4.16.json`, which hold the compiled mod and every change. After changing anything in `mod/` or `tools/build_mod.py`, make both again:

```
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --data
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --plus --data
```

This only works if the results are the tested files, whose SHA-256 values are in `BUILDS`. Change those only after testing your build on a unit. `tests/test_patch.py` fails if the data and the source don't match.

### Offering another version

`patch/versions.json` lists the versions that both patchers offer. To add one, put its data file into `patch/` and add an entry with its version, a title, a sentence about it and the file's name. The web page asks which one to make, and `tools/patch.py` needs `--version`. The first entry is the one the web page starts with.

The files already on offer must stay byte for byte the same. The patchers check that each time.

## The web page

`web/` holds the page that patches in the browser. It has no libraries and no build step. `web/patcher.js` does the same as `tools/patching.py`, with the same messages, and `tests/test_web.py` compares the two. To try it:

```
python web/stage.py build/site
python -m http.server 8000 --bind 127.0.0.1 --directory build/site
```

Then open `http://localhost:8000`. The first command puts the page and the patch data together in a new folder. Delete that folder before you run it again.

## The two versions

`BUILDS` in `tools/build_mod.py` lists what can be built:

| Options | Makes |
|---|---|
| none | 3.00, version 1. The same as 2.19, but for the number and the switch that picks the LFO. |
| `--plus` | 4.16, version 2. 4.15 was its last test build. |
| `--meter` | 2.18, a test build: version 1 with the load meters. SHIFT + LFO WAVE picks the LFO here. |
| `--plus --meter` | 4.09, a test build: version 2 with the load meters. Not tested on a unit since the mod matrix was added. It has no room for the destination `SHIFT S`, and a slot on an LFO's rate waits for the next note in a silent voice. |

Version 2 is version 1 plus a fix in Korg's own code (`mod/voice/fixes.s`), a third LFO, three more waves for all LFOs, another LFO's rate as a target, and the mod matrix. The matrix is in `mod/matrix.c` and in `mod/voice` `matrix.c`, `matrix.s`, `matrix2.s` and `matrix.inc`. Both chips share the numbers in `mod/matrix.h`. Its LFOs have their own files, `mod/lfos.c` and in `mod/voice` `lfos.c`, `lfos.inc`, `hooks2.s` and `tick.s`. The rest is in the parts marked `PLUS`. Version 1 must stay byte for byte the tested file, whatever is added to version 2.

## The load meters

In the test builds, EG INT shows one of two readings while you hold SHIFT, each for the time since the last reading. SHIFT + EG INT doesn't change EG INT there.

- **Left half of the knob: the main chip**, for example `CPU 85%  LATE 0`. CPU is the longest time the effects took for one block of sound, as a share of the time available. LATE counts the blocks that weren't finished in time. Ignore the first reading after loading a program. Loading always shows a high value.
- **Right half: the voice chips**, for example `VCE 82%  LATE 0`, the highest of the four voices. `VCE --` means that not all voices have been asked since the last reading, so wait a second. `VCE FULL` means that a voice had no time to answer. Version 2 then shows `LATE --`, because the number of late blocks comes with the answers.

## Changing the mod

- Read [How it works](HOW-IT-WORKS.md) first, above all [Speed](HOW-IT-WORKS.md#speed).
- Give your build its own version number, in `BUILDS` in `tools/build_mod.py`. Two different files with the same number are hard to tell apart on the unit.
- Never change the first 32 KB of the main chip's firmware. Update mode is in there, and it's the way back.
- Run all tests before you flash anything, and make sure you can go back to stock.

## Before you commit

```
python tools/leak_check.py
```

It looks for firmware, personal paths and e-mail addresses in the files git would publish. Set `XD_VSB` too, so it can also search for pieces of Korg's firmware. Never commit `.vsb` files, unpacked firmware or decompiled code.

## Tools

| File | Does |
|---|---|
| `tools/patch.py` | The patcher for users |
| `tools/patching.py` | Applies the changes and does the checks, for both the patcher and the build script |
| `web/stage.py` | Puts the web page together |
| `tools/build_mod.py` | Compiles the mod and puts it into Korg's file. `patches()` and `voice_patches()` list every changed place. |
| `tools/xdfw.py` | Unpacks, repacks and checks an update file |
| `tools/sqez.py` | Packs and unpacks the images inside it |
| `tools/leak_check.py` | See above |
| `tools/screen.py` | Draws the unit's screen with Korg's own code |
| `tools/draw_screens.py` | Draws the screens in the guides, `docs/images/*.svg`, with a font made for them |
| `tools/mockups_eg.py`, `mockups_lfo.py`, `mockups_sheet.py` | Make pictures of the new screens. The last one needs Pillow. The pictures show Korg's font, so they aren't in the repository. |
