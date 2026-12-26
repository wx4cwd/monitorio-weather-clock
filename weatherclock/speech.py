"""The clock talking: the time and weather on a button, the hour as a chime,
and a new weather alert read out after its sound.

Two kinds of voice:

  Recorded     a natural voice from ElevenLabs, recorded once, piece by
               piece (voicebank.py, tools/record_voice.py), and shipped in
               weatherclock/voices/<name>/. The clock stitches the pieces
               into a sentence: no internet, no key, nothing to pay, and
               ready at once. Roger first (the owner's pick, 25 Dec 2026).
  Built-In     eSpeak NG (`espeak-ng`, installed by deploy/install.sh), on
               the board itself. It can say anything, but it sounds like a
               machine (the owner: "the voices are terrible"). It stands in
               for a recorded piece that does not exist, such as an alert
               name not in voicebank.EVENTS.

Either needs a speaker on a sound card (the I2S amp or USB): a piezo on a pin
cannot talk.
"""

import array
import io
import os
import shutil
import subprocess
import wave

from . import voicebank

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'voices')
RATE = 16000                                   # the recordings' rate, and the clock's sounds'
NAMES = {'roger': 'Roger', 'matilda': 'Matilda'}
VOICES = (('en-us', 'Voice 1'), ('en-us+f3', 'Voice 2'), ('en-us+m3', 'Voice 3'), ('en-us+f4', 'Voice 4'))
SPEEDS = ((130, 'Slow'), (160, 'Normal'), (190, 'Fast'))
MAX_CHARS = 300


def recorded(names=NAMES, here=HERE):
    """The recorded voices this copy of the clock has, in order."""
    return [(k, v) for k, v in names.items() if os.path.isdir(os.path.join(here, k))]


ENGINES = tuple(recorded()) + (('espeak', 'Built-In'),)


def available(which=shutil.which):
    return which('espeak-ng') is not None


def can_talk(cfg):
    """Whether the voice picked can say anything at all."""
    return bool(voice_dir(cfg)) or available()


def voice_dir(cfg, here=HERE):
    name = cfg.get('speech_engine') or 'roger'
    path = os.path.join(here, name)
    return path if name in NAMES and os.path.isdir(path) else None


def clean_text(text):
    """What may be spoken: one line of ordinary characters, never starting
    with '-' (so it can never be read as an option), at most MAX_CHARS."""
    text = ' '.join(''.join(c for c in str(text or '') if c >= ' ').split())[:MAX_CHARS]
    return text.lstrip('-').strip()


# --- making the sound -----------------------------------------------------------

def render(parts, cfg, run=subprocess.run, here=HERE):
    """The sentence (voicebank Parts) as WAV bytes at RATE, or None: the
    recorded voice piece by piece, with the built-in voice for any piece it
    has no recording of; or the built-in voice for all of it."""
    d = voice_dir(cfg, here)
    if not d:
        return espeak(voicebank.words(parts), cfg, run)
    out = array.array('h')
    for p in parts:
        piece = _clip(d, p.key) if p.key else None
        if piece is None:
            said = espeak(p.text, cfg, run)
            piece = _samples(said) if said else None
        if piece:
            out.extend(piece)
        out.extend([0] * (RATE * p.gap // 1000))
    return pcm_wav(out.tobytes()) if out else None


_clips = {}


def _clip(d, key):
    """A recorded piece's samples (kept in memory once read), or None."""
    path = os.path.join(d, key + '.wav')
    if path in _clips:
        return _clips[path]
    try:
        with wave.open(path) as w:
            if w.getframerate() != RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
                return None
            got = array.array('h', w.readframes(w.getnframes()))
    except (OSError, EOFError, wave.Error):
        return None
    if len(_clips) > 600:
        _clips.clear()
    _clips[path] = got
    return got


def _samples(data):
    """WAV bytes as samples at RATE (eSpeak makes 22,050 Hz: resampled by
    straight lines between samples, which is plenty for a voice)."""
    with wave.open(io.BytesIO(data)) as w:
        rate, a = w.getframerate(), array.array('h', w.readframes(w.getnframes()))
    if rate == RATE or not a:
        return a
    n = int(len(a) * RATE / rate)
    out = array.array('h', bytes(2 * n))
    step = rate / RATE
    for i in range(n):
        x = i * step
        j = int(x)
        f = x - j
        b = a[j + 1] if j + 1 < len(a) else a[j]
        out[i] = int(a[j] + (b - a[j]) * f)
    return out


def espeak(text, cfg, run=subprocess.run):
    """The built-in voice: WAV bytes (mono, 16-bit), or None."""
    text = clean_text(text)
    if not text:
        return None
    voice = cfg.get('speech_voice') if cfg.get('speech_voice') in dict(VOICES) else 'en-us'
    speed = cfg.get('speech_speed') if cfg.get('speech_speed') in dict(SPEEDS) else 160
    try:
        r = run(['espeak-ng', '-v', voice, '-s', str(speed), '-a', '200', '--stdout', '--', text],
                capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    data = r.stdout or b''
    if r.returncode != 0 or not data.startswith(b'RIFF'):
        return None
    return fixed(data)


def fixed(data):
    """eSpeak writes its WAV to a pipe with the lengths left as 0xFFFFFFFF
    (it cannot go back and fill them in): read the samples and write a
    proper WAV."""
    i = data.find(b'data')
    fmt = data.find(b'fmt ')
    if i < 0 or fmt < 0:
        return None
    channels = int.from_bytes(data[fmt + 10:fmt + 12], 'little')
    rate = int.from_bytes(data[fmt + 12:fmt + 16], 'little')
    bits = int.from_bytes(data[fmt + 22:fmt + 24], 'little')
    frames = data[i + 8:]
    if channels != 1 or bits != 16 or not rate:
        return None
    return pcm_wav(frames, rate)


def pcm_wav(pcm, rate=RATE):
    pcm = pcm[:len(pcm) - len(pcm) % 2]
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()
