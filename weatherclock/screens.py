"""What the screen says and what color it is, as a pure function of the time,
the weather and the settings. No hardware and no network here, so every rule
is tested on a Mac.

The screen is 16 characters by 2 lines. Three layouts:

  time_date  the time, centered, over the date; then weather screens of two
             lines each, taking turns. A warning keeps the time on top and
             scrolls the alert below it. (The default.)
  classic    a date-and-time line on top, one reading at a time below
  big        the big-digit faces from bigdigits, taking turns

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
from datetime import datetime, timedelta

from . import bigdigits, icons

WIDTH = 16

COLORS = ('off', 'red', 'green', 'blue', 'yellow', 'cyan', 'magenta', 'white')

TIER_RANK = {'none': 0, 'advisory': 1, 'watch': 2, 'warning': 3, 'emergency': 4}

DEFAULTS = {
    'layout': 'time_date',
    'time_format': '12h_seconds',
    'date_format': 'dow_mdy',
    'time_seconds': 8,       # time_date: the time screen stays up this long...
    'weather_seconds': 4,    # ...then each weather screen this long
    'calm_color': 'white',
    'page_seconds': 4,       # how long each reading stays on line 2
    'scroll_step': 0.35,     # seconds per character when an alert scrolls
    'clock_24h': False,
    'night_off': None,       # "22:00": backlight off from here...
    'night_on': None,        # "06:00": ...until here, unless there is a watch or worse
    # The faces take turns, each for its seconds. A warning or emergency shows
    # the classic face only, so its alert scrolls.
    'faces': [['big_time', 20], ['time_temp', 10], ['classic', 12]],
    'digit_style': 'rounded',  # rounded, square or segment (see bigdigits)
    'big_seconds': False,      # big time packed tight, with small seconds at the right
    'show_forecast': True,     # today's and tomorrow's high, low and rain chance
    'show_sun': True,          # sunrise and sunset
    'show_icons': True,        # a weather picture beside the temperature and forecast
    'show_lights': True,       # Home Lights, where /etc/weather-clock.json names one
}

FACES = ('big_time', 'time_temp', 'classic', 'big_minutes_seconds', 'time_seconds')

# Every format the settings page offers, by key. A key the page does not know
# is never stored (settings.py), so a format here is the whole list.
TIME_FORMATS = {
    '12h_seconds': '12:56:07 PM',
    '12h': '12:56 PM',
    '24h_seconds': '12:56:07 (24-hour)',
    '24h': '12:56 (24-hour)',
}
DATE_FORMATS = {
    'dow_mdy': 'Sun 12/20/2026',
    'dow_mdy_zero': 'Sun 01/07/2026',
    'long': 'Sunday, Dec 20',
    'short': 'Sun Dec 20',
    'mdy': '12/20/2026',
}


def center(text):
    text = '' if text is None else str(text)
    return text[:WIDTH].center(WIDTH)


def time_text(now, fmt='12h_seconds'):
    if fmt.startswith('24h'):
        t = '%d:%02d' % (now.hour, now.minute)
    else:
        t = '%d:%02d' % (now.hour % 12 or 12, now.minute)
    if fmt.endswith('seconds'):
        t += ':%02d' % now.second
    if not fmt.startswith('24h'):
        t += ' AM' if now.hour < 12 else ' PM'
    return t


def date_text(now, fmt='dow_mdy'):
    day = now.strftime('%a')
    if fmt == 'dow_mdy_zero':
        return '%s %02d/%02d/%d' % (day, now.month, now.day, now.year)
    if fmt == 'long':
        # "Wednesday, Dec 30" is 17: the one case that drops the comma
        text = '%s, %s %d' % (now.strftime('%A'), now.strftime('%b'), now.day)
        return text if len(text) <= WIDTH else text.replace(',', '', 1)
    if fmt == 'short':
        return '%s %s %d' % (day, now.strftime('%b'), now.day)
    if fmt == 'mdy':
        return '%d/%d/%d' % (now.month, now.day, now.year)
    return '%s %d/%d/%d' % (day, now.month, now.day, now.year)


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
    if w is not None and w.get('status') == 'loading':
        return ['Loading weather']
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


def clock_time(dt, fmt='12h_seconds'):
    """'4:45 PM', or '16:45' when the clock is set to 24-hour."""
    if fmt.startswith('24h'):
        return '%d:%02d' % (dt.hour, dt.minute)
    return '%d:%02d %s' % (dt.hour % 12 or 12, dt.minute, 'AM' if dt.hour < 12 else 'PM')


def when(value, now):
    """An ISO time from a source as a datetime in the clock's own zone, or
    None. A time with no zone (Open-Meteo answers in the town's own) is taken
    as already local."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=now.tzinfo)
    return dt.astimezone(now.tzinfo) if now.tzinfo else dt.astimezone().replace(tzinfo=None)


def until_text(ends, now, fmt='12h_seconds'):
    """' until 4:45 PM', ' until Mon 6:00 AM' on another day, or '' when the
    end is unknown or already past (an old end is worse than none)."""
    end = when(ends, now)
    if end is None:
        return ''
    ref = now if now.tzinfo or end.tzinfo is None else now.replace(tzinfo=end.tzinfo)
    if end <= ref:
        return ''
    day = '' if end.date() == ref.date() else end.strftime('%a') + ' '
    return ' until %s%s' % (day, clock_time(end, fmt))


def alert_text(w, now=None, fmt='12h_seconds'):
    """What scrolls across line 2 for the loudest alert, or None: the feed's
    own banner, or the alert's name and when it ends ("Tornado Warning until
    4:45 PM")."""
    if not w:
        return None
    banner = (w.get('display') or {}).get('banner')
    if banner:
        return banner
    alerts = w.get('alerts') or []
    if not alerts:
        return None
    a = alerts[0]
    text = a.get('event') or ''
    if now is not None:
        text += until_text(a.get('ends') or a.get('expires'), now, fmt)
    return text or None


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
    """'unknown' when nobody could ask whether there are alerts.

    'not_offered' is Open-Meteo, which has no alerts anywhere: there is no
    question to fail to ask, so it is none rather than a box that stays
    magenta for ever outside the US. The settings page says alerts are off."""
    if not w:
        return 'unknown'
    if w.get('status') == 'loading':          # not heard yet is not unheard
        return 'none'
    if w.get('alerts_status') == 'not_offered':
        return 'none'
    if w.get('alerts_status') != 'ok':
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


def big_time(now, h24=False, style='rounded', seconds=False):
    """12:56 two lines tall. Fixed columns, so the colon never moves:
    hour 0-2 and 4-6, colon 7, minutes 8-10 and 12-14, a/p in 15.

    With `seconds` the digits pack with no gap (13 columns, colon at 6) and
    the last three hold the seconds on top and am/pm below."""
    if h24:
        hour, mark = now.hour, ''
    else:
        hour, mark = (now.hour % 12 or 12), ('am' if now.hour < 12 else 'pm')
    gap = 0 if seconds else 1
    ht, hb = bigdigits.big('%2d' % hour, gap, style)
    mt, mb = bigdigits.big('%02d' % now.minute, gap, style)
    top = ht + bigdigits.COLON[0] + mt
    bottom = hb + bigdigits.COLON[1] + mb
    if seconds:
        return (top + ' %02d' % now.second, bottom + (' ' + mark).ljust(3))
    return top + ' ', bottom + (mark[:1] or ' ')


def big_minutes_seconds(now, h24=False, style='segment'):
    """MM:SS big, packed tight, with the hour small at the left and am/pm
    under it: "12" over "pm", then 56:07 across both lines."""
    if h24:
        hour, mark = '%2d' % now.hour, ''
    else:
        hour, mark = '%2d' % (now.hour % 12 or 12), ('am' if now.hour < 12 else 'pm')
    mt, mb = bigdigits.big('%02d' % now.minute, 0, style)
    st, sb = bigdigits.big('%02d' % now.second, 0, style)
    return (hour + ' ' + mt + bigdigits.COLON[0] + st,
            mark.ljust(2) + ' ' + mb + bigdigits.COLON[1] + sb)


def time_seconds(now, h24=False, style='rounded'):
    """The time_temp layout with the seconds big on the right."""
    top, bottom = bigdigits.big('%02d' % now.second, 1, style)
    left = WIDTH - len(top)
    clock = clock_line(now, h24).split()[-1]
    day = '%s %d' % (now.strftime('%a'), now.day)
    return clock[:left].ljust(left) + top, day[:left].ljust(left) + bottom


def time_temp(now, w, h24=False, style='rounded'):
    """Small time and day on the left, the temperature big on the right, or
    None when there is no current temperature to show: a big number that is
    old or missing would read as now."""
    if not w or w.get('status') != 'live' or not w.get('station'):
        return None
    t = _num(w['station'].get('temperature_f'))
    if t is None:
        return None
    top, bottom = bigdigits.big(str(t), 1, style)
    if len(top) + 1 > 10:                       # 102 or -12: close the gaps
        top, bottom = bigdigits.big(str(t), 0, style)
    top, bottom = top + '°', bottom + ' '
    left = WIDTH - len(top)
    clock = clock_line(now, h24).split()[-1]    # "12:56p"
    day = '%s %d' % (now.strftime('%a'), now.day)
    return (clock[:left].ljust(left) + top, day[:left].ljust(left) + bottom)


def face_for(t, faces):
    """Which face is up at time t, by each face's seconds in turn."""
    faces = [(f, s) for f, s in faces if f in FACES and s > 0] or [('classic', 1)]
    total = sum(s for _, s in faces)
    at = t % total
    for f, s in faces:
        if at < s:
            return f
        at -= s
    return faces[-1][0]


def weather_screens(w, pic=''):
    """The two-line weather screens, in turn. A reading the station did not
    send is left out, and a screen with nothing on it is dropped. `pic` is the
    sky's picture, put before the temperature when a form of the line has
    room for it; the full wording without it beats a picture."""
    if w is not None and w.get('status') == 'loading':
        return [('Weather', 'Loading')]
    if w is None or w.get('station') is None:
        return [('Weather', 'offline')]
    if w.get('status') == 'down':
        return [('Weather station', 'not reporting')]
    s = w['station']
    screens = []

    t, feels = _num(s.get('temperature_f')), _num(s.get('feels_like_f'))
    temp = None
    if t is not None:
        forms = [('%d°F', (t,))]
        if feels is not None and feels != t:   # -15°F feels -32°F is 17
            forms = [(f, (t, feels)) for f in ('%d°F  feels %d°F', '%d°F feels %d°F', '%d°F feels %d°')]
        texts = [f % v for f, v in forms]
        if pic:
            texts = [pic + ' ' + x for x in texts] + texts
        temp = next((x for x in texts if len(x) <= WIDTH), texts[-1])
    wind, gust = s.get('wind_mph'), s.get('wind_gust_mph')
    wind_line = None
    if wind is not None:
        if wind < 1:                 # the website's rule: under 1 mph is calm
            wind_line = 'Wind calm'
        else:
            tail = ' g%d' % _num(gust) if gust and _num(gust) > _num(wind) else ' mph'
            wind_line = ' '.join(('Wind %s %d' % (s.get('wind_from') or '', _num(wind))).split()) + tail
    screens.append((temp, wind_line))

    hum, dew = _num(s.get('humidity_pct')), _num(s.get('dew_point_f'))
    screens.append(('Humidity %d%%' % hum if hum is not None else None,
                    'Dew point %d°F' % dew if dew is not None else None))

    rain, rate = s.get('rain_today_in'), s.get('rain_rate_in_hr')
    pr, trend = s.get('pressure_in_hg'), s.get('pressure_trend')
    pressure = ('%.2f in %s' % (pr, trend or '')).strip() if pr is not None else None
    rain_line = 'Rain today %.2f"' % rain if rain is not None else None
    if rate:
        screens.append((rain_line, 'Now %.2f in/hr' % rate))
        screens.append(('Pressure', pressure))
    else:
        screens.append((rain_line, pressure))

    if w.get('status') == 'stale':
        age = s.get('age_seconds')
        screens.append(('Readings are', '%d minutes old' % _num(age / 60) if age else 'old'))
    screens = [(a, b) for a, b in screens if a or b]
    return screens or [('No readings', '')]


def _deg(n):
    return '%d°' % n


def _day(outlook, d):
    for day in (outlook or {}).get('days') or []:
        if day.get('date') == d.isoformat():
            return day
    return None


def forecast_screens(outlook, now, pictures=True):
    """Today (until 3 PM, when its high is mostly past) and tomorrow, each
    "☀ Today 61°/43°" over "Rain chance 40%". A day missing either number is
    left out rather than shown half empty."""
    out = []
    today = now.date()
    tomorrow = today + timedelta(days=1)
    for d, name in ((today, 'Today'), (tomorrow, tomorrow.strftime('%a'))):
        if d == today and now.hour >= 15:
            continue
        day = _day(outlook, d)
        if not day or day.get('high_f') is None or day.get('low_f') is None:
            continue
        hi, lo = _num(day['high_f']), _num(day['low_f'])
        pic = icons.char(day.get('sky')) if pictures else ''
        top = None
        for form in (pic + ' %s %s/%s' if pic else None, '%s %s/%s', '%s %d/%d'):
            if form is None:
                continue
            text = form % ((name, _deg(hi), _deg(lo)) if '%s/%s' in form else (name, hi, lo))
            if len(text) <= WIDTH:
                top = text
                break
        rain = day.get('rain_pct')
        bottom = 'Rain chance %d%%' % _num(rain) if rain is not None else None
        out.append((top, bottom))
    return out


def sun_screen(outlook, now, fmt='12h_seconds'):
    """Sunrise and sunset for today, or for tomorrow once today's sun is down."""
    for d in (now.date(), now.date() + timedelta(days=1)):
        day = _day(outlook, d)
        if not day:
            continue
        rise, sets = when(day.get('sunrise'), now), when(day.get('sunset'), now)
        if rise is None or sets is None:
            continue
        ref = now if sets.tzinfo is None or now.tzinfo else now.replace(tzinfo=sets.tzinfo)
        if d == now.date() and sets <= ref:
            continue
        return ('Sunrise ' + clock_time(rise, fmt), 'Sunset ' + clock_time(sets, fmt))
    return None


def lights_screen(lights, now, fmt='12h_seconds'):
    """"Lights: 3 on" over what the schedule does next."""
    if not lights:
        return None
    n = lights.get('on') or 0
    top = 'Away mode' if lights.get('away') else ('Lights all off' if n == 0 else 'Lights: %d on' % n)
    nxt = lights.get('next') or {}
    at = when(nxt.get('at'), now)
    what = (nxt.get('what') or '').removeprefix('Run ')   # "Run Christmas Lights": the scene's name says it
    bottom = ('%s %s' % (clock_time(at, fmt), what)).strip() if at else None
    return (top, bottom)


def extra_screens(now, cfg, outlook, lights):
    pictures = cfg['show_icons'] and cfg['layout'] != 'big'
    out = []
    if cfg['show_forecast']:
        out += forecast_screens(outlook, now, pictures)
    if cfg['show_sun']:
        sc = sun_screen(outlook, now, cfg['time_format'])
        if sc:
            out.append(sc)
    if cfg['show_lights']:
        sc = lights_screen(lights, now, cfg['time_format'])
        if sc:
            out.append(sc)
    return out


def _line(text, at, step):
    """A line of a two-line screen: centered, or scrolling when too long."""
    text = text or ''
    return marquee(text, at, step) if len(text) > WIDTH else center(text)


def _long_enough(screen, seconds, step):
    """A screen with a scrolling line stays up until it has scrolled through once."""
    longest = max(len(x or '') for x in screen)
    return max(seconds, (longest + 4) * step) if longest > WIDTH else seconds


def time_date_frame(now, w, cfg, t, tier, outlook=None, lights=None):
    clock = center(time_text(now, cfg['time_format']))
    alert = alert_text(w, now, cfg['time_format']) if tier not in ('unknown', 'none') else None
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        return clock, marquee(alert, t, cfg['scroll_step'])   # the time stays up

    pic = icons.char((outlook or {}).get('sky')) if cfg['show_icons'] else ''
    weather = weather_screens(w, pic if w and w.get('status') == 'live' else '')
    screens = [None] + weather + extra_screens(now, cfg, outlook, lights)
    if tier == 'unknown' and w is not None:
        screens.insert(1, ("Can't check", 'for alerts'))
    if alert:
        screens.insert(1, ('Alert', alert))
    step = cfg['scroll_step']
    lengths = [cfg['time_seconds'] if s is None else _long_enough(s, cfg['weather_seconds'], step)
               for s in screens]
    at = t % sum(lengths)
    for sc, n in zip(screens, lengths):
        if at < n:
            break
        at -= n
    if sc is None:
        return clock, center(date_text(now, cfg['date_format']))
    top, bottom = sc
    return _line(top, at, step), _line(bottom, at, step)


SETUP = (('Weather clock', 'needs your town'), ('Open in browser:', None))


def setup_frame(address, t, calm='white'):
    """A new box with no town and no feed: where to go to set one. The
    address is the box's own (or 'No network' when it has none)."""
    top, bottom = SETUP[int(t // 4) % 2]
    return center(top), center(bottom or address), ('white' if calm == 'off' else calm)


UNSET = ('Setting the time', 'Needs internet')


def unset_frame(w, cfg, t, tier):
    """Until the time is known since boot, no screen shows a time: the time
    screen says it is being set, a warning scrolls under that, and the weather
    screens still take turns, because an alert matters more than the hour."""
    alert = alert_text(w) if tier not in ('unknown', 'none') else None
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        return center(UNSET[0]), marquee(alert, t, cfg['scroll_step'])
    screens = [UNSET] + weather_screens(w)
    if alert:
        first = (w.get('alerts') or [{}])[0]
        screens.insert(1, ('Alert', first.get('event') or alert))
    lengths = [cfg['time_seconds']] + [cfg['weather_seconds']] * (len(screens) - 1)
    at = t % sum(lengths)
    for sc, n in zip(screens, lengths):
        if at < n:
            break
        at -= n
    top, bottom = sc
    return center(top), marquee(bottom, at, cfg['scroll_step']) if len(bottom) > WIDTH else center(bottom)


def frame(now, w, settings=None, t=None, time_known=True, outlook=None, lights=None):
    """(line1, line2, color) for this moment.

    With `time_known` False the box booted after a power cut and has not had
    the time from the internet yet, so `now` is a guess and is never shown.

    `now` is the local time shown on the clock; `t` is seconds since any fixed
    point (the caller passes time.monotonic()), and decides which face and
    reading are up and where the scroll is."""
    cfg = dict(DEFAULTS, **(settings or {}))
    if t is None:
        t = now.timestamp()
    tier = tier_of(w)
    color = color_for(tier, cfg['calm_color'], flash_on=int(t * 2) % 2 == 0)
    loud = tier in ('watch', 'warning', 'emergency')
    if not time_known:
        if not loud:
            color = 'magenta'        # something is not right; never the calm color
        return unset_frame(w, cfg, t, tier) + (color,)
    if not loud and in_night(now, cfg['night_off'], cfg['night_on']):
        color = 'off'

    if cfg['layout'] == 'time_date':
        return time_date_frame(now, w, cfg, t, tier, outlook, lights) + (color,)

    face = 'classic'
    if cfg['layout'] == 'big' and TIER_RANK.get(tier, 0) < TIER_RANK['warning']:
        face = face_for(t, cfg['faces'])
    if face == 'big_time':
        return big_time(now, cfg['clock_24h'], cfg['digit_style'], cfg['big_seconds']) + (color,)
    if face == 'big_minutes_seconds':
        return big_minutes_seconds(now, cfg['clock_24h'], cfg['digit_style']) + (color,)
    if face == 'time_seconds':
        return time_seconds(now, cfg['clock_24h'], cfg['digit_style']) + (color,)
    if face == 'time_temp':
        lines = time_temp(now, w, cfg['clock_24h'], cfg['digit_style'])
        if lines:
            return lines + (color,)
        # nothing current to show big: the classic face says why

    line1 = clock_line(now, cfg['clock_24h'])
    pages = reading_pages(w)
    if tier == 'unknown' and w is not None and w.get('station') is not None:
        pages = pages + ['No alert check']
    alert = alert_text(w, now, cfg['time_format']) if tier not in ('unknown', 'none') else None
    for top, bottom in extra_screens(now, dict(cfg, show_icons=False), outlook, lights):
        pages += [p for p in (top, bottom) if p and len(p) <= WIDTH]

    slot = int(t // cfg['page_seconds'])
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        line2 = marquee(alert, t, cfg['scroll_step'])          # it owns line 2
    elif alert and slot % 2 == 0:
        line2 = marquee(alert, t, cfg['scroll_step'])          # every other turn
    else:
        n = slot // 2 if alert else slot
        line2 = fit(pages[n % len(pages)])
    return line1, line2, color
