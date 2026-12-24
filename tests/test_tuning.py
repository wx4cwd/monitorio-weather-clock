"""Speaker Tuning: the equalizer between every sound and the speaker amp."""

import array
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import wave

from weatherclock import settings, sound, tuning, web

RATE = 16000


def tone(hz, seconds=0.5, level=0.5, rate=RATE):
    n = int(rate * seconds)
    return array.array('h', (int(32767 * level * math.sin(2 * math.pi * hz * i / rate)) for i in range(n))).tobytes()


def rms(samples, skip=0.1, rate=RATE):
    a = array.array('h', samples)[int(rate * skip):]
    return math.sqrt(sum(v * v for v in a) / len(a))


def db(after, before):
    return 20 * math.log10(rms(after) / rms(before))


def peak(samples):
    return max(abs(v) for v in array.array('h', samples))


class Clean(unittest.TestCase):
    def test_anything_odd_comes_back_as_the_default_or_in_range(self):
        self.assertEqual(tuning.clean('not json'), tuning.DEFAULT)
        self.assertEqual(tuning.clean(None), tuning.DEFAULT)
        t = tuning.clean({'on': 'false', 'low_cut': 333, 'bass': 40, 'treble': '-99', 'guard': 'loud',
                          'cuts': [{'hz': 30}, {'hz': '1820', 'db': -50, 'width': 'huge'}, 'x', {'hz': 640, 'db': -6}]})
        self.assertEqual(t, {'on': False, 'low_cut': 0, 'bass': 12, 'treble': -12, 'guard': 'off',
                             'cuts': [{'hz': 640, 'db': -6, 'width': 'medium'},
                                      {'hz': 1820, 'db': -18, 'width': 'medium'}]})

    def test_no_more_than_eight_cuts(self):
        t = tuning.clean({'cuts': [{'hz': 100 * (i + 1)} for i in range(12)]})
        self.assertEqual(len(t['cuts']), tuning.MAX_CUTS)

    def test_settings_keep_the_tuning_cleaned(self):
        got = settings.clean({'speaker_tuning': json.dumps({'low_cut': 250, 'bass': 'x'})})
        self.assertEqual(got['speaker_tuning']['low_cut'], 250)
        self.assertEqual(got['speaker_tuning']['bass'], 0)


class Filters(unittest.TestCase):
    def test_a_cut_is_as_deep_as_asked_at_its_pitch_and_gone_an_octave_away(self):
        t = {'cuts': [{'hz': 1000, 'db': -9, 'width': 'narrow'}]}
        at, below, above = tuning.response(t, [1000, 500, 2000])
        self.assertAlmostEqual(at, -9, delta=0.05)
        self.assertGreater(below, -0.5)
        self.assertGreater(above, -0.5)

    def test_a_wide_cut_reaches_further_than_a_narrow_one(self):
        narrow = tuning.response({'cuts': [{'hz': 1000, 'db': -9, 'width': 'narrow'}]}, [1414])[0]
        wide = tuning.response({'cuts': [{'hz': 1000, 'db': -9, 'width': 'wide'}]}, [1414])[0]
        self.assertLess(wide, narrow - 2)

    def test_low_cut_is_three_down_at_its_frequency_and_steep_below(self):
        at, octave_down, above = tuning.response({'low_cut': 400}, [400, 200, 1600])
        self.assertAlmostEqual(at, -3.01, delta=0.1)
        self.assertLess(octave_down, -23)                  # 24 dB an octave
        self.assertGreater(above, -0.1)

    def test_bass_and_treble_are_shelves(self):
        low, mid = tuning.response({'bass': 6}, [30, 2000])
        self.assertAlmostEqual(low, 6, delta=0.2)
        self.assertAlmostEqual(mid, 0, delta=0.2)
        mid, high = tuning.response({'treble': -6}, [300, 15000])
        self.assertAlmostEqual(mid, 0, delta=0.2)
        self.assertAlmostEqual(high, -6, delta=0.3)

    def test_a_filter_the_sound_cannot_hold_is_left_out(self):
        self.assertEqual(tuning.sections({'cuts': [{'hz': 9000}]}, 16000), [])
        self.assertEqual(len(tuning.sections({'cuts': [{'hz': 9000}]}, 48000)), 1)

    def test_off_or_untouched_changes_nothing(self):
        raw = tone(1000)
        self.assertIs(tuning.apply(raw, RATE, tuning.DEFAULT), raw)
        self.assertIs(tuning.apply(raw, RATE, {'on': False, 'low_cut': 400, 'cuts': [{'hz': 1000}]}), raw)


class Apply(unittest.TestCase):
    def test_a_rattle_cut_takes_its_pitch_down_and_leaves_others(self):
        t = {'cuts': [{'hz': 1000, 'db': -9, 'width': 'narrow'}]}
        at = tone(1000)
        self.assertAlmostEqual(db(tuning.apply(at, RATE, t), at), -9, delta=0.5)
        away = tone(3000)
        self.assertAlmostEqual(db(tuning.apply(away, RATE, t), away), 0, delta=0.5)

    def test_low_cut_takes_away_a_note_the_speaker_cannot_play(self):
        low = tone(100)
        self.assertLess(db(tuning.apply(low, RATE, {'low_cut': 400}), low), -40)

    def test_low_cut_well_below_a_tone_leaves_its_level_alone(self):
        # a filter's overshoot at a note's start is held back there and then,
        # not by turning the whole sound down
        raw = tone(2000, level=0.8)
        self.assertAlmostEqual(db(tuning.apply(raw, RATE, {'low_cut': 600}), raw), 0, delta=0.3)
        self.assertIn(1200, tuning.LOW_CUTS)

    def test_a_boost_is_never_louder_at_its_peak_than_untuned(self):
        # the amp's cap is what keeps the board from browning out; a boost
        # must not slip past it
        raw = tone(120, level=0.9)
        tuned = tuning.apply(raw, RATE, {'bass': 12, 'treble': 12})
        self.assertLessEqual(peak(tuned), peak(raw))

    def test_rattle_guard_holds_back_the_loudest_moments(self):
        quiet, loud = tone(1000, 0.4, 0.1), tone(1000, 0.4, 0.8)
        raw = quiet + loud
        got = tuning.apply(raw, RATE, {'guard': 'strong'})
        a = array.array('h', got)
        half = len(array.array('h', quiet))
        self.assertLessEqual(max(abs(v) for v in a[half + 400:]), 0.52 * peak(raw))
        before = array.array('h', quiet)[800:half - 100]
        self.assertAlmostEqual(rms(a[800:half - 100].tobytes(), 0), rms(before.tobytes(), 0), delta=30)  # left alone

    def test_a_wav_is_tuned_once_and_remembered(self):
        data = sound.wav(tone(1000))
        t = {'cuts': [{'hz': 1000, 'db': -9, 'width': 'narrow'}]}
        first = tuning.apply_wav(data, t)
        self.assertIsNot(first, data)
        self.assertIs(tuning.apply_wav(data, t), first)
        with wave.open(io.BytesIO(first)) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (1, RATE))

    def test_every_recording_tunes_in_a_reasonable_time(self):
        # pure Python on a 1.2 GHz board: the siren took 2.1 s there (24 Dec
        # 2026), and a laptop is many times quicker
        t = {'low_cut': 250, 'bass': -3, 'treble': 2, 'guard': 'light',
             'cuts': [{'hz': 640, 'db': -6, 'width': 'medium'}, {'hz': 1820, 'db': -9, 'width': 'narrow'}]}
        start = time.monotonic()
        tuning.apply_wav(sound.wav_for('outdoor-siren'), t)
        self.assertLess(time.monotonic() - start, 3)


class FakeProc:
    def __init__(self, args, **kw):
        self.args, self.done = args, False
        self.data = b''
        test = self

        class In(io.BytesIO):
            def write(self, b):
                test.data += b
                return len(b)

            def close(self):
                pass
        self.stdin = In()

    def poll(self):
        return 0 if self.done else None

    def terminate(self):
        self.done = True

    def wait(self, timeout=None):
        return 0


class Player(unittest.TestCase):
    CUT = {'cuts': [{'hz': 1000, 'db': -18, 'width': 'wide'}]}

    def setUp(self):
        self.started = []

        def run(args, **kw):
            p = FakeProc(args, **kw)
            self.started.append(p)
            return p
        self.player = sound.Player(run=run)
        self.real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:0', 'max98357a')

    def tearDown(self):
        sound.sound_card = self.real

    def sent(self):
        time.sleep(0.2)                                 # fed from a thread
        p = self.started[-1]
        with wave.open(io.BytesIO(p.data)) as w:
            return w.readframes(w.getnframes())

    def test_sounds_on_the_card_play_through_the_saved_tuning(self):
        cfg = {'sound_out': 'usb', 'sound_volume': 50}
        self.player.play('clear-tone', cfg)
        plain = self.sent()
        self.player.play('clear-tone', dict(cfg, speaker_tuning=self.CUT))
        self.assertLess(rms(self.sent(), 0), 0.8 * rms(plain, 0))

    def test_the_sound_tester_and_find_the_rattle_play_untuned(self):
        cfg = {'sound_out': 'usb', 'sound_volume': 50, 'speaker_tuning': self.CUT}
        self.player.play_tone(1000, cfg)
        raw = self.sent()
        self.player.play_tone(1000, cfg, tune=tuning.clean(self.CUT))
        self.assertLess(rms(self.sent(), 0.2), 0.3 * rms(raw, 0.2))
        why, _ = self.player.play_test(sound.clean_test({'hz': '1000', 'volume': '50', 'seconds': '0.5'}), cfg)
        self.assertIsNone(why)
        self.assertAlmostEqual(rms(self.sent(), 0.1) / rms(raw, 0.2), 1, delta=0.05)

    def test_tuning_needs_a_sound_card(self):
        self.assertEqual(self.player.play_tone(1000, {'sound_out': 'pin', 'sound_pin': 'PA6'}),
                         'Speaker Tuning works on the speaker amp or a USB sound card')

    def test_a_ringing_alarm_streams_the_tuned_sound(self):
        cfg = {'sound_out': 'usb', 'sound_volume': 50, 'speaker_tuning': self.CUT}
        self.assertIsNone(self.player.play_loop('clear-tone', cfg, 0.25))
        time.sleep(0.3)
        self.player.stop()
        loud = rms(self.started[-1].data[:64000], 0)
        self.player.play_loop('clear-tone', dict(cfg, speaker_tuning=tuning.DEFAULT), 0.25)
        time.sleep(0.3)
        self.player.stop()
        self.assertLess(loud, 0.8 * rms(self.started[-1].data[:64000], 0))


class Page(unittest.TestCase):
    def serve(self, d, player=None):
        s = settings.Settings({}, os.path.join(d, 's.json'))
        srv = web.serve(s, web.Shown(), port=0, host='127.0.0.1', player=player)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return s, 'http://127.0.0.1:%d' % srv.server_address[1]

    def post(self, url, form):
        try:
            with urllib.request.urlopen(url, urllib.parse.urlencode(form).encode()) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_saving_keeps_the_tuning_cleaned_and_the_page_shows_it(self):
        with tempfile.TemporaryDirectory() as d:
            s, base = self.serve(d)
            code, got = self.post(base + '/tuning', {'tuning': json.dumps({'low_cut': 250, 'cuts': [{'hz': 707}]})})
            self.assertEqual(code, 200)
            self.assertEqual(got['tuning']['cuts'], [{'hz': 707, 'db': -9, 'width': 'medium'}])
            self.assertEqual(s.current()['speaker_tuning']['low_cut'], 250)
            html = urllib.request.urlopen(base + '/').read().decode()
            self.assertIn('Speaker Tuning', html)
            self.assertIn('&quot;hz&quot;: 707', html)

    def test_a_tone_out_of_range_is_refused(self):
        class Speaker:
            def play_tone(self, *a, **k):
                raise AssertionError('should not play')
        with tempfile.TemporaryDirectory() as d:
            _, base = self.serve(d, Speaker())
            self.assertEqual(self.post(base + '/tuning/tone', {'hz': '20'})[0], 400)
            self.assertEqual(self.post(base + '/tuning/tone', {'hz': 'abc'})[0], 400)

    def test_the_page_draws_the_same_curve_as_the_clock_plays(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        js = re.search(r'// FILTERS:[^\n]*\n(.*?)// END FILTERS', web.TUNING_JS, re.S).group(1)
        t = {'on': True, 'low_cut': 250, 'bass': -3, 'treble': 4, 'guard': 'off',
             'cuts': [{'hz': 707, 'db': -9, 'width': 'medium'}, {'hz': 2000, 'db': -12, 'width': 'narrow'}]}
        freqs = [60, 150, 250, 400, 707, 1000, 2000, 3500, 9000]
        prog = js + '\nvar s = sections(%s, 48000);\nconsole.log(JSON.stringify(%s.map(function (f) { return db(s, f, 48000); })));' % (
            json.dumps(t), json.dumps(freqs))
        got = subprocess.run([node, '-e', prog], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)
        for a, b in zip(json.loads(got.stdout), tuning.response(t, freqs)):
            self.assertAlmostEqual(a, b, delta=0.02)


if __name__ == '__main__':
    unittest.main()
