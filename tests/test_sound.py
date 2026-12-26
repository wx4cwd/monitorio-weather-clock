"""Sound: the sounds, the player, when alerts and the alarm clock sound, and
the Sound tab."""

import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
import time
import wave
import io
from datetime import datetime, timedelta, timezone

from weatherclock import ring, screens, settings, sound, web

CST = timezone(timedelta(hours=-6))
MON_630 = datetime(2026, 12, 21, 6, 30, 5, tzinfo=CST)       # a Monday


class Sounds(unittest.TestCase):
    def test_the_weather_radio_pin_tones_are_its_two_pitch_warble(self):
        steps = sound.pin_programs()['weather-radio']
        pitches = {hz for hz, _ in steps}
        self.assertTrue(pitches <= {805, 2129, 2131}, pitches)
        self.assertEqual([hz > 1000 for hz, _ in steps[:4]], [False, True, False, True])
        self.assertAlmostEqual(sum(ms for _, ms in steps) / 1000, 4.0, delta=0.1)

    def test_every_built_in_plays_on_a_pin_and_a_usb_speaker(self):
        for sid, _, _ in sound.BUILTIN:
            self.assertTrue(sound.steps_for(sid), sid)
            data = sound.wav_for(sid)
            self.assertTrue(data.startswith(b'RIFF'), sid)

    def test_steps_are_numbers_in_range_or_nothing(self):
        self.assertEqual(sound.clean_steps([[1000, 200], ['0', '100']]), [[1000, 200], [0, 100]])
        for bad in ([], [[50, 100]], [[1000, 5]], [[1000, 3000]], [[0, 100]], [['x', 1]], [[1000, 2000]] * 8,
                    'notes', [[1000, 100]] * 129):
            self.assertIsNone(sound.clean_steps(bad), bad)

    def test_your_own_sounds_keep_a_plain_name_and_good_steps(self):
        got = sound.clean_custom([{'name': 'Wake Up', 'steps': [[880, 200]]},
                                  {'name': '<script>', 'steps': [[880, 200]]},
                                  {'name': 'Bad', 'steps': [[9, 9]]}] + [{'name': 'x', 'steps': [[440, 100]]}] * 20)
        self.assertEqual(got[0], {'name': 'Wake Up', 'steps': [[880, 200]]})
        self.assertEqual(len(got), sound.CUSTOM_MAX)
        self.assertNotIn('<script>', json.dumps(got))
        self.assertIn(('custom:0', 'Wake Up'), sound.choices(got))
        self.assertEqual(sound.steps_for('custom:0', got), [[880, 200]])
        self.assertIsNone(sound.steps_for('custom:99', got))

    def test_volume_scales_a_recording(self):
        def peak(data):
            with wave.open(io.BytesIO(data)) as w:
                frames = w.readframes(w.getnframes())
            return max(abs(int.from_bytes(frames[i:i + 2], 'little', signed=True)) for i in range(0, len(frames), 2))
        full, half = peak(sound.wav_for('step-down', volume=100)), peak(sound.wav_for('step-down', volume=50))
        self.assertAlmostEqual(half / full, 0.5, delta=0.01)

    def test_the_usb_speaker_is_never_the_hdmi_output(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write(' 0 [sun9ihdmi      ]: sun9i-hdmi - sun9i-hdmi\n'
                    ' 1 [Device         ]: USB-Audio - USB PnP Sound Device\n')
        try:
            self.assertEqual(sound.usb_card(f.name), 'plughw:1')
        finally:
            os.unlink(f.name)

    def test_a_pin_the_screen_could_be_using_is_refused(self):
        self.assertEqual(sound.main(['pin', 'PA7', '50', '[[1000, 100]]']), 2)


class FakeProc:
    def __init__(self, args, **kw):
        self.args, self.done = args, False
        self.stdin = io.BytesIO()
        self.stdin.close = lambda: None

    def poll(self):
        return 0 if self.done else None

    def terminate(self):
        self.done = True

    def wait(self, timeout=None):
        return 0


class Player(unittest.TestCase):
    def setUp(self):
        self.started = []

        def run(args, **kw):
            p = FakeProc(args, **kw)
            self.started.append(p)
            return p
        self.player = sound.Player(run=run)

    def test_no_speaker_picked_plays_nothing_and_says_so(self):
        self.assertEqual(self.player.play('weather-radio', {'sound_out': 'off'}), 'Pick a speaker first')
        self.assertEqual(self.started, [])

    def test_a_pin_sound_plays_in_its_own_process_and_a_new_one_ends_it(self):
        cfg = {'sound_out': 'pin', 'sound_pin': 'PA6', 'sound_volume': 50}
        self.assertIsNone(self.player.play('weather-radio', cfg))
        args = self.started[0].args
        self.assertEqual(args[1:6], ['-m', 'weatherclock.sound', 'pin', 'PA6', '50'])
        self.assertEqual(json.loads(args[6])[:2], sound.pin_programs()['weather-radio'][:2])
        self.player.play('step-down', cfg)
        self.assertTrue(self.started[0].done)
        self.assertTrue(self.player.playing())

    def test_the_alarm_can_ring_on_a_piezo_of_its_own_while_alerts_play_on_usb(self):
        cfg = {'sound_out': 'usb', 'sound_volume': 50, 'alarm_out': 'pin', 'alarm_pin': 'PA13'}
        self.assertIsNone(self.player.play('alarm-clock', cfg, use='alarm'))
        self.assertEqual(self.started[0].args[1:6], ['-m', 'weatherclock.sound', 'pin', 'PA13', '50'])

    def test_same_as_weather_alerts_rings_the_alarm_on_the_alerts_speaker(self):
        cfg = {'sound_out': 'pin', 'sound_pin': 'PA6', 'sound_volume': 50, 'alarm_out': 'same', 'alarm_pin': 'PA13'}
        self.player.play('alarm-clock', cfg, use='alarm')
        self.assertEqual(self.started[0].args[4], 'PA6')

    def test_an_alarm_set_to_no_sound_stays_silent_whatever_the_alerts_use(self):
        cfg = {'sound_out': 'pin', 'alarm_out': 'off'}
        self.assertEqual(self.player.play('alarm-clock', cfg, use='alarm'), 'Pick a speaker first')
        self.assertEqual(self.started, [])
        self.assertIsNone(self.player.play('weather-radio', cfg))          # alerts still play


class Ringing(unittest.TestCase):
    def setUp(self):
        self.clock = [0.0]
        self.played, self.uses = [], []
        test = self

        class P:
            def playing(self):
                return False

            def play(self, sid, cfg, steps=None, use='alerts'):
                test.played.append(sid)
                test.uses.append(use)

            def stop(self):
                test.played.append('stop')
        self.ring = ring.Ring(P(), clock=lambda: self.clock[0])
        self.cfg = dict(screens.DEFAULTS, sound_out='usb')

    def alerts(self, *events):
        return {'alerts': [{'event': e, 'tier': t, 'ends': None} for e, t in events]}

    def tick(self, w, now=MON_630.replace(hour=14), cfg=None):
        self.ring.tick(w, cfg or self.cfg, now)
        self.clock[0] += 5

    def test_an_alert_already_in_force_when_the_clock_starts_is_not_news(self):
        self.tick(self.alerts(('Tornado Warning', 'warning')))
        self.tick(self.alerts(('Tornado Warning', 'warning')))
        self.assertEqual(self.played, [])

    def test_a_new_warning_sounds_once_and_a_watch_only_when_asked(self):
        self.tick(self.alerts())
        self.tick(self.alerts(('Tornado Watch', 'watch')))
        self.assertEqual(self.played, [])                        # warnings only, the default
        self.tick(self.alerts(('Tornado Watch', 'watch'), ('Tornado Warning', 'warning')))
        self.tick(self.alerts(('Tornado Watch', 'watch'), ('Tornado Warning', 'warning')))
        self.assertEqual(self.played, ['weather-radio'])

    def test_an_alert_plays_on_the_alerts_speaker(self):
        self.tick(self.alerts())
        self.tick(self.alerts(('Tornado Warning', 'warning')))
        self.assertEqual(self.uses, ['alerts'])

    def test_an_emergency_sounds_three_times(self):
        self.tick(self.alerts())
        for _ in range(5):
            self.tick(self.alerts(('Tornado Emergency', 'emergency')))
        self.assertEqual(self.played, ['weather-radio'] * 3)

    def test_quiet_nights_keep_only_warnings(self):
        cfg = dict(self.cfg, alert_sound_for='advisory', sound_quiet_night=True, night_off='22:00', night_on='6:00')
        night = MON_630.replace(hour=23)
        self.tick(self.alerts(), night, cfg)
        self.tick(self.alerts(('Wind Advisory', 'advisory')), night, cfg)
        self.assertEqual(self.played, [])
        self.tick(self.alerts(('Wind Advisory', 'advisory'), ('Severe Thunderstorm Warning', 'warning')), night, cfg)
        self.assertEqual(self.played, ['weather-radio'])

    def test_the_alarm_rings_at_its_minute_on_its_days_until_its_time_is_up(self):
        cfg = dict(self.cfg, alarm_on=True, alarm_time='06:30', alarm_days='weekdays', alarm_minutes=1)
        self.ring.tick(None, cfg, MON_630)
        self.assertTrue(self.ring.ringing)
        self.assertEqual(self.played, ['alarm-clock'])
        self.assertEqual(self.uses, ['alarm'])                       # on the alarm's own speaker
        self.clock[0] += 61
        self.ring.tick(None, cfg, MON_630.replace(minute=31))
        self.assertFalse(self.ring.ringing)
        self.ring.tick(None, cfg, MON_630)                         # the same minute again: rung already
        self.assertFalse(self.ring.ringing)
        sat = MON_630 + timedelta(days=5)
        self.ring.tick(None, cfg, sat)
        self.assertFalse(self.ring.ringing)

    def test_stop_ends_the_ringing(self):
        cfg = dict(self.cfg, alarm_on=True, alarm_time='6:30', alarm_days='every')
        self.ring.tick(None, cfg, MON_630)
        self.ring.stop()
        self.assertFalse(self.ring.ringing)
        self.assertEqual(self.played[-1], 'stop')

    def test_the_screen_says_wake_up_between_two_bells(self):
        from weatherclock import alarmui
        a, b, color, glyphs = alarmui.ringing(MON_630, {'calm_color': 'green', 'alarm_ring_light': 'normal'}, 0)
        self.assertIn('Wake Up', b)
        self.assertEqual((a.strip()[:5], color, len(glyphs)), ('6:30:', 'green', 8))


class Saving(unittest.TestCase):
    def test_sound_picks_and_the_alarm_time_are_checked(self):
        self.assertEqual(settings.clean({'alert_sound': 'weather-radio', 'alarm_sound': 'custom:2',
                                         'alarm_time': '06:45'}),
                         {'alert_sound': 'weather-radio', 'alarm_sound': 'custom:2', 'alarm_time': '06:45'})
        self.assertEqual(settings.clean({'alert_sound': '../../etc/passwd', 'alarm_time': '25:00'}), {})
        self.assertEqual(settings.clean({'alarm_out': 'pin', 'alarm_pin': 'PA13'}), {'alarm_out': 'pin', 'alarm_pin': 'PA13'})
        self.assertEqual(settings.clean({'alarm_out': 'loud', 'alarm_pin': 'PA7'}), {})   # PA7 drives the screen


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({}, os.path.join(self.dir.name, 'settings.json'))
        self.asked, self.stopped, self.uses = [], [], []
        test = self

        class P:
            def play(self, sid, cfg, steps=None, use='alerts'):
                test.asked.append((sid, steps))
                test.uses.append(use)
                return None

        class R:
            def stop(self):
                test.stopped.append(1)
        self.srv = web.serve(self.live, web.Shown(), port=0, host='127.0.0.1', player=P(), ring=R())
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.headers.get('content-type'), r.read()

    def post(self, path, form):
        req = urllib.request.Request(self.base + path, urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_a_sound_is_heard_on_the_page_as_the_speaker_plays_it(self):
        kind, data = self.get('/sounds/weather-radio.wav')
        self.assertEqual((kind, data[:4]), ('audio/wav', b'RIFF'))
        recorded = data
        self.live.update({'sound_out': 'pin'})
        _, data = self.get('/sounds/weather-radio.wav')
        self.assertNotEqual(data, recorded)                       # the buzzer's tones, not the recording
        self.assertEqual(json.loads(self.get('/sounds/weather-radio.json')[1])[0], [805, 140])

    def test_play_on_clock_takes_a_sound_or_checked_steps(self):
        self.assertEqual(self.post('/sound/play', {'id': 'double-burst'}), (200, {'ok': True}))
        self.assertEqual(self.post('/sound/play', {'steps': '[[880, 200]]'})[0], 200)
        self.assertEqual(self.asked, [('double-burst', None), ('', [[880, 200]])])
        self.assertEqual(self.post('/sound/play', {'steps': '[[880, 99999]]'})[0], 400)
        self.assertEqual(len(self.asked), 2)

    def test_the_alarm_s_play_buttons_use_the_alarm_s_speaker(self):
        self.live.update({'sound_out': 'usb', 'alarm_out': 'pin'})
        page = self.get('/')[1].decode()
        self.assertIn('name="alarm_out"', page)
        self.assertIn('data-clock="alarm-clock" data-use="alarm"', page)
        self.assertIn('data-clock="weather-radio" data-use="alerts"', page)
        recorded = self.get('/sounds/weather-radio.wav')[1]
        self.assertNotEqual(self.get('/sounds/weather-radio.wav?use=alarm')[1], recorded)   # the piezo's tones
        self.post('/sound/play', {'id': 'alarm-clock', 'use': 'alarm'})
        self.post('/sound/play', {'id': 'weather-radio'})
        self.assertEqual(self.uses, ['alarm', 'alerts'])

    def test_stop_ends_the_alarm(self):
        self.assertEqual(self.post('/sound/stop', {}), (200, {'ok': True}))
        self.assertEqual(self.stopped, [1])

    def test_your_own_sound_is_offered_everywhere_once_saved(self):
        req = urllib.request.Request(self.base + '/', urllib.parse.urlencode(
            {'custom_sounds': json.dumps([{'name': 'Porch Bell', 'steps': [[660, 300], [0, 100], [880, 300]]}])}).encode(),
            headers={'x-auto': '1'})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)
        _, page = self.get('/')
        page = page.decode()
        self.assertIn('id="tab-sound"', page)
        self.assertEqual(page.count('value="custom:0"'), 6)        # the alert sound, the chime, Alarms 1, 2 and 3, and Speaker Tuning's Compare With
        self.assertIn('Porch Bell', page)


if __name__ == '__main__':
    unittest.main()


class SoundCard(unittest.TestCase):
    CARDS = (' 0 [max98357a      ]: simple-card - max98357a\n'
             ' 1 [sun9ihdmi      ]: sun9i-hdmi - sun9i-hdmi\n')

    def test_the_i2s_amp_is_found_as_the_sound_card_and_never_the_hdmi(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write(self.CARDS)
        try:
            self.assertEqual(sound.sound_card(f.name), ('plughw:0', 'max98357a'))
        finally:
            os.unlink(f.name)

    def test_the_i2s_amp_never_plays_above_75_percent_and_a_usb_adapter_is_not_capped(self):
        # a full-volume tone through it browned the owner's board out
        self.assertEqual(sound.card_volume(100, 'max98357a'), 75)
        self.assertEqual(sound.card_volume(50, 'max98357a'), 50)
        self.assertEqual(sound.card_volume(100, 'Device'), 100)

    def test_the_player_plays_the_amp_at_the_capped_volume(self):
        sent = []

        class P(FakeProc):
            pass

        def run(args, **kw):
            p = P(args, **kw)
            sent.append(p)
            return p
        player = sound.Player(run=run)
        real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:0', 'max98357a')
        try:
            self.assertIsNone(player.play('double-burst', {'sound_out': 'usb', 'sound_volume': 100}))
        finally:
            sound.sound_card = real
        deadline = time.time() + 2
        while not sent[0].stdin.getvalue() and time.time() < deadline:
            time.sleep(0.01)
        capped = sent[0].stdin.getvalue()
        self.assertEqual(capped, sound.stereo(sound.wav_for('double-burst', [], 75)))


class Volume(unittest.TestCase):
    def test_volume_goes_in_five_percent_steps(self):
        self.assertEqual(settings.clean({'sound_volume': 85}), {'sound_volume': 85})
        self.assertEqual(settings.clean({'sound_volume': 5}), {'sound_volume': 5})
        self.assertEqual(settings.clean({'sound_volume': 75}), {'sound_volume': 75})   # what was saved before
        self.assertEqual(settings.clean({'sound_volume': 7}), {})
        self.assertEqual(settings.clean({'sound_volume': 0}), {})
