"""Record the talking clock's voice from ElevenLabs, once, on a computer.

    ELEVENLABS_API_KEY=... python3 tools/record_voice.py roger

Every piece in weatherclock/voicebank.py's clips() is asked for on its own,
as raw 16 kHz PCM (the clock's own sound rate, so nothing is resampled on
the board). Each is trimmed of the quiet at its ends and set to one
loudness, so a stitched sentence never jumps in volume, then written to
weatherclock/voices/<voice>/<key>.wav. What ElevenLabs sent is kept as it
came in .voice-raw/ (not in git), so the trimming can be changed and run
again (--retidy) without asking ElevenLabs, or paying, twice.

A piece already recorded is skipped, so running it again only records what
is new or missing (a new alert name, say), and costs only that. The key is
read from the environment and never written anywhere.
"""

import array
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from weatherclock import voicebank  # noqa: E402

VOICES = {'roger': 'CwhRBWXzGAHq8TQ4Fs17', 'matilda': 'XrExE9yKIg1WjnnlVkGX'}
MODEL = 'eleven_v4'
RATE = 16000
SETTINGS = {'stability': 0.6, 'similarity_boost': 0.75, 'style': 0, 'use_speaker_boost': True}
SEED = 2026
TARGET_RMS = 0.12              # of full scale: every piece the same loudness...
PEAK = 0.89                    # ...but never past this
WINDOW = 160                   # 10 ms: the trim looks at loudness this finely
QUIET = 0.02                   # a window under 2% of the loudest window is quiet
LEAD_MS, TAIL_MS = 20, 60      # kept around the sound: a word's last sound fades out slowly


def ask(key, voice, text):
    body = {'text': text, 'model_id': MODEL, 'voice_settings': SETTINGS, 'seed': SEED}
    req = urllib.request.Request('https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=pcm_%d' % (voice, RATE),
                                 data=json.dumps(body).encode(), method='POST')
    req.add_header('xi-api-key', key)
    req.add_header('content-type', 'application/json')
    for n in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and n < 3:
                time.sleep(5 * (n + 1))
                continue
            raise SystemExit('ElevenLabs answered %d for %r: %s' % (e.code, text, e.read()[:300]))
        except OSError:
            if n < 3:
                time.sleep(5)
                continue
            raise


def tidy(pcm):
    """Trim the quiet at both ends, by loudness over 10 ms windows rather
    than single samples (a soft 'n' at the end of 'seven' is quieter than
    one loud sample), and set the loudness."""
    a = array.array('h', pcm[:len(pcm) - len(pcm) % 2])
    if len(a) < WINDOW:
        return a
    energy = [math.sqrt(sum(v * v for v in a[i:i + WINDOW]) / WINDOW) for i in range(0, len(a) - WINDOW + 1, WINDOW)]
    top = max(energy) or 1
    loud = [i for i, e in enumerate(energy) if e > top * QUIET]
    start = max(0, loud[0] * WINDOW - RATE * LEAD_MS // 1000)
    end = min(len(a), (loud[-1] + 1) * WINDOW + RATE * TAIL_MS // 1000)
    a = a[start:end]
    fade = min(len(a) // 4, RATE * 15 // 1000)            # 15 ms in and out, so no click
    for i in range(fade):
        k = i / fade
        a[i] = int(a[i] * k)
        a[-1 - i] = int(a[-1 - i] * k)
    rms = math.sqrt(sum(v * v for v in a) / len(a)) or 1
    k = min(TARGET_RMS * 32767 / rms, PEAK * 32767 / (max(abs(v) for v in a) or 1))
    return array.array('h', (int(max(-32767, min(32767, v * k))) for v in a))


def write(path, samples):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(buf.getvalue())
    os.replace(tmp, path)


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(name, retidy=False):
    if name not in VOICES:
        raise SystemExit('Voices: %s' % ', '.join(VOICES))
    out = os.path.join(ROOT, 'weatherclock', 'voices', name)
    raw_dir = os.path.join(ROOT, '.voice-raw', name)
    os.makedirs(out, exist_ok=True)
    os.makedirs(raw_dir, exist_ok=True)
    clips = voicebank.clips()
    for old in os.listdir(out):                    # a piece no longer in the list
        if old.endswith('.wav') and old[:-4] not in clips:
            os.remove(os.path.join(out, old))
    if retidy:
        for k in clips:
            raw = os.path.join(raw_dir, k + '.raw')
            if os.path.exists(raw):
                with open(raw, 'rb') as f:
                    write(os.path.join(out, k + '.wav'), tidy(f.read()))
        print('trimmed again from what ElevenLabs sent', flush=True)
        return
    key = os.environ.get('ELEVENLABS_API_KEY')
    if not key:
        raise SystemExit('Set ELEVENLABS_API_KEY first.')
    todo = [(k, v) for k, v in clips.items() if not os.path.exists(os.path.join(out, k + '.wav'))]
    print('%d pieces to record for %s' % (len(todo), name), flush=True)
    for i, (k, text) in enumerate(todo, 1):
        raw = os.path.join(raw_dir, k + '.raw')
        if os.path.exists(raw):
            with open(raw, 'rb') as f:
                pcm = f.read()
        else:
            pcm = ask(key, VOICES[name], text)
            with open(raw, 'wb') as f:
                f.write(pcm)
        write(os.path.join(out, k + '.wav'), tidy(pcm))
        if i % 25 == 0 or i == len(todo):
            print('%d of %d' % (i, len(todo)), flush=True)


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    main(args[0] if args else 'roger', retidy='--retidy' in sys.argv)
