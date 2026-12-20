"""The box's own settings page: what the screen shows right now, and a menu
for each setting. Saving changes the screen at once.

It is on the home network only, with no password, so it offers only picks
from settings.CHOICES and reads nothing else from a request.
"""

import html
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import bigdigits, lcd
from .font_a00 import FONT
from .settings import CHOICES, LABELS

ORDER = ['layout', 'time_format', 'date_format', 'time_seconds', 'weather_seconds',
         'calm_color', 'night_off', 'night_on', 'digit_style']

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weather Clock</title>
<style>
 body {{ font: 16px -apple-system, system-ui, sans-serif; margin: 0; background: #f4f5f7; color: #1f2328; }}
 main {{ max-width: 460px; margin: 0 auto; padding: 20px 16px 40px; }}
 h1 {{ font-size: 22px; margin: 4px 0 16px; }}
 .lcd {{ background: #1f2328; border-radius: 12px; padding: 14px; margin-bottom: 20px; }}
 canvas {{ display: block; width: 100%; height: auto; border-radius: 6px; }}
 label {{ display: block; font-weight: 600; margin: 14px 0 6px; }}
 select {{ width: 100%; font-size: 16px; padding: 10px; border-radius: 8px; border: 1px solid #c9ced4; background: #fff; }}
 button {{ margin-top: 22px; width: 100%; font-size: 17px; font-weight: 600; padding: 12px; border: 0;
          border-radius: 8px; background: #1f6feb; color: #fff; }}
 .saved {{ background: #dafbe1; color: #116329; padding: 10px 12px; border-radius: 8px; margin-bottom: 14px; }}
 .note {{ color: #57606a; font-size: 14px; margin-top: 18px; }}
</style></head><body><main>
<h1>Weather Clock</h1>
{saved}
<div class="lcd"><canvas id="glass" width="{cw}" height="{ch}" role="img" aria-label="{alt}"></canvas></div>
<form method="post" action="/">
{fields}
<button type="submit">Save</button>
</form>
<p class="note">Alerts always win: red for a warning, yellow for a watch, cyan for an advisory,
magenta when the clock cannot check for alerts.</p>
</main>
<script>
// Draws the screen dot for dot: the same character codes the box sends it,
// the chip's own font for codes 32-255, the box's custom shapes for 0-7.
const FONT = {font};
const LOOK = {look};
let state = {state};
const DOT = 4, PITCH = 5, PAD = 10, CW = 5 * PITCH, CH = 8 * PITCH, GAP = PITCH;
function draw() {{
  const cv = document.getElementById('glass'), g = cv.getContext('2d');
  const c = LOOK[state.color] || LOOK.white;
  g.fillStyle = c.bg; g.fillRect(0, 0, cv.width, cv.height);
  state.codes.forEach((row, r) => row.forEach((code, col) => {{
    const rows = code < 8 ? state.glyphs[code] || [0,0,0,0,0,0,0,0] : FONT[code] || [0,0,0,0,0,0,0,0];
    const x0 = PAD + col * (CW + GAP), y0 = PAD + r * (CH + GAP);
    for (let y = 0; y < 8; y++) for (let x = 0; x < 5; x++) {{
      g.fillStyle = (rows[y] >> (4 - x)) & 1 ? c.on : c.off;
      g.fillRect(x0 + x * PITCH, y0 + y * PITCH, DOT, DOT);
    }}
  }}));
  cv.setAttribute('aria-label', state.text);
}}
async function tick() {{
  try {{
    const r = await fetch('/now', {{cache: 'no-store'}});
    state = await r.json();
    draw();
  }} catch (e) {{}}
}}
draw();
setInterval(tick, 500);
</script>
</body></html>
"""


# How the glass looks for each backlight color, for the two kinds of
# character screen: dark letters on the lit color (positive), or letters lit
# in the color on black (negative). `lcd_look` in the settings file says which.
LOOKS = {
    'positive': {
        'off': {'bg': '#2b3034', 'on': '#16191c', 'off': '#2e3337'},
        'red': {'bg': '#e0453f', 'on': '#3a0d0b', 'off': '#d94039'},
        'green': {'bg': '#46c46c', 'on': '#0b2e16', 'off': '#41bb66'},
        'blue': {'bg': '#4f7fe6', 'on': '#0b1840', 'off': '#4a79de'},
        'yellow': {'bg': '#ecd04a', 'on': '#3d3205', 'off': '#e4c744'},
        'cyan': {'bg': '#45cbd3', 'on': '#08363a', 'off': '#40c2ca'},
        'magenta': {'bg': '#d354d6', 'on': '#3b0a3c', 'off': '#ca4ecd'},
        'white': {'bg': '#e4ecef', 'on': '#16202a', 'off': '#d9e2e6'},
    },
    'negative': {
        'off': {'bg': '#0b0d0f', 'on': '#1d2124', 'off': '#101315'},
        'red': {'bg': '#0b0d0f', 'on': '#ff5a52', 'off': '#1a1112'},
        'green': {'bg': '#0b0d0f', 'on': '#5cf08a', 'off': '#101a13'},
        'blue': {'bg': '#0b0d0f', 'on': '#6f9cff', 'off': '#10131c'},
        'yellow': {'bg': '#0b0d0f', 'on': '#ffe066', 'off': '#1a1810'},
        'cyan': {'bg': '#0b0d0f', 'on': '#5fe8f0', 'off': '#0f191a'},
        'magenta': {'bg': '#0b0d0f', 'on': '#f070f3', 'off': '#1a101a'},
        'white': {'bg': '#0b0d0f', 'on': '#f2f6f8', 'off': '#16191c'},
    },
}

CANVAS = (10 * 2 + 16 * 25 + 15 * 5, 10 * 2 + 2 * 40 + 5)     # PAD, cells, gaps


def page(current, state, saved=False):
    fields = []
    for key in ORDER:
        opts = []
        for value, label in CHOICES[key]:
            v = '' if value is None else str(value)
            sel = ' selected' if current.get(key) == value else ''
            opts.append('<option value="%s"%s>%s</option>' % (html.escape(v), sel, html.escape(label)))
        fields.append('<label for="%s">%s</label><select id="%s" name="%s">%s</select>'
                      % (key, html.escape(LABELS[key]), key, key, ''.join(opts)))

    look = LOOKS.get(current.get('lcd_look'), LOOKS['positive'])
    return PAGE.format(
        saved='<div class="saved">Saved. The screen has changed.</div>' if saved else '',
        cw=CANVAS[0], ch=CANVAS[1],
        alt=html.escape(state['text']),
        fields='\n'.join(fields),
        font=_js(FONT), look=_js(look), state=_js(state),
    )


def _js(value):
    """JSON for inside a <script>: '<' escaped, so no text from the screen can
    close the script tag."""
    return json.dumps(value).replace('<', '\\u003c')


class Shown:
    """The last frame drawn, as the screen has it: the character codes sent
    for each line, the 8 custom shapes loaded, and the backlight color."""

    def __init__(self):
        self._lock = threading.Lock()
        blank = list(lcd.encode(' ' * 16))
        self._state = {'codes': [blank, blank], 'glyphs': bigdigits.glyphs('rounded'),
                       'color': 'white', 'text': ''}

    def set(self, line1, line2, color, style):
        state = {'codes': [list(lcd.encode(line1)), list(lcd.encode(line2))],
                 'glyphs': bigdigits.glyphs(style or 'rounded'),
                 'color': color,
                 'text': (lcd.as_text(line1).strip() + ' / ' + lcd.as_text(line2).strip())}
        with self._lock:
            self._state = state

    def get(self):
        with self._lock:
            return dict(self._state)


def handler(settings, shown):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, kind='text/html; charset=utf-8', extra=()):
            data = body.encode('utf-8')
            self.send_response(code)
            self.send_header('content-type', kind)
            self.send_header('cache-control', 'no-store')
            self.send_header('content-length', str(len(data)))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path)
            if path.path == '/':
                saved = 'saved=1' in (path.query or '')
                return self._send(200, page(settings.current(), shown.get(), saved))
            if path.path == '/now':
                return self._send(200, json.dumps(shown.get()), 'application/json')
            return self._send(404, 'Not found', 'text/plain; charset=utf-8')

        def do_POST(self):
            if urllib.parse.urlparse(self.path).path != '/':
                return self._send(404, 'Not found', 'text/plain; charset=utf-8')
            n = int(self.headers.get('content-length') or 0)
            if n > 4096:
                return self._send(413, 'Too large', 'text/plain; charset=utf-8')
            form = urllib.parse.parse_qs(self.rfile.read(n).decode('utf-8', 'replace'),
                                         keep_blank_values=True)
            settings.update({k: v[-1] for k, v in form.items()})
            return self._send(303, '', extra=[('location', '/?saved=1')])

        def log_message(self, *args):
            pass                          # quiet: a phone polling /now every second

    return H


def serve(settings, shown, port=80, host='0.0.0.0'):
    srv = ThreadingHTTPServer((host, port), handler(settings, shown))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
