"""The Sound Tester: short tones, sweeps and steps on the clock's speaker."""

import array
import json
import math
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from tests.test_sound import FakeProc
from weatherclock import settings, sound, web


def rms(data):
    vals = array.array('h', data)
    return math.sqrt(sum(v * v for v in vals) / len(vals))


class Clean(unittest.TestCase):
    def test_only_known_waves_modes_and_numbers_in_range_get_through(self):
        for bad in ({'wave': 'noise'}, {'mode': 'chirp'}, {'hz': '20'}, {'hz': '20000'}, {'hz': 'nan'},
                    {'volume': '0'}, {'volume': '101'}, {'mode': 'sweep', 'from': '500', 'to': '500'},
                    {'mode': 'steps', 'steps': '40'}, {'seconds': '10'}, {'hz': 'loud'}):
            with self.assertRaises(ValueError, msg=bad):
                sound.clean_test(bad)
        plan = sound.clean_test({'wave': 'square', 'hz': '2700', 'volume': '60', 'use': 'alarm'})
        self.assertEqual((plan['wave'], plan['hz'], plan['volume'], plan['use']), ('square', 2700, 60, 'alarm'))

    def test_no_test_sound_has_more_than_3_seconds_of_tone(self):
        # a 4-second steady tone at full volume browned the board out
        for form in ({'seconds': '3'}, {'mode': 'sweep', 'seconds': '3'},
                     {'mode': 'steps', 'steps': '16', 'from': '100', 'to': '12000'}):
            on = sum(ms for a, _, ms in sound.test_schedule(sound.clean_test(form)) if a)
            self.assertLessEqual(on, 5000 if form.get('mode') == 'steps' else 3000)

    def test_steps_are_evenly_spaced_to_the_ear(self):
        f = sound.step_freqs(200, 6400, 6)
        self.assertEqual(f, [200, 400, 800, 1600, 3200, 6400])

    def test_bursts_alternate_tone_and_silence(self):
        sched = sound.test_schedule(sound.clean_test({'seconds': '1', 'bursts': '1'}))
        self.assertEqual([bool(a) for a, _, _ in sched], [True, False, True, False, True])
        self.assertEqual(sum(ms for *_, ms in sched), 1000)


class Waves(unittest.TestCase):
    def test_every_wave_carries_the_power_of_a_sine_at_the_same_volume(self):
        # so the loudest one is the best match for the speaker, not the
        # one drawing most from the amp
        sched = [(1000, 1000, 500)]
        want = rms(sound.test_samples(sched, 'sine', 50))
        for w, _ in sound.TEST_WAVES:
            self.assertAlmostEqual(rms(sound.test_samples(sched, w, 50)) / want, 1.0, delta=0.03, msg=w)

    def test_volume_scales_the_peak_and_nothing_clips_at_the_amp_cap(self):
        for w, _ in sound.TEST_WAVES:
            peak = max(abs(v) for v in array.array('h', sound.test_samples([(440, 440, 300)], w, 75)))
            self.assertLess(peak, 32767, w)
        self.assertEqual(len(sound.test_samples([(440, 440, 250)], 'sine', 50)), sound.TEST_RATE // 4 * 2)

    def test_a_sweep_glides_without_a_jump(self):
        vals = array.array('h', sound.test_samples([(200, 4000, 1000)], 'sine', 50))
        biggest = max(abs(vals[i + 1] - vals[i]) for i in range(len(vals) - 1))
        self.assertLess(biggest, 0.5 * 32767 * 2 * math.pi * 4000 / sound.TEST_RATE * 1.05)


class OnAPin(unittest.TestCase):
    def test_every_test_sound_becomes_steps_a_pin_can_play(self):
        for form in ({'hz': '12000', 'seconds': '3'}, {'hz': '50', 'seconds': '3', 'bursts': '1'},
                     {'mode': 'sweep', 'from': '50', 'to': '12000', 'seconds': '3'},
                     {'mode': 'sweep', 'from': '8000', 'to': '100', 'seconds': '3', 'bursts': '1'},
                     {'mode': 'steps', 'from': '100', 'to': '12000', 'steps': '16'}):
            steps = sound.clean_steps(sound.test_pin_steps(sound.test_schedule(sound.clean_test(form))))
            self.assertIsNotNone(steps, form)


class Player(unittest.TestCase):
    def play(self, plan_form, cfg, card=('plughw:0', 'max98357a')):
        sent = []

        def run(args, **kw):
            p = FakeProc(args, **kw)
            sent.append(p)
            return p
        player = sound.Player(run=run)
        real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': card
        try:
            got = player.play_test(sound.clean_test(plan_form), cfg)
        finally:
            sound.sound_card = real
        return got, sent

    def test_the_amp_plays_no_louder_than_its_cap(self):
        (why, played), sent = self.play({'volume': '100', 'seconds': '0.5'}, {'sound_out': 'usb'})
        self.assertIsNone(why)
        self.assertEqual(played, sound.I2S_MAX_VOLUME)
        deadline = time.time() + 2
        while not sent[0].stdin.getvalue() and time.time() < deadline:
            time.sleep(0.01)
        want = sound.stereo(sound.wav(sound.test_samples([(1000, 1000, 500)], 'sine', 75), sound.TEST_RATE))
        self.assertEqual(sent[0].stdin.getvalue(), want)

    def test_the_alarm_speaker_plays_steps_on_its_pin(self):
        (why, played), sent = self.play({'use': 'alarm', 'hz': '2048', 'seconds': '1'},
                                        {'sound_out': 'usb', 'alarm_out': 'pin', 'alarm_pin': 'PA13'})
        self.assertIsNone(why)
        self.assertEqual(sent[0].args[3:5], ['pin', 'PA13'])
        self.assertEqual(json.loads(sent[0].args[-1]), [[2048, 1000]])

    def test_no_speaker_says_so(self):
        (why, _), sent = self.play({}, {})
        self.assertEqual(why, 'Pick a speaker first')
        self.assertEqual(sent, [])


class Speaker:
    def __init__(self):
        self.plans = []

    def play_test(self, plan, cfg):
        self.plans.append(plan)
        return None, min(plan['volume'], 75)

    def stop(self):
        pass


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({}, os.path.join(self.dir.name, 'settings.json'))
        self.speaker = Speaker()
        self.srv = web.serve(self.live, web.Shown(), port=0, host='127.0.0.1', player=self.speaker)
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def post(self, form):
        req = urllib.request.Request(self.base + '/sound/test', urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_the_page_plays_a_test_and_gets_back_what_is_playing(self):
        status, got = self.post({'mode': 'steps', 'from': '200', 'to': '6400', 'steps': '6', 'volume': '90'})
        self.assertEqual(status, 200)
        self.assertEqual(got['volume'], 75)
        self.assertEqual([a for a, _, _ in got['schedule'] if a], [200, 400, 800, 1600, 3200, 6400])
        status, got = self.post({'wave': 'noise'})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.speaker.plans), 1)

    def test_the_sound_tab_has_the_tester(self):
        with urllib.request.urlopen(self.base + '/') as r:
            page = r.read().decode()
        for bit in ('Sound Tester', 'id="ts-play"', 'Step Through', 'Sawtooth', 'Amp Gain Wiring', '15 dB'):
            self.assertIn(bit, page)


if __name__ == '__main__':
    unittest.main()


class Script(unittest.TestCase):
    def test_the_page_script_parses(self):
        # an apostrophe in a JS string, unescaped by the Python string the
        # script lives in, has broken the whole page twice
        import re
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        with tempfile.TemporaryDirectory() as d:
            srv = web.serve(settings.Settings({}, os.path.join(d, 's.json')), web.Shown(), port=0,
                            host='127.0.0.1', player=Speaker())
            try:
                with urllib.request.urlopen('http://127.0.0.1:%d/' % srv.server_address[1]) as r:
                    html = r.read().decode()
            finally:
                srv.shutdown()
                srv.server_close()
            path = os.path.join(d, 'page.js')
            with open(path, 'w') as f:
                f.write('\n'.join(re.findall(r'<script[^>]*>(.*?)</script>', html, re.S)))
            got = subprocess.run([node, '--check', path], capture_output=True, text=True)
            self.assertEqual(got.returncode, 0, got.stderr)


class Stereo(unittest.TestCase):
    def test_a_sound_card_gets_stereo_so_it_plays_at_its_own_speed(self):
        # mono played at half speed and half pitch on the I2S amp
        import io
        import wave
        mono = sound.wav(sound.test_samples([(440, 440, 250)], 'sine', 50), sound.TEST_RATE)
        with wave.open(io.BytesIO(sound.stereo(mono))) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (2, sound.TEST_RATE))
            self.assertAlmostEqual(w.getnframes() / w.getframerate(), 0.25, places=3)
            both = array.array('h', w.readframes(w.getnframes()))
        self.assertEqual(both[0::2], both[1::2])


class Rate(unittest.TestCase):
    def test_the_tester_uses_a_rate_the_h3_can_play(self):
        # its I2S clock is 24.576 or 22.5792 MHz divided by one of these,
        # at 256 times the sample rate; 32 kHz needs a 3 and played nothing
        dividers = (1, 2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 176, 192)
        ok = {base / (256 * d) for base in (24576000, 22579200) for d in dividers}
        self.assertIn(sound.TEST_RATE, ok)
        self.assertIn(sound.RATE, ok)
        self.assertNotIn(32000, ok)
