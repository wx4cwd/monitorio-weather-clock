"""Asks the weather source on a timer and keeps the last good answer.

The one rule kept here: a source we cannot reach is not "no alerts". After
`give_up` seconds without an answer the clock gets None, which shows
"Weather offline" in magenta, rather than an old all-clear looking current.

A missed answer is asked again after RETRY seconds, not the source's whole
interval: on every boot, and when an update restarts Wi-Fi beside the clock,
the first ask goes out before the network is back (measured 21 Dec 2026: a
two-second Wi-Fi gap left "Weather offline" up for a minute). Until the
first answer, and for no longer than `give_up`, the clock is told it is
LOADING, which it shows in its calm color: offline is a claim about a source
gone quiet, and a clock that just started has not waited long enough to make
it.

Which source to ask (sources.choose) can change while the clock runs: a town
picked on the settings page. `use` takes the new one, and forgets the old
answer at once when the place changed.
"""

import time

RETRY = 10
LOADING = {'status': 'loading'}


class Feed:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self.key = self._fetch = None
        self.every = 60
        self.data = self.got_at = self.asked_at = self.error = None
        self.since = None

    @property
    def give_up(self):
        # Three missed answers, and never under five minutes.
        return max(300, 3 * self.every)

    def use(self, chosen):
        """chosen: (key, fetch, every) from sources.choose, or None."""
        key, fetch, every = chosen if chosen else (None, None, 60)
        if key != self.key:
            self.data = self.got_at = self.asked_at = self.error = None
            self.since = self._clock() if key is not None else None
        self.key, self._fetch, self.every = key, fetch, every

    def due(self):
        wait = self.every if self.error is None else min(self.every, RETRY)
        return self._fetch is not None and (
            self.asked_at is None or self._clock() - self.asked_at >= wait)

    def poll(self):
        """Ask if it is time. Never raises: a failure is kept in `error`."""
        if not self.due():
            return
        self.asked_at = self._clock()
        key = self.key
        try:
            data = self._fetch()
        except Exception as e:  # network, HTTP, bad JSON: all mean "did not hear"
            self.error = str(e) or e.__class__.__name__
            return
        if key == self.key:                # the town did not change while it asked
            self.data, self.got_at, self.error = data, self._clock(), None

    def current(self):
        if self.data is None or self.got_at is None:
            return None
        if self._clock() - self.got_at > self.give_up:
            return None
        return self.data

    def shown(self):
        """What the screen gets: the answer, LOADING while a just-started
        feed has not heard yet, or None once it has waited `give_up`."""
        now = self.current()
        if now is not None:
            return now
        if self.got_at is None and self.since is not None and self._clock() - self.since <= self.give_up:
            return LOADING
        return None

    def heard_ago(self):
        """Seconds since the last answer, or None."""
        return None if self.got_at is None else self._clock() - self.got_at
