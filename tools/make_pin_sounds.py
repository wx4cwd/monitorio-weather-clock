"""Writes weatherclock/sounds/pin.json: each recording in weatherclock/sounds
as the steps a buzzer can play (a pitch, or silence, for so many ms), by
tracking the loudest pitch every 20 ms. Run on a computer with numpy after a
recording changes:

    python3 tools/make_pin_sounds.py

The clock never runs this; it only reads the JSON.
"""

import json
import os
import wave

import numpy as np

HERE = os.path.join(os.path.dirname(__file__), '..', 'weatherclock', 'sounds')
WIN_MS = 20


def track(path):
    w = wave.open(path)
    rate = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768
    win = int(rate * WIN_MS / 1000)
    runs = []
    for i in range(0, len(x) - win + 1, win):
        seg = x[i:i + win] * np.hanning(win)
        if np.sqrt(np.mean(seg ** 2)) < 0.02:
            hz = 0
        else:
            spec = np.abs(np.fft.rfft(seg, n=8192))
            freqs = np.fft.rfftfreq(8192, 1 / rate)
            hz = int(round(freqs[np.argmax(spec[5:]) + 5]))
        # a run goes on while the pitch stays within 2% (sweeps become steps)
        if runs and ((hz == 0 and runs[-1][0] == 0) or
                     (hz and runs[-1][0] and abs(runs[-1][0] - hz) <= 0.02 * hz)):
            runs[-1][1] += WIN_MS
        else:
            runs.append([hz, WIN_MS])
    while runs and runs[-1][0] == 0:
        runs.pop()
    return runs


def main():
    out = {}
    for name in sorted(os.listdir(HERE)):
        if name.endswith('.wav'):
            out[name[:-4]] = track(os.path.join(HERE, name))
    with open(os.path.join(HERE, 'pin.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    for k, v in out.items():
        print('%-18s %3d steps, %.1f s' % (k, len(v), sum(ms for _, ms in v) / 1000))


if __name__ == '__main__':
    main()
