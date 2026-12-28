# Controls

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

- **Sustain starts at 0, and release starts at the DECAY value.** So choosing a new type doesn't change the sound until you change a value.
- **The amp envelope still ends the note.** For a long filter release, AMP EG RELEASE must be long too.
- **With sustain at 0, you only hear the release** if you let go before the decay has finished.
- Values are kept when you change the type.
- A SHIFT knob that the current type doesn't use changes nothing. The screen shows the type instead.

## LFO2

**SHIFT + LFO WAVE picks which LFO the LFO section sets.** Top is LFO1, middle is LFO2, and the bottom does nothing.

While LFO2 is selected:

| Control | Sets | Screen |
|---|---|---|
| LFO WAVE | SQR, TRI or SAW | `LFO2 WAVE  TRI` |
| LFO MODE | 1-shot, normal or BPM | `LFO2 MODE  NORM` |
| LFO TARGET | Cutoff, shape or pitch | `LFO2 TRGT  CUTOFF` |
| LFO RATE | 0 to 1023, about 0.01 to 28 Hz. Note lengths in BPM mode. | `LFO2 RATE  511` |
| LFO INT | 0 to +511. With SHIFT, 0 to -511. | `LFO2 INT  +255` |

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

- **Turn up INT to hear LFO2.** It starts at 0.
- Both LFOs can move the same target. Their effects add up.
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
- **On stock 2.10, such a program plays with the AR envelope and without LFO2.** The settings stay in it, even if you save it there, unless you clear its sequence.

## What the new settings can't do

- They have no MIDI CC or NRPN numbers.
- They aren't recorded as motion sequences. Motion recorded for the LFO controls, and their MIDI CCs, always set LFO1.
- They aren't in the list of joystick, CV and aftertouch targets. The LFO targets there mean LFO1.
- Poly Chain isn't supported. Changing a new setting on one unit doesn't change it on the other.
