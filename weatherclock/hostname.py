"""Give the box a name it can be found by: wxclock-XXXXXX.local.

The address changes when the clock moves between the cable and Wi-Fi, so the
settings page needs a name that stays put. XXXXXX is the last six characters
of the board's serial number (the H3's chip ID, which /proc/cpuinfo reports
on Armbian), else the last six of the Ethernet MAC. On an Orange Pi One the
MAC is made from that same chip ID, so both give one name per board, and
neither changes when a Wi-Fi adapter is swapped. avahi-daemon answers for
the name on the network.

A name somebody chose themselves is left alone: this only renames a box
still called by Armbian's default (or by an older wxclock- name). Run as root
by install.sh.
"""

import os
import re
import subprocess
import sys

DEFAULTS = {'orangepione', 'orangepi', 'armbian', 'localhost', ''}


def serial(cpuinfo='/proc/cpuinfo'):
    try:
        with open(cpuinfo) as f:
            for line in f:
                k, _, v = line.partition(':')
                if k.strip().lower() == 'serial':
                    v = v.strip().lower()
                    if re.fullmatch(r'[0-9a-f]+', v) and v.strip('0'):
                        return v
    except OSError:
        pass
    return None


def wired_mac(net='/sys/class/net'):
    try:
        names = sorted(os.listdir(net))
    except OSError:
        return None
    for n in names:
        if n.startswith('e') and not os.path.exists(os.path.join(net, n, 'wireless')):
            try:
                with open(os.path.join(net, n, 'address')) as f:
                    mac = f.read().strip().lower().replace(':', '')
            except OSError:
                continue
            if re.fullmatch(r'[0-9a-f]{12}', mac) and mac.strip('0'):
                return mac
    return None


def choose(serial_no, mac):
    """The name for this board, or None when it has neither."""
    tail = (serial_no or mac or '')[-6:]
    return 'wxclock-' + tail if len(tail) == 6 else None


def should_rename(current, wanted):
    current = (current or '').strip().lower()
    return bool(wanted) and current != wanted and (current in DEFAULTS or current.startswith('wxclock-'))


def hosts_text(text, old, new):
    """/etc/hosts with the box's own line naming the new name."""
    lines, done = [], False
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == '127.0.1.1':
            line, done = '127.0.1.1\t%s' % new, True
        elif old and old in parts[1:] and parts[0] in ('127.0.0.1', '::1'):
            line = ' '.join(new if p == old else p for p in parts)
        lines.append(line)
    if not done:
        lines.append('127.0.1.1\t%s' % new)
    return '\n'.join(lines) + '\n'


def main():
    wanted = choose(serial(), wired_mac())
    current = subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip()
    if not should_rename(current, wanted):
        print('Name: %s.local' % current)
        return 0
    subprocess.run(['hostnamectl', 'set-hostname', wanted], check=True)
    with open('/etc/hosts') as f:
        text = f.read()
    with open('/etc/hosts', 'w') as f:
        f.write(hosts_text(text, current, wanted))
    subprocess.run(['systemctl', 'try-restart', 'avahi-daemon'], check=False)
    print('Name: %s.local (was %s)' % (wanted, current))
    return 0


if __name__ == '__main__':
    sys.exit(main())
