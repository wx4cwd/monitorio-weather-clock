"""The backlight: colors per screen, brightness, night dimming, effects, and
the process that dims the pins."""

import io
import time
import unittest
from datetime import datetime, timedelta, timezone

from weatherclock import glow, lcd, light, ring, screens, settings

CST = timezone(timedelta(hours=-6))
NOON = datetime(2026, 12, 21, 12, 0, tzinfo=CST)
NIGHT = datetime(2026, 12, 21, 23, 30, tzinfo=CST)


def live(tier='none', alerts=()):
    return {'ok': True, 'status': 'live', 'alerts': list(alerts), 'alerts_status': 'ok', 'highest_tier': tier,
            'station': {'temp_f': 46, 'humidity': 60}, 'display': {}}


def cfg(**kw):
    return dict(screens.DEFAULTS, **kw)


class Colors(unittest.TestCase):
    def kinds_and_colors(self, c, w=None):
        seen = {}
        for i in range(400):
            l1, l2, kind = screens._time_date(NOON, w or live(), c, i * 0.5, 'none')
            seen.setdefault(kind, set()).add(str(screens.pick_light(NOON, 'none', kind, c)))
        return seen

    def test_each_kind_of_screen_takes_its_own_color(self):
        seen = self.kinds_and_colors(cfg(calm_color='warm', color_weather='blue', show_moon=True,
                                         color_forecast='purple'))
        self.assertEqual(seen, {'clock': {'warm'}, 'weather': {'blue'}, 'forecast': {'purple'}})

    def test_same_as_clock_follows_the_clock(self):
        seen = self.kinds_and_colors(cfg(calm_color='green', show_moon=True))
        self.assertEqual(set().union(*seen.values()), {'green'})

    def test_color_cycle_is_an_effect_with_its_speed(self):
        got = light.make('cycle', cfg(cycle_seconds=60))
        self.assertEqual((got.effect, got.spec['period']), ('cycle', 60.0))


class Brightness(unittest.TestCase):
    def test_brightness_dims_calm_colors_and_never_an_alert(self):
        c = cfg(brightness=25)
        self.assertEqual(screens.pick_light(NOON, 'none', 'clock', c).level, 0.25)
        self.assertEqual(screens.pick_light(NOON, 'warning', 'clock', c).level, 1.0)
        self.assertEqual(screens.pick_light(NOON, 'advisory', 'clock', c).level, 0.25)   # no emergency

    def test_night_hours_dim_or_turn_off_and_alerts_stay_bright(self):
        c = cfg(night_off='22:00', night_on='6:00', brightness=75)
        self.assertEqual(str(screens.pick_light(NIGHT, 'none', 'clock', c)), 'off')
        dim = screens.pick_light(NIGHT, 'none', 'clock', dict(c, night_level=10))
        self.assertEqual((str(dim), dim.level), ('white', 0.1))
        warn = screens.pick_light(NIGHT, 'warning', 'clock', dict(c, night_level=10))
        self.assertEqual((str(warn), warn.level), ('red', 1.0))
        self.assertEqual(str(screens.pick_light(NIGHT, 'advisory', 'clock', c)), 'off')

    def test_never_brighter_at_night_than_by_day(self):
        c = cfg(night_off='22:00', night_on='6:00', brightness=25, night_level=50)
        self.assertEqual(screens.pick_light(NIGHT, 'none', 'clock', c).level, 0.25)


class Effects(unittest.TestCase):
    def test_each_alert_level_has_its_own_effect_and_timing(self):
        c = cfg(effect_watch='breathe', breathe_seconds=2, effect_warning='flash', flash_on=0.25, flash_off=1)
        watch = screens.pick_light(NOON, 'watch', 'clock', c)
        self.assertEqual((str(watch), watch.effect, watch.spec['period']), ('yellow', 'breathe', 2.0))
        warn = screens.pick_light(NOON, 'warning', 'clock', c)
        self.assertEqual((warn.effect, warn.spec['on'], warn.spec['off']), ('flash', 0.25, 1.0))

    def test_fade_is_instant_when_asked(self):
        self.assertEqual(light.make('white', cfg(change_effect='fade', fade_seconds=2)).spec['fade'], 2.0)
        self.assertEqual(light.make('white', cfg(change_effect='instant')).spec['fade'], 0.0)

    def test_flash_keeps_its_on_and_off_times(self):
        spec = light.make('red', cfg(flash_on=0.25, flash_off=1), effect='flash').spec
        on = [glow.wave(spec, t, 0)[0] > 0 for t in (0.1, 0.3, 1.2, 1.3)]
        self.assertEqual(on, [True, False, False, True])

    def test_breathe_goes_dim_and_bright_once_a_period(self):
        spec = light.make('white', cfg(breathe_seconds=2), effect='breathe').spec
        on = lambda t: glow.duties(glow.wave(spec, t, 0))[0]           # the share of time the LED is on
        self.assertGreaterEqual(on(0), 0.10)                             # down to 10% of full, never dark
        self.assertLess(on(0), 0.15)
        self.assertGreater(on(1), 0.99)
        self.assertGreaterEqual(min(on(t / 100) for t in range(400)), 0.10)

    def test_a_change_fades_from_what_was_showing(self):
        g = glow.Glow()
        g.take(light.make('white', cfg(change_effect='instant')).spec, 0)
        g.at(0, 0)
        g.take(light.make('off', cfg(change_effect='fade', fade_seconds=1)).spec, 10)
        self.assertEqual(g.at(10, 0), tuple(light.RGB['white']))
        mid = g.at(10.5, 0)[0]
        self.assertTrue(0.3 < mid < 0.7, mid)
        self.assertEqual(g.at(11.1, 0), (0, 0, 0))


class WakeLight(unittest.TestCase):
    def test_sunrise_brightens_from_dark_red_to_warm_white(self):
        spec = light.sunrise({}, 1000, 1600).spec
        r0, g0, b0 = glow.wave(spec, 0, 1000)
        r1, g1, b1 = glow.wave(spec, 0, 1600)
        self.assertLess(r0, 0.05)
        self.assertGreater(r1, 0.99)
        self.assertGreater(g1, 0.5)
        self.assertLess(glow.wave(spec, 0, 1300)[0], r1)

    def test_it_starts_its_minutes_before_the_alarm_on_alarm_days(self):
        bell = ring.Ring(None)
        c = cfg(alarm_on=True, alarm_time='6:30', alarm_days='weekdays', alarm_light='sunrise', sunrise_minutes=15)
        mon = datetime(2026, 12, 21, 6, 20, tzinfo=CST)
        start, end = bell.sunrise(c, mon)
        self.assertEqual(end - start, 900)
        self.assertIsNone(bell.sunrise(c, mon.replace(hour=6, minute=10)))
        self.assertIsNone(bell.sunrise(c, mon + timedelta(days=5)))            # Saturday
        self.assertIsNone(bell.sunrise(dict(c, alarm_light='flash'), mon))
        late = dict(c, alarm_time='0:05', alarm_days='every')
        self.assertIsNotNone(bell.sunrise(late, datetime(2026, 12, 21, 23, 55, tzinfo=CST)))

    def test_the_ringing_light_is_its_own_setting(self):
        from weatherclock import alarmui
        self.assertEqual(alarmui.ringing(NOON, cfg(), 0)[2].effect, 'flash')            # the default
        self.assertEqual(str(alarmui.ringing(NOON, cfg(alarm_ring_light='full', alarm_ring_color='red'), 0)[2]), 'red')
        self.assertEqual(alarmui.ringing(NOON, cfg(alarm_ring_light='pulse'), 0)[2].effect, 'breathe')


class FakeTime:
    """A clock that moves only when slept on or read, so pin timing is exact
    however busy the computer running the test is."""

    def __init__(self):
        self.t = 0.0

    def clock(self):
        self.t += 0.000002
        return self.t

    def sleep(self, d):
        self.t += max(0.0, d)


class Pins:
    def __init__(self, clock=time.perf_counter):
        self.log, self.clock = [], clock

    def set(self, on):
        self.log.append((self.clock(), tuple(on)))


class Dimming(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTime()
        real, glow.time.sleep = glow.time.sleep, self.fake.sleep
        self.addCleanup(setattr, glow.time, 'sleep', real)

    def test_half_brightness_lights_each_pin_its_gamma_share_of_the_time(self):
        pins, g = Pins(self.fake.clock), glow.Glow()
        spec = light.make('white', cfg(change_effect='instant'), level=0.5).spec
        glow.run(pins, g, [spec], cycles=60, clock=self.fake.clock)
        on = sum(b - a for (a, s), (b, _) in zip(pins.log, pins.log[1:]) if s[0])
        total = pins.log[-1][0] - pins.log[0][0]
        want = glow.MIN_DUTY + (1 - glow.MIN_DUTY) * 0.5 ** glow.GAMMA
        self.assertAlmostEqual(on / total, want, delta=0.01)

    def test_a_dim_light_never_pulses_shorter_than_the_pins_can_keep_steady(self):
        # 10% after gamma is a 30 us pulse, about one pin write: it flickered.
        for level in (0.01, 0.1, 0.2):
            d = glow.duties((level, level, level))[0]
            self.assertGreaterEqual(d * (1 / glow.HZ), 0.0001)            # 100 us
        self.assertEqual(glow.duties((0, 0, 0)), [0.0, 0.0, 0.0])        # off stays off
        self.assertLess(glow.duties((0.1,) * 3)[0], glow.duties((0.2,) * 3)[0])   # and still in order

    def test_full_and_off_are_held_without_pulsing(self):
        for level, want in ((1.0, (True,) * 3), (0.0, (False,) * 3)):
            pins = Pins(self.fake.clock)
            full = dict(light.make('white', cfg(change_effect='instant'), level=level).spec, rgb=[1, 1, 1])
            glow.run(pins, glow.Glow(), [full],
                     cycles=3, clock=self.fake.clock)
            self.assertEqual({s for _, s in pins.log}, {want})


class Proc:
    def __init__(self, *a, **kw):
        self.stdin = io.StringIO()
        self.stdin.close = lambda: None
        self.dead = False

    def poll(self):
        return 1 if self.dead else None


class Process(unittest.TestCase):
    def test_sends_a_change_once_and_restarts_a_process_that_ended(self):
        made, now = [], [0.0]
        def popen(*a, **kw):
            made.append(Proc())
            return made[-1]
        b = glow.GlowBacklight('PA3', 'PA0', 'PA1', True, popen=popen, clock=lambda: now[0])
        red = light.make('red', cfg())
        b.set(red)
        b.set(red)
        self.assertEqual(made[0].stdin.getvalue().count('\n'), 1)
        made[0].dead = True
        now[0] = 2
        b.set(red)
        self.assertEqual(len(made), 1)                 # not more than every 5 seconds
        now[0] = 6
        b.set(red)
        self.assertEqual((len(made), made[1].stdin.getvalue().count('\n')), (2, 1))

    def test_on_off_pins_never_turn_a_calm_color_into_an_alert_color(self):
        class Out:
            def __init__(self):
                self.v = {}

            def set(self, p, v):
                self.v[p] = v
        out = Out()
        b = lcd.RgbBacklight('R', 'G', 'B', out=out)
        b.set(light.make('warm', cfg()))
        self.assertEqual(out.v, {'R': True, 'G': True, 'B': True})
        b.set(light.make('purple', cfg()))
        self.assertEqual(out.v, {'R': False, 'G': False, 'B': True})


class Saving(unittest.TestCase):
    def test_the_light_settings_save_and_nothing_else_does(self):
        got = settings.clean({'calm_color': 'warm', 'color_weather': 'same', 'brightness': '50', 'night_level': '10',
                              'effect_watch': 'breathe', 'flash_on': '0.25', 'fade_seconds': '2',
                              'alarm_light': 'sunrise', 'sunrise_minutes': '15'})
        self.assertEqual(got, {'calm_color': 'warm', 'color_weather': 'same', 'brightness': 50, 'night_level': 10,
                               'effect_watch': 'breathe', 'flash_on': 0.25, 'fade_seconds': 2,
                               'alarm_light': 'sunrise', 'sunrise_minutes': 15})
        self.assertEqual(settings.clean({'calm_color': 'red', 'effect_watch': 'strobe', 'brightness': '0'}), {})


if __name__ == '__main__':
    unittest.main()


class ColorBalance(unittest.TestCase):
    def test_turning_one_led_down_tints_every_color_including_cycle_and_sunrise(self):
        c = cfg(balance_green=80, change_effect='instant')
        self.assertAlmostEqual(glow.wave(light.make('white', c).spec, 0, 0)[1], light.RGB['white'][1] * 0.8)
        warm = glow.wave(light.make('warm', c).spec, 0, 0)
        self.assertAlmostEqual(warm[1], light.RGB['warm'][1] * 0.8)
        cyc = glow.wave(light.make('cycle', c).spec, 10, 0)              # a third of the way: green
        self.assertAlmostEqual(cyc[1], 0.8)
        sun = glow.wave(light.sunrise(c, 0, 100).spec, 0, 100)
        self.assertAlmostEqual(sun[1], 0.75 * 0.8)

    def test_all_at_100_changes_nothing(self):
        self.assertNotIn('balance', light.make('white', cfg()).spec)

    def test_balance_saves(self):
        self.assertEqual(settings.clean({'balance_red': '85', 'balance_blue': '7'}), {'balance_red': 85})

    def test_show_on_clock_holds_one_color_then_lets_go(self):
        class Quiet:
            def stop(self):
                pass
        t = [0.0]
        bell = ring.Ring(Quiet(), clock=lambda: t[0])
        bell.test_color('warm')
        self.assertEqual(bell.color_test(), 'warm')
        t[0] = 31
        self.assertIsNone(bell.color_test())
        bell.test_color('purple')
        bell.stop()                                                      # Stop on the page ends it too
        self.assertIsNone(bell.color_test())


class ColorTuner(unittest.TestCase):
    def test_a_fresh_clock_starts_with_the_mixes_tuned_on_the_real_backlight(self):
        tuned = {'white': [100, 80, 100], 'warm': [100, 75, 65], 'blue': [0, 65, 100],
                 'purple': [65, 0, 100], 'orange': [100, 35, 0], 'yellow': [100, 65, 0],
                 'cyan': [0, 72, 100]}
        fresh = cfg(change_effect='instant')
        for name, rgb in tuned.items():
            self.assertEqual(light.make(name, fresh).spec['rgb'], [v / 100 for v in rgb], name)
            # and a clock that saved the same mix looks exactly the same
            self.assertEqual(light.make(name, cfg(color_mix={name: rgb})).spec['rgb'],
                             light.make(name, fresh).spec['rgb'], name)

    def test_each_color_keeps_its_own_mix(self):
        c = cfg(color_mix={'purple': [60, 0, 90]}, change_effect='instant')
        self.assertEqual(light.make('purple', c).spec['rgb'], [0.6, 0.0, 0.9])
        self.assertEqual(light.make('warm', c).spec['rgb'], list(light.RGB['warm']))   # others untouched

    def test_an_alert_color_can_be_tuned_too_and_balance_still_applies_on_top(self):
        c = cfg(color_mix={'orange': [100, 20, 0]}, balance_green=50, change_effect='instant')
        self.assertEqual(glow.wave(light.make('orange', c).spec, 0, 0), (1.0, 0.1, 0.0))

    def test_only_real_mixes_are_kept(self):
        got = light.clean_mix({'purple': [60, 0, 90], 'plaid': [1, 2, 3], 'red': [0, 0, 0], 'blue': [0, 0, 101],
                               'green': ['10', 90, '0']})
        self.assertEqual(got, {'purple': [60, 0, 90], 'green': [10, 90, 0]})
        self.assertIsNone(light.clean_mix('not json'))
        self.assertEqual(settings.clean({'color_mix': '{"warm": [100, 60, 30]}'}), {'color_mix': {'warm': [100, 60, 30]}})

    def test_the_mix_being_dragged_shows_on_the_clock(self):
        bell = ring.Ring(None)
        bell.test_color('purple', rgb=[50, 0, 100])
        self.assertEqual((bell.color_test(), bell.test_mix), ('purple', [50, 0, 100]))
        bell.test_color('white')
        self.assertIsNone(bell.test_mix)
