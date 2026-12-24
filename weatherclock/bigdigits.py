"""Digits two lines tall, built from the screen's 8 custom characters.

The HD44780 holds 8 characters of our own (codes 0-7, 5x8 dots each), and
that is the whole budget for a style: every piece of every digit has to be
one of those 8, the built-in full block (0xFF) or a space. That is why there
is no slanted or 2-column style: each needs a dozen or more pieces.

Styles:
  rounded  solid strokes with rounded corners (the Arduino "big numbers" set)
  square   the same strokes with square corners; 4 pieces
  segment  a thin seven-segment digital clock; 5 pieces. Its strokes sit at
           the inner edges of the outer columns, so the digits carry their own
           margin and still read apart when packed with no gap

In text the custom characters are '\\x00'-'\\x07' and the full block is '█';
lcd.encode turns those into the screen's own codes.
"""

C = [chr(i) for i in range(8)]
FULL = '█'
SP = ' '


def _rounded():
    LT, UB, RT, LL, LB, LR, UMB, LMB = C
    glyphs = [
        [0b00111, 0b01111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111],  # LT
        [0b11111, 0b11111, 0b11111, 0, 0, 0, 0, 0],                                # UB
        [0b11100, 0b11110, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111],  # RT
        [0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b01111, 0b00111],  # LL
        [0, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],                                # LB
        [0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11110, 0b11100],  # LR
        [0b11111, 0b11111, 0b11111, 0, 0, 0, 0b11111, 0b11111],                    # UMB
        [0b11111, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],                          # LMB
    ]
    digits = {
        '0': (LT + UB + RT, LL + LB + LR),
        '1': (UB + RT + SP, LB + FULL + LB),
        '2': (UMB + UMB + RT, LL + LB + LB),
        '3': (UMB + UMB + RT, LMB + LMB + LR),
        '4': (LL + LB + FULL, SP + SP + FULL),
        '5': (FULL + UMB + UMB, LMB + LMB + LR),
        '6': (LT + UMB + UMB, LL + LMB + LR),
        '7': (UB + UB + RT, SP + SP + FULL),
        '8': (LT + UMB + RT, LL + LMB + LR),
        '9': (LT + UMB + RT, LMB + LMB + LR),
        '-': (LB + LB, SP + SP),
    }
    preview = {LT: '█', UB: '▀', RT: '█', LL: '█', LB: '▄', LR: '█', UMB: '▀', LMB: '▄'}
    return glyphs, digits, preview


def _square():
    UB, LB, UMB, LMB = C[:4]
    glyphs = [
        [0b11111, 0b11111, 0b11111, 0, 0, 0, 0, 0],                 # UB
        [0, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],                 # LB
        [0b11111, 0b11111, 0b11111, 0, 0, 0, 0b11111, 0b11111],     # UMB
        [0b11111, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],           # LMB
    ]
    F = FULL
    digits = {
        '0': (F + UB + F, F + LB + F),
        '1': (UB + F + SP, LB + F + LB),
        '2': (UMB + UMB + F, F + LB + LB),
        '3': (UMB + UMB + F, LMB + LMB + F),
        '4': (F + LB + F, SP + SP + F),
        '5': (F + UMB + UMB, LMB + LMB + F),
        '6': (F + UMB + UMB, F + LMB + F),
        '7': (UB + UB + F, SP + SP + F),
        '8': (F + UMB + F, F + LMB + F),
        '9': (F + UMB + F, LMB + LMB + F),
        '-': (LB + LB, SP + SP),
    }
    preview = {UB: '▀', LB: '▄', UMB: '▀', LMB: '▄'}
    return glyphs, digits, preview


def _segment():
    VL, VR, T, M, TM = C[:5]
    glyphs = [
        [0b00011] * 8,                                   # VL: stroke at the inner edge
        [0b11000] * 8,                                   # VR
        [0b11111, 0b11111, 0, 0, 0, 0, 0, 0],            # T:  top bar
        [0, 0, 0, 0, 0, 0, 0b11111, 0b11111],            # M:  middle bar, or bottom bar
        [0b11111, 0b11111, 0, 0, 0, 0, 0b11111, 0b11111],  # TM: top and middle
    ]
    digits = {
        '0': (VL + T + VR, VL + M + VR),
        '1': (SP + SP + VR, SP + SP + VR),
        '2': (SP + TM + VR, VL + M + SP),
        '3': (SP + TM + VR, SP + M + VR),
        '4': (VL + M + VR, SP + SP + VR),
        '5': (VL + TM + SP, SP + M + VR),
        '6': (VL + TM + SP, VL + M + VR),
        '7': (SP + T + VR, SP + SP + VR),
        '8': (VL + TM + VR, VL + M + VR),
        '9': (VL + TM + VR, SP + M + VR),
        '-': (SP + M + SP, SP * 3),
    }
    preview = {VL: '▕', VR: '▏', T: '▔', M: '▁', TM: '═'}
    return glyphs, digits, preview


STYLES = {'rounded': _rounded(), 'square': _square(), 'segment': _segment()}


def style(name):
    return STYLES.get(name) or STYLES['rounded']


def glyphs(name='rounded'):
    if name == 'icons':                 # the weather pictures, for the other layouts
        from . import pictures
        return pictures.weather()     # as edited on the Pictures card
    return style(name)[0]


def preview_map(name='rounded'):
    if name == 'icons':
        from . import icons
        return icons.PREVIEW
    return style(name)[2]


# The default style's pieces, for code that does not choose one.
GLYPHS = glyphs('rounded')
DIGITS = style('rounded')[1]
PREVIEW = preview_map('rounded')

COLON = ('·', '·')              # the screen's built-in centered dot, twice


def big(text, gap=1, name='rounded'):
    """(top, bottom) for a string of digits, '-' and spaces."""
    digits = style(name)[1]
    tops, bottoms = [], []
    for ch in text:
        if ch == ' ':
            t, b = SP * 3, SP * 3
        else:
            t, b = digits[ch]
        tops.append(t)
        bottoms.append(b)
    sep = SP * gap
    return sep.join(tops), sep.join(bottoms)
