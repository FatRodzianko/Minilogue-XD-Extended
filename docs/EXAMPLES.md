# Example usage

Three patches to try. Each starts from an empty program, so you hear only what the steps set.

| Example | Works on | Shows |
|---|---|---|
| [1. Two LFOs](#1-two-lfos-moving-filter-and-pwm) | 3.00 and 4.00 | LFO1 on the filter, LFO2 on the pulse width of VCO2 only |
| [2. ADSR](#2-an-adsr-envelope-on-the-filter) | 3.00 and 4.00 | A long decay to a sustain level, and a shorter release |
| [3. Three LFOs](#3-three-lfos-a-filter-that-never-repeats-itself) | 4.00 | LFO1 on the filter, LFO2 on the pulse width, and LFO3 changing the speed of LFO1 at random |

The values are starting points. A few steps more or less don't matter. All controls are explained in [Controls](CONTROLS.md).

## Before you start

- **Your saved programs are safe.** The steps only change the sound you're editing, until you save over a program with WRITE.
- **To see the numbers while you turn stock knobs,** set **Parameter Disp** to **All**: press EDIT MODE until the screen says GLOBAL EDIT, then button 8, and turn PROGRAM/VALUE to the right. Press EXIT.
- **On the desktop module, turn the KEYBOARD switch off** while you use the menus. With it on, the 16 buttons play notes.
- **If a switch already stands where a step wants it,** move it away and back.

## 1. Two LFOs: moving filter and PWM

A slow pad. LFO1 opens and closes the filter. LFO2 changes the pulse width of VCO2 and leaves VCO1 alone, which makes the sound wide and lively.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | VCO 2 WAVE | SQR |
   | VCO 2 PITCH | Slightly sharp, about +12 cents (`+12C`) |
   | VCO 2 SHAPE | Middle, about 512 |
   | MIXER VCO 2 | Fully right |
   | CUTOFF | About 450 |
   | RESONANCE | About 250 |
   | AMP EG ATTACK | About 250 |
   | AMP EG RELEASE | About 550 |

3. **LFO1, the filter.** Set **LFO TARGET** to **CUTOFF**, **RATE** to about 200 and **INT** to about 120. Hold a key: the filter moves up and down about once in 5 seconds.
4. **LFO2, the pulse width.** Hold **SHIFT** and move **LFO MODE** to the middle: `LFO EDIT  LFO2`. Let go of SHIFT.
5. Set **LFO TARGET** to **SHAPE**, **RATE** to about 300 and **INT** to about 200.
6. **Only VCO2.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Open **LFO2 Target Osc**:
   - On 3.00, press button **7** nine times.
   - On 4.00, press button **2** six times.
7. Turn **PROGRAM/VALUE** until the screen says **VCO2**. Press **EXIT**.

![LFO2 Target Osc set to VCO2](images/example-target-osc.svg)

**If the filter jumps when you add a note:** in an empty program, LFO1 has **LFO Voice Sync** on. If you hold a key and press another one, LFO1 starts over for the notes you're already holding too, and the filter suddenly drops back from where it had opened to. To let each note finish its own movement, turn it off: press **EDIT MODE** until the screen says **PROGRAM EDIT**, press button **7** three times, until the screen says **LFO Voice Sync**, turn **PROGRAM/VALUE** to **Off**, and press **EXIT**.

**Try:** turn VCO 1 down in the mixer to hear the PWM alone. Play a chord: LFO2 runs separately in each voice unless you turn on LFO2 Voice Sync.

## 2. An ADSR envelope on the filter

The filter opens with the note, closes slowly to a level where it stays, and closes quickly when you let go. The stock envelope has no sustain and no release time of its own.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | CUTOFF | About 300 |
   | RESONANCE | About 300 |
   | AMP EG RELEASE | About 800 |
   | EG ATTACK | Fully left |
   | EG DECAY | About 850 |
   | EG INT | About +40 % |
   | EG TARGET | CUTOFF |

3. **The envelope type, sustain and release.** Hold **SHIFT** and set:

   | Control, with SHIFT held | Value | Screen |
   |---|---|---|
   | EG TARGET | Middle | `EG TYPE  ADSR` |
   | EG ATTACK | About 400 | `EG SUSTAIN  400` |
   | EG DECAY | About 300 | `EG RELEASE  300` |

4. Let go of SHIFT. Hold a key for about 6 seconds, then let go. The filter closes slowly and stops at the sustain level. After you let go, it closes the rest of the way in about half a second.

**AMP EG RELEASE has to be longer than EG RELEASE.** The amp envelope still ends the note, and with a short one you wouldn't hear the filter close.

**Try:** hold SHIFT and move EG TARGET to the top (AR) while you play. The filter then falls all the way while you hold the key, as on stock.

## 3. Three LFOs: a filter that never repeats itself

Only on 4.00. A slow pad: LFO1 opens and closes the filter, and LFO2 changes the pulse width of VCO2. LFO3 picks a new speed for LFO1 every 2 seconds or so, so the filter doesn't move the same way each time.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | VCO 2 WAVE | SQR |
   | VCO 2 PITCH | Slightly sharp, about +12 cents (`+12C`) |
   | VCO 2 SHAPE | Middle, about 512 |
   | MIXER VCO 2 | Fully right |
   | CUTOFF | About 450 |
   | RESONANCE | About 250 |
   | AMP EG ATTACK | About 250 |
   | AMP EG RELEASE | About 550 |

3. **LFO1, the filter.** Set **LFO TARGET** to **CUTOFF**, **RATE** to about 200 and **INT** to about 120. Hold a key: the filter moves up and down about once in 5 seconds.
4. **LFO2, the pulse width.** Hold **SHIFT** and move **LFO MODE** to the middle: `LFO EDIT  LFO2`. Let go of SHIFT.
5. Set **LFO TARGET** to **SHAPE**, **RATE** to about 300 and **INT** to about 200.
6. **LFO3, the speed of LFO1.** Hold **SHIFT** and move **LFO MODE** to the bottom: `LFO EDIT  LFO3`.
7. Still holding SHIFT, move **LFO WAVE** to the bottom: `LFO3 WAVE  S&H`.
8. Still holding SHIFT, move **LFO TARGET** to the top: `LFO3 TO  L1 RATE`. Let go of SHIFT.
9. Set **RATE** to about 260 and **INT** to about 150.
10. **LFO2 on VCO2 only.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **2** six times, until the screen says **LFO2 Target Osc**. Turn **PROGRAM/VALUE** until the screen says **VCO2**. Press **EXIT**.
11. Hold a key for a while. Without LFO3, the filter would always take about 2.3 seconds from one end of its movement to the other. Now it's sometimes about half a second and sometimes several seconds.

**If the filter jumps when you add a note:** in an empty program, LFO1 has **LFO Voice Sync** on. If you hold a key and press another one, LFO1 starts over for the notes you're already holding too, and the filter suddenly drops back from where it had opened to. To let each note finish its own movement, turn it off: press **EDIT MODE** until the screen says **PROGRAM EDIT**, press button **7** three times, until the screen says **LFO Voice Sync**, turn **PROGRAM/VALUE** to **Off**, and press **EXIT**.

**Try:**

- **Smoother:** hold SHIFT and move LFO WAVE to the middle, sample & glide (`S&G`). LFO1 then speeds up and slows down gradually.
- **Wilder:** turn up INT while LFO3 is picked.
- **The pulse width instead:** hold SHIFT and move LFO TARGET to the middle. LFO3 then moves the rate of LFO2.
