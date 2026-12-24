"""The Language tab: every screen phrase can be reworded, and saved as a
language file."""

import json
import os
import tempfile
import unittest
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from weatherclock import alarmui, buttons, readings, screens, settings, web, words

CST = timezone(timedelta(hours=-6))


class Words(unittest.TestCase):
    def tearDown(self):
        words.use({})

    def test_every_key_is_unique_and_the_defaults_fit_the_markers(self):
        keys = [k for _, rows in words.CATALOG for k, _, _ in rows]
        self.assertEqual(len(keys), len(set(keys)))

    def test_a_reworded_phrase_may_move_or_drop_a_marker_but_not_invent_one(self):
        kept = words.clean({'al.until': 'Wakes {time}', 'al.inmin': 'Soon', 'f.rain': 'Rain {typo}',
                            'nope': 'x', 'al.wake': 'Wake Up', 'al.snoozed': 7})
        self.assertEqual(kept, {'al.until': 'Wakes {time}', 'al.inmin': 'Soon'})

    def test_say_fills_the_markers(self):
        words.use({'al.until': 'Rings {time} again'})
        self.assertEqual(words.say('al.until', time='6:39 AM'), 'Rings 6:39 AM again')
        self.assertEqual(words.say('f.rain', n=40), 'Rain chance 40%')

    def test_the_screens_use_the_new_words(self):
        words.use({'day.wed': 'Mie', 'w.offline': 'Sin datos', 'moon.4': 'Luna llena', 'al.wake': 'Arriba'})
        now = datetime(2026, 12, 23, 6, 30, tzinfo=CST)                 # a Wednesday
        self.assertTrue(screens.date_text(now).startswith('Mie '))
        self.assertEqual(screens.reading_pages(None), ['Sin datos'])
        self.assertIn('Arriba', alarmui.ringing(now, dict(screens.DEFAULTS), 0)[1])
        words.use({'moon.%d' % i: 'Luna' for i in range(8)})
        self.assertEqual(readings.moon(now.timestamp())[0], 'Luna')

    def test_a_language_file_holds_only_the_changes(self):
        f = words.language_file({'al.wake': 'Arriba', 'al.snoozed': 'Snoozed'}, 'Spanish')
        self.assertEqual(f, {'format': 'weather-clock-words', 'version': 1, 'language': 'Spanish',
                             'words': {'al.wake': 'Arriba'}})

    def test_settings_keep_the_words_cleaned(self):
        self.assertEqual(settings.clean({'words': json.dumps({'al.wake': 'Arriba', 'x': 'y'})}),
                         {'words': {'al.wake': 'Arriba'}})


class Page(unittest.TestCase):
    def test_the_tab_lists_every_phrase_and_saving_keeps_them(self):
        with tempfile.TemporaryDirectory() as d:
            s = settings.Settings({}, os.path.join(d, 's.json'))
            srv = web.serve(s, web.Shown(), port=0, host='127.0.0.1')
            base = 'http://127.0.0.1:%d' % srv.server_address[1]
            try:
                html = urllib.request.urlopen(base + '/').read().decode()
                self.assertEqual(html.count('data-w="'), len(words.DEFAULT))
                body = urllib.parse.urlencode({'words': json.dumps({'al.wake': 'Arriba'}), 'language': 'Spanish'})
                got = json.load(urllib.request.urlopen(base + '/words', body.encode()))
                self.assertEqual(got, {'ok': True, 'changed': 1})
                self.assertEqual(s.current()['words'], {'al.wake': 'Arriba'})
                self.assertIn('value="Arriba"', urllib.request.urlopen(base + '/').read().decode())
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == '__main__':
    unittest.main()


class Backup(unittest.TestCase):
    def tearDown(self):
        words.use({})

    def test_a_backup_carries_every_setting_but_the_keys_and_restores_on_another_clock(self):
        from weatherclock import pictures
        with tempfile.TemporaryDirectory() as d:
            a = settings.Settings({}, os.path.join(d, 'a.json'))
            a.update({'words': {'al.wake': 'Up {cat}'}, 'calm_color': 'green', 'davis_key': 'abcdefgh1234',
                      'davis_secret': 'secretsecret99'})
            pictures.use({})
            a.update({'pictures': {'cat': [1] * 8}})
            pictures.use(a.current()['pictures'])
            a.update({'words': {'al.wake': 'Up {cat}'}})
            b = settings.Settings({}, os.path.join(d, 'b.json'))
            sa = web.serve(a, web.Shown(), port=0, host='127.0.0.1')
            sb = web.serve(b, web.Shown(), port=0, host='127.0.0.1')
            try:
                raw = urllib.request.urlopen('http://127.0.0.1:%d/backup' % sa.server_address[1]).read()
                self.assertNotIn(b'secretsecret99', raw)
                self.assertNotIn(b'abcdefgh1234', raw)
                pictures.use({})                         # the other clock has never heard of the cat
                req = urllib.request.Request('http://127.0.0.1:%d/restore' % sb.server_address[1], raw,
                                             {'Content-Type': 'application/json'})
                self.assertTrue(json.load(urllib.request.urlopen(req))['ok'])
                got = b.current()
                self.assertEqual((got['calm_color'], got['words'], got['pictures']),
                                 ('green', {'al.wake': 'Up {cat}'}, {'cat': [1] * 8}))
                self.assertNotEqual(got.get('davis_secret'), 'secretsecret99')
            finally:
                for s in (sa, sb):
                    s.shutdown()
                    s.server_close()
                pictures.use({})
