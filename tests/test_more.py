"""The 1.6 features: the Health card, phone notifications, the hourly chime,
the talking clock, messages, reminders, trend arrows and Home Assistant."""

import array
import io
import json
import os
import socket
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import wave
from datetime import datetime

from weatherclock import (buttons, health, lcd, mqtt, notify, pictures, readings, reminders, ring, screens,
                          settings, sound, speech, voicebank, web)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Health(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'health.json')
        self.t = [1000.0]

    def tearDown(self):
        self.dir.cleanup()

    def run_once(self, boot='A'):
        return health.Health(self.path, clock=lambda: self.t[0], boot=lambda: boot)

    def test_first_start_then_a_clean_stop(self):
        h = self.run_once()
        self.assertEqual(h.ended['how'], 'first')
        h.stopped('update')
        self.t[0] += 600
        again = self.run_once()
        self.assertEqual(again.ended['how'], 'clean')
        self.assertEqual(again.ended['why'], 'update')
        self.assertFalse(again.unexpected)

    def test_no_clean_mark_on_the_same_boot_is_the_program_stopping(self):
        self.run_once('A')
        self.t[0] += 60
        self.assertEqual(self.run_once('A').ended['how'], 'crashed')

    def test_no_clean_mark_after_a_new_boot_is_a_power_cut_and_says_when(self):
        h = self.run_once('A')
        self.t[0] += health.BEAT_EVERY
        h.beat()                                    # heard from at 1300
        self.t[0] += 5000
        again = self.run_once('B')
        self.assertEqual(again.ended['how'], 'power')
        self.assertEqual(again.ended['last_seen'], 1300)
        self.assertTrue(again.unexpected)

    def test_the_heartbeat_is_on_the_card_not_waiting_in_memory(self):
        h = self.run_once()
        self.t[0] += health.BEAT_EVERY
        synced = []
        real = os.fsync
        os.fsync = lambda fd: synced.append(fd) or real(fd)
        try:
            h.beat()
        finally:
            os.fsync = real
        self.assertEqual(len(synced), 1)
        with open(self.path) as f:
            self.assertEqual(json.load(f)['beat'], 1300)

    def test_only_the_last_ten_starts_are_kept(self):
        for i in range(15):
            self.run_once().stopped('restart')
            self.t[0] += 10
        self.assertEqual(len(self.run_once().starts()), health.KEEP_STARTS)

    def test_the_words(self):
        fmt = lambda ts: 'T%d' % ts
        self.assertEqual(health.ended_words({'how': 'clean', 'why': 'update'}, fmt), 'Stopped for an update')
        self.assertEqual(health.ended_words({'how': 'power', 'last_seen': 5}, fmt),
                         'Lost power, or the whole clock restarted by itself · last heard T5')


class Opener:
    def __init__(self):
        self.sent = []

    def __call__(self, req, timeout=10):
        self.sent.append(req)
        return io.BytesIO(b'{}')


class _Ctx(io.BytesIO):
    status = 200


class Live:
    def __init__(self, cfg):
        self.cfg = dict(screens.DEFAULTS, **cfg)

    def current(self):
        return self.cfg

    def update(self, changes):
        self.cfg.update(changes)
        return changes


class Notify(unittest.TestCase):
    def make(self, **cfg):
        sent = []

        def opener(req, timeout=10):
            sent.append(req)
            return _Ctx(b'')
        return notify.Notifier(Live(cfg), opener=opener, sleep=lambda s: None), sent

    def test_nothing_without_a_long_enough_topic(self):
        n, sent = self.make(ntfy_topic='abc')
        self.assertEqual(n.send('Hi', 'there'), 'Set a topic first')
        self.assertEqual(sent, [])
        self.assertIsNone(notify.target({'ntfy_topic': 'a/b/../c'}))

    def test_posts_to_the_topic_with_a_plain_title(self):
        n, sent = self.make(ntfy_topic='wxclock-test-123', ntfy_server='https://push.example.org')
        self.assertIsNone(n.send('Tornado Warning ✓', 'body', 'high', 'warning'))
        self.assertEqual(sent[0].full_url, 'https://push.example.org/wxclock-test-123')
        self.assertEqual(sent[0].get_header('Title'), 'Tornado Warning ?')
        self.assertEqual(sent[0].get_header('Priority'), 'high')

    def test_alerts_in_force_at_start_are_not_news_and_only_loud_enough_ones_go(self):
        n, sent = self.make(ntfy_topic='wxclock-test-123', ntfy_alerts='warning')
        cfg = n.settings.current()
        old = {'alerts': [{'event': 'Wind Advisory', 'tier': 'advisory', 'ends': None},
                          {'event': 'Winter Storm Warning', 'tier': 'warning', 'ends': None}]}
        self.assertEqual(n.check_alerts(old, cfg), [])
        new = {'alerts': old['alerts'] + [{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None},
                                          {'event': 'Flood Watch', 'tier': 'watch', 'ends': None}]}
        self.assertEqual(n.check_alerts(new, cfg), ['Tornado Warning'])
        self.assertEqual(n.check_alerts(new, cfg), [])                 # once each
        self.assertEqual(len(sent), 1)

    def test_a_restart_is_told_only_when_it_was_not_on_purpose(self):
        n, sent = self.make(ntfy_topic='wxclock-test-123')
        cfg = n.settings.current()
        self.assertFalse(n.restarted({'how': 'clean'}, cfg, ''))
        self.assertTrue(n.restarted({'how': 'power'}, cfg, '4:58 PM'))
        self.assertIn(b'last heard at 4:58 PM', sent[0].data)
        self.assertFalse(n.restarted({'how': 'power'}, dict(cfg, ntfy_restarts=False), ''))


class Reminders(unittest.TestCase):
    def test_only_whole_reminders_are_kept(self):
        got = reminders.clean([
            {'name': 'Mom', 'kind': 'birthday', 'when': '2-29'},
            {'name': 'Trash Day', 'kind': 'weekly', 'when': '3', 'ahead': 7},
            {'name': 'Trip', 'kind': 'once', 'when': '2026-02-30'},          # no such day
            {'name': '', 'kind': 'yearly', 'when': '01-01'},
            {'name': 'x', 'kind': 'hourly', 'when': '1'},
            {'name': 'Party\x00<b>', 'kind': 'once', 'when': '2027-1-5', 'ahead': 3}])
        self.assertEqual(got, [{'name': 'Mom', 'kind': 'birthday', 'ahead': 0, 'when': '02-29'},
                               {'name': 'Trash Day', 'kind': 'weekly', 'ahead': 1, 'when': '3'},
                               {'name': 'Party <b>', 'kind': 'once', 'ahead': 3, 'when': '2027-01-05'}])

    def test_the_screens_for_a_day(self):
        rs = reminders.clean([{'name': 'Ann', 'kind': 'birthday', 'when': '12-25'},
                              {'name': 'Vacation', 'kind': 'once', 'when': '2026-12-30', 'ahead': 7},
                              {'name': 'Trash Day', 'kind': 'weekly', 'when': '5', 'ahead': 1},
                              {'name': 'Taxes', 'kind': 'yearly', 'when': '04-15', 'ahead': 3}])
        day = datetime(2026, 12, 25, 9, 0)          # a Friday
        self.assertEqual(reminders.screens(rs, day), [('Happy Birthday', 'Ann'), ('Vacation', 'In 5 Days')])
        # Trash day is Saturday: said the evening before, from 5 PM
        self.assertNotIn(('Trash Day', 'Tomorrow'), reminders.screens(rs, day))
        self.assertEqual(reminders.screens(rs, day.replace(hour=18))[1], ('Trash Day', 'Tomorrow'))
        self.assertEqual(reminders.screens(rs, datetime(2026, 12, 31, 9)), [])

    def test_feb_29_waits_for_a_leap_year(self):
        r = reminders.clean([{'name': 'Leap', 'kind': 'yearly', 'when': '02-29'}])[0]
        self.assertEqual(reminders.next_day(r, datetime(2026, 3, 1).date()).isoformat(), '2028-02-29')

    def test_a_message_keeps_through_a_restart_and_ends_on_time(self):
        with tempfile.TemporaryDirectory() as d:
            t = [0.0]
            path = os.path.join(d, 'message.json')
            b = reminders.Board(path, clock=lambda: t[0])
            self.assertEqual(b.set('   '), 'Type a message first.')
            self.assertIsNone(b.set('Dinner\nat 6', 10))
            again = reminders.Board(path, clock=lambda: t[0])
            self.assertEqual(again.current(), ('Dinner at 6', 0.0))
            t[0] = 601
            self.assertIsNone(again.current())

    def test_a_message_and_reminders_take_their_turn_on_the_screen(self):
        cfg = dict(screens.DEFAULTS, clock_message='Hello there', reminder_screens=[('Trash Day', 'Today')])
        got = screens.extra_screens(datetime(2026, 12, 25, 9), cfg, None, None)
        self.assertEqual(got[:2], [('Message', 'Hello there'), ('Trash Day', 'Today')])


class Speech(unittest.TestCase):
    """The recorded voice's sentences (voicebank.py) and how they are made
    into sound (speech.py)."""

    def keys(self, parts):
        return [p.key for p in parts]

    def test_the_time_as_pieces(self):
        tp = voicebank.time_parts
        self.assertEqual(self.keys(tp(datetime(2026, 1, 1, 19, 5))), ['its_7', 'm05_pm'])
        self.assertEqual(self.keys(tp(datetime(2026, 1, 1, 9, 0))), ['its_9', 'oclock_am'])
        self.assertEqual(self.keys(tp(datetime(2026, 1, 1, 12, 0))), ['noon'])
        self.assertEqual(self.keys(tp(datetime(2026, 1, 1, 0, 0))), ['midnight'])
        self.assertEqual(voicebank.words(tp(datetime(2026, 1, 1, 19, 45))), "It's seven forty-five PM.")

    def test_say_the_time(self):
        w = {'status': 'live', 'station': {'temperature_f': 38.2, 'feels_like_f': 28},
             'alerts': [{'event': 'Winter Storm Warning', 'tier': 'warning'}]}
        parts = voicebank.clock_parts(datetime(2026, 12, 25, 9, 30), w, {}, {'sky': 'cloud', 'days': [
            {'date': '2026-12-25', 'high_f': 52, 'rain_pct': 38}]})
        self.assertEqual(self.keys(parts), ['its_9', 'm30_am', 'deg_38', 'feels', 'deg_28', 'sky_cloud', 'high',
                                            'deg_52', 'rain_40', 'ev_winter_storm_warning', 'in_effect'])

    def test_a_temperature_that_ends_the_sentence_ends_with_a_full_stop(self):
        w = {'status': 'live', 'station': {'temperature_f': 71}}
        parts = voicebank.clock_parts(datetime(2026, 7, 4, 16, 0), w, {}, None)
        self.assertEqual(self.keys(parts)[-1], 'degs_71')

    def test_an_alert_read_out(self):
        now = datetime(2026, 12, 25, 15, 0)
        self.assertEqual(self.keys(voicebank.alert_parts('Tornado Warning', datetime(2026, 12, 25, 16, 45), now)),
                         ['ev_tornado_warning', 'until', 'h_4', 'm45_pm'])
        self.assertEqual(self.keys(voicebank.alert_parts('Flood Watch', datetime(2026, 12, 28, 6, 0), now)),
                         ['ev_flood_watch', 'until', 'day_mon', 'h_6', 'oclock_am'])
        self.assertEqual(self.keys(voicebank.alert_parts('Tornado Warning')), ['evs_tornado_warning'])

    def test_the_test_alert_says_test_then_its_real_name(self):
        """The test's event is 'Test Tornado Emergency', which is no recording:
        it is said as 'Test.' and the real alert's name (the owner heard the
        built-in voice for the whole name, 25 Dec 2026)."""
        bell = ring.Ring(FakePlayer(), clock=lambda: 0.0)
        bell.test_alert('emergency')
        w = bell.with_test({'alerts': []})
        a = w['alerts'][0]
        parts = voicebank.spoken_alert(a, None, None, {})
        self.assertEqual(self.keys(parts), ['test', 'evs_tornado_emergency'])

    def test_your_own_alerts_are_recorded(self):
        sa = lambda a, cfg=None: self.keys(voicebank.spoken_alert(a, None, None, cfg or {}))
        self.assertEqual(sa({'kind': 'cold', 'value': 28.4}), ['a_cold', 'degs_28'])
        self.assertEqual(sa({'kind': 'freezing', 'value': 31}), ['a_freezing', 'degs_31'])
        self.assertEqual(sa({'kind': 'heat', 'value': 101}), ['a_heat', 'degs_101'])
        self.assertEqual(sa({'kind': 'wind', 'value': 44.6}), ['a_wind', 'mph_45'])
        self.assertEqual(sa({'kind': 'rain'}), ['a_rain'])
        self.assertEqual(sa({'kind': 'pressure'}), ['a_pressure'])
        # km/h has no recording: the built-in voice says the clock's own words
        self.assertEqual(sa({'kind': 'wind', 'value': 44.6, 'event': 'High wind, gusts 72 km/h'},
                            {'wind_unit': 'kmh'}), [None])

    def test_the_clocks_own_alerts_carry_what_to_say(self):
        from weatherclock import alarms
        got = alarms.Alarms().check({'temperature_f': 30}, dict(screens.DEFAULTS, alarm_cold=32), 0)
        self.assertEqual((got[0]['kind'], got[0]['value']), ('freezing', 30))

    def test_every_piece_a_sentence_uses_is_one_to_record(self):
        clips = voicebank.clips()
        now = datetime(2026, 12, 25, 0, 0)
        for minute in range(0, 24 * 60, 7):
            t = now.replace(hour=minute // 60, minute=minute % 60)
            for p in voicebank.time_parts(t) + voicebank.alert_parts('Tornado Warning', t, now):
                self.assertIn(p.key, clips)
        for f in (-30, 0, 120):
            w = {'status': 'live', 'station': {'temperature_f': f, 'feels_like_f': max(-30, f - 10)}}
            for p in voicebank.clock_parts(now, w, {}, {'sky': 'storm'}):
                self.assertIn(p.key, clips)

    def test_a_piece_with_no_recording_is_said_by_the_built_in_voice(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'roger'))
            with open(os.path.join(d, 'roger', 'its_7.wav'), 'wb') as f:
                f.write(speech.pcm_wav(b'\x01\x00' * 1600))
            said = []

            def run(args, **kw):
                said.append(args[-1])

                class R:
                    returncode = 0
                    stdout = _espeak_wav()
                return R()
            speech._clips.clear()
            parts = voicebank.time_parts(datetime(2026, 1, 1, 19, 5))
            data = speech.render(parts, {'speech_engine': 'roger'}, run=run, here=d)
            with wave.open(io.BytesIO(data)) as w:
                self.assertEqual(w.getframerate(), 16000)
            self.assertEqual(said, ['oh five PM.'])                    # only the missing piece

    def test_the_built_in_voice_says_the_whole_sentence_as_words_never_as_options(self):
        calls = []

        def run(args, **kw):
            calls.append(args)

            class R:
                returncode = 0
                stdout = _espeak_wav()
            return R()
        parts = [voicebank.Part(None, '-v evil', 0)]
        data = speech.render(parts, {'speech_engine': 'espeak', 'speech_voice': 'nope'}, run=run)
        self.assertEqual(calls[0][:3], ['espeak-ng', '-v', 'en-us'])
        self.assertEqual(calls[0][-2:], ['--', 'v evil'])
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual((w.getnchannels(), w.getframerate(), w.getnframes()), (1, 22050, 100))

    def test_roger_is_recorded_whole(self):
        """Every piece is on disk, at the clock's rate, and none was cut off
        (a piece ending loud was 'It's sev-', 25 Dec 2026)."""
        have = os.path.join(ROOT, 'weatherclock', 'voices', 'roger')
        missing = [k for k in voicebank.clips() if not os.path.exists(os.path.join(have, k + '.wav'))]
        self.assertEqual(missing, [])
        for k in ('its_7', 'deg_38', 'ev_tornado_warning'):
            with wave.open(os.path.join(have, k + '.wav')) as w:
                self.assertEqual((w.getframerate(), w.getnchannels()), (16000, 1))
                a = array.array('h', w.readframes(w.getnframes()))
            self.assertLess(max(abs(v) for v in a[-160:]), 2000, k)        # it fades out at the end

    def test_a_pin_speaker_cannot_talk(self):
        p = sound.Player(run=lambda *a, **k: None)
        self.assertEqual(p.speak([], {'sound_out': 'pin'}), 'Talking needs the speaker amp or a USB sound card')
        self.assertEqual(p.speak([], {'sound_out': 'off'}), 'Pick a speaker first')

    def test_the_voice_is_made_off_the_clocks_loop(self):
        """playing() is true while the sound is being made, so nothing starts
        over it, and the clock's loop never waits for it."""
        gate = threading.Event()
        started = []

        def make(parts, cfg):
            gate.wait(5)
            return speech.pcm_wav(b'\x00\x00' * 100)
        p = sound.Player(run=lambda *a, **k: started.append(a) or _Proc())
        real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:1', 'USB')
        try:
            self.assertIsNone(p.speak([], {'sound_out': 'usb'}, make=make))
            self.assertTrue(p.playing())
            self.assertEqual(started, [])
            gate.set()
            for _ in range(50):
                if started:
                    break
                threading.Event().wait(0.05)
            self.assertTrue(started)
        finally:
            sound.sound_card = real


class _Proc:
    stdin = io.BytesIO()

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0


def _espeak_wav():
    """What espeak-ng writes to a pipe: a WAV whose lengths are 0xFFFFFFFF."""
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b'\x01\x00' * 100)
    data = bytearray(buf.getvalue())
    data[4:8] = b'\xff\xff\xff\xff'
    i = data.find(b'data')
    data[i + 4:i + 8] = b'\xff\xff\xff\xff'
    return bytes(data)


class FakePlayer:
    def __init__(self):
        self.played, self.said, self.busy = [], [], False

    def play(self, sound_id, cfg, use='alerts'):
        self.played.append(sound_id)

    def speak(self, text, cfg, use='alerts'):
        self.said.append(text)

    def playing(self):
        return False

    def stop(self):
        pass


class Chime(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]
        self.p = FakePlayer()
        self.bell = ring.Ring(self.p, clock=lambda: self.t[0])

    def run_ticks(self, cfg, now, n=40):
        cfg = dict(screens.DEFAULTS, sound_out='usb', **cfg)
        for _ in range(n):
            self.bell.tick(None, cfg, now)
            self.t[0] += 1

    def test_counts_the_hours_once(self):
        self.run_ticks({'chime': 'count'}, datetime(2026, 12, 25, 15, 0))
        self.assertEqual(self.p.played, ['bell'] * 3)
        self.run_ticks({'chime': 'count'}, datetime(2026, 12, 25, 15, 0, 30))
        self.assertEqual(len(self.p.played), 3)                       # not again in the same minute

    def test_quiet_outside_its_hours_and_off_the_hour(self):
        self.run_ticks({'chime': 'sound', 'chime_hours': '8-21'}, datetime(2026, 12, 25, 23, 0))
        self.run_ticks({'chime': 'sound'}, datetime(2026, 12, 25, 14, 1))
        self.assertEqual(self.p.played, [])

    def test_never_over_a_ringing_alarm(self):
        self.bell.ringing_until = 1e9
        self.assertIsNone(self.bell.check_chime(dict(screens.DEFAULTS, chime='sound'), datetime(2026, 12, 25, 14, 0)))

    def test_say_the_hour_and_say_the_time(self):
        self.run_ticks({'chime': 'say', 'chime_hours': 'all'}, datetime(2026, 12, 25, 14, 0), n=3)
        self.assertEqual(voicebank.words(self.p.said[0]), "It's two o'clock PM.")
        self.bell.talk()
        self.run_ticks({}, datetime(2026, 12, 25, 14, 7), n=3)
        self.assertEqual(voicebank.words(self.p.said[-1]), "It's two oh seven PM.")

    def test_a_new_alert_is_read_after_its_sound(self):
        cfg = dict(screens.DEFAULTS, sound_out='usb', alert_speak=True, alert_sound_for='warning')
        now = datetime(2026, 12, 25, 14, 3)
        self.bell.tick({'alerts': []}, cfg, now)
        w = {'alerts': [{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None}]}
        for _ in range(10):
            self.bell.tick(w, cfg, now)
            self.t[0] += 1
        self.assertEqual(self.p.played, [cfg['alert_sound']])
        self.assertEqual([voicebank.words(x) for x in self.p.said], ['Tornado Warning.'])

    def test_a_button_can_say_the_time(self):
        rot = screens.Rotation()
        buttons.answer('pin', 'press', dict(screens.DEFAULTS, button_press='speak'), self.bell, rot, 0,
                       datetime(2026, 12, 25, 14, 7), False)
        self.assertTrue(self.bell._talk)

    def test_the_next_alarm(self):
        cfg = dict(screens.DEFAULTS, alarm_on=True, alarm_time='6:30', alarm_days='weekdays')
        self.assertEqual(ring.next_alarm(cfg, datetime(2026, 12, 25, 9, 0)), datetime(2026, 12, 28, 6, 30))
        self.assertIsNone(ring.next_alarm(dict(cfg, alarm_on=False), datetime(2026, 12, 25, 9, 0)))


class Trends(unittest.TestCase):
    def test_arrows_beside_temperature_and_pressure(self):
        cfg = dict(screens.DEFAULTS, show_trends=True, readings=['temp', 'pressure'])
        s = {'temperature_f': 45, 'pressure_in_hg': 30.12, 'pressure_trend': 'falling'}
        w = {'status': 'live', 'station': s, 'trends': {'temp': 'rising'}}
        temp = readings.lines_for('temp', s, w, cfg)[0].paired
        self.assertIn(pictures.token('up'), temp)
        press = readings.lines_for('pressure', s, w, cfg)[0].paired
        self.assertTrue(press.startswith('30.12'))
        self.assertTrue(press.endswith(' ' + pictures.token('down')))
        steady = readings.lines_for('pressure', dict(s, pressure_trend='steady'), w, cfg)[0].paired
        self.assertTrue(steady.endswith('→'))
        off = readings.lines_for('pressure', s, w, dict(cfg, show_trends=False))[0].paired
        self.assertIn('falling', off.lower())

    def test_an_hours_change_makes_a_trend(self):
        self.assertEqual(readings.temp_trend(2.0), 'rising')
        self.assertEqual(readings.temp_trend(-1.5), 'falling')
        self.assertIsNone(readings.temp_trend(1.0))
        self.assertIsNone(readings.temp_trend(None))

    def test_the_screen_has_a_right_arrow(self):
        self.assertEqual(lcd.encode('→'), bytes([0x7E]))


class Mqtt(unittest.TestCase):
    def test_the_packets(self):
        self.assertEqual(mqtt._varint(321), b'\xc1\x02')
        c = mqtt.connect('id', 'u', 'p', ('t', 'offline'))
        self.assertEqual(c[0], 0x10)
        self.assertEqual(c[c.index(b'MQTT') + 5], 0x02 | 0x04 | 0x20 | 0x80 | 0x40)
        self.assertEqual(mqtt.publish('a/b', 'x', retain=True), b'\x31\x06\x00\x03a/bx')

    def test_discovery_names_every_entity_once(self):
        got = mqtt.discovery('wxclock_614ca0', 'Weather Clock', '1.6.0', ['white', 'blue'])
        ids = [c['unique_id'] for _, c in got]
        self.assertEqual(len(ids), len(set(ids)))
        topics = [t for t, _ in got]
        self.assertIn('homeassistant/text/wxclock_614ca0/message/config', topics)
        self.assertIn('homeassistant/select/wxclock_614ca0/backlight/config', topics)

    def test_a_session_with_a_broker(self):
        """Connects, announces itself, sends the state, and hands a command
        from Home Assistant to the clock."""
        a, b = socket.socketpair()
        live = Live({'mqtt_on': True, 'mqtt_host': 'broker', 'mqtt_port': '1883', 'mqtt_user': 'clock',
                     'mqtt_password': 'pw'})
        acted = []
        link = mqtt.Link(live, lambda: {'temperature': 45, 'message': 'hi'}, lambda w, p: acted.append((w, p)),
                         sock=lambda addr, timeout=10: a)
        link.node = 'clock'
        seen = []

        def broker():
            r = mqtt._Reader(b)
            kind, body = mqtt.read_packet(r.wait)
            seen.append(('connect', body))
            b.sendall(b'\x20\x02\x00\x00')
            got_sub = False
            while not got_sub:
                kind, body = mqtt.read_packet(r.wait)
                if kind >> 4 == 3:
                    topic, payload, _, _ = mqtt.parse_publish(kind, body)
                    seen.append((topic, payload))
                if kind == 0x82:
                    got_sub = True
            b.sendall(mqtt.publish('weatherclock/clock/message/set', 'Dinner'))
            # wait for the state to arrive, then let the session end
            while not any(t == 'weatherclock/clock/state' for t, _ in seen):
                kind, body = mqtt.read_packet(r.wait)
                if kind >> 4 == 3:
                    seen.append(mqtt.parse_publish(kind, body)[:2])
            live.cfg['mqtt_on'] = False
        th = threading.Thread(target=broker)
        th.start()
        link.session(link.wanted())
        th.join(5)
        b.close()
        self.assertIn(b'clock', seen[0][1])                            # the user name
        topics = [t for t, _ in seen[1:]]
        self.assertIn('homeassistant/sensor/clock/temperature/config', topics)
        self.assertIn(('weatherclock/clock/status', b'online'), seen)
        self.assertIn(('message', 'Dinner'), acted)
        state = dict(seen)['weatherclock/clock/state']
        self.assertEqual(json.loads(state), {'temperature': 45})        # the message goes on its own topic

    def test_a_refusal_says_why(self):
        a, b = socket.socketpair()
        live = Live({'mqtt_on': True, 'mqtt_host': 'broker'})
        link = mqtt.Link(live, lambda: {}, lambda w, p: None, sock=lambda addr, timeout=10: a)

        def broker():
            r = mqtt._Reader(b)
            mqtt.read_packet(r.wait)
            b.sendall(b'\x20\x02\x00\x05')
        th = threading.Thread(target=broker)
        th.start()
        with self.assertRaisesRegex(OSError, 'not allowed'):
            link.session(link.wanted())
        th.join(5)
        b.close()


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({}, os.path.join(self.dir.name, 'settings.json'))
        self.shown = web.Shown()
        self.shown.set('  12:56:07 PM   ', ' Sun 12/20/2026 ', 'white', 'rounded')
        self.board = reminders.Board(os.path.join(self.dir.name, 'message.json'))
        self.doctor = health.Health(os.path.join(self.dir.name, 'health.json'))
        self.phone = notify.Notifier(self.live, opener=lambda *a, **k: _Ctx(b''), sleep=lambda s: None)
        self.srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1', state_dir=self.dir.name,
                             extras={'health': self.doctor, 'notify': self.phone, 'board': self.board})
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def post(self, path, form):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        req = urllib.request.Request(self.base + path, urllib.parse.urlencode(form).encode())
        try:
            r = urllib.request.build_opener(NoRedirect).open(req)
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        return r.status, r.read()

    def page(self):
        return urllib.request.urlopen(self.base + '/').read().decode()

    def test_a_message_from_the_page(self):
        code, _ = self.post('/message', {'text': 'Dinner at 6', 'minutes': '60', 'action': 'show'})
        self.assertEqual(code, 303)
        self.assertEqual(self.board.current()[0], 'Dinner at 6')
        self.assertIn('Dinner at 6', self.page())
        self.post('/message', {'action': 'clear'})
        self.assertIsNone(self.board.current())

    def test_reminders_save(self):
        code, body = self.post('/reminders', {'reminders': json.dumps([{'name': 'Trash', 'kind': 'weekly',
                                                                          'when': '1'}])})
        self.assertEqual((code, json.loads(body)['count']), (200, 1))
        self.assertEqual(self.live.current()['reminders'][0]['name'], 'Trash')

    def test_the_home_assistant_password_is_kept_and_never_sent_back(self):
        self.post('/mqtt', {'mqtt_on': 'True', 'mqtt_host': '192.168.1.20', 'mqtt_port': '1883',
                            'mqtt_user': 'clock', 'mqtt_password': 'S3cret-pass'})
        self.post('/mqtt', {'mqtt_on': 'True', 'mqtt_host': '192.168.1.20', 'mqtt_port': '1883',
                            'mqtt_user': 'clock', 'mqtt_password': ''})
        self.assertEqual(self.live.current()['mqtt_password'], 'S3cret-pass')
        page = self.page()
        self.assertNotIn('S3cret-pass', page)
        self.assertIn('Password · saved', page)
        backup = urllib.request.urlopen(self.base + '/backup').read().decode()
        self.assertNotIn('S3cret-pass', backup)

    def test_a_test_notification_needs_a_topic(self):
        _, body = self.post('/notify/test', {})
        self.assertEqual(json.loads(body)['error'], 'Set a topic first')

    def test_the_health_card(self):
        page = self.page()
        self.assertIn('Health', page)
        self.assertIn('Last Start', page)

    def test_the_voice_installs_without_stopping_an_update(self):
        with open(os.path.join(ROOT, 'deploy', 'install.sh')) as f:
            text = f.read()
        self.assertIn('espeak-ng', text)
        self.assertIn('|| echo', text[text.index('espeak-ng'):])


    def test_the_log_goes_on_the_card_not_armbians_memory_copy(self):
        """Armbian's RAM log reaches the card once a day: a freeze lost the
        night's log. install.sh turns it off, and only that setting."""
        import subprocess
        with open(os.path.join(ROOT, 'deploy', 'install.sh')) as f:
            text = f.read()
        start = text.index('ramlog=/etc/default/armbian-ramlog')
        snippet = text[start:text.index('fi\n', start) + 3]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'armbian-ramlog')
            with open(path, 'w') as f:
                f.write('ENABLED=true\nSIZE=50M\n')
            subprocess.run(['sh', '-c', snippet.replace('/etc/default/armbian-ramlog', path)], check=True)
            with open(path) as f:
                self.assertEqual(f.read(), 'ENABLED=false\nSIZE=50M\n')


if __name__ == '__main__':
    unittest.main()
