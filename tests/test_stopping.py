"""What the screen says while the clock stops and starts."""

import os
import tempfile
import unittest

from weatherclock import stopping, screens


class Why(unittest.TestCase):
    def test_an_update_says_updating_even_though_systemd_restarts_it(self):
        with tempfile.TemporaryDirectory() as d:
            mark = os.path.join(d, 'updating')
            stopping.mark_update(mark)
            self.assertEqual(stopping.why(mark, ask=lambda: ''), 'update')

    def test_a_reboot_and_a_shutdown_are_told_apart_by_systemds_queued_jobs(self):
        none = '/nonexistent/updating'
        self.assertEqual(stopping.why(none, ask=lambda: '1 reboot.target start waiting\n'), 'reboot')
        self.assertEqual(stopping.why(none, ask=lambda: '1 poweroff.target start waiting\n'), 'poweroff')
        self.assertEqual(stopping.why(none, ask=lambda: ''), 'restart')

    def test_every_message_fits_the_screen(self):
        for a, b in (stopping.lines(r) for r in stopping.KEYS):
            self.assertLessEqual(len(a), 16)
            self.assertLessEqual(len(b), 16)
            self.assertEqual(len(screens.center(a)), 16)

    def test_a_mark_that_cannot_be_written_is_not_an_error(self):
        stopping.mark_update('/nonexistent/dir/updating')


class Wired(unittest.TestCase):
    def test_the_clock_says_why_before_it_exits_and_the_updater_marks_first(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, 'weatherclock', '__main__.py')) as f:
            main = f.read()
        self.assertIn('signal.SIGTERM', main)
        self.assertIn("say('start')", main)
        self.assertIn("say(stop['why'] or stopping.why())", main)
        with open(os.path.join(here, 'weatherclock', 'update.py')) as f:
            upd = f.read()
        self.assertLess(upd.index('mark_update()  '), upd.index("['sh', 'deploy/install.sh']"))


if __name__ == '__main__':
    unittest.main()
