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
    'I': '0E 04 04 04 04 04 0E', 'K': '11 12 14 18 14 12 11', 'L': '10 10 10 10 10 10 1F', 'M': '11 1B 15 15 11 11 11',
    'N': '11 19 19 15 13 13 11', 'O': '0E 11 11 11 11 11 0E', 'P': '1E 11 11 1E 10 10 10', 'Q': '0E 11 11 11 15 12 0D',
    'R': '1E 11 11 1E 14 12 11', 'S': '0F 10 10 0E 01 01 1E', 'T': '1F 04 04 04 04 04 04', 'U': '11 11 11 11 11 11 0E',
    'V': '11 11 11 11 11 0A 04', 'W': '11 11 11 15 15 1B 11', 'Y': '11 11 0A 04 04 04 04',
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


def lfo_page(lfo, title, first, entries, wave, target):
    """The eight entries of LFO2 or LFO3"""
    rest = (('Wave', wave, ''), ('Mode', 'Normal', '1-Shot, Normal or BPM'), ('Target', target, ''), ('Rate', '511', '0 to 1023, or note lengths in BPM mode'),
            ('Int', '+255', '-511 to +511'), ('Target Osc', 'All', 'All, VCO1+2, VCO2 or Multi'), ('Key Sync', 'Off', 'Off or On'), ('Voice Sync', 'Off', 'Off or On'))
    return [(menu(title, '%s %s' % (lfo, n), v, first + i, entries), 'Entry %d: %s %s' % (first + i, lfo, n), more) for i, (n, v, more) in enumerate(rest)]


def main():
    os.makedirs(os.path.join(ROOT, 'docs', 'images'), exist_ok=True)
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
    sheet('lfo-popups-4.00', [(popup('LFO EDIT', 'LFO3'), 'SHIFT + LFO MODE, bottom', 'The LFO section now sets LFO3'),
                              (popup('LFO3 WAVE', 'S&G'), 'SHIFT + LFO WAVE, middle', 'RSAW, S&G or S&H'),
                              (popup('LFO3 TO', 'L1 RATE'), 'SHIFT + LFO TARGET, top', 'LFO3 moves the rate of LFO1')])
    page = lfo_page('LFO3', 'LFO3', 1, 8, 'Sample & Hold', 'LFO1 Rate')
    page[0], page[2] = page[0][:2] + ('All six waves',), page[2][:2] + ('Cutoff, Shape, Pitch, LFO1 or LFO2 Rate',)
    sheet('lfo3-menu-4.00', page)
    sheet('lfo1-wave-4.00', [(menu('LFO', 'LFO1 Wave', 'Reverse Saw', 4, 4), 'Entry 4: LFO1 Wave', 'All six waves')], 1)

    sheet('example-target-osc', [(menu('LFO', 'LFO2 Target Osc', 'VCO2', 9, 11), 'On 3.00', 'PROGRAM EDIT, button 7'),
                                 (menu('LFO2', 'LFO2 Target Osc', 'VCO2', 6, 8), 'On 4.00', 'PROGRAM EDIT, button 2')], 2)


if __name__ == '__main__':
    main()
