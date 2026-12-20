import json
import os
import tempfile
import unittest
import urllib.request
from datetime import datetime

from weatherclock import lcd, screens, settings, web


class SettingsRules(unittest.TestCase):
    def test_only_listed_picks_are_kept(self):
        kept = settings.clean({'time_format': '12h', 'time_seconds': '8', 'night_off': '',
                               'calm_color': 'red', 'screen': 'preview', 'gpio': 'x',
                               'date_format': '<script>'})
        self.assertEqual(kept, {'time_format': '12h', 'time_seconds': 8, 'night_off': None})

    def test_saved_picks_survive_a_restart_and_beat_the_install_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'settings.json')
            s = settings.Settings({'time_format': '24h', 'screen': 'gpio'}, path)
            self.assertEqual(s.current()['time_format'], '24h')
            s.update({'time_format': '12h_seconds', 'date_format': 'long'})
            again = settings.Settings({'time_format': '24h', 'screen': 'gpio'}, path)
            self.assertEqual(again.current()['time_format'], '12h_seconds')
            self.assertEqual(again.current()['date_format'], 'long')
            self.assertEqual(again.current()['screen'], 'gpio')   # wiring is not the page's

    def test_a_broken_saved_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'settings.json')
            with open(path, 'w') as f:
                f.write('{not json')
            self.assertEqual(settings.Settings({}, path).current()['layout'], 'time_date')

    def test_every_offered_pick_draws(self):
        now = datetime(2026, 12, 30, 23, 59, 59)
        for key, choices in settings.CHOICES.items():
            for value, label in choices:
                cfg = dict(screens.DEFAULTS, **{key: value})
                for t in (0, 9, 13, 17, 30):
                    l1, l2, c = screens.frame(now, None, cfg, t=t)
                    self.assertEqual((len(l1), len(l2)), (16, 16), (key, value))


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = settings.Settings({}, os.path.join(self.dir.name, 'settings.json'))
        self.shown = web.Shown()
        self.shown.set('  12:56:07 PM   ', ' Sun 12/20/2026 ', 'white', 'rounded')
        self.srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1')
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def test_page_shows_the_screen_and_each_setting(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('12:56:07 PM', body)                     # the picture's description
        for label in settings.LABELS.values():
            self.assertIn(label, body)
        now = json.loads(urllib.request.urlopen(self.base + '/now').read())
        self.assertEqual(bytes(now['codes'][1]), lcd.encode(' Sun 12/20/2026 '))
        self.assertEqual(now['color'], 'white')

    def test_the_page_draws_from_the_codes_the_screen_gets(self):
        # Exactly the bytes and custom shapes the screen is sent, never a
        # re-typed copy in another font.
        from weatherclock import bigdigits, screens
        top, bottom = screens.big_time(datetime(2026, 12, 20, 12, 56), style='segment')
        self.shown.set(top, bottom, 'yellow', 'segment')
        now = json.loads(urllib.request.urlopen(self.base + '/now').read())
        self.assertEqual(bytes(now['codes'][0]), lcd.encode(top))
        self.assertEqual(now['glyphs'][:5], bigdigits.glyphs('segment'))

    def test_the_font_is_the_screens_own(self):
        from weatherclock.font_a00 import FONT
        self.assertEqual(FONT[0xDF][:3], [0b11100, 0b10100, 0b11100])   # degree
        self.assertEqual(FONT[0xFF], [31] * 8)                          # full block
        self.assertEqual(FONT[ord('0')][2:5], [0b10011, 0b10101, 0b11001])  # slashed zero
        for code in range(0x20, 0x7E):
            self.assertIn(code, FONT)

    def test_saving_changes_the_live_settings(self):
        data = b'date_format=long&time_seconds=10&calm_color=red&screen=i2c'
        r = urllib.request.urlopen(urllib.request.Request(self.base + '/', data=data))
        self.assertIn('Saved', r.read().decode())               # followed the redirect
        cur = self.live.current()
        self.assertEqual((cur['date_format'], cur['time_seconds']), ('long', 10))
        self.assertEqual(cur['calm_color'], 'white')            # an alert color is refused
        self.assertNotEqual(cur.get('screen'), 'i2c')

    def test_text_on_the_screen_is_escaped(self):
        self.shown.set('</script><b>', '', 'white', 'rounded')
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertNotIn('</script><b>', body)
        self.assertNotIn('<b>', body.split('<script>')[1])


if __name__ == '__main__':
    unittest.main()
