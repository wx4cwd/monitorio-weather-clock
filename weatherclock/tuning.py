"""Speaker Tuning: an equalizer for the speaker on the sound card.

Small speakers buzz or rattle at a few frequencies: the cone flaps on low
notes it cannot play, and some part of the speaker shakes at one or two
pitches of its own. Tuning fixes both in software, before a sound reaches the
amp:

- Low Cut takes away everything under a frequency (24 dB an octave).
- Bass and Treble raise or lower each end a little (shelves at 250 Hz and
  3,500 Hz).
- Rattle Cuts are narrow dips at the pitches Find the Rattle marked.
- Rattle Guard holds back the loudest moments of a sound.

A tuned sound is never louder at its peak than the same sound untuned, so a
Bass or Treble boost cannot clip, and cannot draw more from the amp than the
volume already allows (a full-volume tone once browned the board out).

The filters are the standard ones from Robert Bristow-Johnson's Audio EQ
Cookbook. The clock has no numpy, so the whole chain is written out as one
small Python function for each tuning and compiled once: about three times
quicker than running the filters one after another.
"""

import array
import hashlib
import io
import json
import math
import sys
import threading
import wave

LOW_CUTS = (0, 150, 250, 400, 600, 800, 1000, 1200)
SHELF_DB = 12
BASS_HZ, TREBLE_HZ = 250, 3500
CUT_HZ = (60, 12000)
CUT_DB = (-18, -3)
MAX_CUTS = 8
# How wide a cut is, as the filter's Q: Narrow is about a quarter octave
# across, Medium half an octave, Wide a whole one.
WIDTHS = {'narrow': 6.0, 'medium': 3.0, 'wide': 1.4}
WIDTH_NAMES = (('narrow', 'Narrow'), ('medium', 'Medium'), ('wide', 'Wide'))
# Rattle Guard: the loudest moments are held to this share of the sound's own
# peak (Light about -3 dB, Strong about -6 dB).
GUARDS = {'off': None, 'light': 0.7, 'strong': 0.5}
GUARD_NAMES = (('off', 'Off'), ('light', 'Light'), ('strong', 'Strong'))
GUARD_RELEASE_S = 0.08

DEFAULT = {'on': True, 'low_cut': 0, 'bass': 0, 'treble': 0, 'cuts': [], 'guard': 'off'}

# Find the Rattle: a third of an octave apart, 100 Hz to 8 kHz, then twelfths
# of an octave around a tone that buzzed.
RATTLE_TONES = (100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150,
                4000, 5000, 6300, 8000)
RATTLE_TONE_S = 1.5


def _int(value, low, high, default):
    try:
        v = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return default if v != v else max(low, min(high, v))


def clean(value):
    """A tuning as known keys and in-range numbers; anything else is the
    default. Accepts JSON text too."""
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value or '{}')
        except ValueError:
            value = {}
    if not isinstance(value, dict):
        value = {}
    out = dict(DEFAULT)
    out['on'] = value.get('on', True) not in (False, 0, '0', 'false', 'off')
    lc = _int(value.get('low_cut', 0), 0, 10000, 0)
    out['low_cut'] = lc if lc in LOW_CUTS else 0
    out['bass'] = _int(value.get('bass', 0), -SHELF_DB, SHELF_DB, 0)
    out['treble'] = _int(value.get('treble', 0), -SHELF_DB, SHELF_DB, 0)
    out['guard'] = value.get('guard') if value.get('guard') in GUARDS else 'off'
    cuts = []
    for c in value.get('cuts') or []:
        if not isinstance(c, dict) or len(cuts) >= MAX_CUTS:
            continue
        hz = _int(c.get('hz'), 0, 100000, 0)
        if not CUT_HZ[0] <= hz <= CUT_HZ[1]:
            continue
        cuts.append({'hz': hz, 'db': _int(c.get('db', -9), CUT_DB[0], CUT_DB[1], -9),
                     'width': c.get('width') if c.get('width') in WIDTHS else 'medium'})
    out['cuts'] = sorted(cuts, key=lambda c: c['hz'])
    return out


def flat(t):
    """True when a tuning changes nothing."""
    t = clean(t)
    return (not t['on'] or (not t['low_cut'] and not t['bass'] and not t['treble'] and not t['cuts']
                            and t['guard'] == 'off'))


# --- the filters ---------------------------------------------------------------

def _norm(b0, b1, b2, a0, a1, a2):
    return (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


def _highpass(f, fs, q):
    w = 2 * math.pi * f / fs
    c, al = math.cos(w), math.sin(w) / (2 * q)
    return _norm((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al)


def _shelf(f, fs, db, high):
    a = 10 ** (db / 40)
    w = 2 * math.pi * f / fs
    c, s = math.cos(w), math.sin(w)
    k = 2 * math.sqrt(a) * s / 2 * math.sqrt(2)          # 2*sqrt(A)*alpha, shelf slope 1
    if high:
        return _norm(a * ((a + 1) + (a - 1) * c + k), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - k),
                     (a + 1) - (a - 1) * c + k, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - k)
    return _norm(a * ((a + 1) - (a - 1) * c + k), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - k),
                 (a + 1) + (a - 1) * c + k, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - k)


def _peak(f, fs, db, q):
    a = 10 ** (db / 40)
    w = 2 * math.pi * f / fs
    c, al = math.cos(w), math.sin(w) / (2 * q)
    return _norm(1 + al * a, -2 * c, 1 - al * a, 1 + al / a, -2 * c, 1 - al / a)


def sections(t, fs):
    """The tuning as biquad sections (b0, b1, b2, a1, a2) at sample rate fs.
    A filter at or above 45% of fs is left out: the sound has nothing there."""
    t = clean(t)
    if not t['on']:
        return []
    top = 0.45 * fs
    out = []
    if t['low_cut'] and t['low_cut'] < top:
        out += [_highpass(t['low_cut'], fs, 0.5412), _highpass(t['low_cut'], fs, 1.3066)]   # 4th-order Butterworth
    if t['bass']:
        out.append(_shelf(BASS_HZ, fs, t['bass'], False))
    if t['treble'] and TREBLE_HZ < top:
        out.append(_shelf(TREBLE_HZ, fs, t['treble'], True))
    for c in t['cuts']:
        if c['hz'] < top:
            out.append(_peak(c['hz'], fs, c['db'], WIDTHS[c['width']]))
    return out


def response(t, freqs, fs=48000):
    """dB at each frequency: what the page draws."""
    secs = sections(t, fs)
    out = []
    for f in freqs:
        w = 2 * math.pi * f / fs
        z1, z2 = complex(math.cos(-w), math.sin(-w)), complex(math.cos(-2 * w), math.sin(-2 * w))
        h = 1
        for b0, b1, b2, a1, a2 in secs:
            h *= (b0 + b1 * z1 + b2 * z2) / (1 + a1 * z1 + a2 * z2)
        out.append(round(20 * math.log10(max(abs(h), 1e-9)), 2))
    return out


_compiled = {}


def _chain(secs, guard, fs):
    """One function running every section, and the guard, over a list of
    floats in place. Transposed direct form II: two numbers kept a section."""
    key = (tuple(secs), guard, fs)
    fn = _compiled.get(key)
    if fn:
        return fn
    lines = ['def run(x, ceiling):']
    for i in range(len(secs)):
        lines.append('    s%da = s%db = 0.0' % (i, i))
    if guard:
        lines.append('    env = 0.0; g = 1.0')
    lines.append('    for i in range(len(x)):')
    lines.append('        v = x[i]')
    for i, (b0, b1, b2, a1, a2) in enumerate(secs):
        lines.append('        o = %r * v + s%da' % (b0, i))
        lines.append('        s%da = %r * v - %r * o + s%db' % (i, b1, a1, i))
        lines.append('        s%db = %r * v - %r * o' % (i, b2, a2))
        lines.append('        v = o')
    if guard:
        rel = math.exp(-1 / (GUARD_RELEASE_S * fs))
        att = 1 - math.exp(-1 / (0.002 * fs))
        lines += ['        m = v if v > 0 else -v',
                  '        env = m if m > env else env * %r' % rel,
                  '        want = ceiling / env if env > ceiling else 1.0',
                  '        g += (want - g) * (1.0 if want < g else %r)' % att,
                  '        v *= g']
    lines.append('        x[i] = v')
    scope = {}
    exec(compile('\n'.join(lines), '<tuning>', 'exec'), scope)
    if len(_compiled) > 32:
        _compiled.clear()
    _compiled[key] = fn = scope['run']
    return fn


def apply(samples, rate, t):
    """16-bit mono samples (bytes) tuned, as bytes; the same bytes when the
    tuning changes nothing."""
    t = clean(t)
    if flat(t):
        return samples
    a = array.array('h', samples)
    if sys.byteorder != 'little':
        a.byteswap()
    peak = max((abs(v) for v in a), default=0)
    if not peak:
        return samples
    secs = sections(t, rate)
    # The guard always runs: Off holds the sound to its own untuned peak, so
    # a filter's overshoot at the start of a note is caught there and then,
    # rather than turning the whole sound down (Low Cut alone cost up to
    # 4.5 dB that way, measured 24 Dec 2026).
    guard = GUARDS[t['guard']] or 1.0
    x = [float(v) for v in a]
    _chain(secs, True, rate)(x, guard * peak)
    top = max(max(x), -min(x)) if x else 0
    k = peak / top if top > peak else 1.0             # never louder at its peak than untuned
    out = array.array('h', (int(max(-32768, min(32767, v * k))) for v in x))
    if sys.byteorder != 'little':
        out.byteswap()
    return out.tobytes()


_cache, _lock = {}, threading.Lock()
CACHE_MAX = 16


def apply_wav(data, t):
    """A mono 16-bit WAV tuned, as WAV bytes. Remembers the last few, so a
    sound played again (a ringing alarm, the next alert) costs nothing."""
    if flat(t):
        return data
    key = hashlib.sha1(data + json.dumps(clean(t), sort_keys=True).encode()).hexdigest()
    with _lock:
        hit = _cache.get(key)
    if hit is not None:
        return hit
    with wave.open(io.BytesIO(data)) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            return data
        rate, frames = w.getframerate(), w.readframes(w.getnframes())
    tuned = apply(frames, rate, t)
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(tuned)
    out = buf.getvalue()
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[key] = out
    return out
