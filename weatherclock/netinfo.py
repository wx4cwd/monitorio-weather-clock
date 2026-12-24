"""How the clock is connected, for the Network screen: its name, each
connection's address, and on Wi-Fi the network's name and signal.

Read every 10 seconds in a thread (`ip` and `iw` answer in milliseconds, but
never on the clock's own loop). `changed()` says once when the addresses are
new: the clock has just started, joined another network, or had Ethernet
plugged in, which is when somebody needs to see the address.
"""

import os
import re
import socket
import subprocess
import threading
import time

NET = '/sys/class/net'


def parse_addrs(text):
    """{interface: IPv4 address} from `ip -4 -o addr show`."""
    out = {}
    for line in text.splitlines():
        m = re.match(r'\s*\d+:\s+(\S+)\s+inet\s+([\d.]+)/', line)
        if m and m.group(1) != 'lo':
            out.setdefault(m.group(1), m.group(2))
    return out


def parse_link(text):
    """(network name, signal in dBm) from `iw dev X link`; None for what it
    does not say."""
    ssid = re.search(r'^\s*SSID:\s*(.*)$', text, re.M)
    sig = re.search(r'signal:\s*(-?\d+)\s*dBm', text)
    return (ssid.group(1).strip() if ssid else None), (int(sig.group(1)) if sig else None)


def is_wireless(name, root=NET):
    return os.path.isdir(os.path.join(root, name, 'wireless'))


def _run(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def read(run=_run, wireless=is_wireless):
    """{'host', 'wifi': {ip, ssid, rssi} or None, 'wired': {ip} or None}."""
    info = {'host': socket.gethostname(), 'wifi': None, 'wired': None}
    for name, ip in sorted(parse_addrs(run(['ip', '-4', '-o', 'addr', 'show'])).items()):
        if wireless(name):
            if info['wifi'] is None:
                ssid, rssi = parse_link(run(['iw', 'dev', name, 'link']))
                info['wifi'] = {'ip': ip, 'ssid': ssid, 'rssi': rssi}
        elif info['wired'] is None:
            info['wired'] = {'ip': ip}
    return info


def addresses(info):
    return tuple(sorted(x['ip'] for x in (info.get('wifi'), info.get('wired')) if x and x.get('ip')))


class NetInfo:
    def __init__(self, reader=read, every=10.0):
        self._reader, self._every = reader, every
        self._info = {'host': socket.gethostname(), 'wifi': None, 'wired': None}
        self._seen = None
        self._news = False
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def refresh(self):
        info = self._reader()
        with self._lock:
            self._info = info
            now = addresses(info)
            if now and now != self._seen:
                self._news = True
            self._seen = now or self._seen

    def _run(self):
        while True:
            try:
                self.refresh()
            except Exception as e:                  # the Network screen never stops the clock
                print('network screen: %s' % e, flush=True)
            time.sleep(self._every)

    def current(self):
        with self._lock:
            return dict(self._info)

    def changed(self):
        """True once after the addresses come or change."""
        with self._lock:
            news, self._news = self._news, False
            return news
