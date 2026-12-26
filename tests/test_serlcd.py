"""SparkFun's SerLCD: the bytes it is sent, and the EEPROM it must not wear."""

import os
import tempfile
import unittest
import urllib.request
from unittest import mock

from weatherclock import bigdigits, light, serlcd, settings, web
from weatherclock import __main__ as clock


class Wire:
    def __init__(self):
        self.sent = []

    def __call__(self, data):
        self.sent.append(bytes(data))

    def joined(self):
        return b''.join(self.sent)

    def clear(self):
        self.sent = []


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make(fast=False, **kw):
    w, c = Wire(), Clock()
    s = serlcd.SerLcd(w, fast=fast, clock=c, wall=c, sleep=lambda s: None, animate=False, **kw)
    return s, w, c


class Screen(unittest.TestCase):
    def test_start_turns_off_pop_ups_and_splash_and_clears(self):
        s, w, _ = make()
        self.assertEqual(w.sent[:2], [bytes([0x7C, 0x2F, 0x7C, 0x31]), bytes([0x7C, 0x2D])])

    def test_lines_go_to_their_row_and_a_pipe_is_sent_twice(self):
        s, w, _ = make()
        w.clear()
        s.show('A|B'.ljust(16), 'xy'.ljust(16))
        self.assertEqual(w.sent[0], bytes([0xFE, 0x80]) + b'A||B' + b' ' * 13)
        self.assertEqual(w.sent[1], bytes([0xFE, 0xC0]) + b'xy' + b' ' * 14)

    def test_an_unchanged_line_is_not_sent_again(self):
        s, w, c = make()
        s.show('hello', 'there')
        w.clear()
        c.t += 1
        s.show('hello', 'world')
        self.assertEqual(w.sent, [bytes([0xFE, 0xC0]) + b'world'.ljust(16)])

    def test_a_20x4_shows_the_16x2_picture_in_the_middle(self):
        s, w, _ = make(columns=20, rows=4)
        w.clear()
        s.show('top'.center(16), 'bottom'.center(16))
        self.assertEqual(w.sent[0], bytes([0xFE, 0x80]) + b' ' * 20)            # rows 1 and 4 blank
        self.assertEqual(w.sent[1], bytes([0xFE, 0xC0]) + b'  ' + b'top'.center(16) + b'  ')
        self.assertEqual(w.sent[2], bytes([0xFE, 0x94]) + b'  ' + b'bottom'.center(16) + b'  ')
        self.assertEqual(w.sent[3], bytes([0xFE, 0xD4]) + b' ' * 20)

    def test_a_20x4_draws_its_own_four_rows(self):
        s, w, _ = make(columns=20, rows=4)
        w.clear()
        s.show_rows(['a' * 20, 'b' * 20, 'c' * 20, 'd' * 20])
        self.assertEqual([x[:2] for x in w.sent], [bytes([0xFE, a]) for a in (0x80, 0xC0, 0x94, 0xD4)])
        self.assertEqual(w.sent[3][2:], b'd' * 20)

    def test_contrast_is_sent_only_when_set(self):
        s, w, _ = make(contrast=40)
        self.assertIn(bytes([0x7C, 0x18, 40]), w.sent)
        s, w, _ = make()
        self.assertFalse(any(b[:2] == bytes([0x7C, 0x18]) for b in w.sent))

    def test_never_sends_the_cgram_address_command(self):
        """The firmware turns 0xFE 0x40 into a custom character numbered 229
        and writes its rows over other EEPROM settings."""
        for fast in (False, True):
            s, w, c = make(fast=fast, glyphs=bigdigits.glyphs('rounded'))
            for _ in range(5):
                c.t += 61
                s.show('12:00', 'now')
                s.load_glyphs([[i] * 8 for i in range(8)])
            data = w.joined()
            for i in range(len(data) - 1):
                if data[i] == 0xFE:
                    self.assertFalse(data[i + 1] & 0xC0 == 0x40, 'CGRAM address sent (fast=%s)' % fast)


class StockFirmware(unittest.TestCase):
    """SparkFun's firmware saves characters and colors: only on change, and
    never more often than the day's budget."""

    def test_characters_are_saved_only_when_they_change(self):
        g = bigdigits.glyphs('rounded')
        s, w, c = make(glyphs=g)
        saved = [b for b in w.sent if b[0] == 0x7C and 27 <= b[1] <= 34]
        self.assertEqual(len(saved), 8)
        w.clear()
        for _ in range(10):                      # ten minutes of self-repair
            c.t += 61
            s.show('a', 'b')
        self.assertFalse([b for b in w.sent if b[0] == 0x7C and 27 <= b[1] <= 34])

    def test_one_changed_character_saves_just_that_one(self):
        g = [list(x) for x in bigdigits.glyphs('rounded')]
        s, w, _ = make(glyphs=g)
        w.clear()
        g[3] = [31] * 8
        s.load_glyphs(g)
        self.assertEqual(w.sent, [bytes([0x7C, 27 + 3] + [31] * 8)])

    def test_a_saved_character_makes_the_lines_go_again(self):
        """The firmware starts the screen over after saving one, which blanks it."""
        s, w, c = make()
        s.show('hello', 'there')
        w.clear()
        s.load_glyphs([[1] * 8])
        c.t += 1
        s.show('hello', 'there')
        self.assertIn(bytes([0xFE, 0x80]) + b'hello'.ljust(16), w.sent)

    def test_characters_stop_changing_at_the_days_budget(self):
        s, w, c = make()
        for i in range(serlcd.GLYPH_WRITES_PER_DAY + 20):
            s.load_glyphs([[i % 2] * 8])
        saved = [b for b in w.sent if b[:2] == bytes([0x7C, 27])]
        self.assertEqual(len(saved), serlcd.GLYPH_WRITES_PER_DAY)
        c.t += 86400                             # a day later there is room again
        s.load_glyphs([[7] * 8])
        self.assertEqual(w.sent[-1], bytes([0x7C, 27] + [7] * 8))

    def test_a_flash_holds_still_instead_of_saving_twice_a_second(self):
        s, w, c = make()
        flash = light.make('red', {}, effect='flash')
        for _ in range(200):
            c.t += 0.25
            s.set(flash)
        colors = [b for b in w.sent if b[:2] == bytes([0x7C, 0x2B])]
        self.assertEqual(len(colors), 1)
        self.assertEqual(colors[0][2:], bytes([255, 0, 0]))

    def test_dimming_is_one_change_not_one_per_frame(self):
        s, w, c = make()
        for _ in range(50):
            c.t += 1
            s.set(light.make('white', {}, level=0.3))
        self.assertEqual(len([b for b in w.sent if b[:2] == bytes([0x7C, 0x2B])]), 1)

    def test_colors_stop_changing_at_the_days_budget(self):
        s, w, c = make()
        for i in range(serlcd.COLOR_WRITES_PER_DAY + 30):
            s.set(light.make('red' if i % 2 else 'blue', {}))
        self.assertEqual(len([b for b in w.sent if b[:2] == bytes([0x7C, 0x2B])]), serlcd.COLOR_WRITES_PER_DAY)

    def test_never_uses_the_clock_firmwares_commands(self):
        s, w, c = make(glyphs=bigdigits.glyphs('rounded'))
        s.set(light.make('green', {}, effect='breathe'))
        self.assertFalse([b for b in w.sent if b[0] == 0x7C and b[1] in (0x3A, 0x3B)])


class ClockFirmware(unittest.TestCase):
    """With the clock's two commands nothing is saved, so every effect runs."""

    def test_characters_and_colors_use_the_commands_that_save_nothing(self):
        s, w, c = make(fast=True, glyphs=bigdigits.glyphs('rounded'))
        s.set(light.make('blue', {}))
        self.assertFalse([b for b in w.sent if b[0] == 0x7C and (27 <= b[1] <= 34 or b[1] == 0x2B)])
        self.assertEqual(len([b for b in w.sent if b[:3] == bytes([0x7C, 0x3B, 0])]), 1)
        self.assertTrue([b for b in w.sent if b[:2] == bytes([0x7C, 0x3A])])

    def test_a_flash_goes_on_and_off(self):
        s, w, c = make(fast=True)
        s.set(light.make('red', {'flash_on': 0.5, 'flash_off': 0.5}, effect='flash'))
        seen = set()
        for _ in range(20):
            c.t += 0.25
            s.tick()
            seen.add(s.color)
        self.assertIn((255, 0, 0), seen)
        self.assertIn((0, 0, 0), seen)

    def test_the_minute_self_repair_sends_the_characters_again(self):
        g = bigdigits.glyphs('rounded')
        s, w, c = make(fast=True, glyphs=g)
        w.clear()
        c.t += 61
        s.show('a', 'b')
        self.assertEqual(len([b for b in w.sent if b[:2] == bytes([0x7C, 0x3B])]), 8)


    def test_the_commands_match_the_firmware_patch(self):
        import os
        patch = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             'firmware', 'openlcd', 'openlcd-weather-clock.patch')
        with open(patch) as f:
            text = f.read()
        self.assertIn('+    else if (incoming == %d) //: character' % serlcd.RGB_FAST, text)
        self.assertIn('+    else if (incoming == %d) //; character' % serlcd.CHAR_FAST, text)



class Unplugged(unittest.TestCase):
    def test_a_lost_screen_does_not_stop_the_clock_and_comes_back(self):
        s, w, c = make(glyphs=[[1] * 8])
        s.show('one', 'two')
        broken = [True]

        def write(data):
            if broken[0]:
                raise OSError(121, 'Remote I/O error')
            w(data)
        s.write = write
        c.t += 10
        s.show('three', 'four')                  # no exception
        self.assertTrue(s.lost)
        broken[0] = False
        w.clear()
        c.t += 2
        s.show('three', 'four')                  # not yet: waits 5 seconds
        self.assertEqual(w.sent, [])
        c.t += 5
        s.show('three', 'four')
        self.assertFalse(s.lost)
        self.assertIn(bytes([0x7C, 0x2D]), w.sent)              # started over
        self.assertIn(bytes([0xFE, 0x80]) + b'three'.ljust(16), w.sent)

    def test_nothing_answering_at_start_is_an_error(self):
        def write(data):
            raise OSError(6, 'No such device or address')
        with self.assertRaises(OSError):
            serlcd.SerLcd(write, clock=Clock(), wall=Clock(), sleep=lambda s: None, animate=False)


class Choosing(unittest.TestCase):
    def test_the_settings_page_sets_size_firmware_and_contrast(self):
        made = {}
        with mock.patch.object(serlcd, 'I2cWriter', lambda bus, address: Wire()), \
                mock.patch.object(serlcd, 'SerLcd', lambda w, **kw: made.update(kw) or 'screen'):
            serlcd.open_screen({'serlcd': {'bus': 0}, 'serlcd_size': '20x4', 'serlcd_firmware': 'fast',
                                'serlcd_contrast': 15})
        self.assertEqual((made['columns'], made['rows'], made['fast'], made['contrast']), (20, 4, True, 15))

    def test_a_missing_serlcd_falls_back_to_the_installed_screen(self):
        cfg = {'screen': 'gpio', 'screen_type': 'serlcd',
               'gpio': {'rs': 1, 'e': 2, 'd4': 3, 'd5': 4, 'd6': 5, 'd7': 6}}
        with mock.patch.object(serlcd, 'open_screen', side_effect=OSError(6, 'No such device')), \
                mock.patch.object(clock.lcd, 'GpioBus', lambda *a: 'bus'), \
                mock.patch.object(clock.lcd, 'Hd44780', lambda bus, glyphs=None: 'wired'):
            d = clock.Display(cfg)
        self.assertEqual(d.screen, 'wired')

    def test_the_serlcd_drives_its_own_backlight(self):
        with mock.patch.object(serlcd, 'open_screen', lambda cfg, glyphs=None: 'serlcd'):
            d = clock.Display({'screen': 'gpio', 'screen_type': 'serlcd', 'gpio': {}})
        self.assertEqual((d.screen, d.light), ('serlcd', 'serlcd'))

    def test_changing_the_screen_restarts_the_clock_and_nothing_else_does(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        live = settings.Settings({}, os.path.join(tmp.name, 'settings.json'))
        asked = []
        srv = web.serve(live, web.Shown(), port=0, host='127.0.0.1', restart=lambda: asked.append(1))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = 'http://127.0.0.1:%d' % srv.server_address[1]

        def post(body):
            urllib.request.urlopen(urllib.request.Request(base + '/', data=body.encode(),
                                                          headers={'x-auto': '1'})).read()
        post('calm_color=green')
        self.assertEqual(asked, [])
        post('screen_type=serlcd')
        self.assertEqual(asked, [1])
        post('screen_type=serlcd')                       # the same again: no restart
        self.assertEqual(asked, [1])
        post('serlcd_size=20x4')
        self.assertEqual(asked, [1, 1])
        body = urllib.request.urlopen(base + '/').read().decode()
        self.assertIn('SparkFun SerLCD', body)


if __name__ == '__main__':
    unittest.main()
