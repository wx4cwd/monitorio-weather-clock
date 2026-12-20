import calendar
import os
import tempfile
import unittest

from weatherclock import rtc

GOOD = calendar.timegm((2026, 12, 20, 21, 0, 0))


class Box:
    """A fake /sys: rtc0 is the board's battery-less chip, the header bus is
    i2c-0 (TWI0) and the HDMI bus i2c-1, as on the real box."""

    def __init__(self, d):
        self.d = d
        self.rtc = os.path.join(d, 'class/rtc')
        self.i2c = os.path.join(d, 'bus/i2c/devices')
        self.synced = os.path.join(d, 'synchronized')
        self.mark = os.path.join(d, 'mark')
        self.chip('rtc0', 'sun6i-rtc 1f00000.rtc\n', 0)
        os.makedirs(self.i2c)
        for n, hw in ((0, '1c2ac00.i2c'), (1, '1ee0000.hdmi')):
            real = os.path.join(d, 'devices/platform/soc', hw, 'i2c-%d' % n)
            os.makedirs(real)
            os.symlink(real, os.path.join(self.i2c, 'i2c-%d' % n))
        self.set, self.written = [], []

    def chip(self, name, label, secs):
        os.makedirs(os.path.join(self.rtc, name), exist_ok=True)
        with open(os.path.join(self.rtc, name, 'name'), 'w') as f:
            f.write(label)
        p = os.path.join(self.rtc, name, 'since_epoch')
        if secs is None:
            if os.path.exists(p):
                os.remove(p)          # reading fails, as with a stopped oscillator
        else:
            with open(p, 'w') as f:
                f.write('%d\n' % secs)

    def module(self, secs):
        self.chip('rtc1', 'rtc-ds1307 0-0068\n', secs)

    def load(self):
        return rtc.load(self.rtc, self.i2c, self.synced, self.mark,
                        set_clock=self.set.append, modprobe=lambda n: None, wait=0.2)

    def save(self):
        return rtc.save(self.rtc, self.i2c, self.synced, dev_dir='/dev',
                        write=self.written.append, modprobe=lambda n: None, wait=0.2)


class Load(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.box = Box(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def test_a_module_with_a_good_time_sets_the_clock_and_leaves_the_mark(self):
        self.box.module(GOOD)
        self.assertEqual(self.box.load(), 0)
        self.assertEqual(self.box.set, [GOOD])
        self.assertTrue(os.path.exists(self.box.mark))

    def test_no_module_is_ordinary_and_tidies_up(self):
        self.assertEqual(self.box.load(), 0)
        self.assertEqual(self.box.set, [])
        self.assertFalse(os.path.exists(self.box.mark))
        bus = os.path.join(self.box.i2c, 'i2c-0')
        with open(os.path.join(bus, 'new_device')) as f:
            self.assertEqual(f.read(), 'ds3231 0x68\n')       # asked on the header bus, not HDMI
        self.assertTrue(os.path.exists(os.path.join(bus, 'delete_device')))

    def test_a_stopped_or_new_module_is_not_believed(self):
        self.box.module(None)
        self.box.load()
        self.assertEqual(self.box.set, [])
        self.assertFalse(os.path.exists(self.box.mark))

    def test_a_year_before_2026_is_not_believed(self):
        self.box.module(calendar.timegm((2000, 1, 1, 0, 0, 0)))
        self.box.load()
        self.assertEqual(self.box.set, [])
        self.assertFalse(os.path.exists(self.box.mark))

    def test_the_internet_time_wins_when_it_came_first(self):
        self.box.module(GOOD)
        open(self.box.synced, 'w').close()
        self.box.load()
        self.assertEqual(self.box.set, [])
        self.assertTrue(os.path.exists(self.box.mark))

    def test_the_boards_own_chip_is_never_the_module(self):
        self.assertIsNone(rtc.find_rtc(self.box.rtc))


class Save(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.box = Box(self.t.name)
        self.box.module(None)

    def tearDown(self):
        self.t.cleanup()

    def test_never_saves_a_guessed_time(self):
        self.box.save()
        self.assertEqual(self.box.written, [])

    def test_saves_once_the_internet_set_the_time(self):
        open(self.box.synced, 'w').close()
        self.box.save()
        self.assertEqual(self.box.written, ['/dev/rtc1'])


if __name__ == '__main__':
    unittest.main()


class Link(unittest.TestCase):
    def setUp(self):
        from weatherclock import link
        self.link = link
        self.t = tempfile.TemporaryDirectory()
        for name, flags in (('end0', '0x1002'), ('eth1', '0x1003'), ('lo', '0x9'), ('wlan0', '0x1002')):
            os.makedirs(os.path.join(self.t.name, name))
            with open(os.path.join(self.t.name, name, 'flags'), 'w') as f:
                f.write(flags + '\n')
        self.calls = []

    def tearDown(self):
        self.t.cleanup()

    def run_(self, ok=True):
        class R:
            returncode = 0 if ok else 1
        def run(cmd, **kw):
            self.calls.append(cmd)
            return R()
        return run

    def test_a_wired_port_that_is_down_is_asked_up_and_reconfigured(self):
        self.link.check(self.t.name, self.run_(), log=lambda *a, **k: None)
        self.assertEqual(self.calls, [['ip', 'link', 'set', 'dev', 'end0', 'up'],
                                      ['networkctl', 'reconfigure', 'end0']])

    def test_a_port_that_is_up_is_left_alone(self):
        with open(os.path.join(self.t.name, 'end0', 'flags'), 'w') as f:
            f.write('0x1003\n')
        self.link.check(self.t.name, self.run_(), log=lambda *a, **k: None)
        self.assertEqual(self.calls, [])

    def test_still_no_cable_means_no_reconfigure(self):
        self.link.check(self.t.name, self.run_(ok=False), log=lambda *a, **k: None)
        self.assertEqual(self.calls, [['ip', 'link', 'set', 'dev', 'end0', 'up']])
