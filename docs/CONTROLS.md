# Controls

The envelope types are the same in both versions. The LFOs have [one part for 3.00](#lfo2-in-version-300) and [one for 4.00](#the-lfos-in-version-400). To hear what they can do, try the [example patches](EXAMPLES.md).

The screens here are redrawn. The texts are the unit's, but its letters look different.

## Envelope types

These apply to the second envelope, the one with ATTACK, DECAY, INT and TARGET. The amp envelope is unchanged.

| EG Type | While the key is held | After the key is released |
|---|---|---|
| AR (default) | Attack, then falls to 0 at the DECAY speed | Falls to 0 at the DECAY speed. Same as stock. |
| ADSR | Attack, then falls to the sustain level at the DECAY speed | Falls to 0 at the release speed |
| ASR | Attack, then falls to the sustain level at the DECAY speed | Falls to 0 at the DECAY speed |

| Control | Does | Screen |
|---|---|---|
| SHIFT + EG TARGET | Type: top AR, middle ADSR, bottom ASR | `EG TYPE  ADSR` |
| SHIFT + EG ATTACK | Sustain, 0 to 1023 | `EG SUSTAIN  512` |
| SHIFT + EG DECAY | Release, 0 to 1023 | `EG RELEASE  300` |
| PROGRAM EDIT, button 8 | EG Type, EG Sustain and EG Release, after the three stock entries | |

Moving a control with SHIFT shows:

![The three envelope popups](images/eg-popups.svg)

**PROGRAM EDIT, button 8.** Each press shows the next entry, and PROGRAM/VALUE changes it:

![The three envelope entries of the menu](images/eg-menu.svg)

- **Sustain starts at 0, and release starts at the DECAY value.** So choosing a new type doesn't change the sound until you change a value.
- **The amp envelope still ends the note.** For a long filter release, AMP EG RELEASE must be long too.
- **With sustain at 0, you only hear the release** if you let go before the decay has finished.
- Values are kept when you change the type.
- A SHIFT knob that the current type doesn't use changes nothing. The screen shows the type instead.

## LFO2 in version 3.00

For 4.00, see [the next part](#the-lfos-in-version-400).

**SHIFT + LFO MODE picks which LFO the LFO section sets.** Top is LFO1, middle is LFO2, and the bottom does nothing.

While LFO2 is selected:

| Control | Sets | Screen |
|---|---|---|
| LFO WAVE | SQR, TRI or SAW | `LFO2 WAVE  TRI` |
| LFO MODE | 1-shot, normal or BPM | `LFO2 MODE  NORM` |
| LFO TARGET | Cutoff, shape or pitch | `LFO2 TRGT  CUTOFF` |
| LFO RATE | 0 to 1023, about 0.01 to 28 Hz. Note lengths in BPM mode. | `LFO2 RATE  511` |
| LFO INT | 0 to +511. With SHIFT, 0 to -511. | `LFO2 INT  +255` |

![The LFO2 popups](images/lfo-popups-3.00.svg)

**PROGRAM EDIT, button 7** has all of LFO2's settings after the three stock entries, whichever LFO is selected:

| Entry | Values | Default |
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

- **Turn up INT to hear LFO2.** It starts at 0.
- Both LFOs can move the same target. Their effects add up.
- The unit goes back to LFO1 at power-on, when you load a program, and on Load Panel (SHIFT + WRITE).

## The LFOs in version 4.00

There are three LFOs, and all of them have the same waves, modes and targets.

**SHIFT + LFO MODE picks which LFO the LFO section sets:** top LFO1, middle LFO2, bottom LFO3.

| Control | Sets, for the LFO you picked | Screen, for example |
|---|---|---|
| LFO WAVE | SQR, TRI or SAW | `LFO3 WAVE  TRI` |
| SHIFT + LFO WAVE | Top reverse saw (RSAW), middle sample & glide (S&G), bottom sample & hold (S&H) | `LFO3 WAVE  S&G` |
| LFO MODE | 1-shot, normal or BPM | `LFO3 MODE  NORM` |
| LFO TARGET | Cutoff, shape or pitch | `LFO3 TRGT  CUTOFF` |
| SHIFT + LFO TARGET | Another LFO's rate: top LFO1's, middle LFO2's, bottom LFO3's. An LFO can't move its own rate. | `LFO3 TO  L1 RATE` |
| LFO RATE | 0 to 1023, about 0.01 to 28 Hz. Note lengths in BPM mode. | `LFO3 RATE  511` |
| LFO INT | 0 to +511. With SHIFT, 0 to -511. | `LFO3 INT  +255` |

The popups that 3.00 doesn't have:

![Popups of version 4.00](images/lfo-popups-4.00.svg)

**PROGRAM EDIT** has the settings too:

| Button | Has |
|---|---|
| 2 | All of LFO2's settings |
| 3 | All of LFO3's settings |
| 7 | LFO1 Wave with all six waves, after the three stock entries |

The pages of LFO2 and LFO3 have the entries of the table for 3.00 above, with the same defaults. Wave has the three new waves as well, and Target has the rates of the other two LFOs. This is button 3. Button 2 looks the same, with LFO2 in place of LFO3:

![The eight LFO3 entries of the menu](images/lfo3-menu-4.00.svg)

Button 7 has LFO1's wave after the three stock entries:

![The LFO1 Wave entry](images/lfo1-wave-4.00.svg)

- **Turn up INT to hear LFO2 or LFO3.** It starts at 0.
- Several LFOs can move the same target. Their effects add up.
- **Sample & hold** jumps to a random value at every cycle. **Sample & glide** slides from one random value to the next.
- **Reverse saw** is the saw turned around.
- **When an LFO moves another one's rate,** it works as if it turned that LFO's RATE knob, up and down from where it's set. INT is how far. The range ends where the knob's does.
- An LFO in BPM mode leaves the beat while another one moves its rate.
- To leave a rate target, choose a normal one with LFO TARGET. If the switch already stands there, move it away and back.
- The unit goes back to LFO1 at power-on, when you load a program, and on Load Panel (SHIFT + WRITE).

## Switches and knobs

- **If a switch already stands where you want it,** move it away and back. The menu avoids this.
- After a SHIFT move, a switch or knob may not match the normal setting it stands for. Moving it without SHIFT sets the normal value again.
- The global **Knob Mode** (Jump, Catch, Scale) also applies to the new values.
- The new popups always show, even when **Parameter Disp** is at Normal.
- As on stock, `*` means the value matches the saved program.

## Saving

Press WRITE as usual. The new settings are saved in a part of the program that stock firmware doesn't use, so old programs still work and sound the same.

- **Korg's Sound Librarian keeps the settings** when it receives and sends programs. Other editors haven't been checked.
- **On stock 2.10, such a program plays with the AR envelope and only LFO1.** The settings stay in it, even if you save it there, unless you clear its sequence.
- **On 3.00, a program made with 4.00 plays without LFO3,** with the normal waves and with the targets each LFO had before. The settings that are only in 4.00 are lost if you save it there.

## What the new settings can't do

- They have no MIDI CC or NRPN numbers.
- They aren't recorded as motion sequences. Motion recorded for the LFO controls, and their MIDI CCs, always set LFO1, with the stock waves and targets.
- They aren't in the list of joystick, CV and aftertouch targets. The LFO targets there mean LFO1.
- Poly Chain isn't supported, and it hasn't been tested. Changing a new setting on one unit doesn't change it on the other.
