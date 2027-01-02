# How it works

Notes for people who want to check or change the mod. Addresses are for Korg's firmware 2.10 and don't fit any other version.

How sure each finding is:

- **[run]**: Korg's own code was run in an emulator and did this.
- **[read]**: read from the code. Likely right, but not seen running.
- **[unit]**: seen or measured on the test module.
- **[guess]**: inferred.

## What 3.00 changes, in short

Almost all of Korg's code stays as it is. The mod's own code sits in unused space, and Korg's code is changed only where it has to lead there.

| Part | What changes |
|---|---|
| **Envelope** | Korg's voice code can already do sustain and a separate release, but stock never uses them. 3.00 adds the controls and sends those values. |
| **LFO2** | New code in each voice, running right after LFO1. LFO1's own code stays Korg's. |
| **Panel and menus** | New SHIFT shortcuts, popups and PROGRAM EDIT entries |
| **Saving** | The new settings go into bits of a program that stock ignores. |
| **Speed of the voice chips** | Their flash caches are switched on. Korg leaves them off. |

**Why the caches are on:** the voice chips read their code from flash memory, which is slower than the processor. A cache keeps recently used code and data close by, so the chip waits less. On stock, the heaviest sounds leave little time, and LFO2 would need more than that: in 2.16, notes could keep playing after you let go. With the caches on, a voice chip has more time left than on stock, even with LFO2 running ([figures](#speed)).

**What that means for the sound:** Korg's code does the same work, only sooner. A few very short smoothing times depend on how fast the chip gets around, so on heavy sounds they get shorter, for example from about 1.4 to 0.5 ms. This is the one thing that differs from stock even if you don't use the new features.

The rest of this page has the details, and what version 4.16 adds.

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

Korg's voice code has one LFO. The mod adds a second one to the same control interrupt, with new commands in unused numbers. In each, `n` is 0 for LFO2. In version 2, 1 is LFO3.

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

The mod's code is 5,564 bytes in version 1 and 10,988 in version 2, at `0x0807cac0`, in a gap of 12.6 KB. Version 2 has another 3,048 bytes at `0x08079240`, in a gap of 7.4 KB. Its data is at `0x20015800` (envelope) and `0x20015840` (LFO2), in RAM that stock clears at start-up and doesn't use.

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

The load meters add `0x0801291a`, `0x0801297a`, `0x080125aa`, `0x0802a318` and `0x08029fa0`. They're only in the test builds.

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
| `0x080001fc` | The voice version: 1.06 in 3.00, 1.22 in 4.16 |

### Voice chip, only in version 2

| Address | Change |
|---|---|
| `0x08006f24` | The VPM engine has just worked out a new attack. A note that has started but hasn't left 0 gets it too. |

This fixes a fault in stock. A note's start copies the attack, but the engine only takes a program's settings in when it computes the next block of sound. So the first note after power-on rises with the engine's default attack, about 100 times slower than the programs' own. On a factory program with the CREEP type, that's about 10 ms of noise. **[unit]**, cause **[run]**

Version 2 also has a third LFO, and gives all of them three more waves: reverse saw, sample & glide and sample & hold.

| Address | Change |
|---|---|
| `0x08000ac2` | LFO1's fourth wave. Korg's code for it is there but can't be reached from the panel, and gives its random value for one step only. It now makes the three new waves. |
| `0x08000b12` | LFO1's wave value is ready. From here, version 2 has its own copy of what Korg's code does with it, and goes straight on with LFO2 and LFO3. So `0x08000b54` isn't changed. The chip's code cache holds only 1 KB, and each jump back and forth cost time. |
| `0x08000880` | VCO pitch and shape, when LFO2 or LFO3 is on either VCO |
| `0x08000c04` | As in version 1 for LFO2 and LFO3, and the random waves go on in a silent voice |
| `0x0800593c` | Main loop, the call before the LEDs: new rates for LFOs whose rate another one moves |

| Command | Data | |
|---|---|---|
| `0x08` | n, as before, plus bit 4 random, bit 5 glide, bit 6 LFO3 isn't used | LFO2's and LFO3's reverse saw is the saw with INT turned around |
| `0x0A` | n = 0 LFO2, 1 LFO3, 2 LFO1 | With a random wave: the cycle has ended |
| `0x0C` | n, value (4 bytes) | Restarts a random wave with this value |
| `0x38` | As Korg's, and LFO1's own rate is remembered | |
| `0x0D` | 2, bit 5 glide, bit 6 reverse | What LFO1's fourth wave is |
| `0x0E` | LFO1, LFO2, LFO3, 2 bytes each | For an LFO whose target is another one's rate: its INT, -511 to 511, plus 512, and which one from bit 10 (0 LFO1, 1 LFO2, 2 LFO3). Its amounts for pitch, shape and cutoff are 0 then. |

- Each voice draws its next value from the last one when its cycle ends. The main chip's restart comes a little before or after that, so the voice only draws at the restart if it hasn't just done so. Otherwise there would be two steps close together.
- With voice sync, the main chip computes the same row of values and sends them, so the voices can't drift apart. Without it, one short packet serves all voices. A value for each voice took so long to receive that the longest audio block rose by 10 % of the time available. **[emulator]**
- A restart moves a glide's start to where it is now, so it never jumps.
- Another LFO's rate as a target works as if the moving LFO turned that one's RATE knob: by INT knob steps times its wave value, from -1 to 1, up and down from the set rate. If two move the same one, their turns add up. The ends are the knob's own, 0.01 and 27.7 Hz.
- The voice's main loop works the new rate out every 0.1 ms, before Korg's work for the LEDs. So it costs the control interrupt nothing. It turns the set rate into a knob position and back by eight straight lines that follow Korg's curve within about 2 % or 3 knob steps. A rate from BPM mode works the same way, but the LFO leaves the beat while its rate moves.
- Only the voices know then when that LFO's cycle ends, so the main chip sends no restarts for it, except for a note with key sync and the start of the arpeggiator.
- Without such a target the output is the same bit for bit as without this feature. **[run]**
- LFO3 runs in each voice, right after LFO2 in the control interrupt, and does the same with the same settings, bit for bit. **[run]** Its data is at `0x2000dc38`. If it moves the same VCOs' pitch or shape as LFO2, the two share one sum, so the VCO part takes no longer than with LFO2 alone.
- Three LFOs together can leave Korg's shape table, which one alone can't. So their sum is held at its ends.
- A program that doesn't use LFO3 costs the voices no more time than without it. On the heaviest sound we know, with sample & glide on all LFOs, LFO3 adds 2 % of the time available on CUTOFF and 3 % on SHAPE. **[emulator]**
- Running one LFO3 for all voices would save little: making the wave is only about 1 % of that. The rest is adding it to pitch, shape or cutoff, which each voice would still have to do. Voice Sync gives the same result.

**The control interrupt runs from RAM.** It runs 81,000 times a second, and the sound engine pushes it out of the chip's 1 KB code cache again and again, so it kept waiting for the flash. At start-up, `mod/voice/ram.c` puts a copy of it into unused RAM.

| Address | |
|---|---|
| `0x080058f6` | Start-up, just before the timers start: makes the copy and switches over |
| `0x2000de00` | Table of vectors, the flash's with the control interrupt's changed |
| `0x2000dfa0` to `0x2000ead7` | Korg's routine, copied from the chip's own flash, and our hooks, linked for this place |
| `0x0801fa10` | In the flash: our part of it, and the list of what goes where |

- ST's manual (RM0368, 2.3.1) says that code in RAM is only fast if the RAM is also shown at address 0. So the code runs at `0x0000dfa0`, and the table of vectors is read from the flash's or the copy's own address, never from 0.
- Korg's code reads a low address in one case: a note before any engine has been chosen. It then finds 0, which means silence. **[run]**
- The hooks are only in the copy, and the routine in the flash stays Korg's. With LFO3 off, output and RAM are the same bit for bit as in version 1, which runs from the flash. **[run]**

**A part of the VPM engine runs from RAM too.** Its loop for one sample, with the functions that look up a wave, is longer than the code cache, so nearly every line of it was read from the flash again each time. With the second half of the loop and those functions in RAM, the first half fits the cache.

| Address | |
|---|---|
| `0x08006a34` | The loop goes on in the copy at `0x2000eae4`, which comes back to `0x0800673a` |
| `0x2000be24`, `0x2000be40`, `0x2000be5c`, `0x2000be9c` | The engine's pointers to the wave functions lead to the copy |

- The whole loop in RAM would cost time instead: most of its instructions are 32 bits long, and its data is in the same RAM.
- Every sample is the same as from the flash. **[run]** The longest audio block falls by 4 to 5 % of the time available in the emulator, and from 84 to 76 % on a unit, on factory program 29. **[unit]**
- With sample and glide on both LFOs and LFO2 on SHAPE, the unit showed 90 to 91 %, and 94 % at most. **[unit]**
- The emulator's normal timing shows about 11 % too little for the voice chips. The control interrupt's part was measured on a unit: 84 % instead of 87 % on factory program 29. **[unit]**
- The stack has 4.3 KB left and used at most 552 bytes. **[emulator]**

### Main chip, only in version 2

| Address | Change |
|---|---|
| `0x0802a7c8`, `0x0802a996` | LFO1's wave and one-shot go to the voices. Choosing one of Korg's waves ends a new one. The exception is MIDI CC 57 with the wave on the same switch position: Korg's code ignores a value that hasn't changed. |
| `0x0802aae4` | Timer interrupt, LFO1's cycle has ended. With a random wave, the sending task sends the restart. If another LFO moves LFO1's rate, only restarts from notes and the arpeggiator go out. |
| `0x08023dea` | Key sync restarts LFO1. With a random wave, the voices already have the restart and the new value, before the note. |
| `0x08047492`, `0x08047582`, `0x08045328` | A motion of LFO1's wave or target has only Korg's three. While it plays one, the program keeps its new wave or target, which comes back after it. Choosing a new one isn't recorded as a motion. |
| `0x08041b7e` | The same hook as in version 1. SHIFT + LFO TARGET makes another LFO's rate the target. |
| `0x08045078`, `0x08045090` | LFO1's target and INT go to the voices, whether they come from the panel, the menu, MIDI, a motion or the joystick. If LFO1's target is another LFO's rate, INT goes there. Choosing one of Korg's targets ends that, except by MIDI CC 56 with the target Korg's code has already. |
| `0x0806f534`, `0x0806f5a8`, `0x0806f778` | Menu pages of buttons 2, 3 and 7. LFO3's entries on button 3 have the same numbers as LFO2's, because too few are free. The open page tells them apart. |

LFO3's settings and timing are at `0x20015d00`.

## The mod matrix, only in version 2

The main chip has the screen, the controls and the slots, and sends the slots to the voices. Each voice works out its own values, because most sources differ from voice to voice.

**In the voice chip,** the main loop adds up the slots, at most every 0.1 ms. With eight slots it does that about 4,600 times a second on factory program 29, and about 3,000 times in the heaviest sound, once for each audio block. **[emulator]** The control interrupt only adds one value to the multi engine's shape, which the main loop has ready for it, so the LFOs keep their time and smoothness. The sums are added inside Korg's own functions, on the way from a setting to the sound. So they're there whatever makes Korg's code work out the value again.

| Address | Change |
|---|---|
| `0x0800258e` | The pitch of VCO 1 and 2 |
| `0x08002586` | The pitch of the multi engine |
| `0x08000e9a` | Shape |
| `0x080024d2` | Cutoff, after key track |
| `0x0800432c` | Resonance |
| `0x080051b8` | Cross modulation depth |
| `0x0800268c`, `0x080033b8`, `0x08002a08` | The levels of VCO 1 and 2. Korg's calls that silence them stay as they are. |
| `0x08001438` | The level of the multi engine |
| `0x0800250a` | The amp's level, from the velocity and the program |
| `0x080014ac` | SHIFT + SHAPE of the multi engine, on the way to the engine, at most every ms. An engine may have much to do for it. |
| LFO1's output, in the control interrupt | The shape of the multi engine |

| Command | Data | |
|---|---|---|
| `0x0f` | slot, source, destination, amount plus 512 (2 bytes) | Slot `0x7f` empties them all. |
| `0x0f` | 8 to 11 or 13, value (2 bytes, `0x2000` is the middle), 0, 0 | Where the joystick (X, Y), CV IN (1, 2) or aftertouch is. Only sent while a slot uses it. |
| `0x0f` | 14, value (the same way) | Bits 0 and 1: LFO2 or LFO3 has a reverse saw. The voices play a saw then, with its INT turned around, so the matrix has to turn it around as well. Sent with each wave. |

- **Velocity** goes to the voices in bits of a note's flags that Korg leaves 0. Korg's own fields hold it only as far as AMP VELOCITY and EG VELOCITY let it through.
- **RND** is drawn in the voice at each note, from the time and the voice's number.
- **An LFO's rate** uses the same code as the rate target of the LFOs, and their turns add up. While a slot moves a rate, only the voices know when a cycle ends. So the main chip doesn't start that LFO over then, except for a note or the arpeggiator. When the slot is emptied, one cycle can be cut short until the two are in step again.
- **The slots are worked out before a note starts,** so its first moment already has the right values. When the last slot of a destination is emptied, it goes back to its normal value.
- **Slots that move an amount are worked out first,** so the other slots have it at once, also at a note's start. An amount that moves one of those comes one pass later. A slot with an amount of 0 is sent to the voices only if another one moves it.
- **Pitch follows a curve:** the semitones grow with the square of the amount, up to 48.
- With no slot in use, the voices get the same values as without the matrix. **[run]**
- With eight slots in use on a sound with VPM and two VCOs, the longest audio block takes 51.8 % of the time available, against 51.4 % without slots. **[emulator]** On the heaviest sound it stayed the same, about 75 %, when that was measured with 4.11. **[emulator]**
- The code is at `0x0800ea10`, 1,468 of 1,520 bytes, just below the user oscillators' part. Its data is at `0x2000dd20`.
- In a silent voice, only the LFOs' rates and the amounts of other slots move. That way Voice Sync keeps the LFOs together when a note comes later. The rest waits for the note.

**In the main chip:**

| Address | Change |
|---|---|
| `0x080265ae`, `0x080265f6`, `0x08026652`, `0x08026662` | Buttons, the PROGRAM/VALUE knob and the other knobs: the matrix's screen gets them first while it's open |
| `0x080266c2` | A switch moved. Korg's code redraws the button lights when the KEYBOARD switch moves, so the matrix sets its own again. |
| `0x08023fb4` | A note goes to the voices: its velocity goes along |
| `0x08046bd0`, `0x08046bb8`, `0x08021e14` | The joystick, CV IN or their MIDI messages moved |

- The last values of a knob's turn arrive up to 0.1 s after it. For 0.2 s after a button, the values of a knob that has just chosen a cell are ignored. Otherwise, the end of the turn would change the sound or the next cell.
- The panel chip already ignores a button's contact for 20 ms after each change, but Korg's menus have nothing against a real double press. **[read]** So the matrix ignores the button of a slot for 0.25 s after it went there.
- Its state is at `0x20015e00`.

The source and destination numbers are stored in programs, so they must never change. They're in `mod/matrix.h`. New ones come after them. A slot with a number the firmware doesn't know counts as empty.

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
| 15-21 | Only version 2: LFO3, as bytes 8-14 |
| 22 | Only version 2: bit 0 LFO1, bit 1 LFO2, bit 2 LFO3 has the second wave of its switch position. The normal wave setting keeps the first one, and that's what version 1 and stock play. |
| 23 | Only version 2: the target is another LFO's rate. Two bits each for LFO1, LFO2 and LFO3, from the lowest, with the number of that LFO, or 0. Anything else makes the whole byte count as 0. The normal target setting is kept, and that's what version 1 and stock play. |
| 24-43 | Only version 2: the mod matrix. 20 bits for each of the eight slots, low bits first: source (4), destination (5), amount (10, signed), 0. All 0 is an empty slot. |
| 44-45 | Zero. Free for later. Zero must always mean "as stock". |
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

Anything added to the main chip's interrupts has to fit in what's left. Measure it with the [load meter](BUILDING.md#the-load-meters) and heavy effects.

**The voice chip can run out of time too.** With 2.16, a heavy sound with LFO2 on may leave its main loop no time, and then notes don't end. These are figures for program 29 with four notes, from a private model of the unit at its slower setting. **[run]**

| | Voice chip load | Control interrupt's share |
|---|---|---|
| Stock | 89 % | 35.8 % |
| 2.16, LFO2 on pitch | 105 % | 44.8 % |
| 3.00, LFO2 off | 74 % | 34.6 % |
| 3.00, LFO2 on pitch | 82 % | 39.3 % |

## How it was tested

**In the emulator:**

- With the new features unused, a wide range of programs, notes and controls gives the same values, voice packets and voice outputs as stock.
- LFO2 is compared with stock's LFO1 doing the same things, over thousands of random actions.
- Settings are saved and loaded with all 200 factory programs. Every single wrong bit in the stored block is caught.
- Korg's own voice update routine sends exactly the new voice image.
- The new screens match the approved ones, pixel for pixel.

**On one module:** both updates, going back to stock, the envelope types, LFO2's targets, BPM mode, one-shot with Key Sync, saving, the librarian, a few programs with user oscillators, and heavy effects. For version 2 also LFO3, the new waves, the rate targets, all three LFOs on the heaviest sound, and the mod matrix.

## Not verified

- The keyboard version. One stored byte tells the models apart, and the switches the mod uses are handled the same on both. **[read]**
- Poly Chain
- Voice Sync of LFO2 and LFO3, by ear
- Most user oscillators and effects
- Many hours of use

## Room for more

- **Program storage:** bytes 44 and 45 are free. So is one bit of each slot, but 4.16 takes a slot with that bit set as empty. Source 15 and destinations 27 to 31 are free too.
- **The voice chip's flash** is nearly full in version 2: 8 bytes are left behind the mod's code, and 52 behind the matrix's.
- **The main chip's flash** has 1.6 KB left in version 2 behind the mod's code, and 4.6 KB behind the matrix's.
- **MIDI:** NRPN numbers 13-15, 26-31, 38-39 and 81-95 are free in stock.
