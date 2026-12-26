"""The clock talking: the time and weather on a button, the hour as a chime,
and a new weather alert read out after its sound.

Two voices:

  Built-in     eSpeak NG (`espeak-ng`, installed by deploy/install.sh), on
               the board itself, no internet. A sentence in a tenth of a
               second, but it sounds like a machine (the owner, 25 Dec 2026:
               "the voices are terrible").
  ElevenLabs   a natural voice from ElevenLabs, with the owner's own API key
               typed on the Sound tab. Each sentence is asked for over the
               internet (about half a second to a second), as raw 22 kHz
               PCM so the board has nothing to decode, and kept on the card
               (CACHE_MAX files), so the hourly chime's few sentences are
               bought once. When ElevenLabs cannot answer (no internet, a
               refused key, no characters left) the built-in voice says it
               instead: a spoken alert must never go silent over a voice.

Either needs a speaker on a sound card (the I2S amp or USB): a piezo on a
pin cannot talk. The words are built here as plain sentences, so they are
tested on a Mac without either voice.
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import wave

VOICES = (('en-us', 'Voice 1'), ('en-us+f3', 'Voice 2'), ('en-us+m3', 'Voice 3'), ('en-us+f4', 'Voice 4'))
SPEEDS = ((130, 'Slow'), (160, 'Normal'), (190, 'Fast'))
MAX_CHARS = 300

ENGINES = (('espeak', 'Built-In'), ('elevenlabs', 'ElevenLabs'))
# ElevenLabs' own stock voices, each checked against the API (25 Dec 2026).
EL_VOICES = (('CwhRBWXzGAHq8TQ4Fs17', 'Roger'), ('EXAVITQu4vr4xnSDxMaL', 'Sarah'),
             ('JBFqnCBsd6RMkjVDRZzb', 'George'), ('IKne3meq5aSn9XLyUdCD', 'Charlie'),
             ('FGY2WhTYpPnrIDTdsKH5', 'Laura'), ('nPczCjzI2devNBz1zQrb', 'Brian'),
             ('Xb7hH8MSUJpSbSDYk0k2', 'Alice'), ('XrExE9yKIg1WjnnlVkGX', 'Matilda'),
             ('onwK4e9ZLuTAKqWW03F9', 'Daniel'), ('pFZP5JQG7iQjIQuC4Bku', 'Lily'),
             ('cgSgspJ2msm6clMCkdW9', 'Jessica'), ('cjVigY5qzO86Huf0OWal', 'Eric'),
             ('iP95p4xoKVk53GoZ742B', 'Chris'), ('bIHbv24MWmeRgasZH58o', 'Will'),
             ('SAz9YHcvj6GT2YYXdXww', 'River'), ('TX3LPaxmHKxFdv7VOQHJ', 'Liam'),
             ('N2lVS1w4EtoT3dr4eOWO', 'Callum'))
EL_MODELS = (('eleven_v4', 'Best'), ('eleven_flash_v2_5', 'Fast'))
EL_RATE = 22050
EL_URL = 'https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=pcm_%d'
CACHE_MAX = 200
last_error = None                  # (when, words) from ElevenLabs, for the Sound tab


def natural(cfg):
    """Whether the sentence is for ElevenLabs, which reads "7:05 PM" as
    a person would; eSpeak needs it spelled out."""
    return cfg.get('speech_engine') == 'elevenlabs' and bool(cfg.get('elevenlabs_key'))


def cache_dir():
    d = (os.environ.get('STATE_DIRECTORY') or '/var/lib/weather-clock').split(':')[0]
    return os.path.join(d, 'voice-cache')


def available(which=shutil.which):
    return which('espeak-ng') is not None


def clean_text(text):
    """What may be spoken: one line of ordinary characters, never starting
    with '-' (so it can never be read as an option), at most MAX_CHARS."""
    text = ' '.join(''.join(c for c in str(text or '') if c >= ' ').split())[:MAX_CHARS]
    return text.lstrip('-').strip()


def wav(text, cfg, run=subprocess.run, opener=urllib.request.urlopen, cache=None):
    """The sentence as WAV bytes (mono, 16-bit), or None: ElevenLabs when it
    is set up and answers, else the built-in voice."""
    text = clean_text(text)
    if not text:
        return None
    if natural(cfg):
        data = eleven(text, cfg, opener, cache_dir() if cache is None else cache)
        if data:
            return data
    return espeak(text, cfg, run)


def espeak(text, cfg, run=subprocess.run):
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
    frames = frames[:len(frames) - len(frames) % 2]
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def pcm_wav(pcm, rate=EL_RATE):
    pcm = pcm[:len(pcm) - len(pcm) % 2]
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def eleven(text, cfg, opener=urllib.request.urlopen, cache=None):
    """The sentence from ElevenLabs as WAV bytes, from the card when it was
    said before, or None (and why in `last_error`)."""
    global last_error
    voice = cfg.get('elevenlabs_voice') if cfg.get('elevenlabs_voice') in dict(EL_VOICES) else EL_VOICES[0][0]
    model = cfg.get('elevenlabs_model') if cfg.get('elevenlabs_model') in dict(EL_MODELS) else EL_MODELS[0][0]
    name = hashlib.sha1(('%s|%s|%s' % (voice, model, text)).encode()).hexdigest() + '.wav'
    path = os.path.join(cache, name) if cache else None
    if path and os.path.exists(path):
        try:
            with open(path, 'rb') as f:
                data = f.read()
            os.utime(path)                       # kept as recently used
            return data
        except OSError:
            pass
    req = urllib.request.Request(EL_URL % (voice, EL_RATE), method='POST',
                                 data=json.dumps({'text': text, 'model_id': model}).encode())
    req.add_header('xi-api-key', cfg['elevenlabs_key'])
    req.add_header('content-type', 'application/json')
    try:
        with opener(req, timeout=15) as r:
            pcm = r.read()
    except urllib.error.HTTPError as e:
        last_error = (time.time(), _refusal(e))
        return None
    except Exception as e:                       # no internet, a timeout
        last_error = (time.time(), "Couldn't reach ElevenLabs: %s" % (getattr(e, 'reason', None) or e))
        return None
    if len(pcm) < 200:
        last_error = (time.time(), 'ElevenLabs sent back no sound')
        return None
    last_error = None
    data = pcm_wav(pcm)
    if path:
        _keep(cache, path, data)
    return data


def _refusal(e):
    try:
        detail = json.loads(e.read().decode('utf-8', 'replace')).get('detail') or {}
    except Exception:
        detail = {}
    status = detail.get('status') if isinstance(detail, dict) else None
    if status == 'quota_exceeded':
        return 'No ElevenLabs characters left this month'
    if e.code == 401:
        return 'ElevenLabs turned down the API key'
    if e.code == 429:
        return 'ElevenLabs is busy; try again in a moment'
    return 'ElevenLabs answered %d' % e.code


def _keep(cache, path, data):
    """Onto the card, the oldest let go past CACHE_MAX."""
    try:
        os.makedirs(cache, exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
        files = [os.path.join(cache, n) for n in os.listdir(cache) if n.endswith('.wav')]
        if len(files) > CACHE_MAX:
            files.sort(key=lambda p: os.path.getmtime(p))
            for old in files[:len(files) - CACHE_MAX]:
                os.remove(old)
    except OSError:
        pass                                     # a full card never stops the voice


# --- the words ----------------------------------------------------------------

def time_words(now, fmt='12h', natural=False):
    """'7:05 PM' as it should be said: 'seven oh five P M', 'noon',
    'midnight', 'nineteen oh five' on a 24-hour clock. `natural` (for
    ElevenLabs) keeps it as written: '7:05 PM', '9 PM'."""
    h, m = now.hour, now.minute
    if natural:
        if fmt.startswith('24h'):
            return '%d:%02d' % (h, m)
        if m == 0 and h in (0, 12):
            return 'midnight' if h == 0 else 'noon'
        hour, mark = h % 12 or 12, 'AM' if h < 12 else 'PM'
        return '%d %s' % (hour, mark) if m == 0 else '%d:%02d %s' % (hour, m, mark)
    if fmt.startswith('24h'):
        if m == 0:
            return '%d hundred' % h if h else 'zero hundred'
        return '%d %s%d' % (h, 'oh ' if m < 10 else '', m)
    if m == 0 and h == 12:
        return 'noon'
    if m == 0 and h == 0:
        return 'midnight'
    hour = h % 12 or 12
    mark = 'A M' if h < 12 else 'P M'
    if m == 0:
        return "%d o'clock %s" % (hour, mark)
    return '%d %s%d %s' % (hour, 'oh ' if m < 10 else '', m, mark)


def _deg(v, cfg):
    if v is None:
        return None
    if cfg.get('temp_unit') == 'c':
        v = (v - 32) * 5 / 9
    n = int(round(v))
    return '%s %d degree%s' % ('minus' if n < 0 else '', abs(n), '' if abs(n) == 1 else 's')


SKY = {'clear': 'clear', 'night': 'clear', 'partly': 'partly cloudy', 'cloud': 'cloudy', 'rain': 'rain',
       'snow': 'snow', 'storm': 'thunderstorms', 'fog': 'fog'}


def clock_words(now, w, cfg, outlook=None):
    """What Say the Time says: the time, the temperature (and how it feels
    when that differs), the sky, today's forecast high and low, and any
    warning in force."""
    out = ["It's %s." % time_words(now, cfg.get('time_format') or '12h', natural(cfg))]
    s = (w or {}).get('station') or {}
    if (w or {}).get('status') == 'live':
        t = _deg(s.get('temperature_f'), cfg)
        if t:
            feels = _deg(s.get('feels_like_f'), cfg)
            line = t.strip()
            if feels and feels != t:
                line += ', feels like %s' % feels.strip()
            sky = SKY.get((outlook or {}).get('sky'))
            out.append('%s%s.' % (line[0].upper() + line[1:], ' and %s' % sky if sky else ''))
    for day in (outlook or {}).get('days') or []:
        if day.get('date') == now.date().isoformat() and day.get('high_f') is not None and now.hour < 15:
            hi = _deg(day['high_f'], cfg)
            rain = day.get('rain_pct')
            text = 'High today %s' % hi.strip()
            if rain:
                text += ', with a %d percent chance of rain' % int(round(rain))
            out.append(text + '.')
            break
    for a in (w or {}).get('alerts') or []:
        if a.get('tier') in ('warning', 'emergency') and a.get('event'):
            out.append('A %s is in effect.' % a['event'])
            break
    return ' '.join(out)


def alert_words(event, ends_text='', natural=False):
    """A new alert read out: 'Tornado Warning, until 5 45 P M.' `ends_text`
    is screens.until_text's ' until 4:45 PM' or ' until Mon 6:00 AM'."""
    text = event
    m = re.match(r'\s*until (?:(\w{3}) )?(\d{1,2}):(\d{2})(?: ?(AM|PM))?', ends_text or '')
    if m:
        day, h, mins, mark = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        if mark:
            h24 = h % 12 + (12 if mark == 'PM' else 0)
            said = time_words(_Clock(h24, mins), natural=natural)
        else:
            said = time_words(_Clock(h, mins), '24h', natural)
        text += ', until %s%s' % (DAYS.get(day, '') + ' ' if day in DAYS else '', said)
    return text + '.'


DAYS = {'Mon': 'Monday', 'Tue': 'Tuesday', 'Wed': 'Wednesday', 'Thu': 'Thursday', 'Fri': 'Friday',
        'Sat': 'Saturday', 'Sun': 'Sunday'}


class _Clock:
    def __init__(self, hour, minute):
        self.hour, self.minute = hour, minute

    def replace(self, minute):
        return _Clock(self.hour, minute)


def hour_words(now, fmt='12h', natural=False):
    return "It's %s." % time_words(now.replace(minute=0), fmt, natural)
