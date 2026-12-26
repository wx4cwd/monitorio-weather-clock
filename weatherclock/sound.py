"""Sound: weather alerts and the alarm clock, out of a speaker.

Four ways out, `sound_out` on the Sound tab:

  usb     a USB sound adapter (on the micro-USB port through an OTG adapter,
          or the USB port), into a small amp and speaker. Plays the real
          recordings in sounds/, and any sound as made on the Sound tab.
  pwm     the H3's own tone maker (hardware PWM0, on PA5) into a passive
          piezo, or a small amp and speaker: clean pitches. PA5 is also the
          serial console's input, so it needs the PWM add-on turned on and
          the console off (README, Sound).
  pin     any free pin, the tone made in software: a passive piezo, or a
          small amp and speaker. Needs nothing turned on; the pitch is a
          little rougher than pwm's.
  active  an ACTIVE buzzer (the kind that beeps by itself when powered) on
          any free pin: on and off only, so every sound is its rhythm at the
          buzzer's own pitch.

Every sound is either a recording (sounds/<id>.wav, from the owner's beacon
sounds, the same set as the Dickson Weather app) or STEPS: a pitch in Hz (0 is
silence) held for so many ms. The recordings' steps are in sounds/pin.json
(tools/make_pin_sounds.py tracked their pitch), so a buzzer plays the same
rhythm and pitches. Sounds made on the Sound tab are steps too, and play on
every way out: a USB speaker gets them made into a wave.

A sound plays in a child process: a buzzer's software tone needs a tight
loop, which must not wait on the clock's own work (and the clock's screen
must not wait on it). Starting another sound, or Stop, ends the one playing.
"""

import array
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
import threading
import time
import wave

from . import tuning

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sounds')
RATE = 16000

# The built-in sounds, in the order the Sound tab offers them.
BUILTIN = [
    ('weather-radio', 'Weather Radio', 'The full two-pitch warble of a classic weather radio'),
    ('double-burst', 'Double Burst', 'Two short bursts of the weather radio warble'),
    ('alarm-clock', 'Alarm Clock', 'Four quick beeps, again and again'),
    ('four-beeps', 'Four Beeps', 'Four even beeps'),
    ('short-short-long', 'Short Short Long', 'Two short beeps and a long one'),
    ('step-down', 'Step Down', 'A high note, then a low one'),
    ('piezo-pulse', 'Piezo Pulse', 'Rapid high bursts'),
    ('alarm-rush', 'Alarm Rush', 'Groups of high beeps'),
    ('rising', 'Rising', 'Quick upward chirps'),
    ('outdoor-siren', 'Outdoor Siren', 'An outdoor siren winding up and fading'),
    ('clear-tone', 'Clear Tone', 'Three soft notes, for an all clear'),
    ('bell', 'Bell', 'One struck bell, for the hourly chime'),
    ('ding-dong', 'Ding Dong', 'Two bell notes, high then low'),
]
BUILTIN_IDS = [b[0] for b in BUILTIN]

# A plain alarm clock: 2048 Hz, four beeps, made here rather than recorded.
ALARM_CLOCK = ([[2048, 90], [0, 60]] * 4)[:-1] + [[0, 500]]

FREE_PINS = ['PA6', 'PA13', 'PA14', 'PA18', 'PA19', 'PA21', 'PC0', 'PC1', 'PC2', 'PC3', 'PC4', 'PD14', 'PG8']

# Where each free pin is on the Orange Pi One's 40-pin header (pin 1 has the
# arrow), so the page can say where to wire it rather than a chip name.
HEADER_PIN = {'PA6': 7, 'PA13': 8, 'PA14': 10, 'PA18': 28, 'PA19': 27, 'PA21': 26, 'PC0': 19, 'PC1': 21,
              'PC2': 23, 'PC3': 24, 'PC4': 16, 'PD14': 12, 'PG8': 32}

OUTS = ('off', 'usb', 'pin', 'pwm', 'active')


def output(cfg, use='alerts'):
    """(how, pin) for weather alerts or the alarm. The alarm can have a
    speaker of its own (a piezo by the bed, say, while alerts go to the
    louder speaker); 'same' plays it wherever the alerts play."""
    if use == 'alarm':
        how = cfg.get('alarm_out') or 'same'
        if how != 'same':
            return (how if how in OUTS else 'off'), cfg.get('alarm_pin') or 'PA13'
    how = cfg.get('sound_out') or 'off'
    return (how if how in OUTS else 'off'), cfg.get('sound_pin') or 'PA6'
MAX_STEPS = 128
MAX_MS = 15000
MIN_HZ, MAX_HZ = 100, 5000
CUSTOM_MAX = 12
NAME = re.compile(r"[A-Za-z0-9 .,'()&-]{1,24}")


# --- the sounds ---------------------------------------------------------------

def pin_programs():
    try:
        with open(os.path.join(HERE, 'pin.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def clean_steps(steps):
    """A sound's steps, each [hz, ms], or None if anything about it is off:
    a pitch 0 (silence) or 100 to 5000 Hz, 10 to 2000 ms a step, at most 128
    steps and 15 seconds in all. Numbers only, so nothing else reaches the
    player."""
    if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
        return None
    out = []
    for s in steps:
        try:
            hz, ms = int(round(float(s[0]))), int(round(float(s[1])))
        except (TypeError, ValueError, IndexError, KeyError):
            return None
        if not (hz == 0 or MIN_HZ <= hz <= MAX_HZ) or not 10 <= ms <= 2000:
            return None
        out.append([hz, ms])
    if sum(ms for _, ms in out) > MAX_MS or not any(hz for hz, _ in out):
        return None
    return out


def clean_custom(value):
    """The person's own sounds: up to 12, each a name and its steps. A sound
    whose name or steps are off is dropped, never half kept."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, list):
        return None
    out = []
    for item in value[:100]:
        if len(out) == CUSTOM_MAX:
            break
        if not isinstance(item, dict):
            continue
        name = ' '.join(str(item.get('name') or '').split())
        steps = clean_steps(item.get('steps'))
        if steps and NAME.fullmatch(name):
            out.append({'name': name, 'steps': steps})
    return out


def choices(custom):
    """[(id, name)] every sound the Sound tab offers."""
    return [(i, n) for i, n, _ in BUILTIN] + [('custom:%d' % k, c['name']) for k, c in enumerate(custom or [])]


def steps_for(sound_id, custom=None):
    if sound_id == 'alarm-clock':
        return ALARM_CLOCK
    if sound_id and sound_id.startswith('custom:'):
        try:
            return (custom or [])[int(sound_id[7:])]['steps']
        except (ValueError, IndexError, KeyError):
            return None
    return pin_programs().get(sound_id)


def recording(sound_id):
    path = os.path.join(HERE, '%s.wav' % sound_id)
    return path if sound_id in BUILTIN_IDS and os.path.exists(path) else None


def synth(steps, rate=RATE, volume=100, wave='sine'):
    """Steps as 16-bit samples: a sine with a little of its second harmonic,
    each note eased in and out over 5 ms so it does not click. `square` is
    how a buzzer on a pin sounds, for hearing that on the page."""
    gain = 0.8 * volume / 100
    out = bytearray()
    ramp = int(rate * 0.005)
    for hz, ms in steps:
        n = int(rate * ms / 1000)
        if not hz:
            out += b'\x00\x00' * n
            continue
        for i in range(n):
            env = min(1.0, i / ramp, (n - 1 - i) / ramp) if ramp else 1.0
            if wave == 'square':
                s = 0.45 if (hz * i / rate) % 1 < 0.5 else -0.45
            else:
                s = (math.sin(2 * math.pi * hz * i / rate) + 0.2 * math.sin(4 * math.pi * hz * i / rate)) / 1.2
            out += struct.pack('<h', int(s * gain * env * 32767))
    return bytes(out)


def wav(samples, rate=RATE):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples)
    return buf.getvalue()


def scaled_recording(path, volume):
    """A recording at a volume (100 is as recorded), as WAV bytes."""
    with wave.open(path) as w:
        rate, data = w.getframerate(), w.readframes(w.getnframes())
    if volume >= 100:
        return wav(data, rate)
    k = volume / 100
    vals = struct.unpack('<%dh' % (len(data) // 2), data)
    return wav(struct.pack('<%dh' % len(vals), *(int(v * k) for v in vals)), rate)


def wav_for(sound_id, custom=None, volume=100):
    """What a USB speaker plays, or None for a sound that does not exist."""
    path = recording(sound_id)
    if path:
        return scaled_recording(path, volume)
    steps = steps_for(sound_id, custom)
    return wav(synth(steps, volume=volume)) if steps else None


# --- the speaker -------------------------------------------------------------

def stereo(data):
    """WAV bytes as two channels, the same sound in each. The H3's I2S
    sends one channel as half of a two-slot frame, so a mono sound played
    at half its speed and half its pitch on the MAX98357A (measured on the
    owner's clock, 24 Dec 2026: a 1-second tone took 2.0 s mono, 1.03 s
    stereo). Every sound card plays stereo, so every one gets it."""
    with wave.open(io.BytesIO(data)) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            return data
        rate, frames = w.getframerate(), w.readframes(w.getnframes())
    mono = array.array('h', frames)
    both = array.array('h', bytes(len(frames) * 2))
    both[0::2] = mono
    both[1::2] = mono
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(both.tobytes())
    return buf.getvalue()


def sound_card(cards='/proc/asound/cards'):
    """(ALSA device, card name) of the first sound card that is not the
    HDMI output: a USB adapter, or the MAX98357A I2S amp on the header (its
    boot add-on is deploy/overlays/). None when there is neither."""
    try:
        with open(cards) as f:
            text = f.read()
    except OSError:
        return None
    for line in text.splitlines():
        m = re.match(r'\s*(\d+)\s+\[(\S+)\s*\]:\s*(.*)', line)
        if m and 'hdmi' not in (m.group(2) + m.group(3)).lower():
            return 'plughw:%s' % m.group(1), m.group(2)
    return None


def usb_card(cards='/proc/asound/cards'):
    card = sound_card(cards)
    return card[0] if card else None


# The MAX98357A drives about 3 W from the board's own 5 V. On the owner's
# clock (23 Dec 2026) a full-volume steady tone through it browned the board
# out and restarted it, and heated the transducer hard; 75% played the alert
# sounds cleanly, again and again. So an I2S amp never gets more than 75%,
# whatever the Volume setting says.
I2S_MAX_VOLUME = 75


def card_volume(volume, name):
    """The volume to play at on the card called `name`."""
    if name and 'max98357' in name.lower():
        return min(volume, I2S_MAX_VOLUME)
    return volume


# --- the Sound Tester ---------------------------------------------------------

# Waves, ways to play them, and the limits a tester sound keeps to. Short on
# purpose: a 4-second steady tone at full volume is what browned the board
# out (23 Dec 2026), so nothing here lasts longer than 3 seconds of sound.
TEST_WAVES = (('sine', 'Sine'), ('square', 'Square'), ('sawtooth', 'Sawtooth'), ('triangle', 'Triangle'))
TEST_MODES = (('tone', 'One Tone'), ('sweep', 'Sweep'), ('steps', 'Step Through'))
# 48 kHz: the H3's I2S cannot play 32 kHz at all (its audio clock has no
# divide-by-3: "Unsupported MCLK divider"), so a 32 kHz tester played nothing
# on the owner's clock while the page said it was playing (24 Dec 2026).
TEST_RATE = 48000
TEST_HZ = (50, 12000)          # a sound card; a pin plays 100 to 5000 Hz
TEST_SECONDS = (0.5, 3.0)
TEST_STEPS = (2, 16)
BURST_MS = 200                 # Bursts: this long on, this long off
STEP_ON_MS, STEP_OFF_MS = 300, 200

# Each wave is scaled to the power of a sine at the same volume, so the
# loudest one at a setting is the one that suits the speaker best, rather
# than the one that simply draws the most from the amp. A square wave left at
# full height carries twice a sine's power.
_WAVE_SCALE = {'sine': 1.0, 'square': 0.5 ** 0.5, 'sawtooth': 1.5 ** 0.5, 'triangle': 1.5 ** 0.5}


def _num(value, low, high, kind=float):
    try:
        v = kind(float(value))
    except (TypeError, ValueError):
        raise ValueError
    if v != v or not low <= v <= high:
        raise ValueError
    return v


def clean_test(form):
    """A Sound Tester request as numbers and known words, or ValueError.
    Nothing from the page reaches the player any other way."""
    wave_ = form.get('wave') or 'sine'
    mode = form.get('mode') or 'tone'
    if wave_ not in dict(TEST_WAVES) or mode not in dict(TEST_MODES):
        raise ValueError
    lo, hi = TEST_HZ
    plan = {'wave': wave_, 'mode': mode,
            'volume': _num(form.get('volume', 50), 1, 100, int),
            'use': 'alarm' if form.get('use') == 'alarm' else 'alerts'}
    if mode == 'tone':
        plan['hz'] = _num(form.get('hz', 1000), lo, hi, int)
    else:
        plan['from'] = _num(form.get('from', 200), lo, hi, int)
        plan['to'] = _num(form.get('to', 6000), lo, hi, int)
        if plan['from'] == plan['to']:
            raise ValueError
    if mode == 'steps':
        plan['steps'] = _num(form.get('steps', 12), TEST_STEPS[0], TEST_STEPS[1], int)
    else:
        plan['seconds'] = _num(form.get('seconds', 1.5), TEST_SECONDS[0], TEST_SECONDS[1])
        plan['bursts'] = form.get('bursts') in ('1', 'on', 'true')
    return plan


def step_freqs(start, end, n):
    """n pitches from start to end, evenly spaced to the ear (a fixed ratio
    apart, not a fixed number of Hz), rounded to whole Hz."""
    if n < 2:
        return [start]
    k = (end / start) ** (1 / (n - 1))
    return [int(round(start * k ** i)) for i in range(n)]


def test_schedule(plan):
    """[(hz at start, hz at end, ms), ...] with 0 Hz for silence: what the
    tester plays, in order. The page uses the same list to show what is
    playing as it plays."""
    mode = plan['mode']
    if mode == 'steps':
        out = []
        for f in step_freqs(plan['from'], plan['to'], plan['steps']):
            out += [(f, f, STEP_ON_MS), (0, 0, STEP_OFF_MS)]
        return out[:-1]
    total = int(plan['seconds'] * 1000)
    a, b = (plan['hz'], plan['hz']) if mode == 'tone' else (plan['from'], plan['to'])
    if not plan['bursts']:
        return [(a, b, total)]
    out, t = [], 0
    while t < total:
        on = min(BURST_MS, total - t)
        fa = a * (b / a) ** (t / total)
        fb = a * (b / a) ** ((t + on) / total)
        out.append((fa, fb, on))
        t += on
        if t < total:
            off = min(BURST_MS, total - t)
            out.append((0, 0, off))
            t += off
    return out


def test_samples(schedule, wave_='sine', volume=50, rate=TEST_RATE):
    """The schedule as 16-bit samples. Each note glides from its first
    pitch to its last on a curve the ear hears as even, keeps its phase so a
    sweep does not click, and eases in and out over 5 ms."""
    gain = volume / 100 * _WAVE_SCALE[wave_]
    ramp = int(rate * 0.005)
    out = array.array('h')
    phase = 0.0
    sin, tau = math.sin, 2 * math.pi
    for fa, fb, ms in schedule:
        n = int(rate * ms / 1000)
        if not fa:
            out.extend([0] * n)
            phase = 0.0
            continue
        ratio = fb / fa
        for i in range(n):
            f = fa * ratio ** (i / n) if ratio != 1 else fa
            phase = (phase + f / rate) % 1.0
            if wave_ == 'square':
                v = 1.0 if phase < 0.5 else -1.0
            elif wave_ == 'sawtooth':
                v = 2 * phase - 1
            elif wave_ == 'triangle':
                v = 4 * abs(phase - 0.5) - 1
            else:
                v = sin(tau * phase)
            v *= gain
            if i < ramp or n - 1 - i < ramp:
                v *= min(i, n - 1 - i) / ramp
            out.append(int(32767 * (1.0 if v > 1 else -1.0 if v < -1 else v)))
    if sys.byteorder != 'little':
        out.byteswap()
    return out.tobytes()


def test_pin_steps(schedule):
    """The schedule as a pin's [hz, ms] steps: a glide becomes 25 ms steps,
    and every pitch is held to what a pin can play (100 to 5000 Hz). A pin
    only plays a square wave."""
    out = []
    for fa, fb, ms in schedule:
        if not fa:
            out.append([0, max(10, int(ms))])
            continue
        parts = max(1, int(ms // 25)) if fa != fb else -(-int(ms) // 2000)   # a pin step is at most 2 s
        for i in range(parts):
            f = fa * (fb / fa) ** ((i + 0.5) / parts)
            out.append([int(round(min(MAX_HZ, max(MIN_HZ, f)))), max(10, int(ms / parts))])
    return out


# --- the amp's on/off switch -----------------------------------------------------

# The MAX98357A's SD pin, wired to a header pin, switches the amp off between
# sounds. Left on, it played 2 to 3 seconds of static after every sound (the
# audio driver keeps its clocks running for 5 seconds after a sound, to save a
# pop on the next one), and with those clocks stopped sooner it popped as they
# started and stopped (measured on the owner's clock, 24 Dec 2026). So the
# clocks start on silence with the amp off, the amp comes on, the sound plays,
# and the amp goes off again on silence before the clocks stop.
AMP_LEAD_MS = 250          # silence before a sound, the clocks running, the amp off
AMP_TAIL_MS = 300          # silence after it
AMP_ON_S = 0.15            # amp on this long after the sound starts to play
AMP_OFF_S = 0.12           # amp off this long after the sound itself ends


# The pause between one play of a ringing alarm and the next, picked on the
# Sound tab. It was a fixed second after the sound ended, on top of the half
# second the Alarm Clock sound ends with and a new player starting each time,
# about 2 seconds in all (owner: "too much delay").
ALARM_GAPS = (0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5)
QUIET = 200                # a sample this close to zero counts as silence


def alarm_gap(cfg):
    gap = cfg.get('alarm_gap')
    return float(gap) if gap in ALARM_GAPS else 0.5


def trim_end(frames, channels=2):
    """16-bit frames without the silence they end with, so the pause between
    repeats is the pause picked and no more."""
    vals = array.array('h', frames)
    end = len(vals)
    while end and abs(vals[end - 1]) < QUIET:
        end -= 1
    end = -(-end // channels) * channels          # a whole frame
    return vals[:end].tobytes()


def amp_pin(cfg):
    """The header pin the amp's SD pin is wired to, or None."""
    pin = cfg.get('amp_pin') or 'off'
    return pin if pin in FREE_PINS else None


def gpio_out(name, consumer='weather-clock-amp'):
    """(set, close) for a header pin held as an output, starting low."""
    import gpiod  # only on the box
    from . import lcd
    chip, off = lcd.parse_pin(name)
    if hasattr(gpiod, 'request_lines'):                                   # 2.x
        from gpiod.line import Direction, Value
        req = gpiod.request_lines(chip, consumer=consumer, config={
            off: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
        return (lambda on: req.set_value(off, Value.ACTIVE if on else Value.INACTIVE)), req.release
    line = gpiod.Chip(chip).get_line(off)                                 # 1.x
    line.request(consumer=consumer, type=gpiod.LINE_REQ_DIR_OUT, default_vals=[0])
    return (lambda on: line.set_value(1 if on else 0)), line.release


def pad(data, lead_ms, tail_ms):
    """WAV bytes with silence added before and after."""
    with wave.open(io.BytesIO(data)) as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(w.getnframes())
    gap = lambda ms: b'\x00' * (int(rate * ms / 1000) * ch * width)
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(ch)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(gap(lead_ms) + frames + gap(tail_ms))
    return buf.getvalue()


def seconds(data):
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()


class Player:
    """Plays one sound at a time; starting another ends the one playing."""

    def __init__(self, run=subprocess.Popen, open_pin=gpio_out, sleep=time.sleep):
        self._run = run
        self._proc = None
        self._lock = threading.Lock()
        self._open_pin, self._sleep = open_pin, sleep
        self._amp = None           # (pin name, set, close) while a pin switches the amp
        self._turn = 0             # which sound the amp's timer belongs to
        self._preparing = None     # the turn whose voice is being made (speak)

    def ready(self, cfg):
        """Hold the amp's pin (off) when one is set; let it go when not. Cheap
        enough to call every time round the clock's loop."""
        want = amp_pin(cfg)
        if want and want in self._pin_speakers(cfg):
            want = None            # a buzzer is wired there
        with self._lock:
            have = self._amp[0] if self._amp else None
            if want == have:
                return
            if self._amp:
                try:
                    self._amp[1](False)
                    self._amp[2]()
                except OSError:
                    pass
                self._amp = None
            if want:
                try:
                    set_, close = self._open_pin(want)
                    self._amp = (want, set_, close)
                except (OSError, ImportError, ValueError) as e:
                    print('amp switch pin %s not available: %s' % (want, e), flush=True)

    @staticmethod
    def _pin_speakers(cfg):
        pins = set()
        for use in ('alerts', 'alarm'):
            how, pin = output(cfg, use)
            if how in ('pin', 'active'):
                pins.add(pin)
        return pins

    def _amp_set(self, on, turn=None):
        with self._lock:
            if self._amp and (turn is None or turn == self._turn):
                try:
                    self._amp[1](on)
                except OSError:
                    pass

    def _card(self, data, cfg, tune=True):
        """Start `data` (WAV) on the sound card, the amp switched around it,
        through Speaker Tuning unless `tune` is False (or a tuning dict to
        hear one not saved yet)."""
        self.ready(cfg)
        if tune:
            data = tuning.apply_wav(data, tune if isinstance(tune, dict) else cfg.get('speaker_tuning'))
        data = stereo(data)
        with self._lock:
            switched = self._amp is not None
            self._turn += 1
            turn = self._turn
        length = seconds(data)
        if switched:
            data = pad(data, AMP_LEAD_MS, AMP_TAIL_MS)
        card = sound_card()[0]
        p = self._run(['aplay', '-q', '-D', card, '-'], stdin=subprocess.PIPE,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._feed, args=(p, data), daemon=True).start()
        if switched:
            threading.Thread(target=self._switch, args=(turn, length), daemon=True).start()
        return p

    def play_loop(self, sound_id, cfg, gap, use='alarm'):
        """Play a sound again and again, `gap` seconds of silence between, as
        one stream until stop(): the pause is exact, and the amp stays on
        between repeats. Only on a sound card: a pin speaker answers 'pin' and
        its caller repeats the sound itself. Else why it could not, or None."""
        how, _ = output(cfg, use)
        if how == 'off':
            return 'Pick a speaker first'
        if how != 'usb':
            return 'pin'
        found = sound_card()
        if not found:
            return 'No sound card found'
        card, name = found
        data = wav_for(sound_id, cfg.get('custom_sounds') or [], card_volume(cfg.get('sound_volume') or 100, name))
        if not data:
            return 'No such sound'
        self.stop()
        self.ready(cfg)
        data = tuning.apply_wav(data, cfg.get('speaker_tuning'))
        with wave.open(io.BytesIO(stereo(data))) as w:
            rate, frames = w.getframerate(), w.readframes(w.getnframes())
        silence = lambda s: b'\x00' * (int(rate * s) * 4)
        unit = trim_end(frames) + silence(gap)
        with self._lock:
            switched = self._amp is not None
            self._turn += 1
            turn = self._turn
        p = self._run(['aplay', '-q', '-D', card, '-t', 'raw', '-f', 'S16_LE', '-c', '2', '-r', str(rate), '-'],
                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        lead = silence(AMP_LEAD_MS / 1000) if switched else b''
        threading.Thread(target=self._feed_loop, args=(p, lead, unit, turn), daemon=True).start()
        if switched:
            threading.Thread(target=self._amp_on, args=(turn,), daemon=True).start()
        with self._lock:
            self._proc = p
        return None

    LOOP_MAX_S = 30 * 60       # a stream never runs longer, whatever happens

    def _feed_loop(self, p, lead, unit, turn):
        """Writes block while aplay plays, so this keeps pace with the sound,
        and stop() (a new turn, or aplay gone) ends it at the next write."""
        sent, most = 0, self.LOOP_MAX_S * 4 * 48000
        try:
            p.stdin.write(lead)
            while self._turn == turn and p.poll() is None and sent < most:
                p.stdin.write(unit)
                p.stdin.flush()
                sent += len(unit)
        except (BrokenPipeError, OSError, ValueError):
            pass

    def _amp_on(self, turn):
        self._sleep(AMP_ON_S)
        self._amp_set(True, turn)

    def _switch(self, turn, length):
        t0 = time.monotonic()
        self._sleep(AMP_ON_S)
        self._amp_set(True, turn)
        self._sleep(max(0.0, t0 + AMP_LEAD_MS / 1000 + length + AMP_OFF_S - time.monotonic()))
        self._amp_set(False, turn)

    def playing(self):
        with self._lock:
            return self._preparing is not None or (self._proc is not None and self._proc.poll() is None)

    def stop(self):
        with self._lock:
            self._turn += 1                    # a timer still running does nothing
        self._amp_set(False)
        with self._lock:
            p, self._proc = self._proc, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()

    def play(self, sound_id, cfg, steps=None, use='alerts'):
        """Play a sound by id (or the given steps, for the sound maker's
        Preview), on the alerts' speaker or the alarm's. Answers why it
        could not, or None."""
        how, pin = output(cfg, use)
        if how == 'off':
            return 'Pick a speaker first'
        custom = cfg.get('custom_sounds') or []
        volume = cfg.get('sound_volume') or 100
        self.stop()
        if how == 'usb':
            found = sound_card()
            if not found:
                return 'No sound card found'
            card, name = found
            volume = card_volume(volume, name)
            data = wav(synth(steps, volume=volume)) if steps else wav_for(sound_id, custom, volume)
            if not data:
                return 'No such sound'
            p = self._card(data, cfg)
        else:
            steps = steps or steps_for(sound_id, custom)
            if not steps:
                return 'No such sound'
            p = self._run([sys.executable, '-m', 'weatherclock.sound', how, pin, str(volume), json.dumps(steps)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with self._lock:
            self._proc = p
        return None

    def speak(self, parts, cfg, use='alerts', make=None):
        """Say a sentence (voicebank Parts, made into sound by speech.py)
        on a sound card, through Speaker Tuning. The sound is made on its own
        thread, so the clock's loop never waits for it (the built-in voice
        filling in a piece takes a moment); `playing()` is true meanwhile, so
        nothing else starts over it. Answers why it could not, or None."""
        how, _ = output(cfg, use)
        if how == 'off':
            return 'Pick a speaker first'
        if how != 'usb':
            return 'Talking needs the speaker amp or a USB sound card'
        found = sound_card()
        if not found:
            return 'No sound card found'
        from . import speech
        if make is None and not speech.can_talk(cfg):
            return 'The voice is not installed yet'
        self.stop()
        with self._lock:
            self._turn += 1
            turn = self._turn
            self._preparing = turn
        threading.Thread(target=self._say, args=(parts, cfg, make or speech.render, found[1], turn),
                         daemon=True).start()
        return None

    def _say(self, parts, cfg, make, card_name, turn):
        try:
            data = make(parts, cfg)
            if not data or self._turn != turn:            # stopped while the voice was being made
                return
            volume = card_volume(cfg.get('sound_volume') or 100, card_name)
            if volume < 100:
                with wave.open(io.BytesIO(data)) as w:
                    rate, frames = w.getframerate(), w.readframes(w.getnframes())
                k = volume / 100
                data = wav(array.array('h', (int(v * k) for v in array.array('h', frames))).tobytes(), rate)
            with self._lock:
                if self._turn != turn:
                    return
            p = self._card(data, cfg)
            with self._lock:
                self._proc = p
        except Exception as e:                            # a voice never stops the clock
            print('voice: %s' % e, flush=True)
        finally:
            with self._lock:
                if self._preparing == turn:
                    self._preparing = None

    def play_test(self, plan, cfg):
        """Play a Sound Tester sound on the alerts' speaker or the alarm's.
        Answers (why it could not or None, the volume it played at)."""
        how, pin = output(cfg, plan['use'])
        if how == 'off':
            return 'Pick a speaker first', None
        volume = plan['volume']
        schedule = test_schedule(plan)
        self.stop()
        if how == 'usb':
            found = sound_card()
            if not found:
                return 'No sound card found', None
            card, name = found
            volume = card_volume(volume, name)
            p = self._card(wav(test_samples(schedule, plan['wave'], volume), TEST_RATE), cfg, tune=False)
        else:
            steps = clean_steps(test_pin_steps(schedule))
            if not steps:
                return 'That sound has a step it cannot play', None
            p = self._run([sys.executable, '-m', 'weatherclock.sound', how, pin, str(volume), json.dumps(steps)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with self._lock:
            self._proc = p
        return None, volume

    def tuning_card(self, cfg):
        """(ALSA device, card name, use) of the sound card Speaker Tuning
        plays through: the alarm's speaker first, else the alerts'. Or
        (None, why, None)."""
        for use in ('alarm', 'alerts'):
            if output(cfg, use)[0] == 'usb':
                found = sound_card()
                if not found:
                    return None, 'No sound card found', None
                return found[0], found[1], use
        return None, 'Speaker Tuning works on the speaker amp or a USB sound card', None

    def play_tone(self, hz, cfg, tune=None):
        """A steady tone for Find the Rattle at the clock's own volume:
        untuned (tune None) to find what rattles, or through a tuning to
        hear a cut. Answers why it could not, or None."""
        card, name, _ = self.tuning_card(cfg)
        if not card:
            return name
        volume = card_volume(cfg.get('sound_volume') or 100, name)
        rate = RATE if tune else TEST_RATE                 # tuned in 1/3 the time; 16 kHz holds a tone to 8 kHz
        hz = max(TEST_HZ[0], min(min(TEST_HZ[1], int(rate * 0.45)), int(hz)))
        data = wav(test_samples([(hz, hz, int(tuning.RATTLE_TONE_S * 1000))], 'sine', volume, rate), rate)
        self.stop()
        p = self._card(data, cfg, tune=tune or False)
        with self._lock:
            self._proc = p
        return None

    def play_compare(self, sound_id, cfg, tune=None):
        """A sound untuned (tune None) or through a tuning, for Play Before
        and Play After."""
        card, name, _ = self.tuning_card(cfg)
        if not card:
            return name
        data = wav_for(sound_id, cfg.get('custom_sounds') or [], card_volume(cfg.get('sound_volume') or 100, name))
        if not data:
            return 'No such sound'
        self.stop()
        p = self._card(data, cfg, tune=tune or False)
        with self._lock:
            self._proc = p
        return None

    def warm(self, cfg):
        """Tune the sounds the clock may play next ahead of time, so an alarm
        does not wait on the equalizer. Run in a thread."""
        try:
            self._warm(cfg)
        except Exception as e:                 # never stops the clock; the sound is tuned when it plays
            print('tuning ahead: %s' % e, flush=True)

    @staticmethod
    def _warm(cfg):
        t = cfg.get('speaker_tuning')
        if tuning.flat(t):
            return
        card = sound_card()
        if not card:
            return
        volume = card_volume(cfg.get('sound_volume') or 100, card[1])
        ids = [cfg.get('alarm_sound'), cfg.get('alert_sound'), cfg.get('alarm2_sound'), cfg.get('alarm3_sound')]
        for sid in dict.fromkeys(i for i in ids if i and i != 'same'):
            data = wav_for(sid, cfg.get('custom_sounds') or [], volume)
            if data:
                tuning.apply_wav(data, t)

    @staticmethod
    def _feed(p, data):
        try:
            p.stdin.write(data)
            p.stdin.close()
        except (BrokenPipeError, OSError):
            pass


# --- the child: one sound out of a pin -----------------------------------------

PWM = '/sys/class/pwm/pwmchip0'


def _write(path, value):
    with open(path, 'w') as f:
        f.write(str(value))


def play_pwm(steps, volume):
    """Hardware PWM0: a square wave at each pitch. Volume sets how long each
    wave is high (50% loudest)."""
    pwm = os.path.join(PWM, 'pwm0')
    if not os.path.exists(pwm):
        _write(os.path.join(PWM, 'export'), 0)
        time.sleep(0.1)
    duty = 0.5 * volume / 100
    try:
        for hz, ms in steps:
            if hz:
                period = int(1e9 / hz)
                _write(os.path.join(pwm, 'enable'), 0)
                _write(os.path.join(pwm, 'duty_cycle'), 0)
                _write(os.path.join(pwm, 'period'), period)
                _write(os.path.join(pwm, 'duty_cycle'), int(period * duty))
                _write(os.path.join(pwm, 'enable'), 1)
            else:
                _write(os.path.join(pwm, 'enable'), 0)
            time.sleep(ms / 1000)
    finally:
        _write(os.path.join(pwm, 'enable'), 0)


def play_pin(pin, steps, volume, active=False):
    """Any free pin, the wave made by switching it here, timed against the
    clock (not slept, which is far too coarse at 1 kHz). An active buzzer is
    only switched on and off with the steps."""
    from . import lcd
    out = lcd.GpioOut([pin], consumer='weather-clock-sound')
    duty = 0.5 * volume / 100
    try:
        for hz, ms in steps:
            end = time.perf_counter() + ms / 1000
            if not hz:
                out.set(pin, 0)
                time.sleep(ms / 1000)
                continue
            if active:
                out.set(pin, 1)
                time.sleep(ms / 1000)
                out.set(pin, 0)
                continue
            period = 1.0 / hz
            high = period * duty
            t = time.perf_counter()
            while t < end:
                out.set(pin, 1)
                while time.perf_counter() < t + high:
                    pass
                out.set(pin, 0)
                t += period
                while time.perf_counter() < t:
                    pass
    finally:
        out.set(pin, 0)


def main(argv):
    how, pin, volume, steps = argv[0], argv[1], int(argv[2]), clean_steps(json.loads(argv[3]))
    if not steps:
        return 2
    if how == 'pwm':
        play_pwm(steps, volume)
    elif how in ('pin', 'active'):
        if pin not in FREE_PINS:
            return 2
        play_pin(pin, steps, volume, active=how == 'active')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
