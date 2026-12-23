"""The Weather and Lights tab options, on the screen and on the page."""

import json
import os
import stat
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from weatherclock import alarms, history, livewind, readings, screens, settings, web

CST = timezone(timedelta(hours=-6))
NOW = datetime(2026, 12, 21, 21, 0, tzinfo=CST)


def live(**station):
    s = {'temperature_f': 46.1, 'feels_like_f': 46.1, 'humidity_pct': 81, 'dew_point_f': 40.6,
         'wind_mph': 5, 'wind_gust_mph': None, 'wind_from': 'NE', 'rain_today_in': 0.12,
         'rain_rate_in_hr': None, 'pressure_in_hg': 30.02, 'pressure_trend': 'falling'}
    s.update(station)
    return {'ok': True, 'status': 'live', 'alerts': [], 'alerts_status': 'ok', 'highest_tier': 'none',
            'display': {'banner': None}, 'station': s}


class Readings(unittest.TestCase):
    def test_left_alone_the_screens_are_the_ones_the_clock_always_showed(self):
        self.assertEqual(screens.weather_screens(live()),
                         [('46°F', 'Wind NE 5 mph'), ('Humidity 81%', 'Dew point 41°F'),
                          ('Rain today 0.12"', '30.02 in falling')])

    def test_units_change_every_reading(self):
        cfg = {'temp_unit': 'c', 'temp_decimals': 1, 'wind_unit': 'kmh', 'rain_unit': 'mm', 'pressure_unit': 'hpa'}
        got = screens.weather_screens(live(), cfg=cfg)
        self.assertEqual(got, [('7.8°C', 'Wind NE 8 km/h'), ('Humidity 81%', 'Dew point 4.8°C'),
                               ('Rain today 3.0 mm', '1017 hPa falling')])

    def test_order_and_choice_are_the_persons(self):
        got = screens.weather_screens(live(), cfg={'readings': ['pressure', 'temp']})
        self.assertEqual(got, [('30.02 in falling', '46°F')])

    def test_one_per_screen_puts_each_under_its_name(self):
        got = screens.weather_screens(live(), cfg={'weather_style': 'single', 'readings': ['temp', 'wind']})
        self.assertEqual(got, [('Temperature', '46°F'), ('Wind', 'NE 5 mph')])

    def test_time_and_reading_keeps_the_time_on_line_one(self):
        cfg = dict(screens.DEFAULTS, weather_style='with_time', readings=['temp', 'wind'])
        seen = {screens.frame(NOW, live(), cfg, t=t)[:2] for t in range(0, 40)}
        clock = screens.center(screens.time_text(NOW, cfg['time_format']))
        self.assertIn((clock, screens.center('Wind NE 5 mph')), seen)
        self.assertIn((clock, screens.center('46°F')), seen)

    def test_a_reading_the_source_did_not_send_is_left_out(self):
        got = screens.weather_screens(live(), cfg={'readings': ['solar', 'indoor', 'temp']})
        self.assertEqual(got, [('46°F', None)])

    def test_davis_extras_show_when_turned_on(self):
        w = live(solar_wm2=455, uv_index=2.4, indoor_f=71.5, indoor_humidity_pct=38)
        got = screens.weather_screens(w, cfg={'readings': ['solar', 'indoor']})
        self.assertEqual(got, [('Solar 455 W/m2', 'UV index 2.4'), ('Indoor 72°F', 'Indoor hum 38%')])

    def test_the_classic_layout_follows_a_changed_unit(self):
        pages = screens.reading_pages(live(), {'temp_unit': 'c'})
        self.assertEqual(pages[0], '8°C')
        self.assertEqual(screens.reading_pages(live())[2], 'Hum 81% Dew 41°')   # untouched: its own forms


class HighAndLow(unittest.TestCase):
    def test_kept_through_a_restart_and_started_again_each_day(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'history.json')
            past = history.History(path)
            past.see({'temperature_f': 40.2}, NOW.replace(hour=6), '6:00 AM')
            past.see({'temperature_f': 52.7, 'wind_gust_mph': 21}, NOW.replace(hour=14), '2:00 PM')
            past.see({'temperature_f': 45, 'rain_today_in': 0.3}, NOW.replace(hour=20), '8:00 PM')
            past.save()
            again = history.History(path)
            got = again.today(NOW)
            self.assertEqual((got['high_f'], got['high_at'], got['low_f'], got['low_at']),
                             (52.7, '2:00 PM', 40.2, '6:00 AM'))
            self.assertEqual((got['gust_mph'], got['gust_at'], got['rain_in']), (21, '2:00 PM', 0.3))
            self.assertIsNone(again.today(NOW + timedelta(days=1)))
            again.see({'temperature_f': 39}, NOW + timedelta(days=1), '9:00 PM')
            self.assertEqual(again.today(NOW + timedelta(days=1))['high_f'], 39)
            month = again.month(NOW + timedelta(days=1))
            self.assertEqual((month['warmest']['value'], month['coldest']['value'], month['wettest']['day']),
                             (52.7, 39, '2026-12-21'))

    def test_shown_as_a_screen_of_its_own(self):
        w = dict(live(), today={'high_f': 52.7, 'high_at': '2:14 PM', 'low_f': 40.2, 'low_at': '6:50 AM'})
        got = screens.weather_screens(w, cfg={'readings': ['hilo']})
        self.assertEqual(got, [('High 53° 2:14 PM', 'Low 40° 6:50 AM')])


class Moon(unittest.TestCase):
    def test_the_christmas_eve_2026_full_moon(self):
        # The almanac's full moon: 24 Dec 2026, 01:28 UTC.
        name, lit = readings.moon(datetime(2026, 12, 24, 1, 28, tzinfo=timezone.utc).timestamp())
        self.assertEqual((name, lit), ('Full moon', 100))
        name, _ = readings.moon(datetime(2026, 12, 9, 0, 52, tzinfo=timezone.utc).timestamp())
        self.assertEqual(name, 'New moon')


class Forecast(unittest.TestCase):
    def outlook(self):
        days = []
        for i in range(6):
            d = (NOW + timedelta(days=i)).date().isoformat()
            days.append({'date': d, 'sky': 'cloud', 'high_f': 50 + i, 'low_f': 30 + i, 'rain_pct': i * 10,
                         'sunrise': d + 'T06:58', 'sunset': d + 'T16:39'})
        return {'sky': 'cloud', 'days': days}

    def test_five_days_and_a_rain_line_only_from_the_chance_picked(self):
        got = screens.forecast_screens(self.outlook(), NOW, False, days=5, rain_min=30)
        self.assertEqual([t for t, _ in got], ['Tue 51°/31°', 'Wed 52°/32°', 'Thu 53°/33°', 'Fri 54°/34°'])
        self.assertEqual([b for _, b in got], [None, None, 'Rain chance 30%', 'Rain chance 40%'])

    def test_forecast_off_means_none(self):
        cfg = dict(screens.DEFAULTS, forecast_days=0)
        self.assertEqual(screens.extra_screens(NOW, cfg, self.outlook(), None), [s for s in
                         screens.extra_screens(NOW, cfg, self.outlook(), None) if 'Rain' not in (s[1] or '')])
        self.assertFalse(any('°/' in (t or '') for t, _ in screens.extra_screens(NOW, cfg, self.outlook(), None)))


class Alerts(unittest.TestCase):
    def warning(self):
        return dict(live(), alerts=[{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None}],
                    highest_tier='warning')

    def test_alerts_off_keeps_the_calm_color_and_shows_no_alert(self):
        cfg = dict(screens.DEFAULTS, show_alerts=False)
        frames = [screens.frame(NOW, self.warning(), cfg, t=t) for t in range(0, 60)]
        self.assertEqual({f[2] for f in frames}, {'white'})
        self.assertFalse(any('Tornado' in f[0] + f[1] for f in frames))

    def test_an_emergency_holds_red_when_flashing_is_off(self):
        w = dict(live(), alerts=[{'event': 'Tornado Emergency', 'tier': 'emergency', 'ends': None}],
                 highest_tier='emergency')
        flashing = {(c, c.effect) for c in (screens.frame(NOW, w, screens.DEFAULTS, t=t / 2)[2] for t in range(4))}
        steady = {(c, c.effect) for c in (screens.frame(NOW, w, dict(screens.DEFAULTS, flash_emergency=False),
                                                         t=t / 2)[2] for t in range(4))}
        self.assertEqual((flashing, steady), ({('red', 'flash')}, {('red', 'steady')}))


class Lights(unittest.TestCase):
    def lights(self, on=3):
        return {'on': on, 'names': ['Porch', 'Kitchen', 'Tree', 'Den'], 'away': False,
                'next': {'what': 'Run Lights Off', 'at': '2026-12-21T23:30:00-06:00'}}

    def test_hidden_when_all_off_if_asked(self):
        self.assertEqual(screens.lights_screens(self.lights(0), NOW, {'lights_hide_off': True}), [])
        self.assertEqual(screens.lights_screens(self.lights(0), NOW, {})[0][0], 'Lights all off')

    def test_names_and_the_next_event_by_the_tab(self):
        got = screens.lights_screens(self.lights(), NOW, {'lights_names': 3})
        self.assertEqual(got, [('Lights: 3 on', '11:30 PM Lights Off'), ('Lights on', 'Porch, Kitchen, Tree')])
        morning = NOW.replace(hour=9)
        self.assertEqual(screens.lights_screens(self.lights(), morning, {'lights_next': 'evening'})[0][1], None)
        self.assertEqual(screens.lights_screens(self.lights(), NOW, {'lights_next': 'off'})[0][1], None)

    def test_lights_left_on_late_are_called_out_in_their_own_color(self):
        cfg = dict(screens.DEFAULTS, lights_late='23:00', lights_late_color='blue', night_off='22:00',
                   night_on='6:00')
        late = NOW.replace(hour=23, minute=30)
        self.assertIn(('3 lights', 'still on'), screens.lights_screens(self.lights(), late, cfg))
        self.assertEqual(screens.frame(late, live(), cfg, t=0, lights=self.lights())[2], 'blue')
        self.assertEqual(screens.frame(late, live(), cfg, t=0, lights=self.lights(0))[2], 'off')
        self.assertEqual(screens.frame(NOW, live(), cfg, t=0, lights=self.lights())[2], 'white')


class Saving(unittest.TestCase):
    def test_readings_keep_only_known_names_once_in_order(self):
        kept = settings.clean({'readings': 'wind,temp,bogus,wind,<b>'})
        self.assertEqual(kept, {'readings': ['wind', 'temp']})

    def test_a_davis_address_cannot_carry_a_path_or_a_port(self):
        self.assertEqual(settings.clean({'davis_host': '192.168.1.50'}), {'davis_host': '192.168.1.50'})
        for bad in ('192.168.1.50/x', 'evil.com:80', 'a b', '../etc', 'http://x'):
            self.assertEqual(settings.clean({'davis_host': bad}), {}, bad)
        self.assertEqual(settings.clean({'davis_host': ''}), {'davis_host': None})

    def test_the_settings_file_is_readable_by_the_clock_alone(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'settings.json')
            settings.Settings({}, path).update({'davis_secret': 'abcdefgh1234'})
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({'lights_url': 'http://lights.example'},
                                      os.path.join(self.dir.name, 'settings.json'))
        self.shown = web.Shown()
        self.shown.set('  12:56:07 PM   ', ' Sun 12/20/2026 ', 'white', 'rounded')
        self.srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1', state_dir=self.dir.name,
                             weather=lambda: {'state': 'live', 'text': 'Connected', 'pill': 'Weather live'})
        self.srv.RequestHandlerClass.find_units = None
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def get(self, path='/'):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def post(self, path, form, auto=False):
        req = urllib.request.Request(self.base + path, urllib.parse.urlencode(form).encode(),
                                     headers={'x-auto': '1'} if auto else {})
        try:
            with urllib.request.build_opener(NoRedirect).open(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_the_weather_secret_is_never_sent_back(self):
        self.post('/davis/cloud', {'davis_key': 'key-abcdefgh', 'davis_secret': 'sekrit-12345678',
                                   'davis_station': '4242', 'action': 'save'})
        cur = self.live.current()
        self.assertEqual((cur['davis_key'], cur['davis_secret'], cur['weather_source']),
                         ('key-abcdefgh', 'sekrit-12345678', 'davis_cloud'))
        body = self.get()
        self.assertNotIn('sekrit', body)
        self.assertNotIn('key-abcdefgh', body)
        self.assertIn('API secret · saved', body)

    def test_an_empty_secret_keeps_the_saved_one_and_remove_clears_it(self):
        self.post('/davis/cloud', {'davis_key': 'key-abcdefgh', 'davis_secret': 'sekrit-12345678'})
        self.post('/davis/cloud', {'davis_key': '', 'davis_secret': '', 'davis_station': '99'})
        self.assertEqual(self.live.current()['davis_secret'], 'sekrit-12345678')
        self.assertEqual(self.live.current()['davis_station'], '99')
        self.post('/davis/cloud', {'action': 'remove'})
        self.assertIsNone(self.live.current()['davis_secret'])

    def test_a_key_with_odd_characters_is_refused(self):
        self.assertEqual(self.post('/davis/cloud', {'davis_key': 'k"><script>'}), 400)

    def test_switches_and_reading_order_save_on_their_own(self):
        self.assertEqual(self.post('/', {'show_moon': 'True'}, auto=True), 200)
        self.assertEqual(self.post('/', {'readings': 'pressure,temp'}, auto=True), 200)
        cur = self.live.current()
        self.assertEqual((cur['show_moon'], cur['readings']), (True, ['pressure', 'temp']))
        body = self.get()
        self.assertLess(body.index('data-key="pressure"'), body.index('data-key="temp"'))

    def test_the_previews_are_drawn_from_screen_codes_in_the_persons_units(self):
        self.post('/', {'temp_unit': 'c'}, auto=True)
        body = self.get()
        self.assertIn('class="mini"', body)
        self.assertIn('aria-label="8°C / Wind NE 5 mph"', body)

    def test_lights_tab_only_where_a_home_lights_is_named(self):
        self.assertIn('id="tab-lights"', self.get())
        bare = web.serve(settings.Settings({}, None), self.shown, port=0, host='127.0.0.1')
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/' % bare.server_address[1]) as r:
                self.assertNotIn('id="tab-lights"', r.read().decode())
        finally:
            bare.shutdown()
            bare.server_close()

    def test_weather_status_for_the_page(self):
        self.assertEqual(json.loads(self.get('/weather')),
                         {'text': 'Connected', 'state': 'live', 'pill': 'Weather live'})


class FindOnNetwork(unittest.TestCase):
    def test_each_unit_found_is_asked_for_its_temperature(self):
        shown = web.Shown()
        h = web.handler(settings.Settings({}, None), shown, find_units=lambda: [('weatherlinklive-1', '127.0.0.1')])
        from http.server import ThreadingHTTPServer
        import threading
        srv = ThreadingHTTPServer(('127.0.0.1', 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request('http://127.0.0.1:%d/davis/find' % srv.server_address[1], b'')
            with urllib.request.urlopen(req) as r:
                got = json.loads(r.read())
            self.assertEqual(got['units'][0]['name'], 'weatherlinklive-1')
            self.assertIsNone(got['units'][0]['temperature'])   # nothing answers there: no number made up
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()


class LiveWind(unittest.TestCase):
    def packet(self):
        with open(os.path.join(os.path.dirname(__file__), 'fixtures', 'wll_live.json'), 'rb') as f:
            return f.read()

    def test_a_real_broadcast_is_read(self):
        # Captured from the owner's WLL on 22 Dec 2026.
        got = livewind.parse(self.packet())
        self.assertEqual((got['wind_mph'], got['wind_from'], got['wind_gust_mph']), (1.06, 'NE', 2.25))
        self.assertEqual((got['rain_rate_in_hr'], got['rain_today_in']), (0.0, 0.0))

    def test_only_the_stations_own_packets_count(self):
        clock = [100.0]
        lw = livewind.LiveWind(lambda: 'wll', clock=lambda: clock[0])
        self.assertFalse(lw.take(self.packet(), '192.168.1.66', '192.168.1.50'))
        self.assertTrue(lw.take(self.packet(), '192.168.1.50', '192.168.1.50'))
        self.assertFalse(lw.take(b'{not json', '192.168.1.50', '192.168.1.50'))

    def test_fresh_numbers_cover_the_slow_reading_and_old_ones_do_not(self):
        w = live(wind_mph=9, wind_gust_mph=14)
        lv = {'at': 100.0, 'values': livewind.parse(self.packet())}
        self.assertEqual(livewind.overlay(w, lv, 105)['station']['wind_mph'], 1.1)
        self.assertEqual(livewind.overlay(w, lv, 105)['station']['wind_gust_mph'], 2.2)
        self.assertEqual(livewind.overlay(w, lv, 100 + livewind.FRESH + 1)['station']['wind_mph'], 9)

    def test_the_ask_is_renewed_but_not_on_every_packet(self):
        asked, clock = [], [0.0]
        lw = livewind.LiveWind(lambda: 'wll', get=lambda url, **k: asked.append(url), clock=lambda: clock[0])
        lw._ask('wll')
        lw._ask('wll')
        clock[0] = livewind.ASK_EVERY + 1
        lw._ask('wll')
        self.assertEqual(asked, ['http://wll/v1/real_time?duration=1200'] * 2)


class YourAlerts(unittest.TestCase):
    def test_off_until_turned_on(self):
        self.assertEqual(alarms.Alarms().check(live()['station'], dict(screens.DEFAULTS), 0), [])

    def test_cold_heat_and_wind_by_the_settings(self):
        cfg = dict(screens.DEFAULTS, alarm_cold=32, alarm_heat=100, alarm_wind=30)
        got = alarms.Alarms().check({'temperature_f': 30.6, 'feels_like_f': 24, 'wind_gust_mph': 34}, cfg, 0)
        self.assertEqual([a['event'] for a in got], ['Freezing 31°F', 'High wind, gusts 34 mph'])
        got = alarms.Alarms().check({'temperature_f': 98, 'feels_like_f': 104}, cfg, 0)
        self.assertEqual([a['event'] for a in got], ['Heat, feels 104°F'])

    def test_rain_started_needs_an_hour_dry_first_and_shows_half_an_hour(self):
        cfg = dict(screens.DEFAULTS, alarm_rain=True)
        a = alarms.Alarms()
        self.assertEqual(a.check({'rain_rate_in_hr': 0.2}, cfg, 0), [])        # raining as the clock starts
        a = alarms.Alarms()
        a.check({'rain_rate_in_hr': 0}, cfg, 0)
        self.assertEqual(a.check({'rain_rate_in_hr': 0.1}, cfg, 1800), [])     # only half an hour dry
        a.check({'rain_rate_in_hr': 0}, cfg, 1900)
        self.assertEqual([x['event'] for x in a.check({'rain_rate_in_hr': 0.1}, cfg, 1900 + 3600)], ['Rain started'])
        self.assertEqual(a.check({'rain_rate_in_hr': 0.1}, cfg, 1900 + 3600 + 1900), [])

    def test_pressure_falling_fast_from_the_clocks_own_history(self):
        past = history.History()
        base = datetime(2026, 12, 21, 12, 0, tzinfo=CST)
        for i, p in enumerate((30.10, 30.08, 30.05, 30.03)):
            past.see({'pressure_in_hg': p}, base + timedelta(hours=i), 'x')
        cfg = dict(screens.DEFAULTS, alarm_pressure=True)
        got = alarms.Alarms().check({'pressure_in_hg': 30.03}, cfg, (base + timedelta(hours=3)).timestamp(), past)
        self.assertEqual([x['event'] for x in got], ['Pressure falling fast'])

    def test_shown_as_an_advisory_and_never_hiding_a_failed_alert_check(self):
        w = dict(live(), local_alerts=[{'event': 'Freezing 31°F', 'tier': 'advisory', 'ends': None}])
        frames = [screens.frame(NOW, w, screens.DEFAULTS, t=t) for t in range(0, 40)]
        self.assertEqual({f[2] for f in frames}, {'cyan'})
        self.assertTrue(any('Freezing' in f[1] for f in frames))
        broken = dict(w, alerts_status='unavailable')
        self.assertEqual(screens.frame(NOW, broken, screens.DEFAULTS, t=0)[2], 'magenta')
        off = dict(screens.DEFAULTS, show_alerts=False)
        self.assertEqual(screens.frame(NOW, w, off, t=0)[2], 'cyan')     # its own alerts are its own switch


class Graphs(unittest.TestCase):
    def test_a_day_of_readings_in_the_persons_units_with_records(self):
        past = history.History()
        base = datetime(2026, 12, 21, 8, 0)
        for i in range(4):
            past.see({'temperature_f': 50 + i, 'wind_mph': 5, 'wind_gust_mph': 9 + i, 'pressure_in_hg': 30},
                     base + timedelta(minutes=10 * i), '%d:%02d AM' % (8, 10 * i))
        got = web.history_json(past, dict(screens.DEFAULTS, temp_unit='c', pressure_unit='hpa'),
                               (base + timedelta(minutes=30)).timestamp())
        self.assertEqual(got['temp'], [10.0, 10.6, 11.1, 11.7])
        self.assertEqual(got['pressure'][0], 1015.9)
        self.assertEqual(got['units'], {'temp': '°C', 'wind': 'mph', 'pressure': 'hPa'})
        self.assertIn(['High today', '12°C at 8:30 AM'], got['records'])
        self.assertIn(['Top gust today', '12 mph at 8:30 AM'], got['records'])


class Upgrade(unittest.TestCase):
    def test_todays_high_and_low_from_1_3_0_carry_over(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'today.json'), 'w') as f:
                json.dump({'day': '2026-12-21', 'high': [52.7, '2:00 PM'], 'low': [40.2, '6:00 AM']}, f)
            past = history.History(os.path.join(d, 'history.json'))
            self.assertEqual(past.today(NOW)['high_f'], 52.7)
            self.assertFalse(os.path.exists(os.path.join(d, 'today.json')))
            self.assertEqual(history.History(os.path.join(d, 'history.json')).today(NOW)['low_at'], '6:00 AM')


class LongText(unittest.TestCase):
    WARN = 'Severe Thunderstorm Warning until 4:45 PM'

    def test_page_by_page_keeps_words_whole_and_every_part_fits(self):
        parts = screens.text_pages(self.WARN)
        self.assertEqual(parts, ['Severe', 'Thunderstorm', 'Warning until', '4:45 PM'])
        self.assertEqual(screens.text_pages('Supercalifragilisticexpialidocious now'),
                         ['Supercalifragili', 'sticexpialidocio', 'us now'])
        for p in parts:
            self.assertLessEqual(len(p), 16)

    def test_a_time_is_never_split_from_its_am_pm_or_day(self):
        # Word by word each of these would fill a page and push AM, PM or the
        # time itself onto the next one.
        self.assertEqual(screens.text_pages('Fog until 12:30 AM tonight'), ['Fog until', '12:30 AM tonight'])
        self.assertEqual(screens.text_pages('Watch ends Thu 12:00 AM'), ['Watch ends', 'Thu 12:00 AM'])
        self.assertEqual(screens.text_pages('Ends at 12:00:05 PM'), ['Ends at', '12:00:05 PM'])
        for page in screens.text_pages('Tornado Warning until 10:45 PM, Sat 9:15 AM'):
            self.assertLessEqual(len(page), 16)

    def test_page_by_page_shows_each_part_in_turn_then_starts_over(self):
        cfg = dict(screens.DEFAULTS, long_text='pages', scroll_step=0.35)
        hold = 0.35 * screens.PAGE_HOLD
        seen = [screens.long_line(self.WARN, i * hold + 0.1, cfg).strip() for i in range(5)]
        self.assertEqual(seen, ['Severe', 'Thunderstorm', 'Warning until', '4:45 PM', 'Severe'])
        self.assertAlmostEqual(screens.long_seconds(self.WARN, cfg), 4 * hold)

    def test_speed_moves_the_scroll_faster(self):
        slow, fast = (dict(screens.DEFAULTS, scroll_step=s) for s in (0.5, 0.15))
        self.assertEqual(screens.long_line(self.WARN, 1.0, slow), self.WARN[2:18])
        self.assertEqual(screens.long_line(self.WARN, 1.0, fast), self.WARN[6:22])
        self.assertLess(screens.long_seconds(self.WARN, fast), screens.long_seconds(self.WARN, slow))

    def test_text_that_fits_stays_still_either_way(self):
        for how in ('scroll', 'pages'):
            cfg = dict(screens.DEFAULTS, long_text=how)
            self.assertEqual(screens.long_line('Wind Advisory', 7.3, cfg), screens.center('Wind Advisory'))

    def test_a_warning_under_the_time_pages_when_asked(self):
        w = {'status': 'live', 'alerts_status': 'ok', 'highest_tier': 'warning',
             'alerts': [{'event': 'Severe Thunderstorm Warning', 'tier': 'warning', 'ends': None}]}
        cfg = dict(screens.DEFAULTS, long_text='pages')
        lines = {screens.frame(NOW, w, cfg, t=i * 0.5)[1].strip() for i in range(40)}
        self.assertEqual(lines, {'Severe', 'Thunderstorm', 'Warning'})

    def test_a_screen_stays_up_its_full_time_when_another_changes_length(self):
        # Screens: time 8 s, alert 6 s, a reading 4 s, on a clock up for a day
        # (t is seconds since it started). Two seconds into the alert the
        # reading grows to 9 s. Worked out as t modulo the round, the round
        # is now 23 s instead of 18 and the alert vanishes at once; held from
        # frame to frame, it finishes its 6 s.
        day = 86400.0
        rot = screens.Rotation()
        rot.place([8, 6, 4], day)
        self.assertEqual(rot.place([8, 6, 4], day + 10), (1, 2))
        self.assertEqual(rot.place([8, 6, 9], day + 13.9)[0], 1)        # still the alert
        self.assertEqual(rot.place([8, 6, 9], day + 14.1)[0], 2)        # then the reading
        self.assertEqual(rot.place([8, 6, 9], day + 23.1)[0], 0)        # its full 9 s, then round again

        def old_way(lengths, t):
            at = t % sum(lengths)
            for k, n in enumerate(lengths):
                if at < n:
                    return k
                at -= n
        start = day - day % 18                                           # a round began here
        self.assertEqual(old_way([8, 6, 4], start + 10), 1)
        self.assertNotEqual(old_way([8, 6, 9], start + 10.1), 1)         # the alert was cut off

    def test_a_screen_that_goes_away_starts_the_round_again(self):
        rot = screens.Rotation()
        rot.place([8, 6, 4], 0)
        rot.place([8, 6, 4], 15)                                        # on the reading
        self.assertEqual(rot.place([8, 4], 15.5), (0, 0))

    def test_each_alert_screen_can_stay_longer_but_never_ends_partway(self):
        text = 'Wind Advisory until Thu 12:00 AM'
        cfg = dict(screens.DEFAULTS, long_text='pages', scroll_step=0.22)
        once = screens.alert_seconds(text, cfg)
        self.assertAlmostEqual(once, 3 * 0.22 * screens.PAGE_HOLD)
        self.assertAlmostEqual(screens.alert_seconds(text, dict(cfg, alert_hold='twice')), 2 * once)
        thirty = screens.alert_seconds(text, dict(cfg, alert_hold=30))
        self.assertGreaterEqual(thirty, 30)
        self.assertAlmostEqual(thirty / once, round(thirty / once))     # whole times through

    def test_both_settings_save(self):
        self.assertEqual(settings.clean({'long_text': 'pages', 'scroll_step': '0.22'}),
                         {'long_text': 'pages', 'scroll_step': 0.22})
        self.assertEqual(settings.clean({'long_text': 'sideways', 'scroll_step': '9'}), {})
