"""Every word the screen shows, so the owner can reword any of them on the
settings page's Language tab, and a whole set can be saved as a language
file for another country.

Code never writes screen words itself: it asks `say(key, **fill)`. A phrase
with a value in it carries a marker, "Until {time}", and a reworded phrase
may move the markers anywhere or leave one out, but never name one the
phrase does not have (it would show as {typo} on the screen). A picture's
name, {bell}, goes in any phrase (pictures.py).

What the screen cannot change: the weather service's own alert names
("Tornado Warning") come from the weather service, and the screen's
character set has no accented letters, so é shows as ?.
"""

import re

FIELD = re.compile(r'\{(\w+)\}')
MAX_LEN = 48                       # longer still scrolls, but nothing here needs more

# (group, [(key, default, where it shows)])
CATALOG = [
    ('Days and Months', [
        ('day.mon', 'Mon', ''), ('day.tue', 'Tue', ''), ('day.wed', 'Wed', ''), ('day.thu', 'Thu', ''),
        ('day.fri', 'Fri', ''), ('day.sat', 'Sat', ''), ('day.sun', 'Sun', ''),
        ('dayl.mon', 'Monday', 'Long date'), ('dayl.tue', 'Tuesday', ''), ('dayl.wed', 'Wednesday', ''),
        ('dayl.thu', 'Thursday', ''), ('dayl.fri', 'Friday', ''), ('dayl.sat', 'Saturday', ''),
        ('dayl.sun', 'Sunday', ''),
        ('mon.1', 'Jan', ''), ('mon.2', 'Feb', ''), ('mon.3', 'Mar', ''), ('mon.4', 'Apr', ''),
        ('mon.5', 'May', ''), ('mon.6', 'Jun', ''), ('mon.7', 'Jul', ''), ('mon.8', 'Aug', ''),
        ('mon.9', 'Sep', ''), ('mon.10', 'Oct', ''), ('mon.11', 'Nov', ''), ('mon.12', 'Dec', ''),
        ('time.am', 'AM', ''), ('time.pm', 'PM', ''),
        ('today', 'Today', 'Forecast'), ('tomorrow', 'Tomorrow', 'Forecast'),
    ]),
    ('Starting Up and Stopping', [
        ('stop.start', 'Starting Up', ''),
        ('stop.update', 'Updating', ''), ('stop.update2', 'Back in a Minute', ''),
        ('stop.restart', 'Restarting', ''), ('stop.restart2', 'One Moment', ''),
        ('stop.reboot2', 'Back in a Minute', 'Under Restarting, for a full restart'),
        ('stop.off', 'Shut Down', ''), ('stop.off2', 'Safe to Unplug', ''),
        ('wifi.reset', 'Wi-Fi Reset', 'The clock unplugged and replugged a stuck Wi-Fi adapter'),
        ('wifi.reset2', 'Reconnecting', ''),
        ('unset.top', 'Setting the time', 'Until the internet sets the time'),
        ('unset.bottom', 'Needs internet', ''),
        ('setup.top', 'Weather clock', 'A new clock with no town'), ('setup.bottom', 'needs your town', ''),
        ('setup.open', 'Open in browser:', ''), ('setup.nonet', 'No network', ''),
    ]),
    ('Weather Status', [
        ('w.loading', 'Loading weather', 'Classic face'), ('w.offline', 'Weather offline', 'Classic face'),
        ('w.stoff', 'Station offline', 'Classic face'), ('w.none', 'No readings', ''),
        ('w.old', 'Readings old', 'Classic face'), ('w.oldmin', 'Old: {n} min', 'Classic face'),
        ('w.noalert', 'No alert check', 'Classic face'),
        ('w.weather', 'Weather', 'Over Loading and offline'), ('w.loading2', 'Loading', ''),
        ('w.offline2', 'offline', ''), ('w.station', 'Weather station', ''), ('w.notrep', 'not reporting', ''),
        ('w.are', 'Readings are', ''), ('w.minold', '{n} minutes old', ''), ('w.old2', 'old', ''),
        ('w.battery', 'Station battery', ''), ('w.low', 'low', ''),
        ('w.cant', "Can't check", ''), ('w.foralerts', 'for alerts', ''),
        ('w.alert', 'Alert', 'Over an alert'),
    ]),
    ('Readings', [
        ('r.temp', 'Temperature', 'Its own screen'), ('r.feels', 'feels', '72°F feels 75°'),
        ('r.wind', 'Wind', ''), ('r.calm', 'Calm', 'Wind under 1 mph'), ('r.windcalm', 'Wind calm', ''),
        ('r.gust', 'g', 'Before the gust: Wind NE 2 g7'),
        ('r.hum', 'Humidity', ''), ('r.humshort', 'Hum', 'Classic face'), ('r.dew', 'Dew point', ''),
        ('r.dewshort', 'Dew', 'Classic face'),
        ('r.rain', 'Rain', 'Classic face'), ('r.raintoday', 'Rain today', ''), ('r.now', 'Now', 'Rain rate'),
        ('r.rainrate', 'Rain rate', ''), ('r.pressure', 'Pressure', ''),
        ('r.rising', 'rising', 'Pressure'), ('r.falling', 'falling', ''), ('r.steady', 'steady', ''),
        ('r.high', 'High', ''), ('r.low', 'Low', ''), ('r.thigh', "Today's high", ''),
        ('r.tlow', "Today's low", ''), ('r.at', 'at', '38°F at 4:12 PM'),
        ('r.topgust', 'Top gust', ''), ('r.topgusttoday', 'Top gust today', ''),
        ('r.month', 'Month', ''), ('r.thismonth', 'This month', ''),
        ('r.monthlohi', 'Low {lo} high {hi}', 'This month'),
        ('r.solar', 'Solar', ''), ('r.uv', 'UV index', ''), ('r.indoor', 'Indoor', ''),
        ('r.indoorhum', 'Indoor hum', ''), ('r.indoorhumidity', 'Indoor humidity', ''),
    ]),
    ('Forecast, Sun and Moon', [
        ('f.rain', 'Rain chance {n}%', ''),
        ('f.sunrise', 'Sunrise {time}', ''), ('f.sunset', 'Sunset {time}', ''),
        ('moon.lit', 'Moon {n}% lit', ''),
        ('moon.0', 'New moon', ''), ('moon.1', 'Waxing crescent', ''), ('moon.2', 'First quarter', ''),
        ('moon.3', 'Waxing gibbous', ''), ('moon.4', 'Full moon', ''), ('moon.5', 'Waning gibbous', ''),
        ('moon.6', 'Last quarter', ''), ('moon.7', 'Waning crescent', ''),
    ]),
    ('Home Lights', [
        ('l.away', 'Away mode', ''), ('l.alloff', 'Lights all off', ''), ('l.on', 'Lights: {n} on', ''),
        ('l.lightson', 'Lights on', 'Over the names'), ('l.one', '{n} light', 'Late at night'),
        ('l.many', '{n} lights', ''), ('l.still', 'still on', ''),
    ]),
    ('Your Alerts', [
        ('a.freezing', 'Freezing {t}', ''), ('a.cold', 'Cold {t}', ''), ('a.heat', 'Heat, feels {t}', ''),
        ('a.wind', 'High wind, gusts {n}', ''), ('a.rain', 'Rain started', ''),
        ('a.pressure', 'Pressure falling fast', ''), ('a.test', 'Test {event}', 'Test on the Clock'),
    ]),
    ('Alarm Clock', [
        ('al.wake', 'Wake Up', 'Between the bells while ringing'),
        ('al.snoozed', 'Snoozed', ''), ('al.until', 'Until {time}', ''), ('al.inmin', 'In {n} Min', ''),
        ('al.alarm', 'Alarm', 'Alarm / Stopped'), ('al.stopped', 'Stopped', ''),
        ('al.limit', 'Snooze Limit', ''), ('al.limitstop', 'Alarm Stopped', 'Under Snooze Limit'),
        ('al.on', 'Alarm On', ''), ('al.off', 'Alarm Off', ''), ('al.all', 'All Alarms', 'Under Alarm Off'),
        ('al.count', '{n} Alarms Set', 'Under Alarm On'),
        ('al.daily', 'Daily', 'Under Alarm On'), ('al.weekdays', 'Weekdays', ''), ('al.weekends', 'Weekends', ''),
        ('al.morning', 'Good Morning', ''), ('al.hilo', 'High {hi} Low {lo}', 'Under Good Morning'),
    ]),
    ('Timer', [
        ('t.left', '{time}', 'Counting down, beside the hourglass'),
        ('t.up', "Time's Up", 'Between the bells when it ends'),
        ('t.started', 'Timer Started', ''), ('t.for', '{n} Min', 'Under Timer Started'),
        ('t.stopped', 'Timer', 'Timer / Canceled'), ('t.canceled', 'Canceled', ''),
        ('t.done', 'Timer Done', 'When it is stopped ringing'),
    ]),
    ('Button', [
        ('b.release', 'Release to', 'Held 2 seconds'), ('b.stop', 'Stop Alarm', ''),
        ('b.next', 'Next Screen', ''), ('b.timer', 'Start Timer', ''), ('b.timerstop', 'Cancel Timer', ''), ('b.lighton', 'Backlight On', ''), ('b.lightoff', 'Backlight Off', ''),
        ('b.offin', 'Shut Down in {n}', 'Held 5 seconds'), ('b.off', 'Shut Down', ''),
        ('b.canceled', 'Canceled', ''), ('b.speak', 'Say the Time', ''),
    ]),
    ('Reminders and Messages', [
        ('rem.today', 'Today', 'Under a reminder\'s name'), ('rem.tomorrow', 'Tomorrow', ''),
        ('rem.days', 'In {n} Days', ''), ('rem.bday', 'Happy Birthday', 'Over the name, on the day'),
        ('rem.bdaysoon', 'Birthday', 'Over the name and when, before the day'),
        ('msg.top', 'Message', 'Over a message sent to the clock'),
    ]),
    ('Network and Clock Board', [
        ('n.wifi', 'Wi-Fi', ''), ('n.ethernet', 'Ethernet', ''), ('n.none', 'No Network', ''),
        ('c.board', 'Clock Board', ''), ('c.notfound', 'Not Found', ''), ('c.battery', 'Clock Battery', ''),
        ('c.dead', 'Dead, Replace It', ''), ('c.stops', 'Stops on Battery', ''),
    ]),
]

DEFAULT = {k: d for _, rows in CATALOG for k, d, _ in rows}
_mine = {}


def fields(text):
    return set(FIELD.findall(text or ''))


def clean(words):
    """Only known phrases, as text, no longer than MAX_LEN, naming no marker
    their default does not have, and not the default itself (so a file holds
    only what was changed, and a later default still reaches it)."""
    out = {}
    if not isinstance(words, dict):
        return out
    for key, text in words.items():
        if key not in DEFAULT or not isinstance(text, str):
            continue
        text = ''.join(ch for ch in text if ch >= ' ')[:MAX_LEN]
        from . import pictures
        odd = {f for f in fields(text) - fields(DEFAULT[key]) if not pictures.known(f)}
        if text == DEFAULT[key] or odd:
            continue
        out[key] = text
    return out


def use(words):
    """Called with the settings' `words` each time they change."""
    global _mine
    _mine = clean(words)


def say(key, **fill):
    from . import pictures
    text = _mine.get(key, DEFAULT[key])

    def one(m):
        k = m.group(1)
        if k in fill:
            return str(fill[k])
        return pictures.token(k) if pictures.known(k) else ''
    return FIELD.sub(one, text)


def day(dt, long=False):
    k = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')[dt.weekday()]
    return say(('dayl.' if long else 'day.') + k)


def month(dt):
    return say('mon.%d' % dt.month)


def language_file(words, name=''):
    """What Export downloads: only the changed phrases."""
    return {'format': 'weather-clock-words', 'version': 1, 'language': str(name or '')[:40],
            'words': clean(words)}
