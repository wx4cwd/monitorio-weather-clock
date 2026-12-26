"""The clock talking: the time and weather on a button, the hour as a chime,
and a new weather alert read out after its sound.

The voice is eSpeak NG (`espeak-ng`, installed by deploy/install.sh), which
runs on the board itself with no internet and makes a short sentence in well
under a second. It sounds like a machine, but a clear one, and it needs a
speaker on a sound card (the I2S amp or USB): a piezo on a pin cannot talk.

The words are built here as plain sentences, so they are tested on a Mac
without the voice.
"""

import io
import re
import shutil
import subprocess
import wave

VOICES = (('en-us', 'Voice 1'), ('en-us+f3', 'Voice 2'), ('en-us+m3', 'Voice 3'), ('en-us+f4', 'Voice 4'))
SPEEDS = ((130, 'Slow'), (160, 'Normal'), (190, 'Fast'))
MAX_CHARS = 300


def available(which=shutil.which):
    return which('espeak-ng') is not None


def clean_text(text):
    """What may be spoken: one line of ordinary characters, never starting
    with '-' (so it can never be read as an option), at most MAX_CHARS."""
    text = ' '.join(''.join(c for c in str(text or '') if c >= ' ').split())[:MAX_CHARS]
    return text.lstrip('-').strip()


def wav(text, cfg, run=subprocess.run):
    """The sentence as WAV bytes (mono, 16-bit), or None."""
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
    frames = frames[:len(frames) - len(frames) % 2]
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


# --- the words ----------------------------------------------------------------

def time_words(now, fmt='12h'):
    """'7:05 PM' as it should be said: 'seven oh five P M', 'noon',
    'midnight', 'nineteen oh five' on a 24-hour clock."""
    h, m = now.hour, now.minute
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
    out = ["It's %s." % time_words(now, cfg.get('time_format') or '12h')]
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


def alert_words(event, ends_text=''):
    """A new alert read out: 'Tornado Warning, until 5 45 P M.' `ends_text`
    is screens.until_text's ' until 4:45 PM' or ' until Mon 6:00 AM'."""
    text = event
    m = re.match(r'\s*until (?:(\w{3}) )?(\d{1,2}):(\d{2})(?: ?(AM|PM))?', ends_text or '')
    if m:
        day, h, mins, mark = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        if mark:
            h24 = h % 12 + (12 if mark == 'PM' else 0)
            said = time_words(_Clock(h24, mins))
        else:
            said = time_words(_Clock(h, mins), '24h')
        text += ', until %s%s' % (DAYS.get(day, '') + ' ' if day in DAYS else '', said)
    return text + '.'


DAYS = {'Mon': 'Monday', 'Tue': 'Tuesday', 'Wed': 'Wednesday', 'Thu': 'Thursday', 'Fri': 'Friday',
        'Sat': 'Saturday', 'Sun': 'Sunday'}


class _Clock:
    def __init__(self, hour, minute):
        self.hour, self.minute = hour, minute

    def replace(self, minute):
        return _Clock(self.hour, minute)


def hour_words(now, fmt='12h'):
    return "It's %s." % time_words(now.replace(minute=0), fmt)
