# How it works

Notes for people who want to check or change the mod. Addresses are for Korg's firmware 2.10 and don't fit any other version.

How sure each finding is:

- **[run]**: Korg's own code was run in an emulator and did this.
- **[read]**: read from the code. Likely right, but not seen running.
- **[unit]**: seen or measured on the test module.
- **[guess]**: inferred.

## The chips

| Chip | Job |
|---|---|
| Main (STM32F4) | Panel logic, display, programs, sequencer, MIDI, effects. Updates the other chips. |
| Voice, four of them (STM32F4) | One per voice: envelopes, LFO, multi engine, control of the analog circuit |
| Panel (small MCU) | Reports knobs and switches, draws the display |

The main chip sends the voices short packets: a voice mask, a command number, then 7 bits per byte.

## The envelope

Korg's voice code already has everything ADSR needs. The main chip never uses it fully.

| Voice command | Meaning | Sent by stock? |
|---|---|---|
| `0x34` | attack | yes |
| `0x35` | decay | yes |
| `0x36` | sustain | never. The function that sends it exists, but nothing calls it. |
| `0x37` | release | yes, always a copy of decay |

With a sustain of 512 sent to Korg's unmodified voice code, the envelope held at 0.500 until note-off, then fell at the speed set by `0x37`. **[run]** So this part of the mod only changes the main chip: it sends sustain, and stops the copying for ADSR.

## LFO2

Korg's voice code has one LFO. The mod adds a second one to the same control interrupt, with new commands in unused numbers. In each, `n` is 0 for LFO2. A third LFO would be 1.

| Command | Data | Same format as LFO1's |
|---|---|---|
| `0x06` rate | n, 4 bytes | `0x38` |
| `0x07` amounts | n, pitch (3 bytes), cutoff (2), shape (2) | `0x39` |
| `0x08` wave | n, bits 0-1 wave, bit 2 one-shot, bit 3 restart at every note | `0x3A`, plus bit 3 |
| `0x09` targets | n, bits 0-2 pitch and 3-5 shape for VCO 1, VCO 2, multi engine | `0x4D` |
| `0x0A` restart | n | |

- All zeros is off, and start-up clears the state. So LFO2 is silent until it's told otherwise.
- Voices without the update ignore these commands.
- Packet lengths are in a second table at `0x0800d646`. A new command needs an entry there too.
- **Shape:** below its lowest value, Korg's shape either stops (square LFO) or folds back up (triangle and saw). With both LFOs on the shape, one square is enough to make it stop.
- The interface for user oscillators at `0x0800f000` hasn't moved.

The main chip keeps LFO2's settings, sends them, and does the restarts for tempo and voice sync. **Those restarts take another way than LFO1's.** Stock restarts LFO1 with a single byte that jumps the queue. LFO2 needs a packet, which can't be sent from an interrupt, so the interrupt wakes the sending task. The restart arrives after packets that are already waiting. How much later hasn't been measured.

## Changed places

### Main chip

The mod's code is 5,691 bytes at `0x0807cac0`, in a gap of 12.6 KB. Its data is at `0x20015800` (envelope) and `0x20015840` (LFO2), in RAM that stock clears at start-up and doesn't use.

| Address | Change |
|---|---|
| `0x08042044` | A knob moved |
| `0x08041b7e` | A switch moved |
| `0x0802a71a` | Decay is copied to release, except for ADSR |
| `0x08045fb6` | Before a program loads: read its settings and send them |
| `0x0805062c` | After its sequence is copied in: take our bits out of the edited copy |
| `0x08043e98` | WRITE: put them into the save buffer |
| `0x0801579c` | MIDI dump of the edited program: put them into the dump |
| `0x08048484` | The new popups also show at Parameter Disp Normal |
| `0x08046514`, `0x08046520`, `0x08046a2c`, `0x0804aece` | Menu: value, maximum, change, text |
| `0x0802b0fc` | Timer interrupt: LFO2's cycle |
| `0x080278ec` | Sending task: LFO2's restarts |
| `0x0801d460` | Tempo clock |
| `0x08018190`, `0x08018df2` | Tempo change |
| `0x0801b1b2` | Start of the arpeggiator |
| `0x08023dd0` | A note's voices are chosen: Key Sync and Voice Sync |
| `0x0806f778`, `0x0806f7ec` | PROGRAM EDIT pages for LFO and MODULATION: more entries |

The menu entries use numbers `0xe0` to `0xea`. Korg's parameter table isn't extended, because its size is built into many functions.

`0x080280f0` and `0x08028128` give the sending task a stack of 768 bytes at `0x20015a00`. Its own had 400, and LFO2's restarts came within 32 bytes of the end. **[run]**

The load meters add `0x0801291a`, `0x0801297a`, `0x080125aa`, `0x0802a318` and `0x08029fa0`. They're only in the test build.

### Voice chip

The code is at `0x0801eee0`. The main loop's part of the data is at `0x2000dc00`. What the control interrupt needs lies in unused bytes of Korg's own VCO and LFO records, so no extra address has to be loaded. **[run]**

| Address | Change |
|---|---|
| `0x080057d0` | The flash's instruction and data caches are switched on. Korg leaves them off. Prefetch stays off, as ST's errata ES0222 asks for where the ADC has to be accurate. |
| `0x08000880` | VCO pitch and shape, when LFO2 is on either VCO |
| `0x08000b54` | LFO2 itself, added to what Korg's code has just put out for LFO1. LFO2 has one target at a time. |
| `0x08000c04` | LFO2's phase moves on while the voice is silent |
| `0x08000e3e`, `0x08000eae` | New pitch and shape values wait for the interrupt when LFO2 is on that VCO |
| `0x08000f06` | Shape curve |
| `0x08002746`, `0x0800344c` | Restart at a new note |
| Command tables | Five new commands. `0x39` and `0x4D` go through our code. |
| `0x080001fc` | Version 1.06, or 1.05 in the test build |

## Storage in programs

A program is 1,024 bytes, and the main part is full. But each of the 64 motion steps has 6 bits that stock ignores: its read and write routines gave the same results with all of them 0 and all 1. **[run]** They're zero in all 200 factory programs.

Those are the top 6 bits of data byte 6 of each step. Taken step by step and slot by slot, highest bit first, they make 48 bytes:

| Byte | Contents |
|---|---|
| 0 | `0xe6`, our mark |
| 1 | Version, 1 |
| 2 | EG Type: 0 AR, 1 ADSR, 2 ASR |
| 3 | 1 if release was set. 0 means use decay. |
| 4-5, 6-7 | Sustain, release (0-1023, low byte first) |
| 8 | 1 if LFO2 is used. 0 means off, with the defaults. |
| 9 | LFO2 wave, mode and target, 2 bits each from the lowest |
| 10-11, 12-13 | LFO2 rate (0-1023), int (1-1023, 512 is none), low byte first |
| 14 | LFO2 target osc (2 bits), key sync, voice sync (1 bit each) |
| 15-45 | Zero. Free for later. Zero must always mean "as stock". |
| 46-47 | CRC-16 (start `0xffff`, polynomial `0x1021`) of bytes 0-45, low byte first |

- A wrong mark, CRC or value makes the program load as AR without LFO2.
- A program without any of our settings is saved byte for byte as on stock.
- The bits are cleared in the edited copy after loading. Otherwise, stock's sequence clear would think an empty sequence is in use.

## The update file

A 256-byte header, then one block of 768 KB. The file isn't encrypted, and no signature check was found. **[read]**

| Offset in the block | Contents |
|---|---|
| `0x00000` | Bootloader, 32 KB. Holds update mode. |
| `0x08000` | Main program. The packed panel image is at `0x621d0`. |
| `0x7fc00` | KORG mark, size and version |
| `0x7fd00` | Balancing word: the 16-bit words of the first 512 KB add up to 0 |
| `0x80000` | Table with the positions of the voice image and factory programs |
| `0x8000e` | Balancing word for the last 256 KB |
| `0x80030`, `0x95d74` | Packed voice image and packed factory programs |

- The packing is LHA's `-lh5-` method behind a small header with a CRC. The packer gives byte-identical output to Korg's for all three images, and Korg's own unpacker reads it correctly. **[run]**
- The new voice image is a little larger, so the factory programs move and the table is updated.
- The bootloader, the panel image and the factory programs aren't changed.
- The bootloader skips flash sectors that already match. So it isn't erased, and update mode should still work even if the mod doesn't start. **[read]**
- The voice chips are updated through ST's own loader, which is in read-only memory. So a failed voice update should be repeatable as long as the main chip runs. **[read]**

## Speed

**The main chip has almost no time to spare.** The effects work in blocks of 64 samples, 1.33 ms each. The heaviest program measured took 98 % of that at its longest, with LFO2 and without. **[unit]**

The timer interrupt that follows the LFO cycles runs 31,250 times a second, in the middle of the effects. An early version of the mod added every voice's phase each time, as stock does for LFO1. That was enough to cause clicks. The final version only counts down to the next cycle end:

| Timer interrupt, instructions | LFO2 unused | LFO2 used |
|---|---|---|
| Stock | 197 | |
| Early version | 208 | 277 |
| 2.16 | 201 | 206 |

Anything added to the main chip's interrupts has to fit in what's left. Measure it with the [load meter](BUILDING.md#the-load-meter) and heavy effects.

**The voice chip can run out of time too.** With 2.16, a heavy sound with LFO2 on may leave its main loop no time, and then notes don't end. These are figures for program 29 with four notes, from a private model of the unit at its slower setting. **[run]**

| | Voice chip load | Control interrupt's share |
|---|---|---|
| Stock | 89 % | 35.8 % |
| 2.16, LFO2 on pitch | 105 % | 44.8 % |
| 2.19, LFO2 off | 74 % | 34.6 % |
| 2.19, LFO2 on pitch | 82 % | 39.3 % |

## How it was tested

**In the emulator:**

- With the new features unused, a wide range of programs, notes and controls gives the same values, voice packets and voice outputs as stock.
- LFO2 is compared with stock's LFO1 doing the same things, over thousands of random actions.
- Settings are saved and loaded with all 200 factory programs. Every single wrong bit in the stored block is caught.
- Korg's own voice update routine sends exactly the new voice image.
- The new screens match the approved ones, pixel for pixel.

**On one module:** both updates, going back to stock, the envelope types, LFO2's targets, BPM mode, one-shot with Key Sync, saving, the librarian, a few programs with user oscillators, and heavy effects.

## Not verified

- The keyboard version. One stored byte tells the models apart, and the switches the mod uses are handled the same on both. **[read]**
- Poly Chain
- LFO2's Voice Sync, and LFO1 against LFO2, by ear
- Most user oscillators and effects
- Many hours of use

## Room for more

- **LFO3:** the bottom position of SHIFT + LFO WAVE is free, the voice commands have a number for it, and 31 bytes of program storage are left. The LFO menu page is nearly full, so it would need its own page.
- **MIDI:** NRPN numbers 13-15, 26-31, 38-39 and 81-95 are free in stock.
