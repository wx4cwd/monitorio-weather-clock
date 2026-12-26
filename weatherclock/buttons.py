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

from . import lcd, ring
from .words import say

KEY_POWER = 116
EV_KEY = 1
HOLD = 2.0             # let go after this long: the hold; before it: a press
LONG = 5.0             # past this the screen counts down to Shut Down
OFF = 10.0             # held this long: Shut Down
DEBOUNCE = 0.03


class Presses:
    """Turns down/up into what a button did. Everything acts when the button
    lets go, so the screen can say beforehand what letting go will do (Release
    to Stop Alarm): under 2 seconds a press, 2 to 5 a hold, 5 to 10 Shut Down
    canceled. Held 10 seconds it is Shut Down, at once. `holds=False` (the
    board's own button, whose long press is systemd's) only ever presses."""

    def __init__(self, holds=True):
        self.holds = holds
        self._down_at = None
        self._off = False

    def held(self, t):
        """Seconds it has been down, or None while it is up."""
        return None if self._down_at is None else t - self._down_at

    def feed(self, down, t):
        if down and self._down_at is None:
            self._down_at, self._off = t, False
            return None
        if down:
            if self.holds and not self._off and t - self._down_at >= OFF:
                self._off = True
                return 'shutdown'
            return None
        if self._down_at is None:
            return None
        took, off = t - self._down_at, self._off
        self._down_at = None
        if off or took < DEBOUNCE:
            return None
        if took < HOLD:
            return 'press'
        if not self.holds:
            return None
        return 'hold' if took < LONG else 'cancel'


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
        self._live = None          # the extra button's Presses, for how long it is held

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

    def held(self):
        """Seconds the extra button has been held, or None."""
        p = self._live
        return p.held(self._clock()) if p else None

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
        self._live = p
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
            if self._live is p:
                self._live = None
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

ACTIONS = ('next', 'light', 'alarm', 'timer', 'nothing')
NETWORK_SECONDS = 20       # the Network stop, reached by pressing past the last screen
MORNING_SECONDS = 8        # Good Morning, after Alarm Stopped


class Ui:
    """What the buttons put up beyond a moment's note: the Network stop, Good
    Morning after Stop Alarm, and Shut Down (`poweroff` asks for it)."""

    def __init__(self, poweroff=None):
        self.poweroff = poweroff
        self.network_since = self.network_until = 0.0
        self.morning_until = 0.0

    def network_on(self, t):
        return t < self.network_until

    def show_network(self, t, seconds=NETWORK_SECONDS):
        self.network_since, self.network_until = t, t + seconds


def _secs(cfg, key, default):
    try:
        return float(cfg.get(key) or default)
    except (TypeError, ValueError):
        return float(default)


def hold_label(cfg, bell, dark=False):
    """What letting go of a hold will do, for Release to, or None."""
    if bell.ringing or bell.snoozed:
        return say('b.stop')
    act = cfg.get('button_hold') or 'alarm'
    if act == 'alarm':
        return say('al.off') if any(cfg.get(p + 'on') for _, p in ring.SLOTS) else say('al.on')
    if act == 'next':
        return say('b.next')
    if act == 'timer':
        return say('b.timerstop') if bell.timer_left() is not None else say('b.timer')
    if act == 'light':
        return say('b.lighton') if dark else say('b.lightoff')
    if act == 'speak':
        return say('b.speak')
    return None


def answer(who, what, cfg, bell, rotation, t, now, dark, ui=None):
    """What a button did: (dark, note, changes). `note` is (line 1, line 2,
    until, backlight or None, glyphs or None) to show for a moment, or None;
    `changes` are settings to save.

    Shut Down (held 10 seconds) comes first. A ringing alarm next: a press
    snoozes it (or stops it, by the Buttons card, or past the Snooze Limit),
    a hold stops it. Snoozed, a press says when it rings again and a hold
    stops it. A sound or test playing is stopped. Only then does the button
    do what it is mapped to."""
    from . import alarmui as au, screens
    fmt = cfg.get('time_format') or '12h'

    def stopped(top=None, bottom=None):
        top, bottom = top or say('al.alarm'), bottom or say('al.stopped')
        bell.stop()
        shown = _secs(cfg, 'show_stopped', 2)
        if ui:
            ui.morning_until = t + shown + MORNING_SECONDS
        return dark, (top, bottom, t + shown, au.stop_light(cfg), None), {}

    if what == 'shutdown':
        if ui and ui.poweroff:
            ui.poweroff()
        return dark, (say('stop.off'), say('stop.off2'), t + 120, au.shutdown_light(cfg), None), {}
    if what == 'cancel':
        return dark, (say('b.off'), say('b.canceled'), t + 2, None, None), {}
    if bell.ringing and getattr(bell, 'timer_ringing', False):     # the timer's ring: any button stops it
        bell.stop()
        return dark, (say('t.done'), '', t + 2, None, None), {}
    if bell.ringing:
        if what == 'hold' or cfg.get('button_ringing') == 'stop':
            return stopped()
        limit = int(_secs(cfg, 'snooze_limit', 0))
        if limit and bell.snoozes >= limit:
            return stopped(say('al.limit'), say('al.limitstop'))
        until = bell.snooze(int(_secs(cfg, 'snooze_minutes', 9)))
        at = datetime.fromtimestamp(-(-until // 60) * 60, now.tzinfo)       # the minute it rings
        return dark, (au.C_ZZ + ' ' + say('al.snoozed'), say('al.until', time=screens.clock_time(at, fmt)),
                      t + _secs(cfg, 'show_snoozed', 3), None, au.note_glyphs()), {}
    if bell.snoozed:
        if what == 'hold':
            return stopped()
        at = datetime.fromtimestamp(-(-bell.snooze_wall // 60) * 60, now.tzinfo)
        left = max(1, int(-(-(bell.snooze_wall - now.timestamp()) // 60)))
        return dark, (au.C_ZZ + ' ' + say('al.until', time=screens.clock_time(at, fmt)), say('al.inmin', n=left),
                      t + 3, None, au.note_glyphs()), {}
    if bell.player.playing() or bell.testing:
        bell.stop()
        return dark, None, {}
    key = 'button_board' if who == 'board' else ('button_hold' if what == 'hold' else 'button_press')
    act = cfg.get(key) or 'nothing'
    if act == 'next':
        if ui and ui.network_on(t):                      # back from Network to the first screen
            ui.network_until = 0.0
            rotation.idx, rotation.since = 0, t
        elif ui and rotation.n and rotation.idx == rotation.n - 1:
            ui.show_network(t)                           # past the last screen: Network
        else:
            rotation.skip(t)
        return dark, None, {}
    if act == 'light':
        return not dark, None, {}
    if act == 'speak':
        bell.talk()
        return dark, None, {}
    if act == 'timer':
        if bell.timer_left() is not None:
            bell.cancel_timer()
            return dark, (say('t.stopped'), say('t.canceled'), t + 2, None, None), {}
        mins = int(_secs(cfg, 'timer_minutes', 5))
        bell.start_timer(60 * mins)
        return dark, (say('t.started'), say('t.for', n=mins), t + 2, None, None), {}
    if act == 'alarm':
        on = [n for n, p in ring.SLOTS if cfg.get(p + 'on')]
        if on:
            # Every alarm off, and which were on remembered, so the next hold
            # puts back exactly those.
            changes = {p + 'on': False for _, p in ring.SLOTS}
            changes['alarms_paused'] = on
            return dark, (au.C_BELL_OFF + ' ' + say('al.off'), say('al.all') if len(on) > 1 else '',
                          t + _secs(cfg, 'show_alarm_off', 3), None, au.note_glyphs()), changes
        back = [n for n in (cfg.get('alarms_paused') or []) if n in (1, 2, 3)] or [1]
        prefix = dict(ring.SLOTS)
        changes = {prefix[n] + 'on': True for n in back}
        changes['alarms_paused'] = []
        top, bottom = au.alarm_on_lines(dict(cfg, **changes), now, back[0])
        if len(back) > 1:
            bottom = say('al.count', n=len(back))
        return dark, (top, bottom, t + _secs(cfg, 'show_alarm_on', 3), None, au.note_glyphs()), changes
    return dark, None, {}


def lit(frame, dark, ringing, cfg):
    """The frame with its backlight off while Backlight Off is set. A
    warning, an emergency or the ringing alarm still light it: dark must
    never hide a tornado warning."""
    from . import light
    if not dark or ringing or getattr(frame[2], 'tier', None) in ('warning', 'emergency'):
        return frame
    return frame[:2] + (light.make('off', cfg),) + tuple(frame[3:])
