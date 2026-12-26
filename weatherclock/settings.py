"""The settings a person can change from the box's own web page.

Every setting is a pick from a fixed list (CHOICES), so the page can never
store something the screen does not know how to draw, and a form posted by
anything on the network can at worst choose another listed option.

Four kinds of setting are not picks from a list, and each is checked by
its own rule: the town (`location`), the order of the weather readings
(`readings`, only known reading names, each once), a Davis WeatherLink Live's
address (`davis_host`, a plain name or IPv4 address, so nothing else can be
put into the URL the clock asks), and the WeatherLink.com key, secret and
station (letters, digits and dashes). The secret is never sent back to a
browser (web.py), and settings.json is kept readable by the clock alone.

The town (`location`) comes from a search. It is
checked field by field (clean_place): numbers in range, a time zone the box
knows, short text. Its name is only ever shown escaped and its numbers only
ever sent to the weather services, so a posted place can at worst be
somewhere else.

Where each value comes from, last wins:
  screens.DEFAULTS
  /etc/weather-clock.json        what install wrote: the wiring, the feed
  <state dir>/settings.json      what the web page saved
"""

import json
import os
import re
import threading
from zoneinfo import ZoneInfo

from . import bigdigits, light, readings, ring, screens, sound, speech


def _seconds(*ns):
    return [(n, '%d seconds' % n) for n in ns]


# Calm colors only: red, yellow, cyan and magenta mean alerts.
PALETTE = [('white', 'White'), ('warm', 'Warm White'), ('green', 'Green'), ('blue', 'Blue'),
           ('purple', 'Purple')]
EFFECTS = [('steady', 'Steady'), ('flash', 'Flash'), ('breathe', 'Breathe')]
ALARM_COLORS = [('red', 'Red'), ('orange', 'Orange'), ('yellow', 'Yellow'), ('green', 'Green'),
                ('cyan', 'Cyan'), ('blue', 'Blue'), ('purple', 'Purple'), ('magenta', 'Magenta'),
                ('white', 'White'), ('warm', 'Warm White')]
SHOW_SECONDS = [(v, '%d Second%s' % (v, '' if v == 1 else 's')) for v in (1, 2, 3, 4, 5, 8, 10)]
ALERT_PALETTE = [('red', 'Red'), ('orange', 'Orange'), ('yellow', 'Yellow'), ('green', 'Green'), ('cyan', 'Cyan'), ('blue', 'Blue'), ('purple', 'Purple'), ('magenta', 'Magenta'), ('white', 'White')]

BALANCE = [(100, '100%'), (95, '95%'), (90, '90%'), (85, '85%'), (80, '80%'), (75, '75%'), (70, '70%'), (65, '65%'), (60, '60%'), (50, '50%'), (40, '40%')]

CHOICES = {
    'layout': [
        ('time_date', 'Time and date, then weather screens'),
        ('classic', 'Date and time on top, one reading below'),
        ('big', 'Big digits'),
    ],
    'time_format': list(screens.TIME_FORMATS.items()),
    'date_format': list(screens.DATE_FORMATS.items()),
    'time_seconds': _seconds(4, 6, 8, 10, 15, 20, 30),
    'weather_seconds': _seconds(3, 4, 5, 6, 8, 10),
    'long_text': [('scroll', 'Scroll'), ('pages', 'Page by Page')],
    'alert_hold': [('once', 'Shown Once'), ('twice', 'Shown Twice'), (15, '15 seconds'), (30, '30 seconds'),
                   (60, '1 minute')],
    'help_text': [('hint', 'Hint'), ('always', 'Always'), ('off', 'Off')],
    'screen_type': [('wired', 'As Installed'), ('serlcd', 'SparkFun SerLCD')],
    'serlcd_size': [('16x2', '16 x 2'), ('20x4', '20 x 4')],
    'serlcd_firmware': [('stock', "SparkFun's"), ('fast', "With the Clock's Addition")],
    'serlcd_contrast': [(None, 'Leave As It Is')] + [(n, str(n)) for n in (2, 5, 8, 10, 15, 20, 30, 40, 60, 80)],
    'balance_red': BALANCE, 'balance_green': BALANCE, 'balance_blue': BALANCE,
    'scroll_step': [(0.5, 'Slow'), (0.35, 'Normal'), (0.22, 'Fast'), (0.15, 'Faster')],
    # Calm colors only: red, yellow, cyan and magenta mean alerts.
    'calm_color': PALETTE + [('cycle', 'Color Cycle'), ('off', 'Off (Lights Only for Alerts)')],
    'color_weather': [('same', 'Same as Clock')] + PALETTE + [('cycle', 'Color Cycle'), ('off', 'Off')],
    'color_forecast': [('same', 'Same as Clock')] + PALETTE + [('cycle', 'Color Cycle'), ('off', 'Off')],
    'color_lights': [('same', 'Same as Clock')] + PALETTE + [('cycle', 'Color Cycle'), ('off', 'Off')],
    'brightness': [(100, '100%'), (75, '75%'), (50, '50%'), (25, '25%'), (10, '10%')],
    'night_level': [(0, 'Off'), (10, '10%'), (25, '25%'), (50, '50%')],
    'change_effect': [('instant', 'Instant'), ('fade', 'Fade')],
    'fade_seconds': [(0.3, 'Fast'), (0.8, 'Medium'), (2, 'Slow')],
    'effect_emergency': EFFECTS, 'effect_warning': EFFECTS, 'effect_watch': EFFECTS,
    'effect_advisory': EFFECTS,
    'flash_on': [(0.1, '0.1 s'), (0.25, '0.25 s'), (0.5, '0.5 s'), (1, '1 s')],
    'flash_off': [(0.1, '0.1 s'), (0.25, '0.25 s'), (0.5, '0.5 s'), (1, '1 s')],
    'breathe_seconds': [(1, '1 s'), (2, '2 s'), (3, '3 s'), (5, '5 s')],
    'cycle_seconds': [(10, '10 s'), (30, '30 s'), (60, '1 min'), (300, '5 min')],
    'alarm_light': [('none', 'None'), ('sunrise', 'Sunrise')],
    'color_emergency': ALERT_PALETTE, 'color_warning': ALERT_PALETTE, 'color_watch': ALERT_PALETTE,
    'color_advisory': ALERT_PALETTE, 'color_unknown': ALERT_PALETTE,
    'sunrise_minutes': [(5, '5 min'), (10, '10 min'), (15, '15 min'), (30, '30 min')],
    'night_off': [(None, 'Never')] + [('%d:00' % h, '%d:00 PM' % (h - 12)) for h in (19, 20, 21, 22, 23)]
                 + [('0:00', 'Midnight')],
    'night_on': [(None, 'Never')] + [('%d:00' % h, '%d:00 AM' % h) for h in (4, 5, 6, 7, 8, 9)],
    'show_forecast': [(True, 'Show'), (False, 'Hide')],
    'show_sun': [(True, 'Show'), (False, 'Hide')],
    'show_icons': [(True, 'Show'), (False, 'Hide')],
    'show_lights': [(True, 'Show'), (False, 'Hide')],
    'digit_style': [(k, k.capitalize()) for k in bigdigits.STYLES],
    'weather_source': [
        ('auto', 'Automatic, by your town'),
        ('nws', 'National Weather Service (US, with alerts)'),
        ('open_meteo', 'Open-Meteo (anywhere, no alerts)'),
        ('davis_wll', 'Davis WeatherLink Live'),
        ('davis_cloud', 'Davis WeatherLink.com'),
        ('feed', 'The feed named in /etc/weather-clock.json'),
    ],
    'weather_style': [('pairs', 'Two Per Screen'), ('single', 'One Per Screen'),
                      ('with_time', 'Time and Reading')],
    'temp_unit': [('f', '°F'), ('c', '°C')],
    'temp_decimals': [(0, '46°'), (1, '46.1°')],
    'wind_unit': [('mph', 'mph'), ('kmh', 'km/h'), ('knots', 'knots'), ('ms', 'm/s')],
    'rain_unit': [('in', 'in'), ('mm', 'mm')],
    'pressure_unit': [('inhg', 'inHg'), ('hpa', 'hPa')],
    'forecast_days': [(0, 'Off'), (2, '2 Days'), (5, '5 Days')],
    'rain_chance_min': [(0, 'Always'), (10, '10%'), (20, '20%'), (30, '30%'), (50, '50%')],
    'show_moon': [(True, 'Show'), (False, 'Hide')],
    'clock_board_warn': [(True, 'On'), (False, 'Off')],
    'alarm_mark': [(True, 'On'), (False, 'Off')],
    'show_alerts': [(True, 'Show'), (False, 'Hide')],
    'flash_emergency': [(True, 'Flash'), (False, 'Steady')],
    'station_warnings': [(True, 'Show'), (False, 'Hide')],
    'lights_hide_off': [(True, 'Hide'), (False, 'Show')],
    'lights_names': [(0, 'None'), (3, 'Up to 3'), (6, 'Up to 6')],
    'lights_next': [('off', 'Off'), ('always', 'Always'), ('evening', 'Evenings')],
    'lights_away': [(True, 'Show'), (False, 'Hide')],
    'lights_late': [(None, 'Off'), ('22:00', '10:00 PM'), ('23:00', '11:00 PM'), ('0:00', '12:00 AM'),
                    ('1:00', '1:00 AM'), ('2:00', '2:00 AM')],
    # Calm colors only: red, yellow, cyan and magenta mean alerts.
    'lights_late_color': [('blue', 'Blue'), ('green', 'Green'), ('white', 'White')],
    'davis_live': [(True, 'On'), (False, 'Off')],
    'alarm_cold': [(None, 'Off'), (40, '40°F (4°C)'), (35, '35°F (2°C)'), (32, '32°F (0°C)'),
                   (28, '28°F (-2°C)'), (20, '20°F (-7°C)'), (10, '10°F (-12°C)')],
    'alarm_heat': [(None, 'Off'), (90, '90°F (32°C)'), (95, '95°F (35°C)'), (100, '100°F (38°C)'),
                   (105, '105°F (41°C)'), (110, '110°F (43°C)')],
    'alarm_wind': [(None, 'Off'), (20, '20 mph'), (25, '25 mph'), (30, '30 mph'), (40, '40 mph'),
                   (50, '50 mph')],
    'alarm_rain': [(True, 'On'), (False, 'Off')],
    'sound_out': [('off', 'No Speaker'), ('usb', 'Sound Card: USB or I2S Amp'), ('pin', 'Pin: Piezo or Small Speaker'),
                  ('pwm', 'Pin PA5: Hardware Tone'), ('active', 'Pin: Active Buzzer')],
    'sound_pin': [(p, '%s · Header Pin %d' % (p, sound.HEADER_PIN[p])) for p in sound.FREE_PINS],
    'alarm_out': [('same', 'Same as Weather Alerts'), ('usb', 'Sound Card: USB or I2S Amp'),
                  ('pin', 'Pin: Piezo or Small Speaker'), ('pwm', 'Pin PA5: Hardware Tone'),
                  ('active', 'Pin: Active Buzzer'), ('off', 'No Sound (Wake Light Only)')],
    'alarm_pin': [(p, '%s · Header Pin %d' % (p, sound.HEADER_PIN[p])) for p in sound.FREE_PINS],
    'button_board': [('next', 'Next Screen'), ('light', 'Backlight Off/On'), ('alarm', 'Alarm On/Off'), ('timer', 'Timer Start/Stop'), ('speak', 'Say the Time'), ('nothing', 'Nothing')],
    'amp_pin': [('off', 'None')] + [(p, '%s · Header Pin %d' % (p, sound.HEADER_PIN[p])) for p in sound.FREE_PINS],
    'button_pin': [('off', 'None')] + [(p, '%s · Header Pin %d' % (p, sound.HEADER_PIN[p])) for p in sound.FREE_PINS],
    'button_press': [('next', 'Next Screen'), ('light', 'Backlight Off/On'), ('alarm', 'Alarm On/Off'), ('timer', 'Timer Start/Stop'), ('speak', 'Say the Time'), ('nothing', 'Nothing')],
    'button_hold': [('next', 'Next Screen'), ('light', 'Backlight Off/On'), ('alarm', 'Alarm On/Off'), ('timer', 'Timer Start/Stop'), ('speak', 'Say the Time'), ('nothing', 'Nothing')],
    'button_ringing': [('snooze', 'Snooze'), ('stop', 'Stop Alarm')],
    'snooze_minutes': [(5, '5 Minutes'), (9, '9 Minutes'), (10, '10 Minutes'), (15, '15 Minutes')],
    'snooze_limit': [(0, 'Unlimited'), (1, '1 Snooze'), (2, '2 Snoozes'), (3, '3 Snoozes'), (5, '5 Snoozes')],
    'alarm_ring_light': [('normal', 'Normal'), ('full', 'Full Brightness'), ('flash', 'Flash'), ('pulse', 'Pulse'),
                         ('cycle', 'Color Cycle')],
    'alarm_ring_color': ALARM_COLORS,
    'alarm_snooze_light': [('normal', 'Normal'), ('dim', 'Dim'), ('off', 'Off'), ('pulse', 'Slow Pulse')],
    'alarm_snooze_color': ALARM_COLORS,
    'alarm_stop_color': [('normal', 'Normal')] + ALARM_COLORS,
    'shutdown_color': [('normal', 'Normal')] + ALARM_COLORS,
    'show_snoozed': SHOW_SECONDS, 'show_alarm_on': SHOW_SECONDS, 'show_alarm_off': SHOW_SECONDS,
    'show_stopped': SHOW_SECONDS,
    'network_signal': [('bars', 'Bars'), ('percent', 'Percent'), ('rssi', 'RSSI')],
    'sound_volume': [(v, '%d%%' % v) for v in range(5, 101, 5)],
    'alert_sound_for': [('off', 'Off'), ('warning', 'Warnings'), ('watch', 'Watches'), ('advisory', 'All')],
    'sound_quiet_night': [(True, 'On'), (False, 'Off')],
    'alarm_on': [(True, 'On'), (False, 'Off')],
    'alarm_days': [('every', 'Every Day'), ('weekdays', 'Weekdays'), ('weekends', 'Weekends')],
    'timer_minutes': [(m, '%d Minute%s' % (m, '' if m == 1 else 's')) for m in (1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120)],
    'alarm2_on': [(True, 'On'), (False, 'Off')], 'alarm3_on': [(True, 'On'), (False, 'Off')],
    'alarm2_days': [('every', 'Every Day'), ('weekdays', 'Weekdays'), ('weekends', 'Weekends')],
    'alarm3_days': [('every', 'Every Day'), ('weekdays', 'Weekdays'), ('weekends', 'Weekends')],
    'alarm_gap': [(0, 'Immediately'), (0.25, '0.25 Seconds'), (0.5, '0.5 Seconds'), (0.75, '0.75 Seconds'),
                  (1, '1 Second'), (1.5, '1.5 Seconds'), (2, '2 Seconds'), (3, '3 Seconds'), (5, '5 Seconds')],
    'alarm_minutes': [(1, '1 minute'), (3, '3 minutes'), (5, '5 minutes'), (10, '10 minutes')],
    'alarm_pressure': [(True, 'On'), (False, 'Off')],
    'chime': [('off', 'Off'), ('sound', 'One Sound'), ('count', 'Count the Hours'), ('say', 'Say the Hour')],
    'chime_hours': list(ring.CHIME_HOURS),
    'alert_speak': [(True, 'On'), (False, 'Off')],
    'speech_voice': list(speech.VOICES),
    'speech_speed': list(speech.SPEEDS),
    'speech_engine': list(speech.ENGINES),
    'show_trends': [(True, 'Show'), (False, 'Hide')],
    'ntfy_alerts': [('off', 'Off'), ('warning', 'Warnings'), ('watch', 'Watches'), ('advisory', 'All')],
    'ntfy_restarts': [(True, 'On'), (False, 'Off')],
    'ntfy_wifi': [(True, 'On'), (False, 'Off')],
    'mqtt_on': [(True, 'On'), (False, 'Off')],
    'updates': [
        ('ask', 'Show new versions here; I press Update'),
        ('auto', 'Install new versions by themselves'),
        ('off', 'Never check'),
    ],
}

LABELS = {
    'layout': 'Layout',
    'time_format': 'Time Format',
    'date_format': 'Date Format',
    'time_seconds': 'Time Screen',
    'weather_seconds': 'Each Weather Screen',
    'long_text': 'Long Text',
    'alert_hold': 'Each Alert Screen',
    'help_text': 'Help Text',
    'screen_type': 'Screen', 'serlcd_size': 'Size', 'serlcd_firmware': 'Firmware', 'serlcd_contrast': 'Contrast',
    'balance_red': 'Red', 'balance_green': 'Green', 'balance_blue': 'Blue',
    'scroll_step': 'Speed',
    'calm_color': 'Clock',
    'color_weather': 'Weather',
    'color_forecast': 'Forecast, Sun and Moon',
    'color_lights': 'Lights',
    'brightness': 'Brightness',
    'night_level': 'At Night',
    'change_effect': 'Color Changes',
    'fade_seconds': 'Fade Speed',
    'effect_emergency': 'Emergency',
    'effect_warning': 'Warning',
    'effect_watch': 'Watch',
    'effect_advisory': 'Advisory',
    'flash_on': 'Flash On For',
    'flash_off': 'Flash Off For',
    'breathe_seconds': 'One Breath Every',
    'cycle_seconds': 'Full Color Cycle',
    'alarm_light': 'Wake Light',
    'color_emergency': 'Emergency', 'color_warning': 'Warning', 'color_watch': 'Watch',
    'color_advisory': 'Advisory', 'color_unknown': 'Cannot Check for Alerts',
    'sunrise_minutes': 'Sunrise Starts',
    'night_off': 'Night Starts',
    'night_on': 'Night Ends',
    'show_forecast': 'Forecast',
    'show_sun': 'Sunrise and Sunset',
    'show_icons': 'Weather Pictures',
    'show_lights': 'Show Lights',
    'digit_style': 'Big Digit Style',
    'weather_source': 'Source',
    'updates': 'Updates',
    'weather_style': 'How Readings Show',
    'temp_unit': 'Temperature Unit',
    'temp_decimals': 'Decimals',
    'wind_unit': 'Wind Unit',
    'rain_unit': 'Rain Unit',
    'pressure_unit': 'Pressure Unit',
    'forecast_days': 'Forecast',
    'rain_chance_min': 'Rain Chance',
    'show_moon': 'Moon Phase',
    'show_alerts': 'Weather Alerts',
    'station_warnings': 'Station Warnings',
    'lights_hide_off': 'Hide When All Off',
    'lights_names': 'Names to Show',
    'lights_next': 'Next Event',
    'lights_away': 'Away Mode',
    'lights_late': 'Warn After',
    'lights_late_color': 'Backlight',
    'davis_live': 'Live Wind and Rain',
    'alarm_cold': 'Cold',
    'alarm_heat': 'Heat',
    'alarm_wind': 'High Wind',
    'alarm_rain': 'Rain Started',
    'alarm_pressure': 'Pressure Falling Fast',
    'sound_out': 'Plays Through',
    'alarm_out': 'Alarm Plays Through',
    'alarm_gap': 'Pause Between Repeats',
    'alarm_pin': 'Alarm Pin',
    'button_board': 'Board Button',
    'button_pin': 'Extra Button',
    'amp_pin': 'Amp Switch Pin',
    'button_press': 'Extra Button Press',
    'button_hold': 'Extra Button Hold',
    'button_ringing': 'A Press While Ringing',
    'snooze_minutes': 'Snooze Length',
    'snooze_limit': 'Snooze Limit',
    'alarm_ring_light': 'While Ringing',
    'alarm_ring_color': 'Ringing Color',
    'alarm_snooze_light': 'While Snoozed',
    'alarm_snooze_color': 'Snoozed Color',
    'alarm_stop_color': 'Stopped Color',
    'shutdown_color': 'Shut Down Color',
    'show_snoozed': 'Show Snoozed For',
    'show_alarm_on': 'Show Alarm On For',
    'show_alarm_off': 'Show Alarm Off For',
    'show_stopped': 'Show Alarm Stopped For',
    'network_signal': 'Wi-Fi Signal As',
    'clock_board_warn': 'Clock Board Warnings',
    'alarm_mark': 'Bell When an Alarm Is Set',
    'sound_pin': 'Pin',
    'sound_volume': 'Volume',
    'alert_sound_for': 'Sound For',
    'alert_sound': 'Alert Sound',
    'sound_quiet_night': 'Quiet at Night',
    'alarm_on': 'Alarm',
    'timer_minutes': 'Button Starts',
    'alarm2_on': 'Alarm 2', 'alarm3_on': 'Alarm 3', 'alarm2_time': 'Time', 'alarm3_time': 'Time',
    'alarm2_days': 'Days', 'alarm3_days': 'Days', 'alarm2_sound': 'Sound', 'alarm3_sound': 'Sound',
    'alarm_time': 'Time',
    'alarm_days': 'Days',
    'alarm_sound': 'Alarm Sound',
    'alarm_minutes': 'Rings For',
    'chime': 'Hourly Chime', 'chime_sound': 'Chime Sound', 'chime_hours': 'Chime Hours',
    'alert_speak': 'Say the Alert', 'speech_voice': 'Built-In Voice', 'speech_speed': 'Speed',
    'speech_engine': 'Voice',
    'show_trends': 'Trend Arrows',
    'ntfy_alerts': 'Weather Alerts', 'ntfy_restarts': 'Unexpected Restarts', 'ntfy_wifi': 'Wi-Fi Resets',
    'ntfy_topic': 'Topic', 'ntfy_server': 'Server',
    'mqtt_on': 'Home Assistant', 'mqtt_host': 'MQTT Broker', 'mqtt_port': 'Port', 'mqtt_user': 'User Name',
    'mqtt_password': 'Password',
}

TEXT = {
    'davis_host': re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,62}'),
    'davis_key': re.compile(r'[A-Za-z0-9_-]{8,128}'),
    'davis_secret': re.compile(r'[A-Za-z0-9_-]{8,128}'),
    'davis_station': re.compile(r'[A-Za-z0-9-]{1,64}'),
    'alarm_time': re.compile(r'([01]?[0-9]|2[0-3]):[0-5][0-9]'),
    'alarm2_time': re.compile(r'([01]?[0-9]|2[0-3]):[0-5][0-9]'),
    'alarm3_time': re.compile(r'([01]?[0-9]|2[0-3]):[0-5][0-9]'),
    'ntfy_topic': re.compile(r'[A-Za-z0-9_-]{6,64}'),
    'ntfy_server': re.compile(r'https?://[A-Za-z0-9.-]{1,253}(:\d{1,5})?/?'),
    'mqtt_host': re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,62}'),
    'mqtt_port': re.compile(r'[1-9][0-9]{0,4}'),
    'mqtt_user': re.compile(r'[A-Za-z0-9_.@-]{1,64}'),
    'mqtt_password': re.compile(r'[\x21-\x7e]{1,128}'),
}
SOUND_KEYS = ('alert_sound', 'alarm_sound', 'alarm2_sound', 'alarm3_sound', 'chime_sound')
SECRET = ('davis_secret', 'mqtt_password')
NOT_BACKED_UP = ('davis_key', 'davis_secret', 'mqtt_password')    # the WeatherLink.com keys stay on the clock

DEFAULTS = {'weather_source': 'auto', 'updates': 'ask', 'location': None}


def clean_place(p):
    """A town as the settings keep it, or None if anything about it is off."""
    if not isinstance(p, dict):
        return None
    try:
        lat, lon = float(p['latitude']), float(p['longitude'])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    cc = str(p.get('country_code') or '').upper()
    if not (len(cc) == 2 and cc.isalpha() and cc.isascii()):
        return None
    tz = str(p.get('timezone') or '')
    try:
        if not tz or len(tz) > 64:
            raise ValueError
        ZoneInfo(tz)
    except Exception:
        return None
    name = ' '.join(str(p.get('name') or '').split())[:60]
    label = ' '.join(str(p.get('label') or name).split())[:100]
    if not name:
        return None
    return {'name': name, 'label': label, 'latitude': round(lat, 4),
            'longitude': round(lon, 4), 'country_code': cc, 'timezone': tz}


def state_path():
    d = os.environ.get('STATE_DIRECTORY') or '/var/lib/weather-clock'
    return os.path.join(d.split(':')[0], 'settings.json')


def clean(changes):
    """Only listed keys, each matched against its list by its text form, so a
    posted "8" finds 8 and "" finds None. Anything else is dropped."""
    out = {}
    for key, value in changes.items():
        if key == 'readings':
            names = value if isinstance(value, list) else str(value or '').split(',')
            kept = []
            for n in names:
                n = str(n).strip()
                if n in readings.READINGS and n not in kept:
                    kept.append(n)
            out['readings'] = kept
            continue
        if key == 'color_mix':
            kept = light.clean_mix(value)
            if kept is not None:
                out['color_mix'] = kept
            continue
        if key == 'words':
            if isinstance(value, str):
                try:
                    value = json.loads(value or '{}')
                except ValueError:
                    continue
            from . import words
            out['words'] = words.clean(value)
            continue
        if key == 'pictures':
            if isinstance(value, str):
                try:
                    value = json.loads(value or '{}')
                except ValueError:
                    continue
            from . import pictures
            out['pictures'] = pictures.clean(value)
            continue
        if key == 'alarms_paused':
            out['alarms_paused'] = [n for n in (value if isinstance(value, list) else []) if n in (1, 2, 3)]
            continue
        if key == 'reminders':
            from . import reminders
            kept = reminders.clean(value)
            if kept is not None:
                out['reminders'] = kept
            continue
        if key == 'speaker_tuning':
            from . import tuning
            out['speaker_tuning'] = tuning.clean(value)
            continue
        if key == 'words_language':
            out['words_language'] = ''.join(ch for ch in str(value or '') if ch >= ' ')[:40]
            continue
        if key == 'custom_sounds':
            kept = sound.clean_custom(value)
            if kept is not None:
                out['custom_sounds'] = kept
            continue
        if key in SOUND_KEYS:
            v = str(value or '')
            if v in sound.BUILTIN_IDS or re.fullmatch(r'custom:\d{1,2}', v) or (v == 'same' and key in ('alarm2_sound', 'alarm3_sound')):
                out[key] = v
            continue
        if key in TEXT:
            v = str(value or '').strip()
            if v == '':
                out[key] = None                 # cleared
            elif TEXT[key].fullmatch(v):
                out[key] = v
            continue
        if key == 'location':
            place = clean_place(value)
            if place:
                out['location'] = place
            continue
        for v, _ in CHOICES.get(key, []):
            if ('' if v is None else str(v)) == str(value):
                out[key] = v
                break
    return out


class Settings:
    def __init__(self, base=None, path=None):
        self._base = dict(base or {})
        self._path = path
        self._saved = {}
        self._lock = threading.Lock()
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    self._saved = clean(json.load(f))
            except (OSError, ValueError):
                self._saved = {}          # a broken file is ignored, never fatal

    def current(self):
        with self._lock:
            merged = dict(screens.DEFAULTS)
            merged.update(DEFAULTS)
            merged.update(self._base)
            merged.update(self._saved)      # the page wins, key by key
            return merged

    def saved(self):
        """What the page has changed, as kept on the card."""
        with self._lock:
            return json.loads(json.dumps(self._saved))

    def update(self, changes):
        """Keep the listed ones, save atomically, answer what was kept."""
        kept = clean(changes)
        with self._lock:
            self._saved.update(kept)
            if self._path:
                tmp = self._path + '.tmp'
                # Readable by the clock alone: it may hold a WeatherLink secret.
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, 'w') as f:
                    json.dump(self._saved, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())     # on the card before the rename, or a power cut can empty it
                os.replace(tmp, self._path)
        return kept
