"""The recorded voice: every piece the talking clock says, recorded once from
ElevenLabs (tools/record_voice.py, on a computer with an ElevenLabs account)
and shipped with the clock in weatherclock/voices/<voice>/, so the clock
talks in a natural voice with no internet, no key and nothing to pay.

A sentence is built from pieces (`Part`): "It's 7" + "oh five PM" + "38
degrees" + "feels like" + "28 degrees" + "and cloudy." Each piece was
recorded with the words around it (ElevenLabs' previous_text and next_text),
so it carries the rise and fall it has in the middle of a sentence and the
pieces run on rather than sounding read from a list. Each also carries its
words, so the built-in voice can say the whole sentence when there is no
recording (the voice is set to Built-In, or a piece is missing, such as an
alert name not in EVENTS).
"""

import re
from collections import namedtuple

Part = namedtuple('Part', 'key text gap')      # gap: milliseconds of quiet after it

ONES = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
        'seventeen eighteen nineteen').split()
TENS = ('', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety')


def number(n):
    """0 to 199 in words."""
    if n < 0:
        return 'minus ' + number(-n)
    if n >= 100:
        return 'one hundred' + (' ' + number(n - 100) if n > 100 else '')
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + ('-' + ONES[n % 10] if n % 10 else '')


def degrees(n):
    return '%s degree%s' % (number(n), '' if abs(n) == 1 else 's')


def chance(p):
    return 'with %s %s percent chance of rain.' % ('an' if p in (80, 8, 11, 18) else 'a', number(p))


def minute_words(m):
    return 'oh ' + ONES[m] if m < 10 else number(m)


DEGREES = range(-30, 121)
RAIN = range(10, 101, 10)
DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
SKY = {'clear': 'and clear.', 'night': 'and clear.', 'partly': 'and partly cloudy.', 'cloud': 'and cloudy.',
       'rain': 'with rain.', 'snow': 'with snow.', 'storm': 'with thunderstorms.', 'fog': 'and foggy.'}

# The National Weather Service's alerts, and the clock's own test alerts.
EVENTS = """Tornado Warning, Tornado Watch, Tornado Emergency, Severe Thunderstorm Warning, Severe Thunderstorm Watch,
Flash Flood Warning, Flash Flood Watch, Flash Flood Emergency, Flood Warning, Flood Watch, Flood Advisory,
Flood Statement, Winter Storm Warning, Winter Storm Watch, Winter Weather Advisory, Ice Storm Warning,
Blizzard Warning, Wind Chill Warning, Wind Chill Watch, Wind Chill Advisory, Cold Weather Advisory,
Extreme Cold Warning, Extreme Cold Watch, Freeze Warning, Freeze Watch, Hard Freeze Warning, Hard Freeze Watch,
Frost Advisory, Freezing Rain Advisory, Freezing Fog Advisory, Heat Advisory, Excessive Heat Warning,
Excessive Heat Watch, Extreme Heat Warning, Extreme Heat Watch, High Wind Warning, High Wind Watch, Wind Advisory,
Lake Wind Advisory, Extreme Wind Warning, Dense Fog Advisory, Dense Smoke Advisory, Air Quality Alert,
Red Flag Warning, Fire Weather Watch, Fire Warning, Special Weather Statement, Severe Weather Statement,
Hazardous Weather Outlook, Hydrologic Outlook, Short Term Forecast, Lake Effect Snow Warning,
Lake Effect Snow Watch, Snow Squall Warning, Dust Storm Warning, Blowing Dust Advisory, Hurricane Warning,
Hurricane Watch, Tropical Storm Warning, Tropical Storm Watch, Storm Surge Warning, Storm Surge Watch,
Coastal Flood Warning, Coastal Flood Watch, Coastal Flood Advisory, Lakeshore Flood Warning, High Surf Warning,
High Surf Advisory, Rip Current Statement, Beach Hazards Statement, Small Craft Advisory, Gale Warning,
Storm Warning, Marine Weather Statement, Tsunami Warning, Tsunami Watch, Tsunami Advisory, Earthquake Warning,
Avalanche Warning, Volcano Warning, Ashfall Advisory, Civil Emergency Message, Child Abduction Emergency,
Local Area Emergency, Shelter In Place Warning, Evacuation Immediate, Hazardous Materials Warning,
Law Enforcement Warning, Extreme Fire Danger, Low Water Advisory""".replace('\n', ' ')
EVENTS = [x.strip() for x in EVENTS.split(',') if x.strip()]


# The clock's own alerts (alarms.py), and the gusts a High Wind alert can say.
LOCAL = {'cold': 'Cold,', 'freezing': 'Freezing,', 'heat': 'Heat, feels like', 'wind': 'High wind, gusts',
         'rain': 'Rain started.', 'pressure': 'Pressure falling fast.'}
MPH = range(10, 101)


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')


def clips():
    """Every piece to record: {key: words}. A piece that leads on into the
    next ends in a comma, so it is said with the rise of a sentence that
    goes on; one that ends a sentence ends in a full stop. Nothing is said
    around it: told the words before or after, ElevenLabs cut the pieces'
    edges ("It's sev-" for "It's seven", measured 25 Dec 2026)."""
    out = {}
    for h in range(1, 13):
        out['its_%d' % h] = "It's %s," % number(h)
        out['h_%d' % h] = '%s,' % number(h)
    for mark in ('am', 'pm'):
        up = mark.upper()
        out['oclock_' + mark] = "o'clock %s." % up
        for m in range(1, 60):
            out['m%02d_%s' % (m, mark)] = '%s %s.' % (minute_words(m), up)
    out['noon'] = "It's noon."
    out['midnight'] = "It's midnight."
    out['until'] = 'until,'
    for d in DAYS:
        out['day_' + d[:3].lower()] = d + ','
    for n in DEGREES:
        out['deg_%d' % n] = degrees(n) + ','
        out['degs_%d' % n] = degrees(n) + '.'
    out['feels'] = 'feels like,'
    for name, words in SKY.items():
        if name != 'night':
            out['sky_' + name] = words
    out['high'] = 'High today,'
    for p in RAIN:
        out['rain_%d' % p] = chance(p)
    out['in_effect'] = 'is in effect.'
    out['test'] = 'Test.'
    for kind, words in LOCAL.items():
        out['a_' + kind] = words
    for n in MPH:
        out['mph_%d' % n] = '%s miles per hour.' % number(n)
    for e in EVENTS:
        out['ev_' + slug(e)] = e + ','
        out['evs_' + slug(e)] = e + '.'
    return out


# --- building sentences ---------------------------------------------------------

SHORT, COMMA, STOP = 0, 70, 250          # quiet after a piece, on top of the 20 + 60 ms each keeps


def time_parts(now):
    """'It's 7' + 'oh five PM.', or 'It's noon.'"""
    h, m = now.hour, now.minute
    if m == 0 and h == 12:
        return [Part('noon', "It's noon.", STOP)]
    if m == 0 and h == 0:
        return [Part('midnight', "It's midnight.", STOP)]
    hour, mark = h % 12 or 12, 'am' if h < 12 else 'pm'
    first = Part('its_%d' % hour, "It's %s" % number(hour), SHORT)
    if m == 0:
        return [first, Part('oclock_' + mark, "o'clock %s." % mark.upper(), STOP)]
    return [first, Part('m%02d_%s' % (m, mark), '%s %s.' % (minute_words(m), mark.upper()), STOP)]


def _deg(f, last=False):
    """A temperature: 'degs_' when it ends the sentence (a full stop), else
    'deg_' (a comma)."""
    n = int(round(f))
    key = ('degs_%d' if last else 'deg_%d') % n
    return Part(key if n in DEGREES else None, degrees(n) + ('.' if last else ''), STOP if last else SHORT)


def _temp(f, cfg):
    return (f - 32) * 5 / 9 if cfg.get('temp_unit') == 'c' else f


def event_part(event, gap=SHORT, last=False):
    key = ('evs_' if last else 'ev_') + slug(event or '')
    return Part(key if event in EVENTS else None, event + ('.' if last else ''), gap)


def clock_parts(now, w, cfg, outlook=None):
    """Say the Time: the time, the temperature and how it feels, the sky,
    today's high and rain chance, and any warning in force."""
    parts = time_parts(now)
    s = (w or {}).get('station') or {}
    if (w or {}).get('status') == 'live' and s.get('temperature_f') is not None:
        sky = (outlook or {}).get('sky')
        sky = 'clear' if sky == 'night' else sky
        t = _temp(s['temperature_f'], cfg)
        f = _temp(s['feels_like_f'], cfg) if s.get('feels_like_f') is not None else None
        feels = f is not None and int(round(f)) != int(round(t))
        has_sky = sky in SKY
        line = [_deg(t, last=not feels and not has_sky)]
        if feels:
            line[-1] = line[-1]._replace(gap=COMMA)
            line += [Part('feels', 'feels like', SHORT), _deg(f, last=not has_sky)]
        if has_sky:
            line[-1] = line[-1]._replace(gap=COMMA if feels else SHORT)
            line.append(Part('sky_' + sky, SKY[sky], STOP))
        parts += line
    for day in (outlook or {}).get('days') or []:
        if day.get('date') == now.date().isoformat() and day.get('high_f') is not None and now.hour < 15:
            rain = day.get('rain_pct')
            pct = int(round((rain or 0) / 10.0)) * 10
            parts.append(Part('high', 'High today', SHORT))
            if pct in RAIN:
                parts += [_deg(_temp(day['high_f'], cfg))._replace(gap=COMMA),
                          Part('rain_%d' % pct, chance(pct), STOP)]
            else:
                parts.append(_deg(_temp(day['high_f'], cfg), last=True))
            break
    for a in (w or {}).get('alerts') or []:
        if a.get('tier') in ('warning', 'emergency') and a.get('event'):
            if a.get('test') and a.get('name'):
                parts.append(Part('test', 'Test.', COMMA))
            parts += [event_part(a.get('name') if a.get('test') and a.get('name') else a['event']),
                      Part('in_effect', 'is in effect.', STOP)]
            break
    return parts


def alert_parts(event, end=None, now=None):
    """A new alert read out: 'Tornado Warning, until 4 45 PM.'"""
    if end is None:
        return [event_part(event, STOP, last=True)]
    parts = [event_part(event, COMMA), Part('until', 'until', SHORT)]
    if now is not None and end.date() != now.date():
        d = DAYS[end.weekday()]
        parts.append(Part('day_' + d[:3].lower(), d, SHORT))
    hour, mark, m = end.hour % 12 or 12, 'am' if end.hour < 12 else 'pm', end.minute
    parts.append(Part('h_%d' % hour, number(hour), SHORT))
    if m == 0:
        parts.append(Part('oclock_' + mark, "o'clock %s." % mark.upper(), STOP))
    else:
        parts.append(Part('m%02d_%s' % (m, mark), '%s %s.' % (minute_words(m), mark.upper()), STOP))
    return parts


def local_parts(alert, cfg):
    """One of the clock's own alerts: 'Cold,' + '28 degrees.', 'High wind,
    gusts' + '45 miles per hour.', or None when it is not one."""
    kind, value = alert.get('kind'), alert.get('value')
    if kind not in LOCAL:
        return None
    first = Part('a_' + kind, LOCAL[kind].rstrip(','), STOP if LOCAL[kind].endswith('.') else SHORT)
    if kind in ('rain', 'pressure'):
        return [first]
    if value is None:
        return None
    if kind == 'wind':
        n = int(round(value))
        if (cfg or {}).get('wind_unit', 'mph') not in (None, 'mph') or n not in MPH:
            return None
        return [first, Part('mph_%d' % n, '%s miles per hour.' % number(n), STOP)]
    return [first, _deg(_temp(value, cfg or {}), last=True)]


def spoken_alert(alert, end=None, now=None, cfg=None):
    """What a new alert says: the clock's own alerts and the test alerts in
    their recorded words ('Test.' before a test's real name), the weather
    service's by alert_parts."""
    own = local_parts(alert, cfg)
    if own:
        return own
    if alert.get('test') and alert.get('name'):
        return [Part('test', 'Test.', COMMA)] + alert_parts(alert['name'], end, now)
    return alert_parts(alert.get('event') or '', end, now)


def hour_parts(now):
    return time_parts(now.replace(minute=0))


def words(parts):
    """The sentence as text, for the built-in voice and the log."""
    return ' '.join(p.text for p in parts)
