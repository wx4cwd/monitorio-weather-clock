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
from datetime import datetime, timedelta, timezone

from . import screens

LOUD = {'warning': ('warning', 'emergency'),
        'watch': ('watch', 'warning', 'emergency'),
        'advisory': ('advisory', 'watch', 'warning', 'emergency')}
DAYS = {'every': range(7), 'weekdays': range(5), 'weekends': (5, 6)}
GAP = 1.0
SLOTS = ((1, 'alarm_'), (2, 'alarm2_'), (3, 'alarm3_'))      # Alarm 1 keeps the original keys


CHIME_HOURS = (('all', 'All Day'), ('7-21', '7 AM to 9 PM'), ('8-21', '8 AM to 9 PM'), ('8-20', '8 AM to 8 PM'),
               ('8-22', '8 AM to 10 PM'), ('9-21', '9 AM to 9 PM'))


def chime_hour(hours, hour):
    """Whether the hour chimes: 'all', or 'A-B', from A to B o'clock both
    included."""
    if hours == 'all':
        return True
    try:
        a, b = (int(x) for x in hours.split('-'))
    except ValueError:
        return True
    return a <= hour <= b


def alarm_slots(cfg):
    """The alarms that are on: [{n, time, days, sound}]. Alarms 2 and 3 play
    Alarm 1's sound unless they name their own; everything else about
    ringing (how long, snooze, the wake light) is shared."""
    out = []
    for n, p in SLOTS:
        if not cfg.get(p + 'on') or not cfg.get(p + 'time'):
            continue
        snd = cfg.get(p + 'sound') if n > 1 else None
        if not snd or snd == 'same':
            snd = cfg.get('alarm_sound') or 'alarm-clock'
        out.append({'n': n, 'time': cfg[p + 'time'], 'days': cfg.get(p + 'days') or 'every', 'sound': snd})
    return out

def next_alarm(cfg, now):
    """When the next alarm rings (a datetime in now's zone), or None."""
    best = None
    for a in alarm_slots(cfg):
        h, m = (int(x) for x in a['time'].split(':'))
        for ahead in range(8):
            at = (now + timedelta(days=ahead)).replace(hour=h, minute=m, second=0, microsecond=0)
            if at > now and at.weekday() in DAYS.get(a['days'], ()):
                if best is None or at < best:
                    best = at
                break
    return best


# Test on the Clock: a pretend alert of each level, named as a test on the
# screen itself, for long enough to scroll by twice.
TEST_EVENTS = {'advisory': 'Wind Advisory', 'watch': 'Severe Thunderstorm Watch',
               'warning': 'Tornado Warning', 'emergency': 'Tornado Emergency'}
TEST_SECONDS = 45
TEST_SUNRISE = 20          # a wake light test brightens over 20 seconds, then rings
TEST_RING = 30


class Ring:
    def __init__(self, player, clock=time.monotonic):
        self.player, self._clock = player, clock
        self._seen = None
        self._rung = None
        self.ringing_until = None
        self._repeat = []
        self._next_at = 0
        self._test = None              # (tier, until on our clock, until in seconds since 1970)
        self._test_sun = None
        self._ring_at = None
        self._color = None             # (color, until on our clock): Show on Clock
        self._snooze_at = None         # when a snoozed alarm rings again, on our clock
        self._ring_len = 180           # how long the alarm rings, for a snooze to ring as long
        self.test_mix = None           # the mix being tuned, or None
        self._looping = False          # the alarm is playing as one stream
        self.snoozes = 0               # snoozes since it first rang, for the Snooze Limit
        self.snooze_wall = None        # when a snooze ends, in seconds since 1970
        self._gap = GAP                # the pause after the sound playing now
        self.ringing_sound = None      # the ringing alarm's own sound (Alarms 2 and 3 may have one)
        self.ringing_n = None
        self.timer_ringing = False     # the ringing is the timer's, not an alarm's
        self.timer_len = 0
        self.outlook = None            # the forecast, for Say the Time (set by the clock)
        self._talk = False             # Say the Time asked for (a button, the page)
        self._chimed = None            # the hour last chimed

    # --- tests from the settings page -----------------------------------------

    def test_alert(self, tier, seconds=TEST_SECONDS):
        if tier not in TEST_EVENTS:
            raise ValueError(tier)
        self._test = (tier, self._clock() + seconds, time.time() + seconds)

    def with_test(self, w):
        """The weather with the test alert in it, while one is running. It
        goes through everything a real alert does: screen, color, effect and
        sound, so the test shows exactly what the real thing would."""
        if self._test is None:
            return w
        tier, until, ends = self._test
        if self._clock() >= until:
            self._test = None
            return w
        from .words import say
        test = {'event': say('a.test', event=TEST_EVENTS[tier]), 'tier': tier, 'test': True, 'name': TEST_EVENTS[tier],
                'ends': datetime.fromtimestamp(ends, timezone.utc).isoformat()}
        base = dict(w) if w else {'status': 'offline'}
        top = max([base.get('highest_tier') or 'none', tier], key=lambda x: screens.TIER_RANK.get(x, 0))
        display = dict(base.get('display') or {}, banner=None)    # the feed's own banner would hide it
        return dict(base, alerts=[test] + list(base.get('alerts') or []), highest_tier=top,
                    alerts_status='ok', display=display)

    def test_alarm(self, cfg):
        """Ring the alarm now: after a short sunrise when the Wake Light is
        one, for TEST_RING seconds."""
        if cfg.get('alarm_light') == 'sunrise':
            now = time.time()
            self._test_sun = (now, now + TEST_SUNRISE)
            self._ring_at = self._clock() + TEST_SUNRISE
        else:
            self.ringing_until = self._clock() + TEST_RING
        self.ringing_sound = None

    def test_color(self, name, seconds=30, rgb=None):
        """Show one backlight color for `seconds`, to compare with the page;
        with `rgb` (0-100 each), as that mix, for the Color Tuner."""
        self._color = (name, self._clock() + seconds)
        self.test_mix = list(rgb) if rgb else None

    def test_picture(self, label, rows, seconds=10):
        """Show one picture big on the screen, from the Pictures card."""
        self._picture = (label, rows, self._clock() + seconds)

    def picture_test(self):
        p = getattr(self, '_picture', None)
        if p and self._clock() < p[2]:
            return p[0], p[1]
        self._picture = None
        return None

    # --- the countdown timer --------------------------------------------------

    def start_timer(self, seconds):
        self._timer_at = self._clock() + max(1, int(seconds))
        self.timer_len = int(seconds)

    def cancel_timer(self):
        self._timer_at = None

    def timer_left(self):
        """Seconds left on a running timer, or None."""
        at = getattr(self, '_timer_at', None)
        return None if at is None else max(0.0, at - self._clock())

    def color_test(self):
        if self._color and self._clock() < self._color[1]:
            return self._color[0]
        self._color = None
        return None

    @property
    def testing(self):
        return self._test is not None or self._ring_at is not None or self._color is not None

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
        said = []
        if cfg.get('alert_speak'):
            from . import voicebank
            full = {(a.get('event'), a.get('tier'), a.get('ends')): a
                    for a in list((w or {}).get('alerts') or []) + list((w or {}).get('local_alerts') or [])}
            for key in sorted(new):
                event, tier, ends = key
                if tier in tiers and event:
                    end = screens.when(ends, now)
                    if end is not None and end <= now.replace(tzinfo=end.tzinfo):
                        end = None                 # an end already past says nothing
                    said.append(('speak', voicebank.spoken_alert(full.get(key) or {'event': event}, end, now, cfg)))
        self._queue([cfg['alert_sound']] * times + said)
        return cfg['alert_sound']

    # --- the hourly chime and the talking clock --------------------------------

    def talk(self):
        """Say the Time, from a button or the page: said on the next tick,
        which has the weather to say."""
        self._talk = True

    def check_chime(self, cfg, now):
        """The hour, at its minute, once, within the Chime Hours, and never
        over an alarm, a snooze or a sound already playing."""
        how = cfg.get('chime') or 'off'
        if how == 'off' or now.minute != 0:
            return None
        key = (now.date().isoformat(), now.hour)
        if self._chimed == key:
            return None
        self._chimed = key
        if not chime_hour(cfg.get('chime_hours') or 'all', now.hour):
            return None
        if self.ringing or self.snoozed or self.timer_ringing:
            return None
        if how == 'say':
            from . import voicebank
            item = [('speak', voicebank.hour_parts(now))]
        elif how == 'count':
            item = [cfg.get('chime_sound') or 'bell'] * (now.hour % 12 or 12)
        else:
            item = [cfg.get('chime_sound') or 'bell']
        self._queue(item)
        return item

    # --- the alarm clock ------------------------------------------------------

    def check_alarm(self, cfg, now):
        """Ring any alarm whose minute and day it is, once a minute-day (two
        alarms at one minute ring once, with the first one's sound)."""
        for a in alarm_slots(cfg):
            h, m = (int(x) for x in a['time'].split(':'))
            if (now.hour, now.minute) == (h, m) and now.weekday() in DAYS.get(a['days'], ()):
                break
        else:
            return False
        key = (now.date().isoformat(), h, m)
        if self._rung == key:
            return False
        self._rung = key
        self.ringing_sound, self.ringing_n = a['sound'], a['n']
        self.timer_ringing = False
        self._ring_len = 60 * (cfg.get('alarm_minutes') or 3)
        self.ringing_until = self._clock() + self._ring_len
        self.snoozes = 0
        return True

    def snooze(self, minutes=9):
        """Quiet the ringing alarm and ring it again in `minutes`, for as long
        as it rang the first time. Answers the wall time it will ring."""
        self.ringing_until = None
        self._repeat = []
        self._looping = False
        self.player.stop()
        self._snooze_at = self._clock() + 60 * minutes
        self.snoozes += 1
        self.snooze_wall = time.time() + 60 * minutes
        return self.snooze_wall

    @property
    def snoozed(self):
        return self._snooze_at is not None

    def sunrise(self, cfg, now):
        """(start, end) in seconds since 1970 while the wake light should be
        brightening toward the next alarm, else None. Only with the alarm on,
        on its days, and Wake Light set to Sunrise."""
        if self._test_sun and time.time() < self._test_sun[1]:
            return self._test_sun
        self._test_sun = None
        if cfg.get('alarm_light') != 'sunrise':
            return None
        lead = timedelta(minutes=int(cfg.get('sunrise_minutes') or 10))
        best = None
        for a in alarm_slots(cfg):
            h, m = (int(x) for x in a['time'].split(':'))
            days = DAYS.get(a['days'], ())
            for ahead in (0, 1):                   # an alarm just after midnight starts the evening before
                ring_at = (now + timedelta(days=ahead)).replace(hour=h, minute=m, second=0, microsecond=0)
                if ring_at.weekday() in days and ring_at - lead <= now < ring_at and (best is None or ring_at < best):
                    best = ring_at
        return ((best - lead).timestamp(), best.timestamp()) if best else None

    def stop(self):
        """Stop Ringing on the page or a button: the alarm (snoozed or not),
        any test, and the speaker."""
        self._test = self._test_sun = self._ring_at = self._color = self._snooze_at = None
        self.ringing_until = None
        self._repeat = []
        self._looping = False
        self.snoozes, self.snooze_wall = 0, None
        self.ringing_sound = self.ringing_n = None
        self.timer_ringing = False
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
        self.check_chime(cfg, now)
        if self._talk:
            self._talk = False
            from . import voicebank
            self._queue([('speak', voicebank.clock_parts(now, w, cfg, self.outlook))])
        t = self._clock()
        if self._ring_at is not None and t >= self._ring_at:          # a wake light test's ring
            self._ring_at = None
            self.ringing_until = t + TEST_RING
        if getattr(self, '_timer_at', None) is not None and t >= self._timer_at:   # the timer ran out
            self._timer_at = None
            self._snooze_at = None
            self.timer_ringing = True
            self.ringing_sound = cfg.get('timer_sound') or None
            self._ring_len = 60
            self.ringing_until = t + 60
        if self._snooze_at is not None and t >= self._snooze_at:      # a snooze is over
            self._snooze_at = None
            self.ringing_until = t + self._ring_len
        if self.ringing_until is not None and t >= self.ringing_until:
            self.ringing_until = None
            self.timer_ringing = False
        if self._looping and not self.ringing:  # it rang its minutes, or was snoozed or stopped
            self._looping = False
            self.player.stop()
        if self.player.playing():
            self._next_at = t + self._gap      # the gap counts from when it ends
            return
        if t < self._next_at:
            return
        sound, use = None, 'alerts'
        if self._repeat:
            sound = self._repeat.pop(0)
        elif self.ringing:
            sound, use = self.ringing_sound or cfg.get('alarm_sound') or 'alarm-clock', 'alarm'
        if sound and use == 'alarm':
            from . import sound as snd
            self._gap = snd.alarm_gap(cfg)
            loop = getattr(self.player, 'play_loop', None)
            why = loop(sound, cfg, self._gap, use='alarm') if loop else 'pin'
            if why is None:
                self._looping = True
                return
            if why != 'pin':                   # no speaker: try again in a moment
                self._next_at = t + GAP
                return
        if isinstance(sound, tuple):          # ('speak', words)
            speak = getattr(self.player, 'speak', None)
            if speak:
                speak(sound[1], cfg)
            self._gap = GAP / 2
            self._next_at = t + self._gap
            return
        if sound:
            if use != 'alarm':
                self._gap = GAP / 2 if sound in ('bell', 'ding-dong') else GAP
            self.player.play(sound, cfg, use=use)
            self._next_at = t + self._gap
