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
"""

import os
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


def main(every=5):
    while True:
        try:
            check()
        except Exception as e:          # a watcher must never stop watching
            print('link check failed: %s' % e, flush=True)
        time.sleep(every)


if __name__ == '__main__':
    sys.exit(main())
