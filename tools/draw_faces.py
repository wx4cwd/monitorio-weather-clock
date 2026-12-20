"""Draws faces as the screen would, dot for dot, into an SVG, to choose a
digit style without walking over to the box.

  python3 tools/draw_faces.py previews/digit-styles.svg

Built-in characters are only the handful the big faces use, copied from the
HD44780's own 5x8 font; anything else draws blank.
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from weatherclock import bigdigits, lcd, screens  # noqa: E402

ROM = {
    ord('0'): [0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E, 0],
    ord('1'): [0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E, 0],
    ord('2'): [0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F, 0],
    ord('3'): [0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E, 0],
    ord('4'): [0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02, 0],
    ord('5'): [0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E, 0],
    ord('6'): [0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E, 0],
    ord('7'): [0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08, 0],
    ord('8'): [0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E, 0],
    ord('9'): [0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C, 0],
    ord('a'): [0, 0, 0x0E, 0x01, 0x0F, 0x11, 0x0F, 0],
    ord('p'): [0, 0, 0x1E, 0x11, 0x1E, 0x10, 0x10, 0],
    ord('m'): [0, 0, 0x1A, 0x15, 0x15, 0x11, 0x11, 0],
    ord(':'): [0, 0x0C, 0x0C, 0, 0x0C, 0x0C, 0, 0],
    ord('S'): [0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E, 0],
    ord('u'): [0, 0, 0x11, 0x11, 0x11, 0x13, 0x0D, 0],
    ord('n'): [0, 0, 0x16, 0x19, 0x11, 0x11, 0x11, 0],
    lcd.MIDDLE_DOT: [0, 0, 0, 0x0C, 0x0C, 0, 0, 0],
    lcd.FULL_BLOCK: [0x1F] * 8,
}

DOT, PITCH = 6, 7            # a dot and the distance between dots
CELL_W, CELL_H = 5 * PITCH, 8 * PITCH
GAP = PITCH                  # between cells, and between the two lines
PAD = 18
LCD_W = 16 * CELL_W + 15 * GAP + 2 * PAD
LCD_H = 2 * CELL_H + GAP + 2 * PAD


def screen(x0, y0, lines, glyphs):
    out = ['<rect x="%d" y="%d" width="%d" height="%d" rx="10" fill="#e8eef0" stroke="#1f2328" stroke-width="10"/>'
           % (x0, y0, LCD_W, LCD_H)]
    for row, text in enumerate(lines):
        for col, b in enumerate(lcd.encode(text)):
            rows = glyphs[b] if b < 8 else ROM.get(b, [0] * 8)
            cx = x0 + PAD + col * (CELL_W + GAP)
            cy = y0 + PAD + row * (CELL_H + GAP)
            for r in range(8):
                for c in range(5):
                    on = (rows[r] >> (4 - c)) & 1
                    out.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="1" fill="%s"/>'
                               % (cx + c * PITCH, cy + r * PITCH, DOT, DOT,
                                  '#1b2530' if on else '#dbe2e5'))
    return out


def main(path):
    a = datetime(2026, 12, 20, 10, 48, 0)
    b = datetime(2026, 12, 20, 19, 39, 26)
    rows = [('Rounded', 'rounded', 'big time, 10:48 am (on the box now)', a, False),
            ('Square', 'square', 'big time, 10:48 am', a, False),
            ('Segment', 'segment', 'big time, 10:48 am', a, False),
            ('Segment with seconds', 'segment', '7:39:26 pm, digits packed tight', b, True),
            ('Rounded with seconds', 'rounded', 'the same packing; solid digits run together', b, True)]
    row_h = LCD_H + 62
    width = LCD_W + 80
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="-apple-system, Helvetica, Arial, sans-serif">'
           % (width, len(rows) * row_h + 20),
           '<rect width="100%" height="100%" fill="#ffffff"/>']
    for i, (title, name, note, when, secs) in enumerate(rows):
        y = 16 + i * row_h
        svg.append('<text x="40" y="%d" font-size="24" font-weight="600" fill="#1f2328">%s'
                   '<tspan font-weight="400" fill="#57606a" font-size="20">   %s</tspan></text>'
                   % (y + 24, title, note))
        svg += screen(40, y + 36, screens.big_time(when, style=name, seconds=secs), bigdigits.glyphs(name))
    svg.append('</svg>')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w') as f:
        f.write('\n'.join(svg))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'previews/digit-styles.svg')
