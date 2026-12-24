"""The alarm's screens, the hold screens, the Network screen, and frames
bringing their own 8 pictures."""

import unittest
from datetime import datetime, timedelta, timezone

from weatherclock import alarmui as au, netinfo, screens

CST = timezone(timedelta(hours=-6))
CFG = dict(screens.DEFAULTS)


class Alarm(unittest.TestCase):
    def test_snoozed_has_a_z_in_each_top_corner_and_the_time_where_it_always_is(self):
        now = datetime(2026, 12, 24, 12, 29, 53, tzinfo=CST)
        top, bottom, light, glyphs = au.snoozed(now, dict(CFG, time_format='12h_seconds'), now.replace(minute=39, second=0))
        self.assertEqual((top[0], top[-1]), (au.C_ZZ, au.C_ZZ))
        self.assertEqual(top[1:-1], screens.center('12:29:53 PM')[1:-1])
        self.assertEqual(bottom, screens.center('Until 12:39 PM'))
        self.assertEqual(len(top), 16)

    def test_the_waves_spread_out_and_rest_while_the_words_stay(self):
        sets = [au.wave_glyphs(k * au.WAVE_STEP) for k in range(4)]
        self.assertEqual(len({tuple(map(tuple, s)) for s in sets}), 4)
        self.assertEqual(sets[3][1:5], [au.EMPTY] * 4)          # the beat with none
        self.assertEqual(au.ringing(datetime(2026, 12, 24, 6, 30, tzinfo=CST), CFG, 0)[1].strip(), au.wake_line())

    def test_a_warning_outranks_the_alarms_light(self):
        warn = object()
        self.assertIs(au.ringing(datetime(2026, 12, 24, 6, 30, tzinfo=CST), CFG, 0, warn)[2], warn)

    def test_alarm_stopped_is_green_and_normal_means_the_clocks_own_color(self):
        self.assertEqual(str(au.stop_light(CFG)), 'green')
        self.assertEqual(str(au.stop_light(dict(CFG, alarm_stop_color='normal', calm_color='blue'))), 'blue')

    def test_alarm_on_drops_the_days_when_they_do_not_fit(self):
        now = datetime(2026, 12, 24, 6, 0, tzinfo=CST)
        self.assertEqual(au.alarm_on_lines(dict(CFG, alarm_time='6:30', alarm_days='weekends'), now)[1], '6:30 AM Weekends')
        self.assertEqual(au.alarm_on_lines(dict(CFG, alarm_time='12:30', alarm_days='weekdays'), now)[1], '12:30 PM')

    def test_holding_says_release_to_then_counts_down_to_shut_down(self):
        self.assertEqual(au.hold_screen(2.5, 'Stop Alarm', CFG, None)[:2],
                         (screens.center('Release to'), screens.center('Stop Alarm')))
        top, bar, _, _ = au.hold_screen(7.5, '', CFG, None)
        self.assertEqual((top, len(bar)), (au.C_POWER + ' Shut Down in 3', 8))


INFO = {'host': 'wxclock-614ca0', 'wifi': {'ip': '192.168.88.42', 'ssid': 'Upstairs Mesh Network 5G', 'rssi': -52},
        'wired': {'ip': '192.168.88.64'}}


class Network(unittest.TestCase):
    def test_the_pages_name_address_wifi_and_ethernet(self):
        pages = au.network_pages(INFO, CFG)
        self.assertEqual([p[1].strip() for p in pages],
                         ['192.168.88.42', '192.168.88.42', 'Upstairs Mesh Network 5G', '192.168.88.64'])
        self.assertEqual(pages[0][0].strip(), 'wxclock-614ca0')

    def test_the_signal_as_bars_percent_or_rssi(self):
        self.assertIn('Wi-Fi \x00\x01', au.network_pages(INFO, CFG)[1][0])
        self.assertTrue(au.network_pages(INFO, dict(CFG, network_signal='percent'))[1][0].endswith('96%'))
        self.assertTrue(au.network_pages(INFO, dict(CFG, network_signal='rssi'))[1][0].endswith('-52 dBm'))
        self.assertTrue(all(len(p[0]) == 16 for p in au.network_pages(INFO, dict(CFG, network_signal='rssi'))))

    def test_a_long_network_name_scrolls_resting_at_each_end(self):
        name = INFO['wifi']['ssid']
        self.assertEqual(au.slide(name, 0), name[:16])
        self.assertEqual(au.slide(name, 99), name[-16:])
        self.assertEqual(au.slide('Home', 5), screens.center('Home'))

    def test_every_network_line_fills_the_screen_so_nothing_is_left_behind(self):
        info = dict(INFO, wifi=dict(INFO['wifi'], ssid='Home Wi-Fi'))
        for style in ('bars', 'percent', 'rssi'):
            for s in range(0, 20):
                top, bottom = au.network(info, dict(CFG, network_signal=style), s + 0.5)[:2]
                self.assertEqual((len(top), len(bottom)), (16, 16), (style, s, top, bottom))

    def test_the_meter_lights_as_many_bars_as_the_signal(self):
        self.assertEqual([au.bars_for(r) for r in (-40, -60, -70, -85, None)], [4, 3, 2, 1, 0])
        self.assertNotEqual(au.meter_glyphs(4), au.meter_glyphs(1))

    def test_reading_how_it_is_connected(self):
        outputs = {('ip', '-4', '-o', 'addr', 'show'):
                   '1: lo    inet 127.0.0.1/8 scope host lo\n'
                   '2: end0    inet 192.168.88.64/24 brd 192.168.88.255 scope global end0\n'
                   '3: wlx98    inet 192.168.88.42/24 brd 192.168.88.255 scope global wlx98\n',
                   ('iw', 'dev', 'wlx98', 'link'): 'Connected to ee:63\n\tSSID: Home Wi-Fi\n\tsignal: -39 dBm\n'}
        info = netinfo.read(run=lambda a: outputs.get(tuple(a), ''), wireless=lambda n: n.startswith('wl'))
        self.assertEqual(info['wifi'], {'ip': '192.168.88.42', 'ssid': 'Home Wi-Fi', 'rssi': -39})
        self.assertEqual(info['wired'], {'ip': '192.168.88.64'})

    def test_a_new_address_is_news_once(self):
        state = [{'host': 'h', 'wifi': {'ip': '1.2.3.4'}, 'wired': None}]
        n = netinfo.NetInfo(reader=lambda: state[0])
        n.refresh()
        self.assertTrue(n.changed())
        self.assertFalse(n.changed())
        n.refresh()
        self.assertFalse(n.changed())
        state[0] = {'host': 'h', 'wifi': {'ip': '1.2.3.9'}, 'wired': None}
        n.refresh()
        self.assertTrue(n.changed())


class OwnPictures(unittest.TestCase):
    def test_a_frames_own_pictures_load_once_and_the_styles_come_back_after(self):
        from weatherclock.__main__ import Display
        from weatherclock import bigdigits

        class Screen:
            def __init__(self):
                self.loads, self.glyphs = [], None

            def load_glyphs(self, g):
                self.loads.append([list(x) for x in g])

            def show(self, a, b):
                pass

        class Light:
            def set(self, c):
                pass
        d = Display.__new__(Display)
        d.preview, d.style, d.screen, d.light = None, 'rounded', Screen(), Light()
        d.draw('a', 'b', 'white', style='rounded', glyphs=au.note_glyphs())
        d.draw('a', 'b', 'white', style='rounded', glyphs=au.note_glyphs())
        self.assertEqual(len(d.screen.loads), 1)
        d.draw('a', 'b', 'white', style='rounded')
        self.assertEqual(d.screen.loads[-1], bigdigits.glyphs('rounded'))
        d.draw('a', 'b', 'white', style='rounded')
        self.assertEqual(len(d.screen.loads), 2)


if __name__ == '__main__':
    unittest.main()


class Mark(unittest.TestCase):
    def test_a_bell_takes_the_free_corner_while_an_alarm_is_set(self):
        from weatherclock import pictures
        frame = (screens.center('4:04:32 AM'), 'Thu 12/24/2026', 'white')
        self.assertEqual(au.with_mark(frame, dict(CFG, alarm_on=False)), frame)
        marked = au.with_mark(frame, dict(CFG, alarm_on=True))
        self.assertEqual(marked[0], screens.center('4:04:32 AM')[:-1] + pictures.token('bell'))
        self.assertEqual(au.with_mark(frame, dict(CFG, alarm_on=True, alarm_mark=False)), frame)
        full = ('Sat 12/20  12:56p', 'x', 'white')
        self.assertEqual(au.with_mark(full, dict(CFG, alarm_on=True)), full)


class MoreAlarms(unittest.TestCase):
    def test_alarm_two_rings_with_its_own_sound_on_its_own_days(self):
        from weatherclock import ring

        class P:
            def __init__(self):
                self.played = []

            def playing(self):
                return False

            def play(self, sid, cfg, **k):
                self.played.append(sid)

            def stop(self):
                pass
        p = P()
        bell = ring.Ring(p, clock=lambda: 0.0)
        cfg = dict(CFG, alarm_on=True, alarm_time='6:30', alarm_days='weekdays',
                   alarm2_on=True, alarm2_time='8:00', alarm2_days='weekends', alarm2_sound='four-beeps')
        sat = datetime(2026, 12, 26, 8, 0, tzinfo=CST)
        self.assertFalse(bell.check_alarm(cfg, sat.replace(hour=6, minute=30)))     # Alarm 1 is weekdays only
        self.assertTrue(bell.check_alarm(cfg, sat))
        self.assertEqual(bell.ringing_sound, 'four-beeps')
        self.assertEqual([a['n'] for a in ring.alarm_slots(cfg)], [1, 2])
        self.assertEqual(ring.alarm_slots(dict(cfg, alarm2_sound='same'))[1]['sound'], 'alarm-clock')

    def test_the_wake_light_starts_before_the_next_alarm_of_any(self):
        from weatherclock import ring
        bell = ring.Ring(None, clock=lambda: 0.0)
        cfg = dict(CFG, alarm_light='sunrise', sunrise_minutes=10, alarm2_on=True, alarm2_time='8:00',
                   alarm2_days='every')
        got = bell.sunrise(cfg, datetime(2026, 12, 26, 7, 55, tzinfo=CST))
        self.assertEqual(datetime.fromtimestamp(got[1], CST).strftime('%H:%M'), '08:00')


class Timer(unittest.TestCase):
    def test_it_counts_down_then_rings_and_any_press_stops_it(self):
        from weatherclock import buttons, ring

        class P:
            def playing(self):
                return False

            def play(self, *a, **k):
                pass

            def stop(self):
                pass
        clock = [0.0]
        bell = ring.Ring(P(), clock=lambda: clock[0])
        bell.start_timer(90)
        clock[0] = 30
        self.assertEqual(round(bell.timer_left()), 60)
        frame = au.with_timer(datetime(2026, 12, 24, 16, 0, tzinfo=CST), CFG, bell.timer_left(), 'white')
        self.assertEqual(frame[0].strip(), '4:00:00 PM')
        self.assertTrue(frame[1].strip().endswith('1:00'))
        clock[0] = 90
        bell.tick(None, CFG, datetime(2026, 12, 24, 16, 0, tzinfo=CST))
        self.assertTrue(bell.ringing and bell.timer_ringing)
        self.assertIn("Time's Up", au.ringing(datetime(2026, 12, 24, 16, 0, tzinfo=CST), CFG, 0, timer=True)[1])
        _, note, _ = buttons.answer('pin', 'press', CFG, bell, screens.Rotation(), clock[0],
                                    datetime(2026, 12, 24, 16, 0, tzinfo=CST), False)
        self.assertEqual(note[0], 'Timer Done')
        self.assertFalse(bell.ringing or bell.snoozed)

    def test_the_button_starts_and_cancels_it(self):
        from weatherclock import buttons, ring

        class P:
            def playing(self):
                return False

            def stop(self):
                pass
        bell = ring.Ring(P(), clock=lambda: 0.0)
        cfg = dict(CFG, button_press='timer', timer_minutes=10)
        _, note, _ = buttons.answer('pin', 'press', cfg, bell, screens.Rotation(), 0, datetime(2026, 12, 24, tzinfo=CST), False)
        self.assertEqual(note[:2], ('Timer Started', '10 Min'))
        self.assertEqual(round(bell.timer_left()), 600)
        buttons.answer('pin', 'press', cfg, bell, screens.Rotation(), 0, datetime(2026, 12, 24, tzinfo=CST), False)
        self.assertIsNone(bell.timer_left())
