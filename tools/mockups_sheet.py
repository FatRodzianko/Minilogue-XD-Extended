"""Lays the pictures from mockups_eg.py and mockups_lfo.py out as labeled PNG sheets. Needs Pillow."""
import json
import os

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'mockups')
with open(os.path.join(OUT, 'eg_screens.json')) as f:
    P = json.load(f)
with open(os.path.join(OUT, 'lfo_screens.json')) as f:
    P.update(json.load(f))
Z, PAD, COLS = 3, 14, 3
W, H, GAP, CAP = 128 * Z + 2 * PAD, 64 * Z + 2 * PAD, 34, 74


def font(bold, size):
    try:
        return ImageFont.truetype('C:/Windows/Fonts/segoeui%s.ttf' % bold, size)
    except OSError:                                     # not on Windows
        return ImageFont.load_default(size)


F = {k: font(b, s)
     for k, b, s in (('h1', 'b', 30), ('p', '', 19), ('cap', 'b', 20), ('sub', '', 18))}


def sheet(name, title, intro, cells):
    rows = (len(cells) + COLS - 1) // COLS
    top = 40 + 48 + 28 * len(intro) + 16
    im = Image.new('RGB', (COLS * W + (COLS + 1) * GAP, top + rows * (H + CAP + GAP)), '#f4f4f2')
    d = ImageDraw.Draw(im)
    d.text((GAP, 32), title, font=F['h1'], fill='#1a1a1a')
    for i, t in enumerate(intro):
        d.text((GAP, 84 + 28 * i), t, font=F['p'], fill='#444')
    for i, (key, new, cap, sub) in enumerate(cells):
        x, y = GAP + i % COLS * (W + GAP), top + i // COLS * (H + CAP + GAP)
        d.rounded_rectangle((x, y, x + W, y + H), 10, fill='#0b0b0c')
        s = Image.new('RGB', (128, 64), '#0b0b0c')
        s.putdata([(240, 244, 250) if v else (11, 11, 12) for r in P[key] for v in r])
        im.paste(s.resize((128 * Z, 64 * Z), Image.NEAREST), (x + PAD, y + PAD))
        if new:
            d.rounded_rectangle((x - 4, y - 4, x + W + 4, y + H + 4), 13, outline='#e0701a', width=4)
        d.text((x, y + H + 10), cap, font=F['cap'], fill='#1a1a1a')
        d.text((x, y + H + 38), sub, font=F['sub'], fill='#555')
    im.save(os.path.join(OUT, name))


sheet('eg-popups.png', 'EG popups', [
    'Orange outline = new. The popup is the strip along the bottom. The waveform behind it is only an example.'],
    [('type AR', 1, 'SHIFT + EG TARGET, top', 'AR, the default. * means same as saved.'),
     ('type ADSR', 1, 'SHIFT + EG TARGET, middle', 'ADSR'),
     ('type ASR', 1, 'SHIFT + EG TARGET, bottom', 'ASR'),
     ('sustain', 1, 'SHIFT + EG ATTACK', 'Sustain, 0 to 1023 (ADSR and ASR)'),
     ('release', 1, 'SHIFT + EG DECAY', 'Release, 0 to 1023 (ADSR)'),
     ('EG TARGET stock', 0, 'EG TARGET without SHIFT', 'Stock, unchanged, for comparison')])
sheet('eg-menu.png', 'EG menu entries: PROGRAM EDIT, button 8 (MODULATION)', [
    'Orange outline = new. Each press of button 8 shows the next entry. PROGRAM/VALUE changes the value.'],
    [('stock velocity', 0, 'Today: 3 entries', '3 dots: one for each entry'),
     ('menu AR', 1, 'Entry 4: EG Type', 'AR, the default. Now 6 dots.'),
     ('menu ADSR', 1, 'Entry 4: EG Type', 'Set to ADSR'),
     ('menu ASR', 1, 'Entry 4: EG Type', 'Set to ASR'),
     ('menu sustain', 1, 'Entry 5: EG Sustain', '0 to 1023'),
     ('menu release', 1, 'Entry 6: EG Release', '0 to 1023')])
sheet('lfo2-popups.png', 'LFO2 popups', [
    'Orange outline = new. The popup is the strip along the bottom. The waveform behind it is only an example.',
    'All LFO2 popups except the first two appear when you use the LFO controls while LFO2 is selected.'],
    [('edit 2', 1, 'SHIFT + LFO MODE, middle', 'The LFO controls now set LFO2'),
     ('edit 1', 1, 'SHIFT + LFO MODE, top', 'The LFO controls set LFO1 again'),
     ('wave', 1, 'LFO WAVE', 'SQR, TRI or SAW'),
     ('mode bpm', 1, 'LFO MODE at BPM', 'Rate follows the tempo'),
     ('mode normal', 1, 'LFO MODE at NORMAL', 'NORM is short for NORMAL, to fit'),
     ('mode 1-shot', 1, 'LFO MODE at 1-SHOT', '1SHOT is short for 1-SHOT, to fit'),
     ('target', 1, 'LFO TARGET', 'CUTOFF, SHAPE or PITCH'),
     ('rate', 1, 'LFO RATE', '0 to 1023. Arrow: way to the saved value'),
     ('rate bpm', 1, 'LFO RATE, in BPM mode', '4 to 1/64, as LFO1'),
     ('int', 1, 'LFO INT', '0 to +511'),
     ('int minus', 1, 'SHIFT + LFO INT', '0 to -511'),
     ('stock mode', 0, 'LFO MODE with LFO1 selected', 'Stock, unchanged, for comparison')])
sheet('lfo2-menu.png', 'LFO2 menu entries: PROGRAM EDIT, button 7 (LFO)', [
    'Orange outline = new. Each press of button 7 shows the next entry. PROGRAM/VALUE changes the value.'],
    [('stock menu osc', 0, 'Today: 3 entries', 'These stay first, and set LFO1'),
     ('menu LFO2 Wave', 1, 'Entry 4: LFO2 Wave', 'SQR, TRI or SAW. Now 11 dots.'),
     ('menu LFO2 Mode', 1, 'Entry 5: LFO2 Mode', '1-Shot, Normal or BPM'),
     ('menu LFO2 Target', 1, 'Entry 6: LFO2 Target', 'Cutoff, Shape or Pitch'),
     ('menu LFO2 Rate', 1, 'Entry 7: LFO2 Rate', '0 to 1023'),
     ('menu rate bpm', 1, 'Entry 7, in BPM mode', '4 to 1/64'),
     ('menu LFO2 Int', 1, 'Entry 8: LFO2 Int', '-511 to +511'),
     ('menu LFO2 Target Osc', 1, 'Entry 9: LFO2 Target Osc', 'Same choices as LFO Target Osc'),
     ('menu LFO2 Key Sync', 1, 'Entry 10: LFO2 Key Sync', 'Off or On'),
     ('menu LFO2 Voice Sync', 1, 'Entry 11: LFO2 Voice Sync', 'Off or On')])
