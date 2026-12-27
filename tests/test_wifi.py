import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request

from weatherclock import settings, web, wifi


class Rules(unittest.TestCase):
    def test_wpa_key_matches_the_standard_test_vector(self):
        # IEEE 802.11i, Annex H.4: passphrase "password", network "IEEE"
        self.assertEqual(wifi.psk('password', 'IEEE'),
                         'f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e')

    def test_password_rules(self):
        self.assertEqual(wifi.clean_request('Home', '')['password'], '')          # open network
        self.assertEqual(wifi.clean_request('Home', 'a' * 63)['password'], 'a' * 63)
        self.assertEqual(wifi.clean_request('Home', 'ab' * 32)['password'], 'ab' * 32)  # raw key
        for bad in ('short', 'g' * 64, 'tab\there!', 'naïve-pass'):
            with self.assertRaises(ValueError):
                wifi.clean_request('Home', bad)
        for bad in ('', 'x' * 33, 'é' * 17):
            with self.assertRaises(ValueError):
                wifi.clean_request(bad, 'password1')

    def test_the_card_keeps_the_key_never_the_password(self):
        entry = wifi.saved_entry(wifi.clean_request('My "Net"', 'correct horse'))
        text = wifi.conf_text(entry) + json.dumps(entry)
        self.assertNotIn('correct horse', text)
        self.assertIn('ssid=%s' % 'My "Net"'.encode().hex(), text)   # a quote cannot break out
        self.assertIn('psk=%s' % wifi.psk('correct horse', 'My "Net"'), text)

    def test_open_and_hidden_networks(self):
        text = wifi.conf_text(wifi.saved_entry(wifi.clean_request('Cafe', '', hidden=True)))
        self.assertIn('key_mgmt=NONE', text)
        self.assertIn('scan_ssid=1', text)
        self.assertNotIn('psk=', text)
        self.assertNotIn('network={', wifi.conf_text(None))

    def test_scan_results_one_row_per_name_strongest_first(self):
        text = ('bssid / frequency / signal level / flags / ssid\n'
                'aa:aa:aa:aa:aa:01\t2412\t-67\t[WPA2-PSK-CCMP][ESS]\tHome\n'
                'aa:aa:aa:aa:aa:02\t2437\t-43\t[WPA2-PSK-CCMP][ESS]\tHome\n'
                'aa:aa:aa:aa:aa:03\t2462\t-80\t[ESS]\tCaf\\xc3\\xa9 \\"Free\\"\n'
                'aa:aa:aa:aa:aa:04\t2462\t-50\t[WPA2-PSK-CCMP][ESS]\t\n'
                'aa:aa:aa:aa:aa:05\t2462\t-50\t[WPA2-PSK-CCMP][ESS]\t\\x00\\x00\n')
        self.assertEqual(wifi.parse_scan(text), [
            {'ssid': 'Home', 'signal': -43, 'secure': True},
            {'ssid': 'Café "Free"', 'signal': -80, 'secure': False}])

    def test_where_wifi_stands(self):
        d = wifi.decide
        self.assertEqual(d(None, 'COMPLETED', '10.0.0.2', False, True, 0, 100), 'idle')
        self.assertEqual(d('Home', 'COMPLETED', '10.0.0.2', False, True, 0, 100), 'connected')
        self.assertEqual(d('Home', 'COMPLETED', None, False, True, 0, 100), 'connecting')
        self.assertEqual(d('Home', 'DISCONNECTED', None, True, True, 0, 100), 'wrong_password')
        self.assertEqual(d('Home', 'SCANNING', None, False, False, 0, 100), 'not_found')
        self.assertEqual(d('Home', 'SCANNING', None, False, False, 90, 100), 'connecting')  # still looking
        self.assertEqual(d('Home', 'SCANNING', None, False, True, 0, 100), 'connecting')



class Watchdog(unittest.TestCase):
    """The adapter that went deaf for 70 minutes on 25 Dec 2026 is reset in
    software, the way unplugging it fixed it."""

    def test_when_a_reset_is_due(self):
        due = wifi.reset_due
        A, E = wifi.RESET_AFTER, wifi.RESET_EVERY
        self.assertFalse(due('not_found', 0, None, A - 1, False))         # not down long enough
        self.assertTrue(due('not_found', 0, None, A, False))
        self.assertTrue(due('connecting', 0, None, A, False))             # half-joined counts
        self.assertFalse(due('wrong_password', 0, None, A, False))        # the person's to fix
        self.assertFalse(due('none', 0, None, A, False))                  # no adapter to reset
        self.assertFalse(due('not_found', 0, None, A, True))              # the cable carries the clock
        self.assertFalse(due('not_found', 0, A, A + E - 1, False))        # waits between resets
        self.assertTrue(due('not_found', 0, A, A + E, False))
        self.assertTrue(due('not_found', 5000, 100, 5000 + A, False))     # a new outage starts afresh

    def run_service(self, states, cable=False):
        resets, logs, now = [], [], [0]
        svc = wifi.Service(log=logs.append, cable=lambda: cable, clock=lambda: now[0],
                           reset=lambda where, reload_driver: resets.append((where, reload_driver)) or 'reset')
        svc.saved = {'ssid': 'Home'}
        svc.where = 'wlx0'
        svc.stop = lambda: None
        for t, state in states:
            now[0] = t
            svc.iface = 'wlx0'
            svc.watch({'state': state})
        return svc, resets, logs

    def test_resets_while_down_and_reloads_the_driver_from_the_second_time(self):
        A, E = wifi.RESET_AFTER, wifi.RESET_EVERY
        svc, resets, logs = self.run_service([(0, 'connected'), (10, 'not_found'), (10 + A, 'not_found'),
                                              (10 + A + 60, 'not_found'), (10 + A + E, 'not_found')])
        self.assertEqual(resets, [('wlx0', False), ('wlx0', True)])  # where, reload
        self.assertEqual(svc.resets, 2)
        svc.watch({'state': 'connected'})
        self.assertEqual(svc.resets, 0)
        self.assertIn('Wi-Fi: back after 2 resets', logs)

    def test_never_while_the_cable_is_in_or_the_password_is_wrong(self):
        A = wifi.RESET_AFTER
        _, resets, _ = self.run_service([(0, 'not_found'), (A * 3, 'not_found')], cable=True)
        self.assertEqual(resets, [])
        _, resets, _ = self.run_service([(0, 'wrong_password'), (A * 3, 'wrong_password')])
        self.assertEqual(resets, [])

    def fake_usb(self):
        """A /sys shaped like the clock's: the adapter 2-1 on root hub usb2,
        its port usb2-port1 under the hub's interface 2-0:1.0, the
        controller 1c1b000.usb bound to ehci-platform."""
        d = tempfile.mkdtemp()
        ctrl = os.path.join(d, 'devices', '1c1b000.usb')
        usb = os.path.join(ctrl, 'usb2', '2-1')
        os.makedirs(os.path.join(usb, '2-1:1.0'))
        with open(os.path.join(usb, 'idVendor'), 'w') as f:
            f.write('0bda')
        port = os.path.join(ctrl, 'usb2', '2-0:1.0', 'usb2-port1')
        os.makedirs(port)
        with open(os.path.join(port, 'disable'), 'w') as f:
            f.write('0')
        os.symlink(usb, os.path.join(port, 'device'))
        drv = os.path.join(d, 'drivers', 'ehci-platform')
        os.makedirs(drv)
        for name in ('bind', 'unbind'):
            open(os.path.join(drv, name), 'w').close()
        os.symlink(drv, os.path.join(ctrl, 'driver'))
        net = os.path.join(d, 'net')
        os.makedirs(os.path.join(net, 'wlx0'))
        os.symlink(os.path.join(usb, '2-1:1.0'), os.path.join(net, 'wlx0', 'device'))
        return d, net, usb, port, drv

    def test_finds_the_adapters_port_and_controller(self):
        d, net, usb, port, drv = self.fake_usb()
        where = wifi.locate('wlx0', net)
        self.assertEqual(where['port'], os.path.realpath(port))
        self.assertEqual(where['controller'], (os.path.realpath(drv), '1c1b000.usb'))
        os.makedirs(os.path.join(net, 'eth0'))
        self.assertIsNone(wifi.locate('eth0', net))
        self.assertEqual(wifi.reset_adapter(None), 'not a USB adapter, left alone')

    def test_the_reset_turns_the_port_off_then_on(self):
        d, net, usb, port, drv = self.fake_usb()
        seen = []

        def pause(_):
            with open(os.path.join(port, 'disable')) as f:
                seen.append(f.read())
        self.assertEqual(wifi.reset_adapter(wifi.locate('wlx0', net), pause=pause), 'reset at its USB port')
        with open(os.path.join(port, 'disable')) as f:
            seen.append(f.read())
        self.assertEqual(seen, ['1', '0'])

    def test_the_port_comes_back_on_even_when_the_adapter_leaves_the_bus(self):
        """26 Dec 2026: turning the adapter off made it leave the bus, its
        folder went with it, and the old reset had nothing left to turn back
        on. The port is the hub's, so it is still there."""
        import shutil
        d, net, usb, port, drv = self.fake_usb()
        where = wifi.locate('wlx0', net)
        wifi.reset_adapter(where, pause=lambda _: shutil.rmtree(usb))
        with open(os.path.join(port, 'disable')) as f:
            self.assertEqual(f.read(), '0')

    def test_the_port_comes_back_on_even_when_the_driver_reload_fails(self):
        d, net, usb, port, drv = self.fake_usb()
        where = dict(wifi.locate('wlx0', net), module='rtl8xxxu')

        def run(*a, **k):
            raise OSError('no modprobe')
        with self.assertRaises(OSError):
            wifi.reset_adapter(where, reload_driver=True, run=run, pause=lambda _: None)
        with open(os.path.join(port, 'disable')) as f:
            self.assertEqual(f.read(), '0')

    def test_restarting_the_controller_unbinds_then_binds_it(self):
        d, net, usb, port, drv = self.fake_usb()
        where = wifi.locate('wlx0', net)
        self.assertEqual(wifi.restart_controller(where, pause=lambda _: None), 'USB controller 1c1b000.usb restarted')
        for name in ('unbind', 'bind'):
            with open(os.path.join(drv, name)) as f:
                self.assertEqual(f.read(), '1c1b000.usb')
        self.assertEqual(wifi.restart_controller(None), 'no USB controller to restart')

    def test_where_it_was_survives_a_restart(self):
        d, net, usb, port, drv = self.fake_usb()
        path = os.path.join(d, 'lib', 'wifi-adapter.json')
        where = wifi.locate('wlx0', net)
        wifi.save_where(where, path)
        self.assertEqual(wifi.load_where(path), where)
        self.assertIsNone(wifi.load_where(os.path.join(d, 'nothing.json')))

    def test_what_to_do_about_a_missing_adapter(self):
        act = wifi.gone_action
        R, E, B, G = wifi.GONE_RESCAN, wifi.GONE_EVERY, wifi.GONE_REBOOT, wifi.REBOOT_GAP
        self.assertIsNone(act(None, None, 1000, None))                     # not missing
        self.assertIsNone(act(0, None, R - 1, None))                        # give it a moment
        self.assertEqual(act(0, None, R, None), 'rescan')
        self.assertIsNone(act(0, R, R + E - 1, None))                       # waits between rescans
        self.assertEqual(act(0, R, R + E, None), 'rescan')
        self.assertEqual(act(0, R, B, None), 'reboot')
        self.assertNotEqual(act(10 ** 6, R, 10 ** 6 + B, 10 ** 6 - 60), 'reboot')   # restarted lately
        self.assertEqual(act(10 ** 6, R, 10 ** 6 + B, 10 ** 6 - G), 'reboot')

    def run_gone(self, times, cable=False, rebooted=None):
        logs, rescans, reboots, now = [], [], [], [0]
        svc = wifi.Service(log=logs.append, cable=lambda: cable, clock=lambda: now[0],
                           rescan=lambda where: rescans.append(now[0]) or 'USB controller restarted',
                           restart=lambda: reboots.append(now[0]), rebooted=lambda: rebooted)
        svc.saved = {'ssid': 'Home'}
        svc.where = {'port': None, 'controller': ('drv', '1c1b000.usb'), 'module': None}
        for t in times:
            now[0] = t
            svc.iface = None
            svc.watch({'state': 'none'})
        return svc, rescans, reboots, logs

    def test_a_missing_adapter_is_looked_for_then_the_clock_restarts(self):
        """The 7-hour outage: with no adapter, nothing was ever tried again."""
        R, E, B = wifi.GONE_RESCAN, wifi.GONE_EVERY, wifi.GONE_REBOOT
        svc, rescans, reboots, logs = self.run_gone(range(0, B + 1, 10))
        self.assertEqual(rescans, [R, R + E])
        self.assertEqual(reboots, [B])
        self.assertTrue(any('restarting the clock' in m for m in logs))
        svc.watch({'state': 'connected'})
        self.assertIsNone(svc.gone_since)

    def test_no_restart_with_the_cable_in_or_after_a_recent_one(self):
        B = wifi.GONE_REBOOT
        _, rescans, reboots, _ = self.run_gone(range(0, B + 1, 10), cable=True)
        self.assertEqual((rescans, reboots), ([], []))
        _, rescans, reboots, _ = self.run_gone(range(10 ** 6, 10 ** 6 + B + 1, 10), rebooted=10 ** 6 - 60)
        self.assertEqual(reboots, [])
        self.assertTrue(rescans)

    def test_the_restart_is_written_down_first(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'lib', 'wifi-reboot.json')
        ran = []
        wifi.reboot(path, clock=lambda: 1234.0, run=lambda cmd: ran.append((cmd, wifi.read_reboot(path))))
        self.assertEqual(ran, [(['systemctl', 'reboot'], 1234.0)])

    def test_a_cable_counts_only_with_a_link_on_a_real_port(self):
        d = tempfile.mkdtemp()
        for name, carrier, port, radio in (('lo', '1', False, False), ('wlx0', '1', True, True),
                                           ('end0', '0', True, False), ('br0', '1', False, False)):
            os.makedirs(os.path.join(d, name))
            with open(os.path.join(d, name, 'carrier'), 'w') as f:
                f.write(carrier)
            if port:
                os.makedirs(os.path.join(d, name, 'device'))
            if radio:
                os.makedirs(os.path.join(d, name, 'wireless'))
        self.assertFalse(wifi.cabled(d))
        with open(os.path.join(d, 'end0', 'carrier'), 'w') as f:
            f.write('1')
        self.assertTrue(wifi.cabled(d))

    def test_the_page_says_how_many_resets(self):
        self.assertEqual(web.wifi_words({'adapter': True, 'saved': 'Home', 'state': 'not_found', 'resets': 2}),
                         "Can't find Home. Check the name, and that the clock is in range. "
                         'Adapter reset 2 times so far.')
        self.assertNotIn('reset', web.wifi_words({'adapter': True, 'saved': 'Home', 'state': 'connected',
                                                  'resets': 2, 'address': '10.0.0.2'}))

    def test_the_card_gets_the_log_every_minute(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, 'deploy', 'weather-clock-journald.conf')) as f:
            text = f.read()
        self.assertIn('SyncIntervalSec=1m', text)
        with open(os.path.join(root, 'deploy', 'install.sh')) as f:
            self.assertIn('/etc/systemd/journald.conf.d/weather-clock.conf', f.read())

class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.client = wifi.Client(request=os.path.join(d, 'req.json'), status=os.path.join(d, 'status.json'))
        self.live = settings.Settings({}, os.path.join(d, 'settings.json'))
        self.shown = web.Shown()
        self.srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1', wifi=self.client)
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.dir.cleanup()

    def status(self, **st):
        with open(self.client.status_path, 'w') as f:
            json.dump(dict({'adapter': True, 'saved': None, 'state': 'idle', 'networks': []}, **st), f)

    def get(self, path='/'):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def post(self, form):
        req = urllib.request.Request(self.base + '/wifi', urllib.parse.urlencode(form).encode())
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req) as r:
                return r.status, r.headers.get('location'), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get('location'), e.read().decode()

    def test_lists_networks_escaped(self):
        self.status(networks=[{'ssid': '<b>Evil</b>', 'signal': -43, 'secure': True},
                              {'ssid': 'Cafe', 'signal': -80, 'secure': False}])
        body = self.get()
        self.assertIn('<span class="name">&lt;b&gt;Evil&lt;/b&gt;</span><span class="lock">🔒</span>', body)
        self.assertIn('<span class="name">Cafe</span><span class="lock"></span>', body)
        self.assertIn('Join This Open Network', body)
        self.assertNotIn('<b>Evil', body)

    def test_connect_hands_over_the_network_in_a_private_file(self):
        self.status(networks=[{'ssid': 'Home', 'signal': -43, 'secure': True}])
        code, where, _ = self.post({'action': 'connect', 'ssid': 'Home', 'other': '', 'password': 'hunter2-hunter2'})
        self.assertEqual((code, where), (303, '/?wifi=1#network'))
        with open(self.client.request_path) as f:
            self.assertEqual(json.load(f), {'action': 'connect', 'ssid': 'Home',
                                            'password': 'hunter2-hunter2', 'hidden': False})
        self.assertEqual(os.stat(self.client.request_path).st_mode & 0o777, 0o600)

    def test_other_network_is_typed_and_treated_as_hidden(self):
        self.status()
        self.post({'action': 'connect', 'ssid': '', 'other': 'Attic', 'password': 'password123'})
        with open(self.client.request_path) as f:
            req = json.load(f)
        self.assertEqual((req['ssid'], req['hidden']), ('Attic', True))

    def test_a_bad_password_is_refused_and_never_echoed(self):
        self.status()
        code, _, body = self.post({'action': 'connect', 'ssid': 'Home', 'password': 'tiny7'})
        self.assertEqual(code, 400)
        self.assertIn('8 to 63 characters', body)
        self.assertNotIn('tiny7', body)
        self.assertFalse(os.path.exists(self.client.request_path))

    def test_the_status_line_carries_no_password(self):
        self.status(saved='Home', state='connected', address='192.168.88.70', signal=-50)
        self.assertEqual(json.loads(self.get('/wifi'))['text'],
                         'Connected to Home (strong signal). Address 192.168.88.70.')
        self.assertIn('Forget Home', self.get())

    def test_a_saved_network_out_of_range_can_still_be_forgotten(self):
        self.status(saved='Cabin', state='not_found', networks=[{'ssid': 'Home', 'signal': -50, 'secure': True}])
        self.assertIn('Forget Cabin', self.get())

    def test_no_adapter_no_form(self):
        self.status(adapter=False)
        body = self.get()
        self.assertIn('No Wi-Fi adapter is plugged in.', body)
        self.assertNotIn('action="/wifi"', body)

    def test_a_network_name_cannot_fill_a_slot_in_the_page(self):
        self.status(networks=[{'ssid': '%%STATE%%', 'signal': -50, 'secure': True}])
        body = self.get()
        self.assertIn('<span class="name">%%STATE%%</span>', body)
        self.assertIn('let state = {', body)

    def test_an_unknown_action_is_refused(self):
        self.status()
        self.assertEqual(self.post({'action': 'reboot'})[0], 400)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


if __name__ == '__main__':
    unittest.main()


class KeepsItsName(unittest.TestCase):
    """avahi renames the clock -2 when the network blinks; it gets its name back."""

    def run_with(self, answers):
        calls = []

        def run(args, **kw):
            calls.append(args)
            out = answers.get(args[0], '')
            return type('R', (), {'returncode': 0, 'stdout': out})()
        return calls, run

    def test_a_renamed_clock_restarts_avahi_after_a_minute_and_not_again_for_ten(self):
        from weatherclock import link
        calls, run = self.run_with({'busctl': 's "wxclock-614ca0-2"\n'})
        t = [0.0]
        keeper = link.NameKeeper(run=run, clock=lambda: t[0], hostname=lambda: 'wxclock-614ca0')
        restarts = lambda: sum(1 for c in calls if c[0] == 'systemctl')
        keeper.check(log=lambda *a, **k: None)
        t[0] = 30
        keeper.check(log=lambda *a, **k: None)
        self.assertEqual(restarts(), 0)                  # could be a blink; wait a minute
        t[0] = 61
        self.assertTrue(keeper.check(log=lambda *a, **k: None))
        self.assertEqual(calls[-1], ['systemctl', 'restart', 'avahi-daemon'])
        for t[0] in (130, 300, 600):
            keeper.check(log=lambda *a, **k: None)
        self.assertEqual(restarts(), 1)                  # two boxes with one name do not fight in a loop
        t[0] = 700
        keeper.check(log=lambda *a, **k: None)
        self.assertEqual(restarts(), 2)

    def test_the_right_name_or_no_answer_does_nothing(self):
        from weatherclock import link
        for answer in ('s "wxclock-614ca0"\n', ''):
            calls, run = self.run_with({'busctl': answer})
            keeper = link.NameKeeper(run=run, clock=lambda: 1000.0, hostname=lambda: 'wxclock-614ca0')
            keeper.wrong_since = 0.0
            self.assertFalse(keeper.check(log=lambda *a, **k: None))
            self.assertFalse(any(c[0] == 'systemctl' for c in calls))

    def test_an_update_restarts_the_network_watchers_only_when_they_changed(self):
        text = open(os.path.join(os.path.dirname(__file__), '..', 'deploy', 'install.sh')).read()
        self.assertNotIn('systemctl restart weather-clock-link.service weather-clock-wifi.service', text)
        self.assertIn('|| systemctl restart weather-clock-wifi.service', text)
        self.assertNotIn('udevadm trigger\n', text)
