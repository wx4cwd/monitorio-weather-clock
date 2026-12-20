import os
import tarfile
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from weatherclock import screens, settings, sources, update

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc).timestamp()


def iso(minutes_ago):
    return datetime.fromtimestamp(NOW - minutes_ago * 60, timezone.utc).isoformat()


def q(value, unit):
    return {'value': value, 'unitCode': 'wmoUnit:' + unit}


def obs(minutes_ago, temp_c=12, pa=102031.89, **extra):
    o = {'timestamp': iso(minutes_ago), 'temperature': q(temp_c, 'degC'),
         'dewpoint': q(-4, 'degC'), 'relativeHumidity': q(32.49, 'percent'),
         'windSpeed': q(12.96, 'km_h-1'), 'windGust': q(None, 'km_h-1'),
         'windDirection': q(230, 'degree_(angle)'), 'barometricPressure': q(pa, 'Pa'),
         'seaLevelPressure': q(None, 'Pa'), 'heatIndex': q(None, 'degC'),
         'windChill': q(None, 'degC')}
    o.update(extra)
    return o


class FakeNws:
    def __init__(self, observations=None, alerts=(), alerts_fail=False, empty_first=False):
        self.observations = observations or {'KBNA': [obs(50), obs(110), obs(210, pa=101800)]}
        self.alerts, self.alerts_fail = list(alerts), alerts_fail
        self.asked = []

    def __call__(self, url, accept='application/json'):
        self.asked.append(url)
        if '/points/' in url:
            return {'properties': {'observationStations': 'https://api.weather.gov/gridpoints/OHX/50,57/stations'}}
        if url.endswith('/stations?limit=3'):
            return {'features': [{'properties': {'stationIdentifier': s}} for s in self.observations]}
        if '/observations' in url:
            sid = url.split('/stations/')[1].split('/')[0]
            return {'features': [{'properties': o} for o in self.observations[sid]]}
        if '/alerts/active' in url:
            if self.alerts_fail:
                raise OSError('weather.gov down')
            return {'features': [{'properties': {'event': e, 'expires': '2026-12-20T18:00:00-06:00',
                                                 'ends': '2026-12-20T16:45:00-06:00'
                                                 if 'Tornado' in e else None}}
                                 for e in self.alerts]}
        raise AssertionError(url)


class Nws(unittest.TestCase):
    def test_reading_in_our_units(self):
        w = sources.Nws(36.1627, -86.7816, FakeNws(), now=lambda: NOW)()
        s = w['station']
        self.assertEqual((w['status'], w['alerts_status'], w['highest_tier']), ('live', 'ok', 'none'))
        self.assertEqual(s['temperature_f'], 53.6)
        self.assertEqual(s['dew_point_f'], 24.8)
        self.assertEqual(s['wind_mph'], 8.1)
        self.assertEqual(s['wind_from'], 'SW')
        self.assertIsNone(s['wind_gust_mph'])
        self.assertEqual(s['pressure_in_hg'], 30.13)
        self.assertEqual(s['pressure_trend'], 'rising')       # 101800 Pa three hours back
        self.assertEqual(s['feels_like_f'], 53.6)             # neither hot nor cold
        self.assertEqual(screens.reading_pages(w)[0], '54°F')

    def test_alerts_loudest_first_and_colored_by_their_name(self):
        w = sources.Nws(1, 2, FakeNws(alerts=['Wind Advisory', 'Tornado Warning', 'Flood Watch']),
                        now=lambda: NOW)()
        self.assertEqual(w['highest_tier'], 'warning')
        self.assertEqual(w['alerts'][0]['event'], 'Tornado Warning')
        self.assertEqual(screens.color_for(screens.tier_of(w), 'white'), 'red')
        # When the hazard ends, not when the message does; expires only without an end.
        self.assertEqual(w['alerts'][0]['ends'], '2026-12-20T16:45:00-06:00')
        self.assertEqual(w['alerts'][1]['ends'], '2026-12-20T18:00:00-06:00')

    def test_alerts_that_could_not_be_asked_are_never_all_clear(self):
        w = sources.Nws(1, 2, FakeNws(alerts_fail=True), now=lambda: NOW)()
        self.assertEqual(w['alerts_status'], 'unavailable')
        self.assertEqual(screens.tier_of(w), 'unknown')

    def test_a_station_with_no_temperature_hands_over_to_the_next(self):
        fake = FakeNws(observations={'KBNA': [obs(10, temp_c=None)], 'KMQY': [obs(20, temp_c=0)]})
        w = sources.Nws(1, 2, fake, now=lambda: NOW)()
        self.assertEqual(w['station']['temperature_f'], 32.0)

    def test_a_fresh_station_beats_a_nearer_one_that_skipped_reports(self):
        fake = FakeNws(observations={'KM02': [obs(5, temp_c=None), obs(120, temp_c=10)],
                                     'KCKV': [obs(25, temp_c=13)], 'KBNA': [obs(10, temp_c=20)]})
        w = sources.Nws(1, 2, fake, now=lambda: NOW)()
        self.assertEqual((w['status'], w['station']['temperature_f']), ('live', 55.4))
        fake = FakeNws(observations={'KM02': [obs(200)], 'KCKV': [obs(100, temp_c=0)]})
        self.assertEqual(sources.Nws(1, 2, fake, now=lambda: NOW)()['station']['temperature_f'], 32.0)

    def test_an_hours_old_reading_is_stale_and_none_is_down(self):
        w = sources.Nws(1, 2, FakeNws(observations={'K': [obs(100)]}), now=lambda: NOW)()
        self.assertEqual(w['status'], 'stale')
        w = sources.Nws(1, 2, FakeNws(observations={'K': [obs(5, temp_c=None)]}), now=lambda: NOW)()
        self.assertEqual((w['status'], w['station']), ('down', None))

    def test_the_station_list_is_asked_for_once(self):
        fake = FakeNws()
        n = sources.Nws(1, 2, fake, now=lambda: NOW)
        n(); n()
        self.assertEqual(sum('/points/' in u for u in fake.asked), 1)

    def test_feels_like_follows_dickson_weathers_rule(self):
        self.assertEqual(sources.feels_like(20, None, 10), 10)
        self.assertEqual(sources.feels_like(60, 70, 50), 60)
        self.assertEqual(sources.feels_like(90, 100, None), 100)
        self.assertIsNone(sources.feels_like(None, 1, 1))


class OpenMeteo(unittest.TestCase):
    def answer(self):
        return {'current': {'time': '2026-12-20T17:45', 'temperature_2m': 46.6,
                            'apparent_temperature': 39.7, 'relative_humidity_2m': 79,
                            'dew_point_2m': 40.4, 'wind_speed_10m': 11.0,
                            'wind_direction_10m': 336, 'wind_gusts_10m': 23.5,
                            'pressure_msl': 1000.9},
                'hourly': {'pressure_msl': [1003.0, 1002.0, 1001.5, 1001.0]}}

    def test_reading_and_no_alerts(self):
        w = sources.OpenMeteo(51.5, -0.12, lambda url, **k: self.answer(), now=lambda: NOW)()
        s = w['station']
        self.assertEqual((w['status'], s['wind_from'], s['pressure_trend']), ('live', 'NNW', 'falling'))
        self.assertEqual(w['alerts_status'], 'not_offered')

    def test_no_alerts_offered_is_calm_not_magenta(self):
        w = sources.OpenMeteo(51.5, -0.12, lambda url, **k: self.answer(), now=lambda: NOW)()
        line1, line2, color = screens.frame(datetime(2026, 12, 20, 18), w, t=0)
        self.assertEqual(color, 'white')


class Choosing(unittest.TestCase):
    dickson = {'name': 'Dickson', 'label': 'Dickson, Tennessee, US', 'latitude': 36.077,
               'longitude': -87.38779, 'country_code': 'US', 'timezone': 'America/Chicago'}
    london = dict(dickson, name='London', label='London', country_code='GB',
                  latitude=51.5, longitude=-0.12, timezone='Europe/London')

    def test_us_towns_get_nws_and_others_open_meteo(self):
        self.assertEqual(sources.which({'location': self.dickson}), 'nws')
        self.assertEqual(sources.which({'location': self.london}), 'open_meteo')
        self.assertEqual(sources.which({'location': self.london, 'weather_source': 'nws'}), 'nws')

    def test_no_town_and_no_feed_asks_nothing(self):
        self.assertIsNone(sources.which({}))
        self.assertIsNone(sources.choose({}))

    def test_a_feed_in_the_install_file_wins_until_a_source_is_picked(self):
        cfg = {'feed_url': 'https://dicksonweather.com/api/v1/conditions', 'location': self.london}
        self.assertEqual(sources.which(cfg), 'feed')
        self.assertEqual(sources.which(dict(cfg, weather_source='open_meteo')), 'open_meteo')
        self.assertEqual(sources.which({'weather_source': 'feed', 'location': self.london}), 'open_meteo')

    def test_the_setup_screen_names_the_address(self):
        a = screens.setup_frame('192.168.88.63', 5)
        self.assertEqual(a[1].strip(), '192.168.88.63')
        self.assertTrue(all(len(x) == 16 for x in a[:2]))
        self.assertEqual(screens.setup_frame('x', 0, 'off')[2], 'white')   # never dark

    def test_cardinal(self):
        self.assertEqual([sources.cardinal(d) for d in (0, 11, 12, 349, 360, None)],
                         ['N', 'N', 'NNE', 'N', 'N', None])


class Places(unittest.TestCase):
    good = Choosing.dickson

    def test_a_found_town_is_kept(self):
        self.assertEqual(settings.clean_place(dict(self.good, latitude='36.077'))['latitude'], 36.077)

    def test_anything_off_is_refused(self):
        for bad in ({'latitude': 91}, {'longitude': 'x'}, {'timezone': 'Mars/Base'},
                    {'timezone': '../../etc/passwd'}, {'country_code': 'USA'}, {'name': ''}):
            self.assertIsNone(settings.clean_place(dict(self.good, **bad)), bad)

    def test_a_town_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'settings.json')
            settings.Settings({}, path).update({'location': self.good})
            self.assertEqual(settings.Settings({}, path).current()['location']['name'], 'Dickson')


class Updates(unittest.TestCase):
    def test_versions_compare_as_numbers(self):
        self.assertTrue(update.newer('v1.10.0', '1.9.3'))
        self.assertFalse(update.newer('v1.0.0', '1.0.0'))
        self.assertFalse(update.newer('latest', '1.0.0'))

    def tarball(self, d, version, extra=None):
        top = os.path.join(d, 'src', 'wx4cwd-monitorio-weather-clock-abc123')
        os.makedirs(os.path.join(top, 'deploy'))
        os.makedirs(os.path.join(top, 'weatherclock'))
        for name, text in (('deploy/install.sh', 'true\n'),
                           ('weatherclock/__init__.py', '__version__ = "%s"\n' % version)):
            with open(os.path.join(top, name), 'w') as f:
                f.write(text)
        path = os.path.join(d, 'r.tar.gz')
        with tarfile.open(path, 'w:gz') as t:
            t.add(top, arcname=os.path.basename(top))
            if extra:
                info = tarfile.TarInfo('../evil')
                info.size = 0
                t.addfile(info)
        return path

    def test_a_release_is_checked_before_it_is_installed(self):
        with tempfile.TemporaryDirectory() as d:
            top = update.unpack(self.tarball(d, '1.2.0'), os.path.join(d, 'x'))
            self.assertEqual(update.release_version(top), '1.2.0')

    def test_a_path_outside_the_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, 'not a plain file'):
                update.unpack(self.tarball(d, '1.2.0', extra=True), os.path.join(d, 'x'))

    def test_off_does_not_even_check(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'settings.json'), 'w') as f:
                f.write('{"updates": "off"}')
            asked = []
            real = update.latest
            update.latest = lambda: asked.append(1)
            try:
                update.main(d)
            finally:
                update.latest = real
            self.assertEqual(asked, [])

    def test_ask_checks_but_does_not_install(self):
        with tempfile.TemporaryDirectory() as d:
            real, real_install = update.latest, update.install
            update.latest = lambda: ('v9.0.0', 'u', 'p')
            update.install = lambda *a: self.fail('installed without being asked')
            try:
                update.main(d)
            finally:
                update.latest, update.install = real, real_install
            import json
            with open(os.path.join(d, 'update.json')) as f:
                st = json.load(f)
            self.assertEqual(st['latest'], '9.0.0')


if __name__ == '__main__':
    unittest.main()
