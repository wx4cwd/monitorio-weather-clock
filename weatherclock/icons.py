"""Weather pictures, one character each, in the screen's 8 custom characters.

The big-digit faces use those same 8 characters for their pieces, so the two
never share a screen: the big layout loads digits, the others load these
(__main__ picks by layout, and screens only puts a picture on a line when the
layout is not big).

Each picture is 5 dots wide and 8 tall, top row first; the bottom row is left
blank so a picture never touches the line below. In text they are
'\\x00'-'\\x07', like the digit pieces.
"""

NAMES = ('clear', 'night', 'partly', 'cloud', 'rain', 'snow', 'storm', 'fog')

GLYPHS = [
    [0b00100, 0b10001, 0b01110, 0b01110, 0b01110, 0b10001, 0b00100, 0],  # clear: a sun
    [0b00110, 0b01100, 0b11000, 0b11000, 0b11000, 0b01100, 0b00110, 0],  # night: a moon
    [0b00100, 0b10101, 0b01110, 0b00110, 0b01111, 0b11111, 0, 0],        # partly: sun and cloud
    [0, 0b00110, 0b01111, 0b11111, 0b11111, 0, 0, 0],                    # cloud
    [0b00110, 0b01111, 0b11111, 0, 0b10101, 0, 0b01010, 0],              # rain: cloud and drops
    [0b00100, 0b10101, 0b01110, 0b00100, 0b01110, 0b10101, 0b00100, 0],  # snow: a flake
    [0b00010, 0b00100, 0b01000, 0b11110, 0b00100, 0b01000, 0b10000, 0],  # storm: lightning
    [0, 0b11111, 0, 0b11111, 0, 0b11111, 0, 0],                          # fog
]

CHAR = {name: chr(i) for i, name in enumerate(NAMES)}

# For the terminal preview on a Mac.
PREVIEW = {chr(i): c for i, c in enumerate('☀☾⛅☁☂❄ϟ≡')}


def char(name):
    """The character for a sky name from sources.sky, or '' when unknown."""
    return CHAR.get(name, '')
