"""The amp's on/off switch: its SD pin off between sounds, on around one."""

import io
import threading
import time
import unittest
import wave

from tests.test_sound import FakeProc
from weatherclock import buttons, sound


class Pin:
    def __init__(self):
        self.log, self.opened, self.closed = [], [], 0

    def open(self, name):
        self.opened.append(name)
        return self.log.append, self.close

    def close(self):
        self.closed += 1


def player(pin, sleep=lambda s: None):
    procs = []

    def run(args, **kw):
        p = FakeProc(args, **kw)
        procs.append(p)
        return p
    return sound.Player(run=run, open_pin=pin.open, sleep=sleep), procs


CFG = {'sound_out': 'usb', 'amp_pin': 'PD14', 'sound_volume': 50}


class Switch(unittest.TestCase):
    def setUp(self):
        self.real = sound.sound_card
        sound.sound_card = lambda cards='/proc/asound/cards': ('plughw:0', 'max98357a')

    def tearDown(self):
        sound.sound_card = self.real

    def wait(self, pin, n):
        deadline = time.time() + 2
        while len(pin.log) < n and time.time() < deadline:
            time.sleep(0.01)

    def test_the_amp_is_held_off_until_a_sound_and_off_again_after_it(self):
        pin = Pin()
        p, _ = player(pin)
        p.ready(CFG)
        self.assertEqual(pin.opened, ['PD14'])
        self.assertEqual(p.play('double-burst', CFG), None)
        self.wait(pin, 3)
        self.assertEqual(pin.log, [False, True, False])     # stopping the last sound, then on, then off

    def test_the_sound_is_padded_with_silence_so_the_clocks_run_before_the_amp_comes_on(self):
        pin = Pin()
        p, procs = player(pin)
        p.play('double-burst', CFG)
        deadline = time.time() + 2
        while not procs[0].stdin.getvalue() and time.time() < deadline:
            time.sleep(0.01)
        plain = sound.stereo(sound.wav_for('double-burst', [], 50))
        sent = procs[0].stdin.getvalue()
        self.assertAlmostEqual(sound.seconds(sent) - sound.seconds(plain),
                               (sound.AMP_LEAD_MS + sound.AMP_TAIL_MS) / 1000, places=2)
        with wave.open(io.BytesIO(sent)) as w:
            lead = w.readframes(int(w.getframerate() * sound.AMP_LEAD_MS / 1000))
        self.assertEqual(lead.strip(b'\x00'), b'')

    def test_stop_turns_the_amp_off_and_a_stopped_sound_cannot_turn_it_back_on(self):
        pin = Pin()
        gate = threading.Event()
        p, _ = player(pin, sleep=lambda s: gate.wait(2))
        p.play('double-burst', CFG)
        p.stop()
        gate.set()
        time.sleep(0.1)
        self.assertEqual(pin.log, [False])

    def test_no_pin_means_the_amp_is_left_alone(self):
        pin = Pin()
        p, _ = player(pin)
        p.ready({'sound_out': 'usb'})
        p.play('double-burst', {'sound_out': 'usb'})
        time.sleep(0.1)
        self.assertEqual((pin.opened, pin.log), ([], []))

    def test_changing_the_pin_lets_the_old_one_go(self):
        pin = Pin()
        p, _ = player(pin)
        p.ready(CFG)
        p.ready(dict(CFG, amp_pin='PA14'))
        p.ready(dict(CFG, amp_pin='off'))
        self.assertEqual(pin.opened, ['PD14', 'PA14'])
        self.assertEqual(pin.closed, 2)

    def test_a_buzzer_on_the_same_pin_keeps_it(self):
        pin = Pin()
        p, _ = player(pin)
        p.ready(dict(CFG, alarm_out='pin', alarm_pin='PD14'))
        self.assertEqual(pin.opened, [])

    def test_a_button_cannot_take_the_amps_pin(self):
        self.assertIsNone(buttons.wanted_pin(dict(CFG, button_pin='PD14')))
        self.assertEqual(buttons.wanted_pin(dict(CFG, button_pin='PC0')), 'PC0')


if __name__ == '__main__':
    unittest.main()
