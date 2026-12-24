"""Buttons: the board's own button and an extra one, mapped on the Sound tab."""

import os
import struct
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone

from weatherclock import buttons, light, ring, screens, settings, web

CST = timezone(timedelta(hours=-6))
NOW = datetime(2026, 12, 21, 6, 30, 5, tzinfo=CST)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Presses(unittest.TestCase):
    def test_a_tap_counts_when_it_lets_go(self):
        p = buttons.Presses()
        self.assertIsNone(p.feed(True, 0))
        self.assertIsNone(p.feed(True, 0.1))
        self.assertEqual(p.feed(False, 0.2), 'press')

    def test_a_hold_acts_when_it_lets_go_so_the_screen_can_say_what_it_will_do(self):
        p = buttons.Presses()
        p.feed(True, 0)
        self.assertIsNone(p.feed(True, 3.0))
        self.assertEqual(p.held(3.0), 3.0)
        self.assertEqual(p.feed(False, 3.5), 'hold')
        self.assertIsNone(p.held(3.6))

    def test_let_go_between_five_and_ten_seconds_cancels_shut_down(self):
        p = buttons.Presses()
        p.feed(True, 0)
        self.assertEqual(p.feed(False, 7.0), 'cancel')

    def test_held_ten_seconds_is_shut_down_at_once_and_letting_go_is_nothing(self):
        p = buttons.Presses()
        p.feed(True, 0)
        self.assertIsNone(p.feed(True, 9.9))
        self.assertEqual(p.feed(True, 10.0), 'shutdown')
        self.assertIsNone(p.feed(True, 11.0))
        self.assertIsNone(p.feed(False, 12.0))

    def test_a_bounce_is_not_a_press(self):
        p = buttons.Presses()
        p.feed(True, 0)
        self.assertIsNone(p.feed(False, 0.01))

    def test_the_board_button_has_no_hold_because_a_long_press_is_shut_down(self):
        p = buttons.Presses(holds=False)
        p.feed(True, 0)
        self.assertIsNone(p.feed(True, 3))
        self.assertIsNone(p.feed(False, 6))          # systemd's five seconds: not a tap either


class BoardKey(unittest.TestCase):
    def test_power_key_presses_and_releases_are_read_and_repeats_are_not(self):
        ev = lambda kind, code, value: struct.pack('llHHi', 10, 500000, kind, code, value)
        data = ev(1, 116, 1) + ev(0, 0, 0) + ev(1, 116, 2) + ev(1, 30, 1) + ev(1, 116, 0)
        self.assertEqual([d for d, _ in buttons.key_events(data)], [True, False])

    def test_the_gpio_keys_device_is_found_by_its_name(self):
        with tempfile.TemporaryDirectory() as root:
            for n, name in ((0, 'axp20x-pek'), (1, 'gpio-keys')):
                d = os.path.join(root, 'event%d' % n, 'device')
                os.makedirs(d)
                with open(os.path.join(d, 'name'), 'w') as f:
                    f.write(name + '\n')
            self.assertEqual(buttons.board_key_path(root), '/dev/input/event1')


class FakePlayer:
    def __init__(self):
        self.on = False

    def playing(self):
        return self.on

    def play(self, *a, **k):
        self.on = True

    def stop(self):
        self.on = False


class Answer(unittest.TestCase):
    def setUp(self):
        self.clock = [0.0]
        self.player = FakePlayer()
        self.bell = ring.Ring(self.player, clock=lambda: self.clock[0])
        self.rot = screens.Rotation()
        self.cfg = dict(screens.DEFAULTS)

    def press(self, who='board', what='press', **cfg):
        return buttons.answer(who, what, dict(self.cfg, **cfg), self.bell, self.rot, self.clock[0], NOW, False)

    def ring(self):
        self.bell.check_alarm(dict(self.cfg, alarm_on=True, alarm_time='6:30', alarm_days='every',
                                   alarm_minutes=3), NOW)
        self.assertTrue(self.bell.ringing)

    def test_a_press_while_ringing_snoozes_and_it_rings_again_in_nine_minutes_as_long(self):
        self.ring()
        _, note, _ = self.press()
        self.assertEqual(note[0], '\x02 Snoozed')
        self.assertTrue(note[1].startswith('Until '))
        self.assertFalse(self.bell.ringing)
        self.clock[0] += 9 * 60 - 1
        self.bell.tick(None, self.cfg, NOW)
        self.assertFalse(self.bell.ringing)
        self.clock[0] += 1
        self.bell.tick(None, self.cfg, NOW)
        self.assertTrue(self.bell.ringing)
        self.clock[0] += 3 * 60 - 1
        self.assertTrue(self.bell.ringing)

    def test_a_press_while_snoozed_says_when_and_a_hold_stops_it(self):
        self.ring()
        self.press()
        _, note, _ = self.press()
        self.assertTrue(note[0].startswith('\x02 Until '))
        self.assertTrue(self.bell.snoozed)
        _, note, _ = self.press('pin', 'hold')
        self.assertEqual(note[:2], ('Alarm', 'Stopped'))
        self.clock[0] += 20 * 60
        self.bell.tick(None, self.cfg, NOW)
        self.assertFalse(self.bell.ringing)

    def test_past_the_snooze_limit_a_press_stops_it(self):
        self.ring()
        for _ in range(2):
            self.press(snooze_limit=2)
            self.clock[0] += 9 * 60
            self.bell.tick(None, self.cfg, NOW)
            self.assertTrue(self.bell.ringing)
        self.assertEqual(self.press(snooze_limit=2)[1][:2], ('Snooze Limit', 'Alarm Stopped'))
        self.assertFalse(self.bell.snoozed or self.bell.ringing)

    def test_the_snooze_length_is_the_setting(self):
        self.ring()
        self.press(snooze_minutes=5)
        self.clock[0] += 5 * 60
        self.bell.tick(None, self.cfg, NOW)
        self.assertTrue(self.bell.ringing)

    def test_stop_mode_and_the_extra_buttons_hold_stop_the_alarm(self):
        self.ring()
        self.assertEqual(self.press(button_ringing='stop')[1][:2], ('Alarm', 'Stopped'))
        self.assertFalse(self.bell.snoozed)
        self.bell._rung = None
        self.ring()
        self.assertEqual(self.press('pin', 'hold')[1][:2], ('Alarm', 'Stopped'))

    def test_a_press_while_a_sound_plays_only_stops_it(self):
        self.player.on = True
        dark, note, changes = self.press(button_board='light')
        self.assertFalse(self.player.on)
        self.assertEqual((dark, note, changes), (False, None, {}))

    def test_next_screen_moves_on_and_restarts_the_screens_time(self):
        self.rot.place([4, 4, 4], 0)
        self.clock[0] = 1
        self.press(button_board='next')
        self.assertEqual(self.rot.place([4, 4, 4], 1.5), (1, 0.5))

    def test_backlight_off_and_on(self):
        self.assertTrue(self.press(button_board='light')[0])

    def test_alarm_on_off_saves_the_setting_and_says_so(self):
        _, note, changes = self.press('pin', 'press', button_press='alarm', alarm_on=False, alarm_time='6:45')
        self.assertEqual(changes, {'alarm_on': True, 'alarms_paused': []})
        self.assertEqual(note[:2], ('\x00 Alarm On', '6:45 AM Weekdays'))
        _, note, changes = self.press('pin', 'hold', button_hold='alarm', alarm_on=True)
        self.assertEqual((note[0], changes), ('\x01 Alarm Off', {'alarm_on': False, 'alarm2_on': False,
                                                                 'alarm3_on': False, 'alarms_paused': [1]}))

    def test_one_hold_turns_every_alarm_off_and_the_next_puts_back_the_same_ones(self):
        _, note, changes = self.press('pin', 'hold', button_hold='alarm', alarm_on=False, alarm2_on=True,
                                      alarm3_on=True)
        self.assertEqual((note[1], changes['alarms_paused']), ('All Alarms', [2, 3]))
        _, note, changes = self.press('pin', 'hold', button_hold='alarm', alarms_paused=[2, 3])
        self.assertEqual(changes, {'alarm2_on': True, 'alarm3_on': True, 'alarms_paused': []})
        self.assertEqual(note[1], '2 Alarms Set')


class Dark(unittest.TestCase):
    def test_backlight_off_never_hides_a_warning_or_the_alarm(self):
        cfg = dict(screens.DEFAULTS)
        calm = ('a', 'b', light.make('white', cfg))
        warn = light.make('red', cfg)
        warn.tier = 'warning'
        self.assertEqual(buttons.lit(calm, True, False, cfg)[2], 'off')
        self.assertEqual(buttons.lit(calm, True, True, cfg)[2], 'white')
        self.assertEqual(buttons.lit(('a', 'b', warn), True, False, cfg)[2], 'red')
        self.assertEqual(buttons.lit(calm, False, False, cfg)[2], 'white')


class ExtraPin(unittest.TestCase):
    def test_a_pin_a_speaker_drives_is_never_read_as_a_button(self):
        self.assertIsNone(buttons.wanted_pin({'button_pin': 'PA6', 'sound_out': 'pin', 'sound_pin': 'PA6'}))
        self.assertIsNone(buttons.wanted_pin({'button_pin': 'PA13', 'alarm_out': 'pin', 'alarm_pin': 'PA13'}))
        self.assertEqual(buttons.wanted_pin({'button_pin': 'PC0', 'sound_out': 'pin', 'sound_pin': 'PA6'}), 'PC0')
        self.assertIsNone(buttons.wanted_pin({'button_pin': 'off'}))

    def test_changing_the_pin_lets_the_old_one_go_and_reads_the_new(self):
        held, closed = {'PC0': False, 'PC1': False}, []

        def reader(name):
            return (lambda: held[name]), (lambda: closed.append(name))
        b = buttons.Buttons(reader=reader)
        b.update({'button_pin': 'PC0'})
        held['PC0'] = True
        time.sleep(0.1)
        held['PC0'] = False
        deadline = time.time() + 2
        got = []
        while not got and time.time() < deadline:
            got = b.take()
            time.sleep(0.02)
        self.assertEqual(got, [('pin', 'press')])
        b.update({'button_pin': 'PC1'})
        deadline = time.time() + 2
        while 'PC0' not in closed and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(closed, ['PC0'])
        b.update({'button_pin': 'off'})


class Install(unittest.TestCase):
    def test_a_short_press_is_the_clocks_and_a_long_one_still_shuts_down(self):
        with open(os.path.join(HERE, 'deploy', '50-weather-clock-logind.conf')) as f:
            conf = f.read()
        self.assertIn('HandlePowerKey=ignore', conf)
        self.assertIn('HandlePowerKeyLongPress=poweroff', conf)
        with open(os.path.join(HERE, 'deploy', 'install.sh')) as f:
            text = f.read()
        # the change check must watch the file install actually writes, or
        # logind is never told and a short press still powers the box off
        self.assertIn('was /etc/systemd/logind.conf.d/50-weather-clock-logind.conf', text)
        self.assertIn('install -m 0644 deploy/50-weather-clock-logind.conf /etc/systemd/logind.conf.d/', text)
        with open(os.path.join(HERE, 'deploy', 'weather-clock.service')) as f:
            self.assertIn(' input', f.read())

    def test_saving_checks_the_button_settings(self):
        self.assertEqual(settings.clean({'button_board': 'alarm', 'button_pin': 'PC0', 'button_ringing': 'stop'}),
                         {'button_board': 'alarm', 'button_pin': 'PC0', 'button_ringing': 'stop'})
        self.assertEqual(settings.clean({'button_board': 'reboot', 'button_pin': 'PA7'}), {})


class Page(unittest.TestCase):
    def test_the_sound_tab_has_the_buttons_card(self):
        with tempfile.TemporaryDirectory() as d:
            live = settings.Settings({}, os.path.join(d, 'settings.json'))
            srv = web.serve(live, web.Shown(), port=0, host='127.0.0.1')
            try:
                with urllib.request.urlopen('http://127.0.0.1:%d/' % srv.server_address[1]) as r:
                    page = r.read().decode()
            finally:
                srv.shutdown()
                srv.server_close()
        for name in ('button_board', 'button_ringing', 'button_pin', 'button_press', 'button_hold'):
            self.assertIn('name="%s"' % name, page)
        self.assertIn('data-when-button hidden', page)


if __name__ == '__main__':
    unittest.main()


class SavedToTheCard(unittest.TestCase):
    """Armbian holds writes in memory for up to 10 minutes; a power cut
    3 minutes after an update left every file it wrote empty."""

    def test_install_syncs_before_it_starts_anything(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, 'deploy', 'install.sh')) as f:
            text = f.read()
        self.assertIn('\nsync\n', text)
        self.assertLess(text.index('\nsync\n'), text.index('systemctl daemon-reload'))
        self.assertLess(text.rindex('install -m 0644'), text.index('\nsync\n'))

    def test_the_updater_syncs_after_installing_and_after_putting_the_old_one_back(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, 'weatherclock', 'update.py')) as f:
            self.assertGreaterEqual(f.read().count('os.sync()'), 2)

    def test_settings_reach_the_card_before_they_replace_the_old_file(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, 'weatherclock', 'settings.py')) as f:
            text = f.read()
        self.assertLess(text.index('os.fsync('), text.index('os.replace(tmp, self._path)'))
