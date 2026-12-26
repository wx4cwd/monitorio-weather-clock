"""The box's own settings page: the screen as it is right now, drawn dot for
dot, and the settings in tabs (Screen, Look, Weather, Lights, Network,
System). A pick takes effect the moment it is made; without JavaScript each
tab has a Save button.

It is on the home network only, with no password, so it offers only picks
from settings.CHOICES, a town found by the search (settings.clean_place), the
checked text settings (settings.TEXT: a Davis address, a WeatherLink.com key
and station), the updater's two words, and a restart of the clock program.
It reads nothing else from a request.

Two typed secrets pass through it and are never shown back: a Wi-Fi password
(wifi.Client hands it to the root side in RAM) and the WeatherLink.com API
secret (kept in settings.json, readable by the clock alone). The page says
only that one is saved.

The page is one document: every tab is drawn, and the script shows one at a
time by the address's #tab, so Back works and a link can open a tab. With no
script, the tabs are shown one under another.

Explanations sit behind a (?) beside the control, never as lines on the page.
"""

import html
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, bigdigits, discover, health as healthmod, lcd, notify as notifymod, pictures, readings, reminders as remmod, rtc, screens, sound, sources, speech, tuning, words, wifi as wifimod
from . import light as light_mod
from . import settings as settings_mod
from .update import newer
from .font_a00 import FONT
from .settings import CHOICES, LABELS, TEXT

TABS = [
    ('screen', 'Screen', 'What the screen shows, and for how long.', 'Layout, time and date'),
    ('look', 'Look', 'The backlight and the characters.', 'Backlight and characters'),
    ('weather', 'Weather', 'Where the readings come from and how they show.', 'Source, readings and units'),
    ('lights', 'Lights', 'What the Home Lights screen shows.', 'Home Lights screen'),
    ('sound', 'Sound', 'Weather alert sounds, the alarm clock, and sounds of your own.', 'Alerts and alarm clock'),
    ('network', 'Network', 'Wi-Fi and the network cable.', 'Wi-Fi and cable'),
    ('words', 'Language', 'Every word the screen shows, in your own words.', 'Screen wording'),
    ('system', 'System', 'This clock, its version and updates.', 'Updates and restart'),
]

# Icons, drawn in the page (no files to fetch): Lucide-style strokes.
ICONS = {
    'tune': '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4"/>',
    'words': '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/>'
             '<path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>',
    'screen': '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 10h4M6 14h8M14 10h4"/>',
    'look': '<circle cx="13.5" cy="6.5" r="1"/><circle cx="17.5" cy="10.5" r="1"/><circle cx="8.5" cy="7.5" r="1"/>'
            '<circle cx="6.5" cy="12.5" r="1"/><path d="M12 2a10 10 0 0 0 0 20c.9 0 1.7-.8 1.7-1.7 0-.4-.2-.8-.4'
            '-1.1-.3-.3-.4-.7-.4-1.1 0-.9.8-1.7 1.7-1.7h2A5.6 5.6 0 0 0 22 11c0-5-4.5-9-10-9Z"/>',
    'weather': '<path d="M12 2v2M4.9 4.9l1.4 1.4M2 12h2M20 12h2M17.7 6.3l1.4-1.4"/><path d="M16 12a4 4 0 1 0-7.5 2"/>'
               '<path d="M17.5 19H9a4 4 0 1 1 .9-7.9 5 5 0 0 1 9.6 1.4A3.3 3.3 0 0 1 17.5 19Z"/>',
    'lights': '<path d="M9 18h6M10 22h4"/><path d="M15 14c.2-1 .7-1.7 1.5-2.5A6 6 0 1 0 6 8c0 1 .2 2.2 1.5 3.5'
              '.7.7 1.3 1.5 1.5 2.5"/>',
    'network': '<path d="M5 13a10 10 0 0 1 14 0M8.5 16.4a5 5 0 0 1 7 0M2 8.8a15 15 0 0 1 20 0"/><path d="M12 20h.01"/>',
    'system': '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/>'
              '<path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
    'temp': '<path d="M14 4v10.5a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0Z"/>',
    'wind': '<path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2M9.6 4.6A2 2 0 1 1 11 8H2M12.6 19.4A2 2 0 1 0 14 16H2"/>',
    'drop': '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5S5 13 5 15a7 7 0 0 0 7 7Z"/>',
    'rain': '<path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2M16 14v6M8 14v6M12 16v6"/>',
    'gauge': '<path d="m12 14 4-4"/><path d="M3.3 19a10 10 0 1 1 17.4 0"/>',
    'hilo': '<path d="m3 16 4 4 4-4M7 20V4M21 8l-4-4-4 4M17 4v16"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2'
           'M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4"/>',
    'uv': '<path d="M12 2v8M4.9 10.9l1.4 1.4M2 18h2M20 18h2M19.1 10.9l-1.4 1.4M22 22H2M16 18a4 4 0 0 0-8 0"/>',
    'home': '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1Z"/>',
    'grip': '<circle cx="9" cy="6" r=".8"/><circle cx="15" cy="6" r=".8"/><circle cx="9" cy="12" r=".8"/>'
            '<circle cx="15" cy="12" r=".8"/><circle cx="9" cy="18" r=".8"/><circle cx="15" cy="18" r=".8"/>',
    'alert': '<path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z"/><path d="M12 9v4M12 17h.01"/>',
    'calendar': '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    'ruler': '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.4 2.4 0 0 1 0-3.4l2.6'
             '-2.6a2.4 2.4 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2M11.5 9.5l2-2M8.5 6.5l2-2M17.5 15.5l2-2"/>',
    'radio': '<path d="M4.9 19.1a10 10 0 0 1 0-14.2M7.8 16.2a6 6 0 0 1 0-8.4M16.2 7.8a6 6 0 0 1 0 8.4M19.1 4.9a10 10 0 0 1'
             ' 0 14.2"/><circle cx="12" cy="12" r="2"/>',
    'moon': '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    'clock': '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    'away': '<path d="M14 21v-8a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8"/><path d="M8 11V6a2 2 0 0 1 2-2h4l4 4v13"/>'
            '<path d="M21 21H1"/>',
    'eye': '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
    'list': '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    'search': '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    'check': '<path d="M20 6 9 17l-5-5"/>',
    'link': '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0'
            ' 0 0 7 7l1.7-1.7"/>',
    'pin': '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
    'key': '<circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6M15.5 7.5l3 3L22 7l-3-3"/>',
    'download': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
    'restart': '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    'tag': '<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6'
           '-6.6a2.4 2.4 0 0 0 0-3.4Z"/><circle cx="7.5" cy="7.5" r=".8"/>',
    'battery': '<rect x="2" y="7" width="16" height="10" rx="2"/><path d="M22 11v2"/>',
    'sound': '<path d="M11 4.7a.7.7 0 0 0-1.2-.5L6.4 7.6A1.4 1.4 0 0 1 5.4 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.4a1.4 1.4 0 0 1'
             ' 1 .4l3.4 3.4a.7.7 0 0 0 1.2-.5Z"/><path d="M16 9a5 5 0 0 1 0 6M19.4 18.4a9 9 0 0 0 0-12.8"/>',
    'play': '<path d="M6 3.5v17l14-8.5Z"/>',
    'stop': '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    'plus': '<path d="M12 5v14M5 12h14"/>',
    'trash': '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/>',
    'alarm': '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M5 3 2 6M22 6l-3-3"/>',
    'note': '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    'cable': '<path d="M17 21v-2a1 1 0 0 1-1-1v-1a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1a1 1 0 0 1-1 1"/><path d="M19 15V6.5a3.5'
             ' 3.5 0 0 0-7 0v11a3.5 3.5 0 0 1-7 0V9"/><path d="M3 9h4"/>',
}


def icon(name, cls='i'):
    return '<svg class="%s" viewBox="0 0 24 24" aria-hidden="true">%s</svg>' % (cls, ICONS.get(name, ''))


# Each setting as a row: its icon, a line under its name, and a (?) when it
# needs more than its name. LABELS (settings.py) is the name.
ROW = {
    'layout': ('screen', '', ''),
    'time_format': ('clock', '', ''),
    'date_format': ('calendar', '', ''),
    'time_seconds': ('clock', '', ''),
    'weather_seconds': ('clock', '', ''),
    'alert_hold': ('alert', 'Watches and advisories', 'An alert is never cut off partway: one that takes longer '
                   'than the time picked stays until it has finished. Warnings and emergencies stay under the time '
                   'the whole time they are in force.'),
    'long_text': ('screen', 'Alerts and anything too long for a line', 'Scroll slides the text across. Page by Page shows a line\'s worth at a time, then the next part.'),
    'scroll_step': ('clock', 'How fast long text goes by', ''),
    'calm_color': ('look', 'And anything set to Same as Clock',
                   'Pick colors your alerts do not use, so a glance tells them apart. Color Cycle passes '
                   'through every color.'),
    'color_emergency': ('alert', 'Tornado and flash flood emergencies', ''),
    'color_warning': ('alert', '', ''),
    'color_watch': ('alert', '', ''),
    'color_advisory': ('alert', 'Including your own alerts', ''),
    'color_unknown': ('alert', 'No answer from the weather service',
                      'Shown when the clock could not ask whether there are alerts, so a dark or calm screen '
                      'never stands for an answer nobody got.'),
    'color_weather': ('look', 'Readings and alert screens', ''),
    'color_forecast': ('look', '', ''),
    'color_lights': ('look', '', ''),
    'help_text': ('eye', 'The (?) explanations on this page', ''),
    'balance_red': ('look', 'All colors',
                    'Turns one LED down for every color at once, on top of each color\'s own mix: for a '
                    'backlight with one LED brighter than the others.'),
    'balance_green': ('look', 'All colors', ''),
    'balance_blue': ('look', 'All colors', ''),
    'brightness': ('sun', '', 'Watches, warnings and emergencies always show at full brightness.'),
    'night_level': ('moon', 'Between the night hours', 'Off turns the light off; a percentage dims it instead.'),
    'change_effect': ('look', 'From one color or brightness to the next', ''),
    'fade_seconds': ('clock', '', ''),
    'effect_emergency': ('alert', 'Tornado and flash flood emergencies', ''),
    'effect_warning': ('alert', '', ''),
    'effect_watch': ('alert', '', ''),
    'effect_advisory': ('alert', 'Including your own alerts', ''),
    'flash_on': ('clock', 'For anything set to Flash', ''),
    'flash_off': ('clock', '', ''),
    'breathe_seconds': ('clock', 'For anything set to Breathe', ''),
    'cycle_seconds': ('clock', 'For anything set to Color Cycle', ''),
    'alarm_light': ('look', 'How the backlight wakes you',
                    'Sunrise starts dark red before the alarm and brightens to warm white by the alarm time, '
                    'even during the night hours.'),
    'sunrise_minutes': ('clock', 'Before the alarm', ''),
    'night_off': ('moon', '', 'A watch, warning or emergency still lights the screen.'),
    'night_on': ('sun', '', ''),
    'show_icons': ('sun', 'Sun, cloud and rain symbols', ''),
    'digit_style': ('screen', '', ''),
    'weather_style': ('screen', '', ''),
    'temp_decimals': ('ruler', '', 'Davis stations report tenths of a degree. Other sources show whole degrees.'),
    'station_warnings': ('alert', 'Old readings and low station battery', ''),
    'forecast_days': ('calendar', 'High, low and rain chance', ''),
    'rain_chance_min': ('rain', '', 'The forecast\'s rain line shows from this chance up.'),
    'show_sun': ('sun', '', ''),
    'show_moon': ('moon', 'Worked out on the clock', ''),
    'show_alerts': ('alert', 'Warnings red, watches yellow, advisories cyan',
                    'With alerts off the backlight stays your calm color, even for a tornado warning.'),
    'show_lights': ('lights', 'How many are on, and the next event', ''),
    'lights_hide_off': ('eye', '', ''),
    'lights_names': ('list', '', ''),
    'lights_next': ('clock', '', 'Evenings is 4 PM to midnight.'),
    'lights_away': ('away', 'Show "Away mode" when the house is set to away', ''),
    'lights_late': ('alert', '"15 lights still on", until 5 AM',
                    'Shown, and the backlight turns the color below, while any light is on after this time.'),
    'lights_late_color': ('look', '', ''),
    'updates': ('download', '', ''),
    'sound_out': ('sound', '', 'A sound card plays the real recordings: a USB adapter, or a MAX98357A I2S amp '
                              'on the header (it needs its boot add-on, and never plays above 75%). A pin plays tones: a passive piezo or a small amp '
                              'and speaker on a free pin, or an active buzzer, which beeps at its own pitch. '
                              'PA5 makes the cleanest tones, but needs the PWM add-on and the serial console '
                              'off (see the README).'),
    'sound_pin': ('cable', 'Where the buzzer or amp is wired', ''),
    'amp_pin': ('cable', "Where the amp's SD pin is wired", 'With the MAX98357A amp\'s SD pin wired to this header '
                'pin, the clock switches the amp off between sounds: no static after a sound, no pops, and almost '
                'no power drawn while it is quiet. None leaves the amp on all the time.'),
    'alarm_out': ('alarm', '', 'The alarm can ring on a speaker of its own, such as a piezo by the bed, while '
                              'weather alerts play on the louder speaker. Same as Weather Alerts uses the '
                              'Speaker card above.'),
    'alarm_pin': ('cable', 'Where the alarm\'s buzzer is wired', ''),
    'alarm_gap': ('clock', 'Before the sound plays again', 'How long the alarm is quiet between one play of its '
                  'sound and the next. Immediately plays it back to back.'),
    'button_board': ('grip', 'The button beside the power jack',
                     'A short press does this. Hold it for five seconds to shut the clock down safely.'),
    'button_pin': ('cable', 'Wired between this pin and ground',
                   'Any push button works, between the pin and any ground pin (14, 30 or 34 are free).'),
    'button_press': ('grip', '', ''),
    'button_hold': ('grip', 'Held 2 seconds, then let go', 'The screen says what letting go will do. Held 10 '
                    'seconds, the clock shuts down, counting down from 5; let go before then to cancel.'),
    'button_ringing': ('alarm', 'Holding the button always stops it', 'While snoozed, a press shows when it '
                       'rings again and holding the button stops it.'),
    'snooze_minutes': ('clock', '', ''),
    'snooze_limit': ('alarm', 'Then a press stops it', ''),
    'alarm_ring_light': ('look', '', 'A weather warning or emergency still shows in its own color.'),
    'alarm_ring_color': ('look', 'For Full Brightness, Flash and Pulse', ''),
    'alarm_snooze_light': ('moon', '', ''),
    'alarm_snooze_color': ('look', 'For Dim and Slow Pulse', ''),
    'alarm_stop_color': ('check', 'Alarm Stopped', 'Good Morning, with today\'s high and low, follows in the '
                         'normal backlight.'),
    'shutdown_color': ('look', 'Shut Down and Safe to Unplug', ''),
    'show_snoozed': ('clock', '', ''),
    'show_alarm_on': ('clock', '', ''),
    'show_alarm_off': ('clock', '', ''),
    'show_stopped': ('clock', '', ''),
    'alarm_mark': ('alarm', 'In the top line\'s right corner', 'Shows where the corner is free: beside a centered '
                   'time, not on the classic face\'s full line or the big digits.'),
    'clock_board_warn': ('clock', 'When the battery clock board is missing or its battery is dead',
                         'Adds a screen to the rotation: Clock Board Not Found, or Clock Battery Dead. Turn it '
                         'off if you took the board out on purpose.'),
    'network_signal': ('network', 'On the Network screen', 'Press the button past the last screen to see '
                       'the Network screen: the clock\'s name, its address and how it is connected. It also '
                       'shows by itself for 10 seconds when the clock starts or its address changes.'),
    'sound_volume': ('sound', '', 'A MAX98357A amp on the header never plays above 75%, whatever this '
                                             'says: full volume through it can knock the board\'s power over.'),
    'alert_sound_for': ('alert', '', 'Each alert sounds once, when it starts. An emergency sounds three times.'),
    'sound_quiet_night': ('moon', 'Only warnings during the night hours', ''),
    'alarm_on': ('alarm', '', ''),
    'timer_minutes': ('grip', 'With the extra button set to Timer', ''),
    'alarm2_on': ('alarm', '', ''), 'alarm3_on': ('alarm', '', ''),
    'alarm2_days': ('calendar', '', ''), 'alarm3_days': ('calendar', '', ''),
    'alarm_days': ('calendar', '', ''),
    'alarm_minutes': ('clock', 'Or until you press Stop Ringing', ''),
    'davis_live': ('wind', 'Every 2.5 seconds instead of 15', ''),
    'alarm_cold': ('temp', 'At or below', ''),
    'alarm_heat': ('sun', 'Feels like at or above', ''),
    'alarm_wind': ('wind', 'Gusts at or above', ''),
    'alarm_rain': ('rain', 'After an hour dry', ''),
    'alarm_pressure': ('gauge', 'Down 0.06 inHg in three hours', 'A fast fall often comes before a storm.'),
    'chime': ('clock', 'On the hour', 'One Sound plays the chime sound once. Count the Hours plays it once for each '
              'hour, like a grandfather clock: three times at 3 o\'clock. Say the Hour says it out loud. It never '
              'chimes over an alarm, a snooze or the timer.'),
    'chime_hours': ('moon', 'Quiet outside these hours', ''),
    'alert_speak': ('sound', 'Read out after the alert sound', 'A new alert is said out loud after its sound: '
                    '"Tornado Warning, until 5 45 PM." Needs the speaker amp or a USB sound card.'),
    'speech_voice': ('sound', '', ''),
    'speech_speed': ('clock', '', ''),
    'show_trends': ('hilo', 'Temperature and pressure', 'An up or down arrow beside the temperature when it has '
                    'moved 1.5°F or more in the last hour, and beside the pressure when it is rising or falling '
                    '(a sideways arrow when steady), in place of the word.'),
    'ntfy_alerts': ('alert', 'New alerts, sent once each', ''),
    'ntfy_restarts': ('restart', 'Lost power or stopped by itself', ''),
    'ntfy_wifi': ('network', 'When the Wi-Fi adapter is reset', ''),
}

SWITCH = {'alert_speak', 'show_trends', 'ntfy_restarts', 'ntfy_wifi', 'alarm2_on', 'alarm3_on', 'alarm_mark', 'clock_board_warn', 'sound_quiet_night', 'alarm_on', 'davis_live', 'alarm_rain', 'alarm_pressure', 'show_icons', 'station_warnings', 'show_sun', 'show_moon', 'show_alerts', 'flash_emergency',
          'show_lights', 'lights_hide_off', 'lights_away'}
SEGMENT = {'help_text', 'brightness', 'night_level', 'change_effect', 'fade_seconds', 'effect_emergency', 'effect_warning',
           'effect_watch', 'effect_advisory', 'flash_on', 'flash_off', 'breathe_seconds', 'cycle_seconds',
           'alarm_light', 'sunrise_minutes', 'long_text', 'scroll_step', 'alert_sound_for', 'alarm_days', 'temp_unit', 'temp_decimals', 'rain_unit', 'pressure_unit', 'forecast_days',
           'lights_next', 'network_signal', 'alarm2_days', 'alarm3_days', 'speech_speed', 'ntfy_alerts'}
SWATCH = {'lights_late_color': {'blue': '#4f7fe6', 'green': '#46c46c', 'white': '#e4ecef'}}

# Which settings go where: (tab, card heading, card icon, keys)
CARDS = [
    ('screen', 'What It Shows', 'screen', ['layout', 'time_format', 'date_format', 'clock_board_warn']),
    ('screen', 'Timing', 'clock', ['time_seconds', 'weather_seconds', 'alert_hold', 'long_text', 'scroll_step']),
    ('screen', 'Network Screen', 'network', ['network_signal']),
    ('look', 'Colors', 'look', ['calm_color', 'color_weather', 'color_forecast', 'color_lights']),
    ('look', 'Color Tuner', 'look', ['balance_red', 'balance_green', 'balance_blue']),
    ('look', 'Alert Colors', 'alert', ['color_emergency', 'color_warning', 'color_watch', 'color_advisory',
                                       'color_unknown']),
    ('look', 'Brightness', 'sun', ['brightness', 'night_off', 'night_on', 'night_level']),
    ('look', 'Light Effects', 'eye', ['change_effect', 'fade_seconds', 'flash_on', 'flash_off',
                                      'breathe_seconds', 'cycle_seconds']),
    ('look', 'Characters', 'tag', ['show_icons', 'digit_style']),
    ('weather', 'Forecast and Sun', 'calendar', ['forecast_days', 'rain_chance_min', 'show_sun', 'show_moon']),
    ('weather', 'Alerts', 'alert', ['show_alerts', 'effect_emergency', 'effect_warning', 'effect_watch',
                                    'effect_advisory']),
    ('weather', 'Your Alerts', 'alert', ['alarm_cold', 'alarm_heat', 'alarm_wind', 'alarm_rain', 'alarm_pressure']),
    ('weather', 'Trends', 'hilo', ['show_trends']),
    ('lights', 'Lights Screen', 'lights', ['show_lights', 'lights_hide_off', 'lights_names', 'lights_next',
                                           'lights_away']),
    ('lights', 'Lights Left On', 'moon', ['lights_late', 'lights_late_color']),
]

# The readings list on the Weather tab: icon, name, line under it, unit setting.
READING_ROWS = {
    'temp': ('temp', 'Temperature', 'Feels like when it differs', 'temp_unit'),
    'wind': ('wind', 'Wind', 'Direction and gusts', 'wind_unit'),
    'hilo': ('hilo', "Today's High and Low", 'Kept by the clock', None),
    'records': ('tag', 'Records', 'Top gust today, this month\'s low and high', None),
    'humidity': ('drop', 'Humidity and Dew Point', '', None),
    'rain': ('rain', 'Rain', 'Today and rate', 'rain_unit'),
    'pressure': ('gauge', 'Pressure', 'With trend', 'pressure_unit'),
    'solar': ('uv', 'Solar and UV', 'Davis sensors', None),
    'indoor': ('home', 'Indoor', 'Davis console or WeatherLink Live', None),
}

# How readings show: one screen of each style, drawn on the page exactly as
# the live screen is (same font, same backlight), in the person's own units,
# from this sample reading.
SAMPLE = {'temperature_f': 46.1, 'wind_mph': 5, 'wind_from': 'NE'}


def style_pictures(current):
    t = readings.lines_for('temp', SAMPLE, None, current)[0]
    wind = readings.lines_for('wind', SAMPLE, None, current)[0]
    clock = screens.time_text(datetime(2026, 12, 21, 22, 24, 5), current.get('time_format', '12h_seconds'))
    return {'pairs': (t.paired, wind.paired), 'single': (t.label, t.value), 'with_time': (clock, wind.paired)}


def lcd_codes(top, bottom):
    """The character codes the screen gets for two centered lines."""
    return [list(lcd.encode(t.center(16)[:16])) for t in (top, bottom)]

SOURCES = [
    ('auto', 'Automatic', 'Best source for your town'),
    ('davis_wll', 'Davis WeatherLink Live', 'Your station, on this network'),
    ('davis_cloud', 'Davis WeatherLink.com', 'Your station, with an API key'),
    ('nws', 'National Weather Service', 'Nearest official station'),
    ('open_meteo', 'Open-Meteo', 'Anywhere in the world, no alerts'),
]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<script>
// Light unless this browser picked dark; set before the page draws, so it never flashes.
try { if (localStorage.getItem('wxclock-theme') === 'dark') document.documentElement.dataset.theme = 'dark'; }
catch (err) {}
</script>
<title>Weather Clock</title>
<style>
:root { --bg:#f4f6f9; --bar:#ffffff; --card:#ffffff; --card2:#eef1f5; --line:#e0e4ea; --ink:#141a21;
        --dim:#5a6472; --faint:#8b95a3; --acc:#1f6fe0; --ok:#12925e; --warn:#a86a0a; --bad:#d23b3b;
        --on-acc:#ffffff; --track:#cdd3dc; --knob:#ffffff; --pop:#ffffff; --shadow:rgba(16,24,40,.12);
        --soft:rgba(31,111,224,.07); color-scheme: light; }
[data-theme=dark] { --bg:#0f1216; --bar:#12161b; --card:#171b21; --card2:#1f252e; --line:#262c35; --ink:#e8ecf1;
        --dim:#8f99a8; --faint:#5d6674; --acc:#4fa3ff; --ok:#3ecf8e; --warn:#f5b84a; --bad:#ff6b6b;
        --on-acc:#04101f; --track:#353d49; --knob:#cfd6df; --pop:#232a33; --shadow:rgba(0,0,0,.45);
        --soft:rgba(79,163,255,.07); color-scheme: dark; }
.theme { background: none; border: 1px solid var(--line); width: 34px; height: 34px; padding: 0;
         justify-content: center; border-radius: 9px; color: var(--dim); flex: none; }
.theme:hover { color: var(--ink); }
.theme .moon, [data-theme=dark] .theme .sun { display: none; }
[data-theme=dark] .theme .moon { display: block; }
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--bg); color: var(--ink);
             font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif; }
a { color: var(--acc); }
svg.i { width: 18px; height: 18px; stroke: currentColor; fill: none; stroke-width: 1.8; stroke-linecap: round;
        stroke-linejoin: round; flex: none; }
.top { display: flex; align-items: center; gap: 10px; padding: 12px 16px; background: var(--bar);
       border-bottom: 1px solid var(--line); }
.top .i { color: var(--acc); width: 22px; height: 22px; }
.top b { display: block; font-size: 15px; font-weight: 600; }
.top small { color: var(--dim); font-size: 12.5px; overflow-wrap: anywhere; }
.pill { margin-left: auto; display: flex; gap: 7px; align-items: center; color: var(--dim); font-size: 12.5px;
        white-space: nowrap; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--faint); flex: none; }
.dot.on, .dot.connected, .dot.live { background: var(--ok); box-shadow: 0 0 0 3px rgba(62,207,142,.15); }
.dot.connecting, .dot.loading, .dot.stale { background: var(--warn); }
.dot.wrong_password, .dot.not_found, .dot.offline, .dot.down { background: var(--bad); }
.shell { display: grid; grid-template-columns: minmax(0, 1fr); }
.side { padding: 14px 16px 0; position: sticky; top: 0; z-index: 5; background: var(--bg); min-width: 0; }
.lcd { background: #0a0d10; border-radius: 12px; padding: 8px; }
canvas { display: block; width: 100%; height: auto; border-radius: 6px; }
.lcdcap { display: flex; justify-content: space-between; color: var(--faint); font-size: 12px; margin: 6px 2px 0; }
nav { display: flex; gap: 4px; overflow-x: auto; padding: 12px 0 8px; scrollbar-width: none; }
nav::-webkit-scrollbar { display: none; }
nav a { display: flex; align-items: center; gap: 7px; padding: 8px 12px; border-radius: 10px; color: var(--dim);
        text-decoration: none; font-weight: 500; white-space: nowrap; }
nav a span small { display: none; }
nav a.on { background: var(--card2); color: var(--ink); }
nav a.on .i { color: var(--acc); }
.content { padding: 6px 16px 48px; display: grid; gap: 14px; align-content: start; min-width: 0; }
.tab { display: grid; gap: 14px; min-width: 0; }
.tab > *, form.auto, .row { min-width: 0; }
form.auto { display: grid; gap: 14px; margin: 0; }
.card form.auto { gap: 0; }
form.auto > * { min-width: 0; }
.js .tab { display: none; }
.js .tab.on { display: grid; }
h2 { display: none; margin: 0; font-size: 22px; font-weight: 650; letter-spacing: -.2px; }
.lead { display: none; color: var(--dim); margin: -6px 0 0; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 14px; min-width: 0; }
.ch { display: flex; align-items: center; gap: 9px; padding: 13px 16px 11px; font-weight: 600; font-size: 13.5px; }
.ch .i { color: var(--acc); }
.ch .sp { margin-left: auto; color: var(--dim); font-weight: 500; font-size: 12.5px; }
.row { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-top: 1px solid var(--line);
       min-height: 52px; }
.row .ic { width: 30px; height: 30px; border-radius: 8px; background: var(--card2); display: grid;
           place-items: center; color: var(--dim); flex: none; }
.row .t { flex: 1; min-width: 0; }
.row .t > div { font-weight: 500; }
.row .t small { display: block; color: var(--dim); font-size: 12.5px; overflow: hidden; text-overflow: ellipsis;
                white-space: nowrap; }
.ctl { display: flex; align-items: center; gap: 10px; flex: none; }
.grip { color: var(--faint); cursor: grab; touch-action: none; padding: 6px 2px; flex: none; }
.dragging { background: var(--card2); box-shadow: 0 6px 18px var(--shadow); position: relative; z-index: 2; }
/* The (?) is Gantry's (packages/ui/help.js and base.css there): a 22px
   button with a 44px reach, filled while open, and the explanation in a
   panel below it, its name in bold. Help Text (System tab) can show every
   explanation under its setting instead, or none. */
.hlp { display: block; color: var(--dim); font-size: 12.5px; font-weight: 400; line-height: 1.5;
       margin: -4px 16px 12px 58px; max-width: 70ch; white-space: normal; }
.hlpwrap { position: relative; display: inline-flex; align-items: center; vertical-align: middle; }
.hlpq { width: 22px; height: 22px; flex: none; border: 1px solid var(--line); border-radius: 50%;
        background: var(--card); color: var(--dim); font-family: inherit; font-size: 11px; font-weight: 700;
        line-height: 1; letter-spacing: 0; cursor: pointer; padding: 0; position: relative; margin-left: 5px;
        display: inline-grid; place-items: center; }
.hlpq::before { content: ""; position: absolute; left: 50%; top: 50%; width: 44px; height: 44px;
                transform: translate(-50%, -50%); }
.hlpq:hover { border-color: var(--acc); color: var(--acc); }
.hlpq[aria-expanded=true] { background: var(--acc); border-color: var(--acc); color: var(--on-acc); }
.hlptip { position: absolute; left: 0; top: calc(100% + 6px); z-index: 40; width: max-content;
          max-width: min(44ch, calc(100vw - 24px)); background: var(--card); color: var(--ink);
          border: 1px solid var(--line); border-radius: 7px; padding: 9px 11px; font-size: 12.5px;
          font-weight: 400; line-height: 1.5; letter-spacing: 0; text-transform: none; text-align: left;
          box-shadow: 0 6px 20px var(--shadow); white-space: normal; }
.hlptip b { display: block; color: var(--ink); margin-bottom: 2px; font-weight: 600; }
select, input[type=text], input[type=password], input[type=number], input:not([type]) {
  background: var(--bg); color: var(--ink); border: 1px solid var(--line); border-radius: 9px;
  padding: 8px 11px; font: inherit; font-size: 14.5px; min-width: 0; max-width: 100%; }
select { padding-right: 28px; appearance: none; -webkit-appearance: none; cursor: pointer;
         background-image: linear-gradient(45deg, transparent 50%, var(--dim) 50%),
                           linear-gradient(135deg, var(--dim) 50%, transparent 50%);
         background-position: calc(100% - 15px) 52%, calc(100% - 10px) 52%;
         background-size: 5px 5px; background-repeat: no-repeat; }
input::placeholder { color: var(--faint); }
.sw { position: relative; width: 44px; height: 26px; flex: none; }
.sw input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: pointer; z-index: 1; }
.sw span { position: absolute; inset: 0; border-radius: 13px; background: var(--track); transition: .15s; }
.sw span::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px;
                  border-radius: 50%; background: var(--knob); transition: .15s;
                  box-shadow: 0 1px 2px rgba(0,0,0,.2); }
.sw input:checked + span { background: var(--acc); }
.sw input:checked + span::after { left: 21px; background: #fff; }
.sw input:focus-visible + span { outline: 2px solid var(--acc); outline-offset: 2px; }
.seg { display: inline-flex; background: var(--bg); border: 1px solid var(--line); border-radius: 10px;
       padding: 3px; gap: 2px; }
.seg label { position: relative; }
.seg input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
.seg span { display: block; padding: 5px 10px; border-radius: 7px; color: var(--dim); font-weight: 500;
            font-size: 13px; white-space: nowrap; }
.seg input:checked + span { background: var(--card); color: var(--ink); box-shadow: 0 1px 3px var(--shadow); }
[data-theme=dark] .seg input:checked + span { background: var(--card2); }
.seg input:focus-visible + span { outline: 2px solid var(--acc); }
.swatch { display: flex; gap: 10px; }
.swatch label { position: relative; width: 24px; height: 24px; }
.swatch input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
.swatch span { display: block; width: 24px; height: 24px; border-radius: 7px; }
.swatch input:checked + span { outline: 2px solid var(--ink); outline-offset: 2px; }
.btn, button { display: inline-flex; align-items: center; gap: 7px; padding: 8px 14px; border-radius: 9px;
               background: var(--card2); border: 1px solid var(--line); color: var(--ink); font: inherit;
               font-weight: 500; font-size: 14px; cursor: pointer; white-space: nowrap; }
button.pri { background: var(--acc); border-color: var(--acc); color: var(--on-acc); font-weight: 600; }
button.danger { color: var(--bad); }
button[disabled] { opacity: .5; cursor: default; }
.save { margin: 0 16px 14px; }
.js .save { display: none; }
.opts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; padding: 2px 16px 14px; }
.opt { position: relative; border: 1px solid var(--line); border-radius: 11px; padding: 10px 12px;
       display: flex; gap: 10px; align-items: flex-start; background: var(--bg); min-width: 0; }
.opt input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; z-index: 1; }
.opt .rd { width: 16px; height: 16px; border-radius: 50%; border: 1.6px solid var(--faint); margin-top: 2px; flex: none; }
.opt b { display: block; font-weight: 600; font-size: 13.5px; }
.opt small { display: block; color: var(--dim); font-size: 12px; }
.opt:has(input:checked) { border-color: var(--acc); background: var(--soft); }
.opt:has(input:checked) .rd { border: 5px solid var(--acc); }
.opt:has(input:focus-visible) { outline: 2px solid var(--acc); }
.styles .opt { flex-direction: column; align-items: stretch; gap: 8px; }
.mini { display: block; width: 100%; height: auto; border-radius: 5px; background: #0a0d10; padding: 3px; }
.panel { margin: 0 16px 14px; border: 1px solid var(--line); border-radius: 11px; padding: 12px;
         background: var(--bg); display: grid; gap: 10px; }
.panel[hidden] { display: none; }
.panel .l { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.panel .row { padding: 10px 0 0; min-height: 0; }
.panel .hlp { margin: 0; }
.panel .l input { flex: 1 1 160px; font-family: "SF Mono", Menlo, Consolas, monospace; }
.found { display: grid; gap: 6px; }
.found div { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 9px; background: var(--card2); }
.found div span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.status { display: flex; align-items: center; gap: 8px; padding: 0 16px 14px; color: var(--dim); font-size: 13px; }
.status b { color: var(--ink); font-weight: 500; }
.note { color: var(--dim); font-size: 13px; margin: 0 2px; }
.note a { color: var(--dim); }
.banner { background: rgba(62,207,142,.12); color: var(--ok); border: 1px solid rgba(62,207,142,.3);
          padding: 10px 12px; border-radius: 10px; }
.warn { background: rgba(245,184,74,.1); color: var(--warn); border: 1px solid rgba(245,184,74,.3);
        padding: 10px 12px; border-radius: 10px; font-size: 14px; margin: 0 16px 14px; }
.buttons { display: flex; flex-wrap: wrap; gap: 8px; }
.buttons form { margin: 0; }
.kv { display: flex; justify-content: space-between; gap: 12px; padding: 13px 16px; border-top: 1px solid var(--line); }
.kv span:first-child { white-space: nowrap; display: flex; gap: 10px; align-items: center; }
.kv span:last-child { color: var(--dim); text-align: right; overflow-wrap: anywhere; }
.town { display: flex; gap: 8px; padding: 0 16px 14px; }
.town input { flex: 1; }
.place { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 10px 16px;
         border-top: 1px solid var(--line); }
.net { border-top: 1px solid var(--line); }
.net summary, .net .line { display: flex; align-items: center; gap: 10px; padding: 13px 16px; cursor: pointer;
                           list-style: none; }
.net .line { cursor: default; }
.net summary::-webkit-details-marker { display: none; }
.net .name { flex: 1; overflow-wrap: anywhere; min-width: 0; }
.net .tick { color: var(--acc); width: 18px; flex: none; display: grid; place-items: center; }
.net form { padding: 0 16px 14px 44px; display: grid; gap: 10px; }
.other summary .name { color: var(--acc); }
.bars { display: inline-flex; gap: 2px; align-items: flex-end; height: 14px; flex: none; }
.bars i { display: block; width: 3px; background: var(--track); border-radius: 1px; }
.bars i.f { background: var(--ink); }
.lock { font-size: 12px; flex: none; width: 14px; text-align: center; }
.charts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; padding: 0 16px 12px; }
.chart { background: var(--bg); border: 1px solid var(--line); border-radius: 11px; padding: 10px 12px 6px; min-width: 0; }
.chart .ct { font-size: 12.5px; color: var(--dim); font-weight: 500; display: flex; justify-content: space-between; }
.chart .ct span { color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }
.chart svg { display: block; width: 100%; height: 64px; margin-top: 6px; }
.chart small { display: flex; justify-content: space-between; color: var(--faint); font-size: 11px; }
.empty { color: var(--dim); font-size: 13px; padding: 0 16px 14px; }
#records .kv:first-child { border-top: 1px solid var(--line); }
@media (max-width: 640px) { .charts { grid-template-columns: minmax(0, 1fr); } }
.sounds { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; padding: 4px 16px 14px; }
.snd { position: relative; display: flex; align-items: center; gap: 10px; padding: 7px 8px 7px 12px;
       border: 1px solid var(--line); border-radius: 10px; background: var(--bg); min-width: 0; }
.snd input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
.snd .rd { width: 16px; height: 16px; border-radius: 50%; border: 1.6px solid var(--faint); flex: none; }
.snd:has(input:checked) { border-color: var(--acc); background: var(--soft); }
.snd:has(input:checked) .rd { border: 5px solid var(--acc); }
.snd:has(input:focus-visible) { outline: 2px solid var(--acc); }
.snd .nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13.5px; }
button.play { position: relative; z-index: 2; width: 32px; height: 32px; padding: 0; justify-content: center;
              border-radius: 50%; }
button.play .i { width: 14px; height: 14px; fill: currentColor; stroke: none; }
button.play.onclock .i { width: 16px; height: 16px; fill: none; stroke: currentColor; }
.pad { padding: 0 16px 14px; }
.fl { display: flex; gap: 8px; flex-wrap: wrap; padding: 0 16px 12px; }
.fl input, .fl select { flex: 1 1 170px; min-width: 0; }
.fl select { flex: 0 1 150px; }
.rem { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 34px;
       grid-template-areas: "name kind del" "when ahead ."; gap: 8px; align-items: center; padding: 10px 16px;
       border-top: 1px solid var(--line); }
.rem input, .rem select { width: 100%; min-width: 0; }
.rem > :nth-child(1) { grid-area: name; } .rem > :nth-child(2) { grid-area: kind; }
.rem > :nth-child(3) { grid-area: when; } .rem > :nth-child(4) { grid-area: ahead; }
.rem > :nth-child(5) { grid-area: del; }
button.del { width: 32px; height: 32px; padding: 0; justify-content: center; color: var(--dim); }
button.del:hover { color: var(--bad); }
#rem-list .note { padding: 0 16px 12px; margin: 0; }
.tuner { display: grid; gap: 10px; margin: 0 16px 14px; padding: 12px; border: 1px solid var(--line);
         border-radius: 11px; background: var(--bg); }
.tuner[hidden] { display: none; }
.ts-range { width: 150px; accent-color: var(--acc); }
.wd .ctl { gap: 6px; }
.wd input[type=text] { width: 190px; font-family: ui-monospace, Menlo, monospace; }
.wd-n { min-width: 64px; text-align: right; color: var(--dim); font-size: 12.5px; font-variant-numeric: tabular-nums; }
.wd-n.over { color: #c98a00; }
.wd-n.bad { color: #d64545; font-weight: 600; }
.wd-reset { border: 0; background: none; color: var(--dim); cursor: pointer; font-size: 15px; padding: 4px 6px; }
.wd.changed > .t > div { font-weight: 600; }
.wd-msg { padding: 0 16px 12px; margin: 0; min-height: 1.2em; color: var(--dim); }
.wd-preview { position: sticky; top: 0; z-index: 2; background: var(--card, inherit); padding: 12px 16px 6px; display: flex; flex-direction: column; gap: 6px; border-bottom: 1px solid var(--line); }
.wd-preview canvas { width: 100%; max-width: 380px; height: auto; border-radius: 8px; }
.wd-preview small { color: var(--dim); }
.pic-list, .pic-chips { display: flex; flex-wrap: wrap; gap: 8px; padding: 4px 16px 14px; }
.pic { display: flex; flex-direction: column; align-items: center; gap: 4px; width: 76px; padding: 8px 4px;
  border: 1px solid var(--line); border-radius: 10px; background: none; color: inherit; cursor: pointer; font-size: 12px; }
.pic:hover, .pic-chip:hover { border-color: var(--acc); }
.pic-chip { padding: 4px 6px; border: 1px solid var(--line); border-radius: 8px; background: none; cursor: pointer; }
.pic-dots { width: 23px; height: 37px; }
.pic-dots.sm { width: 13px; height: 21px; }
.pic-dots .on { fill: currentColor; }
.pic-dots .off { fill: currentColor; opacity: .12; }
.pic-ed { border-top: 1px solid var(--line); padding: 12px 16px 4px; }
.pic-head { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
.pic-head input:disabled { display: none; }
.pic-ed [hidden], .pic-ed[hidden] { display: none !important; }
.pic-grid { display: grid; grid-template-columns: repeat(5, 34px); gap: 5px; margin-bottom: 12px; }
.px { width: 34px; height: 34px; border-radius: 6px; border: 1px solid var(--line); background: var(--bg2, rgba(127,127,127,.08)); cursor: pointer; }
.px.on { background: var(--ink, #222); border-color: transparent; }
:root[data-theme=dark] .px.on { background: #e9eef2; }
.ts-num { width: 86px; text-align: right; font-variant-numeric: tabular-nums; }
.unit, .ts-out { color: var(--dim); font-size: 13.5px; font-variant-numeric: tabular-nums; }
.ts-out { min-width: 38px; text-align: right; }
#tuning .ts-out { min-width: 52px; }
.tu-graph-wrap { padding: 4px 12px 6px; border-top: 1px solid var(--line); }
#tu-graph { width: 100%; height: auto; display: block; }
#tu-graph .tu-grid { stroke: var(--line); stroke-width: .6; }
#tu-graph .tu-grid.z { stroke: var(--track); stroke-width: 1.2; }
#tu-graph .tu-lbl { fill: var(--faint); font-size: 11px; }
#tu-graph .tu-curve { fill: none; stroke: var(--acc); stroke-width: 2.4; stroke-linejoin: round; }
#tu-graph .tu-curve.off { stroke: var(--faint); stroke-dasharray: 5 5; }
#tu-graph .tu-dot { fill: var(--card); stroke: var(--bad); stroke-width: 2; }
.tu-head { padding: 12px 16px 2px; border-top: 1px solid var(--line); color: var(--dim); font-size: 13px; font-weight: 500; }
.tu-cut { display: flex; align-items: center; gap: 8px; padding: 6px 16px; flex-wrap: wrap; }
.tu-cut + .tu-cut { border-top: 1px solid var(--line); }
.tu-cut .tu-hz { font-weight: 600; min-width: 92px; font-variant-numeric: tabular-nums; }
.tu-cut small { color: var(--dim); }
.tu-cut select { width: auto; }
.tu-sq { padding: 6px 8px; line-height: 0; }
.tu-sq svg { width: 16px; height: 16px; }
.tu-none { padding: 6px 16px 8px; color: var(--dim); font-size: 13.5px; }
.tu-add { display: flex; align-items: center; gap: 8px; padding: 6px 16px 12px; }
.tu-find { margin: 0 16px 14px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 12px; background: var(--card2); }
.tu-f-top { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.tu-f-top #tu-f-count { margin-left: auto; color: var(--dim); font-size: 13px; font-variant-numeric: tabular-nums; }
.tu-bar { height: 6px; border-radius: 3px; background: var(--track); overflow: hidden; }
.tu-bar > div { height: 100%; width: 0; background: var(--acc); transition: width .2s; }
.tu-big { text-align: center; font-size: 30px; font-weight: 600; margin: 16px 0 10px; font-variant-numeric: tabular-nums; }
.tu-center { justify-content: center; margin-top: 10px; }
.tu-ans { min-width: 130px; justify-content: center; padding: 10px 14px; }
.tu-ans.bad { color: var(--bad); border-color: var(--bad); }
#tu-f-list { margin-top: 10px; background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 4px 0; }
.ts-now { padding: 0 16px 10px; font-weight: 600; font-variant-numeric: tabular-nums; min-height: 1.4em; }
.ts-now:empty { display: none; }
#ts-chips:empty { display: none; }
#ts-chips button { font-variant-numeric: tabular-nums; }
#ts-chips button.on { background: var(--acc); border-color: var(--acc); color: var(--on-acc); }
.ts-gain { margin: 0 16px 14px; border-top: 1px solid var(--line); padding-top: 10px; font-size: 13.5px; }
.ts-gain summary { cursor: pointer; font-weight: 500; }
.ts-gain p { color: var(--dim); margin: 8px 0; }
.ts-gain table { width: 100%; border-collapse: collapse; }
.ts-gain th, .ts-gain td { text-align: left; padding: 6px 0; border-top: 1px solid var(--line); }
.ts-gain th { color: var(--dim); font-weight: 500; }
.ts-gain td:last-child, .ts-gain th:last-child { text-align: right; }
@media (max-width: 560px) { .ts-range { width: 100px; } }
.tn-head { display: flex; gap: 12px; align-items: center; }
.tn-head small { display: block; color: var(--dim); font-size: 12.5px; }
.tn-swatch { width: 52px; height: 34px; border-radius: 8px; flex: none; box-shadow: inset 0 0 0 1px rgba(0,0,0,.15); }
.tn { display: grid; grid-template-columns: 52px minmax(0, 1fr) 36px; gap: 10px; align-items: center; font-size: 13.5px; }
.tn input { width: 100%; }
.tn:nth-of-type(1) input { accent-color: #e0453f; }
.tn:nth-of-type(2) input { accent-color: #2fb35a; }
.tn:nth-of-type(3) input { accent-color: #4f7fe6; }
.tn output { text-align: right; font-variant-numeric: tabular-nums; color: var(--dim); }
#tune-chips button.on { border-color: var(--acc); }
.chip { width: 12px; height: 12px; border-radius: 4px; flex: none; box-shadow: inset 0 0 0 1px rgba(0,0,0,.15); }
.maker[hidden] { display: none; }
.maker { display: grid; gap: 10px; margin: 0 16px 14px; padding: 12px; border: 1px solid var(--line);
         border-radius: 11px; background: var(--bg); }
.maker .l { display: flex; gap: 8px; flex-wrap: wrap; }
.maker .l input { flex: 1 1 140px; }
.step { display: grid; grid-template-columns: 22px minmax(0, 1fr) 92px 82px 32px; gap: 8px; align-items: center; }
.step input[type=range] { width: 100%; accent-color: var(--acc); }
.step input[type=number] { width: 100%; padding: 6px 8px; }
.step.head span { color: var(--faint); font-size: 12px; }
.step .n { color: var(--faint); font-size: 12px; text-align: right; font-variant-numeric: tabular-nums; }
.step .rest { color: var(--dim); font-size: 13px; }
.mk-note { color: var(--dim); font-size: 13px; }
.mine { display: flex; align-items: center; gap: 10px; padding: 10px 16px; border-top: 1px solid var(--line); }
.mine span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
input[type=time] { background: var(--bg); color: var(--ink); border: 1px solid var(--line);
                   border-radius: 9px; padding: 7px 10px; font: inherit; font-size: 14.5px; }
@media (max-width: 520px) { .sounds { grid-template-columns: minmax(0, 1fr); }
  .row .ctl select { max-width: 150px; }
  .step { grid-template-columns: 18px minmax(0, 1fr) 76px 70px 32px; gap: 6px; } }
.toast { position: fixed; left: 50%; top: 14px; transform: translate(-50%, -80px); background: var(--pop);
         border: 1px solid var(--line); padding: 9px 14px; border-radius: 10px; display: flex; gap: 8px;
         align-items: center; font-weight: 500; box-shadow: 0 8px 24px var(--shadow); transition: .2s; z-index: 20; }
.toast.on { transform: translate(-50%, 0); }
.toast .i { color: var(--ok); }
.toast.bad .i { color: var(--bad); }
@media (min-width: 900px) {
  .shell { grid-template-columns: 330px minmax(0, 1fr); min-height: calc(100vh - 57px); }
  .side { top: 0; align-self: start; padding: 20px; border-right: 1px solid var(--line); background: var(--bar);
          min-height: calc(100vh - 57px); }
  nav { flex-direction: column; gap: 2px; padding: 16px 0 0; overflow: visible; }
  nav a { padding: 9px 12px; }
  nav a span small { display: block; font-weight: 400; font-size: 12px; color: var(--faint); }
  .content { padding: 26px 34px 64px; max-width: 860px; }
  h2 { display: block; }
  .lead { display: block; }
  .opts { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 520px) {
  .styles { grid-template-columns: minmax(0, 1fr); }
  .styles .opt { flex-direction: row; align-items: center; }
  .styles .mini { flex: none; width: 150px; }
}
</style></head><body>
<script>document.body.className = 'js';</script>
<div class="top">%%LOGO%%<div><b>Weather Clock</b><small>%%NAME%%</small></div>
<div class="pill"><span class="dot %%WXSTATE%%" id="wx-dot"></span><span id="wx-pill">%%WXPILL%%</span></div>
<button type="button" class="theme" id="theme" title="Dark Theme" aria-label="Dark Theme">%%SUN%%%%MOON%%</button></div>
<div class="shell">
<aside class="side">
<div class="lcd"><canvas id="glass" width="%%CW%%" height="%%CH%%" role="img" aria-label="%%ALT%%"></canvas></div>
<div class="lcdcap"><span>Live screen</span><span id="lcd-color"></span></div>
<nav id="tabs">%%NAV%%</nav>
</aside>
<main class="content" data-start="%%START%%">
%%BANNER%%
%%TABS%%
</main>
</div>
<div class="toast" id="toast" role="status" aria-live="polite">%%CHECK%%<span>Saved</span></div>
<script>
(function () {
  const b = document.getElementById('theme'), root = document.documentElement;
  function label() {
    const t = root.dataset.theme === 'dark' ? 'Light Theme' : 'Dark Theme';
    b.title = t; b.setAttribute('aria-label', t);
  }
  label();
  b.addEventListener('click', () => {
    if (root.dataset.theme === 'dark') delete root.dataset.theme; else root.dataset.theme = 'dark';
    try { localStorage.setItem('wxclock-theme', root.dataset.theme || 'light'); } catch (err) {}
    label();
  });
})();
// Draws the screen dot for dot: the same character codes the box sends it,
// the chip's own font for codes 32-255, the box's custom shapes for 0-7.
const FONT = %%FONT%%;
const LOOK = %%LOOK%%;
let state = %%STATE%%;
const COLORS = {off: 'Backlight off', red: 'Red backlight', green: 'Green backlight', blue: 'Blue backlight',
                yellow: 'Yellow backlight', cyan: 'Cyan backlight', magenta: 'Magenta backlight',
                white: 'White backlight', warm: 'Warm white backlight', purple: 'Purple backlight',
                cycle: 'Color cycle', orange: 'Orange backlight'};
const MOTION = {flash: 'flashing', breathe: 'breathing', sunrise: 'sunrise'};
function caption(s) {
  let t = COLORS[s.color] || '';
  if (s.color !== 'off' && s.level != null && s.level < 1) t += ', ' + Math.round(s.level * 100) + '%';
  if (MOTION[s.effect]) t += ', ' + MOTION[s.effect];
  return t;
}
const DOT = 4, PITCH = 5, PAD = 10, CW = 5 * PITCH, CH = 8 * PITCH, GAP = PITCH;
function paint(cv, codes, glyphs, color) {
  const g = cv.getContext('2d');
  const c = LOOK[color] || LOOK.white;
  g.fillStyle = c.bg; g.fillRect(0, 0, cv.width, cv.height);
  codes.forEach((row, r) => row.forEach((code, col) => {
    const rows = code < 8 ? glyphs[code] || [0,0,0,0,0,0,0,0] : FONT[code] || [0,0,0,0,0,0,0,0];
    const x0 = PAD + col * (CW + GAP), y0 = PAD + r * (CH + GAP);
    for (let y = 0; y < 8; y++) for (let x = 0; x < 5; x++) {
      g.fillStyle = (rows[y] >> (4 - x)) & 1 ? c.on : c.off;
      g.fillRect(x0 + x * PITCH, y0 + y * PITCH, DOT, DOT);
    }
  }));
}
// The previews (How Readings Show) are drawn by the same code, in the
// backlight color the live screen has, so they look like the clock itself.
const minis = [...document.querySelectorAll('canvas.mini')].map(cv => [cv, JSON.parse(cv.dataset.codes)]);
let shownColor = null;
function draw() {
  const cv = document.getElementById('glass');
  paint(cv, state.codes, state.glyphs, state.color);
  if (state.color !== 'off' && state.level != null && state.level < 1) {   // dimmed: as the glass looks
    const g = cv.getContext('2d');
    g.fillStyle = 'rgba(0,0,0,' + ((1 - state.level) * 0.7).toFixed(2) + ')';
    g.fillRect(0, 0, cv.width, cv.height);
  }
  cv.setAttribute('aria-label', state.text);
  document.getElementById('lcd-color').textContent = caption(state);
  if (state.color !== shownColor) {
    shownColor = state.color;
    minis.forEach(([m, codes]) => paint(m, codes, state.glyphs, state.color));
  }
}
async function tick() {
  try {
    const r = await fetch('/now', {cache: 'no-store'});
    state = await r.json();
    draw();
  } catch (e) {}
}
draw();
setInterval(tick, 500);

// Tabs: one shown at a time, chosen by the address's #name.
const names = [...document.querySelectorAll('.tab')].map(t => t.id.slice(4));
function show() {
  const want = location.hash.slice(1);
  const tab = names.includes(want) ? want : (document.querySelector('.content').dataset.start || 'screen');
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + tab));
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === tab));
}
window.addEventListener('hashchange', show);
show();

const toastBox = document.getElementById('toast');
function toast(ok, text) {
  toastBox.classList.toggle('bad', !ok);
  toastBox.querySelector('span').textContent = text || (ok ? 'Saved' : 'Not saved');
  toastBox.classList.add('on');
  clearTimeout(toastBox.t);
  toastBox.t = setTimeout(() => toastBox.classList.remove('on'), 1800);
}
async function save(pairs) {
  try {
    const r = await fetch('/', {method: 'POST', headers: {'x-auto': '1'}, body: new URLSearchParams(pairs)});
    if (!r.ok) throw new Error();
    toast(true);
    return true;
  } catch (e) {
    toast(false);
    return false;
  }
}

// A pick takes effect at once: each control is sent on its own when it changes.
document.querySelectorAll('form.auto').forEach(f => f.addEventListener('change', ev => {
  const el = ev.target;
  if (!el.name || el.dataset.local !== undefined) return;
  const value = el.type === 'checkbox' ? (el.checked ? 'True' : 'False') : el.value;
  save([[el.name, value]]).then(ok => {
    if (ok && el.name === 'weather_source') panels();
    if (ok && ['temp_unit', 'temp_decimals', 'wind_unit', 'time_format'].includes(el.name)) previews();
  });
}));

// The style previews are in the person's units: draw them again after a unit changes.
async function previews() {
  try {
    const doc = new DOMParser().parseFromString(await (await fetch('/', {cache: 'no-store'})).text(), 'text/html');
    const fresh = [...doc.querySelectorAll('canvas.mini')];
    minis.forEach((m, i) => { if (fresh[i]) m[1] = JSON.parse(fresh[i].dataset.codes); });
    shownColor = null;
    draw();
  } catch (e) {}
}

// (?) opens its explanation in a panel below it, as in Gantry. A panel that
// opened past the right edge is nudged back inside, measured against
// clientWidth (innerWidth grows with the very overflow being measured).
document.addEventListener('click', ev => {
  const b = ev.target.closest ? ev.target.closest('.hlpq') : null;
  if (!b) return;
  const tip = document.getElementById(b.getAttribute('data-hlp-tip'));
  if (!tip) return;
  const open = tip.hidden;
  tip.hidden = !open;
  b.setAttribute('aria-expanded', String(open));
  tip.style.marginLeft = '';
  if (!open) return;
  const over = tip.getBoundingClientRect().right - (document.documentElement.clientWidth - 10);
  if (over > 0) tip.style.marginLeft = '-' + Math.ceil(over) + 'px';
});

// The source's own setup shows under the picked source.
function panels() {
  const on = (document.querySelector('input[name=weather_source]:checked') || {}).value;
  document.querySelectorAll('.panel[data-for]').forEach(p => { p.hidden = p.dataset.for !== on; });
}
panels();

// Readings: on/off and drag order, sent as one list.
const list = document.getElementById('readings');
function sendReadings() {
  const keys = [...list.querySelectorAll('.row')].filter(r => r.querySelector('.rd-on').checked)
                                                  .map(r => r.dataset.key);
  save([['readings', keys.join(',')]]);
}
if (list) {
  list.querySelectorAll('.rd-on').forEach(c => c.addEventListener('change', sendReadings));
  list.querySelectorAll('.grip').forEach(g => g.addEventListener('pointerdown', ev => {
    // The row goes where the pointer is, by the middles of the other rows as
    // they sat when the drag began, so moving the row cannot move the targets.
    const row = g.closest('.row');
    const others = [...list.querySelectorAll('.row')].filter(r => r !== row)
      .map(r => { const b = r.getBoundingClientRect(); return [r, b.top + b.height / 2]; });
    const start = row.getBoundingClientRect().top + row.getBoundingClientRect().height / 2;
    const grab = ev.clientY;
    ev.preventDefault();
    row.classList.add('dragging');
    let moved = false;
    const move = e => {
      const y = start + (e.clientY - grab);
      const next = others.find(([, mid]) => y < mid);
      list.insertBefore(row, next ? next[0] : null);
      moved = true;
    };
    const up = () => {
      row.classList.remove('dragging');
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', up);
      if (moved) sendReadings();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
  }));
  list.querySelectorAll('.grip').forEach(g => g.addEventListener('keydown', ev => {
    const row = g.closest('.row');
    if (ev.key === 'ArrowUp' && row.previousElementSibling) list.insertBefore(row, row.previousElementSibling);
    else if (ev.key === 'ArrowDown' && row.nextElementSibling) list.insertBefore(row.nextElementSibling, row);
    else return;
    ev.preventDefault(); g.focus(); sendReadings();
  }));
}

// Find on Network: every WeatherLink Live that answers, with its temperature.
const find = document.getElementById('davis-find');
if (find) find.addEventListener('click', async () => {
  const out = document.getElementById('davis-found');
  find.disabled = true;
  out.textContent = 'Looking…';
  try {
    const r = await (await fetch('/davis/find', {method: 'POST'})).json();
    out.textContent = '';
    if (!r.units.length) out.textContent = 'None found. Enter its address instead.';
    r.units.forEach(u => {
      const div = document.createElement('div');
      const span = document.createElement('span');
      span.textContent = u.name + ' · ' + u.host + (u.temperature != null ? ' · ' + u.temperature + '°F' : '');
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'pri'; b.textContent = 'Use';
      b.addEventListener('click', async () => {
        document.getElementById('davis_host').value = u.host;
        if (await save([['davis_host', u.host], ['weather_source', 'davis_wll']])) location.reload();
      });
      div.append(span, b);
      out.append(div);
    });
  } catch (e) {
    out.textContent = 'Could not look right now.';
  }
  find.disabled = false;
});

async function poll(url, fn) { try { fn(await (await fetch(url, {cache: 'no-store'})).json()); } catch (e) {} }
setInterval(() => poll('/weather', w => {
  document.getElementById('wx-pill').textContent = w.pill;
  document.getElementById('wx-dot').className = 'dot ' + w.state;
  const line = document.getElementById('wx-now');
  if (line) line.textContent = w.text;
}), 5000);

// Today: the last day of readings as small graphs, and the records.
function chart(name, unit, t, series, colors) {
  const all = series.flat().filter(v => v != null);
  if (all.length < 2) return '';
  let lo = Math.min(...all), hi = Math.max(...all);
  if (hi - lo < 1e-9) { hi += 1; lo -= 1; }
  const t0 = t[0], t1 = t[t.length - 1] || t0 + 1;
  const W = 300, H = 64;
  const x = v => ((v - t0) / Math.max(1, t1 - t0)) * W, y = v => H - 4 - ((v - lo) / (hi - lo)) * (H - 8);
  const lines = series.map((s, k) => {
    let d = '', pen = false;
    s.forEach((v, i) => { if (v == null) { pen = false; return; }
      d += (pen ? 'L' : 'M') + x(t[i]).toFixed(1) + ' ' + y(v).toFixed(1); pen = true; });
    return '<path d="' + d + '" fill="none" style="stroke:' + colors[k] + '" stroke-width="2" stroke-linejoin="round" ' +
           'stroke-linecap="round" vector-effect="non-scaling-stroke"' + (k ? ' stroke-dasharray="3 3"' : '') + '/>';
  }).join('');
  const now = series[0].filter(v => v != null).pop();
  const hours = Math.round((t1 - t0) / 3600);
  const fmt = v => Math.abs(v) >= 100 || unit === 'inHg' ? v.toFixed(unit === 'inHg' ? 2 : 0) : (Math.round(v * 10) / 10);
  return '<div class="chart"><div class="ct">' + name + '<span>' + fmt(now) + ' ' + unit + '</span></div>' +
         '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" aria-label="' + name +
         ', last ' + hours + ' hours, from ' + fmt(lo) + ' to ' + fmt(hi) + ' ' + unit + '">' + lines + '</svg>' +
         '<small><span>' + hours + ' h ago</span><span>' + fmt(lo) + ' – ' + fmt(hi) + '</span></small></div>';
}
const charts = document.getElementById('charts');
async function today() {
  if (!charts) return;
  try {
    const h = await (await fetch('/history', {cache: 'no-store'})).json();
    const html = chart('Temperature', h.units.temp, h.t, [h.temp], ['var(--acc)']) +
                 chart('Wind and Gusts', h.units.wind, h.t, [h.wind, h.gust], ['var(--ok)', 'var(--dim)']) +
                 chart('Pressure', h.units.pressure, h.t, [h.pressure], ['var(--warn)']);
    charts.innerHTML = html || '';
    charts.hidden = !html;
    const rec = document.getElementById('records');
    rec.innerHTML = '';
    if (!html && !h.records.length) {
      rec.innerHTML = '<div class="empty">Graphs fill in as the clock collects readings, one every five minutes.</div>';
    }
    h.records.forEach(([k, v]) => {
      const row = document.createElement('div'); row.className = 'kv';
      const a = document.createElement('span'), b = document.createElement('span');
      a.textContent = k; b.textContent = v; row.append(a, b); rec.append(row);
    });
  } catch (e) {}
}
today();
setInterval(today, 300000);

// Sound: hear a sound here as the clock's speaker plays it, or on the clock.
let hearing = null;
document.querySelectorAll('button.play[data-sound]').forEach(b => b.addEventListener('click', ev => {
  ev.preventDefault();
  if (hearing) hearing.pause();
  hearing = new Audio('/sounds/' + encodeURIComponent(b.dataset.sound) + '.wav'
                      + (b.dataset.use === 'alarm' ? '?use=alarm' : ''));
  hearing.play().catch(() => {});
}));
async function onClock(pairs) {
  try {
    const r = await fetch('/sound/play', {method: 'POST', body: new URLSearchParams(pairs)});
    const t = await r.json();
    toast(r.ok, r.ok ? 'Playing on the clock' : t.error);
  } catch (e) { toast(false, 'Not sent'); }
}
document.querySelectorAll('[data-clock]').forEach(b => b.addEventListener('click',
  () => onClock([['id', b.dataset.clock], ['use', b.dataset.use || 'alerts']])));
async function testOnClock(path, pairs, said) {
  try {
    const r = await fetch(path, {method: 'POST', body: new URLSearchParams(pairs)});
    const t = await r.json();
    toast(r.ok, r.ok ? said : t.error);
  } catch (e) { toast(false, 'Not sent'); }
}
document.querySelectorAll('[data-test-alert]').forEach(b => b.addEventListener('click', () =>
  testOnClock('/test/alert', [['tier', b.dataset.testAlert]], 'Test ' + b.textContent.trim().toLowerCase() + ' on the clock')));
document.querySelectorAll('[data-test-stop]').forEach(b => b.addEventListener('click', () =>
  testOnClock('/sound/stop', [], 'Stopped')));
// The Sound Tester: tones, sweeps and steps on the clock, and what is playing now.
const tsBox = document.getElementById('ts-play');
if (tsBox) {
  const $ = id => document.getElementById(id);
  const pick = n => (document.querySelector('input[name="' + n + '"]:checked') || {}).value;
  const LO = 50, HI = 12000;
  const toR = hz => Math.round(1000 * Math.log(hz / LO) / Math.log(HI / LO));
  const toHz = r => Math.round(LO * Math.pow(HI / LO, r / 1000));
  const fmt = hz => Math.round(hz).toLocaleString('en-US') + ' Hz';
  const hzBox = $('ts-hz'), hzRange = $('ts-hz-r'), vol = $('ts-vol'), now = $('ts-now'), chips = $('ts-chips');
  hzRange.value = toR(+hzBox.value);
  hzRange.addEventListener('input', () => { hzBox.value = toHz(+hzRange.value); });
  hzBox.addEventListener('change', () => {
    hzBox.value = Math.min(HI, Math.max(LO, Math.round(+hzBox.value || 1000)));
    hzRange.value = toR(+hzBox.value);
  });
  const volShow = () => { $('ts-vol-o').textContent = vol.value + '%'; };
  vol.addEventListener('input', volShow);
  const showMode = () => {
    const m = pick('ts-mode');
    document.querySelectorAll('[data-ts]').forEach(d => { d.hidden = !d.dataset.ts.split(' ').includes(m); });
  };
  document.querySelectorAll('input[name="ts-mode"]').forEach(r => r.addEventListener('change', showMode));
  let timers = [], frame = 0;
  const quiet = () => {
    timers.forEach(clearTimeout); timers = []; cancelAnimationFrame(frame);
    chips.querySelectorAll('button.on').forEach(b => b.classList.remove('on'));
  };
  // Walk the schedule the clock answered with, so the page names the pitch
  // the speaker is playing as it plays it.
  function follow(schedule, played, stepChips) {
    quiet();
    const start = performance.now();
    let at = 0;
    const total = schedule.reduce((t, s) => t + s[2], 0);
    const capped = played < +vol.value ? ' at ' + played + "% (the amp's most)" : '';
    schedule.forEach(([a, b, ms], i) => {
      const t0 = at;
      timers.push(setTimeout(() => {
        chips.querySelectorAll('button.on').forEach(c => c.classList.remove('on'));
        if (!a) return;
        const chip = stepChips && chips.querySelector('[data-hz="' + Math.round(a) + '"]');
        if (chip) chip.classList.add('on');
        if (a === b) { now.textContent = 'Playing ' + fmt(a) + capped; return; }
        const tick = () => {
          const k = Math.min(1, (performance.now() - start - t0) / ms);
          now.textContent = 'Playing ' + fmt(a * Math.pow(b / a, k)) + capped;
          if (k < 1) frame = requestAnimationFrame(tick);
        };
        tick();
      }, t0));
      at += ms;
    });
    timers.push(setTimeout(() => { quiet(); now.textContent = 'Done'; }, total + 50));
  }
  async function play(pairs, stepChips) {
    tsBox.disabled = true;
    now.textContent = 'Starting…';
    try {
      const r = await fetch('/sound/test', {method: 'POST', body: new URLSearchParams(pairs)});
      const t = await r.json();
      if (!r.ok) { now.textContent = ''; toast(false, t.error); return; }
      if (stepChips) {
        chips.innerHTML = '';
        t.schedule.filter(s => s[0]).forEach(s => {
          const b = document.createElement('button');
          b.type = 'button'; b.dataset.hz = Math.round(s[0]); b.textContent = fmt(s[0]);
          b.title = 'Play this pitch again';
          chips.appendChild(b);
        });
      }
      follow(t.schedule, t.volume, true);
    } catch (e) { now.textContent = ''; toast(false, 'Not sent'); }
    finally { tsBox.disabled = false; }
  }
  const common = () => [['wave', pick('ts-wave')], ['volume', vol.value],
                        ['use', $('ts-use') ? $('ts-use').value : 'alerts']];
  tsBox.addEventListener('click', () => {
    const m = pick('ts-mode');
    const pairs = common().concat([['mode', m]]);
    if (m === 'tone') pairs.push(['hz', hzBox.value]);
    else pairs.push(['from', $('ts-from').value], ['to', $('ts-to').value]);
    if (m === 'steps') pairs.push(['steps', $('ts-steps').value]);
    else pairs.push(['seconds', $('ts-seconds').value], ['bursts', $('ts-bursts').checked ? '1' : '0']);
    if (m !== 'steps') chips.innerHTML = '';
    play(pairs, m === 'steps');
  });
  // A pitch from Step Through, again, as one tone of the chosen length.
  chips.addEventListener('click', ev => {
    const b = ev.target.closest('button[data-hz]');
    if (!b) return;
    hzBox.value = b.dataset.hz; hzRange.value = toR(+b.dataset.hz);
    play(common().concat([['mode', 'tone'], ['hz', b.dataset.hz], ['seconds', $('ts-seconds').value],
                          ['bursts', $('ts-bursts').checked ? '1' : '0']]), false);
  });
  $('ts-stop').addEventListener('click', async () => {
    quiet(); now.textContent = '';
    try { await fetch('/sound/stop', {method: 'POST'}); } catch (e) {}
  });
}
// The Color Tuner: the picked color on the clock, live as its sliders move.
const tunerBox = document.getElementById('tuner');
if (tunerBox) {
  const saved = JSON.parse(tunerBox.dataset.saved || '{}'), base = JSON.parse(tunerBox.dataset.default);
  const sliders = [...tunerBox.querySelectorAll('input[type=range]')];
  const chips = [...document.querySelectorAll('[data-tune]')];
  let current = null, sendT = null, keepT = null;
  const vals = () => sliders.map(s => +s.value);
  function send() {
    if (!current) return;
    fetch('/test/color', {method: 'POST', body: new URLSearchParams([['name', current], ['rgb', vals().join(',')]])})
      .catch(() => toast(false, 'Not sent'));
  }
  function soon() { clearTimeout(sendT); sendT = setTimeout(send, 80); }
  function show(v) { sliders.forEach((s, i) => { s.value = v[i]; s.nextElementSibling.textContent = v[i]; }); }
  function mark() {
    chips.forEach(b => {
      b.classList.toggle('on', b.dataset.tune === current);
      const name = b.textContent.replace(' ✓', '');
      b.lastChild.textContent = b.dataset.tune in saved ? name + ' ✓' : name;
    });
  }
  chips.forEach(b => b.addEventListener('click', () => {
    current = b.dataset.tune;
    tunerBox.hidden = false;
    document.getElementById('tn-name').textContent = b.textContent.replace(' ✓', '');
    document.getElementById('tn-swatch').style.background = b.querySelector('.chip').style.background;
    show(saved[current] || base[current]);
    mark();
    send();
    clearInterval(keepT);
    keepT = setInterval(send, 20000);              // the clock lets go after 30 s
  }));
  sliders.forEach(s => s.addEventListener('input', () => { s.nextElementSibling.textContent = s.value; soon(); }));
  async function keep() {
    if (await save([['color_mix', JSON.stringify(saved)]])) mark();
  }
  document.getElementById('tn-save').addEventListener('click', () => {
    if (!current) return;
    const v = vals();
    if (v.every((x, i) => x === base[current][i])) delete saved[current]; else saved[current] = v;
    keep();
  });
  document.getElementById('tn-reset').addEventListener('click', () => {
    if (!current) return;
    delete saved[current];
    show(base[current]);
    send();
    keep();
  });
  document.getElementById('tn-done').addEventListener('click', () => {
    clearInterval(keepT);
    current = null;
    tunerBox.hidden = true;
    mark();
    fetch('/sound/stop', {method: 'POST'}).catch(() => {});
  });
}
const testAlarm = document.getElementById('test-alarm');
if (testAlarm) testAlarm.addEventListener('click', () => testOnClock('/test/alarm', [], 'Test alarm on the clock'));
const stopRing = document.getElementById('stop-ringing');
if (stopRing) stopRing.addEventListener('click', async () => {
  try { await fetch('/sound/stop', {method: 'POST'}); toast(true, 'Stopped'); } catch (e) { toast(false, 'Not sent'); }
});
const pinRow = document.querySelector('[data-when-pin]');
document.querySelectorAll('select[name=sound_out]').forEach(sel => sel.addEventListener('change', () => {
  if (pinRow) pinRow.hidden = !['pin', 'active'].includes(sel.value);
  const cardRow = document.querySelector('[data-when-card]');
  if (cardRow) cardRow.hidden = sel.value !== 'usb';
}));
const buttonRows = document.querySelector('[data-when-button]');
document.querySelectorAll('select[name=button_pin]').forEach(sel => sel.addEventListener('change', () => {
  if (buttonRows) buttonRows.hidden = sel.value === 'off';
}));
const alarmPinRow = document.querySelector('[data-when-alarm-pin]');
document.querySelectorAll('select[name=alarm_out]').forEach(sel => sel.addEventListener('change', () => {
  if (alarmPinRow) alarmPinRow.hidden = !['pin', 'active'].includes(sel.value);
}));

// The sound maker: notes (a pitch and a length) and pauses, kept as steps.
const mine = document.getElementById('my-sounds');
if (mine) {
  let sounds = JSON.parse(mine.dataset.sounds || '[]'), editing = -1, steps = [];
  const wave = mine.dataset.wave;
  const maker = document.getElementById('maker'), list = document.getElementById('mk-steps');
  const msg = document.getElementById('mk-msg'), name = document.getElementById('mk-name');
  function drawMine() {
    mine.innerHTML = '';
    if (!sounds.length) {
      mine.innerHTML = '<div class="empty">No sounds of your own yet.</div>';
      return;
    }
    sounds.forEach((snd, i) => {
      const row = document.createElement('div'); row.className = 'mine';
      const label = document.createElement('span'); label.textContent = snd.name;
      const hear = document.createElement('button'); hear.type = 'button'; hear.textContent = 'Play';
      hear.addEventListener('click', () => playHere(snd.steps));
      const edit = document.createElement('button'); edit.type = 'button'; edit.textContent = 'Edit';
      edit.addEventListener('click', () => open(i));
      const del = document.createElement('button'); del.type = 'button'; del.className = 'danger'; del.textContent = 'Delete';
      del.addEventListener('click', () => {
        if (del.dataset.sure) { sounds.splice(i, 1); store(); } else { del.dataset.sure = 1; del.textContent = 'Delete?'; }
      });
      row.append(label, hear, edit, del);
      mine.append(row);
    });
  }
  function drawSteps() {
    list.innerHTML = '';
    steps.forEach((st, i) => {
      const row = document.createElement('div'); row.className = 'step';
      const n = document.createElement('span'); n.className = 'n'; n.textContent = i + 1;
      let mid;
      if (st[0]) {
        mid = document.createElement('input'); mid.type = 'range'; mid.min = 100; mid.max = 4000; mid.step = 1;
        mid.value = st[0]; mid.setAttribute('aria-label', 'Pitch of step ' + (i + 1));
      } else {
        mid = document.createElement('span'); mid.className = 'rest'; mid.textContent = 'Pause';
      }
      const hz = document.createElement('input'); hz.type = 'number'; hz.min = 100; hz.max = 5000;
      hz.value = st[0] || ''; hz.disabled = !st[0]; hz.setAttribute('aria-label', 'Hz');
      hz.placeholder = st[0] ? 'Hz' : '—';
      const ms = document.createElement('input'); ms.type = 'number'; ms.min = 10; ms.max = 2000; ms.step = 10;
      ms.value = st[1]; ms.setAttribute('aria-label', 'Milliseconds');
      const x = document.createElement('button'); x.type = 'button'; x.className = 'play'; x.textContent = '×';
      x.setAttribute('aria-label', 'Remove step ' + (i + 1));
      if (st[0]) {
        mid.addEventListener('input', () => { st[0] = +mid.value; hz.value = mid.value; });
        hz.addEventListener('change', () => { st[0] = Math.max(100, Math.min(5000, +hz.value || 100)); mid.value = st[0]; });
      }
      ms.addEventListener('change', () => { st[1] = Math.max(10, Math.min(2000, +ms.value || 100)); });
      x.addEventListener('click', () => { steps.splice(i, 1); drawSteps(); });
      row.append(n, mid, hz, ms, x);
      list.append(row);
    });
  }
  function open(i) {
    editing = i;
    steps = i >= 0 ? sounds[i].steps.map(s => s.slice()) : [[1000, 200], [0, 100], [1500, 200]];
    name.value = i >= 0 ? sounds[i].name : '';
    msg.textContent = '';
    maker.hidden = false;
    drawSteps();
    name.focus();
  }
  let ctx = null;
  function playHere(st) {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    let t = ctx.currentTime + 0.05;
    st.forEach(([hz, ms]) => {
      if (hz) {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = wave; o.frequency.value = hz;
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.15, t + 0.005);
        g.gain.setValueAtTime(0.15, t + ms / 1000 - 0.005); g.gain.linearRampToValueAtTime(0, t + ms / 1000);
        o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + ms / 1000);
      }
      t += ms / 1000;
    });
  }
  async function store() {
    const ok = await save([['custom_sounds', JSON.stringify(sounds)]]);
    if (ok) location.reload();
  }
  document.getElementById('mk-new').addEventListener('click', () => open(-1));
  document.getElementById('mk-note').addEventListener('click', () => { steps.push([1000, 200]); drawSteps(); });
  document.getElementById('mk-rest').addEventListener('click', () => { steps.push([0, 100]); drawSteps(); });
  document.getElementById('mk-hear').addEventListener('click', () => playHere(steps));
  document.getElementById('mk-clock').addEventListener('click', () => onClock([['steps', JSON.stringify(steps)]]));
  document.getElementById('mk-cancel').addEventListener('click', () => { maker.hidden = true; });
  document.getElementById('mk-from').addEventListener('change', async ev => {
    if (!ev.target.value) return;
    try {
      steps = await (await fetch('/sounds/' + encodeURIComponent(ev.target.value) + '.json')).json();
      if (!name.value) name.value = 'My ' + ev.target.selectedOptions[0].textContent;
      drawSteps();
    } catch (e) {}
    ev.target.value = '';
  });
  document.getElementById('mk-save').addEventListener('click', () => {
    const nm = name.value.trim();
    if (!nm) { msg.textContent = 'Give it a name.'; name.focus(); return; }
    if (!steps.some(s => s[0])) { msg.textContent = 'Add at least one note.'; return; }
    const total = steps.reduce((t, s) => t + s[1], 0);
    if (total > 15000) { msg.textContent = 'Keep it under 15 seconds.'; return; }
    if (editing >= 0) sounds[editing] = {name: nm, steps}; else sounds.push({name: nm, steps});
    store();
  });
  drawMine();
}

// One network open at a time; its password box gets the cursor.
document.querySelectorAll('details.net').forEach(d => d.addEventListener('toggle', () => {
  if (!d.open) return;
  document.querySelectorAll('details.net').forEach(o => { if (o !== d) o.open = false; });
  const box = d.querySelector('input:not([type=hidden])');
  if (box) box.focus();
}));
const wnow = document.getElementById('wifi-now');
if (wnow) setInterval(() => poll('/wifi', w => {
  wnow.textContent = w.text;
  document.getElementById('wifi-dot').className = 'dot ' + w.state;
}), 3000);
</script>
</body></html>
"""


# How the glass looks for each backlight color, for the two kinds of
# character screen: dark letters on the lit color (positive), or letters lit
# in the color on black (negative). `lcd_look` in the settings file says which.
LOOKS = {
    'positive': {
        'off': {'bg': '#2b3034', 'on': '#16191c', 'off': '#2e3337'},
        'red': {'bg': '#e0453f', 'on': '#3a0d0b', 'off': '#d94039'},
        'green': {'bg': '#46c46c', 'on': '#0b2e16', 'off': '#41bb66'},
        'blue': {'bg': '#4f7fe6', 'on': '#0b1840', 'off': '#4a79de'},
        'yellow': {'bg': '#ecd04a', 'on': '#3d3205', 'off': '#e4c744'},
        'cyan': {'bg': '#45cbd3', 'on': '#08363a', 'off': '#40c2ca'},
        'magenta': {'bg': '#d354d6', 'on': '#3b0a3c', 'off': '#ca4ecd'},
        'white': {'bg': '#e4ecef', 'on': '#16202a', 'off': '#d9e2e6'},
        'warm': {'bg': '#f3c98a', 'on': '#3d2a0c', 'off': '#ebc083'},
        'orange': {'bg': '#f2893a', 'on': '#3d1a05', 'off': '#ea8135'},
        'purple': {'bg': '#8d63ee', 'on': '#1d0e45', 'off': '#865ce6'},
        'cycle': {'bg': '#e4ecef', 'on': '#16202a', 'off': '#d9e2e6'},
    },
    'negative': {
        'off': {'bg': '#0b0d0f', 'on': '#1d2124', 'off': '#101315'},
        'red': {'bg': '#0b0d0f', 'on': '#ff5a52', 'off': '#1a1112'},
        'green': {'bg': '#0b0d0f', 'on': '#5cf08a', 'off': '#101a13'},
        'blue': {'bg': '#0b0d0f', 'on': '#6f9cff', 'off': '#10131c'},
        'yellow': {'bg': '#0b0d0f', 'on': '#ffe066', 'off': '#1a1810'},
        'cyan': {'bg': '#0b0d0f', 'on': '#5fe8f0', 'off': '#0f191a'},
        'magenta': {'bg': '#0b0d0f', 'on': '#f070f3', 'off': '#1a101a'},
        'white': {'bg': '#0b0d0f', 'on': '#f2f6f8', 'off': '#16191c'},
        'warm': {'bg': '#0b0d0f', 'on': '#ffc884', 'off': '#1a1610'},
        'orange': {'bg': '#0b0d0f', 'on': '#ff9a4a', 'off': '#1a130e'},
        'purple': {'bg': '#0b0d0f', 'on': '#a985ff', 'off': '#14101c'},
        'cycle': {'bg': '#0b0d0f', 'on': '#f2f6f8', 'off': '#16191c'},
    },
}

CANVAS = (10 * 2 + 16 * 25 + 15 * 5, 10 * 2 + 2 * 40 + 5)     # PAD, cells, gaps

e = html.escape


def _ago(ts):
    if not ts:
        return 'never'
    m = int((time.time() - ts) // 60)
    if m < 2:
        return 'just now'
    if m < 120:
        return '%d minutes ago' % m
    return '%d hours ago' % (m // 60)


def _span(secs):
    if secs < 3600:
        return '%d minutes' % max(1, secs // 60)
    if secs < 2 * 86400:
        h = secs // 3600
        return '1 hour' if h == 1 else '%d hours' % h
    return '%d days' % (secs // 86400)


# --- what the box itself can say (read-only, as the weatherclock user) ------

def _wired(net='/sys/class/net'):
    try:
        names = sorted(os.listdir(net))
    except OSError:
        return None
    for n in names:
        if n.startswith('e') and not os.path.exists(os.path.join(net, n, 'wireless')):
            try:
                with open(os.path.join(net, n, 'carrier')) as f:
                    plugged = f.read().strip() == '1'
            except OSError:
                plugged = False                 # an interface that is down has no carrier to read
            addr = None
            if plugged:
                r = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'dev', n], capture_output=True, text=True)
                parts = r.stdout.split()
                if 'inet' in parts:
                    addr = parts[parts.index('inet') + 1].split('/')[0]
            return {'plugged': plugged, 'address': addr}
    return None


def system_facts():
    facts = {'name': socket.gethostname() + '.local'}
    try:
        with open('/proc/uptime') as f:
            facts['uptime'] = int(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    try:
        facts['battery_clock'] = rtc.board_status()['line']
    except Exception:                               # the page never fails over this line
        facts['battery_clock'] = 'Could not check'
    try:
        facts['wired'] = _wired()
    except OSError:
        facts['wired'] = None
    return facts


# --- the pieces of the page -------------------------------------------------

def _q(key, tip, mode='hint', title=None):
    """(marker, text below): Gantry's (?) and the panel it opens, the
    explanation shown under its setting (Help Text set to Always), or
    nothing (Off, or no explanation)."""
    if not tip or mode == 'off':
        return '', ''
    if mode == 'always':
        return '', '<div class="hlp">%s</div>' % e(tip)
    title = title or LABELS.get(key, key)
    return ('<span class="hlpwrap"><button type="button" class="hlpq" data-hlp-tip="hlp-%s" aria-expanded="false" '
            'aria-label="What is %s?">?</button><span class="hlptip" id="hlp-%s" hidden><b>%s</b> %s</span></span>'
            % (key, e(title), key, e(title), e(tip)), '')


def help_mode(current):
    return (current or {}).get('help_text') or 'hint'


def control(key, current):
    """The control for one setting: a switch, a segmented pick, color swatches
    or a menu, by what its choices are."""
    choices = [(v, label) for v, label in CHOICES[key]
               if not (v == 'feed' and not current.get('feed_url'))]   # only where install named a feed
    have = current.get(key)
    if key == 'forecast_days' and have is None:       # not picked yet: what show_forecast says
        have = 2 if current.get('show_forecast', True) else 0
    if key in SWITCH:
        on = have is True
        return ('<label class="sw"><input type="hidden" name="%s" value="False">'
                '<input type="checkbox" id="%s" name="%s" value="True"%s aria-label="%s"><span></span></label>'
                % (key, key, key, ' checked' if on else '', e(LABELS[key])))
    if key in SEGMENT or key in SWATCH:
        cls = 'swatch' if key in SWATCH else 'seg'
        parts = []
        for v, label in choices:
            val = '' if v is None else str(v)
            face = ('<span style="background:%s" title="%s"></span>' % (SWATCH[key][v], e(label))
                    if key in SWATCH else '<span>%s</span>' % e(label))
            parts.append('<label><input type="radio" name="%s" value="%s"%s aria-label="%s">%s</label>'
                         % (key, e(val), ' checked' if have == v else '', e(label), face))
        return '<span class="%s" role="radiogroup" aria-label="%s">%s</span>' % (cls, e(LABELS[key]), ''.join(parts))
    opts = []
    for v, label in choices:
        val = '' if v is None else str(v)
        opts.append('<option value="%s"%s>%s</option>' % (e(val), ' selected' if have == v else '', e(label)))
    return '<select id="%s" name="%s" aria-label="%s">%s</select>' % (key, key, e(LABELS[key]), ''.join(opts))


def field(key, current):
    ic, sub, tip = ROW.get(key, ('screen', '', ''))
    q, tipbox = _q(key, tip, help_mode(current))
    return ('<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div>%s</div>'
            '<span class="ctl">%s</span></div>%s'
            % (icon(ic), e(LABELS[key]), q, '<small>%s</small>' % e(sub) if sub else '',
               control(key, current), tipbox))


def card(heading, ic, body, side=''):
    return ('<div class="card"><div class="ch">%s%s%s</div>%s</div>'
            % (icon(ic), e(heading), '<span class="sp">%s</span>' % e(side) if side else '', body))


def auto(inner):
    """A form whose controls save on their own; Save for a browser with no script."""
    return '<form method="post" action="/" class="auto">%s</form>' % inner


TEST_TIP = ('Each button shows a pretend alert on the screen for 45 seconds, marked Test, with its color, '
            'effect and sound exactly as the real one would. Stop ends it.')


def test_row(current=None):
    """Test on the Clock: a pretend alert of each level on the real screen."""
    q, tipbox = _q('test_alert', TEST_TIP, help_mode(current), 'Test on the Clock')
    tiers = (('advisory', 'Advisory'), ('watch', 'Watch'), ('warning', 'Warning'), ('emergency', 'Emergency'))
    return ('<div class="row"><span class="ic">%s</span><div class="t"><div>Test on the Clock%s</div>'
            '<small>Shows as if it were real, for 45 seconds</small></div></div>%s'
            '<div class="buttons pad">%s<button type="button" data-test-stop>%sStop</button></div>'
            % (icon('eye'), q, tipbox,
               ''.join('<button type="button" data-test-alert="%s">%s</button>' % (t, e(name)) for t, name in tiers),
               icon('stop')))


SHOWN = (('white', 'White'), ('warm', 'Warm White'), ('green', 'Green'), ('blue', 'Blue'), ('purple', 'Purple'),
         ('red', 'Red'), ('orange', 'Orange'), ('yellow', 'Yellow'), ('cyan', 'Cyan'), ('magenta', 'Magenta'))


def tuner(current):
    """The Color Tuner: pick a color, and it shows on the clock while its
    red, green and blue are dragged until the screen matches this page's
    swatch; Save keeps the mix for that color alone."""
    look = LOOKS['positive']
    saved = light_mod.clean_mix(current.get('color_mix') or {}) or {}
    default = {k: [round(v * 100) for v in light_mod.RGB[k]] for k in light_mod.TUNABLE}
    q, tipbox = _q('color_tuner', 'Pick a color: it shows on the clock. Drag Red, Green and Blue until the screen '
                   'looks like the swatch here, then Save. Each color keeps its own mix; Reset puts the built-in '
                   'one back. The All Colors settings below shift every color at once.', help_mode(current),
                   'Color Tuner')
    chips = ''.join('<button type="button" data-tune="%s"><span class="chip" style="background:%s"></span>%s%s'
                    '</button>' % (k, look[k]['bg'], e(name), ' ✓' if k in saved else '') for k, name in SHOWN)
    sliders = ''.join('<label class="tn"><span>%s</span><input type="range" min="0" max="100" step="1" '
                      'data-ch="%d" aria-label="%s"><output>0</output></label>' % (n, i, n)
                      for i, n in enumerate(('Red', 'Green', 'Blue')))
    return ('<div class="row"><span class="ic">%s</span><div class="t"><div>Tune a Color%s</div>'
            '<small>Shows on the clock while you adjust it</small></div></div>%s'
            '<div class="buttons pad" id="tune-chips">%s</div>'
            '<div class="tuner" id="tuner" hidden data-saved="%s" data-default="%s">'
            '<div class="tn-head"><span class="tn-swatch" id="tn-swatch"></span><div><b id="tn-name"></b>'
            '<small>Match the clock to this swatch</small></div></div>%s'
            '<div class="buttons"><button type="button" class="pri" id="tn-save">Save Color</button>'
            '<button type="button" id="tn-reset">Reset</button><button type="button" id="tn-done">Done</button></div>'
            '</div>'
            % (icon('look'), q, tipbox, chips, e(json.dumps(saved)), e(json.dumps(default)), sliders))


def cards(tab, current):
    out = []
    for t, heading, ic, keys in CARDS:
        if t != tab:
            continue
        keys = [k for k in keys if k != 'color_lights' or current.get('lights_url')]   # only with Home Lights
        body = ''.join(field(k, current) for k in keys) + '<button class="save" type="submit">Save</button>'
        if heading in ('Alert Colors', 'Alerts'):
            body += test_row(current)
        if heading == 'Color Tuner':
            body = tuner(current) + body
        out.append(card(heading, ic, body))
    return auto(''.join(out))


def town_html(current):
    loc = current.get('location')
    if not loc:
        return 'Not set yet. Search for your town, then pick it.'
    return '<b>%s</b>' % e(loc['label'])


def matches_html(find, results, error=None):
    if not find:
        return ''
    if error:
        return '<div class="place"><span>Could not search right now: %s</span></div>' % e(error)
    if not results:
        return '<div class="place">No town called &ldquo;%s&rdquo;.</div>' % e(find)
    out = []
    for r in results:
        hidden = ''.join('<input type="hidden" name="%s" value="%s">' % (k, e(str(r[k])))
                         for k in ('name', 'label', 'latitude', 'longitude', 'country_code', 'timezone'))
        out.append('<form method="post" action="/place" class="place"><span>%s</span>%s'
                   '<button type="submit">Use This</button></form>' % (e(r['label']), hidden))
    return ''.join(out)


def source_card(current, wx):
    have = current.get('weather_source') or 'auto'
    offered = list(SOURCES)
    if current.get('feed_url'):
        host = urllib.parse.urlparse(current['feed_url']).hostname or 'Station feed'
        offered.insert(1, ('feed', host, 'Station feed'))
    opts = ''.join('<label class="opt"><input type="radio" name="weather_source" value="%s"%s>'
                   '<span class="rd"></span><span><b>%s</b><small>%s</small></span></label>'
                   % (v, ' checked' if have == v else '', e(name), e(sub)) for v, name, sub in offered)
    host = current.get('davis_host') or ''
    wll = ('<div class="panel" data-for="davis_wll"%s>'
           '<div class="l"><input id="davis_host" name="davis_host" value="%s" placeholder="Address, like 192.168.1.50" '
           'aria-label="WeatherLink Live address" maxlength="63" autocomplete="off" autocapitalize="off" '
           'spellcheck="false">'
           '<button type="button" id="davis-find">%sFind on Network</button></div>'
           '<div class="found" id="davis-found"></div>%s</div>'
           % ('' if have == 'davis_wll' else ' hidden', e(host), icon('search'), field('davis_live', current)))
    saved_key = bool(current.get('davis_key'))
    saved_secret = bool(current.get('davis_secret'))
    q, tipbox = _q('davis_cloud', 'Make an API key at weatherlink.com, under Account. The secret is kept on '
                                  'the clock and never shown again.', help_mode(current), 'WeatherLink.com')
    cloud = ('<div class="panel" data-for="davis_cloud"%s><form method="post" action="/davis/cloud" class="cloudf">'
             '<div class="l"><input name="davis_key" placeholder="%s" aria-label="API key" maxlength="128" '
             'autocomplete="off" spellcheck="false">%s</div>%s'
             '<div class="l"><input type="password" name="davis_secret" placeholder="%s" aria-label="API secret" '
             'maxlength="128" autocomplete="new-password"></div>'
             '<div class="l"><input name="davis_station" value="%s" placeholder="Station ID (optional)" '
             'aria-label="Station ID" maxlength="64" autocomplete="off"></div>'
             '<div class="buttons"><button class="pri" name="action" value="save">Save</button>%s</div></form></div>'
             % ('' if have == 'davis_cloud' else ' hidden',
                'API key · saved' if saved_key else 'API key', q, tipbox,
                'API secret · saved' if saved_secret else 'API secret',
                e(current.get('davis_station') or ''),
                '<button class="danger" name="action" value="remove">Remove Key</button>'
                if saved_key or saved_secret else ''))
    status = ('<div class="status"><span class="dot %s" id="wx-dot2"></span><span id="wx-now">%s</span></div>'
              % (e(wx.get('state', '')), e(wx.get('text', ''))))
    body = (auto('<div class="opts">%s</div>%s<button class="save" type="submit">Save</button>' % (opts, wll))
            + cloud + status)
    return card('Source', 'radio', body)


def readings_card(current):
    on = readings.order(current)
    keys = on + [k for k in readings.READINGS if k not in on]
    rows = []
    for k in keys:
        ic, name, sub, unit = READING_ROWS[k]
        unit_ctl = control(unit, current) if unit else ''
        rows.append('<div class="row" data-key="%s"><span class="grip" tabindex="0" role="button" '
                    'aria-label="Move %s, use the arrow keys">%s</span><span class="ic">%s</span>'
                    '<div class="t"><div>%s</div>%s</div><span class="ctl">%s'
                    '<label class="sw"><input type="checkbox" class="rd-on" data-local%s aria-label="Show %s">'
                    '<span></span></label></span></div>'
                    % (k, e(name), icon('grip'), icon(ic), e(name), '<small>%s</small>' % e(sub) if sub else '',
                       unit_ctl, ' checked' if k in on else '', e(name)))
    return card('Readings', 'list', auto('<div id="readings">%s</div>' % ''.join(rows)), 'Drag to reorder')


def style_card(current):
    have = current.get('weather_style') or 'pairs'
    pictures = style_pictures(current)
    opts = ''.join('<label class="opt"><input type="radio" name="weather_style" value="%s"%s>'
                   '<canvas class="mini" width="%d" height="%d" data-codes="%s" role="img" aria-label="%s"></canvas>'
                   '<b>%s</b></label>'
                   % (v, ' checked' if have == v else '', CANVAS[0], CANVAS[1],
                      e(json.dumps(lcd_codes(*pictures[v]))),
                      e(' / '.join(pictures[v])), e(label))
                   for v, label in CHOICES['weather_style'])
    body = ('<div class="opts styles">%s</div>%s%s%s<button class="save" type="submit">Save</button>'
            % (opts, field('weather_seconds', current), field('temp_decimals', current),
               field('station_warnings', current)))
    return card(LABELS['weather_style'], 'screen', auto(body))


def weather_tab(current, find, results, error, wx):
    town = card('Your Town', 'pin',
                '<div class="status"><span>%s</span></div>'
                '<form method="get" action="/" class="town">'
                '<input name="find" value="%s" placeholder="Town or ZIP code" aria-label="Town or ZIP code" '
                'maxlength="80"><button type="submit">%sSearch</button></form>%s'
                % (town_html(current), e(find), icon('search'), matches_html(find, results, error)),
                'Forecast, sunrise and alerts')
    today = card('Today', 'hilo', '<div id="charts" class="charts"></div><div id="records"></div>',
                 'Last 24 hours')
    return (source_card(current, wx) + today + town + readings_card(current) + style_card(current)
            + cards('weather', current)
            + '<p class="note">Weather from <a href="https://www.weather.gov/">the National Weather Service</a>, '
              '<a href="https://open-meteo.com/">Open-Meteo.com</a> (CC BY 4.0) and Davis WeatherLink. '
              'Town search by Open-Meteo, using <a href="https://www.geonames.org/">GeoNames</a>.</p>')


def wifi_words(st):
    """One sentence for where Wi-Fi stands. Never carries a password: the
    status file has none to carry."""
    text = _wifi_words(st)
    n = (st or {}).get('resets') or 0
    if n and (st or {}).get('state') != 'connected':
        text += ' Adapter reset %d time%s so far.' % (n, '' if n == 1 else 's')
    return text


def _wifi_words(st):
    if st is None:
        return 'Wi-Fi setup is not running yet.'
    if not st.get('adapter'):
        return 'No Wi-Fi adapter is plugged in.'
    name = st.get('saved') or ''
    state = st.get('state')
    if state == 'connected':
        how = wifimod.strength(st.get('signal'))
        return 'Connected to %s%s. Address %s.' % (name, ' (%s signal)' % how if how else '',
                                                  st.get('address') or 'not yet')
    if state == 'connecting':
        return 'Connecting to %s…' % name
    if state == 'wrong_password':
        return '%s turned down the password. Check it and try again.' % name
    if state == 'not_found':
        return 'Can\'t find %s. Check the name, and that the clock is in range.' % name
    return 'Not set up. Pick a network below.'


def bars(signal):
    n = 0 if signal is None else 4 if signal >= -55 else 3 if signal >= -67 else 2 if signal >= -75 else 1
    return ('<span class="bars" aria-hidden="true">%s</span>'
            % ''.join('<i class="%s" style="height:%dpx"></i>' % ('f' if k < n else '', 4 + 3 * k)
                      for k in range(4)))


def network_tab(st, wired, note=''):
    state = st.get('state', 'none') if st and st.get('adapter') else 'none'
    rows = ['<div class="status"><span class="dot %s" id="wifi-dot"></span><b id="wifi-now">%s</b></div>'
            % (e(state), e(wifi_words(st)))]
    if note:
        rows.append(note)
    if st and st.get('adapter'):
        nets = sorted(st.get('networks') or [], key=lambda n: n['ssid'] != st.get('saved'))  # yours first
        for n in nets:
            here = n['ssid'] == st.get('saved')
            secure = n.get('secure')
            inner = ('<span class="tick">%s</span><span class="name">%s</span><span class="lock">%s</span>%s'
                     % (icon('check') if here else '', e(n['ssid']), '🔒' if secure else '', bars(n.get('signal'))))
            hidden = '<input type="hidden" name="ssid" value="%s">' % e(n['ssid'])
            if here:
                rows.append('<div class="net"><div class="line">%s</div></div>' % inner)
                continue
            if secure:
                body = ('<form method="post" action="/wifi">%s'
                        '<input type="password" name="password" maxlength="64" autocomplete="off" '
                        'placeholder="Password for %s" aria-label="Password for %s">'
                        '<span><button class="pri" name="action" value="connect">Connect</button></span></form>'
                        % (hidden, e(n['ssid']), e(n['ssid'])))
            else:
                body = ('<form method="post" action="/wifi">%s<input type="hidden" name="password" value="">'
                        '<span><button class="pri" name="action" value="connect">Join This Open Network</button>'
                        '</span></form>' % hidden)
            rows.append('<details class="net"><summary>%s</summary>%s</details>' % (inner, body))
        rows.append('<details class="net other"><summary><span class="tick"></span>'
                    '<span class="name">Other Network…</span></summary>'
                    '<form method="post" action="/wifi"><input type="hidden" name="ssid" value="">'
                    '<input name="other" maxlength="32" autocomplete="off" autocapitalize="off" '
                    'spellcheck="false" placeholder="Network name" aria-label="Network name">'
                    '<input type="password" name="password" maxlength="64" autocomplete="off" '
                    'placeholder="Password (empty for an open network)" aria-label="Password">'
                    '<span><button class="pri" name="action" value="connect">Connect</button></span></form></details>')
    side = st.get('saved') if st and st.get('saved') else ''
    parts = [card('Wi-Fi', 'network', ''.join(rows), side)]
    if st and st.get('adapter'):
        forget = ('<button name="action" value="forget">Forget %s</button>' % e(st['saved'])
                  if st.get('saved') else '')
        parts.append('<form method="post" action="/wifi" class="buttons">'
                     '<button name="action" value="scan">%sLook Again</button>%s</form>' % (icon('search'), forget))
    if wired is not None:
        if wired.get('plugged'):
            how = 'Plugged in' + (' · %s' % wired['address'] if wired.get('address') else '')
        else:
            how = 'Unplugged'
        parts.append(card('Cable', 'cable', '<div class="kv"><span>Network cable</span><span>%s</span></div>' % e(how)))
    parts.append('<p class="note">With both plugged in, the clock uses the cable.</p>')
    return ''.join(parts)


def system_tab(current, status, facts, can_restart):
    rows = [('tag', 'Name', facts.get('name'))]
    if facts.get('battery_clock'):
        rows.append(('battery', 'Battery clock', facts['battery_clock']))
    if facts.get('uptime') is not None:
        rows.append(('clock', 'Running for', _span(facts['uptime'])))
    parts = [card('This Clock', 'system', ''.join('<div class="kv"><span>%s%s</span><span>%s</span></div>'
                                                   % (icon(i), e(k), e(v or '')) for i, k, v in rows)),
             auto(card('This Page', 'screen', field('help_text', current)
                       + '<button class="save" type="submit">Save</button>'))]
    latest = (status or {}).get('latest')
    line = ''
    if status is not None:
        if latest and newer(latest):
            line = 'Version %s is out' % latest
        elif status.get('checked_at'):
            line = 'Up to date'
        if status.get('checked_at'):
            line += (' · ' if line else '') + 'checked %s' % _ago(status.get('checked_at'))
    body = ('<div class="kv"><span>%sVersion %s</span><span>%s</span></div>%s'
            % (icon('download'), e(__version__), e(line), field('updates', current)))
    if status and status.get('installing'):
        body += '<div class="warn">Updating now. The screen will blink when it restarts.</div>'
    if status and status.get('error'):
        body += '<div class="warn">%s</div>' % e(status['error'])
    parts.append(card('Version', 'download', auto(body + '<button class="save" type="submit">Save</button>')))
    buttons = []
    if status is not None:
        buttons.append('<form method="post" action="/update"><button name="action" value="check">Check Now</button></form>')
        if latest and newer(latest):
            buttons.append('<form method="post" action="/update"><button class="pri" name="action" value="install">'
                           'Update to %s</button></form>' % e(latest))
    if can_restart:
        buttons.append('<form method="post" action="/restart"><button>%sRestart clock</button></form>'
                       % icon('restart'))
    if buttons:
        parts.append('<div class="buttons">%s</div>' % ''.join(buttons))
    q, tipbox = _q('backup', BACKUP_TIP, help_mode(current), 'Backup')
    parts.append(card('Backup', 'download',
                      '<div class="row"><span class="ic">%s</span><div class="t"><div>All Settings%s</div>'
                      '<small>Wording, pictures, colors, alarms and the rest, in one file</small></div></div>%s'
                      '<div class="buttons pad"><a class="btn pri" href="/backup" download>Download Backup</a>'
                      '<button type="button" id="bk-restore">Restore From a Backup</button>'
                      '<input type="file" id="bk-file" accept=".json,application/json" hidden></div>'
                      '<p class="wd-msg" id="bk-msg" role="status"></p><script>%s</script>'
                      % (icon('download'), q, tipbox, BACKUP_JS)))
    return ''.join(parts)


def sound_picker(key, current, use='alerts'):
    """A sound for `key`: every sound, each with a button that plays it here
    in the browser as the clock's speaker would, and one that plays it on the
    clock, both on the speaker `use` plays through (the alerts' or the
    alarm's)."""
    have = current.get(key)
    rows = []
    for sid, name in sound.choices(current.get('custom_sounds')):
        rows.append('<label class="snd"><input type="radio" name="%s" value="%s"%s>'
                    '<span class="rd"></span><span class="nm">%s</span>'
                    '<button type="button" class="play" data-sound="%s" data-use="%s" aria-label="Play %s here" title="Play Here">%s'
                    '</button><button type="button" class="play onclock" data-clock="%s" data-use="%s" '
                    'aria-label="Play %s on the clock" title="Play on the Clock">%s</button></label>'
                    % (key, e(sid), ' checked' if have == sid else '', e(name), e(sid), use, e(name), icon('play'),
                       e(sid), use, e(name), icon('sound')))
    return '<div class="sounds" role="radiogroup" aria-label="%s">%s</div>' % (e(LABELS[key]), ''.join(rows))


TESTER_TIP = ('Plays short test sounds on the clock so you can hear where its speaker is loudest. Nothing '
              'here is saved. A pin speaker plays every wave as a square wave. Each wave '
              'is held to the same power as a sine wave, so the loudest wave at a volume is the one that suits '
              'the speaker best, not the one that draws the most from the amp. Step Through plays a beep at each '
              'pitch and shows which one is playing; tap a pitch afterward to hear it again. No test sound '
              'lasts longer than 3 seconds of tone, to keep the board and speaker cool.')

GAIN_ROWS = (('Not connected (as wired now)', '9 dB'), ('GND', '12 dB'), ('100k resistor to GND', '15 dB'),
             ('VIN', '6 dB'), ('100k resistor to VIN', '3 dB'))


PICTURES_TIP = ('The screen holds 8 pictures at a time, and the big digits or the weather pictures already '
                'use some. A picture in a phrase takes a free one while that phrase is up; with none free it '
                'shows as a blank. Changing a built-in picture changes it everywhere it shows: the alarm\'s bell, '
                'the weather pictures, the Network screen. The animated sound waves, the signal bars and the '
                'big digits are drawn by the clock and are not here.')

BACKUP_TIP = ('Download Backup saves every setting changed on this page to a file. Restore From a Backup puts '
              'them back, here or on another clock. The WeatherLink.com key and secret are left out of the file: '
              'type them again after restoring.')

BACKUP_JS = r"""
(function () {
  var pick = document.getElementById("bk-file"), msg = document.getElementById("bk-msg");
  if (!pick) return;
  document.getElementById("bk-restore").addEventListener("click", function () { pick.click(); });
  pick.addEventListener("change", function () {
    var f = pick.files[0];
    if (!f) return;
    var read = new FileReader();
    read.onload = function () {
      fetch("/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: read.result })
        .then(function (r) { return r.json(); })
        .then(function (j) {
          if (j.error) { msg.textContent = j.error; return; }
          msg.textContent = "Restored " + j.restored + " settings. Reloading.";
          setTimeout(function () { location.reload(); }, 1200);
        })
        .catch(function () { msg.textContent = "Could not restore. Try again."; });
    };
    read.readAsText(f);
    pick.value = "";
  });
})();
"""

TIMER_TIP = ('While it runs, the clock shows the time of day above and the time left below, beside an '
             'hourglass; a weather warning still comes first. When it runs out the clock rings with the alarm\'s sound for a minute, and any button '
             'stops it. Set the extra button\'s press or hold to Timer Start/Stop to start one from the clock: '
             'it runs for Button Starts.')

TIMER_JS = r"""
(function () {
  var left = document.getElementById("tm-left"), mins = document.getElementById("tm-min");
  if (!left) return;
  var ends = null;
  function show() {
    if (ends === null) { left.textContent = "Not running"; return; }
    var s = Math.max(0, Math.round((ends - Date.now()) / 1000));
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = s % 60;
    left.textContent = (s ? (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(r).padStart(2, "0") + " left" : "Time's up");
  }
  function adopt(j) { ends = j.left == null ? null : Date.now() + j.left * 1000; show(); }
  function send(data) {
    fetch("/timer", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data).toString() }).then(function (r) { return r.json(); }).then(adopt);
  }
  document.getElementById("tm-start").addEventListener("click", function () { send([["minutes", mins.value]]); });
  document.getElementById("tm-cancel").addEventListener("click", function () { send([["action", "cancel"]]); });
  document.querySelectorAll("[data-timer]").forEach(function (b) {
    b.addEventListener("click", function () { mins.value = b.getAttribute("data-timer"); send([["minutes", mins.value]]); });
  });
  function sync() { fetch("/timer", { cache: "no-store" }).then(function (r) { return r.json(); }).then(adopt).catch(function () {}); }
  sync(); setInterval(sync, 5000); setInterval(show, 1000);
})();
"""

WORD_SAMPLE = {'n': '12', 'time': '6:39 AM', 't': '28°F', 'hi': '52°', 'lo': '35°', 'event': 'Tornado Warning'}

WORDS_TIP = ('Type your own wording over any phrase; an empty box keeps the original. Words in curly '
             'brackets, like {time}, are where the clock puts a value: move them anywhere in the phrase. '
             'The count shows how long the phrase is with a sample value, against the screen\'s 16 '
             'characters. The screen has no accented letters, so é shows as ?. Alert names such as Tornado '
             'Warning come from the weather service and cannot be changed here.')

WORDS_JS = r"""
(function () {
  var root = document.getElementById("words");
  if (!root) return;
  var OK = /^[\x20-\x7d\u00b0\u2588\u00b7]*$/;
  var SAMPLE = JSON.parse(root.getAttribute("data-sample"));
  var PICS = JSON.parse(root.getAttribute("data-pics"));
  function isPic(k) { return PICS.some(function (p) { return p.name === k; }); }
  var msg = document.getElementById("wd-msg"), name = document.getElementById("wd-name");
  var boxes = Array.prototype.slice.call(root.querySelectorAll("input[data-w]"));
  function shown(t) {
    return t.replace(/\{(\w+)\}/g, function (m, k) { return SAMPLE[k] !== undefined ? SAMPLE[k] : isPic(k) ? "#" : ""; });
  }
  function check(box) {
    var row = box.closest(".wd"), text = box.value || box.placeholder, out = row.querySelector(".wd-n");
    var have = (row.getAttribute("data-fields") || "").split(",");
    var odd = (box.value.match(/\{(\w+)\}/g) || []).filter(function (m) {
      var k = m.slice(1, -1); return have.indexOf(k) < 0 && !isPic(k);
    });
    var bad = !OK.test(box.value.replace(/\{\w+\}/g, ""));
    var n = shown(text).length;
    out.textContent = bad ? "Shows ?" : odd.length ? "Unknown " + odd[0] : n + "/16";
    out.className = "wd-n" + (bad || odd.length ? " bad" : n > 16 ? " over" : "");
    row.classList.toggle("changed", box.value !== "");
  }
  var last = null;
  var glass = document.getElementById("wd-glass"), pvNote = document.getElementById("wd-pv-note");
  function codesFor(text, slots, glyphs) {
    var out = [];
    text.replace(/\{(\w+)\}|[\s\S]/g, function (m, k) {
      if (k !== undefined) {
        if (SAMPLE[k] !== undefined) { SAMPLE[k].split("").forEach(function (c) { out.push(codeOf(c)); }); return m; }
        var p = PICS.filter(function (q) { return q.name === k; })[0];
        if (!p) return m;
        if (slots[k] === undefined && glyphs.length < 8) { slots[k] = glyphs.length; glyphs.push(p.rows); }
        out.push(slots[k] !== undefined ? slots[k] : 32);
        return m;
      }
      out.push(codeOf(m));
      return m;
    });
    return out;
  }
  function codeOf(c) {
    if (c === "\u00b0") return 223;
    if (c === "\u2588") return 255;
    if (c === "\u00b7") return 165;
    if (c === "\u2192") return 126;
    var o = c.charCodeAt(0);
    return o >= 32 && o < 126 ? o : 63;
  }
  function centered(codes) {
    codes = codes.slice(0, 16);
    var left = Math.floor((16 - codes.length) / 2), row = [];
    for (var i = 0; i < 16; i++) row.push(i >= left && i - left < codes.length ? codes[i - left] : 32);
    return row;
  }
  function preview(box) {
    if (typeof paint !== "function" || !glass) return;
    var text = box.value || box.placeholder, slots = {}, glyphs = [];
    var top = codesFor(text, slots, glyphs);
    var bottom = [];
    while (glyphs.length < 8) glyphs.push([0, 0, 0, 0, 0, 0, 0, 0]);
    paint(glass, [centered(top), centered(bottom)], glyphs, typeof state === "object" && state.color && state.color !== "off" ? state.color : "white");
    pvNote.textContent = top.length > 16 ? "Longer than the screen: it scrolls, or is cut where it cannot" : "As the clock shows it, with sample values";
  }
  boxes.forEach(function (box) {
    check(box);
    box.addEventListener("focus", function () { last = box; preview(box); });
    box.addEventListener("input", function () { check(box); preview(box); });
    box.closest(".wd").querySelector(".wd-reset").addEventListener("click", function () {
      box.value = ""; check(box); box.focus();
    });
  });
  function gather() {
    var out = {};
    boxes.forEach(function (box) {
      if (box.value !== "" && box.value !== box.placeholder) out[box.getAttribute("data-w")] = box.value;
    });
    return out;
  }
  function say(text) { msg.textContent = text; }
  document.getElementById("wd-save").addEventListener("click", function () {
    var body = "words=" + encodeURIComponent(JSON.stringify(gather())) + "&language=" + encodeURIComponent(name.value);
    if (pendingPics) body += "&pictures=" + encodeURIComponent(JSON.stringify(pendingPics));
    fetch("/words", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: body })
      .then(function (r) { return r.json(); })
      .then(function (j) { say(j.error ? j.error : "Saved. " + j.changed + (j.changed === 1 ? " phrase" : " phrases") + " in your own words."); })
      .catch(function () { say("Could not save. Try again."); });
  });
  document.getElementById("wd-export").addEventListener("click", function () {
    var file = { format: "weather-clock-words", version: 1, language: name.value, words: gather(), pictures: ownPics() };
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(file, null, 2)], { type: "application/json" }));
    a.download = "weather-clock-words" + (name.value ? "-" + name.value.replace(/[^\w-]+/g, "-") : "") + ".json";
    document.body.appendChild(a); a.click(); a.remove();
  });
  var pick = document.getElementById("wd-file");
  document.getElementById("wd-import").addEventListener("click", function () { pick.click(); });
  pick.addEventListener("change", function () {
    var f = pick.files[0];
    if (!f) return;
    var read = new FileReader();
    read.onload = function () {
      var file;
      try { file = JSON.parse(read.result); } catch (e) { file = null; }
      if (!file || file.format !== "weather-clock-words" || typeof file.words !== "object") {
        say("That is not a weather clock language file."); return;
      }
      var n = 0;
      boxes.forEach(function (box) {
        var k = box.getAttribute("data-w");
        box.value = typeof file.words[k] === "string" ? file.words[k] : "";
        if (box.value) n++;
        check(box);
      });
      name.value = file.language || "";
      if (file.pictures && typeof file.pictures === "object") {
        pendingPics = file.pictures;
        PICS = PICS.filter(function (p) { return p.builtin; }).map(function (p) {
          var r = file.pictures[p.name]; return Object.assign({}, p, { rows: r || p.original, changed: !!r });
        });
        Object.keys(file.pictures).forEach(function (k) {
          if (!isPic(k)) PICS.push({ name: k, label: k, rows: file.pictures[k], builtin: false, changed: false });
        });
        drawPics();
      }
      say("Loaded " + n + " phrases. Press Save to use them.");
    };
    read.readAsText(f);
    pick.value = "";
  });
  document.getElementById("wd-resetall").addEventListener("click", function () {
    boxes.forEach(function (box) { box.value = ""; check(box); });
    say("Every phrase is back to the original. Press Save to use it.");
  });
  // --- pictures -------------------------------------------------------------
  var pendingPics = null;
  function ownPics() {
    var out = {};
    PICS.forEach(function (p) { if (!p.builtin || p.changed) out[p.name] = p.rows; });
    return out;
  }
  function dots(rows, cls) {
    var s = '<svg class="' + cls + '" viewBox="0 0 29 47" aria-hidden="true">';
    for (var y = 0; y < 8; y++) for (var x = 0; x < 5; x++) {
      var on = (rows[y] >> (4 - x)) & 1;
      s += '<rect x="' + (x * 6) + '" y="' + (y * 6) + '" width="5" height="5" rx="1" class="' + (on ? "on" : "off") + '"/>';
    }
    return s + "</svg>";
  }
  var list = document.getElementById("pic-list"), chips = document.getElementById("pic-insert");
  var ed = document.getElementById("pic-ed"), grid = document.getElementById("pic-grid");
  var title = document.getElementById("pic-title"), pname = document.getElementById("pic-name");
  var pmsg = document.getElementById("pic-msg"), editing = null, rows = [0, 0, 0, 0, 0, 0, 0, 0];
  function drawPics() {
    list.innerHTML = ""; chips.innerHTML = "";
    PICS.forEach(function (p) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "pic"; b.title = p.label;
      b.innerHTML = dots(p.rows, "pic-dots") + "<span>" + p.label.replace(/[<&]/g, "") + (p.changed ? " *" : "") + "</span>";
      b.addEventListener("click", function () { open(p); });
      list.appendChild(b);
      var c = document.createElement("button");
      c.type = "button"; c.className = "pic-chip"; c.title = "Insert {" + p.name + "}";
      c.setAttribute("aria-label", "Insert " + p.label);
      c.innerHTML = dots(p.rows, "pic-dots sm");
      c.addEventListener("mousedown", function (ev) { ev.preventDefault(); });
      c.addEventListener("click", function () {
        if (!last) { say("Click a phrase box first, then the picture."); return; }
        var at = last.selectionStart == null ? last.value.length : last.selectionStart;
        var start = last.value || "";
        if (!start) start = last.placeholder, at = start.length;
        last.value = start.slice(0, at) + "{" + p.name + "}" + start.slice(last.selectionEnd == null ? at : Math.max(at, last.selectionEnd));
        check(last); preview(last); last.focus();
      });
      chips.appendChild(c);
    });
  }
  function drawGrid() {
    grid.innerHTML = "";
    for (var y = 0; y < 8; y++) for (var x = 0; x < 5; x++) (function (x, y) {
      var b = document.createElement("button");
      var on = (rows[y] >> (4 - x)) & 1;
      b.type = "button"; b.className = "px" + (on ? " on" : "");
      b.setAttribute("role", "checkbox"); b.setAttribute("aria-checked", on ? "true" : "false");
      b.setAttribute("aria-label", "Row " + (y + 1) + ", dot " + (x + 1));
      b.addEventListener("click", function () { rows[y] ^= 1 << (4 - x); drawGrid(); });
      grid.appendChild(b);
    })(x, y);
  }
  function open(p) {
    editing = p; rows = p ? p.rows.slice() : [0, 0, 0, 0, 0, 0, 0, 0];
    title.textContent = p ? p.label : "New Picture";
    pname.value = p ? p.name : ""; pname.disabled = !!p;
    document.getElementById("pic-reset").hidden = !(p && p.builtin);
    document.getElementById("pic-del").hidden = !(p && !p.builtin);
    pmsg.textContent = ""; ed.hidden = false; drawGrid();
    ed.scrollIntoView({ block: "nearest" });
  }
  function post(url, data) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data).toString() }).then(function (r) { return r.json(); });
  }
  function adopt(j) {
    if (j.error) { pmsg.textContent = j.error; return false; }
    PICS = j.pictures; pendingPics = null; drawPics(); return true;
  }
  document.getElementById("pic-new").addEventListener("click", function () { open(null); pname.focus(); });
  document.getElementById("pic-clear").addEventListener("click", function () { rows = [0, 0, 0, 0, 0, 0, 0, 0]; drawGrid(); });
  document.getElementById("pic-done").addEventListener("click", function () { ed.hidden = true; editing = null; });
  document.getElementById("pic-save").addEventListener("click", function () {
    var n = editing ? editing.name : pname.value.trim().toLowerCase();
    post("/pictures", [["name", n], ["rows", JSON.stringify(rows)], ["new", editing ? "" : "1"]]).then(function (j) {
      if (adopt(j)) { editing = PICS.filter(function (p) { return p.name === n; })[0]; open(editing); pmsg.textContent = "Saved. Use it in a phrase as {" + n + "}."; }
    });
  });
  document.getElementById("pic-reset").addEventListener("click", function () {
    if (!editing) return;
    rows = editing.original.slice(); drawGrid(); pmsg.textContent = "Back to the original. Press Save to keep it.";
  });
  document.getElementById("pic-del").addEventListener("click", function () {
    if (!editing) return;
    post("/pictures", [["name", editing.name], ["delete", "1"]]).then(function (j) {
      if (adopt(j)) { ed.hidden = true; editing = null; }
    });
  });
  document.getElementById("pic-show").addEventListener("click", function () {
    post("/test/picture", [["label", editing ? editing.label : (pname.value || "New Picture")], ["rows", JSON.stringify(rows)]])
      .then(function (j) { pmsg.textContent = j.error ? j.error : "On the clock for 10 seconds."; });
  });
  drawPics();

  var find = document.getElementById("wd-find");
  find.addEventListener("input", function () {
    var q = find.value.toLowerCase();
    root.querySelectorAll(".wd-group").forEach(function (g) {
      var any = false;
      g.querySelectorAll(".wd").forEach(function (row) {
        var box = row.querySelector("input");
        var hit = !q || (box.placeholder + " " + box.value).toLowerCase().indexOf(q) >= 0;
        row.hidden = !hit; any = any || hit;
      });
      g.hidden = !any;
    });
  });
})();
"""


def words_tab(current):
    """The Language tab: every phrase of words.CATALOG, a box each."""
    mine = words.clean(current.get('words'))
    q, tipbox = _q('words', WORDS_TIP, help_mode(current), 'Your Own Words')
    top = card('Language File', 'words',
               '<div class="wd-preview"><canvas id="wd-glass" width="%d" height="%d" role="img" '
               'aria-label="Preview"></canvas><small id="wd-pv-note">Click a phrase to see it on the screen</small></div>'
               % CANVAS +
               '<div class="row"><span class="ic">%s</span><div class="t"><div>Language Name%s</div>'
               '<small>Saved in the file you export</small></div><span class="ctl"><input type="text" id="wd-name" '
               'maxlength="40" value="%s" aria-label="Language name" placeholder="English"></span></div>%s'
               '<div class="row"><span class="ic">%s</span><div class="t"><div>Find a Phrase</div></div>'
               '<span class="ctl"><input type="text" id="wd-find" aria-label="Find a phrase" placeholder="Search">'
               '</span></div>'
               '<div class="buttons pad"><button type="button" class="pri" id="wd-save">Save</button>'
               '<button type="button" id="wd-export">Export Language File</button>'
               '<button type="button" id="wd-import">Import Language File</button>'
               '<button type="button" id="wd-resetall">Reset All</button>'
               '<input type="file" id="wd-file" accept=".json,application/json" hidden></div>'
               '<div class="row"><span class="ic">%s</span><div class="t"><div>Insert a Picture</div>'
               '<small>Click a phrase box, then a picture</small></div></div>'
               '<div class="pic-chips" id="pic-insert"></div>'
               '<p class="wd-msg" id="wd-msg" role="status"></p>'
               % (icon('tag'), q, e(str(current.get('words_language') or '')), tipbox, icon('search')
                  if 'search' in ICONS else icon('tag'), icon('screen')))
    pq, ptip = _q('pictures', PICTURES_TIP, help_mode(current), 'Pictures')
    pics = card('Pictures', 'screen',
                '<div class="row"><span class="ic">%s</span><div class="t"><div>The Screen\'s Pictures%s</div>'
                '<small>Click one to change it, or make your own</small></div>'
                '<span class="ctl"><button type="button" id="pic-new">New Picture</button></span></div>%s'
                '<div class="pic-list" id="pic-list"></div>'
                '<div class="pic-ed" id="pic-ed" hidden><div class="pic-head"><b id="pic-title"></b>'
                '<input type="text" id="pic-name" maxlength="12" placeholder="name, like cat" aria-label="Picture name">'
                '</div><div class="pic-grid" id="pic-grid" role="group" aria-label="Dots"></div>'
                '<div class="buttons"><button type="button" class="pri" id="pic-save">Save</button>'
                '<button type="button" id="pic-show">Show on Clock</button>'
                '<button type="button" id="pic-clear">Clear</button>'
                '<button type="button" id="pic-reset">Reset to Original</button>'
                '<button type="button" id="pic-del">Delete</button>'
                '<button type="button" id="pic-done">Done</button></div>'
                '<p class="wd-msg" id="pic-msg" role="status"></p></div>' % (icon('screen'), pq, ptip))
    top += pics
    groups = []
    for group, rows in words.CATALOG:
        body = []
        for key, default, note in rows:
            f = sorted(words.fields(default))
            sub = ' · '.join(x for x in (note, ' '.join('{%s}' % x for x in f)) if x)
            body.append('<div class="row wd" data-fields="%s"><div class="t"><div>%s</div>%s</div>'
                        '<span class="ctl"><input type="text" data-w="%s" maxlength="%d" value="%s" '
                        'placeholder="%s" aria-label="%s"><span class="wd-n"></span>'
                        '<button type="button" class="wd-reset" aria-label="Reset %s" title="Reset">&#8634;</button>'
                        '</span></div>'
                        % (','.join(f), e(default), '<small>%s</small>' % e(sub) if sub else '', key, words.MAX_LEN,
                           e(mine.get(key, '')), e(default), e(default), e(default)))
        groups.append('<div class="wd-group">%s</div>' % card(group, 'tag', ''.join(body)))
    return ('<div id="words" data-sample="%s" data-pics="%s">%s%s</div><script>%s</script>'
            % (e(json.dumps(WORD_SAMPLE)), e(json.dumps(pictures.catalog(current.get('pictures')))), top,
               ''.join(groups), WORDS_JS))


def tester(current):
    """The Sound Tester: tones, sweeps and steps on the clock's speaker at
    any volume, to find what the speaker in its case does best."""
    q, tipbox = _q('sound_tester', TESTER_TIP, help_mode(current), 'Sound Tester')

    def row(ic, label, ctl, sub='', mark=''):
        return ('<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div>%s</div>'
                '<span class="ctl">%s</span></div>' % (icon(ic), e(label), mark,
                                                       '<small>%s</small>' % e(sub) if sub else '', ctl))

    def seg(name, opts, have):
        return '<span class="seg">%s</span>' % ''.join(
            '<label><input type="radio" name="%s" value="%s"%s aria-label="%s"><span>%s</span></label>'
            % (name, v, ' checked' if v == have else '', e(n), e(n)) for v, n in opts)

    def hz(id_, value, label):
        return ('<input type="number" id="%s" min="%d" max="%d" step="1" value="%d" aria-label="%s" '
                'class="ts-num"><span class="unit">Hz</span>' % (id_, sound.TEST_HZ[0], sound.TEST_HZ[1], value,
                                                                  e(label)))

    alarm_own = (current.get('alarm_out') or 'same') != 'same'
    volume = int(current.get('sound_volume') or 100)
    lengths = ''.join('<option value="%g"%s>%g s</option>' % (v / 2, ' selected' if v == 3 else '', v / 2)
                      for v in range(1, 7))
    counts = ''.join('<option value="%d"%s>%d</option>' % (v, ' selected' if v == 12 else '', v)
                     for v in (4, 6, 8, 10, 12, 16))
    gain = ''.join('<tr><td>%s</td><td>%s</td></tr>' % (e(a), e(b)) for a, b in GAIN_ROWS)
    body = (
        ('<div>%s</div>' % row('sound', 'Play Through', '<select id="ts-use" aria-label="Play through">'
                                 '<option value="alerts">Alert Speaker</option><option value="alarm">Alarm Speaker'
                                 '</option></select>') if alarm_own else '')
        + row('list', 'Play', seg('ts-mode', sound.TEST_MODES, 'tone'), mark=q) + tipbox
        + row('note', 'Wave', seg('ts-wave', sound.TEST_WAVES, 'sine'))
        + '<div data-ts="tone">%s</div>' % row(
            'gauge', 'Pitch', '<input type="range" id="ts-hz-r" min="0" max="1000" step="1" aria-label="Pitch" '
            'class="ts-range">' + hz('ts-hz', 1000, 'Pitch in hertz'))
        + '<div data-ts="sweep steps" hidden>%s%s</div>' % (row('gauge', 'From', hz('ts-from', 200, 'From, in hertz')),
                                                             row('gauge', 'To', hz('ts-to', 6000, 'To, in hertz')))
        + '<div data-ts="steps" hidden>%s</div>' % row('list', 'Steps', '<select id="ts-steps" aria-label="Steps">'
                                                       '%s</select>' % counts, 'A beep at each pitch')
        + '<div data-ts="tone sweep">%s%s</div>' % (
            row('clock', 'Length', '<select id="ts-seconds" aria-label="Length">%s</select>' % lengths),
            row('radio', 'Bursts', '<label class="sw"><input type="checkbox" id="ts-bursts" aria-label="Bursts">'
                '<span></span></label>', 'On and off every %d ms instead of steady' % sound.BURST_MS))
        + row('sound', 'Volume', '<input type="range" id="ts-vol" min="1" max="100" step="1" value="%d" '
              'aria-label="Volume" class="ts-range"><output id="ts-vol-o" class="ts-out">%d%%</output>'
              % (volume, volume), 'Amp maximum: %d%%' % sound.I2S_MAX_VOLUME)
        + '<div class="buttons pad"><button type="button" class="pri" id="ts-play">%sPlay on Clock</button>'
          '<button type="button" id="ts-stop">%sStop</button></div>' % (icon('play'), icon('stop'))
        + '<div class="ts-now" id="ts-now" aria-live="polite"></div>'
        + '<div class="buttons pad" id="ts-chips"></div>'
        + '<details class="ts-gain"><summary>Amp Gain Wiring</summary><p>The MAX98357A amp\'s gain is set by '
          'where its GAIN pin is wired, not in software. More gain is louder, and draws more from the board: '
          'if you raise it, keep the volume lower.</p><table><thead><tr><th>GAIN pin wired to</th><th>Gain</th>'
          '</tr></thead><tbody>%s</tbody></table></details>' % gain)
    return card('Sound Tester', 'gauge', body, 'Plays on the clock')


TUNING_TIP = ('Small speakers buzz or rattle on a few notes. Low Cut takes away the low notes a small speaker '
              'cannot play, which is the most common cause. Find the Rattle plays tones one at a time and adds '
              'a narrow cut at each pitch you mark as buzzing. Rattle Guard holds back the loudest moments of a '
              'sound. A tuned sound is never louder at its peak than without tuning. Works on the speaker amp '
              'or a USB sound card, not a buzzer on a pin.')
FIND_TIP = ('Tones play one at a time, low to high, at the clock\'s volume and without tuning, so you hear the '
            'speaker as it is. Answer Clean or Buzzes for each. The clock then plays closer pitches around each '
            'tone that buzzed, to find the exact spot. When everything from the lowest tone up buzzes, it '
            'suggests a Low Cut instead.')

TUNING_JS = r"""
(function () {
  var box = document.getElementById("tuning");
  if (!box) return;
  var $ = function (id) { return document.getElementById(id); };
  var LC = JSON.parse(box.dataset.lowcuts), TONES = JSON.parse(box.dataset.tones);
  var saved = JSON.parse(box.dataset.tuning), t = JSON.parse(box.dataset.tuning);
  function post(url, data) {
    return fetch(url, {method: "POST", headers: {"Content-Type": "application/x-www-form-urlencoded"},
      body: new URLSearchParams(data).toString()}).then(function (r) {
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || "Not sent"); return j; });
      });
  }
  function note(ok, text) { if (window.toast) window.toast(ok, text); }
  function fail(e) { note(false, e.message || "Not sent"); }

  // FILTERS: the same filters as tuning.py (the Audio EQ Cookbook), for the curve.
  var Q = {narrow: 6, medium: 3, wide: 1.4};
  function norm(b0, b1, b2, a0, a1, a2) { return [b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0]; }
  function hp(f, fs, q) { var w = 2 * Math.PI * f / fs, c = Math.cos(w), al = Math.sin(w) / (2 * q);
    return norm((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al); }
  function shelf(f, fs, db, high) { var a = Math.pow(10, db / 40), w = 2 * Math.PI * f / fs, c = Math.cos(w),
    k = Math.sqrt(a) * Math.sin(w) * Math.SQRT2;
    if (high) return norm(a * ((a + 1) + (a - 1) * c + k), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - k),
      (a + 1) - (a - 1) * c + k, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - k);
    return norm(a * ((a + 1) - (a - 1) * c + k), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - k),
      (a + 1) + (a - 1) * c + k, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - k); }
  function peak(f, fs, db, q) { var a = Math.pow(10, db / 40), w = 2 * Math.PI * f / fs, c = Math.cos(w),
    al = Math.sin(w) / (2 * q); return norm(1 + al * a, -2 * c, 1 - al * a, 1 + al / a, -2 * c, 1 - al / a); }
  function sections(t, fs) {
    if (!t.on) return [];
    var out = [];
    if (t.low_cut) out.push(hp(t.low_cut, fs, 0.5412), hp(t.low_cut, fs, 1.3066));
    if (t.bass) out.push(shelf(250, fs, t.bass, false));
    if (t.treble) out.push(shelf(3500, fs, t.treble, true));
    t.cuts.forEach(function (c) { out.push(peak(c.hz, fs, c.db, Q[c.width])); });
    return out;
  }
  function db(secs, f, fs) {
    var w = 2 * Math.PI * f / fs, cr = Math.cos(w), ci = -Math.sin(w), c2r = Math.cos(2 * w), c2i = -Math.sin(2 * w), m = 1;
    secs.forEach(function (s) {
      var nr = s[0] + s[1] * cr + s[2] * c2r, ni = s[1] * ci + s[2] * c2i;
      var dr = 1 + s[3] * cr + s[4] * c2r, di = s[3] * ci + s[4] * c2i;
      m *= Math.sqrt((nr * nr + ni * ni) / (dr * dr + di * di));
    });
    return 20 * Math.log10(Math.max(m, 1e-9));
  }
  // END FILTERS
  var W = 620, H = 170, L = 34, R = 10, T = 10, B = 24, LO = 50, HI = 12000;
  function fx(f) { return L + (W - L - R) * Math.log(f / LO) / Math.log(HI / LO); }
  function dy(d) { d = Math.max(-18, Math.min(12, d)); return T + (H - T - B) * (12 - d) / 30; }
  function draw() {
    var secs = sections(t, 48000), s = "";
    [-18, -12, -6, 0, 6, 12].forEach(function (d) {
      s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + dy(d) + '" y2="' + dy(d) + '" class="tu-grid' + (d ? "" : " z") + '"/>' +
        '<text x="' + (L - 6) + '" y="' + (dy(d) + 4) + '" text-anchor="end" class="tu-lbl">' + (d > 0 ? "+" + d : d) + '</text>';
    });
    [[100, "100"], [300, "300"], [1000, "1k"], [3000, "3k"], [10000, "10k Hz"]].forEach(function (p) {
      s += '<line x1="' + fx(p[0]) + '" x2="' + fx(p[0]) + '" y1="' + T + '" y2="' + (H - B) + '" class="tu-grid"/>' +
        '<text x="' + fx(p[0]) + '" y="' + (H - 6) + '" text-anchor="middle" class="tu-lbl">' + p[1] + '</text>';
    });
    var d = "";
    for (var i = 0; i <= 240; i++) { var f = LO * Math.pow(HI / LO, i / 240); d += (i ? "L" : "M") + fx(f).toFixed(1) + " " + dy(db(secs, f, 48000)).toFixed(1); }
    s += '<path d="' + d + '" class="tu-curve' + (t.on ? "" : " off") + '"/>';
    if (t.on) t.cuts.forEach(function (c) { s += '<circle cx="' + fx(c.hz) + '" cy="' + dy(db(secs, c.hz, 48000)) + '" r="5" class="tu-dot"/>'; });
    $("tu-graph").innerHTML = s;
  }
  function signed(v) { return (v > 0 ? "+" : v < 0 ? "\u2212" : "") + Math.abs(v) + " dB"; }
  function hzText(hz) { return hz.toLocaleString("en-US") + " Hz"; }
  function dirty() { return JSON.stringify(t) !== JSON.stringify(saved); }
  function cutRow(c, i) {
    var depth = "", width = "";
    for (var v = -3; v >= -18; v -= 3) depth += '<option value="' + v + '"' + (v === c.db ? " selected" : "") + '>' + signed(v) + '</option>';
    [["narrow", "Narrow"], ["medium", "Medium"], ["wide", "Wide"]].forEach(function (p) {
      width += '<option value="' + p[0] + '"' + (p[0] === c.width ? " selected" : "") + '>' + p[1] + '</option>'; });
    return '<div class="tu-cut"><span class="tu-hz">' + hzText(c.hz) + '</span>' +
      '<select data-cut="' + i + '" data-k="db" aria-label="How deep, ' + hzText(c.hz) + '">' + depth + '</select>' +
      '<select data-cut="' + i + '" data-k="width" aria-label="How wide, ' + hzText(c.hz) + '">' + width + '</select>' +
      '<button type="button" class="tu-sq" data-hear="' + c.hz + '" aria-label="Play ' + hzText(c.hz) + ' with tuning">' + box.dataset.play + '</button>' +
      '<button type="button" class="tu-sq" data-drop="' + i + '" aria-label="Remove the ' + hzText(c.hz) + ' cut">' + box.dataset.trash + '</button></div>';
  }
  function render() {
    $("tu-on").checked = t.on;
    $("tu-lc").value = String(t.low_cut);
    box.querySelectorAll("input[name=tu-guard]").forEach(function (r) { r.checked = r.value === t.guard; });
    $("tu-bass").value = t.bass; $("tu-bass-o").textContent = signed(t.bass);
    $("tu-treble").value = t.treble; $("tu-treble-o").textContent = signed(t.treble);
    $("tu-cuts").innerHTML = t.cuts.length ? t.cuts.map(cutRow).join("") :
      '<div class="tu-none">None yet. Find the Rattle adds them.</div>';
    $("tu-save").textContent = dirty() ? "Save Tuning" : "Saved";
    $("tu-save").classList.toggle("pri", dirty());
    draw();
  }
  function sortCuts() { t.cuts.sort(function (a, b) { return a.hz - b.hz; }); }
  function addCut(hz, width) {
    hz = Math.round(hz);
    t.cuts = t.cuts.filter(function (c) { return Math.abs(Math.log2(c.hz / hz)) > 1 / 6; });
    if (t.cuts.length >= 8) t.cuts.shift();
    t.cuts.push({hz: hz, db: -9, width: width || "medium"}); sortCuts();
  }

  $("tu-on").addEventListener("change", function () { t.on = this.checked; render(); });
  box.addEventListener("change", function (ev) {
    var el = ev.target;
    if (el.id === "tu-lc") t.low_cut = +el.value;
    else if (el.name === "tu-guard") t.guard = el.value;
    else if (el.dataset.cut) { var c = t.cuts[+el.dataset.cut]; c[el.dataset.k] = el.dataset.k === "db" ? +el.value : el.value; }
    else return;
    render();
  });
  ["bass", "treble"].forEach(function (k) {
    $("tu-" + k).addEventListener("input", function () { t[k] = +this.value; $("tu-" + k + "-o").textContent = signed(t[k]);
      $("tu-save").textContent = dirty() ? "Save Tuning" : "Saved"; $("tu-save").classList.toggle("pri", dirty()); draw(); });
  });
  box.addEventListener("click", function (ev) {
    var b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.hear) post("/tuning/tone", [["hz", b.dataset.hear], ["tuned", "1"], ["tuning", JSON.stringify(t)]]).catch(fail);
    else if (b.dataset.drop) { t.cuts.splice(+b.dataset.drop, 1); render(); }
  });
  $("tu-add").addEventListener("click", function () {
    var hz = +$("tu-add-hz").value;
    if (!(hz >= 60 && hz <= 12000)) { note(false, "From 60 to 12,000 Hz"); return; }
    addCut(hz); render();
  });
  $("tu-save").addEventListener("click", function () {
    post("/tuning", [["tuning", JSON.stringify(t)]]).then(function (j) {
      saved = j.tuning; t = JSON.parse(JSON.stringify(j.tuning)); render(); note(true, "Saved");
    }).catch(fail);
  });
  $("tu-reset").addEventListener("click", function () {
    t = {on: true, low_cut: 0, bass: 0, treble: 0, cuts: [], guard: "off"}; render();
  });
  function compare(tuned) {
    var data = [["sound", $("tu-sound").value], ["tuned", tuned ? "1" : "0"]];
    if (tuned) data.push(["tuning", JSON.stringify(t)]);
    post("/tuning/play", data).catch(fail);
  }
  $("tu-before").addEventListener("click", function () { compare(false); });
  $("tu-after").addEventListener("click", function () { compare(true); });

  // Find the Rattle: every third of an octave, then twelfths around each that buzzed.
  var run = null;
  function tone(hz) { $("tu-f-hz").textContent = hzText(hz); post("/tuning/tone", [["hz", hz]]).catch(fail); }
  function step() {
    var list = run.fine ? run.fine.tones : TONES, i = run.fine ? run.fine.i : run.i;
    var closer = run.regions.filter(function (r) { return r.hi > 250 && r.lo !== TONES[0]; }), k = closer.indexOf(run.fine ? run.fine.r : null);
    $("tu-f-count").textContent = (run.fine ? "Closer Look" + (closer.length > 1 ? " " + (k + 1) + " of " + closer.length : "") + ": tone " : "Tone ") + (i + 1) + " of " + list.length;
    $("tu-f-bar").style.width = Math.round(100 * i / list.length) + "%";
    tone(list[i]);
  }
  function regions() {
    var out = [], cur = null;
    run.marks.forEach(function (buzz, i) {
      if (buzz) { if (cur && cur.last === i - 1) cur.last = i; else { cur = {first: i, last: i}; out.push(cur); } }
    });
    return out.map(function (r) { return {lo: TONES[r.first], hi: TONES[r.last]}; });
  }
  function fineTones(r) {
    var lo = r.lo * Math.pow(2, -1 / 6), hi = r.hi * Math.pow(2, 1 / 6), n = Math.round(12 * Math.log2(hi / lo)) + 1, out = [];
    for (var i = 0; i < n; i++) out.push(Math.round(lo * Math.pow(2, i / 12)));
    return out;
  }
  function nextRegion() {
    while (run.n < run.regions.length) {
      var r = run.regions[run.n];
      // Buzzing from the lowest tone up is the speaker not playing lows at all: a Low Cut, not a dip.
      if (r.hi <= 250 || r.lo === TONES[0]) {
        var lc = LC.filter(function (v) { return v >= r.hi * 1.25; })[0] || LC[LC.length - 1];
        run.found.push({low: lc, hz: r.hi}); run.n++; continue;
      }
      run.fine = {n: run.n, tones: fineTones(r), marks: [], i: 0, r: r};
      step(); return;
    }
    finish();
  }
  function settle() {
    var f = run.fine, hit = f.tones.filter(function (hz, i) { return f.marks[i]; });
    if (!hit.length) run.found.push({hz: Math.round(Math.sqrt(f.r.lo * f.r.hi)), width: "medium"});
    else {
      var a = hit[0], b = hit[hit.length - 1], span = Math.round(12 * Math.log2(b / a));
      run.found.push({hz: Math.round(Math.sqrt(a * b)), width: span === 0 ? "narrow" : span <= 2 ? "medium" : "wide"});
    }
    run.fine = null; run.n++; nextRegion();
  }
  function answer(buzz) {
    if (!run) return;
    if (run.fine) { run.fine.marks[run.fine.i] = buzz; run.fine.i++;
      if (run.fine.i < run.fine.tones.length) step(); else settle(); return; }
    run.marks[run.i] = buzz; run.i++;
    if (run.i < TONES.length) { step(); return; }
    run.regions = regions(); run.n = 0; nextRegion();
  }
  function finish() {
    $("tu-f-ask").hidden = true; $("tu-f-done").hidden = false;
    $("tu-f-bar").style.width = "100%"; $("tu-f-count").textContent = "Done";
    var list = $("tu-f-list");
    if (!run.found.length) { list.innerHTML = '<div class="tu-none">No rattles found. Nothing needs to change.</div>'; $("tu-f-add").hidden = true; return; }
    list.innerHTML = run.found.map(function (f) {
      return '<div class="tu-cut">' + (f.low ? '<span class="tu-hz">Low Cut ' + hzText(f.low) + '</span><small>Buzzed at ' + hzText(f.hz) + ' and below</small>'
        : '<span class="tu-hz">' + hzText(f.hz) + '</span><small>' + f.width[0].toUpperCase() + f.width.slice(1) + ' cut</small>') + '</div>';
    }).join("");
    $("tu-f-add").hidden = false;
  }
  function openFind() {
    run = {i: 0, marks: [], found: [], fine: null, regions: [], n: 0};
    $("tu-find").hidden = false; $("tu-f-ask").hidden = false; $("tu-f-done").hidden = true;
    $("tu-find").scrollIntoView({block: "nearest"}); step();
  }
  function closeFind() { run = null; $("tu-find").hidden = true; post("/sound/stop", []).catch(function () {}); }
  $("tu-find-go").addEventListener("click", openFind);
  $("tu-f-clean").addEventListener("click", function () { answer(false); });
  $("tu-f-buzz").addEventListener("click", function () { answer(true); });
  $("tu-f-again").addEventListener("click", function () { if (run) step(); });
  $("tu-f-stop").addEventListener("click", closeFind);
  $("tu-f-close").addEventListener("click", closeFind);
  $("tu-f-add").addEventListener("click", function () {
    run.found.forEach(function (f) {
      if (f.low) t.low_cut = Math.max(t.low_cut, f.low); else addCut(f.hz, f.width);
    });
    t.on = true;
    post("/tuning", [["tuning", JSON.stringify(t)]]).then(function (j) {
      saved = j.tuning; t = JSON.parse(JSON.stringify(j.tuning)); render(); closeFind();
      note(true, "Added to tuning. Press Play After to hear it");
    }).catch(fail);
  });
  render();
})();
"""


def tuning_card(current):
    t = tuning.clean(current.get('speaker_tuning'))
    q, tipbox = _q('speaker_tuning', TUNING_TIP, help_mode(current), 'Speaker Tuning')
    fq, ftip = _q('find_rattle', FIND_TIP, help_mode(current), 'Find the Rattle')

    def row(ic, label, ctl, mark=''):
        return ('<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div></div>'
                '<span class="ctl">%s</span></div>' % (icon(ic), e(label), mark, ctl))

    def seg(name, opts):
        return '<span class="seg">%s</span>' % ''.join(
            '<label><input type="radio" name="%s" value="%s" aria-label="%s"><span>%s</span></label>'
            % (name, v, e(n), e(n)) for v, n in opts)

    def slider(k):
        return ('<input type="range" id="tu-%s" min="-%d" max="%d" step="1" class="ts-range" aria-label="%s">'
                '<output id="tu-%s-o" class="ts-out"></output>' % (k, tuning.SHELF_DB, tuning.SHELF_DB, k.title(), k))
    sounds = ''.join('<option value="%s"%s>%s</option>' % (e(i), ' selected' if i == current.get('alarm_sound') else '', e(n))
                     for i, n in sound.choices(current.get('custom_sounds')))
    lcs = [(v, '{:,} Hz'.format(v) if v else 'Off') for v in tuning.LOW_CUTS]
    body = (
        '<div id="tuning" data-tuning="%s" data-lowcuts="%s" data-tones="%s" data-play="%s" data-trash="%s">'
        % (e(json.dumps(t)), e(json.dumps(list(tuning.LOW_CUTS))), e(json.dumps(list(tuning.RATTLE_TONES))),
           e(icon('play')), e(icon('trash')))
        + row('tune', 'Tuning', '<label class="sw"><input type="checkbox" id="tu-on" aria-label="Tuning on"><span></span></label>', q)
        + tipbox
        + '<div class="tu-graph-wrap"><svg id="tu-graph" viewBox="0 0 620 170" role="img" '
          'aria-label="How the tuning changes each pitch, in decibels"></svg></div>'
        + row('gauge', 'Low Cut', '<select id="tu-lc" aria-label="Low Cut">%s</select>'
              % ''.join('<option value="%d">%s</option>' % (v, e(n)) for v, n in lcs))
        + row('sound', 'Bass', slider('bass'))
        + row('sound', 'Treble', slider('treble'))
        + row('alert', 'Rattle Guard', seg('tu-guard', tuning.GUARD_NAMES))
        + '<div class="tu-head">Rattle Cuts</div><div id="tu-cuts"></div>'
        + '<div class="tu-add"><input type="number" id="tu-add-hz" min="60" max="12000" step="1" placeholder="1200" '
          'class="ts-num" aria-label="Cut at, in hertz"><span class="unit">Hz</span>'
          '<button type="button" id="tu-add">%sAdd Cut</button></div>' % icon('plus')
        + '<div class="buttons pad"><button type="button" class="pri" id="tu-find-go">%sFind the Rattle</button></div>'
          % icon('search')
        + '<div class="tu-find" id="tu-find" hidden>'
          '<div class="tu-f-top"><b>Find the Rattle</b>%s<span id="tu-f-count"></span></div>%s'
          '<div class="tu-bar"><div id="tu-f-bar"></div></div>'
          '<div id="tu-f-ask"><div class="tu-big" id="tu-f-hz" aria-live="polite"></div>'
          '<div class="buttons tu-center"><button type="button" class="tu-ans" id="tu-f-clean">%sClean</button>'
          '<button type="button" class="tu-ans bad" id="tu-f-buzz">%sBuzzes</button></div>'
          '<div class="buttons tu-center"><button type="button" id="tu-f-again">%sPlay Again</button>'
          '<button type="button" id="tu-f-stop">Cancel</button></div></div>'
          '<div id="tu-f-done" hidden><div id="tu-f-list"></div><div class="buttons tu-center">'
          '<button type="button" class="pri" id="tu-f-add">Add to Tuning</button>'
          '<button type="button" id="tu-f-close">Close</button></div></div></div>'
          % (fq, ftip, icon('check'), icon('alert'), icon('play'))
        + row('note', 'Compare With', '<select id="tu-sound" aria-label="Sound to compare">%s</select>' % sounds)
        + '<div class="buttons pad"><button type="button" id="tu-before">%sPlay Before</button>'
          '<button type="button" id="tu-after">%sPlay After</button></div>' % (icon('play'), icon('play'))
        + '<div class="buttons pad"><button type="button" id="tu-save">Saved</button>'
          '<button type="button" id="tu-reset">Reset</button></div>'
        + '</div><script>%s</script>' % TUNING_JS)
    return card('Speaker Tuning', 'tune', body, 'Speaker amp or USB')


def sound_tab(current, voice=None):
    how = current.get('sound_out') or 'off'
    speaker = auto(card('Speaker', 'sound',
                        field('sound_out', current)
                        + '<div data-when-pin%s>%s</div>' % ('' if how in ('pin', 'active') else ' hidden',
                                                              field('sound_pin', current))
                        + '<div data-when-card%s>%s</div>' % ('' if how == 'usb' else ' hidden', field('amp_pin', current))
                        + field('sound_volume', current)
                        + '<div class="buttons pad"><button type="button" data-clock="weather-radio">%sTest Speaker'
                          '</button></div><button class="save" type="submit">Save</button>' % icon('sound')))
    alerts = auto(card('Weather Alert Sound', 'alert',
                       field('alert_sound_for', current) + field('sound_quiet_night', current)
                       + field('alert_speak', current)
                       + sound_picker('alert_sound', current) + '<button class="save" type="submit">Save</button>'
                       + test_row(current)))
    alarm_how = current.get('alarm_out') or 'same'
    time_value = current.get('alarm_time') or '6:30'
    h, m = (int(x) for x in time_value.split(':'))
    alarm = auto(card('Alarm Clock', 'alarm',
                      field('alarm_on', current)
                      + field('alarm_out', current)
                      + '<div data-when-alarm-pin%s>%s</div>' % ('' if alarm_how in ('pin', 'active') else ' hidden',
                                                                  field('alarm_pin', current))
                      + '<div class="row"><span class="ic">%s</span><div class="t"><div>%s</div></div>'
                        '<span class="ctl"><input type="time" name="alarm_time" value="%02d:%02d" '
                        'aria-label="Alarm time" required></span></div>' % (icon('clock'), e(LABELS['alarm_time']), h, m)
                      + field('alarm_days', current) + field('alarm_minutes', current) + field('alarm_gap', current)
                      + field('snooze_minutes', current) + field('snooze_limit', current)
                      + field('alarm_light', current) + field('sunrise_minutes', current)
                      + sound_picker('alarm_sound', current, use='alarm')
                      + '<div class="buttons pad"><button type="button" id="test-alarm">%sTest Alarm</button>'
                        '<button type="button" id="stop-ringing">%sStop Ringing</button></div>'
                        '<button class="save" type="submit">Save</button>' % (icon('alarm'), icon('stop'))))
    more = ''
    for n in (2, 3):
        p = 'alarm%d_' % n
        hh, mm = (int(x) for x in (current.get(p + 'time') or ('8:00' if n == 2 else '7:00')).split(':'))
        have = current.get(p + 'sound') or 'same'
        opts = ''.join('<option value="%s"%s>%s</option>' % (e(sid), ' selected' if have == sid else '', e(name))
                       for sid, name in [('same', 'Same as Alarm 1')] + list(sound.choices(current.get('custom_sounds'))))
        more += auto(card('Alarm %d' % n, 'alarm',
                          field(p + 'on', current)
                          + '<div class="row"><span class="ic">%s</span><div class="t"><div>Time</div></div>'
                            '<span class="ctl"><input type="time" name="%stime" value="%02d:%02d" aria-label="Alarm %d time" '
                            'required></span></div>' % (icon('clock'), p, hh, mm, n)
                          + field(p + 'days', current)
                          + '<div class="row"><span class="ic">%s</span><div class="t"><div>Sound</div></div>'
                            '<span class="ctl"><select name="%ssound" aria-label="Alarm %d sound">%s</select></span></div>'
                            % (icon('sound'), p, n, opts)
                          + '<button class="save" type="submit">Save</button>'))
    alarm += more
    q, tipbox = _q('timer', TIMER_TIP, help_mode(current), 'Timer')
    quick = ''.join('<button type="button" data-timer="%d">%d Min</button>' % (m, m) for m in (1, 3, 5, 10, 15, 30, 60))
    alarm += card('Timer', 'clock',
                  '<div class="row"><span class="ic">%s</span><div class="t"><div>Countdown Timer%s</div>'
                  '<small id="tm-left">Not running</small></div>'
                  '<span class="ctl"><input type="number" id="tm-min" min="1" max="600" value="%d" aria-label="Minutes" '
                  'class="ts-num"><span class="unit">min</span></span></div>%s'
                  '<div class="buttons pad">%s</div>'
                  '<div class="buttons pad"><button type="button" class="pri" id="tm-start">Start</button>'
                  '<button type="button" id="tm-cancel">Cancel</button></div>'
                  % (icon('clock'), q, int(current.get('timer_minutes') or 5), tipbox, quick)
                  + auto(field('timer_minutes', current) + '<button class="save" type="submit">Save</button>')
                  + '<script>%s</script>' % TIMER_JS)
    extra = current.get('button_pin') or 'off'
    keys = auto(card('Buttons', 'grip',
                     field('button_board', current) + field('button_ringing', current) + field('shutdown_color', current)
                     + field('button_pin', current)
                     + '<div data-when-button%s>%s</div>' % ('' if extra != 'off' else ' hidden',
                                                            field('button_press', current) + field('button_hold', current))
                     + '<button class="save" type="submit">Save</button>'))
    maker = card('Sound Maker', 'note',
                 '<div id="my-sounds" data-sounds="%s" data-wave="%s"></div>'
                 '<div class="maker" id="maker" hidden>'
                 '<div class="l"><input id="mk-name" maxlength="24" placeholder="Name" aria-label="Sound name">'
                 '<select id="mk-from" aria-label="Start from"><option value="">Start From…</option>%s</select></div>'
                 '<div class="step head"><span></span><span>Pitch</span><span>Hz</span><span>ms</span><span></span></div>'
                 '<div id="mk-steps"></div>'
                 '<div class="buttons"><button type="button" id="mk-note">%sNote</button>'
                 '<button type="button" id="mk-rest">%sPause</button>'
                 '<button type="button" id="mk-hear">%sPlay Here</button>'
                 '<button type="button" id="mk-clock">%sPlay on Clock</button>'
                 '<button type="button" class="pri" id="mk-save">Save Sound</button>'
                 '<button type="button" id="mk-cancel">Cancel</button></div>'
                 '<div class="mk-note" id="mk-msg"></div></div>'
                 '<div class="buttons pad"><button type="button" id="mk-new">%sNew Sound</button></div>'
                 % (e(json.dumps(current.get('custom_sounds') or [])),
                    'sine' if how in ('usb', 'off') else 'square',
                    ''.join('<option value="%s">%s</option>' % (e(i), e(n)) for i, n, _ in sound.BUILTIN),
                    icon('plus'), icon('plus'), icon('play'), icon('sound'), icon('plus')),
                 'Plays on every speaker')
    screens_card = auto(card('Alarm Screens', 'eye',
                             ''.join(field(k, current) for k in ('alarm_mark', 'alarm_ring_light', 'alarm_ring_color',
                                                                   'alarm_snooze_light', 'alarm_snooze_color',
                                                                   'alarm_stop_color'))
                             + ''.join(field(k, current) for k in ('show_snoozed', 'show_alarm_on',
                                                                   'show_alarm_off', 'show_stopped'))
                             + '<button class="save" type="submit">Save</button>'))
    chime = auto(card('Hourly Chime', 'clock',
                      field('chime', current) + field('chime_hours', current) + sound_picker('chime_sound', current)
                      + '<button class="save" type="submit">Save</button>'))
    have_voice = speech.available() if voice is None else voice
    talk = talking_card(current, have_voice)
    return (speaker + tuning_card(current) + alerts + chime + talk + alarm + screens_card + keys + tester(current)
            + maker)


SAY_JS = r"""
(function () {
  var pick = document.querySelector('select[name="speech_engine"]');
  if (pick) pick.addEventListener("change", function () {
    document.querySelector("[data-when-eleven]").hidden = pick.value !== "elevenlabs";
    document.querySelector("[data-when-espeak]").hidden = pick.value === "elevenlabs";
  });
  var b = document.getElementById("say-time"), msg = document.getElementById("say-msg");
  if (!b) return;
  b.addEventListener("click", function () {
    msg.textContent = "";
    fetch("/speak", { method: "POST" }).then(function (r) { return r.json(); })
      .then(function (j) { msg.textContent = j.error || ""; })
      .catch(function () { msg.textContent = "The clock did not answer."; });
  });
})();
"""


def talking_card(current, have_voice=True):
    """The Talking Clock card: which voice, ElevenLabs' key (typed here,
    never sent back), and Say the Time."""
    eleven = current.get('speech_engine') == 'elevenlabs'
    saved_key = bool(current.get('elevenlabs_key'))
    q, tipbox = _q('elevenlabs_key', 'Make a key at elevenlabs.io, under Developers, API Keys (it only needs Text '
                   'to Speech). Each sentence the clock says uses ElevenLabs characters from your plan; the hourly '
                   'chime\'s sentences are kept on the clock and bought once. The key is kept on the clock and never '
                   'shown again. When ElevenLabs cannot answer, the built-in voice speaks instead.',
                   help_mode(current), 'ElevenLabs')
    err = speech.last_error
    status = ''
    if eleven and not saved_key:
        status = '<div class="warn">Type your ElevenLabs API key to use it. Until then the built-in voice speaks.</div>'
    elif eleven and err and time.time() - err[0] < 3600:
        status = '<div class="warn">%s. The built-in voice spoke instead.</div>' % e(err[1])
    elif not eleven and not have_voice:
        status = '<div class="warn">The built-in voice installs with the next update.</div>'
    opts = lambda key: ''.join('<option value="%s"%s>%s</option>' % (e(str(v)), ' selected' if current.get(key) == v
                                                                   else '', e(n)) for v, n in CHOICES[key])
    row = lambda ic, key, ctl: ('<div class="row"><span class="ic">%s</span><div class="t"><div>%s</div></div>'
                                '<span class="ctl">%s</span></div>' % (icon(ic), e(LABELS[key]), ctl))
    body = ('<form method="post" action="/voice">'
            + row('sound', 'speech_engine', '<select name="speech_engine" aria-label="Voice">%s</select>'
                  % opts('speech_engine'))
            + '<div data-when-eleven%s>' % ('' if eleven else ' hidden')
            + '<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div><small>%s</small></div></div>%s'
              '<div class="fl"><input type="password" name="elevenlabs_key" maxlength="128" placeholder="%s" '
              'aria-label="ElevenLabs API key" autocomplete="new-password" spellcheck="false"></div>'
              % (icon('key'), e(LABELS['elevenlabs_key']), q, 'Saved on the clock' if saved_key else 'From elevenlabs.io',
                 tipbox, 'API key · saved' if saved_key else 'API key')
            + row('sound', 'elevenlabs_voice', '<select name="elevenlabs_voice" aria-label="ElevenLabs voice">%s</select>'
                  % opts('elevenlabs_voice'))
            + row('look', 'elevenlabs_model', '<select name="elevenlabs_model" aria-label="Quality">%s</select>'
                  % opts('elevenlabs_model'))
            + '</div><div data-when-espeak%s>' % (' hidden' if eleven else '')
            + row('sound', 'speech_voice', '<select name="speech_voice" aria-label="Built-in voice">%s</select>'
                  % opts('speech_voice'))
            + row('clock', 'speech_speed', '<select name="speech_speed" aria-label="Speed">%s</select>'
                  % opts('speech_speed'))
            + '</div><div class="buttons pad"><button class="pri" name="action" value="save">Save</button>%s</div></form>'
            % ('<button class="danger" name="action" value="forget">Forget Key</button>' if saved_key else ''))
    return card('Talking Clock', 'sound',
                body + status
                + '<div class="buttons pad"><button type="button" id="say-time">%sSay the Time</button></div>'
                  '<p class="wd-msg" id="say-msg" role="status"></p><script>%s</script>' % (icon('sound'), SAY_JS),
                'Needs the amp or a USB sound card')


def message_card(current, board):
    now = board.current() if board else None
    q, tipbox = _q('message', 'Shows on the clock among the other screens, and for a few seconds as soon as it '
                   'is sent. Home Assistant can send one too.', help_mode(current), 'Message')
    opts = ''.join('<option value="%d"%s>%s</option>' % (m, ' selected' if m == 60 else '', e(n))
                   for m, n in remmod.DURATIONS)
    up = ('<div class="kv"><span>%sOn the Clock Now</span><span>%s</span></div>' % (icon('eye'), e(now[0]))
          if now else '')
    return card('Message', 'note',
                '<form method="post" action="/message">'
                '<div class="row"><span class="ic">%s</span><div class="t"><div>Show a Message%s</div>'
                '<small>Up to 64 characters, for as long as you pick</small></div></div>%s'
                '<div class="fl"><input name="text" maxlength="64" placeholder="Type a message" aria-label="Message" '
                'autocomplete="off"><select name="minutes" aria-label="How long">%s</select></div>%s'
                '<div class="buttons pad"><button class="pri" name="action" value="show">Show on Clock</button>%s</div>'
                '</form>' % (icon('note'), q, tipbox, opts, up,
                             '<button name="action" value="clear">Clear Message</button>' if now else ''))


REMINDERS_TIP = ('Birthday shows Happy Birthday on the day. Every Year shows the name and Today. Once counts '
                 'down to its date. Every Week is for things like trash day. Show From starts it showing that many '
                 'days ahead; a weekly one shows at most the evening before, from 5 PM.')

REMINDERS_JS = r"""
(function () {
  var box = document.getElementById("rem-list"), msg = document.getElementById("rem-msg");
  if (!box) return;
  var list = JSON.parse(box.dataset.list || "[]");
  var KINDS = [["birthday", "Birthday"], ["yearly", "Every Year"], ["once", "Once"], ["weekly", "Every Week"]];
  var DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  var AHEAD = [[0, "On the Day"], [1, "1 Day Before"], [3, "3 Days Before"], [7, "1 Week Before"],
               [14, "2 Weeks Before"], [30, "30 Days Before"]];
  function opt(v, label, have) {
    var o = document.createElement("option"); o.value = v; o.textContent = label;
    if (String(v) === String(have)) o.selected = true; return o;
  }
  function draw() {
    box.textContent = "";
    if (!list.length) {
      var p = document.createElement("p"); p.className = "note"; p.textContent = "No reminders yet.";
      box.appendChild(p);
    }
    list.forEach(function (r, i) {
      var row = document.createElement("div"); row.className = "rem";
      var name = document.createElement("input");
      name.maxLength = 32; name.value = r.name || ""; name.placeholder = "Name"; name.setAttribute("aria-label", "Name");
      name.addEventListener("change", function () { r.name = name.value; save(); });
      var kind = document.createElement("select"); kind.setAttribute("aria-label", "Kind");
      KINDS.forEach(function (k) { kind.appendChild(opt(k[0], k[1], r.kind)); });
      kind.addEventListener("change", function () { r.kind = kind.value; r.when = ""; draw(); });
      var when;
      if (r.kind === "weekly") {
        when = document.createElement("select");
        DAYS.forEach(function (d, n) { when.appendChild(opt(n, d, r.when)); });
        if (r.when === "" || r.when === undefined) { r.when = "0"; }
      } else {
        when = document.createElement("input"); when.type = "date";
        var v = r.when || "";
        if (/^\d\d-\d\d$/.test(v)) v = new Date().getFullYear() + "-" + v;
        when.value = v;
      }
      when.setAttribute("aria-label", "When");
      when.addEventListener("change", function () {
        var v = when.value;
        if (r.kind !== "weekly" && r.kind !== "once") v = v.slice(5);
        r.when = v; save();
      });
      var ahead = document.createElement("select"); ahead.setAttribute("aria-label", "Show from");
      AHEAD.forEach(function (a) { if (r.kind !== "weekly" || a[0] <= 1) ahead.appendChild(opt(a[0], a[1], r.ahead || 0)); });
      ahead.addEventListener("change", function () { r.ahead = +ahead.value; save(); });
      var del = document.createElement("button"); del.type = "button"; del.className = "del";
      del.setAttribute("aria-label", "Delete"); del.title = "Delete"; del.innerHTML = box.dataset.trash;
      del.addEventListener("click", function () { list.splice(i, 1); draw(); save(); });
      [name, kind, when, ahead, del].forEach(function (x) { row.appendChild(x); });
      box.appendChild(row);
    });
  }
  function save() {
    var ready = list.filter(function (r) { return r.name && r.when !== "" && r.when !== undefined; });
    fetch("/reminders", { method: "POST", body: new URLSearchParams({ reminders: JSON.stringify(ready) }) })
      .then(function (r) { return r.json(); })
      .then(function (j) { msg.textContent = j.error || "Saved"; })
      .catch(function () { msg.textContent = "The clock did not answer."; });
  }
  document.getElementById("rem-add").addEventListener("click", function () {
    if (list.length >= 20) { msg.textContent = "20 reminders at most."; return; }
    list.push({ name: "", kind: "birthday", when: "", ahead: 0 }); draw();
    var all = box.querySelectorAll(".rem input"); if (all.length) all[all.length - 2 >= 0 ? all.length - 2 : 0].focus();
  });
  draw();
})();
"""


def reminders_card(current):
    q, tipbox = _q('reminders', REMINDERS_TIP, help_mode(current), 'Reminders')
    return card('Reminders and Countdowns', 'calendar',
                '<div class="row"><span class="ic">%s</span><div class="t"><div>Reminders%s</div>'
                '<small>Birthdays, trash day, a countdown to a date</small></div></div>%s'
                '<div id="rem-list" data-list="%s" data-trash="%s"></div>'
                '<div class="buttons pad"><button type="button" id="rem-add">%sAdd Reminder</button></div>'
                '<p class="wd-msg" id="rem-msg" role="status"></p><script>%s</script>'
                % (icon('calendar'), q, tipbox, e(json.dumps(current.get('reminders') or [])), e(icon('trash')),
                   icon('plus'), REMINDERS_JS))


def notify_card(current, notifier):
    q, tipbox = _q('ntfy', 'Install the free ntfy app on your phone and subscribe to a topic: a long name only you '
                   'know, like wxclock-k7f2q9. Type the same topic here. Anyone who knows the topic can read '
                   'what is sent, so do not use a short or common word. Leave Server empty for ntfy.sh.',
                   help_mode(current), 'Phone Notifications')
    last = notifier.last if notifier else None
    line = ('<div class="kv"><span>%sLast</span><span>%s · %s</span></div>'
            % (icon('clock'), e(last[1]), e(_ago(last[0]))) if last else '')
    return auto(card('Phone Notifications', 'alert',
                     '<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div>'
                     '<small>Through the ntfy app</small></div></div>%s'
                     '<div class="fl"><input name="ntfy_topic" value="%s" maxlength="64" placeholder="Topic" '
                     'aria-label="Topic" autocomplete="off" autocapitalize="off" spellcheck="false">'
                     '<input name="ntfy_server" value="%s" maxlength="200" placeholder="Server (ntfy.sh)" '
                     'aria-label="Server" autocomplete="off" autocapitalize="off" spellcheck="false"></div>'
                     % (icon('link'), e(LABELS['ntfy_topic']), q, tipbox, e(current.get('ntfy_topic') or ''),
                        e(current.get('ntfy_server') or ''))
                     + field('ntfy_alerts', current) + field('ntfy_restarts', current) + field('ntfy_wifi', current)
                     + line
                     + '<div class="buttons pad"><button type="button" id="ntfy-test">%sSend a Test</button></div>'
                       '<p class="wd-msg" id="ntfy-msg" role="status"></p>' % icon('play')
                     + '<button class="save" type="submit">Save</button><script>%s</script>' % NTFY_JS))


NTFY_JS = r"""
(function () {
  var b = document.getElementById("ntfy-test"), msg = document.getElementById("ntfy-msg");
  if (!b) return;
  b.addEventListener("click", function () {
    msg.textContent = "Sending…";
    fetch("/notify/test", { method: "POST" }).then(function (r) { return r.json(); })
      .then(function (j) { msg.textContent = j.error || "Sent. It should be on your phone in a moment."; })
      .catch(function () { msg.textContent = "The clock did not answer."; });
  });
})();
"""


def mqtt_card(current, link):
    q, tipbox = _q('mqtt', 'Turn on with your MQTT broker\'s address (the Mosquitto add-on in Home Assistant, '
                   'usually your Home Assistant\'s own address, port 1883) and the clock appears under Settings, '
                   'Devices, by itself: its readings, a Message box, the backlight color, Say the Time and the '
                   'alarm. The password is kept on the clock and never shown again.', help_mode(current),
                   'Home Assistant')
    status = (link.status if link else 'off')
    words_ = {'off': 'Off', 'connecting': 'Connecting…', 'connected': 'Connected'}.get(status, "Can't connect: %s" % status)
    dot = 'connected' if status == 'connected' else 'off' if status == 'off' else 'not_found'
    saved_pw = bool(current.get('mqtt_password'))
    on = current.get('mqtt_on') is True
    return card('Home Assistant', 'home',
                '<form method="post" action="/mqtt">'
                '<div class="row"><span class="ic">%s</span><div class="t"><div>%s%s</div>'
                '<small>Over MQTT, found by itself</small></div><span class="ctl"><label class="sw">'
                '<input type="hidden" name="mqtt_on" value="False"><input type="checkbox" name="mqtt_on" value="True"%s '
                'aria-label="Home Assistant"><span></span></label></span></div>%s'
                '<div class="fl"><input name="mqtt_host" value="%s" maxlength="63" placeholder="%s, like 192.168.1.20" '
                'aria-label="%s" autocomplete="off" autocapitalize="off" spellcheck="false">'
                '<input name="mqtt_port" value="%s" maxlength="5" inputmode="numeric" placeholder="%s 1883" '
                'aria-label="%s"></div>'
                '<div class="fl"><input name="mqtt_user" value="%s" maxlength="64" placeholder="%s" aria-label="%s" '
                'autocomplete="off" autocapitalize="off" spellcheck="false">'
                '<input type="password" name="mqtt_password" maxlength="128" placeholder="%s" aria-label="%s" '
                'autocomplete="new-password"></div>'
                '<div class="status"><span class="dot %s"></span><span>%s</span></div>'
                '<div class="buttons pad"><button class="pri" name="action" value="save">Save</button>%s</div></form>'
                % (icon('home'), e(LABELS['mqtt_on']), q, ' checked' if on else '', tipbox,
                   e(current.get('mqtt_host') or ''), e(LABELS['mqtt_host']), e(LABELS['mqtt_host']),
                   e(current.get('mqtt_port') or ''), e(LABELS['mqtt_port']), e(LABELS['mqtt_port']),
                   e(current.get('mqtt_user') or ''), e(LABELS['mqtt_user']), e(LABELS['mqtt_user']),
                   e(LABELS['mqtt_password'] + (' · saved' if saved_pw else '')), e(LABELS['mqtt_password']),
                   dot, e(words_),
                   '<button class="danger" name="action" value="forget">Forget Password</button>' if saved_pw else ''))


def _when(ts):
    if not ts:
        return ''
    t = datetime.fromtimestamp(ts)
    today = datetime.now().date()
    day = '' if t.date() == today else ('Yesterday ' if (today - t.date()).days == 1 else t.strftime('%b %-d '))
    return day + t.strftime('%-I:%M %p')


def health_card(h, wifi_status=None):
    rows = []
    if h is not None:
        rows.append(('restart', 'Last Start', '%s · %s' % (_when(h.trail.get('started')),
                                                         healthmod.ended_words(h.ended, _when))))
        bad = [s for s in h.starts()[1:] if s.get('how') in ('power', 'crashed')]
        if bad:
            rows.append(('alert', 'Unexpected Restarts', '%d of the last %d starts' % (len(bad), len(h.starts()) - 1)))
    t = healthmod.cpu_temp()
    if t is not None:
        rows.append(('temp', 'Processor', '%d°F (%d°C)' % (round(t * 9 / 5 + 32), round(t))))
    space = healthmod.card_space()
    if space:
        rows.append(('download', 'Memory Card', '%s free of %s' % (healthmod.size_words(space[0]),
                                                                  healthmod.size_words(space[1]))))
    mem = healthmod.memory()
    if mem:
        rows.append(('system', 'Memory', '%s free of %s' % (healthmod.size_words(mem[0]), healthmod.size_words(mem[1]))))
    if h is not None and wifi_status and wifi_status.get('adapter'):
        n = h.wifi_resets
        rows.append(('network', 'Wi-Fi Resets', 'None since the last start' if not n else
                     '%d since the last start, the last %s' % (n, _when(h.wifi_reset_at))))
    if not rows:
        return ''
    body = ''.join('<div class="kv"><span>%s%s</span><span>%s</span></div>' % (icon(i), e(k), e(v)) for i, k, v in rows)
    if h is not None and len(h.starts()) > 1:
        body += ('<details class="net"><summary><span class="name">Recent Starts</span></summary>%s</details>'
                 % ''.join('<div class="kv"><span>%s</span><span>%s</span></div>'
                           % (e(_when(s.get('at'))), e(healthmod.ended_words(s, _when))) for s in h.starts()[:10]))
    return card('Health', 'eye', body)


def nav_html(tabs):
    return ''.join('<a href="#%s" data-tab="%s">%s<span>%s<small>%s</small></span></a>'
                   % (k, k, icon(k), e(name), e(hint)) for k, name, _, hint in tabs)


def page(current, state, saved=False, find='', results=None, error=None, status=None,
         wifi=None, wifi_note='', facts=None, can_restart=False, start='', wx=None, extras=None):
    facts = facts if facts is not None else {}
    wx = wx or {}
    st = wifi.status() if wifi else None
    tabs = [t for t in TABS if t[0] != 'lights' or current.get('lights_url')]
    bodies = {
        'screen': cards('screen', current) + message_card(current, (extras or {}).get('board'))
                  + reminders_card(current),
        'look': cards('look', current),
        'weather': weather_tab(current, find, results, error, wx),
        'lights': cards('lights', current),
        'sound': sound_tab(current, (extras or {}).get('voice')),
        'network': (network_tab(st, facts.get('wired'), wifi_note) if wifi else
                    '<p class="note">Network settings are not available here.</p>')
                   + notify_card(current, (extras or {}).get('notify')) + mqtt_card(current, (extras or {}).get('mqtt')),
        'system': health_card((extras or {}).get('health'), st) + system_tab(current, status, facts, can_restart),
        'words': words_tab(current),
    }
    html_tabs = ''.join('<section class="tab" id="tab-%s"><h2>%s</h2><p class="lead">%s</p>%s</section>'
                        % (k, e(name), e(lead), bodies[k]) for k, name, lead, _ in tabs)
    look = LOOKS.get(current.get('lcd_look'), LOOKS['positive'])
    fill = {
        'LOGO': icon('weather'),
        'SUN': icon('moon', 'i sun'),     # shown in light: press for dark
        'MOON': icon('sun', 'i moon'),    # shown in dark: press for light
        'CHECK': icon('check'),
        'NAME': e(facts.get('name') or ''),
        'WXSTATE': e(wx.get('state', '')),
        'WXPILL': e(wx.get('pill', 'Version %s' % __version__)),
        'CW': str(CANVAS[0]), 'CH': str(CANVAS[1]),
        'ALT': e(state['text']),
        'NAV': nav_html(tabs),
        'START': e(start or ('weather' if find else '')),
        'BANNER': '<div class="banner">Saved. The screen has changed.</div>' if saved else '',
        'TABS': html_tabs,
        'FONT': _js(FONT), 'LOOK': _js(look), 'STATE': _js(state),
    }
    # One pass over the template alone: a town or a network name that spells
    # %%STATE%% is never read as a slot.
    return re.sub(r'%%([A-Z]+)%%', lambda m: fill[m.group(1)], PAGE)


def _js(value):
    """JSON for inside a <script>: '<' escaped, so no text from the screen can
    close the script tag."""
    return json.dumps(value).replace('<', '\\u003c')


class Shown:
    """The last frame drawn, as the screen has it: the character codes sent
    for each line, the 8 custom shapes loaded, and the backlight color."""

    def __init__(self):
        self._lock = threading.Lock()
        blank = list(lcd.encode(' ' * 16))
        self._state = {'codes': [blank, blank], 'glyphs': bigdigits.glyphs('rounded'),
                       'color': 'white', 'text': ''}

    def set(self, line1, line2, color, style, glyphs=None):
        state = {'codes': [list(lcd.encode(line1)), list(lcd.encode(line2))],
                 'glyphs': [list(g) for g in glyphs] if glyphs is not None else bigdigits.glyphs(style or 'rounded'),
                 'color': str(color),
                 'level': getattr(color, 'level', 1.0) if str(color) != 'off' else 0.0,
                 'effect': getattr(color, 'effect', 'steady'),
                 'text': (lcd.as_text(line1, bigdigits.preview_map(style or 'rounded')).strip() + ' / '
                          + lcd.as_text(line2, bigdigits.preview_map(style or 'rounded')).strip())}
        with self._lock:
            self._state = state

    def get(self):
        with self._lock:
            return dict(self._state)


def history_json(past, cfg, now_ts):
    """The last day of readings for the graphs, in the person's units, and
    today's and this month's records as rows of text."""
    rows = past.series(now_ts) if past else []
    i = {k: n + 1 for n, k in enumerate(('temperature_f', 'humidity_pct', 'wind_mph', 'wind_gust_mph',
                                         'pressure_in_hg', 'rain_today_in'))}

    def col(key, conv):
        return [None if r[i[key]] is None else float(conv(r[i[key]])) for r in rows]
    tconv = (lambda f: round((f - 32) * 5 / 9, 1)) if cfg.get('temp_unit') == 'c' else (lambda f: round(f, 1))
    wk, wname = readings.WIND.get(cfg.get('wind_unit') or 'mph', readings.WIND['mph'])
    pconv = (lambda p: round(p * 33.86389, 1)) if cfg.get('pressure_unit') == 'hpa' else (lambda p: round(p, 3))
    out = {'t': [r[0] for r in rows],
           'temp': col('temperature_f', tconv),
           'wind': col('wind_mph', lambda v: round(v * wk, 1)),
           'gust': col('wind_gust_mph', lambda v: round(v * wk, 1)),
           'pressure': col('pressure_in_hg', pconv),
           'units': {'temp': readings.temp_unit(cfg), 'wind': wname,
                     'pressure': 'hPa' if cfg.get('pressure_unit') == 'hpa' else 'inHg'},
           'records': []}
    if past:
        now = datetime.fromtimestamp(now_ts)
        day, month = past.today(now) or {}, past.month(now)
        u = readings.temp_unit(cfg)
        rec = out['records']
        if day.get('high_f') is not None:
            rec.append(['High today', '%s%s at %s' % (readings.temp(day['high_f'], cfg), u, day.get('high_at'))])
            rec.append(['Low today', '%s%s at %s' % (readings.temp(day['low_f'], cfg), u, day.get('low_at'))])
        if day.get('gust_mph') is not None:
            rec.append(['Top gust today', '%s %s at %s' % (readings.wind(day['gust_mph'], cfg), wname,
                                                            day.get('gust_at'))])
        if day.get('rain_in') is not None:
            rec.append(['Rain today', readings.rain(day['rain_in'], cfg)])
        names = {'warmest': ('Warmest this month', lambda v: '%s%s' % (readings.temp(v, cfg), u)),
                 'coldest': ('Coldest this month', lambda v: '%s%s' % (readings.temp(v, cfg), u)),
                 'gustiest': ('Top gust this month', lambda v: '%s %s' % (readings.wind(v, cfg), wname)),
                 'wettest': ('Wettest day this month', lambda v: readings.rain(v, cfg))}
        for k, (label, fmt) in names.items():
            if k in month and not (k == 'wettest' and not month[k]['value']):
                rec.append([label, '%s on %s' % (fmt(month[k]['value']), history_day(month[k]['day']))])
    return out


def history_day(iso):
    d = datetime.fromisoformat(iso)
    return '%s %d' % (d.strftime('%b'), d.day)


def handler(settings, shown, geocode=sources.geocode, state_dir=None, wifi=None,
            facts=None, restart=None, weather=None, find_units=None, history=None, player=None, ring=None,
            extras=None):
    extras = extras or {}
    facts = facts or system_facts
    weather = weather or (lambda: {})

    def wx():
        try:
            return weather() or {}
        except Exception:
            return {}

    def units():
        """Every WeatherLink Live that answers, each asked for its temperature."""
        found = []
        for name, host in (find_units or discover.find)():
            try:
                t = sources.wll_station(host).get('temperature_f')
            except Exception:
                t = None
            found.append({'name': name, 'host': host, 'temperature': t})
        return found

    def status():
        if not state_dir:
            return None
        try:
            with open(os.path.join(state_dir, 'update.json')) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def render(**kw):
        try:
            box = facts()
        except Exception:
            box = {}
        return page(settings.current(), shown.get(), status=status(), wifi=wifi, facts=box,
                    can_restart=restart is not None, wx=wx(), extras=extras, **kw)

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, kind='text/html; charset=utf-8', extra=()):
            data = body.encode('utf-8')
            self.send_response(code)
            self.send_header('content-type', kind)
            self.send_header('cache-control', 'no-store')
            self.send_header('content-length', str(len(data)))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_bytes(self, code, data, kind):
            self.send_response(code)
            self.send_header('content-type', kind)
            self.send_header('cache-control', 'no-store')
            self.send_header('content-length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _go(self, where):
            return self._send(303, '', extra=[('location', where)])

        def do_GET(self):
            path = urllib.parse.urlparse(self.path)
            if path.path == '/':
                q = urllib.parse.parse_qs(path.query or '')
                note = ('<div class="banner">Sent. The line above changes as it connects.</div>'
                        if q.get('wifi') == ['1'] else '')
                find = (q.get('find') or [''])[-1].strip()[:80]
                results, error = None, None
                if find:
                    try:
                        results = geocode(find)
                    except Exception as ex:
                        error = str(ex) or ex.__class__.__name__
                return self._send(200, render(saved=q.get('saved') == ['1'], find=find, results=results,
                                              error=error, wifi_note=note, start='network' if note else ''))
            if path.path == '/now':
                return self._send(200, json.dumps(shown.get()), 'application/json')
            m = re.fullmatch(r'/sounds/([a-z0-9-]{1,24}|custom:\d{1,2})\.(wav|json)', urllib.parse.unquote(path.path))
            if m:
                cur = settings.current()
                sid, kind = m.group(1), m.group(2)
                steps = sound.steps_for(sid, cur.get('custom_sounds'))
                if kind == 'json':
                    if not steps:
                        return self._send(404, 'Not found', 'text/plain; charset=utf-8')
                    return self._send(200, json.dumps(steps), 'application/json')
                # What the clock's own speaker would play: the recording on a
                # USB speaker, the tones on a pin.
                use = 'alarm' if urllib.parse.parse_qs(path.query or '').get('use') == ['alarm'] else 'alerts'
                if sound.output(cur, use)[0] in ('pin', 'pwm', 'active') and steps:
                    data = sound.wav(sound.synth(steps, wave='square'))
                else:
                    data = sound.wav_for(sid, cur.get('custom_sounds'))
                if not data:
                    return self._send(404, 'Not found', 'text/plain; charset=utf-8')
                return self._send_bytes(200, data, 'audio/wav')
            if path.path == '/backup':
                mine = {k: v for k, v in settings.saved().items() if k not in settings_mod.NOT_BACKED_UP}
                data = json.dumps({'format': 'weather-clock-backup', 'version': 1, 'clock': socket.gethostname(),
                                   'from_version': __version__, 'saved_at': datetime.now().isoformat(timespec='seconds'),
                                   'settings': mine}, indent=2).encode()
                self.send_response(200)
                self.send_header('content-type', 'application/json')
                self.send_header('cache-control', 'no-store')
                self.send_header('content-disposition', 'attachment; filename="weather-clock-backup-%s.json"'
                                 % datetime.now().strftime('%Y-%m-%d'))
                self.send_header('content-length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path.path == '/timer':
                left = ring.timer_left() if ring is not None else None
                return self._send(200, json.dumps({'left': None if left is None else round(left)}), 'application/json')
            if path.path == '/history':
                return self._send(200, json.dumps(history_json(history, settings.current(), time.time())),
                                  'application/json')
            if path.path == '/weather':
                w = wx()
                return self._send(200, json.dumps({k: w.get(k, '') for k in ('text', 'state', 'pill')}),
                                  'application/json')
            if path.path == '/wifi' and wifi:
                st = wifi.status()
                return self._send(200, json.dumps({'text': wifi_words(st),
                                                   'state': (st or {}).get('state', 'none')}),
                                  'application/json')
            return self._send(404, 'Not found', 'text/plain; charset=utf-8')

        def do_POST(self):
            where = urllib.parse.urlparse(self.path).path
            known = {'/', '/place', '/update', '/tuning', '/tuning/tone', '/tuning/play', '/words', '/pictures', '/test/picture', '/restore', '/timer', '/davis/find', '/davis/cloud', '/sound/play', '/sound/stop', '/sound/test',
                     '/test/alert', '/test/alarm', '/test/color', '/message', '/reminders', '/speak', '/notify/test',
                     '/mqtt', '/voice'} | \
                    ({'/wifi'} if wifi else set()) | ({'/restart'} if restart else set())
            if where not in known:
                return self._send(404, 'Not found', 'text/plain; charset=utf-8')
            n = int(self.headers.get('content-length') or 0)
            if n > (65536 if where == '/words' else 262144 if where == '/restore' else 16384 if where == '/reminders'
                    else 4096):
                return self._send(413, 'Too large', 'text/plain; charset=utf-8')
            raw = self.rfile.read(n).decode('utf-8', 'replace')
            if where == '/restore':
                try:
                    file = json.loads(raw)
                except ValueError:
                    file = None
                if not isinstance(file, dict) or file.get('format') != 'weather-clock-backup' \
                        or not isinstance(file.get('settings'), dict):
                    return self._send(400, json.dumps({'error': 'That is not a weather clock backup.'}), 'application/json')
                mine = {k: v for k, v in file['settings'].items() if k not in settings_mod.NOT_BACKED_UP}
                if 'pictures' in mine:                     # before the words, which may name them
                    pictures.use(settings.update({'pictures': mine.pop('pictures')}).get('pictures'))
                kept = settings.update(mine)
                return self._send(200, json.dumps({'ok': True, 'restored': len(kept) + ('pictures' in file['settings'])}),
                                  'application/json')
            form = urllib.parse.parse_qs(raw, keep_blank_values=True)
            form = {k: v[-1] for k, v in form.items()}
            if where == '/words':
                try:
                    mine = json.loads(form.get('words') or '{}')
                except ValueError:
                    return self._send(400, json.dumps({'error': 'Those words could not be read'}), 'application/json')
                if form.get('pictures'):
                    try:
                        pics = pictures.clean(json.loads(form['pictures']))
                    except ValueError:
                        pics = None
                    if pics is not None:
                        pictures.use(settings.update({'pictures': pics}).get('pictures'))
                kept = settings.update({'words': mine, 'words_language': form.get('language') or ''})
                return self._send(200, json.dumps({'ok': True, 'changed': len(kept.get('words') or {})}),
                                  'application/json')
            if where == '/tuning':
                kept = settings.update({'speaker_tuning': form.get('tuning') or '{}'})
                return self._send(200, json.dumps({'ok': True, 'tuning': kept.get('speaker_tuning')}),
                                  'application/json')
            if where in ('/tuning/tone', '/tuning/play'):
                if player is None:
                    return self._send(400, json.dumps({'error': 'No speaker here'}), 'application/json')
                tune = tuning.clean(form.get('tuning')) if form.get('tuned') == '1' else None
                if tune is not None and form.get('tuning') is None:
                    tune = settings.current().get('speaker_tuning')
                if where == '/tuning/tone':
                    try:
                        hz = int(float(form.get('hz') or 0))
                    except ValueError:
                        hz = 0
                    if not tuning.CUT_HZ[0] <= hz <= tuning.CUT_HZ[1]:
                        return self._send(400, json.dumps({'error': 'From 60 to 12,000 Hz'}), 'application/json')
                    why = player.play_tone(hz, settings.current(), tune=tune)
                else:
                    why = player.play_compare(form.get('sound') or '', settings.current(), tune=tune)
                return self._send(400 if why else 200, json.dumps({'error': why} if why else {'ok': True}),
                                  'application/json')
            if where == '/timer':
                if ring is None:
                    return self._send(400, json.dumps({'error': 'The timer runs on the clock itself'}), 'application/json')
                if form.get('action') == 'cancel':
                    ring.cancel_timer()
                else:
                    try:
                        mins = float(form.get('minutes') or 0)
                    except ValueError:
                        mins = 0
                    if not 0 < mins <= 600:
                        return self._send(400, json.dumps({'error': 'From 1 to 600 minutes'}), 'application/json')
                    ring.start_timer(round(mins * 60))
                left = ring.timer_left()
                return self._send(200, json.dumps({'left': None if left is None else round(left)}), 'application/json')
            if where in ('/pictures', '/test/picture'):
                rows = None
                if form.get('rows'):
                    try:
                        rows = pictures.clean_rows(json.loads(form['rows']))
                    except ValueError:
                        rows = None
                if where == '/test/picture':
                    if ring is None or rows is None:
                        return self._send(400, json.dumps({'error': 'Shows on the clock itself'}), 'application/json')
                    ring.test_picture(str(form.get('label') or '')[:16], rows)
                    return self._send(200, json.dumps({'ok': True}), 'application/json')
                name = str(form.get('name') or '').strip().lower()
                mine = dict(settings.current().get('pictures') or {})
                if form.get('delete'):
                    mine.pop(name, None)
                else:
                    if not pictures.NAME.match(name) or name in pictures.RESERVED:
                        return self._send(400, json.dumps({'error': 'A name is lowercase letters and digits, '
                                                                    'starting with a letter, like cat or arrow2'}),
                                          'application/json')
                    if form.get('new') and pictures.known(name):
                        return self._send(400, json.dumps({'error': 'There is a picture called %s already' % name}),
                                          'application/json')
                    if rows is None:
                        return self._send(400, json.dumps({'error': 'That picture could not be read'}), 'application/json')
                    mine[name] = rows
                kept = settings.update({'pictures': mine}).get('pictures') or {}
                pictures.use(kept)
                return self._send(200, json.dumps({'ok': True, 'pictures': pictures.catalog(kept)}), 'application/json')
            if where == '/sound/play':
                if player is None:
                    return self._send(400, json.dumps({'error': 'No speaker here'}), 'application/json')
                steps = None
                if form.get('steps'):
                    try:
                        steps = sound.clean_steps(json.loads(form['steps']))
                    except ValueError:
                        steps = None
                    if not steps:
                        return self._send(400, json.dumps({'error': 'That sound has a step it cannot play'}),
                                          'application/json')
                use = 'alarm' if form.get('use') == 'alarm' else 'alerts'
                why = player.play(form.get('id') or '', settings.current(), steps=steps, use=use)
                return self._send(400 if why else 200, json.dumps({'error': why} if why else {'ok': True}),
                                  'application/json')
            if where == '/sound/test':
                if player is None:
                    return self._send(400, json.dumps({'error': 'No speaker here'}), 'application/json')
                try:
                    plan = sound.clean_test(form)
                except ValueError:
                    return self._send(400, json.dumps({'error': 'Check the pitches and volume'}), 'application/json')
                why, played = player.play_test(plan, settings.current())
                if why:
                    return self._send(400, json.dumps({'error': why}), 'application/json')
                schedule = [[round(a), round(b), ms] for a, b, ms in sound.test_schedule(plan)]
                return self._send(200, json.dumps({'ok': True, 'volume': played, 'schedule': schedule}),
                                  'application/json')
            if where in ('/test/alert', '/test/alarm', '/test/color'):
                if ring is None:
                    return self._send(400, json.dumps({'error': 'Tests run on the clock itself'}), 'application/json')
                if where == '/test/alarm':
                    ring.test_alarm(settings.current())
                elif where == '/test/color':
                    if form.get('name') not in dict(SHOWN):
                        return self._send(400, json.dumps({'error': 'No such color'}), 'application/json')
                    rgb = None
                    if form.get('rgb'):
                        got = (light_mod.clean_mix({form['name']: form['rgb'].split(',')}) or {})
                        rgb = got.get(form['name'])
                        if rgb is None:
                            return self._send(400, json.dumps({'error': 'Not a color'}), 'application/json')
                    ring.test_color(form['name'], rgb=rgb)
                else:
                    try:
                        ring.test_alert(form.get('tier') or '')
                    except ValueError:
                        return self._send(400, json.dumps({'error': 'No such alert level'}), 'application/json')
                return self._send(200, json.dumps({'ok': True}), 'application/json')
            if where == '/message':
                board = extras.get('board')
                if board is None:
                    return self._send(404, 'Not found', 'text/plain; charset=utf-8')
                if form.get('action') == 'clear':
                    board.clear()
                    return self._go('/#screen')
                problem = board.set(form.get('text'), form.get('minutes') or 60)
                if problem:
                    return self._send(400, render(start='screen', saved=False).replace(
                        '<section class="tab" id="tab-screen">',
                        '<section class="tab" id="tab-screen"><div class="warn">%s</div>' % e(problem), 1))
                return self._go('/?saved=1#screen')
            if where == '/reminders':
                kept = settings.update({'reminders': form.get('reminders') or '[]'})
                if 'reminders' not in kept:
                    return self._send(400, json.dumps({'error': 'Those reminders could not be read.'}),
                                      'application/json')
                return self._send(200, json.dumps({'ok': True, 'count': len(kept['reminders'])}), 'application/json')
            if where == '/speak':
                if ring is None:
                    return self._send(404, json.dumps({'error': 'Not here'}), 'application/json')
                cur = settings.current()
                why = None
                if sound.output(cur)[0] == 'off':
                    why = 'Pick a speaker first.'
                elif sound.output(cur)[0] != 'usb':
                    why = 'Talking needs the speaker amp or a USB sound card.'
                elif not speech.natural(cur) and not speech.available():
                    why = 'The voice installs with the next update.'
                if why:
                    return self._send(200, json.dumps({'error': why}), 'application/json')
                ring.talk()
                return self._send(200, json.dumps({'ok': True}), 'application/json')
            if where == '/notify/test':
                note = extras.get('notify')
                why = note.send('Weather Clock Test', 'Notifications from the weather clock are working.',
                                'default', 'white_check_mark') if note else 'Not here'
                return self._send(200, json.dumps({'error': why} if why else {'ok': True}), 'application/json')
            if where == '/voice':
                if form.get('action') == 'forget':
                    settings.update({'elevenlabs_key': '', 'speech_engine': 'espeak'})
                    return self._go('/?saved=1#sound')
                # An empty key keeps the saved one: the page never has it to send back.
                change = {k: form[k] for k in ('speech_engine', 'elevenlabs_voice', 'elevenlabs_model', 'speech_voice',
                                               'speech_speed') if k in form}
                key = form.get('elevenlabs_key', '').strip()
                if key:
                    if not TEXT['elevenlabs_key'].fullmatch(key):
                        return self._send(400, 'That API key has characters an ElevenLabs key cannot have.',
                                          'text/plain; charset=utf-8')
                    change['elevenlabs_key'] = key
                    speech.last_error = None
                settings.update(change)
                return self._go('/?saved=1#sound')
            if where == '/mqtt':
                if form.get('action') == 'forget':
                    settings.update({'mqtt_password': ''})
                    return self._go('/?saved=1#network')
                # An empty password keeps the saved one: the page never has it to send back.
                change = {k: form.get(k, '') for k in ('mqtt_on', 'mqtt_host', 'mqtt_port', 'mqtt_user')}
                if form.get('mqtt_password', '').strip():
                    change['mqtt_password'] = form['mqtt_password']
                bad = [k for k in ('mqtt_host', 'mqtt_port', 'mqtt_user', 'mqtt_password')
                       if form.get(k, '').strip() and not TEXT[k].fullmatch(form[k].strip())]
                if bad:
                    return self._send(400, 'That address, port, user name or password has characters it cannot have.',
                                      'text/plain; charset=utf-8')
                settings.update(change)
                return self._go('/?saved=1#network')
            if where == '/sound/stop':
                if ring is not None:
                    ring.stop()
                elif player is not None:
                    player.stop()
                return self._send(200, json.dumps({'ok': True}), 'application/json')
            if where == '/davis/find':
                return self._send(200, json.dumps({'units': units()}), 'application/json')
            if where == '/davis/cloud':
                if form.get('action') == 'remove':
                    settings.update({'davis_key': '', 'davis_secret': '', 'davis_station': ''})
                    return self._go('/?saved=1#weather')
                # An empty key or secret keeps the saved one: the page never
                # has them to send back.
                change = {k: form.get(k, '') for k in ('davis_key', 'davis_secret') if form.get(k, '').strip()}
                change['davis_station'] = form.get('davis_station', '')
                change['weather_source'] = 'davis_cloud'
                bad = [k for k in ('davis_key', 'davis_secret', 'davis_station')
                       if form.get(k, '').strip() and not TEXT[k].fullmatch(form[k].strip())]
                if bad:
                    return self._send(400, 'That key, secret or station ID has characters it cannot have.',
                                      'text/plain; charset=utf-8')
                settings.update(change)
                return self._go('/?saved=1#weather')
            if where == '/wifi':
                action = form.get('action')
                ssid = form.get('ssid') or ''
                problem = wifi.ask(action, ssid or form.get('other') or '', form.get('password') or '',
                                   not ssid)
                if problem:
                    note = '<div class="warn">%s</div>' % e(problem)
                    return self._send(400, render(wifi_note=note, start='network'))
                return self._go('/?wifi=1#network' if action == 'connect' else '/#network')
            if where == '/place':
                if not settings.update({'location': form}):
                    return self._send(400, 'That place could not be used.', 'text/plain; charset=utf-8')
                return self._go('/?saved=1#weather')
            if where == '/update':
                action = form.get('action')
                if action not in ('check', 'install') or not state_dir:
                    return self._send(400, 'Unknown request', 'text/plain; charset=utf-8')
                # The updater (root, started by a systemd path unit) reads
                # only this one word; it never runs anything named here.
                with open(os.path.join(state_dir, 'update-request'), 'w') as f:
                    f.write(action)
                return self._go('/#system')
            if where == '/restart':
                self._go('/#system')
                restart()
                return None
            kept = settings.update(form)
            if self.headers.get('x-auto') == '1':           # one menu, sent by the page's script
                return self._send(200 if kept else 400, json.dumps({'kept': sorted(kept)}), 'application/json')
            return self._go('/?saved=1')

        def log_message(self, *args):
            pass                          # quiet: a phone polling /now every second

    return H


def restart_soon(delay=1.0):
    """Stop the clock program a moment after answering; systemd starts it
    again (Restart=always), so the page comes back by itself."""
    threading.Timer(delay, os._exit, (0,)).start()


def serve(settings, shown, port=80, host='0.0.0.0', state_dir=None, geocode=sources.geocode, wifi=None,
          facts=None, restart=None, weather=None, history=None, player=None, ring=None, extras=None):
    srv = ThreadingHTTPServer((host, port), handler(settings, shown, geocode, state_dir, wifi, facts, restart,
                                                    weather, history=history, player=player, ring=ring,
                                                    extras=extras))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
