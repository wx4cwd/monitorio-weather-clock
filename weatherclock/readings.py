"""The weather readings as screen text, in the person's order and units.

Every source answers in °F, mph, inHg and inches (sources.py); this is the
one place they are turned into what the person picked. Each reading gives one
or two LINES, and each line knows three ways to be shown:

  paired  as one line of a two-line screen ("Wind NE 2 g7")
  label   its name, for a screen of its own ("Wind")
  value   what goes under that name ("NE 2 mph, gusts 7")

Three styles, `weather_style`:
  pairs      two lines a screen. A reading with two lines (humidity and dew
             point, high and low) has a screen to itself; one-line readings
             share, in order, and a lone one at the end gets its name on top.
             The default order and units give exactly the screens the clock
             showed before this module existed, which the tests hold.
  single     one line a screen, its name on top
  with_time  the time stays on line 1 and the lines take turns below it

A reading the source did not send is left out, never shown as 0.
"""

import json
import math
import os
from datetime import datetime, timezone

WIDTH = 16

READINGS = ('temp', 'wind', 'hilo', 'humidity', 'rain', 'pressure', 'solar', 'indoor')
DEFAULT_ORDER = ['temp', 'wind', 'humidity', 'rain', 'pressure']
STYLES = ('pairs', 'single', 'with_time')


def _n(v, d=0):
    """Rounded half up (the station's website rounds 90.5 to 91), as text."""
    if v is None:
        return None
    if d == 0:
        return '%d' % math.floor(v + 0.5)
    q = 10 ** d
    return ('%.' + str(d) + 'f') % (math.floor(v * q + 0.5) / q)


def temp(f, cfg):
    if f is None:
        return None
    v = (f - 32) * 5 / 9 if cfg.get('temp_unit') == 'c' else f
    return _n(v, cfg.get('temp_decimals') or 0)


def temp_unit(cfg):
    return '°C' if cfg.get('temp_unit') == 'c' else '°F'


WIND = {'mph': (1, 'mph'), 'kmh': (1.609344, 'km/h'), 'knots': (0.868976, 'kn'), 'ms': (0.44704, 'm/s')}


def wind(mph, cfg):
    k, _ = WIND.get(cfg.get('wind_unit') or 'mph', WIND['mph'])
    return None if mph is None else _n(mph * k)


def rain(inches, cfg):
    if inches is None:
        return None
    return _n(inches * 25.4, 1) + ' mm' if cfg.get('rain_unit') == 'mm' else _n(inches, 2) + '"'


def pressure(inhg, cfg):
    if inhg is None:
        return None
    return _n(inhg * 33.86389) + ' hPa' if cfg.get('pressure_unit') == 'hpa' else _n(inhg, 2) + ' in'


class Line:
    def __init__(self, paired, label=None, value=None, alone=None):
        self.paired, self.label, self.value = paired, label, value if value is not None else paired
        # How it shows when it ends up with no partner in the pairs style:
        # under its name, except the temperature, which keeps its picture.
        self.alone = alone or (self.label, self.value)


def _fit(*forms):
    """The first form that fits a line, else the last."""
    forms = [f for f in forms if f]
    return next((f for f in forms if len(f) <= WIDTH), forms[-1] if forms else None)


def lines_for(key, s, w, cfg, pic=''):
    """[Line] for one reading, [] when the source did not send it."""
    u = temp_unit(cfg)
    if key == 'temp':
        t, feels = temp(s.get('temperature_f'), cfg), temp(s.get('feels_like_f'), cfg)
        if t is None:
            return []
        if feels is not None and feels != t:
            texts = ['%s%s  feels %s%s' % (t, u, feels, u), '%s%s feels %s%s' % (t, u, feels, u),
                     '%s%s feels %s°' % (t, u, feels)]
            value = '%s%s feels %s°' % (t, u, feels)
        else:
            texts, value = ['%s%s' % (t, u)], '%s%s' % (t, u)
        if pic:
            texts = [pic + ' ' + x for x in texts] + texts
        line = _fit(*texts)
        return [Line(line, 'Temperature', value, alone=(line, None))]
    if key == 'wind':
        mph, gust = s.get('wind_mph'), s.get('wind_gust_mph')
        if mph is None:
            return []
        if mph < 1:                    # the website's rule: under 1 mph is calm
            return [Line('Wind calm', 'Wind', 'Calm')]
        unit = WIND.get(cfg.get('wind_unit') or 'mph', WIND['mph'])[1]
        frm = s.get('wind_from') or ''
        sp, g = wind(mph, cfg), wind(gust, cfg)
        gusty = gust is not None and g is not None and int(g) > int(sp)
        tail = ' g%s' % g if gusty else ' ' + unit
        paired = ' '.join(('Wind %s %s' % (frm, sp)).split()) + tail
        value = ' '.join(('%s %s %s' % (frm, sp, unit)).split()) + (' g%s' % g if gusty else '')
        return [Line(paired, 'Wind', value)]
    if key == 'humidity':
        out = []
        if s.get('humidity_pct') is not None:
            h = _n(s['humidity_pct'])
            out.append(Line('Humidity %s%%' % h, 'Humidity', '%s%%' % h))
        d = temp(s.get('dew_point_f'), cfg)
        if d is not None:
            out.append(Line('Dew point %s%s' % (d, u), 'Dew point', '%s%s' % (d, u)))
        return out
    if key == 'rain':
        today, rate = rain(s.get('rain_today_in'), cfg), s.get('rain_rate_in_hr')
        out = []
        if today is not None:
            out.append(Line('Rain today ' + today, 'Rain today', today))
        if rate:
            r = rain(rate, cfg)
            out.append(Line(_fit('Now %s/hr' % r.replace('"', ' in'), 'Now ' + r), 'Rain rate', r + '/hr'))
        return out
    if key == 'pressure':
        p = pressure(s.get('pressure_in_hg'), cfg)
        if p is None:
            return []
        text = ('%s %s' % (p, s.get('pressure_trend') or '')).strip()
        return [Line(text, 'Pressure', text)]
    if key == 'hilo':
        day = (w or {}).get('today') or {}
        out = []
        for k, name in (('high', 'High'), ('low', 'Low')):
            v = temp(day.get(k + '_f'), cfg)
            if v is None:
                continue
            at = day.get(k + '_at') or ''
            out.append(Line(_fit('%s %s° %s' % (name, v, at), '%s %s%s' % (name, v, u)),
                            'Today\'s ' + name.lower(), _fit('%s%s at %s' % (v, u, at), '%s%s' % (v, u))))
        return out
    if key == 'solar':
        out = []
        if s.get('solar_wm2') is not None:
            out.append(Line('Solar %s W/m2' % _n(s['solar_wm2']), 'Solar', '%s W/m2' % _n(s['solar_wm2'])))
        if s.get('uv_index') is not None:
            out.append(Line('UV index %s' % _n(s['uv_index'], 1), 'UV index', _n(s['uv_index'], 1)))
        return out
    if key == 'indoor':
        out = []
        t = temp(s.get('indoor_f'), cfg)
        if t is not None:
            out.append(Line('Indoor %s%s' % (t, u), 'Indoor', '%s%s' % (t, u)))
        if s.get('indoor_humidity_pct') is not None:
            h = _n(s['indoor_humidity_pct'])
            out.append(Line('Indoor hum %s%%' % h, 'Indoor humidity', '%s%%' % h))
        return out
    return []


def order(cfg):
    o = cfg.get('readings')
    return [k for k in o if k in READINGS] if isinstance(o, list) else list(DEFAULT_ORDER)


def screens(s, w, cfg, pic=''):
    """[(top, bottom)] for the station readings `s`, by `weather_style`.
    with_time screens have None on top: the caller puts the time there."""
    groups = [lines_for(k, s, w, cfg, pic) for k in order(cfg)]
    groups = [g for g in groups if g]
    style = cfg.get('weather_style') or 'pairs'
    if style == 'single':
        return [(ln.label, ln.value) for g in groups for ln in g]
    if style == 'with_time':
        return [(None, ln.paired if len(ln.paired) <= WIDTH else ln.value) for g in groups for ln in g]
    out, waiting = [], None
    for g in groups:
        if len(g) == 2:
            if waiting:
                out.append(waiting.alone)
                waiting = None
            out.append((g[0].paired, g[1].paired))
        elif waiting:
            out.append((waiting.paired, g[0].paired))
            waiting = None
        else:
            waiting = g[0]
    if waiting:
        out.append(waiting.alone)
    return out


# --- Today's high and low ------------------------------------------------------
#
# No source sends these with its current readings (a Davis WLL keeps no daily
# high), so the clock keeps them itself, from every reading it is given, and
# writes them to its state folder so a restart the same day keeps them. A day
# the clock was off for part of only covers the part it saw.

class DayRange:
    def __init__(self, path=None):
        self.path = path
        self.day, self.high, self.low = None, None, None
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    d = json.load(f)
                self.day, self.high, self.low = d.get('day'), d.get('high'), d.get('low')
            except (OSError, ValueError):
                pass
        self._dirty_at = None

    def see(self, temp_f, now, clock_text):
        """`now` is the local time, `clock_text` how the clock writes it."""
        if temp_f is None:
            return
        day = now.date().isoformat()
        if day != self.day:
            self.day, self.high, self.low = day, None, None
        changed = False
        if self.high is None or temp_f > self.high[0]:
            self.high, changed = [temp_f, clock_text], True
        if self.low is None or temp_f < self.low[0]:
            self.low, changed = [temp_f, clock_text], True
        if changed:
            self.save()

    def save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'day': self.day, 'high': self.high, 'low': self.low}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass                       # a full or read-only disk never stops the clock

    def today(self, now):
        if self.day != now.date().isoformat() or not self.high:
            return None
        return {'high_f': self.high[0], 'high_at': self.high[1],
                'low_f': self.low[0], 'low_at': self.low[1]}


# --- The moon ------------------------------------------------------------------
#
# Worked out here, needing nothing from the internet: days since a known new
# moon (6 Jan 2000, 18:14 UTC) over the mean month. Good to within about a
# day, which is all eight names need.

SYNODIC = 29.530588853
NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc).timestamp()

NAMES = ('New moon', 'Waxing crescent', 'First quarter', 'Waxing gibbous',
         'Full moon', 'Waning gibbous', 'Last quarter', 'Waning crescent')


def moon(ts):
    """(name, percent lit) at a Unix time."""
    age = ((ts - NEW_MOON) / 86400.0) % SYNODIC
    lit = (1 - math.cos(2 * math.pi * age / SYNODIC)) / 2
    return NAMES[int(age / SYNODIC * 8 + 0.5) % 8], int(math.floor(lit * 100 + 0.5))
