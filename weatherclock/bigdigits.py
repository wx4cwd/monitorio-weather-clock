"""Digits two lines tall, built from the screen's 8 custom characters.

The HD44780 holds 8 characters of our own (codes 0-7, 5x8 dots each). These
eight shapes, plus the built-in full block (0xFF) and a space, draw every
digit 3 columns wide and 2 lines tall: the rounded corners are what make them
read as digits rather than blocks. The set is the well-known one from the
Arduino "big numbers" sketches.

In text the custom characters are '\\x00'-'\\x07' and the full block is '█';
lcd.encode turns those into the screen's own codes.
"""

LT, UB, RT, LL, LB, LR, UMB, LMB = (chr(i) for i in range(8))
FULL = '█'
SP = ' '

GLYPHS = [                      # 8 rows of 5 dots each, top row first
    [0b00111, 0b01111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111],  # LT
    [0b11111, 0b11111, 0b11111, 0, 0, 0, 0, 0],                                # UB
    [0b11100, 0b11110, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111],  # RT
    [0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b01111, 0b00111],  # LL
    [0, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],                                # LB
    [0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11111, 0b11110, 0b11100],  # LR
    [0b11111, 0b11111, 0b11111, 0, 0, 0, 0b11111, 0b11111],                    # UMB
    [0b11111, 0, 0, 0, 0, 0b11111, 0b11111, 0b11111],                          # LMB
]

DIGITS = {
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
    '-': (LB + LB, SP + SP),    # a bar at mid-height, two columns
    ' ': (SP * 3, SP * 3),
}

COLON = ('·', '·')              # the screen's built-in centered dot, twice


def big(text, gap=1):
    """(top, bottom) for a string of digits, '-' and spaces."""
    tops, bottoms = [], []
    for ch in text:
        t, b = DIGITS[ch]
        tops.append(t)
        bottoms.append(b)
    sep = SP * gap
    return sep.join(tops), sep.join(bottoms)


# What the Mac preview draws for each custom character: close enough to judge
# a layout, not a picture of the real dots.
PREVIEW = {LT: '█', UB: '▀', RT: '█', LL: '█', LB: '▄', LR: '█', UMB: '▀', LMB: '▄'}
