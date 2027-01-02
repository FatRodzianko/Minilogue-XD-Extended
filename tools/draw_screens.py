"""Draws the screens in the guides, as docs/images/*.svg. Needs nothing but Python.

  python tools/draw_screens.py

The texts are the ones the unit shows. The letters aren't: this small font was made for these pictures, so that
none of Korg's is in the repository. The marks behind the values (*, arrows) are left out.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Rows from the top, 5 bits each. Letters with a tail have 9 rows, the others 7.
FONT = {k: [int(r, 16) for r in v.split()] for k, v in {
    'A': '0E 11 11 1F 11 11 11', 'B': '1E 11 11 1E 11 11 1E', 'C': '0E 11 10 10 10 11 0E', 'D': '1E 11 11 11 11 11 1E',
    'E': '1F 10 10 1E 10 10 1F', 'F': '1F 10 10 1E 10 10 10', 'G': '0E 11 10 17 11 11 0E', 'H': '11 11 11 1F 11 11 11',
    'I': '0E 04 04 04 04 04 0E', 'J': '07 02 02 02 02 12 0C', 'K': '11 12 14 18 14 12 11', 'L': '10 10 10 10 10 10 1F', 'M': '11 1B 15 15 11 11 11',
    'N': '11 19 19 15 13 13 11', 'O': '0E 11 11 11 11 11 0E', 'P': '1E 11 11 1E 10 10 10', 'Q': '0E 11 11 11 15 12 0D',
    'R': '1E 11 11 1E 14 12 11', 'S': '0F 10 10 0E 01 01 1E', 'T': '1F 04 04 04 04 04 04', 'U': '11 11 11 11 11 11 0E',
    'V': '11 11 11 11 11 0A 04', 'W': '11 11 11 15 15 1B 11', 'X': '11 11 0A 04 0A 11 11', 'Y': '11 11 0A 04 04 04 04',
    'a': '00 00 0E 01 0F 11 0F', 'c': '00 00 0E 11 10 11 0E', 'd': '01 01 0F 11 11 11 0F', 'e': '00 00 0E 11 1F 10 0E',
    'f': '06 08 1C 08 08 08 08', 'g': '00 00 0F 11 11 11 0F 01 0E', 'h': '10 10 1E 11 11 11 11', 'i': '04 00 0C 04 04 04 0E',
    'l': '0C 04 04 04 04 04 0E', 'm': '00 00 1A 15 15 15 15', 'n': '00 00 1E 11 11 11 11', 'o': '00 00 0E 11 11 11 0E',
    'p': '00 00 1E 11 11 11 1E 10 10', 'r': '00 00 16 19 10 10 10', 's': '00 00 0F 10 0E 01 1E', 't': '08 08 1C 08 08 09 06',
    'u': '00 00 11 11 11 11 0F', 'v': '00 00 11 11 11 0A 04', 'w': '00 00 11 11 15 15 0A', 'y': '00 00 11 11 11 11 0F 01 0E',
    '0': '0E 11 13 15 19 11 0E', '1': '04 0C 04 04 04 04 0E', '2': '0E 11 01 06 08 10 1F', '3': '1E 01 01 0E 01 01 1E',
    '4': '02 06 0A 12 1F 02 02', '5': '1F 10 1E 01 01 11 0E', '6': '06 08 10 1E 11 11 0E', '7': '1F 01 02 04 08 08 08',
    '8': '0E 11 11 0E 11 11 0E', '9': '0E 11 11 0F 01 02 0C', '+': '00 04 04 1F 04 04 00', '-': '00 00 00 1F 00 00 00',
    '&': '0C 12 14 08 15 12 0D', '/': '01 01 02 04 08 10 10', ' ': '00 00 00 00 00 00 00'}.items()}

WIDE, HIGH, GAP, EDGE, CAPTION = 256, 128, 24, 20, 40       # one screen, and the space around it


def text(s, x, y, dot):
    """A path of s with its top left corner at x, y"""
    out = []
    for i, c in enumerate(s):
        for j, row in enumerate(FONT[c]):
            k = 0
            while k < 5:
                n = 0
                while k + n < 5 and row >> (4 - k - n) & 1:
                    n += 1
                if n:
                    out.append('M%g %gh%gv%gh-%gz' % (x + (6 * i + k) * dot, y + j * dot, n * dot, dot, n * dot))
                k += n + 1
    return ''.join(out)


def middle(s, y, dot):
    return text(s, (WIDE - (6 * len(s) - 1) * dot) / 2, y, dot)


def menu(title, name, value, entry, entries):
    """A PROGRAM EDIT page: its title, the entry with its value, and which of how many it is"""
    at = WIDE / 2 - 9 * (entries - 1)
    dots = ''.join('<circle cx="%g" cy="114" r="4" fill="%s"/>' % (at + 18 * i, '#eef' if i == entry - 1 else 'none') for i in range(entries))
    return ('<path fill="#eef" d="M0 4h256v20h-256z"/><path d="%s"/><path fill="#eef" d="%s"/><g stroke="#eef" stroke-width="1.5">%s</g>'
            % (middle(title, 7, 2), middle(name, 35, 2.5) + middle(value, 72, 2.5), dots))


def popup(name, value):
    """The line at the bottom when a control is moved"""
    return '<path fill="#eef" d="%s"/>' % (text(name, 6, 106, 2) + text(value, 150, 106, 2))


def matrix(slots, row, column):
    """The mod matrix: the first five slots, and the marked cell"""
    light, dark = '', ''
    for r, cells in enumerate([('SRC', 'AMT', 'DST')] + list(slots) + [('---', '0', '---')] * (5 - len(slots))):
        for c, s in enumerate(cells):
            x, wide, y = (0, 78, 156)[c], (74, 74, 100)[c], 0 if not r else 22 * r - 2
            if not r or (r, c) == (row, column):
                light += 'M%d %dh%dv%dh-%dz' % (x, y, wide, 20 if r else 18, wide)
                dark += text(s, x + (wide - 12 * len(s) + 2) / 2, y + (3 if r else 2), 2)
            else:
                light += text(s, x, y + 3, 2)
    return '<path fill="#eef" d="%s"/><path d="%s"/>' % (light, dark)


def words(x, y, s, size=13, more=''):
    return '<text x="%g" y="%g" font-size="%g"%s>%s</text>' % (x, y, size, more, s.replace('&', '&amp;'))


def controls(file, screen):
    """What each control does in the matrix. Simplified: not where everything is on the unit, and not to scale."""
    bold, grey, mid = ' font-weight="bold"', ' fill="#555"', ' text-anchor="middle"'
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="860" height="430" viewBox="0 0 860 430" font-family="sans-serif" fill="#222">',
           '<rect width="860" height="430" rx="8" fill="#f4f4f2"/>']
    # the screen, with its columns named above it and the marked cell to the right
    for x, a, b in ((307, 'SRC', 'Source: what moves'), (430, 'AMT', 'Amount: how far'), (553, 'DST', 'Destination: what is moved')):
        out.append(words(x - (18 if a == 'SRC' else -24 if a == 'DST' else 0), 28, a, 14, bold + mid)
                   + words(x - (18 if a == 'SRC' else -24 if a == 'DST' else 0), 46, b, 12, grey + mid))
    out.append('<path d="M302 52L330 66M430 52V66M564 52L530 66" stroke="#888" fill="none"/>')
    out.append('<g transform="translate(302 74)"><rect x="-4" y="-4" width="264" height="136" rx="6" fill="#000"/><g fill="#000">%s</g></g>' % screen)
    out.append('<path d="M448 138V224" stroke="#c40" stroke-width="2"/><circle cx="448" cy="138" r="3.5" fill="#c40"/>'
               + words(448, 241, 'The marked cell', 13, bold + mid) + words(448, 258, 'The one you change', 12, grey + mid))
    # PROGRAM/VALUE and the other controls
    out.append('<circle cx="150" cy="122" r="32" fill="#333"/><path d="M150 122L165 99" stroke="#fff" stroke-width="4"/>'
               '<path d="M110 102A44 44 0 0 1 190 102" fill="none" stroke="#c40" stroke-width="2.5"/><path fill="#c40" d="M193 109L183 101L195 97zM107 109L117 101L105 97z"/>')
    out.append(words(150, 180, 'PROGRAM/VALUE', 13, bold + mid) + words(150, 198, 'Changes the marked cell.', 12, grey + mid)
               + words(150, 214, 'On AMT, hold SHIFT for steps of 25.', 12, grey + mid))
    for i, (name, does) in enumerate((('SHIFT + EDIT MODE', 'Opens the matrix'), ('EXIT or EDIT MODE', 'Leaves it'), ('WRITE', 'Saves the program'))):
        out.append(words(615, 96 + 42 * i, name, 13, bold) + words(615, 113 + 42 * i, does, 12, grey))
    # the 16 buttons
    for i in range(16):
        x, use = 42 + 49 * i, 0 if i < 8 else 1 if i > 11 else 2
        out.append('<rect x="%d" y="300" width="40" height="40" rx="5" fill="%s"/>' % (x, ('#1f5fa8', '#c40', '#d5d5d2')[use])
                   + words(x + 20, 326, str(i + 1), 16, mid + bold + (' style="fill:%s"' % ('#fff' if use < 2 else '#999'))))
        if use == 1:
            cx, turn = x + 20, {12: 180, 13: 90, 14: 270, 15: 0}[i]
            out.append('<path fill="#c40" transform="translate(%d 278) rotate(%d)" d="M-12 -3H2V-9L13 0L2 9V3H-12z"/>' % (cx, turn))
            out.append(words(cx, 360, ('Left', 'Down', 'Up', 'Right')[i - 12], 13, mid))
    out.append('<path d="M42 352v8h383v-8M630 372v8h187v-8" fill="none" stroke="#888" stroke-width="1.5"/>')
    out.append(words(233, 380, 'Go straight to slot 1 to 8', 13, bold + mid) + words(233, 398, 'The same button again: next column', 12, grey + mid)
               + words(723, 400, 'Move the marked cell', 13, bold + mid) + words(528, 360, 'Not used here', 12, grey + mid))
    out.append('</svg>\n')
    with open(os.path.join(ROOT, 'docs', 'images', file + '.svg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out))


def sheet(file, screens, across=3):
    """screens: (picture, caption, second line)"""
    rows = -(-len(screens) // across)
    w, h = 2 * EDGE + across * (WIDE + GAP) - GAP, 2 * EDGE + rows * (HIGH + CAPTION + GAP) - GAP
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (w, h, w, h),
           '<rect width="%d" height="%d" rx="8" fill="#f4f4f2"/>' % (w, h)]
    for i, (picture, caption, more) in enumerate(screens):
        x, y = EDGE + i % across * (WIDE + GAP), EDGE + i // across * (HIGH + CAPTION + GAP)
        out.append('<g transform="translate(%d %d)"><rect x="-4" y="-4" width="264" height="136" rx="6"/>%s'
                   '<g font-family="sans-serif" font-size="13" fill="#222"><text y="150" font-weight="bold">%s</text>'
                   '<text y="167" fill="#555">%s</text></g></g>' % (x, y, picture, *(s.replace('&', '&amp;') for s in (caption, more))))
    out.append('</svg>\n')
    with open(os.path.join(ROOT, 'docs', 'images', file + '.svg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out))


def curves(file, panels, held=False):
    """Curves over time. panels: (points, name, second line, [(x, y, label)]), x 0 to 256, y 0 to 100 from the top.
    held: the key is down from 20 to 150"""
    w, h = 2 * EDGE + 3 * (WIDE + GAP) - GAP, 214 if held else 190
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="sans-serif" fill="#222">' % (w, h, w, h),
           '<rect width="%d" height="%d" rx="8" fill="#f4f4f2"/>' % (w, h)]
    for i, (points, name, more, labels) in enumerate(panels):
        out.append('<g transform="translate(%d %d)"><rect y="-4" width="256" height="%d" rx="6" fill="#fff"/>' % (EDGE + i * (WIDE + GAP), EDGE, 142 if held else 118))
        if held:
            out.append('<path fill="#e3ecf6" d="M20 0h130v110h-130z"/><path d="M20 110v8h130v-8" fill="none" stroke="#888" stroke-width="1.5"/>'
                       + words(85, 132, 'Key held', 12, ' fill="#555" text-anchor="middle"') + words(198, 132, 'Key released', 12, ' fill="#555" text-anchor="middle"'))
        else:
            out.append('<path d="M8 55h240" stroke="#bbb" stroke-dasharray="4 4"/>')
        out.append('<path d="M%s" fill="none" stroke="#c40" stroke-width="3" stroke-linejoin="round"/>' % 'L'.join('%g %g' % (x, 5 + y) for x, y in points))
        out += [words(x, y, t, 12, ' fill="#555"') for x, y, t in labels]
        y = 160 if held else 136
        out.append(words(0, y, name, 13, ' font-weight="bold"') + words(0, y + 17, more, 12, ' fill="#555"') + '</g>')
    out.append('</svg>\n')
    with open(os.path.join(ROOT, 'docs', 'images', file + '.svg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out))


def lfo_page(lfo, title, first, entries, wave, target):
    """The eight entries of LFO2 or LFO3"""
    rest = (('Wave', wave, ''), ('Mode', 'Normal', '1-Shot, Normal or BPM'), ('Target', target, ''), ('Rate', '511', '0 to 1023, or note lengths in BPM mode'),
            ('Int', '+255', '-511 to +511'), ('Target Osc', 'All', 'All, VCO1+2, VCO2 or Multi'), ('Key Sync', 'Off', 'Off or On'), ('Voice Sync', 'Off', 'Off or On'))
    return [(menu(title, '%s %s' % (lfo, n), v, first + i, entries), 'Entry %d: %s %s' % (first + i, lfo, n), more) for i, (n, v, more) in enumerate(rest)]


def main():
    os.makedirs(os.path.join(ROOT, 'docs', 'images'), exist_ok=True)
    curves('eg-shapes', [([(4, 100), (20, 100), (42, 5), (120, 100), (252, 100)], 'AR (stock)', 'Falls to 0, even while you hold the key', [(86, 48, 'DECAY')]),
                         ([(4, 100), (20, 100), (42, 5), (84, 50), (150, 50), (168, 100), (252, 100)], 'ADSR', 'Stays at the sustain level, own release time', [(68, 26, 'DECAY'), (92, 47, 'Sustain'), (168, 78, 'Release')]),
                         ([(4, 100), (20, 100), (42, 5), (84, 50), (150, 50), (192, 100), (252, 100)], 'ASR', 'Stays at the sustain level, falls with DECAY', [(68, 26, 'DECAY'), (92, 47, 'Sustain'), (180, 78, 'DECAY')])], True)
    jumps = [30, 82, 12, 60, 95, 40]
    curves('lfo-new-waves', [([(8, 95), (88, 5), (88, 95), (168, 5), (168, 95), (248, 5)], 'Reverse saw (RSAW)', 'Rises slowly, drops at once', []),
                             ([(8 + 48 * i, y) for i, y in enumerate(jumps)], 'Sample & glide (S&G)', 'Slides from one random value to the next', []),
                             ([(8 + 40 * (i + k), y) for i, y in enumerate(jumps) for k in (0, 1)], 'Sample & hold (S&H)', 'Jumps to a random value and stays there', [])])
    sheet('eg-popups', [(popup('EG TYPE', 'ADSR'), 'SHIFT + EG TARGET', 'AR, ADSR or ASR'),
                        (popup('EG SUSTAIN', '512'), 'SHIFT + EG ATTACK', '0 to 1023'),
                        (popup('EG RELEASE', '300'), 'SHIFT + EG DECAY', '0 to 1023')])
    sheet('eg-menu', [(menu('MODULATION', 'EG Type', 'ADSR', 4, 6), 'Entry 4: EG Type', 'AR, ADSR or ASR'),
                      (menu('MODULATION', 'EG Sustain', '512', 5, 6), 'Entry 5: EG Sustain', '0 to 1023'),
                      (menu('MODULATION', 'EG Release', '300', 6, 6), 'Entry 6: EG Release', '0 to 1023')])
    sheet('lfo-popups-3.00', [(popup('LFO EDIT', 'LFO2'), 'SHIFT + LFO MODE, middle', 'The LFO section now sets LFO2'),
                              (popup('LFO2 WAVE', 'TRI'), 'LFO WAVE', 'SQR, TRI or SAW'),
                              (popup('LFO2 MODE', 'NORM'), 'LFO MODE', '1SHOT, NORM or BPM'),
                              (popup('LFO2 TRGT', 'CUTOFF'), 'LFO TARGET', 'CUTOFF, SHAPE or PITCH'),
                              (popup('LFO2 RATE', '511'), 'LFO RATE', '0 to 1023, or note lengths in BPM mode'),
                              (popup('LFO2 INT', '+255'), 'LFO INT', '0 to +511. With SHIFT, 0 to -511')])
    page = lfo_page('LFO2', 'LFO', 4, 11, 'TRI', 'Pitch')
    page[0], page[2] = page[0][:2] + ('SQR, TRI or SAW',), page[2][:2] + ('Cutoff, Shape or Pitch',)
    sheet('lfo2-menu-3.00', page)
    sheet('lfo-popups-4.16', [(popup('LFO EDIT', 'LFO3'), 'SHIFT + LFO MODE, bottom', 'The LFO section now sets LFO3'),
                              (popup('LFO3 WAVE', 'S&G'), 'SHIFT + LFO WAVE, middle', 'RSAW, S&G or S&H'),
                              (popup('LFO3 TO', 'L1 RATE'), 'SHIFT + LFO TARGET, top', 'LFO3 moves the rate of LFO1')])
    page = lfo_page('LFO3', 'LFO3', 1, 8, 'Sample & Hold', 'LFO1 Rate')
    page[0], page[2] = page[0][:2] + ('All six waves',), page[2][:2] + ('Cutoff, Shape, Pitch, LFO1 or LFO2 Rate',)
    sheet('lfo3-menu-4.16', page)
    sheet('lfo1-wave-4.16', [(menu('LFO', 'LFO1 Wave', 'Reverse Saw', 4, 4), 'Entry 4: LFO1 Wave', 'All six waves')], 1)

    sheet('example-target-osc', [(menu('LFO', 'LFO2 Target Osc', 'VCO2', 9, 11), 'On 3.00', 'PROGRAM EDIT, button 7'),
                                 (menu('LFO2', 'LFO2 Target Osc', 'VCO2', 6, 8), 'On 4.16', 'PROGRAM EDIT, button 2')], 2)
    four = [('LFO1', '+100', 'VCO1 P'), ('ENV2', '+400', 'VCO2 P'), ('VELO', '+200', 'CUTOFF'), ('LFO2', '-200', 'VCO2 S')]
    controls('matrix-controls', matrix(four, 3, 1))
    sheet('matrix-moves', [(matrix(four, 1, 0), 'You are here', 'SRC of slot 1 is marked'),
                           (matrix(four, 1, 1), 'Press 16', 'One to the right: AMT'),
                           (matrix(four, 2, 1), 'Press 14', 'One down: AMT of slot 2'),
                           (matrix(four, 4, 1), 'Press 4', 'Straight to slot 4, same column'),
                           (matrix(four, 4, 2), 'Press 4 again', 'The next column: DST'),
                           (matrix(four, 4, 0), 'And once more', 'After DST comes SRC again')])
    sheet('matrix-first-slot', [(matrix([], 1, 0), '1. SHIFT + EDIT MODE', 'The matrix opens, still empty'),
                                (matrix([('LFO1', '0', '---')], 1, 0), '2. Turn PROGRAM/VALUE', 'The source: LFO1'),
                                (matrix([('LFO1', '0', '---')], 1, 1), '3. Press 16', 'The amount is marked'),
                                (matrix([('LFO1', '+200', '---')], 1, 1), '4. SHIFT + PROGRAM/VALUE', 'The amount: +200'),
                                (matrix([('LFO1', '+200', '---')], 1, 2), '5. Press 16', 'The destination is marked'),
                                (matrix([('LFO1', '+200', 'CUTOFF')], 1, 2), '6. Turn PROGRAM/VALUE', 'The destination: CUTOFF')])
    sheet('matrix-touch', [(matrix([('LFO1', '+200', '---')], 1, 2), 'DST is marked', 'Nothing chosen yet'),
                           (matrix([('LFO1', '+200', 'CUTOFF')], 1, 2), 'Turn CUTOFF', 'DST says CUTOFF'),
                           (matrix([('LFO1', '+200', 'RESO')], 1, 2), 'Turn RESONANCE instead', 'DST says RESO')])
    sync, hand = [('ENV2', '+400', 'VCO2 P'), ('VELO', '+250', 'CUTOFF')], [('VELO', '+200', 'CUTOFF'), ('JOY Y', '+300', 'L1 RT'), ('RND', '+250', 'VCO1 S')]
    fade = [('LFO1', '0', 'PITCH'), ('ENV2', '+50', 'AMT 1')]
    sheet('example-lfo3', [(popup('LFO EDIT', 'LFO3'), 'Step 6: SHIFT + LFO MODE', 'Bottom'), (popup('LFO3 WAVE', 'S&H'), 'Step 7: SHIFT + LFO WAVE', 'Bottom'),
                           (popup('LFO3 TO', 'L1 RATE'), 'Step 8: SHIFT + LFO TARGET', 'Top')])
    for file, slots, row, column, caption in (('sync-1', sync[:1], 1, 2, 'The first slot is done'), ('sync-2', sync, 2, 2, 'Both slots are done'),
                                              ('sources-1', hand[:1], 1, 2, 'The first slot is done'), ('sources-2', hand[:2], 2, 2, 'The second slot is done'),
                                              ('sources-3', hand, 3, 2, 'All three slots are done'),
                                              ('fade-1', fade[:1], 1, 2, 'The vibrato, with AMT at 0'), ('fade-2', fade, 2, 1, 'Both slots are done')):
        sheet('example-' + file, [(matrix(slots, row, column), caption, 'The last cell you set is still marked')], 1)


if __name__ == '__main__':
    main()
