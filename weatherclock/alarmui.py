"""The alarm's screens, the button's hold screens and the Network screen.

Each frame is (line 1, line 2, backlight, glyphs): the 8 custom characters
that frame needs, since these screens draw their own pictures (a bell, sound
waves, a signal meter) and the clock's usual 8 hold the big digits' pieces or
the weather pictures. The screen's character memory can be rewritten while it
shows, so an animation keeps its words still and redraws only the pictures.

Worked out on the owner's demo of the real 16x2 screen (24 Dec 2026): the
ringing screen's sound waves, Release to / Stop Alarm while the button is
held, Alarm / Stopped in green, Shut Down / Canceled, and the snoozed screen
with a z in each top corner.
"""

from datetime import datetime

from . import light as lit
from . import pictures
from .screens import WIDTH, center, clock_time, time_text, _day, _deg, _num
from .words import say, day as day_name, month as month_name

EMPTY = [0] * 8
BELL = [0b00100, 0b01110, 0b01110, 0b01110, 0b11111, 0b00000, 0b00100, 0]
BELL_OFF = [0b00101, 0b01010, 0b01110, 0b01110, 0b11111, 0b10000, 0b00100, 0]
ZZ = [0b00111, 0b00010, 0b00111, 0b11110, 0b00100, 0b01000, 0b11110, 0]
SUN = [0b00100, 0b10001, 0b01110, 0b01110, 0b01110, 0b10001, 0b00100, 0]
POWER = [0b00100, 0b10101, 0b10101, 0b10001, 0b10001, 0b01110, 0b00000, 0]
PLUG = [0b00000, 0b11111, 0b10001, 0b10001, 0b10001, 0b11011, 0b01110, 0]
BLOCK = '█'                           # lcd.encode's full block

# The notes' pictures, by character: \x00 bell, \x01 bell crossed out, \x02 z,
# \x03 sun, \x04 power.
def note_glyphs():
    """The notes' pictures as the Pictures card has them."""
    return [pictures.get(n) for n in ('bell', 'belloff', 'zz', 'sun', 'power')] + [EMPTY, EMPTY, EMPTY]
C_BELL, C_BELL_OFF, C_ZZ, C_SUN, C_POWER = '\x00', '\x01', '\x02', '\x03', '\x04'

HOLD, LONG, OFF = 2.0, 5.0, 10.0      # seconds: Release to, then Shut Down in, then shut down
WAVE_STEP = 0.25                      # an LCD's crystals blur anything faster


def _halves(rows):
    """Rows 10 dots wide, as two characters side by side."""
    return [r >> 5 & 31 for r in rows], [r & 31 for r in rows]


def _flip10(r):
    return sum(((r >> i) & 1) << (9 - i) for i in range(10))


def _rows10(points):
    rows = [0] * 8
    for y, x in points:
        rows[y] |= 1 << (9 - x)
    return rows


# Sound waves across two characters: arcs at three distances from the bell,
# spreading out one at a time, then a beat with none.
ARCS = [[(2, 0), (5, 0), (3, 1), (4, 1)],
        [(1, 3), (6, 3), (2, 4), (3, 4), (4, 4), (5, 4)],
        [(0, 6), (7, 6), (1, 7), (6, 7), (2, 8), (3, 8), (4, 8), (5, 8)]]
WAVE_SETS = ([0], [0, 1], [0, 1, 2], [])


def wave_glyphs(t):
    right = _rows10([p for a in WAVE_SETS[int(t / WAVE_STEP) % 4] for p in ARCS[a]])
    r1, r2 = _halves(right)
    l1, l2 = _halves([_flip10(r) for r in right])
    return [pictures.get('bell'), l1, l2, r1, r2, EMPTY, EMPTY, EMPTY]


def wake_line(timer=False):
    return '\x01\x02\x00 %s \x00\x03\x04' % say('t.up' if timer else 'al.wake')


# --- the backlight for each screen -----------------------------------------------

def _calm(cfg):
    calm = cfg.get('calm_color') or 'white'
    return 'white' if calm == 'off' else calm


def normal_light(cfg):
    return lit.make(_calm(cfg), cfg, lit.brightness(cfg))


def ring_light(cfg):
    how, color = cfg.get('alarm_ring_light') or 'flash', cfg.get('alarm_ring_color') or 'orange'
    if how == 'normal':
        return normal_light(cfg)
    if how == 'flash':
        return lit.make(color, cfg, 1.0, 'flash')
    if how == 'pulse':
        return lit.make(color, cfg, 1.0, 'breathe')
    if how == 'cycle':
        return lit.make('cycle', cfg, 1.0)
    return lit.make(color, cfg, 1.0)                     # Full Brightness


def snooze_light(cfg):
    how, color = cfg.get('alarm_snooze_light') or 'dim', cfg.get('alarm_snooze_color') or 'warm'
    if how == 'normal':
        return normal_light(cfg)
    if how == 'off':
        return lit.make('off', cfg)
    if how == 'pulse':
        return lit.make(color, cfg, 0.7, 'breathe', period=6.0)
    return lit.make(color, cfg, 0.3)                     # Dim


def color_light(cfg, key, default):
    color = cfg.get(key) or default
    return normal_light(cfg) if color == 'normal' else lit.make(color, cfg, 1.0)


def stop_light(cfg):
    return color_light(cfg, 'alarm_stop_color', 'green')


def shutdown_light(cfg):
    return color_light(cfg, 'shutdown_color', 'normal')


# --- the alarm's screens ------------------------------------------------------------

def ringing(now, cfg, t, alert_light=None, timer=False):
    """The time with its seconds, and Wake Up between two ringing bells. A
    warning's or an emergency's color outranks the alarm's light."""
    return (center(time_text(now, '12h_seconds' if (cfg.get('time_format') or '12h').startswith('12h')
                             else '24h_seconds')),
            center(wake_line(timer)), alert_light or ring_light(cfg), wave_glyphs(t))


def snoozed(now, cfg, until):
    """A z in each top corner around the time, kept where it always is, and
    when it rings again below."""
    fmt = cfg.get('time_format') or '12h'
    top = C_ZZ + center(time_text(now, fmt))[1:WIDTH - 1].ljust(WIDTH - 2) + C_ZZ
    return top, center(say('al.until', time=clock_time(until, fmt))), snooze_light(cfg), note_glyphs()


def days_word(cfg, prefix='alarm_'):
    k = {'every': 'al.daily', 'weekdays': 'al.weekdays', 'weekends': 'al.weekends'}.get(cfg.get(prefix + 'days') or 'every')
    return say(k) if k else ''


def alarm_on_lines(cfg, now, n=1):
    prefix = {1: 'alarm_', 2: 'alarm2_', 3: 'alarm3_'}[n]
    fmt = cfg.get('time_format') or '12h'
    h, m = (int(x) for x in (cfg.get(prefix + 'time') or '6:30').split(':'))
    at = clock_time(now.replace(hour=h, minute=m, second=0, microsecond=0), fmt)
    line = '%s %s' % (at, days_word(cfg, prefix))
    return C_BELL + ' ' + say('al.on'), line if len(line) <= WIDTH else at


def good_morning(now, cfg, outlook):
    """Good Morning, with today's high and low when the forecast has them."""
    day = _day(outlook, now.date()) if outlook else None
    if day and day.get('high_f') is not None and day.get('low_f') is not None:
        hi, lo = _num(day['high_f']), _num(day['low_f'])
        bottom = say('al.hilo', hi=_deg(hi), lo=_deg(lo))
        if len(bottom) > WIDTH:
            bottom = say('al.hilo', hi=hi, lo=lo)
    else:
        bottom = '%s %s %d' % (day_name(now), month_name(now), now.day)
    return center(C_SUN + ' ' + say('al.morning')), center(bottom), normal_light(cfg), note_glyphs()


# --- while the button is held -----------------------------------------------------

def hold_screen(held, label, cfg, light):
    """Release to / what letting go will do, from 2 seconds; from 5, the
    count down to Shut Down with a bar filling the bottom line."""
    if held < LONG:
        return center(say('b.release')), center(label), light, note_glyphs()
    left = max(0, int(OFF - held + 0.999))
    bar = BLOCK * min(WIDTH, int((held - LONG) / (OFF - LONG) * WIDTH + 0.5))
    return C_POWER + ' ' + say('b.offin', n=left), bar, shutdown_light(cfg), note_glyphs()


def shut_down_screen(cfg):
    return center(say('stop.off')), center(say('stop.off2')), shutdown_light(cfg), note_glyphs()


# --- the Network screen --------------------------------------------------------------

BAR_X = [(0, 1), (3, 4), (5, 6), (8, 9)]
BAR_TOP = [5, 3, 1, 0]


def meter_glyphs(n):
    """Four bars rising to the right, two characters wide; a bar not lit is a
    dot on the line, so the meter keeps its length."""
    pts = []
    for i, xs in enumerate(BAR_X):
        for y in range(7):
            if (i < n and y >= BAR_TOP[i]) or (i >= n and y == 6):
                pts += [(y, x) for x in xs]
    return _halves(_rows10(pts))


WIFI_ROWS = [0b0001111000, 0b0110000110, 0b1000000001, 0b0001111000, 0b0010000100, 0, 0b0000110000, 0]


def bars_for(rssi):
    if rssi is None:
        return 0
    return 4 if rssi >= -55 else 3 if rssi >= -67 else 2 if rssi >= -75 else 1


def percent_for(rssi):
    return None if rssi is None else max(0, min(100, 2 * (rssi + 100)))


STEP, REST = 0.35, 1.5     # a long network name moves a character every 0.35 s, resting at each end


def slide(text, t):
    if len(text) <= WIDTH:
        return center(text)
    shift = min(len(text) - WIDTH, max(0, int((t - REST) / STEP)))
    return text[shift:shift + WIDTH]


def network_pages(info, cfg):
    """[(top, bottom, seconds)]: the name and address, then Wi-Fi's address
    and network name under its signal, then Ethernet's address."""
    host = info.get('host') or 'Weather Clock'
    wifi, wired = info.get('wifi'), info.get('wired')
    first = (wifi or wired or {}).get('ip') or say('n.none')
    pages = [(center(host), center(first), 3.0)]
    if wifi:
        how, rssi = cfg.get('network_signal') or 'bars', wifi.get('rssi')
        if how == 'percent' and rssi is not None:
            top = ('\x02\x03 ' + say('n.wifi')).ljust(WIDTH - 4)[:WIDTH - 4] + ('%d%%' % percent_for(rssi)).rjust(4)
        elif how == 'rssi' and rssi is not None:
            top = ('\x02\x03 ' + say('n.wifi')).ljust(WIDTH - 7)[:WIDTH - 7] + ('%d dBm' % rssi).rjust(7)
        else:
            top = center(say('n.wifi') + ' \x00\x01')
        ssid = wifi.get('ssid') or ''
        pages.append((top, center(wifi.get('ip') or ''), 3.0))
        if ssid:
            pages.append((top, ssid, 2 * REST + (len(ssid) - WIDTH) * STEP if len(ssid) > WIDTH else 3.0))
    if wired:
        pages.append((center('\x04 ' + say('n.ethernet')), center(wired.get('ip') or ''), 3.0))
    return pages


def network(info, cfg, since):
    """The Network screen `since` seconds after it came up."""
    pages = network_pages(info, cfg)
    total = sum(p[2] for p in pages)
    t, i = since % total, 0
    while t >= pages[i][2]:
        t -= pages[i][2]
        i += 1
    top, bottom, _ = pages[i]
    m1, m2 = meter_glyphs(bars_for((info.get('wifi') or {}).get('rssi')))
    glyphs = [m1, m2, pictures.get('wifil'), pictures.get('wifir'), pictures.get('plug'), EMPTY, EMPTY, EMPTY]
    # Always the whole line: the screen keeps what a shorter line leaves uncovered
    # (a network name drawn over the address kept its last digits, 24 Dec 2026).
    return top.ljust(WIDTH)[:WIDTH], slide(bottom, t).ljust(WIDTH), normal_light(cfg), glyphs


# --- the alarm-set mark --------------------------------------------------------

def any_alarm_on(cfg):
    return bool(cfg.get('alarm_on') or cfg.get('alarm2_on') or cfg.get('alarm3_on'))


def with_mark(frame, cfg):
    """A bell in the top line's last cell while an alarm is set, when that
    cell is free (a centered time leaves it so; the classic face's line fills
    it, and then there is no mark). The bell takes a free custom character
    (pictures.place), so on the big digits, which use all 8, it is a blank."""
    if not cfg.get('alarm_mark', True) or not any_alarm_on(cfg):
        return frame
    top = frame[0] or ''
    if len(top) != WIDTH or top[-1] != ' ' or top[-2:-1] not in (' ',):
        return frame
    return (top[:-1] + pictures.token('bell'),) + tuple(frame[1:])


# --- the countdown timer ------------------------------------------------------

def clock_left(seconds):
    s = int(seconds + 0.999)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


def with_timer(now, cfg, left, light):
    """A running timer has the screen, like a kitchen timer: the time of day
    above, the time left beside an hourglass below. (Under a weather reading
    the countdown read as that reading's value: Humidity 9:59.)"""
    fmt = cfg.get('time_format') or '12h'
    return (center(time_text(now, fmt)), center(pictures.token('timer') + ' ' + say('t.left', time=clock_left(left))),
            light)
