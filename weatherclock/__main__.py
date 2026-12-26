"""Run the clock.

  python3 -m weatherclock                 settings from /etc/weather-clock.json
  python3 -m weatherclock --preview       draw in this terminal (on a Mac)
  python3 -m weatherclock --config FILE   settings from FILE
  python3 -m weatherclock --test-colors   step through every backlight color

The settings page is on port 80 (`web_port` in the settings; 0 turns it
off). With --preview it is off unless --web-port names a port.
"""

import argparse
import json
import os
import signal
import socket
import sys
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import alarms, alarmui, bigdigits, buttons, glow, health, mqtt, netinfo, notify, pictures, reminders, rtc, words, stopping, history, light, livewind, readings, ring, sound, lcd, screens, settings, sources, timesync, weather, web, wide, wifi

CONFIG = '/etc/weather-clock.json'


def load_settings(path):
    if path and os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


class Display:
    """One `draw(line1, line2, color, style)` whatever is on the other end."""

    def __init__(self, cfg):
        kind = cfg.get('screen', 'preview')
        self.style = cfg.get('digit_style', 'rounded')
        self.tall = False                          # a 20x4: the clock draws four rows (wide.py)
        if kind == 'preview':
            self.preview = lcd.Preview(pieces=bigdigits.preview_map(self.style))
            self.tall = cfg.get('screen_type') == 'serlcd' and cfg.get('serlcd_size') == '20x4'
            return
        self.preview = None
        if kind == 'serlcd' or cfg.get('screen_type') == 'serlcd':   # the install file, or the settings page
            from . import serlcd
            try:
                self.screen = self.light = serlcd.open_screen(cfg, glyphs=bigdigits.glyphs(self.style))
                self.tall = getattr(self.screen, 'rows', 2) == 4
                return
            except OSError as err:
                if kind == 'serlcd':
                    raise SystemExit('screen serlcd: %s' % err)
                print('SerLCD not found (%s); using the installed screen' % err, flush=True)
        if kind == 'gpio':
            g = cfg['gpio']
            bus = lcd.GpioBus(g['rs'], g['e'], g['d4'], g['d5'], g['d6'], g['d7'],
                              g.get('d0'), g.get('d1'), g.get('d2'), g.get('d3'))
        elif kind == 'i2c':
            i = cfg.get('i2c', {})
            bus = lcd.I2cBus(i.get('bus', 0), int(str(i.get('address', '0x27')), 0))
        else:
            raise SystemExit('screen must be preview, gpio, i2c or serlcd, not %r' % kind)
        self.screen = lcd.Hd44780(bus, glyphs=bigdigits.glyphs(self.style))
        b = cfg.get('backlight')
        if not b:
            self.light = lcd.NoBacklight()
        elif b.get('dimming', True):               # its own process: dims, fades, animates
            self.light = glow.GlowBacklight(b['red'], b['green'], b['blue'], b.get('active_low', False))
        else:
            self.light = lcd.RgbBacklight(b['red'], b['green'], b['blue'], b.get('active_low', False))

    def draw(self, line1, line2, color, style=None, glyphs=None, rows=None):
        """`glyphs`: 8 pictures of this frame's own (the alarm's screens, a
        phrase's picture), else the style's: the big digits' pieces or the
        weather pictures. Loaded only when they differ from what is loaded,
        which also picks up a picture edited on the settings page."""
        if style and style != self.style:          # chosen on the settings page
            self.style = style
            if self.preview:
                self.preview.pieces = bigdigits.preview_map(style)
        if glyphs is None:
            glyphs = bigdigits.glyphs(self.style)
        key = tuple(map(tuple, glyphs))
        if not self.preview and key != getattr(self, '_own', None):
            self._own = key
            self.screen.glyphs = [list(g) for g in glyphs]
            self.screen.load_glyphs(self.screen.glyphs)
        if self.preview:
            self.preview.draw(line1, line2, color, rows=rows)
        else:
            if rows is not None and hasattr(self.screen, 'show_rows'):
                self.screen.show_rows(rows)
            else:
                self.screen.show(line1, line2)
            self.light.set(color)


def address():
    """This box's address on the home network, for the setup screen. Opening a
    UDP socket toward the internet sends nothing; it only asks the system
    which address it would use."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 80))
            return s.getsockname()[0]
    except OSError:
        return 'No network'


def zone(current):
    """The town's own time zone, so a box set to another town keeps its time
    without anybody changing the system's. None: the system's own."""
    loc = current.get('location')
    try:
        return ZoneInfo(loc['timezone']) if loc else None
    except Exception:
        return None


def test_colors(display):
    for c in screens.COLORS:
        display.draw(screens.fit('Color test'), screens.fit(c), c)
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser(prog='weatherclock')
    ap.add_argument('--config', default=CONFIG)
    ap.add_argument('--preview', action='store_true')
    ap.add_argument('--test-colors', action='store_true')
    ap.add_argument('--web-port', type=int)
    args = ap.parse_args()

    cfg = load_settings(args.config)
    if args.preview:
        cfg['screen'] = 'preview'
    live = settings.Settings(cfg, None if args.preview else settings.state_path())
    display = Display(live.current())
    if args.test_colors:
        return test_colors(display)

    def say(reason):
        """Put what is happening on the screen (stopping.py)."""
        a, b = stopping.lines(reason)
        cur = live.current()
        color = (alarmui.shutdown_light(cur) if reason == 'poweroff'
                 else light.make(light.calm_name('clock', cur), cur))
        display.draw(screens.center(a), screens.center(b), color, style='icons')
    pictures.use(live.current().get('pictures'))
    words.use(live.current().get('words'))         # your own words from the first screen on
    say('start')                                   # before the weather and the network are up

    # Stopping: SIGTERM from systemd (a restart, an update, a reboot or a
    # shutdown) or Restart on the page. Only noted here; the loop below says
    # why on the screen and exits between two frames, never in the middle of
    # one.
    stop = {}
    signal.signal(signal.SIGTERM, lambda *_: stop.setdefault('why', None))

    def restart_from_page():
        stop['why'] = 'restart'
        web.restart_soon(delay=5)                  # in case the loop is stuck

    feed = weather.Feed()
    outlook = weather.Feed()      # forecast, sky and sun times (sources.Outlook)
    lights = weather.Feed()       # Home Lights, only where the install file names one

    # The feed is asked on its own thread: a slow answer (up to 10 s) must not
    # stop the clock. Which source it asks is read again every second, so a
    # town picked on the settings page is used at once.
    def ask():
        while True:
            try:
                current = live.current()
                feed.use(sources.choose(current))
                outlook.use(sources.choose_outlook(current))
                lights.use(sources.choose_lights(current))
                for f in (feed, outlook, lights):
                    f.poll()
            except Exception as e:                 # never let the thread die
                feed.error = str(e)
            time.sleep(1)
    threading.Thread(target=ask, daemon=True).start()

    names = {'feed': 'Station feed', 'nws': 'National Weather Service', 'open_meteo': 'Open-Meteo',
             'davis_wll': 'Davis WeatherLink Live', 'davis_cloud': 'Davis WeatherLink.com'}

    def weather_status():
        """The line under Source on the Weather tab, and the dot at the top."""
        src = sources.which(live.current())
        if src is None:
            return {'state': 'offline', 'text': 'Pick your town or a station', 'pill': 'Not set up'}
        name = names.get(src, src)
        if src == 'feed':                          # the feed's own name: dicksonweather.com
            from urllib.parse import urlparse
            name = urlparse(live.current().get('feed_url') or '').hostname or name
        w, ago = feed.current(), feed.heard_ago()
        if w is not None and ago is not None:
            stale = w.get('status') != 'live'
            lw = wind_now.latest() if live_host() else None
            if lw and time.monotonic() - lw['at'] <= livewind.FRESH:
                ago, name = time.monotonic() - lw['at'], name + ' · live wind'
            return {'state': 'stale' if stale else 'live',
                    'text': '%s · %s · updated %d s ago' % ('Old readings' if stale else 'Connected', name, ago),
                    'pill': 'Old readings' if stale else 'Weather live'}
        if feed.shown() is weather.LOADING:
            return {'state': 'loading', 'text': 'Connecting to %s' % name, 'pill': 'Loading'}
        why = (feed.error or '').strip()
        return {'state': 'offline', 'text': "Can't reach %s%s" % (name, ' · ' + why[:80] if why else ''),
                'pill': 'Weather offline'}

    # What the clock remembers (history.py): today's high and low, the
    # month's records, and two days of readings for the page's graphs.
    state = None if args.preview else os.path.dirname(settings.state_path())
    past = history.History(os.path.join(state, 'history.json') if state and os.path.isdir(state) else None)
    mine = alarms.Alarms()

    def live_host():
        cur = live.current()
        if sources.which(cur) == 'davis_wll' and cur.get('davis_live', True):
            return cur.get('davis_host')
        return None
    wind_now = livewind.LiveWind(live_host).start()
    player = sound.Player()
    bell = ring.Ring(player)

    # How the last run ended (health.py), messages and phone notifications.
    in_state = lambda name: os.path.join(state, name) if state and os.path.isdir(state) else None
    doctor = health.Health(in_state('health.json'))
    message = reminders.Board(in_state('message.json'))
    phone = notify.Notifier(live).start()
    if doctor.unexpected:
        seen = doctor.ended.get('last_seen')
        phone.restarted(doctor.ended, live.current(),
                        screens.clock_time(datetime.fromtimestamp(seen), live.current().get('time_format') or '12h')
                        if seen else '')

    def ha_state():
        """What Home Assistant shows (mqtt.py)."""
        cur, w = live.current(), feed.shown() or {}
        s = w.get('station') or {} if isinstance(w, dict) else {}
        alerts = (w.get('alerts') or []) if isinstance(w, dict) else []
        wifi_now = (net.current().get('wifi') or {}) if net else {}
        nxt = ring.next_alarm(cur, datetime.now(zone(cur)))
        msg = message.current()
        rnd = lambda v, n=1: None if v is None else round(v, n)
        return {'temperature': rnd(s.get('temperature_f')), 'humidity': rnd(s.get('humidity_pct'), 0),
                'wind': rnd(s.get('wind_mph')), 'pressure': rnd(s.get('pressure_in_hg'), 2),
                'alert': alerts[0].get('event') if alerts else 'None', 'wifi': wifi_now.get('rssi'),
                'next_alarm': screens.clock_time(nxt, cur.get('time_format') or '12h') + (
                    '' if nxt.date() == datetime.now(nxt.tzinfo).date() else ' ' + words.day(nxt)) if nxt else 'Off',
                'backlight': cur.get('calm_color'), 'alarm': 'ON' if cur.get('alarm_on') else 'OFF',
                'message': msg[0] if msg else ''}

    def ha_command(what, payload):
        if what == 'message':
            if payload.strip():
                message.set(payload, 60, source='home assistant')
            else:
                message.clear()
        elif what == 'backlight':
            live.update({'calm_color': payload})
        elif what == 'say':
            bell.talk()
        elif what == 'alarm':
            live.update({'alarm_on': payload.strip().upper() == 'ON'})
    net = None
    from . import __version__
    link = None if args.preview else mqtt.Link(
        live, ha_state, ha_command, name='Weather Clock', version=__version__,
        colors=[v for v, _ in settings.CHOICES['calm_color']]).start()

    shown = web.Shown()
    wifi_client = None if args.preview else wifi.Client()
    port = args.web_port if args.web_port is not None else (
        0 if args.preview else cfg.get('web_port', 80))
    if port:
        try:
            state = None if args.preview else os.path.dirname(settings.state_path())
            web.serve(live, shown, port, state_dir=state if state and os.path.isdir(state) else None,
                      wifi=wifi_client,
                      restart=None if args.preview else restart_from_page,
                      weather=weather_status, history=past, player=player, ring=bell,
                      extras={'health': doctor, 'notify': phone, 'board': message, 'mqtt': link})
        except OSError as e:                       # the clock matters more than the page
            print('settings page not started on port %d: %s' % (port, e), flush=True)

    clock = timesync.TimeCheck(check=cfg.get('time_check'))
    rotation = screens.Rotation()                  # which screen is up, held for its full time
    here, here_at = address(), time.monotonic()
    keys = None if args.preview else buttons.Buttons().start(live.current())

    def poweroff():
        """Held 10 seconds: ask the root path unit to shut the box down
        (deploy/weather-clock-poweroff.path); the clock cannot itself."""
        state = os.path.dirname(settings.state_path())
        try:
            with open(os.path.join(state, 'poweroff-request'), 'w') as f:
                f.write('button\n')
        except OSError as e:
            print('shut down not asked: %s' % e, flush=True)
    ui = buttons.Ui(poweroff=None if args.preview else poweroff)
    board_note, board_at = {}, -1e9               # the battery clock module (rtc.board_status)
    worded = pictured = object()                   # the Language tab's words and pictures last used
    net = netinfo.NetInfo().start()
    shown_msg, phone_at = None, -1e9                # the message last put up as a note; alerts last checked
    dark, note = False, None                       # Backlight Off/On from a button; a moment's message
    warmed = None                                  # the sounds and tuning last tuned ahead (Player.warm)
    wifi_seen, wifi_reset, wifi_at = False, None, -1e9   # the Wi-Fi watchdog's latest reset (wifi.py)
    while True:
        if 'why' in stop:
            try:
                stop['why'] = stop['why'] or stopping.why()
                doctor.stopped(stop['why'])         # the next start reads this run as ended cleanly
                say(stop['why'] or stopping.why())
                time.sleep(0.3)                    # the backlight's process catches up
            finally:
                sys.exit(0)
        now = live.current()
        t = time.monotonic()
        doctor.beat()
        bell.outlook = outlook.current()
        if not args.preview:
            player.ready(now)                      # the amp's switch pin, held off between sounds
            want = json.dumps([now.get(k) for k in ('speaker_tuning', 'sound_volume', 'alarm_sound', 'alert_sound',
                                                    'alarm2_sound', 'alarm3_sound', 'custom_sounds')], sort_keys=True)
            if want != warmed:
                warmed = want
                threading.Thread(target=player.warm, args=(now,), daemon=True).start()
        if keys:
            keys.update(now)
            for who, what in keys.take():
                try:
                    dark, said, changes = buttons.answer(who, what, now, bell, rotation, t,
                                                         datetime.now(zone(now)), dark, ui=ui)
                    note = said or note
                    if changes:
                        live.update(changes)
                        now = live.current()
                except Exception as e:             # a button never stops the clock
                    print('button: %s' % e, flush=True)
        if sources.which(now) is None and clock.known():
            if t - here_at > 30:                   # the address can arrive late
                here, here_at = address(), t
            frame = screens.setup_frame(here, t, now.get('calm_color'))
            tall = None
        else:
            local = datetime.now(zone(now))
            w = bell.with_test(feed.shown())          # a test alert from the settings page
            if live_host():
                w = livewind.overlay(w, wind_now.latest(), time.monotonic())
            st = (w or {}).get('station') or {}
            if clock.known() and (w or {}).get('status') == 'live':
                past.see(st, local, screens.clock_time(local, now.get('time_format', '12h')))
            if w and w.get('station'):
                w = dict(w, today=past.today(local), month=past.month(local),
                         local_alerts=mine.check(st, now, time.time(), past) if clock.known() else [],
                         trends={'temp': readings.temp_trend(past.change('temperature_f', 3600, time.time()))})
            if clock.known() and t - phone_at >= 2:
                phone_at = t
                try:
                    phone.check_alerts(w, now, local)
                except Exception as e:             # a phone never stops the clock
                    print('notify: %s' % e, flush=True)
            if now.get('words') is not worded or now.get('pictures') is not pictured:
                worded, pictured = now.get('words'), now.get('pictures')
                pictures.use(pictured)
                words.use(worded)
            if t - board_at >= 60:
                board_at = t
                try:
                    board_note = rtc.board_status()
                except Exception as e:             # the check never stops the clock
                    print('clock module check: %s' % e, flush=True)
            msg = message.current()
            seen = dict(now, clock_board_note=board_note.get('note'),
                        reminder_screens=reminders.screens(now.get('reminders'), local),
                        clock_message=msg[0] if msg else None)
            # A 20x4 has screens of its own (wide.py); everything laid over them
            # below (the alarm, a note, the network screen) is a 16x2 frame,
            # which shows in its middle, so each of those sets `tall` to None.
            got = wide.frame(local, w, seen, t=t, time_known=clock.known(), outlook=outlook.current(),
                             lights=lights.current(), rotation=rotation) if display.tall else None
            if got:
                tall, frame = got[0], ('', '', got[1])
            else:
                tall = None
                frame = screens.frame(local, w, seen, t=t, time_known=clock.known(), outlook=outlook.current(),
                                      lights=lights.current(), rotation=rotation)
            if clock.known():
                try:
                    bell.tick(w, now, local)
                except Exception as e:             # a speaker never stops the clock
                    print('sound: %s' % e, flush=True)
                alert = frame[2] if getattr(frame[2], 'tier', None) in ('warning', 'emergency') else None
                if bell.ringing:
                    frame, tall = alarmui.ringing(local, now, t, alert, timer=bell.timer_ringing), None
                elif bell.snoozed and bell.snooze_wall:
                    at = datetime.fromtimestamp(-(-bell.snooze_wall // 60) * 60, local.tzinfo)
                    frame, tall = alarmui.snoozed(local, now, at), None
                    if alert:
                        frame = frame[:2] + (alert,) + frame[3:]
                elif t < ui.morning_until and not alert:
                    frame, tall = alarmui.good_morning(local, now, outlook.current()), None
                else:
                    sun = bell.sunrise(now, local)
                    # The wake light gives way to an alert's color, never the other way.
                    if sun and getattr(frame[2], 'tier', None) is None:
                        frame = frame[:2] + (light.sunrise(now, *sun),)
                    left = bell.timer_left()
                    if left is not None and getattr(frame[2], 'tier', None) not in ('warning', 'emergency'):
                        frame, tall = alarmui.with_timer(local, now, left, frame[2]), None
                    if tall:
                        tall = wide.with_mark(tall, now)
                    else:
                        frame = alarmui.with_mark(frame, now)
        if wifi_client and t - wifi_at >= 5:
            wifi_at = t
            st = wifi_client.status() or {}
            if wifi_seen and st.get('reset_at') and st.get('reset_at') != wifi_reset:
                doctor.wifi_reset(st['reset_at'])
                phone.wifi_reset(now, st.get('resets') or 1)
                if not (bell.ringing or bell.snoozed):
                    note = (words.say('wifi.reset'), words.say('wifi.reset2'), t + 8)
            wifi_seen, wifi_reset = True, st.get('reset_at') or wifi_reset
        msg = message.current()
        if msg and msg[1] != shown_msg and not (bell.ringing or bell.snoozed):
            note = (words.say('msg.top'), msg[0], t + 10)
        shown_msg = msg[1] if msg else None
        if net.changed() and not (bell.ringing or bell.snoozed):
            ui.show_network(t, 10)                 # just started, or a new address: say it
        if ui.network_on(t) and not (bell.ringing or bell.snoozed):
            frame, tall = alarmui.network(net.current(), now, t - ui.network_since), None
        if note and t < note[2]:
            glyphs = note[4] if len(note) > 4 and note[4] is not None else (frame[3] if len(frame) > 3 else None)
            color = note[3] if len(note) > 3 and note[3] is not None else frame[2]
            frame, tall = (screens.center(note[0]), screens.center(note[1]), color, glyphs), None
        else:
            note = None
        held = keys.held() if keys else None
        if held is not None and held >= alarmui.HOLD:
            label = buttons.hold_label(now, bell, dark)
            if label or held >= alarmui.LONG:
                frame, tall = alarmui.hold_screen(held, label or '', now, frame[2]), None
        trying = bell.picture_test()               # Show on Clock, from the Pictures card
        if trying:
            label, rows = trying
            frame = (screens.center('\x00  \x00  \x00'), screens.center(label), alarmui.normal_light(now),
                     [rows] + [alarmui.EMPTY] * 7)
            tall = None
        frame = buttons.lit(frame, dark, bell.ringing, now)
        showing = bell.color_test()                # Show on Clock, from the Look tab
        if showing:
            look = dict(now, change_effect='instant')
            if bell.test_mix:                      # the Color Tuner, while a slider moves
                look['color_mix'] = dict(now.get('color_mix') or {}, **{showing: bell.test_mix})
            frame = frame[:2] + (light.make(showing, look),) + frame[3:]
        # The 8 custom characters hold the big digits' pieces or the weather
        # pictures, never both: which one goes by the layout.
        style = now.get('digit_style') if now.get('layout') == 'big' else 'icons'
        glyphs = frame[3] if len(frame) > 3 else None
        if display.tall:                           # a 20x4: its own rows, or a 16x2 frame in the middle
            rows, glyphs = pictures.place_rows(tall or wide.grow(frame[0], frame[1]), glyphs,
                                               bigdigits.glyphs(style))
            top, bottom = rows[1], rows[2]
        else:
            rows = None
            top, bottom, glyphs = pictures.place(frame[0], frame[1], glyphs, bigdigits.glyphs(style))
        display.draw(top, bottom, frame[2], style=style, glyphs=glyphs, rows=rows)
        shown.set(top, bottom, frame[2], style=style, glyphs=glyphs, rows=rows)
        time.sleep(0.1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
