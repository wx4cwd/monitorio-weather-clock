import json
import os
import tempfile
import unittest
import urllib.error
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
        self.found = [{'name': 'Dickson', 'label': 'Dickson, Tennessee, US', 'latitude': 36.077,
                       'longitude': -87.38779, 'country_code': 'US', 'timezone': 'America/Chicago'},
                      {'name': '<b>x', 'label': '<b>Evil</b>, US', 'latitude': 1, 'longitude': 2,
                       'country_code': 'US', 'timezone': 'America/Chicago'}]
        self.srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1',
                             state_dir=self.dir.name, geocode=lambda name: self.found)
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def test_page_shows_the_screen_and_each_setting(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('12:56:07 PM', body)                     # the picture's description
        for key, label in settings.LABELS.items():
            if key in ('show_lights', 'color_lights') or key.startswith('lights_'):
                continue                                       # only where a Home Lights is named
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
        self.assertNotIn('<b>', body.split('const FONT')[1])

    def test_a_new_box_asks_for_a_town(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('Not set yet', body)

    def test_search_lists_towns_escaped(self):
        body = urllib.request.urlopen(self.base + '/?find=37055').read().decode()
        self.assertIn('Dickson, Tennessee, US', body)
        self.assertNotIn('<b>Evil', body)
        self.assertIn('&lt;b&gt;Evil', body)

    def test_picking_a_town_saves_it_and_a_forged_one_is_refused(self):
        import urllib.parse, urllib.error
        data = urllib.parse.urlencode(self.found[0]).encode()
        urllib.request.urlopen(urllib.request.Request(self.base + '/place', data=data))
        self.assertEqual(self.live.current()['location']['label'], 'Dickson, Tennessee, US')
        bad = urllib.parse.urlencode(dict(self.found[0], timezone='Nowhere/Here')).encode()
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(self.base + '/place', data=bad))
        self.assertEqual(e.exception.code, 400)

    def test_update_buttons_leave_one_word_for_the_updater(self):
        import urllib.error
        urllib.request.urlopen(urllib.request.Request(self.base + '/update', data=b'action=install'))
        with open(os.path.join(self.dir.name, 'update-request')) as f:
            self.assertEqual(f.read(), 'install')
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(urllib.request.Request(self.base + '/update', data=b'action=rm+-rf'))

    def test_a_newer_release_offers_an_update(self):
        with open(os.path.join(self.dir.name, 'update.json'), 'w') as f:
            json.dump({'latest': '99.0.0', 'checked_at': 1}, f)
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('Update to 99.0.0', body)

    def test_five_tabs_each_drawn(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        for tab in ('screen', 'look', 'weather', 'network', 'system'):
            self.assertIn('id="tab-%s"' % tab, body)
            self.assertIn('href="#%s"' % tab, body)

    def test_one_pick_saves_on_its_own(self):
        req = urllib.request.Request(self.base + '/', data=b'calm_color=green', headers={'x-auto': '1'})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(json.loads(r.read()), {'kept': ['calm_color']})
        self.assertEqual(self.live.current()['calm_color'], 'green')
        bad = urllib.request.Request(self.base + '/', data=b'calm_color=red', headers={'x-auto': '1'})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(bad)
        self.assertEqual(e.exception.code, 400)
        self.assertEqual(self.live.current()['calm_color'], 'green')

    def test_restart_is_offered_only_when_the_clock_can_restart(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertNotIn('Restart clock', body)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(self.base + '/restart', data=b''))
        self.assertEqual(e.exception.code, 404)
        asked = []
        srv = web.serve(self.live, self.shown, port=0, host='127.0.0.1', restart=lambda: asked.append(1),
                        facts=lambda: {'name': 'wxclock-614ca0.local'})
        try:
            base = 'http://127.0.0.1:%d' % srv.server_address[1]
            body = urllib.request.urlopen(base + '/').read().decode()
            self.assertIn('Restart clock', body)
            self.assertIn('wxclock-614ca0.local', body)
            urllib.request.urlopen(urllib.request.Request(base + '/restart', data=b''))
            self.assertEqual(asked, [1])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_the_feed_choice_shows_only_where_install_named_one(self):
        body = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertNotIn('value="feed"', body)


if __name__ == '__main__':
    unittest.main()


class Theme(unittest.TestCase):
    def test_the_page_opens_light_and_offers_dark(self):
        from weatherclock import web
        page = web.PAGE
        light, dark = page.index(':root {'), page.index('[data-theme=dark] {')
        self.assertIn('--bg:#f4f6f9', page[light:dark])                 # light is the plain default
        self.assertIn('--bg:#0f1216', page[dark:])
        # Dark only when this browser chose it, applied before the page draws.
        self.assertLess(page.index("localStorage.getItem('wxclock-theme') === 'dark'"), page.index('<style>'))
        self.assertIn('id="theme"', page)
        self.assertIn('aria-label="Dark Theme"', page)


class HelpText(unittest.TestCase):
    """The (?) is Gantry's: a marker opening a panel that names the setting,
    the explanation under it (Always), or nothing (Off)."""

    def test_hint_draws_gantrys_marker_and_panel(self):
        row = web.field('night_off', {})
        self.assertIn('class="hlpq" data-hlp-tip="hlp-night_off"', row)
        self.assertIn('<span class="hlptip" id="hlp-night_off" hidden><b>Night Starts</b>', row)

    def test_always_shows_the_text_and_off_shows_nothing(self):
        always = web.field('night_off', {'help_text': 'always'})
        self.assertNotIn('hlpq', always)
        self.assertIn('class="hlp"', always)
        off = web.field('night_off', {'help_text': 'off'})
        self.assertNotIn('hlp', off)

    def test_a_setting_with_nothing_to_explain_has_no_marker(self):
        self.assertNotIn('hlpq', web.field('time_seconds', {}))

    def test_the_page_opens_the_panel_gantrys_way(self):
        self.assertIn("ev.target.closest('.hlpq')", web.PAGE)
        self.assertNotIn("button.q", web.PAGE)
