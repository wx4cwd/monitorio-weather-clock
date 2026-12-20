"""Reads Dickson Weather's /api/v1/conditions, which already does the hard
parts: the station reading, how old it is, the NWS alerts for our point, and
whether it could ask for them at all.

The one rule kept here: a feed we cannot reach is not "no alerts". After
`give_up` seconds without an answer the clock gets None, which shows
"Weather offline" in magenta, rather than an old all-clear looking current.
"""

import json
import time
import urllib.request

URL = 'https://dicksonweather.com/api/v1/conditions'


def fetch(url=URL, timeout=10):
    req = urllib.request.Request(url, headers={
        'user-agent': 'weather-clock/1',
        'cache-control': 'no-store',
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode('utf-8'))
    if not isinstance(data, dict) or data.get('ok') is not True:
        raise ValueError('feed answered without ok: true')
    return data


class Feed:
    """Asks every `every` seconds and keeps the last good answer until it is
    `give_up` seconds old."""

    def __init__(self, url=URL, every=60, give_up=300, fetcher=fetch, clock=time.monotonic):
        self.url, self.every, self.give_up = url, every, give_up
        self._fetch, self._clock = fetcher, clock
        self.data, self.got_at, self.asked_at, self.error = None, None, None, None

    def due(self):
        return self.asked_at is None or self._clock() - self.asked_at >= self.every

    def poll(self):
        """Ask if it is time. Never raises: a failure is kept in `error`."""
        if not self.due():
            return
        self.asked_at = self._clock()
        try:
            self.data = self._fetch(self.url)
            self.got_at, self.error = self._clock(), None
        except Exception as e:  # network, HTTP, bad JSON: all mean "did not hear"
            self.error = str(e) or e.__class__.__name__

    def current(self):
        if self.data is None or self.got_at is None:
            return None
        if self._clock() - self.got_at > self.give_up:
            return None
        return self.data
