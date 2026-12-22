"""Davis stations (WeatherLink Live and WeatherLink.com), finding a WLL on the
network, and how they are chosen."""

import json
import os
import unittest

from weatherclock import discover, screens, sources

HERE = os.path.dirname(__file__)
NOW = 1797931995          # five seconds after the fixture's reading


def wll():
    with open(os.path.join(HERE, 'fixtures', 'wll_current.json')) as f:
        return json.load(f)


US = {'name': 'Dickson', 'label': 'Dickson, Tennessee, US', 'latitude': 36.077, 'longitude': -87.3878,
      'country_code': 'US', 'timezone': 'America/Chicago'}


def fake(answers, asked=None):
    def get(url, **kw):
        if asked is not None:
            asked.append((url, kw))
        for part, value in answers.items():
            if part in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError('unexpected ' + url)
    return get


class WeatherLinkLive(unittest.TestCase):
    def test_a_real_wll_reading_becomes_the_shape_every_source_answers(self):
        # Read off the owner's Vantage Pro2 WLL on 22 Dec 2026.
        w = sources.DavisLive('192.168.1.50', US, fake({'current_conditions': wll(),
                                                        '/alerts/active': {'features': []}}),
                              now=lambda: NOW)()
        s = w['station']
        self.assertEqual((w['source'], w['status'], w['alerts_status']), ('davis_wll', 'live', 'ok'))
        self.assertEqual((s['temperature_f'], s['humidity_pct'], s['dew_point_f']), (46.5, 79.8, 40.6))
        self.assertEqual((s['wind_mph'], s['wind_gust_mph'], s['wind_from']), (1.8, 6.6, 'NE'))
        self.assertEqual((s['pressure_in_hg'], s['pressure_trend']), (29.979, 'steady'))
        self.assertEqual((s['indoor_f'], s['indoor_humidity_pct']), (87.5, 34.1))
        self.assertEqual(s['age_seconds'], 5)
        self.assertIsNone(s['solar_wm2'])                  # no solar sensor: left out, never 0

    def test_rain_is_counted_in_tips_and_turned_into_inches(self):
        d = wll()
        iss = d['data']['conditions'][0]
        iss.update(rain_size=1, rainfall_daily=37, rain_rate_last=12)        # 0.01 in a tip
        s = sources.DavisLive('x', None, fake({'current_conditions': d}), now=lambda: NOW)()['station']
        self.assertEqual((s['rain_today_in'], s['rain_rate_in_hr']), (0.37, 0.12))
        iss.update(rain_size=2, rainfall_daily=10)                           # 0.2 mm a tip
        s = sources.DavisLive('x', None, fake({'current_conditions': d}), now=lambda: NOW)()['station']
        self.assertEqual(s['rain_today_in'], 0.08)

    def test_a_low_transmitter_battery_is_said_on_screen(self):
        # The owner's ISS went from 0 to 1 overnight on 22 Dec 2026.
        d = wll()
        d['data']['conditions'][0]['trans_battery_flag'] = 1
        w = sources.DavisLive('x', None, fake({'current_conditions': d}), now=lambda: NOW)()
        self.assertTrue(w['station']['battery_low'])
        self.assertIn(('Station battery', 'low'), screens.weather_screens(w))
        self.assertNotIn(('Station battery', 'low'), screens.weather_screens(w, cfg={'station_warnings': False}))

    def test_no_town_means_no_alert_check_and_never_all_clear_on_a_failure(self):
        w = sources.DavisLive('x', None, fake({'current_conditions': wll()}), now=lambda: NOW)()
        self.assertEqual(w['alerts_status'], 'not_offered')
        w = sources.DavisLive('x', US, fake({'current_conditions': wll(), '/alerts/active': OSError('down')}),
                              now=lambda: NOW)()
        self.assertEqual(w['alerts_status'], 'unavailable')
        self.assertEqual(screens.tier_of(w), 'unknown')

    def test_an_answer_with_no_outdoor_station_is_a_miss_not_an_empty_reading(self):
        d = wll()
        d['data']['conditions'] = [c for c in d['data']['conditions'] if c['data_structure_type'] != 1]
        with self.assertRaises(ValueError):
            sources.DavisLive('x', None, fake({'current_conditions': d}), now=lambda: NOW)()


class WeatherLinkCloud(unittest.TestCase):
    def cloud(self):
        return {'station_id': 4242, 'sensors': [
            {'data_structure_type': 10, 'data': [{'ts': NOW - 60, 'temp': 52.3, 'hum': 70, 'dew_point': 42.8,
                                                  'wind_speed_last': 7, 'wind_dir_last': 200,
                                                  'wind_speed_hi_last_10_min': 15, 'rainfall_daily_in': 0.42,
                                                  'rain_rate_last_in': 0.1, 'trans_battery_flag': 0}]},
            {'data_structure_type': 12, 'data': [{'ts': NOW - 60, 'bar_sea_level': 30.1, 'bar_trend': 0.05}]},
            {'data_structure_type': 13, 'data': [{'ts': NOW - 60, 'temp_in': 70, 'hum_in': 40}]},
        ]}

    def test_the_secret_goes_in_a_header_and_never_in_the_address(self):
        asked = []
        get = fake({'/v2/stations': {'stations': [{'station_id': 4242}]}, '/v2/current/4242': self.cloud()}, asked)
        w = sources.DavisCloud('k3y-abcdefgh', 's3cret-abcdefgh', None, None, get, now=lambda: NOW)()
        for url, kw in asked:
            self.assertNotIn('s3cret', url)
            self.assertEqual(kw['headers'], {'X-Api-Secret': 's3cret-abcdefgh'})
            self.assertIn('api-key=k3y-abcdefgh', url)
        s = w['station']
        self.assertEqual((s['temperature_f'], s['rain_today_in'], s['wind_gust_mph']), (52.3, 0.42, 15))
        self.assertEqual((s['pressure_trend'], s['indoor_f'], s['age_seconds']), ('rising', 70, 60))

    def test_a_named_station_is_asked_for_directly(self):
        asked = []
        sources.DavisCloud('k3y-abcdefgh', 's3cret-abcdefgh', '4242', None,
                           fake({'/v2/current/4242': self.cloud()}, asked), now=lambda: NOW)()
        self.assertEqual(len(asked), 1)


class Choosing(unittest.TestCase):
    def test_a_davis_source_needs_its_address_or_key_else_the_town_decides(self):
        self.assertEqual(sources.which({'weather_source': 'davis_wll', 'davis_host': '192.168.1.50'}), 'davis_wll')
        self.assertEqual(sources.which({'weather_source': 'davis_wll', 'location': US}), 'nws')
        self.assertEqual(sources.which({'weather_source': 'davis_cloud', 'davis_key': 'k', 'location': US}), 'nws')
        self.assertEqual(sources.which({'weather_source': 'davis_cloud', 'davis_key': 'k',
                                        'davis_secret': 's'}), 'davis_cloud')

    def test_a_new_address_is_a_new_source_so_the_old_readings_are_forgotten(self):
        a = sources.choose({'weather_source': 'davis_wll', 'davis_host': '192.168.1.50'})
        b = sources.choose({'weather_source': 'davis_wll', 'davis_host': '192.168.1.51'})
        self.assertNotEqual(a[0], b[0])
        self.assertEqual(a[2], 15)


class Discovery(unittest.TestCase):
    def test_a_real_wll_announcement_gives_its_name_and_address(self):
        # One answer captured from the owner's WLL (serial and address changed).
        with open(os.path.join(HERE, 'fixtures', 'wll_mdns.bin'), 'rb') as f:
            records = discover.parse(f.read())
        self.assertEqual(discover.units(records), [('weatherlinklive-000000', '192.168.1.50')])

    def test_the_question_asks_for_weatherlink_live_by_name(self):
        q = discover.query(qid=7)
        self.assertEqual(q[:12], bytes([0, 7, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]))
        self.assertIn(b'\x10_weatherlinklive\x04_tcp\x05local\x00', q)

    def test_a_name_with_no_address_is_left_out(self):
        recs = [(discover.SERVICE, discover.PTR, 'a._weatherlinklive._tcp.local'),
                ('a._weatherlinklive._tcp.local', discover.SRV, ('a.local', 80))]
        self.assertEqual(discover.units(recs), [])

    def test_a_broken_answer_is_skipped_not_fatal(self):
        class Sock:
            def __init__(self):
                self.left = [b'\x00\x01junk', b'']
            def settimeout(self, t): pass
            def sendto(self, b, a): pass
            def recvfrom(self, n):
                if self.left:
                    return self.left.pop(0), ('x', 5353)
                raise discover.socket.timeout()
            def close(self): pass
        self.assertEqual(discover.find(wait=0.4, sock_factory=Sock), [])


if __name__ == '__main__':
    unittest.main()
