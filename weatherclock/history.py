"""What the clock remembers: the last two days of readings, for the graphs on
the settings page and a fast-falling barometer, and a short summary of every
day (high, low, top gust, rain), for today's high and low and the month's
records.

Kept in memory and written to the state folder at most every 30 minutes
(and when a day ends), so the memory card is not written every few seconds;
a power cut loses at most that half hour. A day the clock was off for part of
covers only the part it saw, and no number is ever made up for a gap.
"""

import json
import os
import time
from datetime import datetime

KEEP_SECONDS = 48 * 3600
SAMPLE_EVERY = 300
SAVE_EVERY = 1800
KEEP_DAYS = 400
FIELDS = ('temperature_f', 'humidity_pct', 'wind_mph', 'wind_gust_mph', 'pressure_in_hg', 'rain_today_in')


class History:
    def __init__(self, path=None, clock=time.time):
        self.path, self._clock = path, clock
        self.samples, self.days = [], {}
        self._saved_at = clock()
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    d = json.load(f)
                self.samples = [s for s in d.get('samples', []) if isinstance(s, list) and len(s) == 1 + len(FIELDS)]
                self.days = {k: v for k, v in (d.get('days') or {}).items() if isinstance(v, dict)}
            except (OSError, ValueError):
                pass
        self._adopt_today_json()

    def _adopt_today_json(self):
        """Version 1.3.0 kept only today's high and low, in today.json beside
        this file. Taken in once, so an update does not lose the day so far."""
        old = os.path.join(os.path.dirname(self.path), 'today.json') if self.path else None
        if not old or not os.path.exists(old):
            return
        try:
            with open(old) as f:
                d = json.load(f)
            day, hi, lo = d.get('day'), d.get('high'), d.get('low')
            if day and hi and lo:
                d = self.days.setdefault(day, {})
                if d.get('hi') is None or hi[0] > d['hi']:
                    d['hi'], d['hi_at'] = hi[0], hi[1]
                if d.get('lo') is None or lo[0] < d['lo']:
                    d['lo'], d['lo_at'] = lo[0], lo[1]
                self.save()
            os.remove(old)
        except (OSError, ValueError, TypeError, IndexError):
            pass

    # --- taking readings ---------------------------------------------------

    def see(self, station, now, clock_text):
        """One reading. `now` is local time, `clock_text` how the clock writes it."""
        if not station:
            return
        ts = now.timestamp()
        day = now.date().isoformat()
        new_day = day not in self.days
        d = self.days.setdefault(day, {})
        t = station.get('temperature_f')
        if t is not None:
            if d.get('hi') is None or t > d['hi']:
                d['hi'], d['hi_at'] = t, clock_text
            if d.get('lo') is None or t < d['lo']:
                d['lo'], d['lo_at'] = t, clock_text
        g = station.get('wind_gust_mph')
        if g is None:
            g = station.get('wind_mph')
        if g is not None and (d.get('gust') is None or g > d['gust']):
            d['gust'], d['gust_at'] = g, clock_text
        r = station.get('rain_today_in')
        if r is not None:
            d['rain'] = max(r, d.get('rain') or 0)
        if not self.samples or ts - self.samples[-1][0] >= SAMPLE_EVERY:
            self.samples.append([round(ts)] + [station.get(k) for k in FIELDS])
            self.samples = [s for s in self.samples if ts - s[0] <= KEEP_SECONDS]
        if new_day and len(self.days) > KEEP_DAYS:
            for k in sorted(self.days)[:-KEEP_DAYS]:
                del self.days[k]
        if new_day or self._clock() - self._saved_at >= SAVE_EVERY:
            self.save()

    def save(self):
        self._saved_at = self._clock()
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'samples': self.samples, 'days': self.days}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass                       # a full or read-only card never stops the clock

    # --- reading it back ---------------------------------------------------

    def today(self, now):
        d = self.days.get(now.date().isoformat())
        if not d or d.get('hi') is None:
            return None
        return {'high_f': d['hi'], 'high_at': d.get('hi_at'), 'low_f': d['lo'], 'low_at': d.get('lo_at'),
                'gust_mph': d.get('gust'), 'gust_at': d.get('gust_at'), 'rain_in': d.get('rain')}

    def month(self, now):
        """This month's records, from the days the clock saw."""
        prefix = now.strftime('%Y-%m-')
        days = [(k, v) for k, v in self.days.items() if k.startswith(prefix)]
        out = {}
        for key, pick, name in (('hi', max, 'warmest'), ('lo', min, 'coldest'), ('gust', max, 'gustiest'),
                                ('rain', max, 'wettest')):
            have = [(v[key], k) for k, v in days if v.get(key) is not None]
            if have:
                value, day = pick(have)
                out[name] = {'value': value, 'day': day}
        return out

    def change(self, field, seconds, now_ts):
        """How much `field` moved over about `seconds`, or None without a reading that old."""
        i = FIELDS.index(field) + 1
        have = [s for s in self.samples if s[i] is not None]
        if len(have) < 2:
            return None
        newest = have[-1]
        then = next((s for s in reversed(have) if newest[0] - s[0] >= seconds * 0.9), None)
        if then is None or now_ts - newest[0] > 1800:
            return None
        return newest[i] - then[i]

    def series(self, now_ts, seconds=24 * 3600):
        """[[ts, temp, humidity, wind, gust, pressure, rain]] for the graphs."""
        return [s for s in self.samples if now_ts - s[0] <= seconds]


def day_label(iso):
    d = datetime.fromisoformat(iso)
    return '%d/%d' % (d.month, d.day)
