"""When the speaker sounds: a new weather alert, and the alarm clock.

An alert sounds ONCE, when it first appears, if it is loud enough for the
Sound tab (warnings, watches and warnings, or every alert including the
person's own). The clock starting up with an alert already in force does not
sound it: a restart or an update is not news, and the screen already shows
it. At night (the Look tab's night hours) only warnings and emergencies
sound, when the person asks for quiet nights. An emergency sounds three
times.

The alarm clock rings at its minute on its days, playing its sound again and
again for its minutes, until Stop on the settings page. It rings once a
minute-day, so a restart inside its minute does not ring it twice.
"""

import time

from . import screens

LOUD = {'warning': ('warning', 'emergency'),
        'watch': ('watch', 'warning', 'emergency'),
        'advisory': ('advisory', 'watch', 'warning', 'emergency')}
DAYS = {'every': range(7), 'weekdays': range(5), 'weekends': (5, 6)}
GAP = 1.0


class Ring:
    def __init__(self, player, clock=time.monotonic):
        self.player, self._clock = player, clock
        self._seen = None
        self._rung = None
        self.ringing_until = None
        self._repeat = []
        self._next_at = 0

    # --- alerts ---------------------------------------------------------------

    def _alerts(self, w):
        out = list((w or {}).get('alerts') or []) + list((w or {}).get('local_alerts') or [])
        return {(a.get('event'), a.get('tier'), a.get('ends')) for a in out if a.get('event')}

    def check_alerts(self, w, cfg, now):
        alerts = self._alerts(w)
        if self._seen is None:
            self._seen = alerts                    # in force when the clock started: not news
            return None
        new = alerts - self._seen
        self._seen = alerts
        which = cfg.get('alert_sound_for') or 'off'
        if which == 'off' or not cfg.get('alert_sound') or not new:
            return None
        tiers = {t for _, t, _ in new if t in LOUD.get(which, ())}
        if not tiers:
            return None
        quiet = cfg.get('sound_quiet_night') and screens.in_night(now, cfg.get('night_off'), cfg.get('night_on'))
        if quiet and not tiers & {'warning', 'emergency'}:
            return None
        times = 3 if 'emergency' in tiers else 1
        self._queue([cfg['alert_sound']] * times)
        return cfg['alert_sound']

    # --- the alarm clock ------------------------------------------------------

    def check_alarm(self, cfg, now):
        if not cfg.get('alarm_on') or not cfg.get('alarm_time'):
            return False
        h, m = (int(x) for x in cfg['alarm_time'].split(':'))
        key = (now.date().isoformat(), h, m)
        if (now.hour, now.minute) != (h, m) or now.weekday() not in DAYS.get(cfg.get('alarm_days') or 'every', ()):
            return False
        if self._rung == key:
            return False
        self._rung = key
        self.ringing_until = self._clock() + 60 * (cfg.get('alarm_minutes') or 3)
        return True

    def stop(self):
        self.ringing_until = None
        self._repeat = []
        self.player.stop()

    @property
    def ringing(self):
        return self.ringing_until is not None and self._clock() < self.ringing_until

    # --- every tick ----------------------------------------------------------

    def _queue(self, ids):
        self._repeat = list(ids) + self._repeat

    def tick(self, w, cfg, now):
        """Called by the clock about ten times a second."""
        self.check_alerts(w, cfg, now)
        self.check_alarm(cfg, now)
        t = self._clock()
        if self.ringing_until is not None and t >= self.ringing_until:
            self.ringing_until = None
        if self.player.playing():
            self._next_at = t + GAP            # the gap counts from when it ends
            return
        if t < self._next_at:
            return
        sound = None
        if self._repeat:
            sound = self._repeat.pop(0)
        elif self.ringing:
            sound = cfg.get('alarm_sound') or 'alarm-clock'
        if sound:
            self.player.play(sound, cfg)
            self._next_at = t + GAP
