"""Wind and rain every 2.5 seconds from a Davis WeatherLink Live.

A WLL streams its outdoor station's wind and rain to UDP port 22222 for as
long as somebody asked it to, by GET /v1/real_time?duration=seconds. Read off
the owner's unit on 22 Dec 2026: the answer names the port and the seconds
left, which can be MORE than asked when another program asked first (asked
30, told 907), and each packet is a JSON with `conditions` holding the ISS's
wind_speed_last, wind_dir_last, wind_speed_hi_last_10_min, rain_rate_last
and rainfall_daily (tips; rain_size says what a tip is).

The listener shares the port (SO_REUSEADDR/SO_REUSEPORT), so WeatherLink's
own apps and other programs on the network keep working, and takes a packet
only from the unit's own address. The ask is renewed every ten minutes for
twenty; when the clock stops asking the unit stops on its own.

overlay() puts the newest numbers over the 15-second reading, while they are
under 10 seconds old; anything older and the ordinary reading stands.
"""

import json
import socket
import threading
import time

from . import sources

PORT = 22222
FRESH = 10          # seconds a packet stays good
ASK_EVERY = 600
ASK_FOR = 1200


def parse(packet, rain_size=None):
    """The numbers a broadcast carries, in the station dict's own keys."""
    d = json.loads(packet.decode('utf-8'))
    iss = next((c for c in d.get('conditions') or []
                if isinstance(c, dict) and 'wind_speed_last' in c), None)
    if iss is None:
        return None
    size = sources.RAIN_SIZE_IN.get(iss.get('rain_size'))
    out = {'ts': d.get('ts'),
           'wind_mph': iss.get('wind_speed_last'),
           'wind_from': sources.cardinal(iss.get('wind_dir_last')),
           'wind_gust_mph': iss.get('wind_speed_hi_last_10_min')}
    if size is not None:
        if iss.get('rain_rate_last') is not None:
            out['rain_rate_in_hr'] = round(iss['rain_rate_last'] * size, 2)
        if iss.get('rainfall_daily') is not None:
            out['rain_today_in'] = round(iss['rainfall_daily'] * size, 2)
    return out


def overlay(w, live, now):
    """`w` with the live numbers laid over its station, when they are fresh."""
    if not w or not w.get('station') or not live or now - live['at'] > FRESH:
        return w
    s = dict(w['station'])
    v = live['values']
    if v.get('wind_mph') is not None:
        s['wind_mph'] = round(v['wind_mph'], 1)
        s['wind_from'] = v.get('wind_from') or s.get('wind_from')
        g = v.get('wind_gust_mph')
        s['wind_gust_mph'] = round(g, 1) if g is not None and g > v['wind_mph'] else None
    for k in ('rain_rate_in_hr', 'rain_today_in'):
        if v.get(k) is not None:
            s[k] = v[k]
    s['live'] = True
    return dict(w, station=s)


class LiveWind:
    """Started once; follows whichever WLL the settings name (`host()`)."""

    def __init__(self, host, get=sources.get_json, clock=time.monotonic):
        self._host, self._get, self._clock = host, get, clock
        self._lock = threading.Lock()
        self._latest = None
        self._asked = {}

    def latest(self):
        with self._lock:
            return dict(self._latest) if self._latest else None

    def _ask(self, host):
        now = self._clock()
        if now - self._asked.get(host, -ASK_EVERY) < ASK_EVERY:
            return
        self._asked[host] = now
        try:
            self._get('http://%s/v1/real_time?duration=%d' % (host, ASK_FOR), timeout=4)
        except Exception:
            self._asked[host] = now - ASK_EVERY + 30     # try again in half a minute

    def take(self, packet, addr, host_ip):
        """One packet from `addr`: kept only when it is the unit's own."""
        if addr != host_ip:
            return False
        try:
            values = parse(packet)
        except (ValueError, UnicodeDecodeError):
            return False
        if not values:
            return False
        with self._lock:
            self._latest = {'at': self._clock(), 'values': values}
        return True

    def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, 'SO_REUSEPORT'):
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        s.bind(('', PORT))
        s.settimeout(1.0)
        ip, resolved_for, resolved_at = None, None, 0
        while True:
            host = self._host()
            if not host:
                time.sleep(2)
                continue
            if host != resolved_for or time.monotonic() - resolved_at > 600:
                try:
                    ip = socket.gethostbyname(host)
                except OSError:
                    ip = None
                resolved_for, resolved_at = host, time.monotonic()
            self._ask(host)
            try:
                packet, (addr, _) = s.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                time.sleep(1)
                continue
            self.take(packet, addr, ip)

    def start(self):
        threading.Thread(target=self._safe_run, daemon=True).start()
        return self

    def _safe_run(self):
        while True:
            try:
                self.run()
            except Exception as e:                       # never let the thread die
                print('live wind: %s' % e, flush=True)
                time.sleep(30)
