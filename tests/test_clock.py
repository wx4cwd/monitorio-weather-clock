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
        cfg.setdefault('faces', [['classic', 1]])
        cfg.setdefault('layout', 'classic')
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
        emergency = {(c, c.effect) for _, c in self.all_lines(feed('emergency'))}
        self.assertEqual(emergency, {('red', 'flash')})          # the backlight flashes it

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
        night = dict(night_off='22:00', night_on='06:00', faces=[['classic', 1]], layout='classic')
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
        self.assertEqual(lcd.encode('a·b'), bytes([97, 0xA5, 98]))
        self.assertEqual(lcd.encode('a—b'), b'a?b')
        self.assertEqual(lcd.encode('\x00\x07█'), bytes([0, 7, 0xFF]))

    def test_custom_characters_are_loaded_and_resent(self):
        from weatherclock import bigdigits
        sent, now = [], [0.0]

        class Bus:
            eight_bit = True

            def byte(self, b, rs):
                sent.append((b, rs))

        s = lcd.Hd44780(Bus(), glyphs=bigdigits.GLYPHS, clock=lambda: now[0])
        i = sent.index((0x40, 0))
        rows = [b for b, rs in sent[i + 1:i + 65]]
        self.assertEqual(rows, [r for g in bigdigits.GLYPHS for r in g])
        sent.clear()
        now[0] = 60
        s.show('a' * 16, 'b' * 16)
        self.assertIn((0x40, 0), sent)          # sent again with the mode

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


class Faces(unittest.TestCase):
    ROTATE = [['big_time', 20], ['time_temp', 10], ['classic', 12]]

    def test_big_time_keeps_its_colon_in_one_place(self):
        from weatherclock import bigdigits
        for h in range(24):
            for m in (0, 7, 59):
                top, bottom = screens.big_time(datetime(2026, 12, 20, h, m))
                self.assertEqual((len(top), len(bottom)), (16, 16), (h, m))
                self.assertEqual((top[7], bottom[7]), bigdigits.COLON)
                self.assertEqual(bottom[15], 'a' if h < 12 else 'p')

    def test_every_style_draws_every_digit_from_its_own_eight_pieces(self):
        from weatherclock import bigdigits
        for name, (glyphs, digits, _) in bigdigits.STYLES.items():
            self.assertLessEqual(len(glyphs), 8, name)
            for g in glyphs:
                self.assertEqual(len(g), 8, name)
                self.assertTrue(all(0 <= r < 32 for r in g), name)
            for d in '0123456789-':
                top, bottom = digits[d]
                self.assertEqual(len(top), len(bottom), (name, d))
                for ch in top + bottom:
                    self.assertTrue(ch in ' █' or ord(ch) < len(glyphs), (name, d, ch))
            self.assertEqual(len({digits[d] for d in '0123456789'}), 10, name)
            for h in range(24):
                for secs in (False, True):
                    top, bottom = screens.big_time(datetime(2026, 12, 20, h, 7, 9), False, name, secs)
                    self.assertEqual((len(top), len(bottom)), (16, 16), (name, h, secs))

    def test_seconds_layout(self):
        top, bottom = screens.big_time(datetime(2026, 12, 20, 14, 5, 9), seconds=True)
        self.assertEqual(top[6], '·')
        self.assertEqual(top[13:], ' 09')
        self.assertEqual(bottom[13:], ' pm')

    def test_big_digits_are_whole_digits(self):
        from weatherclock import bigdigits
        top, bottom = screens.big_time(NOON)            # 12:56p
        self.assertEqual(top[:3] + bottom[:3], ''.join(bigdigits.DIGITS['1']))
        self.assertEqual(top[12:15] + bottom[12:15], ''.join(bigdigits.DIGITS['6']))
        top, _ = screens.big_time(datetime(2026, 1, 1, 9, 5))
        self.assertEqual(top[:3], '   ')                # 9:05, no leading zero

    def test_time_temp_fits_every_temperature_we_could_see(self):
        w = feed()
        for temp in (-15, -5, 0, 7, 29, 99, 102, 115):
            w['station']['temperature_f'] = temp
            top, bottom = screens.time_temp(NOON, w)
            self.assertEqual((len(top), len(bottom)), (16, 16), temp)
            self.assertTrue(top.endswith('°'), temp)
        w['station']['temperature_f'] = 29
        top, bottom = screens.time_temp(NOON, w)
        self.assertTrue(top.startswith('12:56p'))
        self.assertTrue(bottom.startswith('Sun 20'))

    def test_an_old_or_missing_temperature_is_never_big(self):
        for w in (None, feed(status='stale'), feed(status='down')):
            self.assertIsNone(screens.time_temp(NOON, w))
        w = feed()
        w['station']['temperature_f'] = None
        self.assertIsNone(screens.time_temp(NOON, w))
        # its turn goes to the classic face, which says what is wrong
        l1, l2, _ = screens.frame(NOON, feed(status='stale'), {'faces': self.ROTATE, 'layout': 'big'}, t=25)
        self.assertEqual(l1, screens.clock_line(NOON))

    def test_faces_take_turns_by_their_seconds(self):
        f = lambda t: screens.face_for(t, self.ROTATE)
        self.assertEqual([f(0), f(19.9), f(20), f(29.9), f(30), f(41.9), f(42)],
                         ['big_time', 'big_time', 'time_temp', 'time_temp',
                          'classic', 'classic', 'big_time'])
        self.assertEqual(screens.face_for(5, [['nonsense', 5]]), 'classic')

    def test_a_warning_shows_only_the_scrolling_alert_face(self):
        w = feed('warning', banner='Tornado Warning · until 3:45 PM')
        for tenth in range(0, 420, 7):
            l1, l2, c = screens.frame(NOON, w, {'faces': self.ROTATE, 'layout': 'big'}, t=tenth / 10)
            self.assertEqual(l1, screens.clock_line(NOON))
            self.assertEqual(c, 'red')

    def test_alert_colors_stay_on_the_big_faces(self):
        l1, l2, c = screens.frame(NOON, feed('watch'), {'faces': self.ROTATE, 'layout': 'big'}, t=5)
        self.assertEqual(l1, screens.big_time(NOON)[0])
        self.assertEqual(c, 'yellow')
        _, _, c = screens.frame(NOON, None, {'faces': self.ROTATE, 'layout': 'big'}, t=5)
        self.assertEqual(c, 'magenta')


class TimeDate(unittest.TestCase):
    def test_time_formats(self):
        t = datetime(2026, 12, 20, 12, 56, 7)
        am = datetime(2026, 12, 20, 9, 5, 42)
        self.assertEqual(screens.time_text(t), '12:56:07 PM')
        self.assertEqual(screens.time_text(am), '9:05:42 AM')
        self.assertEqual(screens.time_text(datetime(2026, 1, 1, 0, 3, 0)), '12:03:00 AM')
        self.assertEqual(screens.time_text(t, '12h'), '12:56 PM')
        self.assertEqual(screens.time_text(datetime(2026, 1, 1, 13, 4, 5), '24h_seconds'), '13:04:05')
        self.assertEqual(screens.time_text(am, '24h'), '9:05')

    def test_every_date_of_a_year_fits_in_every_format(self):
        from datetime import timedelta
        d = datetime(2026, 1, 1)
        for i in range(366):
            day = d + timedelta(days=i)
            for fmt in screens.DATE_FORMATS:
                self.assertLessEqual(len(screens.date_text(day, fmt)), 16, (day, fmt))

    def test_dates_read_as_shown_on_the_settings_page(self):
        d = datetime(2026, 12, 20)
        self.assertEqual(screens.date_text(d, 'dow_mdy'), 'Sun 12/20/2026')
        self.assertEqual(screens.date_text(datetime(2026, 1, 7), 'dow_mdy_zero'), 'Wed 01/07/2026')
        self.assertEqual(screens.date_text(d, 'long'), 'Sunday, Dec 20')
        self.assertEqual(screens.date_text(datetime(2026, 12, 30), 'long'), 'Wednesday Dec 30')
        self.assertEqual(screens.date_text(datetime(2026, 12, 9), 'long'), 'Wednesday, Dec 9')

    def frames(self, w, seconds=60, **cfg):
        out = []
        for tenth in range(seconds * 10):
            l1, l2, c = screens.frame(datetime(2026, 12, 20, 12, 56, 7), w, cfg, t=tenth / 10)
            self.assertEqual((len(l1), len(l2)), (16, 16), (l1, l2))
            out.append((l1.strip(), l2.strip(), c))
        return out

    def test_time_and_date_first_then_two_line_weather(self):
        f = self.frames(feed())
        self.assertEqual(f[0][:2], ('12:56:07 PM', 'Sun 12/20/2026'))
        self.assertEqual(f[79][:2], ('12:56:07 PM', 'Sun 12/20/2026'))   # 8 s of time
        shown = {x[:2] for x in f}
        self.assertIn(('29°F  feels 22°F', 'Wind NE 6 g12'), shown)
        self.assertIn(('Humidity 91%', 'Dew point 27°F'), shown)
        self.assertIn(('Rain today 0.00"', '30.11 in falling'), shown)

    def test_a_warning_keeps_the_time_and_scrolls_below_it(self):
        w = feed('warning', banner='Tornado Warning · until 3:45 PM')
        for l1, l2, c in self.frames(w, 30):
            self.assertEqual(l1, '12:56:07 PM')
            self.assertEqual(c, 'red')

    def test_a_watch_gets_its_own_screen(self):
        f = self.frames(feed('watch'))
        lines = [b for a, b, c in f if a == 'Alert']
        self.assertTrue(lines)
        self.assertTrue(any(l.startswith('Severe Thunder') for l in lines))
        self.assertTrue(any('Warning' in l for l in lines))   # the long name scrolls
        self.assertEqual({c for a, b, c in f}, {'yellow'})

    def test_not_checking_alerts_says_so_and_is_magenta(self):
        f = self.frames(feed(alerts_status='unavailable'))
        self.assertIn(("Can't check", 'for alerts'), {x[:2] for x in f})
        self.assertEqual({x[2] for x in f}, {'magenta'})
        self.assertIn(('Weather', 'offline'), {x[:2] for x in self.frames(None)})

    def test_a_very_cold_feels_like_still_fits(self):
        w = feed()
        w['station'].update(temperature_f=-15, feels_like_f=-32)
        self.assertIn('-15°F feels -32°', {x[0] for x in self.frames(w)})   # 17 with the F


class TimeNotSet(unittest.TestCase):
    def frames(self, w, seconds=60):
        out = []
        for tenth in range(seconds * 10):
            l1, l2, c = screens.frame(datetime(2026, 12, 20, 12, 56, 7), w, {}, t=tenth / 10,
                                      time_known=False)
            self.assertEqual((len(l1), len(l2)), (16, 16))
            out.append((l1.strip(), l2.strip(), c))
        return out

    def test_a_guessed_time_is_never_shown(self):
        for w in (feed(), None, feed('watch'), feed('warning', banner='Tornado Warning')):
            for l1, l2, c in self.frames(w):
                self.assertNotIn('12:56', l1 + l2)
                self.assertNotIn('12/20', l1 + l2)

    def test_it_says_so_in_magenta_and_still_shows_the_weather(self):
        f = self.frames(feed())
        self.assertEqual(f[0][:2], ('Setting the time', 'Needs internet'))
        self.assertIn(('29°F  feels 22°F', 'Wind NE 6 g12'), {x[:2] for x in f})
        self.assertEqual({x[2] for x in f}, {'magenta'})

    def test_an_alert_still_wins(self):
        f = self.frames(feed('warning', banner='Tornado Warning · until 3:45 PM'), 20)
        self.assertEqual({x[2] for x in f}, {'red'})
        self.assertTrue(all(x[0] == 'Setting the time' for x in f))
        self.assertTrue(any('Tornado' in x[1] for x in f))

    def test_night_hours_do_not_darken_it(self):
        _, _, c = screens.frame(datetime(2026, 12, 20, 23, 30), feed(),
                                {'night_off': '22:00', 'night_on': '06:00'}, t=0, time_known=False)
        self.assertEqual(c, 'magenta')


class TimeCheckRules(unittest.TestCase):
    def test_known_once_synced_or_set_from_the_clock_module_and_stays_known(self):
        import os, tempfile
        from weatherclock import timesync
        with tempfile.TemporaryDirectory() as d:
            synced = os.path.join(d, 'synchronized')
            mark = os.path.join(d, 'rtc-mark')
            c = timesync.TimeCheck(synced=synced, mark=mark, check=True)
            self.assertFalse(c.known())
            open(synced, 'w').close()
            self.assertTrue(c.known())
            os.remove(synced)
            self.assertTrue(c.known())                           # latched

            c2 = timesync.TimeCheck(synced=synced, mark=mark, check=True)
            self.assertFalse(c2.known())                         # a module alone is not enough
            open(mark, 'w').close()                              # time read from it this boot
            self.assertTrue(c2.known())

    def test_a_computer_without_timesyncd_is_taken_as_set(self):
        from weatherclock import timesync
        self.assertTrue(timesync.TimeCheck(timesyncd=('/nonexistent',)).known())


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
        with open(os.path.join(here, 'deploy', 'weather-clock.example.json')) as f:
            cfg = json.load(f)
        for name in list(cfg['gpio'].values()) + [cfg['backlight'][c] for c in ('red', 'green', 'blue')]:
            lcd.parse_pin(name)


class FeedReader(unittest.TestCase):
    def test_an_old_answer_expires_instead_of_staying_all_clear(self):
        now = [0.0]
        answers = [feed()]

        def fetch():
            if not answers:
                raise OSError('no network')
            return answers.pop()

        f = weather.Feed(clock=lambda: now[0])
        f.use((('feed', 'x'), fetch, 60))
        f.poll()
        self.assertIsNotNone(f.current())
        for minute in range(1, 7):
            now[0] = minute * 60
            f.poll()
        self.assertEqual(f.error, 'no network')
        self.assertIsNone(f.current())

    def test_a_new_town_forgets_the_old_weather_at_once(self):
        f = weather.Feed(clock=lambda: 0.0)
        f.use((('nws', 1, 2), lambda: feed(), 300))
        f.poll()
        self.assertIsNotNone(f.current())
        f.use((('nws', 3, 4), lambda: feed(), 300))
        self.assertIsNone(f.current())              # not the old town's weather
        self.assertTrue(f.due())

    def test_a_missed_answer_is_asked_again_soon_not_a_minute_later(self):
        # An update restarts Wi-Fi beside the clock: the first ask meets a
        # two-second gap. Waiting the source's whole minute left
        # "Weather offline" up for that minute.
        now = [0.0]
        down = [True]

        def fetch():
            if down[0]:
                raise OSError('no network')
            return feed()

        f = weather.Feed(clock=lambda: now[0])
        f.use((('feed', 'x'), fetch, 60))
        f.poll()
        self.assertIsNone(f.current())
        down[0] = False
        now[0] = weather.RETRY
        f.poll()
        self.assertIsNotNone(f.current())
        now[0] = weather.RETRY + 15                 # heard: back to the minute
        self.assertFalse(f.due())

    def test_a_clock_that_just_started_says_loading_not_offline(self):
        now = [0.0]
        f = weather.Feed(clock=lambda: now[0])

        def fetch():
            raise OSError('no network')
        f.use((('feed', 'x'), fetch, 60))
        f.poll()
        self.assertEqual(f.shown(), weather.LOADING)
        self.assertEqual(screens.weather_screens(f.shown()), [('Weather', 'Loading')])
        self.assertEqual(screens.tier_of(f.shown()), 'none')   # calm, not magenta
        now[0] = f.give_up + 1
        self.assertIsNone(f.shown())                  # waited long enough: offline
        self.assertEqual(screens.weather_screens(f.shown()), [('Weather', 'offline')])
        self.assertEqual(screens.tier_of(f.shown()), 'unknown')

    def test_once_heard_a_lost_source_is_offline_not_loading(self):
        now = [0.0]
        answers = [feed()]

        def fetch():
            if not answers:
                raise OSError('no network')
            return answers.pop()
        f = weather.Feed(clock=lambda: now[0])
        f.use((('feed', 'x'), fetch, 60))
        f.poll()
        now[0] = 10 * 60
        f.poll()
        self.assertIsNone(f.shown())

    def test_a_slow_source_waits_longer_before_offline(self):
        f = weather.Feed()
        f.use((('open_meteo', 1, 2), lambda: feed(), 900))
        self.assertEqual(f.give_up, 2700)
        f.use((('feed', 'x'), lambda: feed(), 60))
        self.assertEqual(f.give_up, 300)


if __name__ == '__main__':
    unittest.main()
