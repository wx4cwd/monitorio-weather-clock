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
import re
from datetime import datetime, timedelta

from . import bigdigits, icons, readings
from .words import say, day as day_name, month as month_name
from . import light as lit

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
    'scroll_step': 0.35,     # seconds per character when long text scrolls (Speed)
    'balance_red': 100, 'balance_green': 100, 'balance_blue': 100, 'color_mix': {},
    'alert_hold': 'once',    # an alert screen: 'once' or 'twice' through, or at least this many seconds
    'help_text': 'hint',     # the settings page's (?): 'hint', 'always' or 'off'
    'screen_type': 'wired', 'serlcd_size': '16x2', 'serlcd_firmware': 'stock', 'serlcd_contrast': None,
    'long_text': 'scroll',   # 'scroll', or 'pages': a line's worth at a time, word by word
    # The backlight (light.py, glow.py): a color per kind of screen ('same'
    # is the clock's), brightness, night dimming, effects and their timing.
    'color_weather': 'same', 'color_forecast': 'same', 'color_lights': 'same',
    'brightness': 100, 'night_level': 0,
    'change_effect': 'fade', 'fade_seconds': 0.8,
    'effect_emergency': 'flash', 'effect_warning': 'steady', 'effect_watch': 'steady',
    'effect_advisory': 'steady',
    'flash_on': 0.5, 'flash_off': 0.5, 'breathe_seconds': 3, 'cycle_seconds': 30,
    'alarm_light': 'none', 'sunrise_minutes': 10,
    'color_emergency': 'red', 'color_warning': 'red', 'color_watch': 'yellow', 'color_advisory': 'cyan',
    'color_unknown': 'magenta',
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
    # Weather tab (readings.py turns these into text)
    'readings': list(readings.DEFAULT_ORDER),
    'weather_style': 'pairs',  # pairs, single or with_time
    'temp_unit': 'f', 'temp_decimals': 0, 'wind_unit': 'mph', 'rain_unit': 'in', 'pressure_unit': 'inhg',
    'forecast_days': None,     # 0, 2 or 5; None follows show_forecast (2 or 0)
    'rain_chance_min': 0,      # the forecast's rain line only from this chance up
    'show_moon': False,
    'show_alerts': True,
    'flash_emergency': True,
    'station_warnings': True,  # old readings, a station's low battery
    # Lights tab
    'lights_hide_off': False,
    'lights_names': 0,         # how many names of the lights on to scroll, 0 for none
    'lights_next': 'always',   # off, always or evening (4 PM to midnight)
    'lights_away': True,
    'lights_late': None,       # "23:00": from here until 5 AM, lights left on are called out...
    'lights_late_color': 'blue',  # ...and the backlight turns this calm color
    # The person's own alerts (alarms.py), all off until turned on
    'alarm_cold': None, 'alarm_heat': None, 'alarm_wind': None, 'alarm_rain': False, 'alarm_pressure': False,
    'davis_live': True,        # a WLL's wind and rain every 2.5 seconds (livewind.py)
    # Sound (sound.py, ring.py): off until a speaker is picked
    'sound_out': 'off', 'sound_pin': 'PA6', 'sound_volume': 75, 'amp_pin': 'off',
    'alarm_out': 'same', 'alarm_pin': 'PA13', 'alarm_gap': 0.5,
    'button_board': 'next', 'button_pin': 'off', 'button_press': 'next', 'button_hold': 'alarm',
    'button_ringing': 'snooze',
    'snooze_minutes': 9, 'snooze_limit': 3,
    'alarm_ring_light': 'flash', 'alarm_ring_color': 'orange', 'alarm_snooze_light': 'dim',
    'alarm_snooze_color': 'warm', 'alarm_stop_color': 'green', 'shutdown_color': 'normal',
    'show_snoozed': 3, 'show_alarm_on': 3, 'show_alarm_off': 3, 'show_stopped': 2,
    'network_signal': 'bars', 'clock_board_warn': True, 'alarm_mark': True,
    'timer_minutes': 5,
    'alarm2_on': False, 'alarm2_time': '8:00', 'alarm2_days': 'weekends', 'alarm2_sound': 'same',
    'alarm3_on': False, 'alarm3_time': '7:00', 'alarm3_days': 'every', 'alarm3_sound': 'same', 'alarms_paused': [],
    'speaker_tuning': {'on': True, 'low_cut': 0, 'bass': 0, 'treble': 0, 'cuts': [], 'guard': 'off'},
    'alert_sound_for': 'warning', 'alert_sound': 'weather-radio', 'sound_quiet_night': False,
    'alarm_on': False, 'alarm_time': '6:30', 'alarm_days': 'weekdays', 'alarm_sound': 'alarm-clock',
    'alarm_minutes': 3, 'custom_sounds': [],
    'chime': 'off', 'chime_sound': 'bell', 'chime_hours': '8-21',
    'alert_speak': False, 'speech_voice': 'en-us', 'speech_speed': 160,
    'speech_engine': 'roger',
    'show_trends': False, 'reminders': [],
    'ntfy_alerts': 'off', 'ntfy_restarts': True, 'ntfy_wifi': True, 'ntfy_topic': None, 'ntfy_server': None,
    'mqtt_on': False, 'mqtt_host': None, 'mqtt_port': None, 'mqtt_user': None, 'mqtt_password': None,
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


def center(text, width=WIDTH):
    text = '' if text is None else str(text)
    return text[:width].center(width)


def time_text(now, fmt='12h_seconds'):
    if fmt.startswith('24h'):
        t = '%d:%02d' % (now.hour, now.minute)
    else:
        t = '%d:%02d' % (now.hour % 12 or 12, now.minute)
    if fmt.endswith('seconds'):
        t += ':%02d' % now.second
    if not fmt.startswith('24h'):
        t += ' ' + say('time.am' if now.hour < 12 else 'time.pm')
    return t


def date_text(now, fmt='dow_mdy'):
    day = day_name(now)
    if fmt == 'dow_mdy_zero':
        return '%s %02d/%02d/%d' % (day, now.month, now.day, now.year)
    if fmt == 'long':
        # "Wednesday, Dec 30" is 17: the one case that drops the comma
        text = '%s, %s %d' % (day_name(now, True), month_name(now), now.day)
        return text if len(text) <= WIDTH else text.replace(',', '', 1)
    if fmt == 'short':
        return '%s %s %d' % (day, month_name(now), now.day)
    if fmt == 'mdy':
        return '%d/%d/%d' % (now.month, now.day, now.year)
    return '%s %d/%d/%d' % (day, now.month, now.day, now.year)


def fit(text, width=WIDTH):
    """Exactly 16 characters (or `width`): cut, or padded with spaces."""
    text = '' if text is None else str(text)
    return text[:width].ljust(width)


def clock_line(now, h24=False):
    """'Sat 12/20  12:56p'. Numeric month on purpose: "Sat Dec 20 12:56p" is
    17 characters, one too many, at the very time of day people look most."""
    date = '%s %d/%d' % (day_name(now), now.month, now.day)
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


CUSTOM_KEYS = ('readings', 'temp_unit', 'temp_decimals', 'wind_unit', 'rain_unit', 'pressure_unit')


def reading_pages(w, cfg=None):
    """The line-2 readings, in turn. Each is already 16 or fewer characters.
    A reading the station did not send is left out rather than shown as 0.

    With the readings, order or units changed on the Weather tab, the pages
    are readings.py's lines; left alone, the classic face keeps its own
    shorter forms ("Hum 91% Dew 27°")."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    if any(cfg[k] != DEFAULTS[k] for k in CUSTOM_KEYS) and w and w.get('station') \
            and w.get('status') not in ('down', 'loading'):
        pages = [(ln.paired if len(ln.paired) <= WIDTH else ln.value)
                 for k in readings.order(cfg) for ln in readings.lines_for(k, w['station'], w, cfg)]
        if w.get('status') == 'stale' and cfg['station_warnings']:
            age = w['station'].get('age_seconds')
            pages.append(say('w.oldmin', n=_num(age / 60)) if age else say('w.old'))
        return pages or [say('w.none')]
    if w is not None and w.get('status') == 'loading':
        return [say('w.loading')]
    if w is None or w.get('station') is None:
        return [say('w.offline')]
    if w.get('status') == 'down':
        return [say('w.stoff')]
    s = w['station']
    pages = []
    t, feels = _num(s.get('temperature_f')), _num(s.get('feels_like_f'))
    mark = readings.arrow((w.get('trends') or {}).get('temp')) if cfg.get('show_trends') else ''
    if t is not None:
        if feels is not None and feels != t:
            pages.append('%d°F%s %s %d°' % (t, mark, say('r.feels'), feels))
        else:
            pages.append('%d°F%s' % (t, ' ' + mark if mark else ''))
    wind, gust = s.get('wind_mph'), s.get('wind_gust_mph')
    if wind is not None:
        if wind < 1:                 # the website's rule: under 1 mph is calm
            pages.append(say('r.windcalm'))
        else:
            p = '%s %s %d' % (say('r.wind'), s.get('wind_from') or '', _num(wind))
            if gust and _num(gust) > _num(wind):
                p += ' %s%d' % (say('r.gust'), _num(gust))
            pages.append(' '.join(p.split()))
    hum, dew = _num(s.get('humidity_pct')), _num(s.get('dew_point_f'))
    if hum is not None:
        pages.append('%s %d%%' % (say('r.humshort'), hum) + (' %s %d°' % (say('r.dewshort'), dew) if dew is not None else ''))
    rain, rate = s.get('rain_today_in'), s.get('rain_rate_in_hr')
    if rain is not None:
        p = '%s %.2f"' % (say('r.rain'), rain)
        if rate:
            p += ' %.2f/h' % rate
        pages.append(p)
    pr, trend = s.get('pressure_in_hg'), s.get('pressure_trend')
    if pr is not None:
        if cfg.get('show_trends') and readings.arrow(trend):
            pages.append('%.2f %s' % (pr, readings.arrow(trend)))
        else:
            pages.append(('%.2f %s' % (pr, readings.trend_word(trend))).strip())
    if w.get('status') == 'stale':
        age = s.get('age_seconds')
        pages.append(say('w.oldmin', n=_num(age / 60)) if age else say('w.old'))
    return pages or [say('w.none')]


def clock_time(dt, fmt='12h_seconds'):
    """'4:45 PM', or '16:45' when the clock is set to 24-hour."""
    if fmt.startswith('24h'):
        return '%d:%02d' % (dt.hour, dt.minute)
    return '%d:%02d %s' % (dt.hour % 12 or 12, dt.minute, say('time.am' if dt.hour < 12 else 'time.pm'))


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
    day = '' if end.date() == ref.date() else day_name(end) + ' '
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


def marquee(text, t, step, width=WIDTH):
    """A window of 16 characters sliding along `text`, by time, so the frame
    is the same however often it is asked for. Text that fits stays still."""
    if len(text) <= width:
        return fit(text, width)
    loop = text + '    '
    i = int(t / step) % len(loop)
    return (loop + loop)[i:i + width]


# Page by page, each part stays up as long as eight characters take to scroll
# at the same Speed: about 3 s at Normal.
PAGE_HOLD = 8


_CLOCK = re.compile(r'\d{1,2}:\d{2}(:\d{2})?$')
_AMPM = {'AM', 'PM', 'A.M.', 'P.M.', 'am', 'pm'}
def _day_words():
    """The day names as worded now (Language tab), which keep a time with them."""
    return {say('day.' + d) for d in ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')} | {say('today'), say('tomorrow')}


def _units(text):
    """The words of `text`, with each time kept as one: "12:30 AM",
    "Thu 12:00 AM", "Tomorrow 6:00 PM", so a page never splits one."""
    words = text.split()
    out, i = [], 0
    while i < len(words):
        unit, j = [words[i]], i + 1
        if words[i] in _day_words() and j < len(words) and _CLOCK.match(words[j]):
            unit.append(words[j])
            j += 1
        if _CLOCK.match(unit[-1]) and j < len(words) and words[j].rstrip('.,;') in _AMPM:
            unit.append(words[j])
            j += 1
        out.append(' '.join(unit))
        i = j
    return out


def text_pages(text, width=WIDTH):
    """Text cut into lines of up to 16 characters, whole words kept together
    and a time never split from its AM, PM or day (a word longer than a line
    is cut where it has to be)."""
    out, cur = [], ''
    for word in _units(text):
        while len(word) > width:
            if cur:
                out.append(cur)
                cur = ''
            out.append(word[:width])
            word = word[width:]
        if not word:
            continue
        if cur and len(cur) + 1 + len(word) <= width:
            cur += ' ' + word
        elif cur:
            out.append(cur)
            cur = word
        else:
            cur = word
    if cur:
        out.append(cur)
    return out or ['']


def long_line(text, t, cfg, width=WIDTH):
    """A line that may be longer than the screen: it scrolls, or, with Long
    Text set to Page by Page, shows a line's worth at a time and moves on.
    Text that fits stays still either way."""
    text = text or ''
    step = cfg.get('scroll_step') or DEFAULTS['scroll_step']
    if len(text) <= width:
        return center(text, width)
    if cfg.get('long_text') == 'pages':
        parts = text_pages(text, width)
        return center(parts[int(t / (step * PAGE_HOLD)) % len(parts)], width)
    return marquee(text, t, step, width)


def long_seconds(text, cfg, width=WIDTH):
    """How long `text` takes to go by once on line 2."""
    step = cfg.get('scroll_step') or DEFAULTS['scroll_step']
    if len(text or '') <= width:
        return 0
    if cfg.get('long_text') == 'pages':
        return len(text_pages(text, width)) * step * PAGE_HOLD
    return (len(text) + 4) * step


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
    day = '%s %d' % (day_name(now), now.day)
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
    day = '%s %d' % (day_name(now), now.day)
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


def weather_screens(w, pic='', cfg=None):
    """The two-line weather screens, in turn, by the person's readings, order,
    units and style (readings.py). `pic` is the sky's picture, put before the
    temperature when a form of the line has room for it."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    if w is not None and w.get('status') == 'loading':
        return [(say('w.weather'), say('w.loading2'))]
    if w is None or w.get('station') is None:
        return [(say('w.weather'), say('w.offline2'))]
    if w.get('status') == 'down':
        return [(say('w.station'), say('w.notrep'))]
    s = w['station']
    out = readings.screens(s, w, cfg, pic)
    if cfg['station_warnings']:
        if w.get('status') == 'stale':
            age = s.get('age_seconds')
            out.append((say('w.are'), say('w.minold', n=_num(age / 60)) if age else say('w.old2')))
        if s.get('battery_low'):
            out.append((say('w.battery'), say('w.low')))
    out = [(a, b) for a, b in out if a or b]
    return out or [(say('w.none'), '')]


def _deg(n):
    return '%d°' % n


def _day(outlook, d):
    for day in (outlook or {}).get('days') or []:
        if day.get('date') == d.isoformat():
            return day
    return None


def forecast_screens(outlook, now, pictures=True, days=2, rain_min=0):
    """Today (until 3 PM, when its high is mostly past) and the days after it,
    `days` in all counting today: each "☀ Today 61°/43°" over "Rain chance
    40%". The rain line shows from `rain_min` percent up. A day missing either
    temperature is left out rather than shown half empty."""
    out = []
    today = now.date()
    for i in range(days):
        d = today + timedelta(days=i)
        if d == today and now.hour >= 15:
            continue
        name = say('today') if d == today else day_name(d)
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
        bottom = say('f.rain', n=_num(rain)) if rain is not None and rain >= (rain_min or 0) else None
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
        return (say('f.sunrise', time=clock_time(rise, fmt)), say('f.sunset', time=clock_time(sets, fmt)))
    return None


def lights_late(lights, now, cfg):
    """True from `lights_late` until 5 AM while any light is on."""
    at = cfg.get('lights_late')
    if not at or not lights or not lights.get('on'):
        return False
    return in_night(now, at, '5:00')


def lights_screens(lights, now, cfg):
    """"Lights: 3 on" over what the schedule does next, then the names of the
    lights on, then a "still on" warning late at night, by the Lights tab."""
    if not lights:
        return []
    fmt = cfg.get('time_format', '12h_seconds')
    n = lights.get('on') or 0
    away = lights.get('away') and cfg.get('lights_away', True)
    if n == 0 and not away and cfg.get('lights_hide_off'):
        return []
    top = say('l.away') if away else (say('l.alloff') if n == 0 else say('l.on', n=n))
    nxt = lights.get('next') or {}
    at = when(nxt.get('at'), now)
    show_next = cfg.get('lights_next', 'always')
    if show_next == 'off' or (show_next == 'evening' and not 16 <= now.hour <= 23):
        at = None
    what = (nxt.get('what') or '').removeprefix('Run ')   # "Run Christmas Lights": the scene's name says it
    bottom = ('%s %s' % (clock_time(at, fmt), what)).strip() if at else None
    out = [(top, bottom)]
    names = [x for x in lights.get('names') or [] if x][:cfg.get('lights_names') or 0]
    if n and names:
        out.append((say('l.lightson'), ', '.join(names)))
    if lights_late(lights, now, cfg):
        out.append((say('l.one' if n == 1 else 'l.many', n=n), say('l.still')))
    return out


def lights_screen(lights, now, fmt='12h_seconds'):
    sc = lights_screens(lights, now, {'time_format': fmt})
    return sc[0] if sc else None


def moon_screen(now):
    name, lit = readings.moon(now.timestamp())
    return (name, say('moon.lit', n=lit))


def extra_screens(now, cfg, outlook, lights, kinds=False):
    """The forecast, sun, moon and lights screens; with `kinds`, each with
    which it is ('forecast' or 'lights'), for its backlight color."""
    pictures = cfg['show_icons'] and cfg['layout'] != 'big'
    days = cfg.get('forecast_days')
    if days is None:
        days = 2 if cfg['show_forecast'] else 0
    out = []
    if cfg.get('clock_message'):                                     # set by the clock (reminders.Board)
        out.append(((say('msg.top'), cfg['clock_message']), 'forecast'))
    out += [(tuple(sc), 'forecast') for sc in cfg.get('reminder_screens') or []]   # set by the clock
    if days:
        out += [(sc, 'forecast') for sc in
                forecast_screens(outlook, now, pictures, days, cfg.get('rain_chance_min') or 0)]
    if cfg['show_sun']:
        sc = sun_screen(outlook, now, cfg['time_format'])
        if sc:
            out.append((sc, 'forecast'))
    if cfg.get('show_moon'):
        out.append((moon_screen(now), 'forecast'))
    if cfg['show_lights']:
        out += [(sc, 'lights') for sc in lights_screens(lights, now, cfg)]
    if cfg.get('clock_board_warn', True) and cfg.get('clock_board_note'):
        out.append((tuple(cfg['clock_board_note']), 'forecast'))     # set by the clock (rtc.board_status)
    return out if kinds else [sc for sc, _ in out]


def alert_seconds(text, cfg):
    """How long an alert's screen stays up: until it has gone by once, twice,
    or at least the seconds picked, and never cut off partway: a text that
    takes longer than the seconds picked stays until it has finished."""
    once = max(long_seconds(text, cfg), cfg.get('weather_seconds') or 4)
    hold = cfg.get('alert_hold') or 'once'
    if hold == 'twice':
        return 2 * once if long_seconds(text, cfg) else once
    if isinstance(hold, (int, float)):
        whole = long_seconds(text, cfg)
        if not whole:
            return max(once, hold)
        return max(once, math.ceil(hold / whole) * whole)       # a whole number of times through
    return once


def _long_enough(screen, seconds, cfg):
    """A screen with a long line stays up until it has gone by once."""
    return max([seconds] + [long_seconds(x, cfg) for x in screen])


class Rotation:
    """Which screen is up, kept from frame to frame. Worked out from the time
    alone (time modulo the whole round), a screen that changes length moves
    every screen after it: live wind lengthening a reading cut an alert off
    partway. This holds the screen up for its full time, then moves on."""

    def __init__(self):
        self.idx, self.since, self.n = 0, None, 0

    def place(self, lengths, t):
        """(index of the screen up, seconds it has been up)."""
        n = len(lengths)
        if self.since is None or t < self.since:       # first frame, or the clock went back
            self.idx, self.since = 0, t
        if n != self.n:                                # a screen came or went (an alert, say)
            self.n = n
            if self.idx >= n:
                self.idx, self.since = 0, t
        if t - self.since > sum(lengths):              # asleep or stalled: start the round again
            self.idx, self.since = 0, t
        while t - self.since >= lengths[self.idx]:
            self.since += lengths[self.idx]
            self.idx = (self.idx + 1) % n
        return self.idx, t - self.since

    def skip(self, t):
        """Next Screen, from a button: the next screen, from its start."""
        self.idx = (self.idx + 1) % self.n if self.n else 0
        self.since = t


def time_date_frame(now, w, cfg, t, tier, outlook=None, lights=None, rotation=None):
    return _time_date(now, w, cfg, t, tier, outlook, lights, rotation)[:2]


def _time_date(now, w, cfg, t, tier, outlook=None, lights=None, rotation=None):
    """(line1, line2, kind): kind is which sort of screen is up ('clock',
    'weather', 'forecast' or 'lights'), for its backlight color."""
    clock = center(time_text(now, cfg['time_format']))
    alert = alert_text(w, now, cfg['time_format']) if tier not in ('unknown', 'none') else None
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        return clock, long_line(alert, t, cfg), 'clock'   # the time stays up

    pic = icons.char((outlook or {}).get('sky')) if cfg['show_icons'] else ''
    weather = [(sc, 'weather') for sc in weather_screens(w, pic if w and w.get('status') == 'live' else '', cfg)]
    screens = [(None, 'clock')] + weather + extra_screens(now, cfg, outlook, lights, kinds=True)
    if tier == 'unknown' and w is not None:
        screens.insert(1, ((say('w.cant'), say('w.foralerts')), 'weather'))
    shown = (say('w.alert'), alert)
    if alert:
        screens.insert(1, (shown, 'weather'))
    lengths = [cfg['time_seconds'] if s is None
               else alert_seconds(alert, cfg) if s is shown
               else _long_enough(s, cfg['weather_seconds'], cfg)
               for s, _ in screens]
    if rotation is not None:
        i, at = rotation.place(lengths, t)
        sc, kind = screens[i]
    else:
        at = t % sum(lengths)
        for (sc, kind), n in zip(screens, lengths):
            if at < n:
                break
            at -= n
    if sc is None:
        return clock, center(date_text(now, cfg['date_format'])), kind
    top, bottom = sc
    if top is None:                      # with_time: the time stays on line 1
        return clock, long_line(bottom, at, cfg), kind
    return long_line(top, at, cfg), long_line(bottom, at, cfg), kind


def pick_light(now, tier, kind, cfg, lights=None):
    """The backlight for this moment: an alert's color and effect, always at
    full brightness when it is a watch or louder; otherwise the color for
    this kind of screen at the Brightness setting, or the night level."""
    night = in_night(now, cfg['night_off'], cfg['night_on'])
    night_level = (cfg.get('night_level') or 0) / 100
    if tier in lit.ALERT_TIERS:
        name = lit.alert_color(tier, cfg)
        if tier in lit.LOUD:
            return _alert(lit.make(name, cfg, 1.0, lit.effect_for(tier, cfg)), tier)
        # An advisory is no emergency: it keeps the Brightness and the night setting.
        level = min(lit.brightness(cfg), night_level) if night else lit.brightness(cfg)
        return _alert(lit.make(name, cfg, level, lit.effect_for(tier, cfg) if level else 'steady'), tier)
    # Lights left on late win over the night setting: the point is to be seen.
    if tier == 'none' and cfg['show_lights'] and lights_late(lights, now, cfg):
        return lit.make(cfg['lights_late_color'], cfg, lit.brightness(cfg))
    name = lit.alert_color('unknown', cfg) if tier == 'unknown' else lit.calm_name(kind, cfg)
    level = lit.brightness(cfg)
    if night:
        level = min(level, night_level)
    return _alert(lit.make(name, cfg, level), tier) if tier == 'unknown' else lit.make(name, cfg, level)


def _alert(light, tier):
    light.tier = tier
    return light




def setup_frame(address, t, calm='white'):
    """A new box with no town and no feed: where to go to set one. The
    address is the box's own (or 'No network' when it has none)."""
    top, bottom = ((say('setup.top'), say('setup.bottom')), (say('setup.open'), None))[int(t // 4) % 2]
    return center(top), center(bottom or address), ('white' if calm == 'off' else calm)




def unset_frame(w, cfg, t, tier):
    """Until the time is known since boot, no screen shows a time: the time
    screen says it is being set, a warning scrolls under that, and the weather
    screens still take turns, because an alert matters more than the hour."""
    alert = alert_text(w) if tier not in ('unknown', 'none') else None
    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        return center(say('unset.top')), long_line(alert, t, cfg)
    # No time to keep on line 1 yet, so the readings show in pairs.
    style = 'pairs' if cfg.get('weather_style') == 'with_time' else cfg.get('weather_style')
    screens = [(say('unset.top'), say('unset.bottom'))] + weather_screens(w, '', dict(cfg, weather_style=style))
    if alert:
        first = (w.get('alerts') or [{}])[0]
        screens.insert(1, (say('w.alert'), first.get('event') or alert))
    lengths = [cfg['time_seconds']] + [cfg['weather_seconds']] * (len(screens) - 1)
    at = t % sum(lengths)
    for sc, n in zip(screens, lengths):
        if at < n:
            break
        at -= n
    top, bottom = sc
    return center(top), long_line(bottom, at, cfg)


def frame(now, w, settings=None, t=None, time_known=True, outlook=None, lights=None, rotation=None):
    """(line1, line2, color) for this moment.

    With `time_known` False the box booted after a power cut and has not had
    the time from the internet yet, so `now` is a guess and is never shown.

    `now` is the local time shown on the clock; `t` is seconds since any fixed
    point (the caller passes time.monotonic()), and decides which face and
    reading are up and where the scroll is."""
    if t is None:
        t = now.timestamp()
    cfg, w, tier = prepare(w, settings)
    loud = tier in lit.LOUD
    if not time_known:
        # Something is not right: never the calm color.
        color = (_alert(lit.make(lit.alert_color(tier, cfg), cfg, 1.0, lit.effect_for(tier, cfg)), tier) if loud
                 else _alert(lit.make(lit.alert_color('unknown', cfg), cfg), 'unknown'))
        return unset_frame(w, cfg, t, tier) + (color,)
    return _known(now, w, cfg, t, tier, outlook, lights, rotation)


def prepare(w, settings):
    """(cfg, w, tier): the settings over the defaults, and the weather with
    the person's own alerts added and alerts taken out when turned off."""
    cfg = dict(DEFAULTS, **(settings or {}))
    if not cfg['show_alerts'] and w is not None:
        # Alerts turned off: no alert screens, no alert colors, and no
        # "can't check" either, since nothing is being checked.
        w = dict(w, alerts=[], alerts_status='not_offered', highest_tier='none')
    if w is not None and w.get('local_alerts'):
        # The person's own alerts (alarms.py) show as advisories beside the
        # weather service's. A clock that cannot check the weather service
        # stays magenta: its own alerts never stand in for that check.
        local = list(w['local_alerts'])
        top = max([w.get('highest_tier') or 'none', 'advisory'], key=lambda x: TIER_RANK.get(x, 0))
        w = dict(w, alerts=list(w.get('alerts') or []) + local, highest_tier=top,
                 alerts_status='ok' if w.get('alerts_status') == 'not_offered' else w.get('alerts_status'))
    return cfg, w, tier_of(w)


def _known(now, w, cfg, t, tier, outlook, lights, rotation):
    if cfg['layout'] == 'time_date':
        line1, line2, kind = _time_date(now, w, cfg, t, tier, outlook, lights, rotation)
        return line1, line2, pick_light(now, tier, kind, cfg, lights)
    color = pick_light(now, tier, 'clock', cfg, lights)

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
    pages = reading_pages(w, cfg)
    if tier == 'unknown' and w is not None and w.get('station') is not None:
        pages = pages + [say('w.noalert')]
    alert = alert_text(w, now, cfg['time_format']) if tier not in ('unknown', 'none') else None
    for top, bottom in extra_screens(now, dict(cfg, show_icons=False), outlook, lights):
        pages += [p for p in (top, bottom) if p and len(p) <= WIDTH]

    if alert and TIER_RANK[tier] >= TIER_RANK['warning']:
        return line1, long_line(alert, t, cfg), color          # it owns line 2
    if alert:
        # Turn about with the readings: the alert for as long as Each Alert
        # Screen says (never less than once through), then one reading.
        hold, page = alert_seconds(alert, cfg), cfg['page_seconds']
        at = t % (hold + page)
        if at < hold:
            return line1, long_line(alert, at, cfg), color
        return line1, fit(pages[int(t // (hold + page)) % len(pages)]), color
    return line1, fit(pages[int(t // cfg['page_seconds']) % len(pages)]), color
