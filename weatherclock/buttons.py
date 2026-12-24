"""Buttons: the board's own button, and one more on a free pin.

The Orange Pi One's button (sw4, beside the power jack) is a key on the
kernel's gpio-keys device: it sends KEY_POWER, and out of the box systemd
powers the board off on it. install.sh hands a short press to the clock
(HandlePowerKey=ignore) and keeps a long one as Shut Down
(HandlePowerKeyLongPress=poweroff, five seconds), so a press does what the
Buttons card says and the box can still be turned off safely by hand.

An extra button goes between a free pin and ground: the pin is read with
its pull-up on, so it reads low while the button is held.

Whatever a button is mapped to, a press while the alarm rings or a sound or
test is going answers that first: the person reaching for the clock wants
it quiet.

The readers run in threads and only queue what happened; the clock's own
loop does the work, so a button never changes anything mid-frame.
"""

import glob
import os
import queue
import struct
import threading
import time
from datetime import datetime

from . import lcd

KEY_POWER = 116
EV_KEY = 1
TAP_MAX = 1.5          # a press longer than this is a hold, not a tap
HOLD = 2.0             # the extra button's hold fires after this long
DEBOUNCE = 0.03


class Presses:
    """Turns down/up into taps and holds. A tap is reported when it lets go
    (inside TAP_MAX); a hold when it has been down HOLD seconds, once, without
    waiting for it to let go, so it acts while the finger is still on it."""

    def __init__(self, holds=True):
        self.holds = holds
        self._down_at = None
        self._held = False

    def feed(self, down, t):
        if down and self._down_at is None:
            self._down_at, self._held = t, False
            return None
        if down:
            if self.holds and not self._held and t - self._down_at >= HOLD:
                self._held = True
                return 'hold'
            return None
        if self._down_at is None:
            return None
        took, held = t - self._down_at, self._held
        self._down_at = None
        if held or took > TAP_MAX or took < DEBOUNCE:
            return None
        return 'press'


def board_key_path(root='/sys/class/input'):
    """The event device of the board's own button (gpio-keys), or None."""
    for name in sorted(glob.glob(os.path.join(root, 'event*', 'device', 'name'))):
        try:
            with open(name) as f:
                if f.read().strip() == 'gpio-keys':
                    return os.path.join('/dev/input', os.path.basename(os.path.dirname(os.path.dirname(name))))
        except OSError:
            continue
    return None


EVENT = struct.Struct('llHHi')     # struct input_event, the board's own long size


def key_events(data, code=KEY_POWER):
    """(down, seconds) for each press or release of `code` in raw event bytes.
    Key repeats (value 2) are not news."""
    out = []
    for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
        sec, usec, kind, c, value = EVENT.unpack_from(data, i)
        if kind == EV_KEY and c == code and value in (0, 1):
            out.append((value == 1, sec + usec / 1e6))
    return out


def speaker_pins(cfg):
    """The pins a buzzer or speaker is driving, which a button cannot share."""
    busy = set()
    if cfg.get('sound_out') in ('pin', 'active'):
        busy.add(cfg.get('sound_pin') or 'PA6')
    if cfg.get('alarm_out') in ('pin', 'active'):
        busy.add(cfg.get('alarm_pin') or 'PA13')
    if (cfg.get('amp_pin') or 'off') != 'off':
        busy.add(cfg['amp_pin'])               # the amp's on/off switch
    return busy


def wanted_pin(cfg):
    """The extra button's pin, or None: not set, or a speaker's."""
    pin = cfg.get('button_pin') or 'off'
    if pin == 'off' or pin in speaker_pins(cfg):
        return None
    return pin


class Buttons:
    def __init__(self, clock=time.monotonic, reader=None):
        self._clock = clock
        self._reader = reader or pin_reader
        self.events = queue.Queue()
        self.board = None
        self.pin = None

    def start(self, cfg):
        path = board_key_path()
        if path:
            self.board = path
            threading.Thread(target=self._read_board, args=(path,), daemon=True).start()
        self.update(cfg)
        return self

    def update(self, cfg):
        """Follow the Buttons card: start reading a newly picked pin, and let
        the old one go (its thread sees it is no longer wanted and frees it)."""
        pin = wanted_pin(cfg)
        if pin == self.pin:
            return
        self.pin = pin
        if pin:
            threading.Thread(target=self._read_pin, args=(pin,), daemon=True).start()

    def take(self):
        """Every (button, what) since the last call: ('board', 'press'),
        ('pin', 'press') or ('pin', 'hold')."""
        out = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                return out

    def _read_board(self, path):
        p = Presses(holds=False)            # a long press is systemd's Shut Down
        while True:
            try:
                with open(path, 'rb', buffering=0) as f:
                    while True:
                        data = f.read(EVENT.size * 8)
                        for down, _ in key_events(data):
                            what = p.feed(down, self._clock())
                            if what:
                                self.events.put(('board', what))
            except OSError as e:
                print('button: %s: %s' % (path, e), flush=True)
                time.sleep(30)

    def _read_pin(self, name):
        try:
            read, close = self._reader(name)
        except Exception as e:
            print('button: %s not read: %s' % (name, e), flush=True)
            return
        p = Presses()
        try:
            while self.pin == name:
                try:
                    what = p.feed(read(), self._clock())
                except Exception as e:
                    print('button: %s: %s' % (name, e), flush=True)
                    time.sleep(5)
                    continue
                if what:
                    self.events.put(('pin', what))
                time.sleep(0.02)
        finally:
            close()


def pin_reader(name, consumer='weather-clock-button'):
    """(read, close): read() answers True while the button on `name` is
    held, the pin pulled low through the button to ground against its
    pull-up; close() lets the pin go."""
    import gpiod  # only on the box
    chip, off = lcd.parse_pin(name)
    if hasattr(gpiod, 'request_lines'):                                   # 2.x
        from gpiod.line import Bias, Direction, Value
        req = gpiod.request_lines(chip, consumer=consumer, config={
            off: gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_UP)})
        return (lambda: req.get_value(off) == Value.INACTIVE), req.release
    line = gpiod.Chip(chip).get_line(off)                                 # 1.x
    line.request(consumer=consumer, type=gpiod.LINE_REQ_DIR_IN, flags=gpiod.LINE_REQ_FLAG_BIAS_PULL_UP)
    return (lambda: line.get_value() == 0), line.release


# --- what a press does ----------------------------------------------------------

ACTIONS = ('next', 'light', 'alarm', 'nothing')
NOTE_SECONDS = 3
SNOOZE_MINUTES = 9


def answer(who, what, cfg, bell, rotation, t, now, dark):
    """What a press does: (dark, note, changes). `note` is (line 1, line 2,
    until) to show for a moment, or None; `changes` are settings to save.

    A ringing alarm comes first: Snooze (or Stop, by the Buttons card; the
    extra button's hold always stops it). A snoozed alarm is stopped by the
    next press. A sound or test playing is stopped. Only then does the
    button do what it is mapped to."""
    from . import screens
    fmt = cfg.get('time_format') or '12h'
    if bell.ringing:
        if what == 'hold' or cfg.get('button_ringing') == 'stop':
            bell.stop()
            return dark, ('Alarm Stopped', '', t + NOTE_SECONDS), {}
        at = datetime.fromtimestamp(bell.snooze(SNOOZE_MINUTES), now.tzinfo)
        return dark, ('Snoozed', 'Until ' + screens.clock_time(at, fmt), t + NOTE_SECONDS), {}
    if bell.snoozed:
        bell.stop()
        return dark, ('Alarm Stopped', '', t + NOTE_SECONDS), {}
    if bell.player.playing() or bell.testing:
        bell.stop()
        return dark, None, {}
    key = 'button_board' if who == 'board' else ('button_hold' if what == 'hold' else 'button_press')
    act = cfg.get(key) or 'nothing'
    if act == 'next':
        rotation.skip(t)
        return dark, None, {}
    if act == 'light':
        return not dark, None, {}
    if act == 'alarm':
        on = not cfg.get('alarm_on')
        if not on:
            return dark, ('Alarm Off', '', t + NOTE_SECONDS), {'alarm_on': False}
        h, m = (int(x) for x in (cfg.get('alarm_time') or '6:30').split(':'))
        at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        return dark, ('Alarm On', screens.clock_time(at, fmt), t + NOTE_SECONDS), {'alarm_on': True}
    return dark, None, {}


def lit(frame, dark, ringing, cfg):
    """The frame with its backlight off while Backlight Off is set. A
    warning, an emergency or the ringing alarm still light it: dark must
    never hide a tornado warning."""
    from . import light
    if not dark or ringing or getattr(frame[2], 'tier', None) in ('warning', 'emergency'):
        return frame
    return frame[:2] + (light.make('off', cfg),)
