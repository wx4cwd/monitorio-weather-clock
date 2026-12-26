"""The 1.6 features: the Health card, phone notifications, the hourly chime,
the talking clock, messages, reminders, trend arrows and Home Assistant."""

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
                          settings, sound, speech, web)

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
    def test_the_time_as_it_is_said(self):
        tw = speech.time_words
        self.assertEqual(tw(datetime(2026, 1, 1, 19, 5)), '7 oh 5 P M')
        self.assertEqual(tw(datetime(2026, 1, 1, 12, 0)), 'noon')
        self.assertEqual(tw(datetime(2026, 1, 1, 0, 0)), 'midnight')
        self.assertEqual(tw(datetime(2026, 1, 1, 9, 0)), "9 o'clock A M")
        self.assertEqual(tw(datetime(2026, 1, 1, 19, 45), '24h'), '19 45')

    def test_say_the_time(self):
        w = {'status': 'live', 'station': {'temperature_f': 38.2, 'feels_like_f': 28},
             'alerts': [{'event': 'Winter Storm Warning', 'tier': 'warning'}]}
        out = speech.clock_words(datetime(2026, 12, 25, 9, 30), w, {}, {'sky': 'cloud', 'days': [
            {'date': '2026-12-25', 'high_f': 52, 'rain_pct': 40}]})
        self.assertEqual(out, "It's 9 30 A M. 38 degrees, feels like 28 degrees and cloudy. "
                              "High today 52 degrees, with a 40 percent chance of rain. "
                              "A Winter Storm Warning is in effect.")

    def test_an_alert_read_out(self):
        self.assertEqual(speech.alert_words('Tornado Warning', ' until 4:45 PM'), 'Tornado Warning, until 4 45 P M.')
        self.assertEqual(speech.alert_words('Flood Watch', ' until Mon 6:00 AM'),
                         "Flood Watch, until Monday 6 o'clock A M.")

    def test_the_words_go_to_the_voice_as_words_never_as_options(self):
        calls = []

        def run(args, **kw):
            calls.append(args)

            class R:
                returncode = 0
                stdout = _espeak_wav()
            return R()
        data = speech.wav('-v evil', {'speech_voice': 'nope'}, run=run)
        self.assertEqual(calls[0][:3], ['espeak-ng', '-v', 'en-us'])
        self.assertEqual(calls[0][-2:], ['--', 'v evil'])
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual((w.getnchannels(), w.getframerate(), w.getnframes()), (1, 22050, 100))
        self.assertIsNone(speech.wav('   ', {}, run=run))

    def test_a_pin_speaker_cannot_talk(self):
        p = sound.Player(run=lambda *a, **k: None)
        self.assertEqual(p.speak('hi', {'sound_out': 'pin'}), 'Talking needs the speaker amp or a USB sound card')
        self.assertEqual(p.speak('hi', {'sound_out': 'off'}), 'Pick a speaker first')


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
        self.assertEqual(self.p.said, ["It's 2 o'clock P M."])
        self.bell.talk()
        self.run_ticks({}, datetime(2026, 12, 25, 14, 7), n=3)
        self.assertTrue(self.p.said[-1].startswith("It's 2 oh 7 P M."))

    def test_a_new_alert_is_read_after_its_sound(self):
        cfg = dict(screens.DEFAULTS, sound_out='usb', alert_speak=True, alert_sound_for='warning')
        now = datetime(2026, 12, 25, 14, 3)
        self.bell.tick({'alerts': []}, cfg, now)
        w = {'alerts': [{'event': 'Tornado Warning', 'tier': 'warning', 'ends': None}]}
        for _ in range(10):
            self.bell.tick(w, cfg, now)
            self.t[0] += 1
        self.assertEqual(self.p.played, [cfg['alert_sound']])
        self.assertEqual(self.p.said, ['Tornado Warning.'])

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


class ElevenLabs(unittest.TestCase):
    CFG = {'speech_engine': 'elevenlabs', 'elevenlabs_key': 'sk_' + 'a' * 40,
           'elevenlabs_voice': 'EXAVITQu4vr4xnSDxMaL', 'elevenlabs_model': 'eleven_flash_v2_5'}

    def opener(self, reply=b'\x01\x00' * 2205, error=None):
        asked = []

        def open_(req, timeout=15):
            asked.append(req)
            if error:
                raise error
            return _Ctx(reply)
        return open_, asked

    def test_a_sentence_from_elevenlabs_kept_on_the_card(self):
        with tempfile.TemporaryDirectory() as d:
            op, asked = self.opener()
            data = speech.wav("It's 7:05 PM.", self.CFG, opener=op, cache=d)
            with wave.open(io.BytesIO(data)) as w:
                self.assertEqual((w.getframerate(), w.getnframes()), (22050, 2205))
            req = asked[0]
            self.assertIn('/text-to-speech/EXAVITQu4vr4xnSDxMaL?output_format=pcm_22050', req.full_url)
            self.assertEqual(req.get_header('Xi-api-key'), self.CFG['elevenlabs_key'])
            self.assertEqual(json.loads(req.data), {'text': "It's 7:05 PM.", 'model_id': 'eleven_flash_v2_5'})
            self.assertEqual(speech.wav("It's 7:05 PM.", self.CFG, opener=op, cache=d), data)
            self.assertEqual(len(asked), 1)                            # the second time from the card

    def test_when_elevenlabs_cannot_answer_the_built_in_voice_speaks(self):
        err = urllib.error.HTTPError('u', 401, 'no', {}, io.BytesIO(b'{"detail":{"status":"quota_exceeded"}}'))
        op, _ = self.opener(error=err)

        def run(args, **kw):
            class R:
                returncode = 0
                stdout = _espeak_wav()
            return R()
        data = speech.wav('Hello.', self.CFG, run=run, opener=op, cache='')
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual(w.getframerate(), 22050)                  # eSpeak's own
        self.assertEqual(speech.last_error[1], 'No ElevenLabs characters left this month')

    def test_without_a_key_it_is_the_built_in_voice(self):
        self.assertFalse(speech.natural({'speech_engine': 'elevenlabs'}))
        self.assertTrue(speech.natural(self.CFG))

    def test_the_words_read_naturally(self):
        tw = speech.time_words
        self.assertEqual(tw(datetime(2026, 1, 1, 19, 5), natural=True), '7:05 PM')
        self.assertEqual(tw(datetime(2026, 1, 1, 21, 0), natural=True), '9 PM')
        self.assertEqual(speech.alert_words('Tornado Warning', ' until 4:45 PM', True),
                         'Tornado Warning, until 4:45 PM.')

    def test_the_voice_is_made_off_the_clocks_loop(self):
        """playing() is true while the voice is being made, so nothing starts
        over it, and the loop never waits for ElevenLabs."""
        gate = threading.Event()
        started = []

        def make(text, cfg):
            gate.wait(5)
            return speech.pcm_wav(b'\x00\x00' * 100)
        p = sound.Player(run=lambda *a, **k: started.append(a) or _Proc())
        real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:1', 'USB')
        try:
            self.assertIsNone(p.speak('hi', dict(self.CFG, sound_out='usb'), make=make))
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

    def test_the_elevenlabs_key_is_kept_and_never_sent_back(self):
        key = 'sk_' + 'b7' * 20
        self.post('/voice', {'speech_engine': 'elevenlabs', 'elevenlabs_key': key,
                             'elevenlabs_voice': 'CwhRBWXzGAHq8TQ4Fs17', 'elevenlabs_model': 'eleven_v4'})
        self.post('/voice', {'speech_engine': 'elevenlabs', 'elevenlabs_key': '',
                             'elevenlabs_voice': 'JBFqnCBsd6RMkjVDRZzb', 'elevenlabs_model': 'eleven_v4'})
        cur = self.live.current()
        self.assertEqual((cur['elevenlabs_key'], cur['elevenlabs_voice']), (key, 'JBFqnCBsd6RMkjVDRZzb'))
        page = self.page()
        self.assertNotIn(key, page)
        self.assertIn('API key · saved', page)
        self.assertNotIn(key, urllib.request.urlopen(self.base + '/backup').read().decode())
        self.post('/voice', {'action': 'forget'})
        self.assertFalse(self.live.current()['elevenlabs_key'])
        self.assertEqual(self.live.current()['speech_engine'], 'espeak')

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


if __name__ == '__main__':
    unittest.main()
