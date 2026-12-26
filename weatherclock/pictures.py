"""The screen's pictures: one library the screens draw from, which the
settings page's Language tab can edit, add to, and put into any phrase as a
marker such as {bell}.

A picture is 8 rows of 5 dots, top row first (each row a number 0-31, the
left dot the 16). The screen holds 8 at a time in its custom characters, and
a screen's own pictures (the big digits' pieces, the weather icons, the
alarm's bell) take some of those. So a phrase's picture goes into a slot the
two lines on screen are not using, frame by frame (`place`); the screen's
memory is rewritten live, and nothing on screen uses the slots that change.
With no slot left, the picture shows as a blank rather than as something
else's picture.

In text a picture travels as a private-use character (`token`), one screen
cell wide, until `place` gives it a slot.
"""

import re

from . import icons

EMPTY = [0] * 8
NAME = re.compile(r'^[a-z][a-z0-9]{0,11}$')
RESERVED = {'n', 'time', 't', 'hi', 'lo', 'event'}       # the phrases' value markers
MAX_OWN = 24

BUILTIN = [
    ('bell', 'Bell', [0b00100, 0b01110, 0b01110, 0b01110, 0b11111, 0b00000, 0b00100, 0]),
    ('belloff', 'Bell Off', [0b00101, 0b01010, 0b01110, 0b01110, 0b11111, 0b10000, 0b00100, 0]),
    ('zz', 'Snooze', [0b00111, 0b00010, 0b00111, 0b11110, 0b00100, 0b01000, 0b11110, 0]),
    ('sun', 'Sun', [0b00100, 0b10001, 0b01110, 0b01110, 0b01110, 0b10001, 0b00100, 0]),
    ('power', 'Power', [0b00100, 0b10101, 0b10101, 0b10001, 0b10001, 0b01110, 0b00000, 0]),
    ('plug', 'Plug', [0b00000, 0b11111, 0b10001, 0b10001, 0b10001, 0b11011, 0b01110, 0]),
    ('wifil', 'Wi-Fi Left', [0b00011, 0b01100, 0b10000, 0b00011, 0b00100, 0, 0b00001, 0]),
    ('wifir', 'Wi-Fi Right', [0b11000, 0b00110, 0b00001, 0b11000, 0b00100, 0, 0b10000, 0]),
] + [(n, label, list(g)) for n, label, g in zip(
    icons.NAMES, ('Clear', 'Night', 'Partly Cloudy', 'Cloudy', 'Rain', 'Snow', 'Storm', 'Fog'), icons.GLYPHS)] + [
    ('timer', 'Hourglass', [0b11111, 0b10001, 0b01010, 0b00100, 0b01010, 0b10101, 0b11111, 0]),
    ('heart', 'Heart', [0, 0b01010, 0b11111, 0b11111, 0b01110, 0b00100, 0, 0]),
    ('smile', 'Smile', [0, 0b01010, 0b01010, 0, 0b10001, 0b01110, 0, 0]),
    ('up', 'Up Arrow', [0b00100, 0b01110, 0b10101, 0b00100, 0b00100, 0b00100, 0b00100, 0]),
    ('down', 'Down Arrow', [0b00100, 0b00100, 0b00100, 0b00100, 0b10101, 0b01110, 0b00100, 0]),
    ('drop', 'Drop', [0b00100, 0b00100, 0b01110, 0b11111, 0b11111, 0b11111, 0b01110, 0]),
    ('home', 'Home', [0b00100, 0b01110, 0b11111, 0b10001, 0b10101, 0b10101, 0b11111, 0]),
    ('check', 'Check', [0, 0b00001, 0b00011, 0b10110, 0b11100, 0b01000, 0, 0]),
    ('star', 'Star', [0b00100, 0b00100, 0b11111, 0b01110, 0b01110, 0b11011, 0b10001, 0]),
]
ORIGINAL = {n: rows for n, _, rows in BUILTIN}
LABEL = {n: label for n, label, _ in BUILTIN}

_saved = {}            # the settings' `pictures`: changed built-ins and the owner's own
_token, _by_token = {}, {}


def clean_rows(rows):
    if not isinstance(rows, (list, tuple)) or len(rows) != 8:
        return None
    try:
        out = [int(r) for r in rows]
    except (TypeError, ValueError):
        return None
    return out if all(0 <= r <= 31 for r in out) else None


def clean(pictures):
    """Built-ins changed from their original, and the owner's own pictures
    (a name of lowercase letters and digits, not one of the value markers),
    at most MAX_OWN of those."""
    out, own = {}, 0
    if not isinstance(pictures, dict):
        return out
    for name, rows in pictures.items():
        rows = clean_rows(rows)
        if rows is None or not isinstance(name, str) or not NAME.match(name) or name in RESERVED:
            continue
        if name in ORIGINAL:
            if rows != ORIGINAL[name]:
                out[name] = rows
        elif own < MAX_OWN:
            out[name] = rows
            own += 1
    return out


def use(pictures):
    global _saved
    _saved = clean(pictures)


def names():
    return [n for n, _, _ in BUILTIN] + sorted(n for n in _saved if n not in ORIGINAL)


def known(name):
    return name in ORIGINAL or name in _saved


def get(name):
    rows = _saved.get(name) or ORIGINAL.get(name)
    return list(rows) if rows else list(EMPTY)


def weather():
    """The 8 weather icons, as edited, in icons.NAMES order."""
    return [get(n) for n in icons.NAMES]


def token(name):
    """The private-use character a picture travels as in text."""
    t = _token.get(name)
    if t is None:
        t = chr(0xE000 + len(_token))
        _token[name], _by_token[t] = t, name
    return t


def place(line1, line2, glyphs, base):
    """(line1, line2, glyphs): each picture token in the lines given a slot of
    the 8 and the lines rewritten with it. `glyphs` is the frame's own 8 or
    None, `base` the 8 loaded when the frame has none. A picture already in
    a slot (the alarm notes carry the bell) uses that slot."""
    (line1, line2), glyphs = place_rows([line1, line2], glyphs, base)
    return line1, line2, glyphs


def place_rows(lines, glyphs, base):
    """`place` for any number of rows (a 20x4 has four): (rows, glyphs)."""
    lines = list(lines)
    text = ''.join(lines)
    wanted = []
    for ch in text:
        if ch in _by_token and ch not in wanted:
            wanted.append(ch)
    if not wanted:
        return lines, glyphs
    have = [list(g) for g in (glyphs if glyphs is not None else base)]
    used = {ord(c) for c in text if ord(c) < 8}
    free = [i for i in range(8) if i not in used]
    swap = {}
    for tok in wanted:
        rows = get(_by_token[tok])
        slot = next((i for i in range(8) if have[i] == rows), None)
        if slot is None and free:
            slot = free.pop(0)
            have[slot] = rows
        swap[tok] = chr(slot) if slot is not None else ' '
    fix = lambda s: ''.join(swap.get(c, c) for c in s)
    return [fix(x) for x in lines], have


def catalog(saved=None):
    """For the page: every picture with its label, its rows, and whether it
    is a built-in and changed; from `saved` (the settings' pictures) when
    given, else from what the clock is using."""
    mine = clean(saved) if saved is not None else _saved
    order = [n for n, _, _ in BUILTIN] + sorted(n for n in mine if n not in ORIGINAL)
    return [{'name': n, 'label': LABEL.get(n, n), 'rows': list(mine.get(n) or ORIGINAL[n]),
             'builtin': n in ORIGINAL, 'changed': n in ORIGINAL and n in mine,
             'original': ORIGINAL.get(n)} for n in order]
