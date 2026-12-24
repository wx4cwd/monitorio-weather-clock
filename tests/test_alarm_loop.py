"""A ringing alarm as one stream: the sound, the pause picked, the sound again."""

import array
import time
import unittest

from weatherclock import ring, sound


class Pipe:
    """aplay's stdin: takes three writes, then aplay has gone."""
    def __init__(self):
        self.chunks = []

    def write(self, b):
        if len(self.chunks) >= 3:
            raise BrokenPipeError
        self.chunks.append(bytes(b))

    def flush(self):
        pass


class Proc:
    def __init__(self, args, **kw):
        self.args, self.stdin, self.done = args, Pipe(), False

    def poll(self):
        return 0 if self.done else None

    def terminate(self):
        self.done = True

    def wait(self, timeout=None):
        return 0


CFG = {'sound_out': 'usb', 'sound_volume': 50}


class Loop(unittest.TestCase):
    def setUp(self):
        self.real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:0', 'max98357a')

    def tearDown(self):
        sound.sound_card = self.real

    def play(self, gap):
        procs = []
        p = sound.Player(run=lambda a, **k: procs.append(Proc(a, **k)) or procs[-1], open_pin=None)
        self.assertIsNone(p.play_loop('alarm-clock', CFG, gap))
        deadline = time.time() + 2
        while len(procs[0].stdin.chunks) < 3 and time.time() < deadline:
            time.sleep(0.01)
        return procs[0]

    def test_the_sound_repeats_in_one_stream_with_the_pause_picked(self):
        proc = self.play(0.5)
        self.assertIn('raw', proc.args)
        lead, first, second = proc.stdin.chunks
        self.assertEqual(lead, b'')                       # no amp switch, no lead-in
        self.assertEqual(first, second)
        vals = array.array('h', first)
        quiet_tail = len(vals) - max(i for i, v in enumerate(vals) if abs(v) >= sound.QUIET) - 1
        self.assertAlmostEqual(quiet_tail / 2 / sound.RATE, 0.5, delta=0.01)

    def test_immediately_means_back_to_back(self):
        # the Alarm Clock sound ends with half a second of its own silence
        vals = array.array('h', self.play(0).stdin.chunks[1])
        self.assertTrue(any(abs(v) >= sound.QUIET for v in vals[-8:]))

    def test_a_pin_speaker_is_left_to_repeat_it_the_old_way(self):
        p = sound.Player(run=lambda a, **k: Proc(a, **k), open_pin=None)
        self.assertEqual(p.play_loop('alarm-clock', {'sound_out': 'pin'}, 0.5), 'pin')

    def test_an_unknown_pause_is_half_a_second(self):
        self.assertEqual(sound.alarm_gap({'alarm_gap': 7}), 0.5)
        self.assertEqual(sound.alarm_gap({'alarm_gap': 0}), 0.0)


class Speaker:
    def __init__(self):
        self.loops, self.stops, self._on = [], 0, False

    def play_loop(self, sid, cfg, gap, use='alarm'):
        self.loops.append(gap)
        self._on = True

    def play(self, *a, **k):
        raise AssertionError('the alarm should play as a stream')

    def playing(self):
        return self._on

    def stop(self):
        self.stops += 1
        self._on = False


class RingLoop(unittest.TestCase):
    def test_ringing_starts_one_stream_and_ending_stops_it(self):
        t = [0.0]
        sp = Speaker()
        bell = ring.Ring(sp, clock=lambda: t[0])
        bell.ringing_until = 60
        cfg = {'alarm_gap': 0.25, 'alarm_sound': 'alarm-clock'}
        for step in range(5):
            t[0] = step * 0.1
            self._tick(bell, cfg)
        self.assertEqual(sp.loops, [0.25])
        t[0] = 61
        self._tick(bell, cfg)
        self.assertFalse(sp.playing())

    @staticmethod
    def _tick(bell, cfg):
        bell.check_alerts = lambda *a: None
        bell.check_alarm = lambda *a: None
        bell.tick(None, cfg, None)


if __name__ == '__main__':
    unittest.main()
