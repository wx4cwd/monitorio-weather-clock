"""The screen's pictures: one library, editable, and usable in any phrase."""

import json
import os
import tempfile
import unittest
import urllib.parse
import urllib.request

from weatherclock import alarmui, bigdigits, pictures, settings, web, words

CAT = [17, 27, 21, 17, 31, 21, 0, 0]


class Library(unittest.TestCase):
    def tearDown(self):
        pictures.use({})
        words.use({})

    def test_the_library_holds_the_pictures_the_screens_drew_before(self):
        self.assertEqual(alarmui.note_glyphs()[0], alarmui.BELL)
        self.assertEqual(bigdigits.glyphs('icons'), [list(g) for g in __import__('weatherclock.icons').icons.GLYPHS])

    def test_only_changes_and_good_names_are_kept(self):
        kept = pictures.clean({'bell': pictures.ORIGINAL['bell'], 'sun': CAT, 'cat': CAT, 'Cat!': CAT,
                               'time': CAT, 'dog': [1, 2, 3], 'owl': [99] * 8})
        self.assertEqual(kept, {'sun': CAT, 'cat': CAT})

    def test_an_edited_picture_is_used_everywhere(self):
        pictures.use({'bell': CAT, 'rain': CAT})
        self.assertEqual(alarmui.note_glyphs()[0], CAT)
        self.assertEqual(bigdigits.glyphs('icons')[4], CAT)

    def test_a_phrase_picture_takes_a_free_slot_and_reuses_one_already_there(self):
        pictures.use({'cat': CAT})
        words.use({'al.wake': 'Wake Up {cat}', 'al.off': '{bell} Off'})
        line = words.say('al.wake')
        base = [[i] * 8 for i in range(8)]
        a, b, g = pictures.place('\x00\x01' + line, '', None, base)
        self.assertEqual(a, '\x00\x01Wake Up \x02')
        self.assertEqual(g[2], CAT)
        a, b, g = pictures.place(words.say('al.off'), '', alarmui.note_glyphs(), base)
        self.assertEqual(a, '\x00 Off')                        # the bell already in slot 0

    def test_with_no_slot_free_a_picture_is_a_blank_not_someone_elses(self):
        pictures.use({'cat': CAT})
        full = ''.join(chr(i) for i in range(8))
        a, _, g = pictures.place(full + pictures.token('cat'), '', None, [[0] * 8] * 8)
        self.assertEqual(a, full + ' ')

    def test_a_phrase_may_name_a_picture_and_nothing_else_new(self):
        pictures.use({'cat': CAT})
        self.assertEqual(words.clean({'al.wake': '{cat} {sun} Up', 'al.on': '{dog} On'}), {'al.wake': '{cat} {sun} Up'})


class Page(unittest.TestCase):
    def tearDown(self):
        pictures.use({})

    def test_saving_a_new_picture_refuses_a_taken_name_and_delete_takes_it_away(self):
        with tempfile.TemporaryDirectory() as d:
            s = settings.Settings({}, os.path.join(d, 's.json'))
            srv = web.serve(s, web.Shown(), port=0, host='127.0.0.1')
            base = 'http://127.0.0.1:%d' % srv.server_address[1]

            def post(**f):
                try:
                    return json.load(urllib.request.urlopen(base + '/pictures', urllib.parse.urlencode(f).encode()))
                except urllib.error.HTTPError as e:
                    return json.load(e)
            try:
                got = post(name='cat', rows=json.dumps(CAT), new='1')
                self.assertIn('cat', [p['name'] for p in got['pictures']])
                self.assertEqual(s.current()['pictures'], {'cat': CAT})
                self.assertIn('already', post(name='bell', rows=json.dumps(CAT), new='1')['error'])
                self.assertIn('lowercase', post(name='Big Cat', rows=json.dumps(CAT), new='1')['error'])
                post(name='cat', delete='1')
                self.assertEqual(s.current()['pictures'], {})
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == '__main__':
    unittest.main()
