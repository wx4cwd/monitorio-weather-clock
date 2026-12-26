"""The 20x4 screens: every one four rows of twenty, built from the 16x2's."""

import unittest
from datetime import datetime
from unittest import mock

from weatherclock import bigdigits, lcd, pictures, screens, settings, web, wide
from weatherclock import __main__ as clock

NOW = datetime(2026, 12, 26, 14, 5, 37)
W = {'status': 'live', 'alerts': [], 'highest_tier': 'none', 'alerts_status': 'ok',
     'station': {'temperature_f': 38.2, 'humidity': 72, 'dew_point_f': 30, 'wind_mph': 6, 'wind_gust_mph': 14,
                 'wind_dir': 315, 'pressure_in_hg': 30.12, 'feels_like_f': 33}}
WARNING = dict(W, alerts=[{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None}], highest_tier='warning')


def text(rows):
    return [lcd.as_text(r) for r in rows]


class EveryScreen(unittest.TestCase):
    def test_every_layout_and_moment_is_four_rows_of_twenty(self):
        for layout, _ in settings.CHOICES['layout']:
            for weather in (W, WARNING, None):
                for t in range(0, 120, 3):
                    rows, color = wide.frame(NOW, weather, {'layout': layout}, t=t)
                    self.assertEqual([len(r) for r in rows], [20] * 4, (layout, t, rows))

    def test_until_the_time_is_known_the_16x2_frame_is_used(self):
        self.assertIsNone(wide.frame(NOW, W, {}, t=0, time_known=False))

    def test_a_warning_keeps_the_time_on_top_and_wraps_in_whole_words(self):
        long = dict(WARNING, alerts=[{'event': 'Extreme Wind Warning', 'tier': 'warning',
                                      'ends': '2026-12-26T15:45:00'}])
        said = screens.alert_text(long, NOW, screens.DEFAULTS['time_format'])
        self.assertGreater(len(said), 20)                  # too long for one row
        for layout in ('time_date', 'big', 'classic'):
            rows, color = wide.frame(NOW, long, {'layout': layout}, t=0)
            self.assertIn('2:05', rows[0])
            self.assertEqual(' '.join(r.strip() for r in rows[1:]).split(), said.split())
            self.assertEqual(getattr(color, 'tier', None), 'warning')

    def test_the_time_and_date_share_a_screen_with_the_first_weather_screen(self):
        rows, _ = wide.frame(NOW, W, {'layout': 'time_date'}, t=0)
        self.assertEqual(rows[0].strip(), screens.time_text(NOW, screens.DEFAULTS['time_format']))
        self.assertEqual(rows[1].strip(), screens.date_text(NOW, screens.DEFAULTS['date_format']))
        first = screens.weather_screens(W, '', screens.DEFAULTS)[0]
        self.assertEqual([r.strip() for r in rows[2:]], [x.strip() for x in first])

    def test_the_big_digits_sit_on_top_with_the_date_below(self):
        cfg = {'layout': 'big', 'faces': [['big_time', 10]]}
        rows, _ = wide.frame(NOW, W, cfg, t=0)
        top, bottom = screens.big_time(NOW, False, 'rounded', False)
        self.assertEqual(rows[:2], [wide.pad(top), wide.pad(bottom)])
        self.assertEqual(rows[2].strip(), screens.date_text(NOW, screens.DEFAULTS['date_format']))

    def test_a_face_that_shows_the_day_gets_two_readings_not_the_date_again(self):
        cfg = {'layout': 'big', 'faces': [['time_temp', 10]]}
        rows, _ = wide.frame(NOW, W, cfg, t=0)
        self.assertNotIn(screens.date_text(NOW, screens.DEFAULTS['date_format']), ''.join(rows))

    def test_classic_shows_three_readings_at_once(self):
        rows, _ = wide.frame(NOW, W, {'layout': 'classic'}, t=0)
        pages = screens.reading_pages(W, screens.DEFAULTS)
        self.assertEqual([r.strip() for r in rows[1:]], pages[:3])
        self.assertIn(':05:37', rows[0])


class Laid(unittest.TestCase):
    def test_a_16x2_frame_shows_in_the_middle(self):
        rows = wide.grow('A'.ljust(16), 'B'.ljust(16))
        self.assertEqual(rows, [' ' * 20, '  ' + 'A'.ljust(16) + '  ', '  ' + 'B'.ljust(16) + '  ', ' ' * 20])

    def test_pictures_get_slots_on_all_four_rows(self):
        tok = pictures.token('bell')
        rows, glyphs = pictures.place_rows(['', '', '', 'x' + tok], None, [[0] * 8] * 8)
        self.assertLess(ord(rows[3][1]), 8)
        self.assertEqual(glyphs[ord(rows[3][1])], pictures.get('bell'))

    def test_the_alarm_bell_goes_in_the_top_rows_last_free_cell(self):
        rows = [' ' * 20] * 4
        marked = wide.with_mark(rows, dict(screens.DEFAULTS, alarm_on=True))
        self.assertEqual(marked[0][-1], pictures.token('bell'))
        full = ['x' * 20] + rows[1:]
        self.assertEqual(wide.with_mark(full, dict(screens.DEFAULTS, alarm_on=True)), full)

    def test_the_page_draws_four_rows_when_the_clock_has_them(self):
        shown = web.Shown()
        shown.set('', '', 'white', 'rounded', rows=['a' * 20, 'b' * 20, 'c' * 20, 'd' * 20])
        state = shown.get()
        self.assertEqual((len(state['codes']), len(state['codes'][0])), (4, 20))
        self.assertEqual(web.canvas(state['codes']), (10 * 2 + 20 * 25 + 19 * 5, 10 * 2 + 4 * 40 + 3 * 5))
        self.assertEqual(web.canvas([[32] * 16] * 2), web.CANVAS)


class Drawn(unittest.TestCase):
    def test_the_preview_is_a_20x4_when_the_settings_say_so(self):
        d = clock.Display({'screen': 'preview', 'screen_type': 'serlcd', 'serlcd_size': '20x4'})
        self.assertTrue(d.tall)
        self.assertFalse(clock.Display({'screen': 'preview'}).tall)

    def test_a_20x4_serlcd_gets_the_four_rows(self):
        class Screen:
            rows = 4
            glyphs = None

            def __init__(self):
                self.got = []

            def show_rows(self, rows):
                self.got.append(rows)

            def load_glyphs(self, g):
                pass

            def set(self, color):
                pass
        s = Screen()
        with mock.patch('weatherclock.serlcd.open_screen', lambda cfg, glyphs=None: s):
            d = clock.Display({'screen': 'gpio', 'screen_type': 'serlcd', 'serlcd_size': '20x4', 'gpio': {}})
        self.assertTrue(d.tall)
        d.draw('a', 'b', 'white', rows=['1' * 20] * 4, glyphs=bigdigits.glyphs('rounded'))
        self.assertEqual(s.got, [['1' * 20] * 4])


if __name__ == '__main__':
    unittest.main()
