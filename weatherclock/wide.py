"""The clock's screens on a 20x4 (SparkFun's SerLCD 20x4): four rows of 20.

Each layout keeps what it shows on a 16x2 and uses the room for more of it,
built from the same pieces (screens.py), so the words, units, pictures and
alerts are the 16x2's own:

  time_date  the 16x2's screens two at a time, the time and date with the
             first weather screen; a long line scrolls across 20
  big        the big digits on the top two rows, the date and one reading
             (turn about, as on the classic face) below
  classic    the date and time on top, three readings at once below

A warning or an emergency takes the bottom three rows on every layout, the
time staying on top, its text wrapped in whole words.

Everything else on the clock (the alarm ringing, a message as it arrives, the
network screen, a held button) is a 16x2 frame and shows in the middle
(`grow`), as it does now. Until the time is known since boot, so does the
whole clock: `frame` returns None and the 16x2 frame is used.
"""

from . import screens as sc
from .words import say

COLS, ROWS = 20, 4
BLANK = ' ' * COLS


def pad(line):
    """A 16x2 line in the middle of a 20-wide row."""
    return '  ' + sc.fit(line) + '  '


def grow(top, bottom):
    """A 16x2 frame on a 20x4: the middle two rows, the middle 16 columns."""
    return [BLANK, pad(top), pad(bottom), BLANK]


def middle(lines):
    """Up to four rows, the lines in the middle of them."""
    lines = list(lines)[:ROWS]
    above = (ROWS - len(lines)) // 2
    return [BLANK] * above + lines + [BLANK] * (ROWS - above - len(lines))


def wrap(text, t, n=3):
    """`text` in whole words over `n` rows of 20, n rows at a time when it
    needs more, each lot up for four seconds."""
    parts = sc.text_pages(text or '', COLS)
    lots = [parts[i:i + n] for i in range(0, len(parts), n)] or [['']]
    lot = lots[int(t // 4) % len(lots)]
    out = [sc.center(p, COLS) for p in lot]
    while len(out) < n:
        out.append(BLANK)
    return out


def clock_line(now, cfg):
    """'Sat 12/26     2:05:37p': the classic face's line with room for seconds."""
    date = '%s %d/%d' % (sc.day_name(now), now.month, now.day)
    if cfg.get('clock_24h'):
        t = '%d:%02d:%02d' % (now.hour, now.minute, now.second)
    else:
        t = '%d:%02d:%02d%s' % (now.hour % 12 or 12, now.minute, now.second, 'a' if now.hour < 12 else 'p')
    return date + ' ' * max(1, COLS - len(date) - len(t)) + t


def frame(now, w, settings=None, t=None, time_known=True, outlook=None, lights=None, rotation=None):
    """(rows, color) for this moment, or None while the time is not known."""
    if t is None:
        t = now.timestamp()
    if not time_known:
        return None
    cfg, w, tier = sc.prepare(w, settings)
    alert = sc.alert_text(w, now, cfg['time_format']) if tier not in ('unknown', 'none') else None
    loud = alert and sc.TIER_RANK[tier] >= sc.TIER_RANK['warning']
    if cfg['layout'] == 'time_date':
        if loud:
            rows = [sc.center(sc.time_text(now, cfg['time_format']), COLS)] + wrap(alert, t)
            return rows, sc.pick_light(now, tier, 'clock', cfg, lights)
        rows, kind = _time_date(now, w, cfg, t, tier, alert, outlook, lights, rotation)
        return rows, sc.pick_light(now, tier, kind, cfg, lights)
    color = sc.pick_light(now, tier, 'clock', cfg, lights)
    if loud:
        top = clock_line(now, cfg) if cfg['layout'] == 'classic' else sc.center(
            sc.time_text(now, cfg['time_format']), COLS)
        return [top] + wrap(alert, t), color
    pages = _pages(now, w, cfg, tier, outlook, lights)
    if cfg['layout'] == 'big':
        face = sc.face_for(t, cfg['faces'])
        two = _face(face, now, w, cfg)
        if two:
            if face in ('time_temp', 'time_seconds'):       # these already show the day: two readings
                lot = _lot(pages, int(t // cfg['page_seconds']), 2)
                below = [_turn(pages, alert, t, cfg), lot[1]] if alert else lot
            else:
                below = [sc.center(sc.date_text(now, cfg['date_format']), COLS), _turn(pages, alert, t, cfg)]
            return [pad(two[0]), pad(two[1])] + below, color
    # classic, or a big face with nothing to show big (time_temp with no temperature)
    if alert:
        hold, page = sc.alert_seconds(alert, cfg), cfg['page_seconds']
        k = int(t // (hold + page))
        below = [sc.long_line(alert, t % (hold + page), cfg, COLS)] + _lot(pages, k, 2)
    else:
        below = _lot(pages, int(t // cfg['page_seconds']), 3)
    return [clock_line(now, cfg)] + below, color


def _face(face, now, w, cfg):
    if face == 'big_time':
        return sc.big_time(now, cfg['clock_24h'], cfg['digit_style'], cfg['big_seconds'])
    if face == 'big_minutes_seconds':
        return sc.big_minutes_seconds(now, cfg['clock_24h'], cfg['digit_style'])
    if face == 'time_seconds':
        return sc.time_seconds(now, cfg['clock_24h'], cfg['digit_style'])
    if face == 'time_temp':
        return sc.time_temp(now, w, cfg['clock_24h'], cfg['digit_style'])
    return None


def _pages(now, w, cfg, tier, outlook, lights):
    """The classic face's readings (one line each), as screens.py has them."""
    pages = sc.reading_pages(w, cfg)
    if tier == 'unknown' and w is not None and w.get('station') is not None:
        pages = pages + [say('w.noalert')]
    for top, bottom in sc.extra_screens(now, dict(cfg, show_icons=False), outlook, lights):
        pages += [p for p in (top, bottom) if p and len(p) <= COLS]
    return pages or ['']


def _lot(pages, k, n):
    """The k-th lot of n readings, wrapping round; blank rows when fewer."""
    if len(pages) <= n:
        lot = list(pages)
    else:
        start = (k * n) % len(pages)
        lot = [pages[(start + i) % len(pages)] for i in range(n)]
    out = [sc.center(p, COLS) for p in lot]
    return out + [BLANK] * (n - len(out))


def _turn(pages, alert, t, cfg):
    """One row: the readings in turn, or an alert and a reading turn about."""
    if alert:
        hold, page = sc.alert_seconds(alert, cfg), cfg['page_seconds']
        at = t % (hold + page)
        if at < hold:
            return sc.long_line(alert, at, cfg, COLS)
        return sc.center(pages[int(t // (hold + page)) % len(pages)], COLS)
    return sc.center(pages[int(t // cfg['page_seconds']) % len(pages)], COLS)


def _time_date(now, w, cfg, t, tier, alert, outlook, lights, rotation):
    """The 16x2's screens, packed into fours: (rows, kind)."""
    clock = sc.time_text(now, cfg['time_format'])
    pic = sc.icons.char((outlook or {}).get('sky')) if cfg['show_icons'] else ''
    weather = [(s, 'weather') for s in sc.weather_screens(w, pic if w and w.get('status') == 'live' else '', cfg)]
    pages = [((clock, sc.date_text(now, cfg['date_format'])), 'clock')] + weather \
        + sc.extra_screens(now, cfg, outlook, lights, kinds=True)
    if tier == 'unknown' and w is not None:
        pages.insert(1, ((say('w.cant'), say('w.foralerts')), 'weather'))
    if alert:
        pages.insert(1, ((say('w.alert'), alert), 'alert'))
    groups = []                                   # [(lines, kind, is_alert, has_clock)]
    for (top, bottom), kind in pages:
        lines = [x for x in (top, bottom) if x is not None]
        if groups and len(groups[-1][0]) + len(lines) <= ROWS:
            groups[-1][0].extend(lines)
            groups[-1][2] |= kind == 'alert'
        else:
            groups.append([list(lines), kind, kind == 'alert', kind == 'clock'])
    lengths = []
    for lines, kind, has_alert, has_clock in groups:
        n = sc._long_enough(lines, cfg['weather_seconds'], cfg)
        if has_alert:
            n = max(n, sc.alert_seconds(alert, cfg))
        if has_clock:
            n = max(n, cfg['time_seconds'])
        lengths.append(n)
    if rotation is not None:
        i, at = rotation.place(lengths, t)
    else:
        at, i = t % sum(lengths), 0
        while at >= lengths[i]:
            at -= lengths[i]
            i += 1
    lines, kind, _, _ = groups[i]
    rows = [sc.long_line(x, at, cfg, COLS) for x in lines]
    return middle(rows), ('weather' if kind == 'alert' else kind)


def with_mark(rows, cfg):
    """A bell in the top row's last cell while an alarm is set, when it is free."""
    from . import alarmui, pictures
    if not cfg.get('alarm_mark', True) or not alarmui.any_alarm_on(cfg):
        return rows
    top = rows[0]
    if len(top) != COLS or top[-2:] != '  ':
        return rows
    return [top[:-1] + pictures.token('bell')] + list(rows[1:])
