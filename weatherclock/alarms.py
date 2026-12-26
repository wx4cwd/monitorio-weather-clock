"""Alerts the person sets, from their own readings: cold, heat, high wind,
rain starting, and the barometer falling fast.

They show the way a National Weather Service advisory does: an Alert
screen, and the cyan backlight (cyan is the advisory color; red, yellow and
magenta stay the weather service's). They never stand in for real alerts:
a clock that cannot check the weather service still shows magenta, with
these on their screens beside it.

Every one is off until turned on: a default that acts is a decision nobody
made.
"""

from . import readings
from .words import say

RAIN_QUIET = 3600       # dry this long before rain counts as starting
RAIN_SHOW = 1800        # "Rain started" stays up this long
PRESSURE_FALL = 0.06    # inHg in three hours: Davis's "falling rapidly"


class Alarms:
    def __init__(self):
        self._wet_since = None
        self._dry_since = None

    def check(self, station, cfg, now_ts, history=None):
        """[{'event', 'tier', 'ends'}] for this reading, by the settings."""
        if not station:
            return []
        out = []
        unit = readings.temp_unit(cfg)

        def add(text, kind, value=None):
            # kind and value (°F, or mph) let the recorded voice say it (voicebank.local_parts)
            out.append({'event': text, 'tier': 'advisory', 'ends': None, 'local': True, 'kind': kind, 'value': value})

        cold = cfg.get('alarm_cold')
        t = station.get('temperature_f')
        if cold is not None and t is not None and t <= cold:
            add(say('a.freezing' if cold == 32 else 'a.cold', t='%s%s' % (readings.temp(t, cfg), unit)),
                'freezing' if cold == 32 else 'cold', t)
        heat = cfg.get('alarm_heat')
        feels = station.get('feels_like_f', t)
        if heat is not None and feels is not None and feels >= heat:
            add(say('a.heat', t='%s%s' % (readings.temp(feels, cfg), unit)), 'heat', feels)
        wind = cfg.get('alarm_wind')
        gust = station.get('wind_gust_mph') or station.get('wind_mph')
        if wind is not None and gust is not None and gust >= wind:
            unit_w = readings.WIND.get(cfg.get('wind_unit') or 'mph', readings.WIND['mph'])[1]
            add(say('a.wind', n='%s %s' % (readings.wind(gust, cfg), unit_w)), 'wind', gust)
        if cfg.get('alarm_rain'):
            raining = (station.get('rain_rate_in_hr') or 0) > 0
            if raining:
                if self._wet_since is None:
                    dry_for = now_ts - self._dry_since if self._dry_since is not None else None
                    # Only a start after an hour dry counts; the first reading
                    # after the clock starts is not a start, it is just rain.
                    self._wet_since = now_ts if dry_for is not None and dry_for >= RAIN_QUIET else -1
                self._dry_since = None
                if self._wet_since >= 0 and now_ts - self._wet_since <= RAIN_SHOW:
                    add(say('a.rain'), 'rain')
            else:
                self._wet_since = None
                if self._dry_since is None:
                    self._dry_since = now_ts
        if cfg.get('alarm_pressure') and history is not None:
            fall = history.change('pressure_in_hg', 3 * 3600, now_ts)
            if fall is not None and fall <= -PRESSURE_FALL:
                add(say('a.pressure'), 'pressure')
        return out
