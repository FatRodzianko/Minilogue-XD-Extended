# Controls

This page explains what the mod adds. Everything else works as in Korg's manual.

| You have | Read |
|---|---|
| **3.00** | [Before you start](#before-you-start), [Envelope types](#envelope-types), [LFO2 in version 3.00](#lfo2-in-version-300) |
| **4.16** | [Before you start](#before-you-start), [Envelope types](#envelope-types), [The LFOs in version 4.16](#the-lfos-in-version-416), [The mod matrix](#the-mod-matrix-in-version-416) |

Then see [Saving](#saving) and [What the new settings can't do](#what-the-new-settings-cant-do). To learn by trying, go to the [example patches](EXAMPLES.md).

The screens here are redrawn. The texts are the unit's, but its letters look different.

## Before you start

You reach the new settings in two ways:

- **With SHIFT:** hold SHIFT and move a control. It then sets something else, and the screen shows what. "SHIFT + EG TARGET" means: hold SHIFT and move the EG TARGET switch.
- **In the menu:** most are in PROGRAM EDIT too, after Korg's own entries.

With SHIFT, keep in mind:

- **If a switch already stands where you want it,** move it away and back. The unit only notices movement. The menu avoids this.
- **A switch or knob can end up in a place that doesn't match its normal setting,** because you moved it for something else. Nothing is wrong. Moving it without SHIFT sets the normal value again.
- The global **Knob Mode** also applies to the new values.
- The new values always show on the screen when you change them, even when **Parameter Disp** is at Normal.
- As on stock, `*` means the value matches the saved program.

## Envelope types

The stock EG, the envelope with ATTACK, DECAY, INT and TARGET, rises when you press a key and then falls all the way to 0. It can't stay at a level while you hold the key. The mod adds two types that can: **ADSR** and **ASR**. They add a **sustain** level, where the envelope stays until you let go. ADSR also has its own **release** time.

![The three envelope types](images/eg-shapes.svg)

| EG Type | While you hold the key | After you let go |
|---|---|---|
| AR (default) | Attack, then falls to 0 at the DECAY speed | Falls to 0 at the DECAY speed. Same as stock. |
| ADSR | Attack, then falls to the sustain level at the DECAY speed | Falls to 0 at the release speed |
| ASR | Attack, then falls to the sustain level at the DECAY speed | Falls to 0 at the DECAY speed |

The type is for this envelope only. The amp envelope is unchanged.

### Trying it

1. Take a sound where you hear the EG, for example with **EG TARGET** at CUTOFF and **EG INT** turned up. With EG INT at 0, you hear no difference between the types.
2. Hold **SHIFT** and move **EG TARGET** to the middle: `EG TYPE  ADSR`.
3. Still holding SHIFT, turn **EG ATTACK** to about the middle: `EG SUSTAIN  512`. Let go of SHIFT.
4. Hold a key. The filter no longer closes all the way: it stays partly open until you let go.

[Example 2](EXAMPLES.md#2-an-adsr-envelope-on-the-filter) is a whole patch with it.

### All envelope controls

| Control | Does | Screen, for example |
|---|---|---|
| SHIFT + EG TARGET | Type: top AR, middle ADSR, bottom ASR | `EG TYPE  ADSR` |
| SHIFT + EG ATTACK | Sustain, 0 to 1023 | `EG SUSTAIN  512` |
| SHIFT + EG DECAY | Release, 0 to 1023. Only for ADSR. | `EG RELEASE  300` |

![The three envelope popups](images/eg-popups.svg)

They're also in **PROGRAM EDIT, button 8**. Each press of the button shows the next entry, first Korg's three and then these:

![The three envelope entries of the menu](images/eg-menu.svg)

Good to know:

- **Sustain starts at 0, and release starts at the DECAY value.** So choosing a new type doesn't change the sound until you change a value.
- **The amp envelope still ends the note.** For a long filter release, AMP EG RELEASE must be long too.
- **With sustain at 0, you only hear the release** if you let go before the decay has finished.
- **A knob that the type doesn't use changes nothing.** With ASR, for example, SHIFT + EG DECAY only shows `EG TYPE  ASR`, because ASR has no release of its own.
- The values are kept when you change the type.

## LFO2 in version 3.00

For 4.16, see [the next part](#the-lfos-in-version-416).

3.00 adds a second LFO. **LFO1** is the one Korg built in, and **LFO2** is the new one. It has the same settings as the stock LFO, and they work the same way. Both run at the same time, and both can move the same target. Their effects then add up.

There's only one LFO section on the panel, so you pick which LFO it sets:

1. Hold **SHIFT** and move **LFO MODE** to the middle: `LFO EDIT  LFO2`. Let go of SHIFT. The whole LFO section now sets LFO2, and LFO1 goes on as it was.
2. Turn up **LFO INT.** It starts at 0, so you don't hear LFO2 until you do.
3. Set the wave, mode, target and rate as you would for LFO1.
4. To go back to LFO1, hold **SHIFT** and move **LFO MODE** to the top. The bottom does nothing.

**You can see which LFO you're setting** when you move a control: the names of LFO2's values start with `LFO2`. The unit goes back to LFO1 at power-on, when you load a program, and on Load Panel (SHIFT + WRITE).

While LFO2 is picked:

| Control | Sets | Screen, for example |
|---|---|---|
| LFO WAVE | SQR, TRI or SAW | `LFO2 WAVE  TRI` |
| LFO MODE | 1-shot, normal or BPM | `LFO2 MODE  NORM` |
| LFO TARGET | Cutoff, shape or pitch | `LFO2 TRGT  CUTOFF` |
| LFO RATE | 0 to 1023, about 0.01 to 28 Hz. Note lengths in BPM mode. | `LFO2 RATE  511` |
| LFO INT | 0 to +511. With SHIFT, 0 to -511. | `LFO2 INT  +255` |

![The LFO2 popups](images/lfo-popups-3.00.svg)

**PROGRAM EDIT, button 7** has all of LFO2's settings after Korg's three entries, whichever LFO you've picked:

| Entry | Values | In a new program |
|---|---|---|
| LFO2 Wave | SQR, TRI, SAW | TRI |
| LFO2 Mode | 1-Shot, Normal, BPM | Normal |
| LFO2 Target | Cutoff, Shape, Pitch | Pitch |
| LFO2 Rate | 0 to 1023, or 16 steps in BPM mode | 680 |
| LFO2 Int | -511 to +511 | 0 |
| LFO2 Target Osc | All, VCO1+2, VCO2, Multi | All |
| LFO2 Key Sync | Off, On | Off |
| LFO2 Voice Sync | Off, On | Off |

![The eight LFO2 entries of the menu](images/lfo2-menu-3.00.svg)

Target Osc, Key Sync and Voice Sync are separate for each LFO. Korg's own three entries are LFO1's. In an empty program, Voice Sync is on for LFO1 and off for LFO2.

## The LFOs in version 4.16

4.16 has three LFOs. **LFO1** is the one Korg built in, and **LFO2** and **LFO3** are new. They have the same settings as the stock LFO, and those work the same way. All three also get three new waves, and each can move the rate of another one. They run at the same time, and can move the same target. Their effects then add up.

There's only one LFO section on the panel, so you pick which LFO it sets:

1. Hold **SHIFT** and move **LFO MODE**: top for LFO1, middle for LFO2, bottom for LFO3. The screen says, for example, `LFO EDIT  LFO2`. Let go of SHIFT. The whole LFO section now sets that LFO, and the others go on as they were.
2. For LFO2 or LFO3, turn up **LFO INT.** It starts at 0, so you don't hear them until you do.
3. Set the wave, mode, target and rate as usual.

**You can see which LFO you're setting** when you move a control: the names of LFO2's and LFO3's values start with `LFO2` or `LFO3`. The unit goes back to LFO1 at power-on, when you load a program, and on Load Panel (SHIFT + WRITE).

| Control | Sets, for the LFO you picked | Screen, for example |
|---|---|---|
| LFO WAVE | SQR, TRI or SAW | `LFO3 WAVE  TRI` |
| SHIFT + LFO WAVE | A new wave: top reverse saw, middle sample & glide, bottom sample & hold | `LFO3 WAVE  S&G` |
| LFO MODE | 1-shot, normal or BPM | `LFO3 MODE  NORM` |
| LFO TARGET | Cutoff, shape or pitch | `LFO3 TRGT  CUTOFF` |
| SHIFT + LFO TARGET | Another LFO's rate: top LFO1's, middle LFO2's, bottom LFO3's | `LFO3 TO  L1 RATE` |
| LFO RATE | 0 to 1023, about 0.01 to 28 Hz. Note lengths in BPM mode. | `LFO3 RATE  511` |
| LFO INT | 0 to +511. With SHIFT, 0 to -511. | `LFO3 INT  +255` |

![Popups of version 4.16](images/lfo-popups-4.16.svg)

### The three new waves

![Reverse saw, sample & glide, sample & hold](images/lfo-new-waves.svg)

Korg's saw jumps up and then falls slowly. The **reverse saw** is the other way around. **Sample & glide** and **sample & hold** take a new random value in each cycle, so LFO RATE sets how often that happens.

### An LFO that moves another LFO's rate

With SHIFT + LFO TARGET, an LFO doesn't move the sound itself. It makes another LFO faster and slower, as if it turned that one's RATE knob up and down from where it's set. INT is how far.

For example, LFO1 opens and closes the filter, and LFO3 moves the rate of LFO1. The filter then doesn't move at the same speed all the time. [Example 3](EXAMPLES.md#3-three-lfos-a-filter-that-never-repeats-itself) builds that step by step.

- **To stop it,** move LFO TARGET without SHIFT, to cutoff, shape or pitch. If the switch already stands there, move it away and back.
- An LFO can't move its own rate.
- The rate stops where the knob's range ends.
- An LFO in BPM mode leaves the beat while another one moves its rate.

### The LFOs in the menu

Everything is in **PROGRAM EDIT** too, whichever LFO you've picked:

| Button | Has |
|---|---|
| 2 | All of LFO2's settings |
| 3 | All of LFO3's settings |
| 7 | LFO1 Wave with all six waves, after Korg's three entries |

Buttons 2 and 3 have the same eight entries. For LFO2, the names start with LFO2:

| Entry | Values | In a new program |
|---|---|---|
| LFO3 Wave | SQR, TRI, SAW, Sample & Hold, Sample & Glide, Reverse Saw | TRI |
| LFO3 Mode | 1-Shot, Normal, BPM | Normal |
| LFO3 Target | Cutoff, Shape, Pitch, and the rates of the other two LFOs | Pitch |
| LFO3 Rate | 0 to 1023, or 16 steps in BPM mode | 680 |
| LFO3 Int | -511 to +511 | 0 |
| LFO3 Target Osc | All, VCO1+2, VCO2, Multi | All |
| LFO3 Key Sync | Off, On | Off |
| LFO3 Voice Sync | Off, On | Off |

![The eight LFO3 entries of the menu](images/lfo3-menu-4.16.svg)

Button 7 has LFO1's wave as its fourth entry:

![The LFO1 Wave entry](images/lfo1-wave-4.16.svg)

Target Osc, Key Sync and Voice Sync are separate for each LFO. Korg's own three entries on button 7 are LFO1's. In an empty program, Voice Sync is on for LFO1 and off for LFO2 and LFO3.

## The mod matrix in version 4.16

With the mod matrix, you connect things that move, such as an LFO, an envelope or the joystick, to things they should move, such as the pitch or the filter. Each connection is called a **slot**, and a program has eight of them.

A slot has three parts:

| On screen | Short for | Says | For example |
|---|---|---|---|
| **SRC** | Source | What does the moving | `LFO1` |
| **AMT** | Amount | How far it moves, from -511 to +511. With a minus, it moves the other way. | `+200` |
| **DST** | Destination | What is moved | `CUTOFF` |

This example says: LFO1 moves the cutoff of the filter by 200.

### Finding your way around

Hold **SHIFT** and press **EDIT MODE** in the normal play screen. The matrix opens. Each line is a slot, and one cell is always **marked**: it's shown dark on light. That's the cell you change.

![What the controls do in the matrix](images/matrix-controls.svg)

*The picture is simplified. The controls aren't where they are on the unit.*

There are two ways to get to a cell:

- **Step by step:** buttons **13** to **16** move one cell left, down, up or right.
- **Straight to a slot:** buttons **1** to **8** go to slots 1 to 8. You stay in the same column. Press the same button again for the next column.

![Six moves through the matrix](images/matrix-moves.svg)

- The screen has room for five slots. It scrolls when you go to slots 6 to 8.
- **Only the buttons that do something here are lit:** 1 to 8 and 13 to 16. The button of the slot you're in blinks. While the sequencer plays, its running light still shows on all 16.
- After you go to a slot, its button does nothing for a quarter of a second. So an accidental double press doesn't move you on.
- The buttons work this way even when the KEYBOARD switch is on. Notes over MIDI still play.
- The matrix opens again on the cell you left.

### Your first slot, step by step

This slot makes LFO1 open and close the filter. To hear it well, turn **CUTOFF** to about the middle first.

1. Hold **SHIFT** and press **EDIT MODE**. SRC of the first slot is marked. If another cell is marked, press button **1** until it is.
2. Turn **PROGRAM/VALUE** one step to the right: SRC says `LFO1`.
3. Press button **16**. Now AMT is marked.
4. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+200`. With SHIFT held, each step counts 25, without it 1.
5. Press button **16**. Now DST is marked.
6. Turn **PROGRAM/VALUE** to the right until DST says `CUTOFF`.
7. Hold a key: the filter opens and closes, again and again.
8. Press **EXIT** to leave the matrix. The slot goes on working. **LFO RATE** now sets how fast the filter moves.

![The screen after each step](images/matrix-first-slot.svg)

- **A slot does nothing until all three cells are set.** There's one exception: AMT can stay at 0 if [another slot moves it](#a-slot-that-moves-another-slots-amount).
- **To empty a slot,** turn SRC or DST all the way left, to `---`.
- **To save,** press **WRITE**, as for any program. The slots are part of the program. SHIFT with WRITE, MOTION, PLAY, REC or REST does nothing in the matrix, so Load Panel can't replace your sound by accident.

### Choosing by touch

You don't have to look for a source or destination in the list. You can also show the unit what you mean: **mark the cell, then move the control itself.** To choose the cutoff, for example, turn the CUTOFF knob.

1. Go to the **SRC** or **DST** cell you want to set.
2. Turn the knob a good way, in either direction. For the joystick, push it more than half of the way in the direction you want, then let go.
3. The cell shows the name. If it's the wrong one, move another control. The last one counts.

![Choosing a destination by turning its knob](images/matrix-touch.svg)

**Your sound doesn't change while you do this.** As long as SRC or DST is marked, the knobs only choose, and the setting of the knob stays as it was. When AMT is marked, they work as usual again.

**What a knob chooses depends on the column.** LFO RATE, for example, chooses the LFO itself under SRC, and the rate of that LFO under DST. The tables below show in the column **By touch** what to move for each source and destination. Those with a dash have no control of their own, so choose them with PROGRAM/VALUE.

- **For LFO2 and LFO3,** tell the unit first which LFO you mean: hold SHIFT and move LFO MODE to the top for LFO1, the middle for LFO2 or the bottom for LFO3. In the tables, that's the LFO you've **picked**. You can do this while the matrix is open. If the switch already stands there, move it away and back.
- A knob that isn't in the table for that column does nothing there.
- After choosing, the knob may not stand where its setting is. The global **Knob Mode** decides what its next turn does, as after loading a program.
- The joystick also bends the sound as usual while it chooses.

### Sources

These can go in the **SRC** column. **Direction** says which way a source can push a setting from where its knob is:

- **Both ways:** below the knob's position and above it. With `LFO1` on `CUTOFF`, the filter swings down and up around where CUTOFF is set. So set CUTOFF somewhere in the middle, with room on both sides.
- **Only up:** at rest the source does nothing, and from there it only adds. With `ENV2` on `CUTOFF`, the filter starts where CUTOFF is set, opens with the envelope and comes back. So set CUTOFF low, with room to open.

That's with a plus in AMT. With a minus it's turned around: "only up" becomes only down, and "both ways" still goes both ways, but down where it went up.

| SRC | What it is | Direction | By touch |
|---|---|---|---|
| `LFO1` | LFO1's wave at full size. Its INT doesn't matter here. | Both ways | LFO RATE or LFO INT, with LFO1 picked |
| `LFO2` | The same for LFO2 | Both ways | LFO RATE or LFO INT, with LFO2 picked |
| `LFO3` | The same for LFO3 | Both ways | LFO RATE or LFO INT, with LFO3 picked |
| `ENV1` | The amp envelope (AMP EG) | Only up | Any of the four AMP EG knobs |
| `ENV2` | The second envelope (EG). Its INT doesn't matter here. | Only up | EG ATTACK, EG DECAY or EG INT |
| `VELO` | How hard you play | Only up | - |
| `KEY` | Which key you play. Middle C is 0. | Both ways | - |
| `JOY X` | The joystick to the left and right, and MIDI pitch bend | Both ways | Push the joystick to the left or right, more than half of the way to its end |
| `JOY Y` | The joystick up and down. Over MIDI, CC 1 is up and CC 2 is down. | Both ways | Push the joystick up or down, more than half of the way to its end |
| `CV1` | The CV IN 1 jack. **CV IN Mode** must be at **Modulation**: PROGRAM EDIT, button 5. | Both ways | - |
| `CV2` | The CV IN 2 jack, with the same setting | Both ways | - |
| `RND` | A new random value each time you play a note, even the same key again. It stays while the note sounds. | Both ways | - |
| `AT` | Channel aftertouch over MIDI: how hard you press a key you're holding | Only up | - |
| `VOICE` | Which of the four voices plays the note: the full amount down, a third down, a third up, the full amount up | Both ways | - |

**An LFO with INT at 0 works here.** So you can use LFO2 or LFO3 only in the matrix.

- **Aftertouch** needs a MIDI keyboard that sends the channel kind. Korg's own **MIDI Aftertouch** setting of the program goes on beside it: PROGRAM EDIT, button 8. It adds LFO INT by default.
- **With `VOICE` in UNISON,** each voice always keeps its own place, so every note sounds the same. In POLY the unit picks a voice for each note, so the notes differ. With CUTOFF low, the darker voices can be too dark to hear.
- **The joystick also keeps its own jobs,** which are settings of the program. In an empty program, up adds LFO INT and down closes the filter.

### Destinations

These can go in the **DST** column. The third column says how far the full amount goes: AMT at +511, with the source at its highest.

| DST | What it moves | At full amount | By touch |
|---|---|---|---|
| `PITCH` | The pitch of VCO 1 and VCO 2 together | 4 octaves up | - |
| `VCO1 P` | The pitch of VCO 1 | 4 octaves up | VCO 1 PITCH |
| `VCO2 P` | The pitch of VCO 2 | 4 octaves up | VCO 2 PITCH |
| `VCO1 S` | The shape of VCO 1 | The knob's whole range | VCO 1 SHAPE |
| `VCO2 S` | The shape of VCO 2 | The knob's whole range | VCO 2 SHAPE |
| `CUTOFF` | The cutoff of the filter | The knob's whole range | CUTOFF |
| `RESO` | The resonance of the filter | The knob's whole range | RESONANCE |
| `X MOD` | The cross modulation depth | The knob's whole range | CROSS MOD DEPTH |
| `L1 RT` | The rate of LFO1 | The knob's whole range | LFO RATE, with LFO1 picked |
| `L2 RT` | The rate of LFO2 | The knob's whole range | LFO RATE, with LFO2 picked |
| `L3 RT` | The rate of LFO3 | The knob's whole range | LFO RATE, with LFO3 picked |
| `VCO1 L` | The level of VCO 1 in the mixer | The knob's whole range | VCO 1 in the mixer |
| `VCO2 L` | The level of VCO 2 in the mixer | The knob's whole range | VCO 2 in the mixer |
| `MULTI L` | The level of the multi engine in the mixer | The knob's whole range | MULTI in the mixer |
| `MULTI P` | The pitch of the multi engine | 4 octaves up | - |
| `MULTI S` | The shape of the multi engine | The knob's whole range | MULTI ENGINE SHAPE |
| `AMP` | How loud the voice is, for example for tremolo | From the quietest to full. The quietest isn't always silent. | - |
| `AMT 1` to `AMT 8` | The amount of [that slot](#a-slot-that-moves-another-slots-amount) | 511 more | - |
| `SHIFT S` | The multi engine's second setting, SHIFT + SHAPE | The knob's whole range | SHIFT + MULTI ENGINE SHAPE |

- **The matrix adds to everything else.** The knobs, EG INT and the LFO targets work as before.
- **Several slots can move the same destination.** Their amounts add up. The sum stops where the control's own range ends.

**For pitch, the amount isn't even.** Low numbers change it in tiny steps, for vibrato. High numbers change it in big steps, for sweeps. This is how far the pitch goes with the source at its highest:

| AMT | Semitones (12 are an octave) |
|---|---|
| 50 | 0.5 |
| 100 | 2 |
| 200 | 7 |
| 300 | 17 |
| 400 | 29 |
| 511 | 48 |

Good to know:

- **The matrix works out its values a few thousand times a second.** That's plenty for sweeps, envelopes and vibrato. An LFO's own target is smoother at the very fastest rates.
- An LFO in BPM mode leaves the beat while a slot is set to move its rate, even when the slot's source is at 0.
- While a slot moves an LFO's rate, **Voice Sync** only keeps the voices together if the source is the same for all of them, such as the joystick. With an envelope, `VELO`, `KEY`, `RND` or `VOICE`, each voice's LFO runs at its own speed.
- **`MULTI S` on NOISE depends on the noise type,** as the SHAPE knob does. The first type is a high-pass filter that's open at 0, so a lot of low end has to go before you notice much. The second is a low-pass filter that's closed at 0, so it's easier to hear it open.
- **What `SHIFT S` does depends on the engine.** On VPM, it's the ratio, which jumps in steps. On NOISE, only the fourth type uses it. On USR, it's whatever the oscillator uses it for.
- **The voices can't be panned.** On the xd, all four arrive at the effects as one mono signal.

### A slot that moves another slot's amount

A slot can also turn the amount of another slot up and down while you play. That's what the destinations `AMT 1` to `AMT 8` are for: `AMT 1` is the amount of slot 1, and so on. It works as if you changed the number on the screen, but the number there stays as it is.

Use it to bring something in and out, for example a vibrato that you only hear when you push the joystick up:

| | SRC | AMT | DST |
|---|---|---|---|
| Slot 1 | `LFO1` | 0 | `PITCH` |
| Slot 2 | `JOY Y` | +150 | `AMT 1` |

- **Slot 1 is the vibrato:** LFO1 moves the pitch. Its amount is 0, so you hear nothing yet.
- **Slot 2 turns it up:** with the joystick all the way up, slot 1 works as if its amount were +150. When you let go, it's back at 0.

[Example 6](EXAMPLES.md#6-using-one-slot-to-change-the-amount-of-another) does the same with an envelope, step by step.

Good to know:

- The amount stops at -511 and +511.
- Pulled below 0, the amount turns the movement around, as an AMT with a minus does.

## Saving

Press WRITE as usual. The new settings are saved with the program. Programs you made before still work and sound the same.

**If you open a program on other firmware:**

| Firmware | How a program with new settings plays there | If you save it there |
|---|---|---|
| Stock 2.10 | With the AR envelope and only LFO1 | The new settings stay in it, unless you clear its sequence. They're kept in an unused part of the sequence. |
| 3.00, if you made it on 4.16 | Without LFO3 and the mod matrix, with the normal waves, and with the targets each LFO had before | **The settings that only 4.16 has are lost.** Keep a copy first. |

**Korg's Sound Librarian keeps the settings** when it receives and sends programs. Other editors haven't been checked.

## What the new settings can't do

- They have no MIDI CC or NRPN numbers.
- They aren't recorded as motion sequences. Motion recorded for the LFO controls, and their MIDI CCs, always set LFO1, with the stock waves and targets.
- They aren't in Korg's list of joystick, CV and aftertouch targets. The LFO targets there mean LFO1. On 4.16, the joystick, CV and aftertouch can move more through the mod matrix.
- Poly Chain isn't supported, and it hasn't been tested. Changing a new setting on one unit doesn't change it on the other.
