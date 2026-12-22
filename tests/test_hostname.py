import os
import tempfile
import unittest

from weatherclock import hostname


class Name(unittest.TestCase):
    def test_serial_first_then_wired_mac(self):
        self.assertEqual(hostname.choose('02c0008188614ca0', '028188614ca0'), 'wxclock-614ca0')
        self.assertEqual(hostname.choose(None, '0281886112ab'), 'wxclock-6112ab')
        self.assertIsNone(hostname.choose(None, None))

    def test_reads_the_serial_from_cpuinfo(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write('processor\t: 0\nHardware\t: Allwinner sun8i Family\nSerial\t\t: 02C0008188614CA0\n')
        try:
            self.assertEqual(hostname.serial(f.name), '02c0008188614ca0')
        finally:
            os.unlink(f.name)

    def test_an_all_zero_serial_is_no_serial(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write('Serial\t\t: 0000000000000000\n')
        try:
            self.assertIsNone(hostname.serial(f.name))
        finally:
            os.unlink(f.name)

    def test_wired_mac_skips_wifi(self):
        with tempfile.TemporaryDirectory() as net:
            for name, mac, wifi in (('end0', '02:81:88:61:4c:a0', False), ('wlx98', '98:48:27:bd:e5:45', True)):
                os.makedirs(os.path.join(net, name))
                with open(os.path.join(net, name, 'address'), 'w') as f:
                    f.write(mac + '\n')
                if wifi:
                    os.makedirs(os.path.join(net, name, 'wireless'))
            self.assertEqual(hostname.wired_mac(net), '028188614ca0')

    def test_a_name_somebody_chose_is_kept(self):
        self.assertTrue(hostname.should_rename('orangepione', 'wxclock-614ca0'))
        self.assertTrue(hostname.should_rename('wxclock-000001', 'wxclock-614ca0'))
        self.assertFalse(hostname.should_rename('kitchen-clock', 'wxclock-614ca0'))
        self.assertFalse(hostname.should_rename('wxclock-614ca0', 'wxclock-614ca0'))

    def test_hosts_file(self):
        text = '127.0.0.1   localhost orangepione\n::1         localhost ip6-localhost\n127.0.1.1   orangepione\n'
        out = hostname.hosts_text(text, 'orangepione', 'wxclock-614ca0')
        self.assertIn('127.0.1.1\twxclock-614ca0', out)
        self.assertNotIn('orangepione', out)
        self.assertIn('127.0.1.1\twxclock-614ca0', hostname.hosts_text('127.0.0.1 localhost\n', 'x', 'wxclock-614ca0'))


if __name__ == '__main__':
    unittest.main()
