"""What the backlight should do: a color, how bright, and how it moves.

The screen code decides this every frame and hands it on as a `Light`: a
color name (it is a `str`, so everything that compared colors by name still
works) that also carries a `spec`, the whole description the backlight
process animates (glow.py). Nothing here touches a pin.

Red, yellow, cyan and magenta mean alerts, so the calm palette is white, warm
white, green, blue and purple. Color Cycle passes through every color, alerts'
included; that is the person's choice and the settings page says so.
"""

# Each color as how hard to drive the red, green and blue pins, 0-1, before
# gamma. Warm white and purple only look right on a dimming backlight; on
# plain on/off pins they come out as the nearest of the eight.
#
# The mixed colors are the ones tuned by eye on a monitor-io backlight with
# the Color Tuner until the glass matched the settings page (Dec 2026). Its
# green LED is the strongest of the three, so every color with green in it
# drives green below full, and blue takes a little green to read as the
# page's blue rather than a deep violet. Full red, green and blue alone are
# left as they are: there is nothing to balance in one LED.
RGB = {
    'off': (0, 0, 0), 'red': (1, 0, 0), 'green': (0, 1, 0), 'blue': (0, 0.65, 1),
    'yellow': (1, 0.65, 0), 'cyan': (0, 0.72, 1), 'magenta': (1, 0, 1), 'white': (1, 0.8, 1),
    'warm': (1, 0.75, 0.65), 'purple': (0.65, 0, 1), 'cycle': (1, 1, 1), 'orange': (1, 0.35, 0),
}

EFFECTS = ('steady', 'flash', 'breathe')
ALERT_TIERS = ('emergency', 'warning', 'watch', 'advisory')
LOUD = ('watch', 'warning', 'emergency')


class Light(str):
    """A backlight color by name, with `spec` saying the rest."""

    def __new__(cls, name, spec=None):
        self = str.__new__(cls, name)
        self.tier = None           # the alert it shows ('unknown' for no alert check), or None for calm
        self.spec = spec or {'rgb': list(RGB.get(name, RGB['white'])), 'level': 1.0, 'effect': 'steady'}
        return self

    @property
    def level(self):
        return self.spec.get('level', 1.0)

    @property
    def effect(self):
        return self.spec.get('effect', 'steady')


def make(name, cfg, level=1.0, effect='steady', **extra):
    """A Light for `name` at `level` (0-1) doing `effect`, timed by the
    settings: flash on and off times, breath length, cycle length, fade."""
    if name == 'off' or level <= 0:
        name, level, effect = 'off', 0.0, 'steady'
    if name == 'cycle':
        effect = 'cycle'
    spec = {'rgb': mix(name, cfg), 'level': round(float(level), 3), 'effect': effect,
            'fade': float(cfg.get('fade_seconds') or 0) if cfg.get('change_effect') == 'fade' else 0.0}
    if effect == 'flash':
        spec['on'], spec['off'] = float(cfg.get('flash_on') or 0.5), float(cfg.get('flash_off') or 0.5)
    elif effect == 'breathe':
        spec['period'] = float(cfg.get('breathe_seconds') or 3)
    elif effect == 'cycle':
        spec['period'] = float(cfg.get('cycle_seconds') or 30)
    bal = balance(cfg)
    if bal:
        spec['balance'] = bal
    spec.update(extra)
    return Light(name, spec)


# The colors the Color Tuner can set, each as how hard to drive red, green
# and blue (0-100). Saved in `color_mix` only where it differs from RGB.
TUNABLE = ('white', 'warm', 'green', 'blue', 'purple', 'red', 'orange', 'yellow', 'cyan', 'magenta')


def mix(name, cfg):
    """[r, g, b] 0-1 for `name`: the Color Tuner's mix for it, else the built-in."""
    own = (cfg.get('color_mix') or {}).get(name)
    if own and name in TUNABLE:
        return [max(0, min(100, int(v))) / 100 for v in own]
    return list(RGB.get(name, RGB['white']))


def clean_mix(value):
    """The Color Tuner's saved mixes, or None if they are not mixes at all:
    a known color each, three whole numbers 0-100, not all zero."""
    if isinstance(value, str):
        import json
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, dict):
        return None
    out = {}
    for name, rgb in value.items():
        if name not in TUNABLE or not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
            continue
        try:
            vals = [int(v) for v in rgb]
        except (TypeError, ValueError):
            continue
        if all(0 <= v <= 100 for v in vals) and any(vals):
            out[name] = vals
    return out


def balance(cfg):
    """Color Balance: how hard to drive each LED, as [r, g, b] 0-1, or None
    when all three are at 100%. On a backlight whose LEDs are not equally
    bright, white comes out tinted and every mixed color with it."""
    bal = [max(10, min(100, int(cfg.get('balance_' + c) or 100))) / 100 for c in ('red', 'green', 'blue')]
    return None if bal == [1.0, 1.0, 1.0] else bal


def calm_name(kind, cfg):
    """The color for a screen of this kind when nothing is wrong: its own
    setting, or the clock's when it says Same as Clock."""
    own = cfg.get('color_' + kind) if kind != 'clock' else None
    return own if own and own != 'same' else (cfg.get('calm_color') or 'white')


# Each alert's color unless the Look tab says otherwise; 'unknown' is the
# clock not being able to check for alerts at all.
ALERT_COLORS = {'emergency': 'red', 'warning': 'red', 'watch': 'yellow', 'advisory': 'cyan', 'unknown': 'magenta'}


def alert_color(tier, cfg):
    return cfg.get('color_' + tier) or ALERT_COLORS[tier]


def effect_for(tier, cfg):
    eff = cfg.get('effect_' + tier) or 'steady'
    # Before Light Effects, emergencies had a Flash switch; turned off, it
    # still means steady.
    if tier == 'emergency' and eff == 'flash' and cfg.get('flash_emergency') is False:
        return 'steady'
    return eff if eff in EFFECTS else 'steady'


def brightness(cfg):
    return max(0, min(100, int(cfg.get('brightness') or 100))) / 100


def sunrise(cfg, start, end):
    """The wake light: from `start` to `end` (seconds since 1970), dark red
    brightening to warm white. The backlight process works out where it is
    from the clock, so it moves smoothly between frames."""
    spec = {'rgb': list(RGB['warm']), 'level': 1.0, 'effect': 'sunrise', 'from': float(start),
            'to': float(end), 'fade': 0.0}
    if balance(cfg):
        spec['balance'] = balance(cfg)
    return Light('warm', spec)
