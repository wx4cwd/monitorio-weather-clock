import unittest
from datetime import datetime

from weatherclock import lcd, screens, weather

STATION = {
    'observed_at': '2026-12-20T06:56:15.000Z', 'age_seconds': 8,
    'temperature_f': 29, 'feels_like_f': 22, 'humidity_pct': 90.5,
    'dew_point_f': 26.6, 'wind_mph': 6.2, 'wind_gust_mph': 12.4,
    'wind_from': 'NE', 'pressure_in_hg': 30.106, 'pressure_trend': 'falling',
    'rain_today_in': 0, 'rain_rate_in_hr': 0,
}


def feed(tier='none', status='live', alerts_status='ok', banner=None):
    alerts = [] if tier == 'none' else [{'event': 'Severe Thunderstorm Warning', 'tier': tier}]
    return {'ok': True, 'status': status, 'station': dict(STATION),
            'alerts': alerts, 'alerts_status': alerts_status, 'highest_tier': tier,
            'display': {'banner': banner}}


NOON = datetime(2026, 12, 20, 12, 56)


class ClockLine(unittest.TestCase):
    def test_every_minute_of_a_long_day_fits(self):
        for h in range(24):
            for m in (0, 9, 59):
                for d in (datetime(2026, 12, 20, h, m), datetime(2026, 9, 3, h, m)):
                    self.assertEqual(len(screens.clock_line(d)), 16, d)
                    self.assertEqual(len(screens.clock_line(d, True)), 16, d)

    def test_reads_like_a_clock(self):
        self.assertEqual(screens.clock_line(NOON), 'Sun 12/20 12:56p')
        self.assertEqual(screens.clock_line(datetime(2026, 1, 5, 0, 7)), 'Mon 1/5   12:07a')


class Frames(unittest.TestCase):
    def all_lines(self, w, seconds=120, **cfg):
        out = set()
        for tenth in range(seconds * 10):
            l1, l2, c = screens.frame(NOON, w, cfg, t=tenth / 10)
            self.assertEqual(len(l1), 16)
            self.assertEqual(len(l2), 16)
            out.add((l2.strip(), c))
        return out

    def test_calm_day_shows_every_reading_in_the_calm_color(self):
        seen = self.all_lines(feed())
        lines = {l for l, _ in seen}
        self.assertIn('29°F feels 22°', lines)
        self.assertIn('Wind NE 6 g12', lines)
        self.assertIn('Hum 91% Dew 27°', lines)
        self.assertIn('Rain 0.00"', lines)
        self.assertIn('30.11 falling', lines)
        self.assertEqual({c for _, c in seen}, {'white'})

    def test_colors_by_tier(self):
        self.assertEqual({c for _, c in self.all_lines(feed('advisory'))}, {'cyan'})
        self.assertEqual({c for _, c in self.all_lines(feed('watch'))}, {'yellow'})
        self.assertEqual({c for _, c in self.all_lines(feed('warning'))}, {'red'})
        self.assertEqual({c for _, c in self.all_lines(feed('emergency'))}, {'red', 'off'})

    def test_not_asking_is_never_the_calm_color(self):
        # The point of the whole box: "nothing on the screen" must only ever
        # mean somebody asked and the answer was none.
        for w in (None, feed(alerts_status='unavailable')):
            colors = {c for _, c in self.all_lines(w)}
            self.assertEqual(colors, {'magenta'}, w)
        lines = {l for l, _ in self.all_lines(feed(alerts_status='unavailable'))}
        self.assertIn('No alert check', lines)
        self.assertEqual({l for l, _ in self.all_lines(None)}, {'Weather offline'})

    def test_a_warning_owns_line_two(self):
        w = feed('warning', banner='Severe Thunderstorm Warning · until 3:45 PM')
        lines = {l for l, _ in self.all_lines(w)}
        self.assertFalse(any(l.startswith('29°F') for l in lines))
        self.assertTrue(any('Severe' in l for l in lines))

    def test_a_watch_takes_turns_with_the_readings(self):
        w = feed('watch', banner='Tornado Watch · until 9 PM')
        lines = {l for l, _ in self.all_lines(w)}
        self.assertIn('Tornado Watch ·', lines)
        self.assertIn('29°F feels 22°', lines)

    def test_station_down_and_stale(self):
        self.assertEqual({l for l, _ in self.all_lines(feed(status='down'))}, {'Station offline'})
        lines = {l for l, _ in self.all_lines(feed(status='stale'))}
        self.assertIn('Old: 0 min', lines)

    def test_night_turns_the_light_off_except_for_a_watch_or_worse(self):
        night = dict(night_off='22:00', night_on='06:00')
        late = datetime(2026, 12, 20, 23, 30)
        self.assertEqual(screens.frame(late, feed(), night, t=0)[2], 'off')
        self.assertEqual(screens.frame(late, feed('advisory'), night, t=0)[2], 'off')
        self.assertEqual(screens.frame(late, feed('watch'), night, t=0)[2], 'yellow')
        self.assertEqual(screens.frame(NOON, feed(), night, t=0)[2], 'white')

    def test_under_one_mph_is_calm_whatever_the_gust(self):
        w = feed()
        w['station'].update(wind_mph=0.4, wind_gust_mph=1.1)
        self.assertIn('Wind calm', {l for l, _ in self.all_lines(w)})

    def test_missing_readings_are_left_out_not_zero(self):
        w = feed()
        for k in ('wind_mph', 'rain_today_in', 'pressure_in_hg'):
            w['station'][k] = None
        lines = {l for l, _ in self.all_lines(w)}
        self.assertFalse(any(l.startswith(('Wind', 'Rain', '30.')) for l in lines))


class Encoding(unittest.TestCase):
    def test_degree_and_unknowns_keep_the_length(self):
        self.assertEqual(lcd.encode('29°F'), bytes([50, 57, 0xDF, 70]))
        self.assertEqual(lcd.encode('a·b'), b'a?b')

    def test_pin_names(self):
        self.assertEqual(lcd.parse_pin('PA7'), ('/dev/gpiochip0', 7))
        self.assertEqual(lcd.parse_pin('PG6'), ('/dev/gpiochip0', 198))
        self.assertEqual(lcd.parse_pin('PL10'), ('/dev/gpiochip1', 10))
        self.assertEqual(lcd.parse_pin('0:12'), ('/dev/gpiochip0', 12))

    def test_only_a_changed_line_is_written(self):
        sent = []

        class Bus:
            def nibble(self, n, rs):
                sent.append((n, rs))

        s = lcd.Hd44780(Bus())
        s.show('a' * 16, 'b' * 16)
        sent.clear()
        s.show('a' * 16, 'c' * 16)
        # one "go to line 2" command plus 16 characters, two nibbles each
        self.assertEqual(len(sent), 2 * 17)
        self.assertEqual(sent[0], (0xC, 0))

    def test_i2c_pulses_enable_and_keeps_the_backpack_light_on(self):
        out = []
        b = lcd.I2cBus(writer=out.append)
        b.nibble(0xA, 1)
        self.assertEqual(out, [0xA0 | 0x08 | 0x04 | 1, 0xA0 | 0x08 | 1])


class SelfRepair(unittest.TestCase):
    def screen(self):
        sent, now = [], [0.0]

        class Bus:
            eight_bit = True

            def byte(self, b, rs):
                sent.append((b, rs))

        s = lcd.Hd44780(Bus(), rewrite_every=5, remode_every=60, clock=lambda: now[0])
        return s, sent, now

    def test_unchanged_lines_are_rewritten_every_few_seconds(self):
        s, sent, now = self.screen()
        s.show('a' * 16, 'b' * 16)
        sent.clear()
        now[0] = 1
        s.show('a' * 16, 'b' * 16)
        self.assertEqual(sent, [])              # nothing new, nothing sent
        now[0] = 5
        s.show('a' * 16, 'b' * 16)
        self.assertEqual(len(sent), 2 * 17)     # both lines again, a scramble cleared

    def test_mode_is_resent_without_clearing(self):
        s, sent, now = self.screen()
        s.show('a' * 16, 'b' * 16)
        sent.clear()
        now[0] = 60
        s.show('a' * 16, 'b' * 16)
        commands = [b for b, rs in sent if rs == 0]
        self.assertEqual(commands[:3], [0x38, 0x0C, 0x06])
        self.assertNotIn(0x01, commands)        # a clear would blink the screen


class EightBit(unittest.TestCase):
    def test_monitor_io_wiring_sends_whole_bytes(self):
        sets = []

        class Out:
            def set(self, name, v):
                sets.append((name, v))

        bus = lcd.GpioBus('PC7', 'PA2', 'PA20', 'PG9', 'PG6', 'PG7',
                          'PA7', 'PA8', 'PA9', 'PA10', out=Out())
        self.assertTrue(bus.eight_bit)
        bus.byte(0b10100101, 1)
        data = dict(sets[1:9])
        self.assertEqual([data[p] for p in ('PA7', 'PA8', 'PA9', 'PA10',
                                            'PA20', 'PG9', 'PG6', 'PG7')],
                         [1, 0, 1, 0, 0, 1, 0, 1])
        self.assertEqual(sets[0], ('PC7', 1))
        self.assertEqual(sets[-2:], [('PA2', 1), ('PA2', 0)])

    def test_eight_bit_start_up_says_eight_bit(self):
        sent = []

        class Bus:
            eight_bit = True

            def byte(self, b, rs):
                sent.append(b)

        lcd.Hd44780(Bus())
        self.assertEqual(sent[:4], [0x30, 0x30, 0x30, 0x38])

    def test_example_settings_load(self):
        import json, os
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cfg = json.load(open(os.path.join(here, 'deploy', 'weather-clock.example.json')))
        for name in list(cfg['gpio'].values()) + [cfg['backlight'][c] for c in ('red', 'green', 'blue')]:
            lcd.parse_pin(name)


class FeedReader(unittest.TestCase):
    def test_an_old_answer_expires_instead_of_staying_all_clear(self):
        now = [0.0]
        answers = [feed()]

        def fetcher(url):
            if not answers:
                raise OSError('no network')
            return answers.pop()

        f = weather.Feed(every=60, give_up=300, fetcher=fetcher, clock=lambda: now[0])
        f.poll()
        self.assertIsNotNone(f.current())
        for minute in range(1, 7):
            now[0] = minute * 60
            f.poll()
        self.assertEqual(f.error, 'no network')
        self.assertIsNone(f.current())


if __name__ == '__main__':
    unittest.main()
