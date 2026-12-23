"""Bring the wired network up when the cable goes in after boot.

Found on the box (20 Dec 2026): the Orange Pi One's Ethernet (dwmac-sun8i on
its internal PHY) cannot start with no cable in. The kernel says "Failed to
reset the dma ... Hw setup failed", systemd-networkd says "Could not bring up
interface, ignoring" and never tries again, so a box that booted before its
cable was plugged in stays off the network until it is power cycled.

This asks the interface to come up again every few seconds while it is
down. With a cable in, that succeeds, and networkd then configures it (DHCP)
as usual. An interface that is up is never touched, so a working network is
left alone. Runs as root (weather-clock-link.service).

It also keeps the clock's name. When avahi thinks somebody else has
wxclock-XXXXXX.local (after the network blinks, the network can still hold
the clock's own last announcement), it renames the clock -2 for good and
the name the settings page was bookmarked by stops working. Seen on the box
22 Dec 2026. A minute after that, this restarts avahi, which takes the name
back; at most every ten minutes, so two boxes really sharing a name do not
fight over it in a loop.
"""

import os
import socket
import subprocess
import sys
import time

NET = '/sys/class/net'
IFF_UP = 0x1


def wired(net=NET):
    """Ethernet interfaces, by the names netplan matches (e*), never Wi-Fi."""
    try:
        names = sorted(os.listdir(net))
    except OSError:
        return []
    return [n for n in names if n.startswith('e') and not os.path.exists(os.path.join(net, n, 'wireless'))]


def is_up(name, net=NET):
    try:
        with open(os.path.join(net, name, 'flags')) as f:
            return bool(int(f.read().strip(), 16) & IFF_UP)
    except (OSError, ValueError):
        return True                    # unreadable: leave it alone


def bring_up(name, run=subprocess.run):
    r = run(['ip', 'link', 'set', 'dev', name, 'up'], capture_output=True, text=True)
    if r.returncode == 0:
        run(['networkctl', 'reconfigure', name], capture_output=True, text=True)
        return True
    return False


def check(net=NET, run=subprocess.run, log=print):
    """One pass: every wired interface that is down is asked up once."""
    for name in wired(net):
        if not is_up(name, net) and bring_up(name, run):
            log('%s was down; brought it up' % name, flush=True)


def mdns_name(run=subprocess.run):
    """The name avahi is answering for, or None if it cannot be asked."""
    r = run(['busctl', '--system', 'call', 'org.freedesktop.Avahi', '/', 'org.freedesktop.Avahi.Server',
             'GetHostName'], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    parts = r.stdout.strip().split(None, 1)           # s "wxclock-614ca0-2"
    return parts[1].strip('"') if len(parts) == 2 and parts[0] == 's' else None


class NameKeeper:
    def __init__(self, run=subprocess.run, clock=time.monotonic, hostname=socket.gethostname):
        self.run, self.clock, self.hostname = run, clock, hostname
        self.wrong_since, self.restarted = None, None

    def check(self, log=print):
        want, have = self.hostname(), mdns_name(self.run)
        if not have or not want or have == want:
            self.wrong_since = None
            return False
        now = self.clock()
        if self.wrong_since is None:
            self.wrong_since = now
        if now - self.wrong_since < 60 or (self.restarted is not None and now - self.restarted < 600):
            return False
        self.run(['systemctl', 'restart', 'avahi-daemon'], capture_output=True, text=True)
        self.restarted, self.wrong_since = now, None
        log('avahi was answering as %s.local; restarted it to take back %s.local' % (have, want), flush=True)
        return True


def main(every=5):
    keeper, n = NameKeeper(), 0
    while True:
        try:
            check()
        except Exception as e:          # a watcher must never stop watching
            print('link check failed: %s' % e, flush=True)
        n += 1
        if n % 6 == 0:                  # the name, every 30 seconds
            try:
                keeper.check()
            except Exception as e:
                print('name check failed: %s' % e, flush=True)
        time.sleep(every)


if __name__ == '__main__':
    sys.exit(main())
