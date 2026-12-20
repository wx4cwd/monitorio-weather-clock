"""Run the clock.

  python3 -m weatherclock                 settings from /etc/weather-clock.json
  python3 -m weatherclock --preview       draw in this terminal (on a Mac)
  python3 -m weatherclock --config FILE   settings from FILE
  python3 -m weatherclock --test-colors   step through every backlight color
"""

import argparse
import json
import os
import threading
import time
from datetime import datetime

from . import bigdigits, lcd, screens, weather

CONFIG = '/etc/weather-clock.json'


def load_settings(path):
    if path and os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


class Display:
    """One `draw(line1, line2, color)` whatever is on the other end."""

    def __init__(self, cfg):
        kind = cfg.get('screen', 'preview')
        style = cfg.get('digit_style', 'rounded')
        if kind == 'preview':
            self.preview = lcd.Preview(pieces=bigdigits.preview_map(style))
            return
        self.preview = None
        if kind == 'gpio':
            g = cfg['gpio']
            bus = lcd.GpioBus(g['rs'], g['e'], g['d4'], g['d5'], g['d6'], g['d7'],
                              g.get('d0'), g.get('d1'), g.get('d2'), g.get('d3'))
        elif kind == 'i2c':
            i = cfg.get('i2c', {})
            bus = lcd.I2cBus(i.get('bus', 0), int(str(i.get('address', '0x27')), 0))
        else:
            raise SystemExit('screen must be preview, gpio or i2c, not %r' % kind)
        self.screen = lcd.Hd44780(bus, glyphs=bigdigits.glyphs(style))
        b = cfg.get('backlight')
        self.light = (lcd.RgbBacklight(b['red'], b['green'], b['blue'],
                                       b.get('active_low', False))
                      if b else lcd.NoBacklight())

    def draw(self, line1, line2, color):
        if self.preview:
            self.preview.draw(line1, line2, color)
        else:
            self.screen.show(line1, line2)
            self.light.set(color)


def test_colors(display):
    for c in screens.COLORS:
        display.draw(screens.fit('Color test'), screens.fit(c), c)
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser(prog='weatherclock')
    ap.add_argument('--config', default=CONFIG)
    ap.add_argument('--preview', action='store_true')
    ap.add_argument('--test-colors', action='store_true')
    args = ap.parse_args()

    cfg = load_settings(args.config)
    if args.preview:
        cfg['screen'] = 'preview'
    display = Display(cfg)
    if args.test_colors:
        return test_colors(display)

    feed = weather.Feed(cfg.get('feed_url', weather.URL),
                        every=cfg.get('feed_seconds', 60))

    # The feed is asked on its own thread: a slow answer (up to 10 s) must not
    # stop the clock.
    def ask():
        while True:
            feed.poll()
            time.sleep(1)
    threading.Thread(target=ask, daemon=True).start()

    screen_cfg = {k: cfg[k] for k in screens.DEFAULTS if k in cfg}  # faces included
    while True:
        display.draw(*screens.frame(datetime.now(), feed.current(), screen_cfg,
                                    t=time.monotonic()))
        time.sleep(0.1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
