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
```

This writes `build/minilogue_xd_SYSTEM_ver0216.vsb`. The script doesn't change Korg's file, and it never touches the unit. It stops if Korg's file isn't exactly 2.10, if a place to be changed doesn't hold the expected bytes, or if anything else would change.

**The last line must say:**

> It is byte for byte the file that was tested on a Module.

The file's SHA-256 is then `ddd54ade82190b5ac579c18c24ba1592cd2554c0d52da8d31fac40deebae3e3c`. If you get a warning instead, nobody has tested your file on a unit.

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

All 157 tests should pass, in about two to four minutes. A few of them fail if your compiler gives a different file than the tested one.

The emulator doesn't cover sound, real timing, the real panel, or the transfer to the unit.

`tests/stock_baseline.json` holds what stock does, as hashes and short messages. `tests/screens.json` holds hashes of the approved screens.

## The patch data

`tools/patch.py` doesn't compile anything. It reads `patch/extended-2.16.json`, which holds the compiled mod and every change. After changing anything in `mod/` or `tools/build_mod.py`, make it again:

```
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --data
```

This only works if the result is the tested file, whose SHA-256 is in `TESTED` in `tools/build_mod.py`. Change that only after testing your build on a unit. `tests/test_patch.py` fails if the data and the source don't match.

## The web page

`web/` holds the page that patches in the browser. It has no libraries and no build step. `web/patcher.js` does the same as `tools/patching.py`, with the same messages, and `tests/test_web.py` compares the two. To try it:

```
python web/stage.py build/site
python -m http.server 8000 --bind 127.0.0.1 --directory build/site
```

Then open `http://localhost:8000`. The first command puts the page and the patch data together in a new folder. Delete that folder before you run it again.

## The load meter

```
python tools/build_mod.py path/to/minilogue_xd_SYSTEM_ver0210.vsb --meter
```

This makes a test build with version 2.15. SHIFT + EG INT then shows, for example, `CPU 85%  LATE 0`, for the time since the last reading:

- **CPU** is the longest time the effects took for one block of sound, as a share of the time available.
- **LATE** counts the blocks that weren't finished in time.

Ignore the first reading after loading a program. Loading always shows a high value. In this build, SHIFT + EG INT doesn't change EG INT.

2.15 is a lower number than 2.16, so going from 2.16 to 2.15 needs **Skip Version Check** in Korg's updater. The voice firmware is the same in both.

## Changing the mod

- Read [How it works](HOW-IT-WORKS.md) first, above all [Speed](HOW-IT-WORKS.md#speed).
- Give your build its own version number, `VERSION` in `tools/build_mod.py`. Two different files with the same number are hard to tell apart on the unit.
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
| `tools/mockups_eg.py`, `mockups_lfo.py`, `mockups_sheet.py` | Make pictures of the new screens. The last one needs Pillow. The pictures show Korg's font, so they aren't in the repository. |
