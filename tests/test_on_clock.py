"""Alert colors, and Test on the Clock: a pretend alert or alarm on the real
screen, with its color, effect and sound."""

import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from weatherclock import ring, screens, settings, web

CST = timezone(timedelta(hours=-6))
NOON = datetime(2026, 12, 21, 12, 0, tzinfo=CST)


def live():
    return {'ok': True, 'status': 'live', 'alerts': [], 'alerts_status': 'ok', 'highest_tier': 'none',
            'station': {'temp_f': 46, 'humidity': 60}, 'display': {}}


class Speaker:
    def __init__(self):
        self.played = []

    def playing(self):
        return False

    def play(self, sid, cfg, steps=None, use="alerts"):
        self.played.append(sid)

    def stop(self):
        self.played.append('stop')


class AlertColors(unittest.TestCase):
    def test_each_alert_level_takes_the_color_picked_for_it(self):
        cfg = dict(screens.DEFAULTS, color_warning='orange', color_watch='blue', color_unknown='white')
        for tier, want in (('warning', 'orange'), ('watch', 'blue'), ('emergency', 'red'), ('unknown', 'white')):
            got = screens.pick_light(NOON, tier, 'clock', cfg)
            self.assertEqual((str(got), got.tier), (want, tier))
        self.assertIsNone(screens.pick_light(NOON, 'none', 'clock', cfg).tier)

    def test_the_wake_light_gives_way_to_an_alert_whatever_its_color(self):
        cfg = dict(screens.DEFAULTS, color_warning='white')
        frame = screens.frame(NOON, dict(live(), highest_tier='warning',
                              alerts=[{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None}]), cfg, t=0)
        self.assertEqual((str(frame[2]), frame[2].tier), ('white', 'warning'))   # the main loop reads .tier

    def test_alert_colors_save(self):
        self.assertEqual(settings.clean({'color_warning': 'orange', 'color_watch': 'nope'}),
                         {'color_warning': 'orange'})


class TestAlert(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]
        self.speaker = Speaker()
        self.bell = ring.Ring(self.speaker, clock=lambda: self.t[0])
        self.cfg = dict(screens.DEFAULTS, sound_out='usb')

    def test_a_test_alert_shows_marked_test_and_ends_by_itself(self):
        self.bell.test_alert('warning')
        w = self.bell.with_test(live())
        l1, l2, color = screens.frame(NOON, w, self.cfg, t=0)
        self.assertEqual(str(color), 'red')
        self.assertIn('Test', l2)
        self.t[0] = ring.TEST_SECONDS + 1
        self.assertEqual(self.bell.with_test(live())['alerts'], [])

    def test_it_sounds_as_the_real_one_would(self):
        self.bell.tick(live(), self.cfg, NOON)                         # the clock has started
        self.bell.test_alert('watch')
        self.bell.tick(self.bell.with_test(live()), self.cfg, NOON)
        self.assertEqual(self.speaker.played, [])                      # watches are quiet by default
        self.bell.test_alert('warning')
        self.t[0] += 2
        self.bell.tick(self.bell.with_test(live()), self.cfg, NOON)
        self.assertEqual(self.speaker.played, ['weather-radio'])

    def test_it_shows_over_the_feeds_own_banner_and_with_the_weather_offline(self):
        self.bell.test_alert('advisory')
        w = self.bell.with_test(dict(live(), display={'banner': 'Something else'}))
        self.assertTrue(screens.alert_text(w).startswith('Test Wind Advisory'))
        self.assertEqual(screens.tier_of(self.bell.with_test(None)), 'advisory')

    def test_stop_ends_a_test(self):
        self.bell.test_alert('emergency')
        self.bell.stop()
        self.assertEqual(self.bell.with_test(live())['alerts'], [])

    def test_a_test_alarm_rings_now_after_a_short_sunrise_if_that_is_the_wake_light(self):
        self.bell.test_alarm(self.cfg)
        self.assertTrue(self.bell.ringing)
        self.bell.stop()
        self.bell.test_alarm(dict(self.cfg, alarm_light='sunrise'))
        self.assertFalse(self.bell.ringing)
        self.assertIsNotNone(self.bell.sunrise(self.cfg, NOON))       # even with the alarm off
        self.t[0] = ring.TEST_SUNRISE
        self.bell.tick(None, self.cfg, NOON)
        self.assertTrue(self.bell.ringing)


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({}, os.path.join(self.dir.name, 'settings.json'))
        self.bell = ring.Ring(Speaker())
        self.srv = web.serve(self.live, web.Shown(), port=0, host='127.0.0.1', player=Speaker(), ring=self.bell)
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def post(self, path, form):
        req = urllib.request.Request(self.base + path, urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_the_test_buttons_reach_the_clock(self):
        self.assertEqual(self.post('/test/alert', {'tier': 'emergency'}), 200)
        self.assertEqual(self.bell.with_test(live())['highest_tier'], 'emergency')
        self.assertEqual(self.post('/test/alert', {'tier': 'tornado'}), 400)
        self.assertEqual(self.post('/test/alarm', {}), 200)
        self.assertTrue(self.bell.ringing)
        self.assertEqual(self.post('/sound/stop', {}), 200)
        self.assertFalse(self.bell.ringing or self.bell.testing)

    def test_show_on_clock_puts_the_color_up_and_stop_takes_it_down(self):
        self.assertEqual(self.post('/test/color', {'name': 'warm'}), 200)
        self.assertEqual(self.bell.color_test(), 'warm')
        self.assertEqual(self.post('/test/color', {'name': 'plaid'}), 400)
        self.assertEqual(self.post('/test/color', {'name': 'purple', 'rgb': '55,0,95'}), 200)
        self.assertEqual(self.bell.test_mix, [55, 0, 95])
        self.assertEqual(self.post('/test/color', {'name': 'purple', 'rgb': '55,0'}), 400)
        self.assertEqual(self.post('/sound/stop', {}), 200)
        self.assertIsNone(self.bell.color_test())

    def test_every_sound_can_be_played_on_the_clock(self):
        page = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('data-clock="double-burst"', page)
        self.assertEqual(page.count('data-test-alert="warning"'), 3)    # Alert Colors, Alerts, Alert Sound
        self.assertIn('id="test-alarm"', page)
        self.assertIn('id="tuner"', page)
        self.assertIn('data-tune="warm"', page)


if __name__ == '__main__':
    unittest.main()
