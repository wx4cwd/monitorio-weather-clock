"""What the screen says and what color it is, as a pure function of the time,
the weather and the settings. No hardware and no network here, so every rule
is tested on a Mac.

The screen is 16 characters by 2 lines. Line 1 is always the clock. Line 2
takes turns through the readings, and an alert takes it over.

The backlight has three on/off color pins, so it can show seven colors and
off. The colors mean, in order of what wins:

  warning or emergency   red (an emergency flashes)
  watch                  yellow
  alerts not checked     magenta, never the calm color: "no alert on the
                         screen" must only ever mean somebody asked and the
                         answer was none (Dickson Weather's own rule)
  advisory               cyan
  otherwise              the calm color from the settings (white)
"""

import math
from datetime import datetime

WIDTH = 16

COLORS = ('off', 'red', 'green', 'blue', 'yellow', 'cyan', 'magenta', 'white')

TIER_RANK = {'none': 0, 'advisory': 1, 'watch': 2, 'warning': 3, 'emergency': 4}

DEFAULTS = {
    'calm_color': 'white',
    'page_seconds': 4,       # how long each reading stays on line 2
    'scroll_step': 0.35,     # seconds per character when an alert scrolls
    'clock_24h': False,
    'night_off': None,       # "22:00": backlight off from here...
    'night_on': None,        # "06:00": ...until here, unless there is a watch or worse
}


def fit(text):
    """Exactly 16 characters: cut, or padded with spaces."""
    text = '' if text is None else str(text)
    return text[:WIDTH].ljust(WIDTH)


def clock_line(now, h24=False):
    """'Sat 12/20  12:56p'. Numeric month on purpose: "Sat Dec 20 12:56p" is
    17 characters, one too many, at the very time of day people look most."""
    date = '%s %d/%d' % (now.strftime('%a'), now.month, now.day)
    if h24:
        t = '%d:%02d' % (now.hour, now.minute)
    else:
        h = now.hour % 12 or 12
        t = '%d:%02d%s' % (h, now.minute, 'a' if now.hour < 12 else 'p')
    return date + ' ' * (WIDTH - len(date) - len(t)) + t


def _num(v):
    """Half up, like the website (JavaScript's Math.round). Python's round()
    sends 90.5 to 90 while dicksonweather.com shows 91."""
    return None if v is None else int(math.floor(v + 0.5))


def reading_pages(w):
    """The line-2 readings, in turn. Each is already 16 or fewer characters.
    A reading the station did not send is left out rather than shown as 0."""
    if w is None or w.get('station') is None:
        return ['Weather offline']
    if w.get('status') == 'down':
        return ['Station offline']
    s = w['station']
    pages = []
    t, feels = _num(s.get('temperature_f')), _num(s.get('feels_like_f'))
    if t is not None:
        if feels is not None and feels != t:
            pages.append('%d°F feels %d°' % (t, feels))
        else:
            pages.append('%d°F' % t)
    wind, gust = s.get('wind_mph'), s.get('wind_gust_mph')
    if wind is not None:
        if wind < 1:                 # the website's rule: under 1 mph is calm
            pages.append('Wind calm')
        else:
            p = 'Wind %s %d' % (s.get('wind_from') or '', _num(wind))
            if gust and _num(gust) > _num(wind):
                p += ' g%d' % _num(gust)
            pages.append(' '.join(p.split()))
    hum, dew = _num(s.get('humidity_pct')), _num(s.get('dew_point_f'))
    if hum is not None:
        pages.append('Hum %d%%' % hum + (' Dew %d°' % dew if dew is not None else ''))
    rain, rate = s.get('rain_today_in'), s.get('rain_rate_in_hr')
    if rain is not None:
        p = 'Rain %.2f"' % rain
        if rate:
            p += ' %.2f/h' % rate
        pages.append(p)
    pr, trend = s.get('pressure_in_hg'), s.get('pressure_trend')
    if pr is not None:
        pages.append(('%.2f %s' % (pr, trend or '')).strip())
    if w.get('status') == 'stale':
        age = s.get('age_seconds')
        pages.append('Old: %d min' % _num(age / 60) if age else 'Readings old')
    return pages or ['No readings']


def alert_text(w):
    """What scrolls across line 2 for the loudest alert, or None."""
    if not w:
        return None
    banner = (w.get('display') or {}).get('banner')
    if banner:
        return banner
    alerts = w.get('alerts') or []
    return alerts[0].get('event') if alerts else None


def marquee(text, t, step):
    """A window of 16 characters sliding along `text`, by time, so the frame
    is the same however often it is asked for. Text that fits stays still."""
    if len(text) <= WIDTH:
        return fit(text)
    loop = text + '    '
    i = int(t / step) % len(loop)
    return (loop + loop)[i:i + WIDTH]


def _minutes(hhmm):
    h, m = hhmm.split(':')
    return int(h) * 60 + int(m)


def in_night(now, off, on):
    if not off or not on:
        return False
    n, a, b = now.hour * 60 + now.minute, _minutes(off), _minutes(on)
    return (a <= n < b) if a < b else (n >= a or n < b)


def tier_of(w):
    """'unknown' when nobody could ask whether there are alerts."""
    if not w or w.get('alerts_status') != 'ok':
        return 'unknown'
    return w.get('highest_tier') or 'none'


def color_for(tier, calm, flash_on=True):
    if tier == 'emergency':
        return 'red' if flash_on else 'off'
    if tier == 'warning':
        return 'red'
    if tier == 'watch':
        return 'yellow'
    if tier == 'unknown':
        return 'magenta'
    if tier == 'advisory':
        return 'cyan'
    return calm


def frame(now, w, settings=None, t=None):
    """(line1, line2, color) for this moment.

    `now` is the local time shown on the clock; `t` is seconds since any fixed
    point (the caller passes time.monotonic()), and decides which reading is up
    and where the scroll is."""
    cfg = dict(DEFAULTS, **(settings or {}))
    if t is None:
        t = now.timestamp()
    tier = tier_of(w)
    line1 = clock_line(now, cfg['clock_24h'])

    pages = reading_pages(w)
    if tier == 'unknown' and w is not None and w.get('station') is not None:
        pages = pages + ['No alert check']
    alert = alert_text(w) if tier not in ('unknown', 'none') else None

    slot = int(t // cfg['page_seconds'])
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        line2 = marquee(alert, t, cfg['scroll_step'])          # it owns line 2
    elif alert and slot % 2 == 0:
        line2 = marquee(alert, t, cfg['scroll_step'])          # every other turn
    else:
        n = slot // 2 if alert else slot
        line2 = fit(pages[n % len(pages)])

    color = color_for(tier, cfg['calm_color'], flash_on=int(t * 2) % 2 == 0)
    loud = tier in ('watch', 'warning', 'emergency')
    if not loud and in_night(now, cfg['night_off'], cfg['night_on']):
        color = 'off'
    return line1, line2, color
