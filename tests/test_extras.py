"""Forecast, sun times, Home Lights, weather pictures and alert end times."""

import unittest
from datetime import datetime, timedelta, timezone

from weatherclock import icons, screens, sources

CST = timezone(timedelta(hours=-6))


def outlook(sky='cloud'):
    return {'sky': sky, 'days': [
        {'date': '2026-12-20', 'sky': 'rain', 'high_f': 61.2, 'low_f': 43.4, 'rain_pct': 40,
         'sunrise': '2026-12-20T06:58', 'sunset': '2026-12-20T16:39'},
        {'date': '2026-12-21', 'sky': 'clear', 'high_f': 58, 'low_f': 40, 'rain_pct': 5,
         'sunrise': '2026-12-21T06:59', 'sunset': '2026-12-21T16:40'},
    ]}


def live():
    return {'ok': True, 'status': 'live', 'alerts': [], 'alerts_status': 'ok',
            'highest_tier': 'none', 'display': {'banner': None},
            'station': {'temperature_f': 55, 'feels_like_f': 55, 'wind_mph': 3, 'wind_from': 'S'}}


def all_screens(now, w, cfg, **kw):
    """Every distinct two-line screen the time_date layout shows in a cycle."""
    seen = []
    for t in range(0, 400):
        a, b, _ = screens.frame(now, w, cfg, t=t, **kw)
        if (a, b) not in seen:
            seen.append((a, b))
    return seen


class Forecast(unittest.TestCase):
    def test_today_and_tomorrow_in_the_morning(self):
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        got = screens.forecast_screens(outlook(), now)
        self.assertEqual(got[0], (icons.char('rain') + ' Today 61°/43°', 'Rain chance 40%'))
        self.assertEqual(got[1], (icons.char('clear') + ' Mon 58°/40°', 'Rain chance 5%'))

    def test_only_tomorrow_after_3_pm(self):
        now = datetime(2026, 12, 20, 15, 0, tzinfo=CST)
        self.assertEqual([s[0][2:5] for s in screens.forecast_screens(outlook(), now)], ['Mon'])

    def test_a_three_digit_high_drops_the_picture_before_a_number(self):
        o = outlook()
        o['days'][0].update(high_f=104, low_f=-12)
        top = screens.forecast_screens(o, datetime(2026, 12, 20, 9, 0, tzinfo=CST))[0][0]
        self.assertLessEqual(len(top), 16)
        self.assertIn('104', top)
        self.assertIn('-12', top)

    def test_no_town_means_no_forecast_pages(self):
        self.assertEqual(screens.forecast_screens(None, datetime(2026, 12, 20, 9, tzinfo=CST)), [])


class Sun(unittest.TestCase):
    def test_today_until_sunset_then_tomorrow(self):
        o = outlook()
        self.assertEqual(screens.sun_screen(o, datetime(2026, 12, 20, 12, tzinfo=CST)),
                         ('Sunrise 6:58 AM', 'Sunset 4:39 PM'))
        self.assertEqual(screens.sun_screen(o, datetime(2026, 12, 20, 17, tzinfo=CST)),
                         ('Sunrise 6:59 AM', 'Sunset 4:40 PM'))

    def test_24_hour_clock(self):
        self.assertEqual(screens.sun_screen(outlook(), datetime(2026, 12, 20, 12, tzinfo=CST), '24h'),
                         ('Sunrise 6:58', 'Sunset 16:39'))


class Lights(unittest.TestCase):
    def test_counts_lights_that_are_on_and_names_the_next_run(self):
        answers = {
            'http://lights/api/endpoints': [
                {'name': 'Porch', 'kind': 'plug', 'state': {'on': True}},
                {'name': 'Lamp', 'kind': 'bulb', 'state': {'on': True}},
                {'name': 'Fan', 'kind': 'fan', 'state': {'on': True}},          # not a light
                {'name': 'Hidden', 'kind': 'bulb', 'hidden': True, 'state': {'on': True}},
                {'name': 'Den', 'kind': 'bulb', 'state': {'on': False}},
                {'name': 'Lamp bulb 1', 'kind': 'bulb', 'fixture_id': 7, 'state': {'on': True}},
            ],
            'http://lights/api/schedules': {'away': False, 'coming': [
                {'what': 'Porch Off', 'at': '2026-12-20T23:00:00-06:00', 'skipped': True},
                {'what': 'Porch On', 'at': '2026-12-20T16:52:00-06:00', 'skipped': False}]},
        }
        got = sources.lights('http://lights/', answers.__getitem__)
        self.assertEqual(got['on'], 2)
        self.assertEqual(got['next']['what'], 'Porch On')          # a skipped run is not next
        sc = screens.lights_screen(got, datetime(2026, 12, 20, 12, tzinfo=CST))
        self.assertEqual(sc, ('Lights: 2 on', '4:52 PM Porch On'))

    def test_no_lights_url_asks_nothing(self):
        self.assertIsNone(sources.choose_lights({}))


class Pictures(unittest.TestCase):
    def test_every_sky_name_has_a_picture_and_eight_rows(self):
        for name in set(sources.SKY.values()) | {'night'}:
            self.assertTrue(icons.char(name), name)
        self.assertEqual(len(icons.GLYPHS), 8)
        for g in icons.GLYPHS:
            self.assertEqual(len(g), 8)
            self.assertTrue(all(0 <= r < 32 for r in g))

    def test_clear_at_night_is_the_moon(self):
        self.assertEqual(sources.sky(0, is_day=False), 'night')
        self.assertEqual(sources.sky(95), 'storm')

    def test_the_big_layout_never_shows_a_picture(self):
        """Its custom characters hold digit pieces: a picture code there would
        draw a piece of a digit."""
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        cfg = dict(screens.DEFAULTS, layout='big')
        for a, b in screens.extra_screens(now, cfg, outlook(), None):
            self.assertFalse(any(ord(c) < 8 for c in (a or '') + (b or '')), (a, b))
        cfg = dict(screens.DEFAULTS, layout='classic')       # the other layouts do get one
        self.assertTrue(any(ord(c) < 8 for a, b in screens.extra_screens(now, cfg, outlook(), None)
                            for c in a or ''))

    def test_the_temperature_screen_carries_the_sky(self):
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        got = all_screens(now, live(), {}, outlook=outlook('cloud'))
        self.assertIn(screens.center(icons.char('cloud') + ' 55°F'), [a for a, b in got])


class Cycle(unittest.TestCase):
    def test_time_date_shows_forecast_sun_and_lights(self):
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        lights = {'on': 0, 'next': None, 'away': False}
        tops = [a.strip() for a, b in all_screens(now, live(), {}, outlook=outlook(), lights=lights)]
        self.assertIn(icons.char('rain') + ' Today 61°/43°', tops)
        self.assertIn('Sunrise 6:58 AM', tops)
        self.assertIn('Lights all off', tops)

    def test_hidden_when_turned_off(self):
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        cfg = {'show_forecast': False, 'show_sun': False}
        tops = [a.strip() for a, b in all_screens(now, live(), cfg, outlook=outlook())]
        self.assertFalse(any('Today' in t or 'Sunrise' in t for t in tops))

    def test_nothing_dated_while_the_time_is_unknown(self):
        now = datetime(2026, 12, 20, 9, 0, tzinfo=CST)
        for a, b in all_screens(now, live(), {}, outlook=outlook(), time_known=False):
            self.assertNotIn('Today', a)
            self.assertNotIn('Sunrise', a)


class AlertEnds(unittest.TestCase):
    def alert(self, tier, ends):
        w = live()
        w.update(alerts=[{'event': 'Tornado Warning', 'tier': tier, 'ends': ends}], highest_tier=tier)
        return w

    def test_until_a_time_today(self):
        now = datetime(2026, 12, 20, 15, 0, tzinfo=CST)
        self.assertEqual(screens.alert_text(self.alert('warning', '2026-12-20T16:45:00-06:00'), now),
                         'Tornado Warning until 4:45 PM')

    def test_another_day_names_the_day(self):
        now = datetime(2026, 12, 20, 15, 0, tzinfo=CST)
        self.assertEqual(screens.alert_text(self.alert('watch', '2026-12-21T06:00:00-06:00'), now),
                         'Tornado Warning until Mon 6:00 AM')

    def test_an_end_already_past_is_left_off(self):
        now = datetime(2026, 12, 20, 17, 0, tzinfo=CST)
        self.assertEqual(screens.alert_text(self.alert('warning', '2026-12-20T16:45:00-06:00'), now),
                         'Tornado Warning')

    def test_a_watch_scrolls_its_whole_text_on_its_screen(self):
        now = datetime(2026, 12, 20, 15, 0, tzinfo=CST)
        w = self.alert('watch', '2026-12-20T21:00:00-06:00')
        text = 'Tornado Warning until 9:00 PM'
        seen = ''.join(b for a, b in all_screens(now, w, {}, outlook=outlook()) if a.strip() == 'Alert')
        for word in text.split():
            self.assertIn(word, seen)


if __name__ == '__main__':
    unittest.main()


class TemperaturePicture(unittest.TestCase):
    def test_the_picture_fits_by_shortening_feels(self):
        w = {'status': 'live', 'station': {'temperature_f': 57, 'feels_like_f': 54}}
        top = screens.weather_screens(w, icons.char('clear'))[0][0]
        self.assertEqual(top, icons.char('clear') + ' 57°F feels 54°')

    def test_no_room_keeps_the_reading_and_drops_the_picture(self):
        w = {'status': 'live', 'station': {'temperature_f': -15, 'feels_like_f': -32}}
        top = screens.weather_screens(w, icons.char('snow'))[0][0]
        self.assertEqual(top, '-15°F feels -32°')
