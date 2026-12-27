"""Wi-Fi, set from the settings page.

Two halves, because the settings page runs as the unprivileged weatherclock
user and joining a network needs root:

  Client   (in the clock, as weatherclock) writes a request to
           /run/weather-clock/wifi-request.json and reads the status from
           /run/weather-clock-wifi/status.json. Both are in RAM, so a typed
           password never touches the memory card.

  main()   (weather-clock-wifi.service, as root) reads the request, checks it
           again, saves the network to /etc/weather-clock-wifi.json (root
           only, the password already turned into its WPA key), and runs
           wpa_supplicant on whatever Wi-Fi adapter is plugged in.
           systemd-networkd gets the address (40-weather-clock-wifi.network),
           with a higher route metric than the cable, so the cable wins when
           both work and Wi-Fi takes over when the cable is out.

The plain password is never written anywhere but the request file in RAM,
which the root side deletes as soon as it has read it, and it is never sent
back to the page.

A setup hotspot (the box making its own network when it can join none) needs
an adapter whose driver has access-point mode. The first adapter tried, an
RTL8188EUS on rtl8xxxu, offers only managed and monitor mode (`iw list`,
21 Dec 2026), so there is no hotspot here.

That same adapter can go deaf. On 25 Dec 2026 the router dropped it at
10:01, one reconnect timed out, and for 70 minutes after that its scans found
no networks at all, until the adapter was unplugged and plugged back in.
wpa_supplicant kept trying the whole time; the adapter was the one not
listening. So the watchdog here does the unplug in software: Wi-Fi down for
RESET_AFTER seconds turns the adapter's USB port off and on, which drops and
re-finds it the way a replug does, firmware and all, and again every
RESET_EVERY while it stays down, from the second time on reloading the driver
as well.

The first version did that with the adapter's own USB "authorized" switch, and
the first time it ran for real (26 Dec 2026, 7:22 AM) it took the clock off the
network for seven hours: turning the switch off made the driver reset the
adapter, the adapter left the bus, its folder went with it, and there was no
switch left to turn back on. The port's `disable` switch belongs to the hub,
not the adapter, so it is still there whatever the adapter does.

And with no adapter at all, nothing was left to retry. Now an adapter that has
gone missing is looked for again: after GONE_RESCAN the USB controller it hung
off is restarted (which finds whatever is plugged in, like a replug), again
every GONE_EVERY, and after GONE_REBOOT the whole clock restarts, at most once
every REBOOT_GAP, written to the card so a clock with its adapter pulled out
does not restart forever. A restart does not cut the adapter's power, so it
does not cure a deaf adapter, but it does bring back one that fell off the bus.
"""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time

NET = '/sys/class/net'
REQUEST = '/run/weather-clock/wifi-request.json'
RUN = '/run/weather-clock-wifi'
STATUS = RUN + '/status.json'
SAVED = '/etc/weather-clock-wifi.json'
CTRL = RUN + '/wpa'
CONF = RUN + '/wpa_supplicant.conf'

NOT_FOUND_AFTER = 25          # seconds of looking before "can't find it"
RESET_AFTER = 180             # seconds of Wi-Fi down before the adapter is reset
RESET_EVERY = 900             # and again this often while it stays down
GONE_RESCAN = 30              # seconds with no adapter before its USB controller is restarted
GONE_EVERY = 300              # and again this often while it stays gone
GONE_REBOOT = 600             # seconds with no adapter before the clock restarts
REBOOT_GAP = 6 * 3600         # at most one such restart in this long
REBOOTED = '/var/lib/weather-clock/wifi-reboot.json'
WHERE = '/var/lib/weather-clock/wifi-adapter.json'   # where it was last seen, for after a restart


# --- checking what the page sends -------------------------------------------

def clean_request(ssid, password, hidden=False):
    """The network to join, or ValueError with words for the page.

    A password is 8 to 63 ordinary characters (WPA's rule), or the 64 hex
    digits of the key itself; none at all means an open network."""
    if not isinstance(ssid, str) or not isinstance(password, str):
        raise ValueError('Pick a network.')
    if not ssid:
        raise ValueError('Pick a network, or type its name.')
    if len(ssid.encode('utf-8')) > 32:
        raise ValueError('A Wi-Fi network name is at most 32 characters.')
    if password and not re.fullmatch(r'[0-9a-fA-F]{64}', password):
        if not 8 <= len(password) <= 63:
            raise ValueError('A Wi-Fi password is 8 to 63 characters.')
        if any(not 32 <= ord(c) <= 126 for c in password):
            raise ValueError('That password has a character Wi-Fi does not allow.')
    return {'ssid': ssid, 'password': password, 'hidden': bool(hidden)}


def psk(passphrase, ssid):
    """The WPA key a passphrase stands for (IEEE 802.11i: PBKDF2-SHA1, 4096
    rounds, salted with the network name)."""
    if re.fullmatch(r'[0-9a-fA-F]{64}', passphrase):
        return passphrase.lower()
    return hashlib.pbkdf2_hmac('sha1', passphrase.encode('ascii'), ssid.encode('utf-8'),
                               4096, 32).hex()


def saved_entry(req):
    """What is kept on the card: the name and the key, never the password."""
    return {'ssid': req['ssid'], 'psk': psk(req['password'], req['ssid']) if req['password'] else None,
            'hidden': req['hidden']}


def conf_text(entry, ctrl=CTRL):
    """wpa_supplicant's config. The name goes in as hex, so no name can break
    out of its quotes."""
    lines = ['ctrl_interface=%s' % ctrl, 'update_config=0', '']
    if entry:
        lines += ['network={', '\tssid=%s' % entry['ssid'].encode('utf-8').hex()]
        if entry.get('hidden'):
            lines.append('\tscan_ssid=1')
        if entry.get('psk'):
            lines += ['\tkey_mgmt=WPA-PSK WPA-PSK-SHA256', '\tpsk=%s' % entry['psk']]
        else:
            lines.append('\tkey_mgmt=NONE')
        lines.append('}')
    return '\n'.join(lines) + '\n'


# --- reading wpa_supplicant ---------------------------------------------------

def unescape(text):
    """Undo wpa_supplicant's printf_encode of a network name."""
    out, i = bytearray(), 0
    simple = {'\\': b'\\', '"': b'"', 'n': b'\n', 'r': b'\r', 't': b'\t', 'e': b'\x1b'}
    while i < len(text):
        c = text[i]
        if c == '\\' and i + 1 < len(text):
            n = text[i + 1]
            if n == 'x' and re.fullmatch(r'[0-9a-fA-F]{2}', text[i + 2:i + 4]):
                out.append(int(text[i + 2:i + 4], 16))
                i += 4
                continue
            if n in simple:
                out += simple[n]
                i += 2
                continue
        out += c.encode('utf-8')
        i += 1
    return out.decode('utf-8', 'replace')


def parse_kv(text):
    out = {}
    for line in text.splitlines():
        k, sep, v = line.partition('=')
        if sep:
            out[k] = v
    return out


def parse_scan(text):
    """SCAN_RESULTS as one row per network name, strongest first. Hidden
    networks (no name) are left out; they are typed in by name."""
    best = {}
    for line in text.splitlines()[1:]:
        parts = line.split('\t')
        if len(parts) < 5:
            continue
        try:
            signal = int(parts[2])
        except ValueError:
            continue
        ssid = unescape(parts[4])
        if not ssid or ssid.strip('\x00') == '':
            continue
        secure = any(f in parts[3] for f in ('WPA', 'RSN', 'WEP', 'SAE'))
        if ssid not in best or signal > best[ssid]['signal']:
            best[ssid] = {'ssid': ssid, 'signal': signal, 'secure': secure}
    return sorted(best.values(), key=lambda n: -n['signal'])


def decide(saved, wpa_state, address, wrong_key, seen, since, now):
    """One word for where Wi-Fi stands."""
    if not saved:
        return 'idle'
    if wpa_state == 'COMPLETED':
        return 'connected' if address else 'connecting'
    if wrong_key:
        return 'wrong_password'
    if not seen and now - since > NOT_FOUND_AFTER:
        return 'not_found'
    return 'connecting'


def reset_due(state, down_since, last_reset, now, cabled):
    """Whether to reset the adapter now. Only while a saved network is out of
    reach or half-joined: a wrong password is the person's to fix, and a box
    the cable is carrying does not need its Wi-Fi."""
    if cabled or down_since is None or state not in ('connecting', 'not_found'):
        return False
    if now - down_since < RESET_AFTER:
        return False
    return last_reset is None or last_reset < down_since or now - last_reset >= RESET_EVERY


def strength(signal):
    if signal is None:
        return ''
    if signal >= -55:
        return 'strong'
    if signal >= -67:
        return 'good'
    if signal >= -75:
        return 'fair'
    return 'weak'


# --- the settings page's side -------------------------------------------------

class Client:
    def __init__(self, request=REQUEST, status=STATUS):
        self.request_path, self.status_path = request, status

    def status(self):
        try:
            with open(self.status_path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None                      # the Wi-Fi service is not running

    def ask(self, action, ssid='', password='', hidden=False):
        """Hand a request to the root side. Returns words for the page when
        the request is refused, else None."""
        if action == 'connect':
            try:
                req = dict(clean_request(ssid, password, hidden), action='connect')
            except ValueError as e:
                return str(e)
        elif action in ('forget', 'scan'):
            req = {'action': action}
        else:
            return 'Unknown request.'
        tmp = self.request_path + '.tmp'
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                json.dump(req, f)
            os.replace(tmp, self.request_path)
        except OSError:
            return 'The clock could not pass that on. Try again in a minute.'
        return None


# --- the root side ----------------------------------------------------------

def wireless(net=NET):
    try:
        names = sorted(os.listdir(net))
    except OSError:
        return None
    for n in names:
        if os.path.exists(os.path.join(net, n, 'wireless')) or os.path.exists(os.path.join(net, n, 'phy80211')):
            return n
    return None


def cabled(net=NET):
    """A network cable with a link, on a port that is not Wi-Fi."""
    try:
        names = os.listdir(net)
    except OSError:
        return False
    for n in names:
        d = os.path.join(net, n)
        if n == 'lo' or os.path.exists(os.path.join(d, 'wireless')) or os.path.exists(os.path.join(d, 'phy80211')):
            continue
        if not os.path.exists(os.path.join(d, 'device')):
            continue                                     # a bridge, a tunnel: not a port
        try:
            with open(os.path.join(d, 'carrier')) as f:
                if f.read().strip() == '1':
                    return True
        except OSError:
            pass
    return False


def usb_device(iface, net=NET):
    """The adapter's USB device folder (.../usb2/2-1), or None when it is not on USB."""
    dev = os.path.realpath(os.path.join(net, iface, 'device'))      # .../usb2/2-1/2-1:1.0
    for d in (dev, os.path.dirname(dev)):
        if os.path.exists(os.path.join(d, 'idVendor')):
            return d
    return None


def usb_port(device):
    """The hub port a USB device is plugged into: the folder (beside the
    device, under its hub's interface) holding `disable` and a `device` link
    back to it. None when the kernel offers no port switch."""
    parent = os.path.dirname(device)
    try:
        entries = sorted(os.listdir(parent))
    except OSError:
        return None
    for e in entries:
        if ':' not in e:
            continue                                         # hub interfaces are N-M:C.I
        hub = os.path.join(parent, e)
        try:
            ports = sorted(os.listdir(hub))
        except OSError:
            continue
        for p in ports:
            port = os.path.join(hub, p)
            if os.path.exists(os.path.join(port, 'disable')) and \
                    os.path.realpath(os.path.join(port, 'device')) == device:
                return port
    return None


def usb_controller(device):
    """The USB host controller a device hangs off, as (its driver's folder,
    its name), so it can be unbound and bound again. None if not found."""
    d = device
    while d and d != os.path.dirname(d):
        if re.match(r'usb\d+$', os.path.basename(d)):
            ctrl = os.path.dirname(d)
            drv = os.path.realpath(os.path.join(ctrl, 'driver'))
            if os.path.exists(os.path.join(drv, 'bind')):
                return drv, os.path.basename(ctrl)
            return None
        d = os.path.dirname(d)
    return None


def locate(iface, net=NET):
    """Where the adapter is, remembered while it is here so it can be found
    again once it is gone: its port, its controller and its driver."""
    device = usb_device(iface, net)
    if not device:
        return None
    link = os.path.join(net, iface, 'device', 'driver', 'module')
    module = os.path.basename(os.path.realpath(link)) if os.path.exists(link) else None
    return {'port': usb_port(device), 'controller': usb_controller(device), 'module': module}


def load_where(path=WHERE):
    try:
        with open(path) as f:
            w = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(w, dict):
        return None
    ctrl = w.get('controller')
    w['controller'] = tuple(ctrl) if isinstance(ctrl, list) and len(ctrl) == 2 else None
    return w


def save_where(where, path=WHERE):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(where, f)
        os.replace(tmp, path)
    except OSError:
        pass


def _write(path, text):
    with open(path, 'w') as f:
        f.write(text)


def reset_adapter(where, reload_driver=False, run=subprocess.run, pause=time.sleep):
    """Unplug and replug the adapter in software, at its USB port. Returns
    words for the log."""
    if not where:
        return 'not a USB adapter, left alone'
    port = where.get('port')
    if not port:
        return restart_controller(where, pause=pause)
    module = where.get('module') if reload_driver else None
    _write(os.path.join(port, 'disable'), '1')
    try:
        pause(1)
        if module:
            run(['modprobe', '-r', module], capture_output=True)
            run(['modprobe', module], capture_output=True)
    finally:
        _write(os.path.join(port, 'disable'), '0')          # always back on
    return 'reset at its USB port' + (' and reloaded %s' % module if module else '')


def restart_controller(where, pause=time.sleep):
    """Restart the USB controller the adapter hung off, which looks again for
    everything plugged into it. Returns words for the log."""
    ctrl = where.get('controller') if where else None
    if not ctrl:
        return 'no USB controller to restart'
    drv, name = ctrl
    try:
        _write(os.path.join(drv, 'unbind'), name)
    except OSError:
        pass                                                  # already unbound: bind it
    pause(2)
    _write(os.path.join(drv, 'bind'), name)
    return 'USB controller %s restarted' % name


def gone_action(gone_since, last_rescan, now, last_reboot):
    """What to do about an adapter that has gone missing: None, 'rescan' or
    'reboot'."""
    if gone_since is None:
        return None
    if now - gone_since >= GONE_REBOOT and (last_reboot is None or now - last_reboot >= REBOOT_GAP):
        return 'reboot'
    if now - gone_since < GONE_RESCAN:
        return None
    if last_rescan is None or last_rescan < gone_since or now - last_rescan >= GONE_EVERY:
        return 'rescan'
    return None


def read_reboot(path=REBOOTED):
    try:
        with open(path) as f:
            t = json.load(f).get('at')
        return float(t) if isinstance(t, (int, float)) else None
    except (OSError, ValueError, AttributeError):
        return None


def reboot(path=REBOOTED, clock=time.time, run=subprocess.run):
    """Restart the clock, writing down when first (to the card, so the gap
    holds across the restart)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump({'at': clock()}, f)
        f.flush()
        os.fsync(f.fileno())
    run(['systemctl', 'reboot'])


class Ctrl:
    """wpa_supplicant's control socket, spoken directly (wpa_cli's protocol)."""
    count = 0

    def __init__(self, path, attach=False):
        Ctrl.count += 1
        self.local = os.path.join(RUN, 'ctl-%d-%d' % (os.getpid(), Ctrl.count))
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            os.unlink(self.local)
        except OSError:
            pass
        self.s.bind(self.local)
        self.s.settimeout(3)
        self.s.connect(path)
        if attach:
            if self.cmd('ATTACH').strip() != 'OK':
                raise OSError('wpa_supplicant would not send events')
            self.s.setblocking(False)

    def cmd(self, text):
        self.s.send(text.encode())
        while True:
            reply = self.s.recv(8192).decode('utf-8', 'replace')
            if not reply.startswith('<'):        # skip any event
                return reply

    def events(self):
        out = []
        while True:
            try:
                out.append(self.s.recv(8192).decode('utf-8', 'replace'))
            except (BlockingIOError, socket.timeout):
                return out

    def close(self):
        try:
            self.s.close()
        finally:
            try:
                os.unlink(self.local)
            except OSError:
                pass


def load_saved(path=SAVED):
    try:
        with open(path) as f:
            e = json.load(f)
        if isinstance(e, dict) and isinstance(e.get('ssid'), str):
            return e
    except (OSError, ValueError):
        pass
    return None


def write_private(path, text):
    tmp = path + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(text)
    os.replace(tmp, path)


def address(iface):
    r = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'dev', iface], capture_output=True, text=True)
    m = re.search(r'inet (\d+\.\d+\.\d+\.\d+)', r.stdout)
    return m.group(1) if m else None


class Service:
    def __init__(self, log=print, reset=reset_adapter, cable=cabled, clock=time.time,
                 rescan=restart_controller, restart=reboot, rebooted=read_reboot):
        self.log, self.reset, self.cable, self.clock = log, reset, cable, clock
        self.rescan, self.restart, self.rebooted = rescan, restart, rebooted
        self.where = load_where()         # the adapter's USB port and controller, once seen
        self.remember = save_where
        self.gone_since = None            # when the adapter went missing
        self.last_rescan = None
        self.down_since = None
        self.last_reset = None
        self.resets = 0                   # this outage
        self.reset_at = None              # the latest, for the clock's screen
        self.saved = load_saved()
        self.iface = None
        self.proc = None
        self.ctrl = self.events = None
        self.networks = []
        self.wrong_key = False
        self.since = time.time()
        self.last_scan = 0
        self.last_status = None

    # wpa_supplicant comes and goes with the adapter
    def stop(self):
        for c in (self.ctrl, self.events):
            if c:
                c.close()
        self.ctrl = self.events = None
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def start(self, iface):
        write_private(CONF, conf_text(self.saved))
        self.proc = subprocess.Popen(['wpa_supplicant', '-i', iface, '-c', CONF, '-D', 'nl80211,wext'],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        path = os.path.join(CTRL, iface)
        for _ in range(50):
            if os.path.exists(path):
                break
            time.sleep(0.1)
        self.ctrl = Ctrl(path)
        self.events = Ctrl(path, attach=True)
        self.iface, self.since, self.wrong_key, self.last_scan = iface, time.time(), False, 0
        where = locate(iface)
        if where and where != self.where:
            self.where = where
            self.remember(where)
        self.log('Wi-Fi: watching %s' % iface)

    def apply(self, entry):
        self.saved = entry
        if entry:
            write_private(SAVED, json.dumps(entry))
        else:
            try:
                os.unlink(SAVED)
            except OSError:
                pass
        if self.ctrl:
            write_private(CONF, conf_text(entry))
            self.ctrl.cmd('RECONFIGURE')
        self.since, self.wrong_key, self.last_scan = time.time(), False, 0

    def take_request(self):
        try:
            with open(REQUEST) as f:
                req = json.load(f)
        except (OSError, ValueError):
            return
        finally:
            try:
                os.unlink(REQUEST)
            except OSError:
                pass
        action = req.get('action') if isinstance(req, dict) else None
        if action == 'connect':
            try:
                clean = clean_request(req.get('ssid'), req.get('password'), req.get('hidden'))
            except ValueError as e:
                self.log('Wi-Fi: refused a request: %s' % e)
                return
            self.apply(saved_entry(clean))
            self.log('Wi-Fi: joining %r' % clean['ssid'])
        elif action == 'forget':
            self.apply(None)
            self.log('Wi-Fi: forgot the network')
        elif action == 'scan':
            self.last_scan = 0

    def step(self):
        iface = wireless()
        if iface != self.iface or (self.proc and self.proc.poll() is not None):
            self.stop()
            self.iface = None
            if iface:
                self.start(iface)
        self.take_request()
        status = {'adapter': bool(self.iface), 'saved': self.saved['ssid'] if self.saved else None,
                  'state': 'none', 'networks': self.networks}
        if self.ctrl:
            for ev in self.events.events():
                if 'CTRL-EVENT-SSID-TEMP-DISABLED' in ev and 'reason=WRONG_KEY' in ev:
                    self.wrong_key = True
                elif 'CTRL-EVENT-CONNECTED' in ev:
                    self.wrong_key = False
            now = time.time()
            if now - self.last_scan > 30:
                self.ctrl.cmd('SCAN')
                self.last_scan = now
            self.networks = parse_scan(self.ctrl.cmd('SCAN_RESULTS'))
            st = parse_kv(self.ctrl.cmd('STATUS'))
            addr = address(self.iface) if st.get('wpa_state') == 'COMPLETED' else None
            saved = self.saved['ssid'] if self.saved else None
            seen = any(n['ssid'] == saved for n in self.networks) or bool(self.saved and self.saved.get('hidden'))
            state = decide(saved, st.get('wpa_state'), addr, self.wrong_key, seen, self.since, now)
            signal = None
            if state == 'connected':
                signal = parse_kv(self.ctrl.cmd('SIGNAL_POLL')).get('RSSI')
            status.update(state=state, networks=self.networks, address=addr,
                          signal=int(signal) if signal and signal.lstrip('-').isdigit() else None)
        self.watch(status)
        status.update(resets=self.resets, reset_at=self.reset_at)
        if status != self.last_status:
            write_status(status)
            if not self.last_status or status['state'] != self.last_status.get('state'):
                self.log('Wi-Fi: %s' % status['state'])
            self.last_status = status


    def watch(self, status):
        """The watchdog (see the top of this file)."""
        now, state = self.clock(), status['state']
        if state == 'connected' or not self.saved:
            if self.resets and state == 'connected':
                self.log('Wi-Fi: back after %d reset%s' % (self.resets, '' if self.resets == 1 else 's'))
            self.down_since, self.resets, self.gone_since = None, 0, None
            return
        if self.down_since is None:
            self.down_since = now
        if not self.iface:
            self.watch_gone(now)
            return
        self.gone_since = None
        if not reset_due(state, self.down_since, self.last_reset, now, self.cable()):
            return
        iface = self.iface
        self.stop()
        self.iface = None
        try:
            done = self.reset(self.where, reload_driver=self.resets >= 1)
        except OSError as e:
            done = 'reset failed: %s' % e
        self.resets += 1
        self.last_reset = self.reset_at = now
        self.log('Wi-Fi: down %d minutes, adapter %s' % ((now - self.down_since) // 60, done))

    def watch_gone(self, now):
        """No adapter at all (it fell off the bus, or was pulled out)."""
        if self.cable():
            self.gone_since = None
            return
        if self.gone_since is None:
            self.gone_since = now
        act = gone_action(self.gone_since, self.last_rescan, now, self.rebooted())
        if act == 'rescan':
            try:
                done = self.rescan(self.where)
            except OSError as e:
                done = 'USB controller restart failed: %s' % e
            self.last_rescan = now
            self.log('Wi-Fi: adapter missing %d seconds, %s' % (now - self.gone_since, done))
        elif act == 'reboot':
            self.log('Wi-Fi: adapter missing %d minutes, restarting the clock' % ((now - self.gone_since) // 60))
            self.restart()


def write_status(status):
    tmp = STATUS + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(status, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATUS)


def main(every=1):
    os.makedirs(RUN, exist_ok=True)
    svc = Service(log=lambda m: print(m, flush=True))
    while True:
        try:
            svc.step()
        except Exception as e:              # a watcher must never stop watching
            print('Wi-Fi check failed: %s' % e, flush=True)
            svc.stop()
            svc.iface = None
            time.sleep(5)
        time.sleep(every)


if __name__ == '__main__':
    sys.exit(main())
