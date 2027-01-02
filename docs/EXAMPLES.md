# Example usage

Six patches to try. Each starts from an empty program, so you hear only what the steps set.

| Example | Works on | You learn to |
|---|---|---|
| [1. Two LFOs: moving filter and PWM](#1-two-lfos-moving-filter-and-pwm) | 3.00 and 4.16 | Pick LFO2, and have it move VCO2 only |
| [2. An ADSR envelope on the filter](#2-an-adsr-envelope-on-the-filter) | 3.00 and 4.16 | Choose an envelope type, and set its sustain and release |
| [3. Three LFOs: a filter that never repeats itself](#3-three-lfos-a-filter-that-never-repeats-itself) | 4.16 | Use LFO3, a random wave, and an LFO that moves another LFO's rate |
| [4. A sync sweep with the mod matrix](#4-a-sync-sweep-with-the-mod-matrix) | 4.16 | Fill two slots of the mod matrix, and choose by turning knobs |
| [5. Velocity, the joystick and random values as sources](#5-velocity-the-joystick-and-random-values-as-sources) | 4.16 | Use sources that depend on how you play, and one that depends on chance |
| [6. Using one slot to change the amount of another](#6-using-one-slot-to-change-the-amount-of-another) | 4.16 | Have the envelope turn up the amount of a vibrato, so it fades in |

The values are starting points. A few steps more or less don't matter. You don't need to know the new controls: each step says what to press or turn. [Controls](CONTROLS.md) explains them all.

## Before you start

- **Save your own sound first.** Each example begins by emptying the sound you're editing, so changes you haven't saved are lost. Your saved programs are safe, until you save over one.
- **To keep a result,** save it as usual, to a program number you don't need.
- **To see the numbers while you turn stock knobs,** set **Parameter Disp** to **All**: press EDIT MODE until the screen says GLOBAL EDIT, then button 8, and turn PROGRAM/VALUE to the right. Press EXIT.
- **On the desktop module, turn the KEYBOARD switch off** while you use the menus. With it on, the 16 buttons play notes. In the mod matrix they never do, so to play while it's open, use a MIDI keyboard, or press EXIT first.
- **If a switch already stands where a step wants it,** move it away and back.
- **"Hold SHIFT" means:** keep it pressed while you move the control. A switch or knob you moved with SHIFT no longer stands where its normal setting is. That's fine.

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
5. Set **LFO TARGET** to **SHAPE**, **RATE** to about 300 and **INT** to about 200. These now set LFO2. LFO1 goes on moving the filter. Hold a key: the tone changes as well, a little faster than the filter moves.
6. **Only VCO2.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Open **LFO2 Target Osc**:
   - On 3.00, press button **7** nine times.
   - On 4.16, press button **2** six times.
7. Turn **PROGRAM/VALUE** until the screen says **VCO2**. Press **EXIT**.

   ![LFO2 Target Osc set to VCO2](images/example-target-osc.svg)

8. Hold a key. VCO1 now keeps its tone, and only VCO2 changes. To hear that, turn the two up and down in the mixer.

**If the filter jumps when you add a note,** turn off LFO1's Voice Sync. Press **EDIT MODE** until the screen says **PROGRAM EDIT**, press button **7** three times, until the screen says **LFO Voice Sync**, turn **PROGRAM/VALUE** to **Off**, and press **EXIT**. In an empty program it's on, so a new note also starts LFO1 over for the notes you're already holding.

**Try:** play a chord: LFO2 runs separately in each voice unless you turn on LFO2 Voice Sync.

## 2. An ADSR envelope on the filter

The filter opens with the note, closes slowly to a level where it stays, and closes quickly when you let go. The stock envelope can't do that: it has no sustain and no release time of its own. [These are the shapes](CONTROLS.md#envelope-types).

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

3. **First the stock envelope.** Hold a key for about 6 seconds. The filter closes slowly, all the way.
4. **The envelope type, sustain and release.** Hold **SHIFT** and set:

   | Control, with SHIFT held | Value | Screen |
   |---|---|---|
   | EG TARGET | Middle | `EG TYPE  ADSR` |
   | EG ATTACK | About 400 | `EG SUSTAIN  400` |
   | EG DECAY | About 300 | `EG RELEASE  300` |

5. Let go of SHIFT. Hold a key for about 6 seconds, then let go. The filter closes slowly again, but now it stops at the sustain level and stays there. After you let go, it closes the rest of the way in about half a second.

**AMP EG RELEASE has to be longer than EG RELEASE.** The amp envelope still ends the note, and with a short one you wouldn't hear the filter close.

**Try:** hold SHIFT and move EG TARGET to the top (AR) while you play. The filter then falls all the way while you hold the key, as on stock.

## 3. Three LFOs: a filter that never repeats itself

Only on 4.16. A slow pad: LFO1 opens and closes the filter, and LFO2 changes the pulse width of VCO2. LFO3 picks a new speed for LFO1 every 2 seconds or so, so the filter doesn't move the same way each time.

**Steps 1 to 5 are the same as in example 1.** If you still have that sound, start at step 6 and skip step 10.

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
5. Set **LFO TARGET** to **SHAPE**, **RATE** to about 300 and **INT** to about 200. These now set LFO2. LFO1 goes on moving the filter. Hold a key: the tone changes as well, a little faster than the filter moves.
6. **LFO3, the speed of LFO1.** Hold **SHIFT** and move **LFO MODE** to the bottom: `LFO EDIT  LFO3`.
7. Still holding SHIFT, move **LFO WAVE** to the bottom: `LFO3 WAVE  S&H`.
8. Still holding SHIFT, move **LFO TARGET** to the top: `LFO3 TO  L1 RATE`. Let go of SHIFT.
9. Set **RATE** to about 260 and **INT** to about 150. These now set LFO3.

   ![Picking LFO3, its wave and its target](images/example-lfo3.svg)

10. **LFO2 on VCO2 only.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **2** six times, until the screen says **LFO2 Target Osc**. Turn **PROGRAM/VALUE** until the screen says **VCO2**. Press **EXIT**.
11. Hold a key for a while. Without LFO3, the filter would always take about 2.3 seconds from one end of its movement to the other. Now it's sometimes about half a second and sometimes several seconds.

**If the filter jumps when you add a note,** turn off LFO1's Voice Sync. Press **EDIT MODE** until the screen says **PROGRAM EDIT**, press button **7** three times, until the screen says **LFO Voice Sync**, turn **PROGRAM/VALUE** to **Off**, and press **EXIT**. In an empty program it's on, so a new note also starts LFO1 over for the notes you're already holding.

**Try:**

- **Smoother:** hold SHIFT and move LFO WAVE to the middle, sample & glide (`S&G`). LFO1 then speeds up and slows down gradually.
- **Wilder:** turn up INT while LFO3 is picked.
- **The pulse width instead:** hold SHIFT and move LFO TARGET to the middle. LFO3 then moves the rate of LFO2.

## 4. A sync sweep with the mod matrix

Only on 4.16. VCO2 is synced to VCO1, and an envelope pulls its pitch down from high above. You hear the note you play, with a sharp sound that sweeps down in it. How hard you play sets how bright it is.

This is the first example with the mod matrix. Each **slot** connects a source (SRC) to a destination (DST), and AMT is how far it moves it. [Finding your way around](CONTROLS.md#finding-your-way-around) has a picture of the buttons.

**You can choose a source or destination in two ways:** turn PROGRAM/VALUE until its name shows, or turn the knob it belongs to. The steps use whichever is quicker. Both work.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | SYNC | ON |
   | MIXER VCO 1 | Fully left |
   | MIXER VCO 2 | Fully right |
   | CUTOFF | About 400 |
   | RESONANCE | About 200 |
   | AMP EG RELEASE | About 300 |
   | EG ATTACK | Fully left |
   | EG DECAY | About 650 |

3. **The first slot, the sweep.** Hold **SHIFT** and press **EDIT MODE**. The mod matrix opens, with SRC of the first slot marked. If another cell is marked, press button **1** until SRC of the first slot is marked.
4. Turn **EG DECAY** a good way: SRC says `ENV2`. This only chooses the source. The decay stays as you set it.
5. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+400`. Let go of SHIFT.
6. Press button **16**. Turn **VCO 2 PITCH** a good way: DST says `VCO2 P`. Hold a low key for about 2 seconds: you hear the sweep.

   ![The first slot](images/example-sync-1.svg)

7. **The second slot, the brightness.** Press button **2**. You stay in the same column, so you're now at DST of the second slot. Press **2** again to get to its SRC. Turn **PROGRAM/VALUE** to the right until SRC says `VELO`.
8. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+250`. Let go of SHIFT.
9. Press button **16**. Turn **CUTOFF** a good way: DST says `CUTOFF`.

   ![Both slots](images/example-sync-2.svg)

10. Press **EXIT**. Hold a low key for about 2 seconds. Then play softly and hard: soft notes are dull, hard ones bright.

**If every note is equally bright,** your keyboard may send the same velocity for every note.

**Try:** open the matrix again and change the amount of the first slot. With `-400`, VCO2 starts far below and rises. Without SYNC, you hear VCO2 itself slide down, like a drum or a laser.

## 5. Velocity, the joystick and random values as sources

Only on 4.16. Three slots, each with another kind of source: how hard you play opens the filter (`VELO`), the joystick changes the speed of LFO1 (`JOY Y`), and every note gets its own random pulse width (`RND`).

If the mod matrix is new to you, do [example 4](#4-a-sync-sweep-with-the-mod-matrix) first.

The mod wheel of a MIDI keyboard works too. It does the same as pushing the joystick up.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | VCO 1 WAVE | SQR |
   | VCO 1 SHAPE | About 400 |
   | CUTOFF | About 300 |
   | RESONANCE | About 300 |
   | AMP EG RELEASE | About 400 |
   | LFO TARGET | CUTOFF |
   | LFO RATE | About 300 |
   | LFO INT | About 80 |

3. **The first slot, how hard you play.** Hold **SHIFT** and press **EDIT MODE**. The mod matrix opens, with SRC of the first slot marked. If another cell is marked, press button **1** until SRC of the first slot is marked.
4. Turn **PROGRAM/VALUE** to the right until SRC says `VELO`.
5. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+200`. Let go of SHIFT.
6. Press button **16**. Turn **CUTOFF** a good way: DST says `CUTOFF`. Play softly and hard: hard notes are brighter.

   ![The first slot](images/example-sources-1.svg)

7. **The second slot, the joystick.** Press button **2**. You stay in the same column, so you're now at DST of the second slot. Press **2** again to get to its SRC. Turn **PROGRAM/VALUE** to the right until SRC says `JOY Y`, or push the joystick all the way up and let go.
8. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+300`. Let go of SHIFT.
9. Press button **16**. Turn **LFO RATE** a good way: DST says `L1 RT`. Hold a key and push the joystick up: the filter now moves nearly 20 times as fast. Let go, and it's back at the old speed.

   ![The second slot](images/example-sources-2.svg)

10. **The third slot, a random value for each note.** Press button **3**: you're now at DST of the third slot. Press **3** again to get to its SRC. Turn **PROGRAM/VALUE** to the right until SRC says `RND`.
11. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+250`. Let go of SHIFT.
12. Press button **16**. Turn **VCO 1 SHAPE** a good way: DST says `VCO1 S`.

   ![All three slots](images/example-sources-3.svg)

13. Press **EXIT**. Play the same key several times, as evenly as you can: the tone is a little different each time.

**In an empty program, the joystick already has its own jobs,** and they go on: up also makes LFO1 deeper, down also closes the filter.

**Try:** set the amount of the second slot to `-300`, and joystick up almost stops LFO1 instead. Or set DST of the third slot to `CUTOFF`, for notes that differ in brightness.

## 6. Using one slot to change the amount of another

Only on 4.16. The first slot is a vibrato, but its amount is 0, so you don't hear it. The second slot has the envelope turn that amount up. So each note starts plain, and the vibrato fades in over about a second.

If the mod matrix is new to you, do [example 4](#4-a-sync-sweep-with-the-mod-matrix) first.

1. **Empty program.** Press **EDIT MODE** until the screen says **PROGRAM EDIT**. Press button **13**. Turn **PROGRAM/VALUE** to the right until the screen says **Press WRITE**. Press **WRITE**: `Initialized`. Press **EXIT**.
2. **The sound.** Set these controls:

   | Control | Value |
   |---|---|
   | CUTOFF | About 700 |
   | AMP EG SUSTAIN | Fully right |
   | LFO WAVE | TRI |
   | LFO MODE | NORMAL |
   | LFO RATE | About 600 |
   | EG ATTACK | About 700 |

3. **The envelope.** It has to stay up while you hold the key, or the vibrato would fade out again. The ASR type does that. Hold **SHIFT** and move **EG TARGET** to the bottom: the screen says `EG TYPE  ASR`. Keep holding **SHIFT** and turn **EG ATTACK** fully right: `EG SUSTAIN  1023`. Let go of SHIFT. If you now play a note, nothing has changed yet, because EG INT is at 0.
4. **The first slot, the vibrato.** Hold **SHIFT** and press **EDIT MODE**. The mod matrix opens, with SRC of the first slot marked. If another cell is marked, press button **1** until SRC of the first slot is marked. Turn **LFO RATE** a good way: SRC says `LFO1`. This only chooses the source. The rate stays as you set it.
5. Press button **16** twice, so DST is marked. Turn **PROGRAM/VALUE** to the right until DST says `PITCH`. AMT stays at `0`. Hold a key: there's no vibrato yet.

   ![The first slot](images/example-fade-1.svg)

6. **The second slot, the fade.** Press button **2**: you're now at DST of the second slot. Turn **PROGRAM/VALUE** to the right until DST says `AMT 1`.
7. Press button **2** again to get to SRC. Turn **EG ATTACK** a good way: SRC says `ENV2`.
8. Press button **16**. Hold **SHIFT** and turn **PROGRAM/VALUE** to the right until AMT says `+50`. Let go of SHIFT.

   ![Both slots](images/example-fade-2.svg)

9. Press **EXIT**. Hold a key for 3 seconds: the note starts plain, and the vibrato grows.

**If the vibrato goes away again while you hold the key,** the envelope type is still AR. Do step 3 again.

**Try:** turn **EG ATTACK** up for a vibrato that comes later. Or choose `VELO` as SRC of the second slot, and only hard notes get vibrato.
