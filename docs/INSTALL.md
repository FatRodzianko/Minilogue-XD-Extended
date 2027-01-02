# Installing

Read this page to the end before you start. There are two updates: the system from a PC, then the voices on the unit itself.

These steps were tested on one desktop module with Windows 10. See the [status table](../README.md#status) for what hasn't been tested.

- Connect the unit straight to the PC, not through a hub. Unplug other MIDI devices.
- Never run the updater and the Sound Librarian at the same time.
- **Don't turn the unit off, unplug it or let the PC sleep during an update.**
- If a step doesn't show what's written here, stop and go to [If something goes wrong](#if-something-goes-wrong).

## What you need

- The patched file. See [Getting it](../README.md#getting-it). The two versions are installed the same way. These are the names and numbers you should see:

| | File | SYSTEM | VOICE |
|---|---|---|---|
| **3.00** | `minilogue_xd_SYSTEM_ver0300.vsb` | 3.00 | 1.06 |
| **4.16** | `minilogue_xd_SYSTEM_ver0416.vsb` | 4.16 | 1.22 |

- Korg's System Updater 2.10 for Windows, from the download page for the [keyboard](https://www.korg.com/us/support/download/product/0/811/) or the [module](https://www.korg.com/us/support/download/product/0/819/). Both pages offer the same version.
- Korg's Sound Librarian, from the same page, for the backup.
- Korg's USB-MIDI driver. Korg's update guide asks for the latest version. **On Windows 11 24H2 or later, Korg says not to install it.** Read [Korg's notice](https://www.korg.com/news/2026/0312/) and [its article about the updater](https://support.korguser.net/hc/en-us/articles/56477643904921-The-system-updater-does-not-work-on-Windows-11-24H2-or-later) first.

## The buttons

You start each kind of update by holding buttons while you turn the unit on. The names are the ones in Korg's manual. The buttons are in the same places on the keyboard and the module.

- **Buttons 1 to 16** are the long row of 16 buttons below the knobs. Count from the left: button 1 is the first, button 16 the last.
- **REC** and **REST** are the last two of the four buttons marked **SEQUENCER**, at the right, under the display. The four are MOTION MODE, PLAY, REC and REST.
- **SHIFT** is the last of the four buttons marked **EDIT**, just above those.

```
 below the knobs                                      right side, under the display

                                                      EDIT       [EDIT MODE]   [WRITE] [EXIT] [SHIFT]
 [1][2][3][4][5][6][7][8][9][10][11][12][13][14][15][16]
                                                      SEQUENCER  [MOTION MODE] [PLAY]  [REC]  [REST]
```

| Hold these while you turn the unit on | What it does |
|---|---|
| Button 16 | Shows the versions |
| Buttons 14 and 16 | Update mode, for the system update from the PC. The screen shows `Version Up Mode`. |
| Button 13, REC and REST | Updates the voices |

Hold the buttons down first, then switch the power on.

## 1. Back up

1. Turn the unit on normally, with USB connected.
2. Start the **minilogue xd Sound Librarian** and wait until your programs are listed. If the list stays empty, choose **Send/Recv. > Receive Library Data**.
3. Choose **File > Save As** and save the library somewhere safe.
4. If you made your own microtunings, save them too: in the **MICROTUNING** tab, select each one, press **RECEIVE**, then choose **File > Save User Scale/Octave**.
5. Make sure you still have the `.mnlgxdunit` files of your user oscillators and effects.
6. Take photos of any Global settings you changed. The library file doesn't include them.
7. Close the librarian.

## 2. Start from stock 2.10

8. Turn the unit off. Hold **button 16** and turn it on. Write down the three versions. They should be **SYSTEM 2.10**, **PANEL 1.02** and **VOICE 1.02**.
9. If they're older, update to 2.10 with Korg's own updater and guide first. Do any panel or voice update the unit asks for, then repeat step 8.

An earlier version of this mod is fine too. You don't have to go back to stock first. The old numbers in steps 14 and 16 are then different, and step 16 may show no dash. **Don't skip the voice update in that case either.** To go from 4.00 or 4.16 to 3.00, open **Config...** in step 14 and tick **Skip Version Check** first.

## 3. Prepare the folder

Korg's updater uses the first `.vsb` file it finds in its own folder, so the folder must hold only one.

10. Extract Korg's zip. **Keep this folder as it is.** You need it to go back to stock.
11. Make a copy of the folder.
12. In the copy, delete `minilogue_xd_SYSTEM_ver0210.vsb` and put the patched file in its place.

## 4. Update the system

13. Turn the unit off. Hold **buttons 14 and 16** and turn it on. The screen shows `Version Up Mode` when the unit is ready to be updated.
14. Run `kmupdate.exe` from **the copy**. It should show **Software Version 2.10 (needs update)** and, as the **Latest Software Version**, the number you chose. If it shows another number, close it and check step 12.
15. Press **Update** and wait for `Update completed!`. Close the updater.
16. Turn the unit off. Hold **button 16** and turn it on. It should show the new **SYSTEM** number, **PANEL 1.02** and **VOICE 1.02-**. The dash means the voices need their update.

## 5. Update the voices

If you turn the unit on normally now, it shows `Update Required`. That's expected. The new LFOs do nothing until this part is done.

17. Turn the unit off. Hold **button 13**, **REC** and **REST** and turn it on. The screen shows `Update voice...`, later `Erase...`, then `Write` with a number that counts up. Leave it alone until it ends.
18. Wait for `Update complete!`, then turn the unit off.
19. Hold **button 16** and turn it on. It should show the **SYSTEM** and **VOICE** numbers of your version from the table above, and **PANEL 1.02**, without a dash.

## 6. Check it

20. Turn the unit off, then on normally. Play a few programs you know well. They should sound as before.
21. Play eight different notes, one after another. Every note should sound, in tune and equally loud.
22. Hold **SHIFT**. Move **LFO MODE** to the top, then to the middle. The screen should show `LFO EDIT  LFO2`. Let go of SHIFT.
23. Move LFO **TARGET** to CUTOFF, then to PITCH. Turn LFO **INT** fully left, then fully right. Hold a key. The pitch should swing up and down.
24. Load another program without saving. The LFO section sets LFO1 again.

Now see [Controls](CONTROLS.md).

## Going back to stock

These steps were tested on one desktop module. It went from 2.19, an earlier build of 3.00, back to 2.10, stock voices included. Korg says a downgraded unit isn't guaranteed.

25. Turn the unit off. Hold **buttons 14 and 16** and turn it on. Wait until the screen shows `Version Up Mode`.
26. Run `kmupdate.exe` from **Korg's untouched folder**. It shows **Latest Software Version 2.10**, and **Update** is gray.
27. Open **Config...**, tick **Skip Version Check**, change nothing else, and press **OK**. The box has to be ticked again each time the updater starts.
28. Press **Update** and wait for `Update completed!`. Close the updater.
29. Put Korg's voice firmware back. **The unit won't ask for it.** Turn it off, hold **button 13**, **REC** and **REST**, and turn it on. Wait for `Update complete!`, then turn it off.
30. Hold **button 16** and turn it on. It should show **SYSTEM 2.10** and **VOICE 1.02**.

Your programs stay. On stock firmware they play with the AR envelope and only LFO1. See [Controls](CONTROLS.md#saving).

## If something goes wrong

| Problem | What to do |
|---|---|
| `minilogue xd(in update mode) is not found` | Nothing has been written. Close the updater, turn the unit off, and start again from step 13. If it keeps happening, check the cable and Korg's driver notes. |
| An error during the system update, or the bar stops for a long time | Leave the unit on and write down the messages on the PC and on the unit. If it never finishes, the only thing left is to turn it off and start again from step 13, or go back to stock. Update mode is in a part of the firmware that the mod doesn't change. |
| `Update failed.` during the voice update | Turn the unit off and repeat from step 17. From Korg's code, this can be repeated as long as the unit itself starts. That hasn't been tried. |
| Some notes are silent or out of tune | Repeat from step 17. If it stays, go back to stock. |
| The unit doesn't start, or freezes | Turn it off and go back to stock. |
| Clicks with heavy effects | Turn one of the three effects off, or go back to stock if stock doesn't click with the same program. |
| Programs are missing or changed | Open your backup in the librarian (**File > Open**), then choose **Send/Recv. > Send Library Data**. **This replaces all programs on the unit.** |

If you can't get it working again, Korg may not be able to help with a unit that ran modified firmware.
