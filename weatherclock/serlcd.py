"""SparkFun's SerLCD: a character screen with its own ATmega328P, run over
I2C (Qwiic) with four wires, its RGB backlight and contrast set by command.

Read out of SparkFun's OpenLCD firmware (v1.4, firmware/OpenLCD in
github.com/sparkfun/OpenLCD), because three of its commands look harmless and
are not:

  - Every backlight command saves the color to the chip's EEPROM, rated for
    about 100,000 writes, and nothing changes the color without saving. A
    fade, a breath or an alert flash would wear it out in about a day.
  - Its custom character command saves the 8 rows to EEPROM too, then starts
    the screen over (which blanks it).
  - The plain HD44780 "set CGRAM address" (0xFE 0x40) is caught by the
    firmware and turned into a custom character with a miscalculated number
    (0x40 & ~0x40 is 0, less 27): its 8 rows land in EEPROM 229 characters
    along, over its other settings. This module never sends it.

So on SparkFun's own firmware the backlight holds a steady color (dimmed, at
most COLOR_WRITES_PER_DAY changes in a day), and a custom character is saved
only when it changes (at most GLYPH_WRITES_PER_DAY each). With the weather
clock's addition to the firmware (firmware/openlcd/, two commands that save
nothing), `fast` is on and every effect works, as on the screen's own pins.

The screen sizes itself (a jumper on its board says 16x2 or 20x4). The clock
draws 16x2; on a 20x4 it sits in the middle until the clock has 20x4 screens.
"""

import collections
import os
import threading
import time

ADDRESS = 0x72
I2C_SLAVE = 0x0703
SETTING = 0x7C           # '|': the next byte is a setting (a second '|' prints one)
COMMAND = 0xFE           # the next byte goes to the HD44780 as a command
NO_MESSAGES = 0x2F       # '/': no "Contrast: 5" pop-ups (each blocks for half a second)
NO_SPLASH = 0x31         # '1': no "SparkFun OpenLCD" at power-up
CONTRAST = 0x18          # Ctrl+X, then 0-255
RGB_SAVED = 0x2B         # '+', then red, green, blue: saved to EEPROM
CHAR_SAVED = 27          # 27-34, then 8 rows: saved to EEPROM, the screen restarts
RGB_FAST = 0x3A          # ':', weather clock firmware only: nothing saved
CHAR_FAST = 0x3B         # ';', then the number, then 8 rows: nothing saved
ROWS = (0x00, 0x40, 0x14, 0x54)   # where each line starts in the screen's memory
CHUNK = 30               # bytes per I2C write: the ATmega's Wire buffer holds 32

GLYPH_WRITES_PER_DAY = 48     # per character: 100,000 writes is still 5 years
COLOR_WRITES_PER_DAY = 100    # backlight changes on SparkFun's firmware
SUNRISE_STEP = 60.0           # seconds between a slow sunrise's steps there


class I2cWriter:
    """Bytes to the screen at its address on /dev/i2c-N, in pieces it can hold."""

    def __init__(self, bus, address=ADDRESS, pause=0.002):
        import fcntl
        self.fd = os.open('/dev/i2c-%d' % int(bus), os.O_RDWR)
        fcntl.ioctl(self.fd, I2C_SLAVE, int(address))
        self.pause = pause

    def __call__(self, data):
        for i in range(0, len(data), CHUNK):
            os.write(self.fd, bytes(data[i:i + CHUNK]))
            time.sleep(self.pause)


class Budget:
    """At most `per_day` in any 24 hours."""

    def __init__(self, per_day, clock=time.monotonic):
        self.per_day, self._clock, self.times = per_day, clock, collections.deque()

    def take(self):
        now = self._clock()
        while self.times and now - self.times[0] >= 86400:
            self.times.popleft()
        if len(self.times) >= self.per_day:
            return False
        self.times.append(now)
        return True


def level_bytes(rgb):
    """(r, g, b) 0-1 to the screen's 0-255, through the same gamma and floor
    as the backlight pins (glow.duties), so a color looks the same on either."""
    from . import glow
    return tuple(int(round(d * 255)) for d in glow.duties(rgb))


class SerLcd:
    """The screen and its backlight: `show(line1, line2)` and
    `load_glyphs(glyphs)` as Hd44780, and `set(color)` as a backlight."""

    def __init__(self, write, fast=False, columns=16, rows=2, contrast=None, glyphs=None,
                 rewrite_every=5, remode_every=60, clock=time.monotonic, wall=time.time,
                 sleep=time.sleep, animate=True):
        self.write, self.fast = write, bool(fast)
        self.columns, self.rows = int(columns), int(rows)
        self.left = max(0, (self.columns - 16) // 2)     # a 16x2 picture in the middle
        self.top = max(0, (self.rows - 2) // 2)
        self.contrast = contrast
        self.rewrite_every, self.remode_every = rewrite_every, remode_every
        self._clock, self._wall, self._sleep = clock, wall, sleep
        self.glyphs = glyphs
        self.loaded = [None] * 8
        self.glyph_budget = [Budget(GLYPH_WRITES_PER_DAY, clock) for _ in range(8)]
        self.color_budget = Budget(COLOR_WRITES_PER_DAY, clock)
        self.lock = threading.Lock()
        self.color = None            # the bytes last sent
        self.warned = set()
        self._sunrise_at = -1e9
        from . import glow
        self.glow = glow.Glow()
        self._wake = threading.Event()
        self._thread = None
        self._animate = animate and self.fast
        self.started, self.lost, self.lost_at = False, False, 0.0
        self.reset()                     # raises OSError when nothing answers
        self.started = True

    # --- the screen -------------------------------------------------------

    def send(self, data):
        """Once the screen has answered at start, a failed write (unplugged,
        a loose wire) is noted rather than ending the clock: show() starts the
        screen over when it answers again."""
        try:
            with self.lock:
                self.write(bytes(data))
        except OSError as e:
            if not self.started:
                raise
            if not self.lost:
                print('screen: %s' % e, flush=True)
            self.lost, self.lost_at = True, self._clock()

    def reset(self):
        self.lost = False
        self.send([SETTING, NO_MESSAGES, SETTING, NO_SPLASH])
        if self.contrast is not None:
            self.send([SETTING, CONTRAST, max(0, min(255, int(self.contrast)))])
        self.send([SETTING, 0x2D])       # '-': clear
        self._sleep(0.01)
        self.loaded = [None] * 8
        self.shown = self._blank()
        self.written_at = self.moded_at = self._clock()
        if self.glyphs:
            self.load_glyphs(self.glyphs)

    def _blank(self):
        return [None] * self.rows

    def set_mode(self):
        """The minute's self-repair: display on, and on the clock's firmware
        the characters again (free there; on SparkFun's each costs a write)."""
        self.send([COMMAND, 0x0C])
        if self.glyphs:
            if self.fast:
                self.loaded = [None] * 8
            self.load_glyphs(self.glyphs)

    def load_glyphs(self, glyphs):
        restarted = False
        for n, rows in enumerate((glyphs or [])[:8]):
            rows = [r & 0x1F for r in (list(rows) + [0] * 8)[:8]]
            if rows == self.loaded[n]:
                continue
            if self.fast:
                self.send([SETTING, CHAR_FAST, n] + rows)
            elif self.glyph_budget[n].take():
                self.send([SETTING, CHAR_SAVED + n] + rows)
                self._sleep(0.05)        # the firmware starts the screen over after each
                restarted = True
            else:
                self._warn('glyph%d' % n, 'screen: character %d changed too often today; '
                           'kept the old one to spare the screen\'s memory' % n)
                continue
            self.loaded[n] = rows
        if restarted:
            self.shown = self._blank()   # the restart blanked it

    def show(self, line1, line2):
        """A 16x2 frame: in the middle of a bigger screen."""
        rows = [' ' * self.columns] * self.rows
        for i, line in enumerate((line1, line2)):
            rows[self.top + i] = ' ' * self.left + line + ' ' * (self.columns - self.left - len(line))
        self.show_rows(rows)

    def show_rows(self, rows):
        """One line for each row of the screen (a 20x4's own frames)."""
        from . import lcd
        now = self._clock()
        if self.lost:
            if now - self.lost_at < 5:
                return
            color, self.color = self.color, None
            self.reset()                 # back: characters, contrast and lines again
            if not self.lost and color is not None:
                self._color(color, saved=False if self.fast else True)
            if self.lost:
                return
        if now - self.moded_at >= self.remode_every:
            self.set_mode()
            self.moded_at = now
            self.shown = self._blank()
        if now - self.written_at >= self.rewrite_every:
            self.shown = self._blank()
        if None in self.shown:
            self.written_at = now
        for row, text in enumerate(list(rows)[:self.rows]):
            data = lcd.encode(text[:self.columns])
            if data == self.shown[row]:
                continue
            out = [COMMAND, 0x80 | ROWS[row]]
            for b in data:
                out += [SETTING, SETTING] if b == SETTING else [b]
            self.send(out)
            self.shown[row] = data

    # --- the backlight ----------------------------------------------------

    def set(self, color):
        from . import glow
        spec = glow.spec_of(color)
        if self.fast:
            with self.lock:
                self.glow.take(spec, self._clock())
            if self._animate:
                self._start()
                self._wake.set()
            else:
                self.tick()
            return
        effect = spec.get('effect') or 'steady'
        if effect == 'sunrise':                      # slow: a step a minute
            if self._wall() - self._sunrise_at < SUNRISE_STEP and self.color is not None:
                return
            self._sunrise_at = self._wall()
            rgb = glow.wave(spec, 0.0, self._wall())
        else:                                        # flash, breathe, cycle: hold still
            rgb = glow.wave(dict(spec, effect='steady'), 0.0, self._wall())
        self._color(level_bytes(rgb), saved=True)

    def tick(self):
        """One step of a moving light (the clock's firmware). Returns True
        while something is still moving."""
        now = self._clock()
        with self.lock:
            rgb = self.glow.at(now, self._wall())
            still = self.glow.still(now)
        self._color(level_bytes(rgb), saved=False)
        return not still

    def _color(self, b, saved):
        if b == self.color:
            return
        if saved and not self.color_budget.take():
            self._warn('color', 'screen: backlight changed too often today; held it to spare the screen\'s memory')
            return
        self.send([SETTING, RGB_SAVED if saved else RGB_FAST] + list(b))
        self.color = b

    def _start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='serlcd-light', daemon=True)
            self._thread.start()

    def _run(self):
        while True:
            try:
                moving = self.tick()
            except OSError as e:
                self._warn('io', 'screen: %s' % e)
                moving = False
            if moving:
                self._sleep(0.04)                    # 25 steps a second
            else:
                self._wake.wait()
                self._wake.clear()

    def _warn(self, key, msg):
        if key not in self.warned:
            self.warned.add(key)
            print(msg, flush=True)


def open_screen(cfg, glyphs=None):
    """The SerLCD the settings name: its size, firmware and contrast from the
    settings page (serlcd_size, serlcd_firmware, serlcd_contrast), its bus and
    address from `serlcd` in the install file. The bus defaults to the
    header's, the clock module's."""
    s = dict(cfg.get('serlcd') or {})
    if cfg.get('serlcd_size') in ('16x2', '20x4'):
        s['columns'], s['rows'] = (20, 4) if cfg['serlcd_size'] == '20x4' else (16, 2)
    if cfg.get('serlcd_firmware') in ('stock', 'fast'):
        s['fast'] = cfg['serlcd_firmware'] == 'fast'
    if cfg.get('serlcd_contrast') is not None:
        s['contrast'] = cfg['serlcd_contrast']
    bus = s.get('bus')
    if bus is None:
        from . import rtc
        bus = rtc.header_bus()
        if bus is None:
            raise SystemExit('screen serlcd: the header I2C bus is off (no i2c0 overlay)')
    writer = I2cWriter(bus, int(str(s.get('address', '0x72')), 0))
    return SerLcd(writer, fast=s.get('fast', False), columns=s.get('columns', 16), rows=s.get('rows', 2),
                  contrast=s.get('contrast'), glyphs=glyphs)
