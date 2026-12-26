"""The 16x2 character screen (an HD44780 or a copy of one) and its RGB
backlight.

Two ways the screen can be wired, chosen in the settings because nobody has
opened the box yet:

  gpio  the screen's RS, E and D4-D7 on the board's own pins (4-bit mode)
  i2c   a PCF8574 "backpack" on the screen, at an address like 0x27

The backlight is three pins, one per color, each on or off. Allwinner pin
names (PA7, PG6, PL10) are accepted as well as chip/offset numbers.

`Preview` draws the same thing in a terminal, for trying it on a Mac.
"""

import os
import sys
import time

DEGREE = 0xDF          # the degree sign in the HD44780's built-in (A00) characters

RGB = {
    'off': (0, 0, 0), 'red': (1, 0, 0), 'green': (0, 1, 0), 'blue': (0, 0, 1),
    'yellow': (1, 1, 0), 'cyan': (0, 1, 1), 'magenta': (1, 0, 1), 'white': (1, 1, 1),
}


# What the colors only a dimming backlight can mix become on plain on/off pins.
ON_OFF = {'warm': 'white', 'purple': 'blue', 'cycle': 'white'}

FULL_BLOCK = 0xFF
MIDDLE_DOT = 0xA5      # the ROM's centered dot (a katakana middle dot on A00)
RIGHT_ARROW = 0x7E     # where ASCII has ~, the A00 ROM has a right arrow


def encode(text):
    """Text to screen bytes. Anything the screen has no character for is '?',
    never dropped, so a line keeps its length and nothing shifts.
    '\\x00'-'\\x07' are our own 8 characters (see bigdigits)."""
    out = bytearray()
    for ch in text:
        o = ord(ch)
        if o < 8:
            out.append(o)
        elif ch == '°':
            out.append(DEGREE)
        elif ch == '█':
            out.append(FULL_BLOCK)
        elif ch == '·':
            out.append(MIDDLE_DOT)
        elif ch == '→':
            out.append(RIGHT_ARROW)
        elif 32 <= o < 126:            # 126 is an arrow on this ROM, not ~
            out.append(o)
        else:
            out.append(ord('?'))
    return bytes(out)


# --- pins -----------------------------------------------------------------

def parse_pin(pin):
    """'PA7' -> ('/dev/gpiochip0', 7); 'PL10' -> ('/dev/gpiochip1', 10);
    [0, 7] or '0:7' -> ('/dev/gpiochip0', 7). On an H2+/H3 the L bank is on its
    own chip; every other bank is 32 lines of chip 0."""
    if isinstance(pin, (list, tuple)):
        return '/dev/gpiochip%d' % int(pin[0]), int(pin[1])
    s = str(pin).strip().upper()
    if ':' in s:
        c, o = s.split(':')
        return '/dev/gpiochip%d' % int(c), int(o)
    if len(s) >= 3 and s[0] == 'P' and s[1].isalpha() and s[2:].isdigit():
        bank, n = s[1], int(s[2:])
        if bank == 'L':
            return '/dev/gpiochip1', n
        return '/dev/gpiochip0', (ord(bank) - ord('A')) * 32 + n
    raise ValueError('pin %r: use a name like PA7 or chip:offset like 0:7' % (pin,))


class GpioOut:
    """Output pins through libgpiod's Python binding, either version: Debian 12
    ships 1.x, Debian 13 ships 2.x, and they share nothing but the name."""

    def __init__(self, pins, consumer='weather-clock'):
        import gpiod  # only on the box
        self._set = {}
        by_chip = {}
        for name in pins:
            chip, off = parse_pin(name)
            by_chip.setdefault(chip, []).append((name, off))
        for chip, items in by_chip.items():
            offs = [o for _, o in items]
            if hasattr(gpiod, 'request_lines'):                       # 2.x
                from gpiod.line import Direction, Value
                req = gpiod.request_lines(chip, consumer=consumer, config={
                    tuple(offs): gpiod.LineSettings(direction=Direction.OUTPUT)})
                for name, off in items:
                    self._set[name] = (lambda r, o: lambda v: r.set_value(
                        o, Value.ACTIVE if v else Value.INACTIVE))(req, off)
            else:                                                      # 1.x
                c = gpiod.Chip(chip)
                for name, off in items:
                    line = c.get_line(off)
                    line.request(consumer=consumer, type=gpiod.LINE_REQ_DIR_OUT)
                    self._set[name] = line.set_value

    def set(self, name, value):
        self._set[name](1 if value else 0)


# --- buses: how one nibble reaches the screen ---------------------------------

class GpioBus:
    """RS, E and the data pins on the board. With all eight data pins it runs
    the screen in 8-bit mode, which is how monitor-io wired it; with D4-D7
    only, 4-bit mode."""

    def __init__(self, rs, e, d4, d5, d6, d7, d0=None, d1=None, d2=None, d3=None, out=None):
        low = [d0, d1, d2, d3]
        self.eight_bit = all(p is not None for p in low)
        data = (low if self.eight_bit else []) + [d4, d5, d6, d7]
        self.p = dict(rs=rs, e=e, d=data)
        self.out = out or GpioOut([rs, e] + data)

    def _strobe(self):
        self.out.set(self.p['e'], 1)
        time.sleep(0.000001)
        self.out.set(self.p['e'], 0)
        time.sleep(0.00005)          # a command takes 37 us; leave room

    def nibble(self, n, rs):
        """4 bits on D4-D7 (in 8-bit wiring D0-D3 are left as they are; the
        start-up only sends nibbles while the controller ignores D0-D3)."""
        o = self.out
        o.set(self.p['rs'], rs)
        for i, pin in enumerate(self.p['d'][-4:]):
            o.set(pin, (n >> i) & 1)
        self._strobe()

    def byte(self, b, rs):
        o = self.out
        o.set(self.p['rs'], rs)
        for i, pin in enumerate(self.p['d']):
            o.set(pin, (b >> i) & 1)
        self._strobe()


class I2cBus:
    """PCF8574 backpack, the common wiring: P0 RS, P1 RW, P2 E, P3 backlight,
    P4-P7 D4-D7. Written with the kernel's i2c-dev, so no library."""

    I2C_SLAVE = 0x0703

    def __init__(self, bus=0, address=0x27, writer=None):
        if writer is None:
            import fcntl
            fd = os.open('/dev/i2c-%d' % int(bus), os.O_RDWR)
            fcntl.ioctl(fd, self.I2C_SLAVE, int(address))
            writer = lambda b: os.write(fd, bytes([b]))
        self.write = writer
        self.light = 0x08

    def nibble(self, n, rs):
        b = ((n & 0x0F) << 4) | self.light | (1 if rs else 0)
        self.write(b | 0x04)
        self.write(b)
        time.sleep(0.00005)


# --- the screen ------------------------------------------------------------

class Hd44780:
    """`rewrite_every` and `remode_every` are the self-repair: nothing reads
    the screen back, so a character scrambled by a bump or a loose ribbon
    would otherwise stay until its line's text changes (a minute, for the
    clock). Rewriting both lines every few seconds clears that unseen, and
    re-sending the mode settings now and then (never "clear", which blinks)
    recovers a controller that noise has knocked out of its mode."""

    def __init__(self, bus, rewrite_every=5, remode_every=60, clock=time.monotonic, glyphs=None):
        self.bus = bus
        self.rewrite_every, self.remode_every, self._clock = rewrite_every, remode_every, clock
        self.glyphs = glyphs
        self.shown = [None, None]
        self.reset()

    def _byte(self, b, rs):
        if getattr(self.bus, 'eight_bit', False):
            self.bus.byte(b, rs)
        else:
            self.bus.nibble(b >> 4, rs)
            self.bus.nibble(b & 0x0F, rs)

    def command(self, b):
        self._byte(b, 0)
        if b in (0x01, 0x02):        # clear and home take 1.5 ms
            time.sleep(0.002)

    def reset(self):
        """The datasheet's start-up: three 8-bit "function set"s get the
        controller into a known state whatever it was doing, then the mode."""
        time.sleep(0.05)
        eight = getattr(self.bus, 'eight_bit', False)
        for wait in (0.0045, 0.0045, 0.00015):
            if eight:
                self.bus.byte(0x30, 0)
            else:
                self.bus.nibble(0x3, 0)
            time.sleep(wait)
        if not eight:
            self.bus.nibble(0x2, 0)
        self.set_mode()
        self.command(0x01)           # clear
        self.shown = [None, None]
        self.written_at = self.moded_at = self._clock()

    def set_mode(self):
        eight = getattr(self.bus, 'eight_bit', False)
        self.command(0x38 if eight else 0x28)   # 8- or 4-bit, 2 lines, 5x8 dots
        self.command(0x0C)           # display on, no cursor
        self.command(0x06)           # move right after each character
        if self.glyphs:
            self.load_glyphs(self.glyphs)

    def load_glyphs(self, glyphs):
        """Our 8 characters into the screen's character memory. Sent again
        with the mode every minute, so noise cannot leave a digit misshapen."""
        self.command(0x40)           # character memory, address 0
        for rows in glyphs[:8]:
            for r in rows[:8]:
                self._byte(r & 0x1F, 1)
        self.shown = [None, None]    # leaves the address in character memory

    def show(self, line1, line2):
        """Writes a line that changed, and both lines every `rewrite_every`
        seconds (same text again, so nothing visible happens)."""
        now = self._clock()
        if now - self.moded_at >= self.remode_every:
            self.set_mode()
            self.moded_at = now
            self.shown = [None, None]
        if now - self.written_at >= self.rewrite_every:
            self.shown = [None, None]
        if self.shown[0] is None or self.shown[1] is None:
            self.written_at = now
        for row, text in enumerate((line1, line2)):
            data = encode(text)
            if data == self.shown[row]:
                continue
            self.command(0x80 | (0x40 * row))
            for b in data:
                self._byte(b, 1)
            self.shown[row] = data


class RgbBacklight:
    """The backlight with each pin only on or off, for when its own process
    (glow.py, which dims and fades) cannot run: dim colors round to the
    nearest of the eight, a flash still flashes, other effects hold still."""

    def __init__(self, red, green, blue, active_low=False, out=None, clock=time.monotonic):
        self.pins = (red, green, blue)
        self.low = active_low
        self.out = out or GpioOut(list(self.pins))
        self.color = None
        self._clock = clock
        self._spec, self._since = None, 0.0

    def set(self, color):
        from . import glow
        spec = glow.spec_of(color)
        if spec != self._spec:
            self._spec, self._since = spec, self._clock()
        # A mixed calm color must never round to an alert's: warm white would
        # be yellow (a watch) and purple magenta (no alert check).
        plain = dict(spec, rgb=list(RGB[ON_OFF.get(str(color), str(color))])) if str(color) in ON_OFF else spec
        if plain.get('effect') == 'flash':
            rgb = glow.wave(plain, self._clock() - self._since, time.time())
        else:
            rgb = [c * plain.get('level', 1.0) for c in plain.get('rgb') or (1, 1, 1)]
        state = tuple(c >= 0.3 for c in rgb)
        if state == self.color:
            return
        for pin, on in zip(self.pins, state):
            self.out.set(pin, (not on) if self.low else on)
        self.color = state


class NoBacklight:
    def set(self, color):
        pass


# --- the Mac preview -----------------------------------------------------------

ANSI = {'off': '40;90', 'red': '41;97', 'green': '42;30', 'blue': '44;97',
        'yellow': '43;30', 'cyan': '46;30', 'magenta': '45;97', 'white': '47;30',
        'warm': '43;30', 'purple': '45;97', 'cycle': '47;30'}


def as_text(line, pieces=None):
    """A screen line as plain text, for previews: the screen's own codes back
    to the characters they draw, custom ones by `pieces` (bigdigits)."""
    from .bigdigits import PREVIEW
    pieces = pieces or PREVIEW
    out = []
    for ch, b in zip(line, encode(line)):
        if b < 8:
            out.append(pieces.get(ch, '?'))
        elif b == DEGREE:
            out.append('°')
        elif b == FULL_BLOCK:
            out.append('█')
        elif b == MIDDLE_DOT:
            out.append('·')
        else:
            out.append(chr(b))
    return ''.join(out)


class Preview:
    """Draws the screen in a terminal. Characters the real screen cannot show
    come out as '?' here too, because it goes through the same `encode`."""

    def __init__(self, stream=sys.stdout, pieces=None):
        self.s = stream
        self.last = None
        self.pieces = pieces

    def _text(self, line):
        return as_text(line, self.pieces)

    def draw(self, line1, line2, color, rows=None):
        lines = list(rows) if rows else [line1, line2]    # a 20x4 has four
        state = (tuple(lines), color)
        if state == self.last:
            return
        self.last = state
        a = ANSI.get(str(color), ANSI['white'])
        if self.s.isatty():
            edge = '-' * (max(len(x) for x in lines) + 2)
            self.s.write('\x1b[H\x1b[2J')
            self.s.write('+%s+\n' % edge)
            for line in lines:
                self.s.write('| \x1b[%sm%s\x1b[0m |\n' % (a, self._text(line)))
            self.s.write('+%s+  %s\n' % (edge, color))
        else:
            self.s.write('[%s] %s | %s\n' % (time.strftime('%H:%M:%S'),
                         ' | '.join(self._text(x) for x in lines), color))
        self.s.flush()
