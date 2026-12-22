"""Where the weather comes from. Every source answers in the one shape the
screens read, Dickson Weather's /api/v1/conditions:

  {ok, status: live|stale|down, station: {...readings in °F, mph, inHg},
   alerts: [{event, tier}], alerts_status, highest_tier, display: {banner}}

Five sources, picked on the settings page (or by the install file):

  feed        a URL that already answers in that shape (Dickson Weather)
  nws         the National Weather Service: the nearest station's reading
              and the alerts for the exact point. US only. Free, no key.
  open_meteo  Open-Meteo: modelled current weather anywhere, free, no key,
              but NO alerts, so alerts_status is 'not_offered' (the screens
              treat that as none, and the settings page says so).
  davis_wll   a Davis WeatherLink Live on the same network, asked directly
              (http://<it>/v1/current_conditions). No internet, no key.
  davis_cloud a Davis station through WeatherLink.com (API v2), with the
              owner's own API key and secret.
Both Davis sources take their alerts from the National Weather Service for
the town, when the town is in the US.

The alert rule is Dickson Weather's tierOf(): the loudest word in the alert's
name decides, emergency over warning over watch, and anything else is an
advisory.
"""

import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import __version__

UA = 'monitorio-weather-clock/%s (+https://github.com/wx4cwd/monitorio-weather-clock)' % __version__

# Places the National Weather Service forecasts for.
NWS_COUNTRIES = {'US', 'PR', 'GU', 'VI', 'AS', 'MP'}

TIER_RANK = {'none': 0, 'advisory': 1, 'watch': 2, 'warning': 3, 'emergency': 4}

# How often each is asked. NWS stations report about once an hour and
# Open-Meteo every 15 minutes, so asking every minute only spends their kindness.
EVERY = {'feed': 60, 'nws': 300, 'open_meteo': 900, 'davis_wll': 15, 'davis_cloud': 60}

# A station reading older than this is shown as old. A station's own feed is
# held to 20 minutes; an NWS airport reports hourly, so 90.
STALE_AFTER = {'nws': 90 * 60, 'open_meteo': 60 * 60, 'davis_wll': 10 * 60, 'davis_cloud': 20 * 60}


def get_json(url, timeout=10, accept='application/json', headers=None):
    h = {'user-agent': UA, 'accept': accept, 'cache-control': 'no-store'}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def get_feed(url, get=get_json):
    data = get(url)
    if not isinstance(data, dict) or data.get('ok') is not True:
        raise ValueError('feed answered without ok: true')
    return data


POINTS = ('N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE',
          'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW')


def cardinal(deg):
    if deg is None:
        return None
    return POINTS[int(math.floor((deg % 360) / 22.5 + 0.5)) % 16]


def tier_of(event):
    e = (event or '').lower()
    if 'emergency' in e:
        return 'emergency'
    if 'warning' in e:
        return 'warning'
    if 'watch' in e:
        return 'watch'
    return 'advisory'


def feels_like(temp_f, heat_f=None, chill_f=None):
    """Dickson Weather's rule: heat index needs warmth, wind chill needs cold,
    and neither means anything in between. Never invents a number."""
    if temp_f is None:
        return None
    if temp_f >= 80 and heat_f is not None:
        return heat_f
    if temp_f <= 50 and chill_f is not None:
        return chill_f
    return temp_f


def pressure_trend(now_inhg, then_inhg):
    """Rising or falling by 0.03 inHg (1 hPa) over about three hours."""
    if now_inhg is None or then_inhg is None:
        return None
    d = now_inhg - then_inhg
    return 'rising' if d >= 0.03 else 'falling' if d <= -0.03 else 'steady'


def _round(v, d=1):
    return None if v is None else round(v, d)


def _status(age, source):
    if age is None:
        return 'down'
    return 'stale' if age > STALE_AFTER[source] else 'live'


def _alerts(events):
    """events: names, or (name, ends) pairs. `ends` is the alert's own ISO
    time, kept so the screen can say "until 4:45 PM"."""
    rows = []
    for e in events:
        name, ends = (e, None) if isinstance(e, str) or e is None else e
        if name:
            rows.append({'event': name, 'tier': tier_of(name), 'ends': ends})
    alerts = sorted(rows, key=lambda a: -TIER_RANK[a['tier']])
    return alerts, (alerts[0]['tier'] if alerts else 'none')


def _when(iso):
    return datetime.fromisoformat(iso.replace('Z', '+00:00'))


# --- National Weather Service ------------------------------------------------

def _q(obs, key):
    """A quantity from an NWS observation, in the unit it says, or None."""
    q = obs.get(key) or {}
    return q.get('value'), (q.get('unitCode') or '').split(':')[-1]


def _f(obs, key):
    v, unit = _q(obs, key)
    if v is None:
        return None
    return v * 9 / 5 + 32 if unit == 'degC' else v


def _mph(obs, key):
    v, unit = _q(obs, key)
    if v is None:
        return None
    if unit == 'km_h-1':
        return v / 1.609344
    if unit == 'm_s-1':
        return v * 2.236936
    return v


def _inhg(obs, key):
    v, unit = _q(obs, key)
    if v is None:
        return None
    return v / 3386.389 if unit == 'Pa' else v


class Nws:
    BASE = 'https://api.weather.gov'

    def __init__(self, lat, lon, get=get_json, now=time.time):
        self.lat, self.lon = round(lat, 4), round(lon, 4)
        self._get, self._now = get, now
        self.stations = None

    def _geo(self, path):
        return self._get(self.BASE + path, accept='application/geo+json')

    def _find_stations(self):
        p = self._geo('/points/%s,%s' % (self.lat, self.lon))['properties']
        url = p['observationStations']
        d = self._get(url + '?limit=3', accept='application/geo+json')
        self.stations = [f['properties']['stationIdentifier'] for f in d['features']][:3]

    FRESH = 75 * 60

    def _reading(self):
        """The nearest station that reported a temperature in the last 75
        minutes, else the freshest of the three. Small airports skip reports
        (Dickson's reported its temperature twice in four hours on the day
        this was written) while one a few miles further reports every twenty
        minutes, and an old reading next door is worse than a fresh one down
        the road."""
        best = None
        for sid in self.stations:
            try:
                d = self._geo('/stations/%s/observations?limit=12' % sid)
            except Exception:
                continue
            obs = [f['properties'] for f in d.get('features', [])]
            current = next((o for o in obs if _f(o, 'temperature') is not None), None)
            if not current:
                continue
            age = self._now() - _when(current['timestamp']).timestamp()
            if age <= self.FRESH:
                return current, obs
            if best is None or age < best[0]:
                best = (age, current, obs)
        return (best[1], best[2]) if best else (None, [])

    def __call__(self):
        if self.stations is None:
            self._find_stations()
        o, series = self._reading()
        station, age = None, None
        if o:
            age = max(0, self._now() - _when(o['timestamp']).timestamp())
            t = _f(o, 'temperature')
            def pressure(x):
                return _inhg(x, 'seaLevelPressure') or _inhg(x, 'barometricPressure')
            have = [x for x in series if pressure(x) is not None]
            pr = pressure(o) or (pressure(have[0]) if have else None)
            then, newest = None, (_when(have[0]['timestamp']).timestamp() if have else None)
            for older in have:                        # about three hours before it
                if newest - _when(older['timestamp']).timestamp() >= 2.5 * 3600:
                    then = pressure(older)
                    break
            deg, _ = _q(o, 'windDirection')
            station = {
                'observed_at': o['timestamp'],
                'age_seconds': round(age),
                'source': 'National Weather Service',
                'temperature_f': _round(t),
                'feels_like_f': _round(feels_like(t, _f(o, 'heatIndex'), _f(o, 'windChill'))),
                'humidity_pct': _round(_q(o, 'relativeHumidity')[0]),
                'dew_point_f': _round(_f(o, 'dewpoint')),
                'wind_mph': _round(_mph(o, 'windSpeed')),
                'wind_gust_mph': _round(_mph(o, 'windGust')),
                'wind_from': cardinal(deg),
                'pressure_in_hg': _round(pr, 3),
                'pressure_trend': pressure_trend(pr, then),
                'rain_today_in': None,                 # NWS stations do not keep a daily total
                'rain_rate_in_hr': None,
            }
        try:
            d = self._geo('/alerts/active?point=%s,%s' % (self.lat, self.lon))
            # `ends` is when the hazard ends; `expires` only when this message
            # does (often an hour later, with a renewal). Ends first.
            events = [(f['properties'].get('event'),
                       f['properties'].get('ends') or f['properties'].get('expires'))
                      for f in d.get('features', [])]
            alerts_status = 'ok'
        except Exception:
            events, alerts_status = [], 'unavailable'   # never reported as all clear
        alerts, top = _alerts(events)
        return {
            'ok': True, 'source': 'nws',
            'status': _status(age, 'nws'),
            'station': station,
            'alerts': alerts,
            'alerts_status': alerts_status,
            'highest_tier': top,
            'display': {'banner': None},
        }


# --- Open-Meteo ----------------------------------------------------------------

class OpenMeteo:
    URL = 'https://api.open-meteo.com/v1/forecast'
    FIELDS = ('temperature_2m', 'apparent_temperature', 'relative_humidity_2m',
              'dew_point_2m', 'wind_speed_10m', 'wind_direction_10m', 'wind_gusts_10m',
              'pressure_msl')

    def __init__(self, lat, lon, get=get_json, now=time.time):
        self.lat, self.lon = round(lat, 4), round(lon, 4)
        self._get, self._now = get, now

    def __call__(self):
        q = urllib.parse.urlencode({
            'latitude': self.lat, 'longitude': self.lon,
            'current': ','.join(self.FIELDS),
            'hourly': 'pressure_msl', 'past_hours': 3, 'forecast_hours': 1,
            'temperature_unit': 'fahrenheit', 'wind_speed_unit': 'mph',
            'timezone': 'UTC',
        })
        d = self._get(self.URL + '?' + q)
        c = d['current']
        at = datetime.fromisoformat(c['time']).replace(tzinfo=timezone.utc).timestamp()
        age = max(0, self._now() - at)
        pr = None if c.get('pressure_msl') is None else c['pressure_msl'] / 33.86389
        past = (d.get('hourly') or {}).get('pressure_msl') or []
        then = past[0] / 33.86389 if past and past[0] is not None else None
        t = c.get('temperature_2m')
        station = {
            'observed_at': c['time'] + 'Z',
            'age_seconds': round(age),
            'source': 'Open-Meteo',
            'temperature_f': _round(t),
            'feels_like_f': _round(c.get('apparent_temperature')),
            'humidity_pct': _round(c.get('relative_humidity_2m')),
            'dew_point_f': _round(c.get('dew_point_2m')),
            'wind_mph': _round(c.get('wind_speed_10m')),
            'wind_gust_mph': _round(c.get('wind_gusts_10m')),
            'wind_from': cardinal(c.get('wind_direction_10m')),
            'pressure_in_hg': _round(pr, 3),
            'pressure_trend': pressure_trend(pr, then),
            # Open-Meteo's daily sum is the day's FORECAST, not what has fallen.
            'rain_today_in': None,
            'rain_rate_in_hr': None,
        }
        return {
            'ok': True, 'source': 'open_meteo',
            'status': _status(age, 'open_meteo'),
            'station': station,
            'alerts': [],
            'alerts_status': 'not_offered',
            'highest_tier': 'none',
            'display': {'banner': None},
        }


# --- Davis ---------------------------------------------------------------------
#
# A WeatherLink Live answers on the network with its own sensors' records,
# each a dict whose data_structure_type says what it is. Read off a real WLL
# (Vantage Pro2) on 22 Dec 2026, tests/fixtures/wll_current.json:
#   1  the outdoor station (ISS): temp, hum, dew point, wind, rain
#   3  the barometer: bar_sea_level, bar_trend (inHg over three hours)
#   4  inside the house: temp_in, hum_in
# WeatherLink.com's API v2 sends the same fields in its own records (cloud
# type 10 is the ISS, 12 the barometer, 13 inside) and adds rain in inches
# as rainfall_daily_in and rain_rate_last_in. The cloud shape is written from
# Davis's documentation and has not been read off a real account yet, so the
# records are found by the fields they carry, not by their type number.
#
# Rain on a WLL is a count of bucket tips; rain_size says what one tip is.
RAIN_SIZE_IN = {1: 0.01, 2: 0.2 / 25.4, 3: 0.1 / 25.4, 4: 0.001}


def _davis_records(records):
    iss = baro = inside = None
    for r in records:
        if not isinstance(r, dict):
            continue
        if iss is None and 'temp' in r and 'wind_speed_last' in r:
            iss = r
        elif baro is None and 'bar_sea_level' in r:
            baro = r
        elif inside is None and 'temp_in' in r:
            inside = r
    return iss or {}, baro or {}, inside or {}


def _rain(r, key):
    """Inches: the cloud's own *_in field, else tips times the tip size."""
    if r.get(key + '_in') is not None:
        return r[key + '_in']
    n, size = r.get(key), RAIN_SIZE_IN.get(r.get('rain_size'))
    return None if n is None or size is None else n * size


def davis_trend(bar_trend):
    """Davis's own three-hour change, read with this module's 0.03 inHg rule."""
    if bar_trend is None:
        return None
    return 'rising' if bar_trend >= 0.03 else 'falling' if bar_trend <= -0.03 else 'steady'


def davis_station(records, observed, now, source):
    """The station dict every source answers with, from Davis records."""
    iss, baro, inside = _davis_records(records)
    if not iss:
        return None, None
    age = max(0, now - observed) if observed else None
    t = iss.get('temp')
    wind = iss.get('wind_speed_avg_last_1_min', iss.get('wind_speed_last'))
    gust = iss.get('wind_speed_hi_last_10_min')
    station = {
        'observed_at': datetime.fromtimestamp(observed, timezone.utc).isoformat().replace('+00:00', 'Z') if observed else None,
        'age_seconds': None if age is None else round(age),
        'source': source,
        'temperature_f': _round(t),
        'feels_like_f': _round(feels_like(t, iss.get('heat_index'), iss.get('wind_chill'))),
        'humidity_pct': _round(iss.get('hum')),
        'dew_point_f': _round(iss.get('dew_point')),
        'wind_mph': _round(wind),
        'wind_gust_mph': _round(gust) if gust is not None and wind is not None and gust > wind else None,
        'wind_from': cardinal(iss.get('wind_dir_scalar_avg_last_1_min', iss.get('wind_dir_last'))),
        'pressure_in_hg': _round(baro.get('bar_sea_level'), 3),
        'pressure_trend': davis_trend(baro.get('bar_trend')),
        'rain_today_in': _round(_rain(iss, 'rainfall_daily'), 2),
        'rain_rate_in_hr': _round(_rain(iss, 'rain_rate_last'), 2),
        'solar_wm2': _round(iss.get('solar_rad'), 0),
        'uv_index': _round(iss.get('uv_index')),
        'indoor_f': _round(inside.get('temp_in')),
        'indoor_humidity_pct': _round(inside.get('hum_in')),
        'battery_low': bool(iss.get('trans_battery_flag')),
    }
    return station, age


def nws_alerts(lat, lon, get=get_json):
    """(alerts, alerts_status, highest_tier) for a point, never all clear on a failure."""
    try:
        d = get(Nws.BASE + '/alerts/active?point=%s,%s' % (round(lat, 4), round(lon, 4)),
                accept='application/geo+json')
        events = [(f['properties'].get('event'),
                   f['properties'].get('ends') or f['properties'].get('expires'))
                  for f in d.get('features', [])]
        status = 'ok'
    except Exception:
        events, status = [], 'unavailable'
    alerts, top = _alerts(events)
    return alerts, status, top


class _Davis:
    def __init__(self, location=None, get=get_json, now=time.time):
        self.loc, self._get, self._now = location, get, now

    def _answer(self, src, records, observed, name):
        station, age = davis_station(records, observed, self._now(), name)
        if station is None:
            raise ValueError('the station sent no outdoor readings')
        loc = self.loc
        if loc and loc.get('country_code') in NWS_COUNTRIES:
            alerts, alerts_status, top = nws_alerts(loc['latitude'], loc['longitude'], self._get)
        else:
            alerts, alerts_status, top = [], 'not_offered', 'none'
        return {'ok': True, 'source': src, 'status': _status(age, src), 'station': station,
                'alerts': alerts, 'alerts_status': alerts_status, 'highest_tier': top,
                'display': {'banner': None}}


class DavisLive(_Davis):
    """A WeatherLink Live on this network, by address or name."""
    def __init__(self, host, location=None, get=get_json, now=time.time):
        super().__init__(location, get, now)
        self.host = host

    def __call__(self):
        d = self._get('http://%s/v1/current_conditions' % self.host, timeout=6)
        data = (d or {}).get('data') or {}
        if d.get('error') or not data.get('conditions'):
            raise ValueError('the WeatherLink Live sent no readings')
        return self._answer('davis_wll', data['conditions'], data.get('ts'), 'Davis WeatherLink Live')


class DavisCloud(_Davis):
    """WeatherLink.com API v2: the key goes in the address, the secret in a header."""
    BASE = 'https://api.weatherlink.com/v2'

    def __init__(self, key, secret, station=None, location=None, get=get_json, now=time.time):
        super().__init__(location, get, now)
        self.key, self.secret, self.station = key, secret, station

    def _v2(self, path):
        sep = '&' if '?' in path else '?'
        return self._get(self.BASE + path + sep + urllib.parse.urlencode({'api-key': self.key}),
                         headers={'X-Api-Secret': self.secret})

    def __call__(self):
        if not self.station:
            stations = (self._v2('/stations') or {}).get('stations') or []
            if not stations:
                raise ValueError('WeatherLink.com lists no stations for this key')
            self.station = stations[0].get('station_id')
        d = self._v2('/current/%s' % urllib.parse.quote(str(self.station)))
        records, newest = [], None
        for sensor in d.get('sensors') or []:
            for r in sensor.get('data') or []:
                records.append(r)
                if 'temp' in r and r.get('ts'):
                    newest = r['ts']
        return self._answer('davis_cloud', records, newest, 'Davis WeatherLink')


def wll_station(host, get=get_json):
    """What a WeatherLink Live at `host` says about itself, for the settings
    page: its device id and the outdoor temperature, or an exception."""
    d = get('http://%s/v1/current_conditions' % host, timeout=4)
    data = (d or {}).get('data') or {}
    iss, _, _ = _davis_records(data.get('conditions') or [])
    if not iss:
        raise ValueError('not a WeatherLink Live')
    return {'host': host, 'id': data.get('did'), 'temperature_f': _round(iss.get('temp'))}


# --- The forecast, for every source ----------------------------------------
#
# Today's and tomorrow's high, low and chance of rain, the sky right now for
# the icon, and sunrise and sunset. Always from Open-Meteo, whatever answers
# for the current readings: it covers anywhere, needs no key, and one call
# gives all of it. Needs the town, so a box with only a feed and no town gets
# none (the screens leave those pages out).

# WMO weather codes, as Open-Meteo sends them, to the icon names in icons.py.
SKY = {0: 'clear', 1: 'clear', 2: 'partly', 3: 'cloud', 45: 'fog', 48: 'fog'}
for _c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
    SKY[_c] = 'rain'
for _c in (71, 73, 75, 77, 85, 86):
    SKY[_c] = 'snow'
for _c in (95, 96, 99):
    SKY[_c] = 'storm'


def sky(code, is_day=True):
    name = SKY.get(code)
    if name == 'clear' and not is_day:
        return 'night'
    return name


class Outlook:
    URL = 'https://api.open-meteo.com/v1/forecast'

    def __init__(self, lat, lon, tz, get=get_json):
        self.lat, self.lon, self.tz = round(lat, 4), round(lon, 4), tz
        self._get = get

    def __call__(self):
        q = urllib.parse.urlencode({
            'latitude': self.lat, 'longitude': self.lon,
            'current': 'weather_code,is_day',
            'daily': 'weather_code,temperature_2m_max,temperature_2m_min,'
                     'precipitation_probability_max,sunrise,sunset',
            'forecast_days': 6, 'temperature_unit': 'fahrenheit', 'timezone': self.tz,
        })
        d = self._get(self.URL + '?' + q)
        c, dl = d.get('current') or {}, d['daily']
        days = []
        for i, date in enumerate(dl['time']):
            def at(key):
                v = dl.get(key) or []
                return v[i] if i < len(v) else None
            days.append({'date': date, 'sky': sky(at('weather_code')),
                         'high_f': _round(at('temperature_2m_max')),
                         'low_f': _round(at('temperature_2m_min')),
                         'rain_pct': at('precipitation_probability_max'),
                         'sunrise': at('sunrise'), 'sunset': at('sunset')})
        return {'sky': sky(c.get('weather_code'), bool(c.get('is_day', 1))), 'days': days}


def choose_outlook(cfg, get=get_json):
    loc = cfg.get('location')
    if not loc:
        return None
    return (('outlook', loc['latitude'], loc['longitude']),
            Outlook(loc['latitude'], loc['longitude'], loc['timezone'], get), 1800)


# --- Home Lights ---------------------------------------------------------------
#
# A home lighting controller (the owner's "Home Lights"). Named only in
# /etc/weather-clock.json as lights_url, so nobody else's box ever asks.
# Read only: what is on, and what the schedule does next.

def lights(url, get=get_json):
    url = url.rstrip('/')
    eps = get(url + '/api/endpoints')
    # A smart bulb inside a light (fixture_id: the fan's light kit) is that
    # light, not another one; a fan is not a light.
    on = [e for e in eps if isinstance(e, dict) and not e.get('hidden') and not e.get('fixture_id')
          and e.get('kind') != 'fan' and (e.get('state') or {}).get('on') is True]
    nxt = None
    try:
        sch = get(url + '/api/schedules')
        coming = [r for r in sch.get('coming') or [] if not r.get('skipped')]
        if coming:
            nxt = {'what': coming[0].get('what'), 'at': coming[0].get('at')}
        away = bool(sch.get('away'))
    except Exception:
        away = False
    return {'on': len(on), 'names': [e.get('name') for e in on][:6], 'next': nxt, 'away': away}


def choose_lights(cfg, get=get_json):
    url = cfg.get('lights_url')
    if not url:
        return None
    return (('lights', url), lambda: lights(url, get), 60)


# --- Finding a town ------------------------------------------------------------

def geocode(name, get=get_json):
    """Up to six places called `name` (a town, or a postal code), each with
    what the clock needs to know about it."""
    q = urllib.parse.urlencode({'name': name.strip()[:80], 'count': 6,
                                'language': 'en', 'format': 'json'})
    d = get('https://geocoding-api.open-meteo.com/v1/search?' + q)
    out = []
    for r in d.get('results') or []:
        parts = [r.get('name'), r.get('admin1'), r.get('country_code')]
        out.append({
            'name': r.get('name') or '',
            'label': ', '.join(p for p in parts if p),
            'latitude': r.get('latitude'),
            'longitude': r.get('longitude'),
            'country_code': r.get('country_code') or '',
            'timezone': r.get('timezone') or '',
        })
    return out


# --- Which one ---------------------------------------------------------------

def which(cfg):
    """The source these settings name: 'feed', 'nws', 'open_meteo', or None
    when there is nothing to ask yet (no feed and no town)."""
    choice = cfg.get('weather_source') or 'auto'
    loc = cfg.get('location')
    # A Davis station needs only its own address or key, not a town.
    if choice == 'davis_wll' and cfg.get('davis_host'):
        return 'davis_wll'
    if choice == 'davis_cloud' and cfg.get('davis_key') and cfg.get('davis_secret'):
        return 'davis_cloud'
    if choice in ('davis_wll', 'davis_cloud'):
        choice = 'auto'                     # picked, but not set up yet
    if choice == 'feed' and not cfg.get('feed_url'):
        choice = 'auto'                     # a feed was picked, then taken out of the file
    if cfg.get('feed_url') and choice in ('auto', 'feed'):
        return 'feed'
    if not loc:
        return None
    if choice == 'auto':
        return 'nws' if loc.get('country_code') in NWS_COUNTRIES else 'open_meteo'
    return choice if choice in ('nws', 'open_meteo') else None


def choose(cfg, get=get_json):
    """(key, fetch, every) for these settings, or None. The key changes when
    the source or the town does, so the feed forgets the old place's weather
    at once rather than showing it under the new one."""
    src = which(cfg)
    if src is None:
        return None
    if src == 'feed':
        url = cfg['feed_url']
        return (('feed', url), lambda: get_feed(url, get), cfg.get('feed_seconds', EVERY['feed']))
    if src == 'davis_wll':
        host = cfg['davis_host']
        return (('davis_wll', host), DavisLive(host, cfg.get('location'), get), EVERY[src])
    if src == 'davis_cloud':
        k, sec, st = cfg['davis_key'], cfg['davis_secret'], cfg.get('davis_station')
        return (('davis_cloud', k, st), DavisCloud(k, sec, st, cfg.get('location'), get), EVERY[src])
    loc = cfg['location']
    make = Nws if src == 'nws' else OpenMeteo
    return ((src, loc['latitude'], loc['longitude']),
            make(loc['latitude'], loc['longitude'], get), EVERY[src])
