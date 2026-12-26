"""Reminders and countdowns on the screen, and a message sent to the clock.

A reminder is a name and when:
  birthday   every year on its month and day: "Happy Birthday" over the name
  yearly     every year on its month and day: the name over "Today"
  once       one date, with a countdown: "Vacation" over "In 5 Days"
  weekly     a day of the week (trash day): the name over "Today"
Each can start showing some days ahead ("Tomorrow", "In 3 Days"). A weekly
one shows at most the day before, from 5 PM, so trash day is said the
evening it goes out.

A message is one line of text sent from the settings page (or Home
Assistant) to show for a while. It is kept in the state folder, so a restart
does not lose it before its time is up.
"""

import json
import os
import re
import threading
import time
from datetime import date, timedelta

from .words import say

KINDS = ('birthday', 'yearly', 'once', 'weekly')
AHEAD = (0, 1, 3, 7, 14, 30)
MAX = 20
NAME_MAX = 32
MD = re.compile(r'(\d{1,2})-(\d{1,2})')
YMD = re.compile(r'(\d{4})-(\d{1,2})-(\d{1,2})')
EVENING = 17                       # a weekly reminder's day before shows from 5 PM


def _name(text):
    text = ' '.join(''.join(c if c >= ' ' else ' ' for c in str(text or '')).split())
    return text[:NAME_MAX]


def clean(value):
    """The list as the settings keep it: each reminder whole, or left out."""
    if isinstance(value, str):
        try:
            value = json.loads(value or '[]')
        except ValueError:
            return None
    if not isinstance(value, list):
        return None
    out = []
    for r in value[:100]:
        if len(out) == MAX:
            break
        if not isinstance(r, dict):
            continue
        name, kind = _name(r.get('name')), r.get('kind')
        if not name or kind not in KINDS:
            continue
        try:
            ahead = int(r.get('ahead') or 0)
        except (TypeError, ValueError):
            ahead = 0
        if ahead not in AHEAD:
            ahead = 0
        item = {'name': name, 'kind': kind, 'ahead': min(ahead, 1) if kind == 'weekly' else ahead}
        when = str(r.get('when') or '')
        if kind == 'weekly':
            try:
                wd = int(when)
            except ValueError:
                continue
            if not 0 <= wd <= 6:
                continue
            item['when'] = str(wd)
        elif kind == 'once':
            m = YMD.fullmatch(when)
            try:
                d = date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
            except ValueError:
                d = None
            if d is None:
                continue
            item['when'] = d.isoformat()
        else:
            m = MD.fullmatch(when) or YMD.fullmatch(when)
            if not m:
                continue
            mo, dy = (int(m.group(1)), int(m.group(2))) if len(m.groups()) == 2 else (int(m.group(2)), int(m.group(3)))
            try:
                date(2024, mo, dy)                 # a leap year, so Feb 29 is allowed
            except ValueError:
                continue
            item['when'] = '%02d-%02d' % (mo, dy)
        out.append(item)
    return out


def next_day(r, today):
    """The next date (today or later) a reminder falls on, or None."""
    kind, when = r['kind'], r['when']
    if kind == 'once':
        d = date.fromisoformat(when)
        return d if d >= today else None
    if kind == 'weekly':
        return today + timedelta(days=(int(when) - today.weekday()) % 7)
    mo, dy = (int(x) for x in when.split('-'))
    for year in (today.year, today.year + 1, today.year + 2, today.year + 3, today.year + 4):
        try:
            d = date(year, mo, dy)
        except ValueError:                         # Feb 29 in a year that has none
            continue
        if d >= today:
            return d
    return None


def screens(reminders, now):
    """The screens for today: [(line 1, line 2)], soonest first."""
    today = now.date()
    found = []
    for r in reminders or []:
        try:
            d = next_day(r, today)
        except (KeyError, ValueError):
            continue
        if d is None:
            continue
        days = (d - today).days
        if days > r.get('ahead', 0):
            continue
        if r['kind'] == 'weekly' and days == 1 and now.hour < EVENING:
            continue
        if days == 0:
            when = say('rem.today')
        elif days == 1:
            when = say('rem.tomorrow')
        else:
            when = say('rem.days', n=days)
        if r['kind'] == 'birthday':
            top = say('rem.bday') if days == 0 else say('rem.bdaysoon')
            found.append((days, (top, r['name'] if days == 0 else '%s %s' % (r['name'], when))))
        else:
            found.append((days, (r['name'], when)))
    return [sc for _, sc in sorted(found, key=lambda x: x[0])]


# --- a message sent to the clock ---------------------------------------------

MESSAGE_MAX = 64
DURATIONS = ((10, '10 Minutes'), (60, '1 Hour'), (240, '4 Hours'), (720, '12 Hours'), (1440, '1 Day'),
             (0, 'Until Cleared'))


class Board:
    """The one message on the clock, if any."""

    def __init__(self, path=None, clock=time.time):
        self.path, self._clock = path, clock
        self._lock = threading.Lock()
        self.text, self.until, self.sent = None, None, None
        if path:
            try:
                with open(path) as f:
                    d = json.load(f)
                self.text, self.until, self.sent = d.get('text'), d.get('until'), d.get('sent')
            except (OSError, ValueError, AttributeError):
                pass

    def set(self, text, minutes=60, source='page'):
        text = ' '.join(''.join(c if c >= ' ' else ' ' for c in str(text or '')).split())[:MESSAGE_MAX]
        if not text:
            return 'Type a message first.'
        try:
            minutes = int(minutes)
        except (TypeError, ValueError):
            minutes = 60
        if minutes not in dict(DURATIONS):
            minutes = 60
        with self._lock:
            now = self._clock()
            self.text, self.sent = text, now
            self.until = now + 60 * minutes if minutes else None
            self.source = source
            self._save()
        return None

    def clear(self):
        with self._lock:
            self.text = self.until = self.sent = None
            self._save()

    def current(self):
        """(text, sent) while a message is up, else None."""
        with self._lock:
            if self.text and self.until is not None and self._clock() >= self.until:
                self.text = self.until = self.sent = None
                self._save()
            return (self.text, self.sent) if self.text else None

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'text': self.text, 'until': self.until, 'sent': self.sent}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass
