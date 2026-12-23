"""The backlight's own process: dimming, fades and animations.

The backlight is three pins, one per color, each on or off. Dimming one means
switching it on and off faster than an eye can follow and changing how much
of the time it is on (software PWM): 200 times a second here, every pin's
"off" landing within a few microseconds (measured on the Orange Pi One:
median 3 us, 99% 5 us, with the screen and the settings page running).

It is a process of its own so the screen, the settings page and the weather
never make it late: Python runs one thread at a time, and a late "off" is a
visible flicker. The clock sends it one line of JSON whenever the light
should change (light.py's spec); it animates from there by itself.

  steady   the color at its level
  flash    on for `on` seconds, off for `off`
  breathe  10% to full and back, once every `period` seconds
  cycle    every hue in turn, once every `period` seconds
  sunrise  dark red to warm white between `from` and `to` (wall-clock time)

A change of light fades from what is showing to the new one over `fade`
seconds (0 for instant). While nothing is partly on (every pin fully on or
fully off and nothing moving) it does nothing but wait.

    python3 -m weatherclock.glow '{"pins": ["PA3", "PA0", "PA1"], "active_low": true}'
"""

import colorsys
import json
import math
import os
import subprocess
import sys
import threading
import time

HZ = 200
GAMMA = 2.2           # eyes see light on a curve: half the time on looks far brighter than half
SPIN = 0.00015        # wait the last 150 us out on the clock rather than trusting sleep
LOWEST = 0.003        # below this a pin is off, above 1 - this it is on: no pulses
# The shortest pulse, as a share of the 5 ms: 100 us. A pin write takes about
# 35 us and wobbles by a few, so a 30 us pulse (10% brightness after gamma)
# came out as visible flicker; anything lit is at least this much on.
MIN_DUTY = 0.02
# A breath bottoms out at 10% of full output and never goes dark. 10% of the
# brightness scale (after gamma) is under 3% on, which on the glass looked
# like the light going out; this is 10% of the time on, clearly lit.
BREATHE_LOW = 0.1 ** (1 / 2.2)

SUNRISE = ((0.0, (1.0, 0.05, 0.0)), (0.5, (1.0, 0.35, 0.05)), (0.8, (1.0, 0.55, 0.22)), (1.0, (1.0, 0.75, 0.5)))


def _mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def wave(spec, t, wall):
    """(r, g, b), each 0-1 before gamma, `t` seconds into `spec`; `wall` is
    seconds since 1970, for the sunrise."""
    if not spec:
        return (0.0, 0.0, 0.0)
    r, g, b = spec.get('rgb') or (1, 1, 1)
    level = float(spec.get('level', 1.0))
    effect = spec.get('effect') or 'steady'
    if effect == 'flash':
        on, off = max(0.02, float(spec.get('on', 0.5))), max(0.02, float(spec.get('off', 0.5)))
        level *= 1.0 if t % (on + off) < on else 0.0
    elif effect == 'breathe':
        p = max(0.3, float(spec.get('period', 3)))
        level *= BREATHE_LOW + (1 - BREATHE_LOW) * (0.5 - 0.5 * math.cos(2 * math.pi * t / p))
    elif effect == 'cycle':
        p = max(1.0, float(spec.get('period', 30)))
        r, g, b = colorsys.hsv_to_rgb((t / p) % 1.0, 1.0, 1.0)
    elif effect == 'sunrise':
        start, end = float(spec.get('from', wall)), float(spec.get('to', wall))
        k = 1.0 if end <= start else min(1.0, max(0.0, (wall - start) / (end - start)))
        for (k0, c0), (k1, c1) in zip(SUNRISE, SUNRISE[1:]):
            if k <= k1:
                r, g, b = _mix(c0, c1, (k - k0) / (k1 - k0))
                break
        level = 0.02 + 0.98 * k ** 1.6
    kr, kg, kb = spec.get('balance') or (1, 1, 1)                  # Color Balance
    return (r * level * kr, g * level * kg, b * level * kb)


def moving(spec):
    return bool(spec) and (spec.get('effect') or 'steady') != 'steady'


class Glow:
    """What the light is showing now: the spec it was last told, and the fade
    from what it showed before."""

    def __init__(self):
        self.spec = None
        self.since = 0.0
        self.before = (0.0, 0.0, 0.0)
        self.shown = (0.0, 0.0, 0.0)

    def take(self, spec, now):
        if spec == self.spec:
            return
        self.before, self.spec, self.since = self.shown, spec, now

    def fading(self, now):
        f = float((self.spec or {}).get('fade') or 0)
        return f > 0 and now - self.since < f

    def at(self, now, wall):
        target = wave(self.spec, now - self.since, wall)
        if self.fading(now):
            k = (now - self.since) / float(self.spec['fade'])
            k = k * k * (3 - 2 * k)                       # eased: no jolt at either end
            target = _mix(self.before, target, k)
        self.shown = target
        return target

    def still(self, now):
        return not moving(self.spec) and not self.fading(now)


def duties(rgb):
    """Each pin's share of the 5 ms: gamma, then lifted so anything lit gets
    at least MIN_DUTY. Off stays off."""
    out = []
    for c in rgb:
        c = min(1.0, max(0.0, c))
        out.append(0.0 if c < 0.005 else MIN_DUTY + (1 - MIN_DUTY) * c ** GAMMA)
    return out


class Pins:
    """The three backlight pins, written together: one call sets all three."""

    def __init__(self, names, active_low):
        import gpiod
        from . import lcd
        self.low = active_low
        self.groups = []                               # (writer, [index into names])
        by_chip = {}
        for i, name in enumerate(names):
            chip, off = lcd.parse_pin(name)
            by_chip.setdefault(chip, []).append((i, off))
        for chip, items in by_chip.items():
            offs = [o for _, o in items]
            idx = [i for i, _ in items]
            if hasattr(gpiod, 'request_lines'):                     # libgpiod 2.x
                from gpiod.line import Direction, Value
                req = gpiod.request_lines(chip, consumer='weather-clock-light', config={
                    tuple(offs): gpiod.LineSettings(direction=Direction.OUTPUT)})
                prepare = (lambda offs, Value: lambda vals: {o: Value.ACTIVE if v else Value.INACTIVE
                                                             for o, v in zip(offs, vals)})(offs, Value)
                write = req.set_values
            else:                                                    # libgpiod 1.x
                lines = gpiod.Chip(chip).get_lines(offs)
                lines.request(consumer='weather-clock-light', type=gpiod.LINE_REQ_DIR_OUT)
                prepare = lambda vals: [1 if v else 0 for v in vals]
                write = lines.set_values
            self.groups.append((write, prepare, idx))
        self.last = None
        self._ready = {}

    def ready(self, on):
        """Everything a switch to `on` needs, worked out ahead: the switch
        itself is then one call per chip, so the pulse it ends is the length
        it was timed to be."""
        on = tuple(bool(x) for x in on)
        got = self._ready.get(on)
        if got is None:
            got = self._ready[on] = (on, [(write, prepare([(not on[i]) if self.low else on[i] for i in idx]))
                                          for write, prepare, idx in self.groups])
        return got

    def set(self, on):
        on, calls = on if isinstance(on, tuple) and len(on) == 2 and isinstance(on[1], list) else self.ready(on)
        if on == self.last:
            return
        for write, arg in calls:
            write(arg)
        self.last = on


def _wait_until(target, clock=time.perf_counter):
    d = target - clock()
    if d > SPIN:
        time.sleep(d - SPIN)
    while clock() < target:
        pass


def run(pins, glow, inbox, clock=time.perf_counter, wall=time.time, cycles=None):
    """Forever: take the newest spec, work out each pin's share of the next
    200th of a second, and switch them. `cycles` stops it, for tests."""
    period = 1.0 / HZ
    n = 0
    while cycles is None or n < cycles:
        n += 1
        now = clock()
        if inbox:
            glow.take(inbox.pop(), now)
            inbox.clear()
        d = duties(glow.at(now, wall()))
        partial = [LOWEST < x < 1 - LOWEST for x in d]
        if not any(partial):
            pins.set([x >= 1 - LOWEST for x in d])
            time.sleep(0.02 if not glow.still(now) else 0.05)
            continue
        ready = getattr(pins, 'ready', lambda on: on)
        edges = [(edge, ready([x > LOWEST and (x >= 1 - LOWEST or round(x, 4) > edge) for x in d]))
                 for edge in sorted({round(x, 4) for x, p in zip(d, partial) if p})]
        pins.set(ready([x > LOWEST for x in d]))
        lit = clock()               # timed from when the pins went on, not from when asked
        for edge, state in edges:
            _wait_until(lit + edge * period, clock)
            pins.set(state)
        _wait_until(now + period, clock)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    how = json.loads(argv[0])
    pins = Pins(how['pins'], how.get('active_low', False))
    inbox = []

    def listen():
        for line in sys.stdin:
            try:
                spec = json.loads(line)
            except ValueError:
                continue
            if isinstance(spec, dict):
                inbox.append(spec)
        os._exit(0)                                    # the clock has gone: so does its light
    threading.Thread(target=listen, daemon=True).start()
    run(pins, Glow(), inbox)


# --- the clock's side ---------------------------------------------------------

def spec_of(color):
    from . import light
    spec = getattr(color, 'spec', None)
    if spec is None:
        spec = {'rgb': list(light.RGB.get(str(color), light.RGB['white'])), 'level': 1.0,
                'effect': 'steady', 'fade': 0.0}
    return spec


class GlowBacklight:
    """The backlight through its own process. Sends a spec only when it
    changes; starts the process again, at most every 5 seconds, if it ends."""

    def __init__(self, red, green, blue, active_low=False, popen=subprocess.Popen, clock=time.monotonic):
        self.how = json.dumps({'pins': [red, green, blue], 'active_low': bool(active_low)})
        self._popen, self._clock = popen, clock
        self.proc, self.sent, self.started = None, None, None

    def _alive(self):
        if self.proc is not None and self.proc.poll() is None:
            return True
        if self.started is not None and self._clock() - self.started < 5:
            return False
        self.started = self._clock()
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            self.proc = self._popen([sys.executable, '-m', 'weatherclock.glow', self.how],
                                    stdin=subprocess.PIPE, cwd=here, text=True)
        except OSError as e:
            print('backlight: %s' % e, flush=True)
            self.proc = None
            return False
        self.sent = None
        return True

    def set(self, color):
        spec = spec_of(color)
        if not self._alive() or spec == self.sent:      # alive first: a new process needs telling
            return
        try:
            self.proc.stdin.write(json.dumps(spec) + '\n')
            self.proc.stdin.flush()
            self.sent = spec
        except (OSError, ValueError):
            self.proc = None


if __name__ == '__main__':
    sys.exit(main())
