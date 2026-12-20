"""The settings a person can change from the box's own web page.

Every setting is a pick from a fixed list (CHOICES), so the page can never
store something the screen does not know how to draw, and a form posted by
anything on the network can at worst choose another listed option.

Where each value comes from, last wins:
  screens.DEFAULTS
  /etc/weather-clock.json        what install wrote: the wiring, the feed
  <state dir>/settings.json      what the web page saved
"""

import json
import os
import threading

from . import bigdigits, screens


def _seconds(*ns):
    return [(n, '%d seconds' % n) for n in ns]


CHOICES = {
    'layout': [
        ('time_date', 'Time and date, then weather screens'),
        ('classic', 'Date and time on top, one reading below'),
        ('big', 'Big digits'),
    ],
    'time_format': list(screens.TIME_FORMATS.items()),
    'date_format': list(screens.DATE_FORMATS.items()),
    'time_seconds': _seconds(4, 6, 8, 10, 15, 20, 30),
    'weather_seconds': _seconds(3, 4, 5, 6, 8, 10),
    # Calm colors only: red, yellow, cyan and magenta mean alerts.
    'calm_color': [('white', 'White'), ('green', 'Green'), ('blue', 'Blue'),
                   ('off', 'Off (lights only for alerts)')],
    'night_off': [(None, 'Never')] + [('%d:00' % h, '%d:00 PM' % (h - 12)) for h in (20, 21, 22, 23)],
    'night_on': [(None, 'Never')] + [('%d:00' % h, '%d:00 AM' % h) for h in (5, 6, 7, 8)],
    'digit_style': [(k, k.capitalize()) for k in bigdigits.STYLES],
}

LABELS = {
    'layout': 'Layout',
    'time_format': 'Time',
    'date_format': 'Date',
    'time_seconds': 'Time screen stays up',
    'weather_seconds': 'Each weather screen',
    'calm_color': 'Color when all is clear',
    'night_off': 'Light off at night from',
    'night_on': 'Light back on at',
    'digit_style': 'Big digit style',
}


def state_path():
    d = os.environ.get('STATE_DIRECTORY') or '/var/lib/weather-clock'
    return os.path.join(d.split(':')[0], 'settings.json')


def clean(changes):
    """Only listed keys, each matched against its list by its text form, so a
    posted "8" finds 8 and "" finds None. Anything else is dropped."""
    out = {}
    for key, value in changes.items():
        for v, _ in CHOICES.get(key, []):
            if ('' if v is None else str(v)) == str(value):
                out[key] = v
                break
    return out


class Settings:
    def __init__(self, base=None, path=None):
        self._base = dict(base or {})
        self._path = path
        self._saved = {}
        self._lock = threading.Lock()
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    self._saved = clean(json.load(f))
            except (OSError, ValueError):
                self._saved = {}          # a broken file is ignored, never fatal

    def current(self):
        with self._lock:
            merged = dict(screens.DEFAULTS)
            merged.update(self._base)
            merged.update(self._saved)      # the page wins, key by key
            return merged

    def update(self, changes):
        """Keep the listed ones, save atomically, answer what was kept."""
        kept = clean(changes)
        with self._lock:
            self._saved.update(kept)
            if self._path:
                tmp = self._path + '.tmp'
                with open(tmp, 'w') as f:
                    json.dump(self._saved, f, indent=2)
                os.replace(tmp, self._path)
        return kept
