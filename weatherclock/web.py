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
from .settings import CHOICES, LABELS

ORDER = ['layout', 'time_format', 'date_format', 'time_seconds', 'weather_seconds',
         'calm_color', 'night_off', 'night_on', 'digit_style']

SWATCH = {'off': '#1b1f24', 'red': '#d93a3a', 'green': '#2fb35a', 'blue': '#3a6fd9',
          'yellow': '#e6c229', 'cyan': '#2bbfc9', 'magenta': '#c63ac9', 'white': '#eef3f5'}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weather Clock</title>
<style>
 body {{ font: 16px -apple-system, system-ui, sans-serif; margin: 0; background: #f4f5f7; color: #1f2328; }}
 main {{ max-width: 460px; margin: 0 auto; padding: 20px 16px 40px; }}
 h1 {{ font-size: 22px; margin: 4px 0 16px; }}
 .lcd {{ background: #1f2328; border-radius: 12px; padding: 14px; margin-bottom: 20px; }}
 .glass {{ border-radius: 6px; padding: 10px 12px; font: 22px/1.35 ui-monospace, Menlo, monospace;
          white-space: pre; color: #142030; transition: background .3s; overflow: hidden; }}
 .glass.dark {{ color: #9aa4ad; }}
 label {{ display: block; font-weight: 600; margin: 14px 0 6px; }}
 select {{ width: 100%; font-size: 16px; padding: 10px; border-radius: 8px; border: 1px solid #c9ced4; background: #fff; }}
 button {{ margin-top: 22px; width: 100%; font-size: 17px; font-weight: 600; padding: 12px; border: 0;
          border-radius: 8px; background: #1f6feb; color: #fff; }}
 .saved {{ background: #dafbe1; color: #116329; padding: 10px 12px; border-radius: 8px; margin-bottom: 14px; }}
 .note {{ color: #57606a; font-size: 14px; margin-top: 18px; }}
</style></head><body><main>
<h1>Weather Clock</h1>
{saved}
<div class="lcd"><div id="glass" class="glass{dark}" style="background:{bg}">{l1}
{l2}</div></div>
<form method="post" action="/">
{fields}
<button type="submit">Save</button>
</form>
<p class="note">Alerts always win: red for a warning, yellow for a watch, cyan for an advisory,
magenta when the clock cannot check for alerts.</p>
</main>
<script>
const sw = {swatch};
async function tick() {{
  try {{
    const r = await fetch('/now', {{cache: 'no-store'}});
    const s = await r.json();
    const g = document.getElementById('glass');
    g.textContent = s.line1 + '\\n' + s.line2;
    g.style.background = sw[s.color] || '#eef3f5';
    g.classList.toggle('dark', s.color === 'off');
  }} catch (e) {{}}
}}
setInterval(tick, 1000);
</script>
</body></html>
"""


def page(current, shown, saved=False):
    fields = []
    for key in ORDER:
        opts = []
        for value, label in CHOICES[key]:
            v = '' if value is None else str(value)
            sel = ' selected' if current.get(key) == value else ''
            opts.append('<option value="%s"%s>%s</option>' % (html.escape(v), sel, html.escape(label)))
        fields.append('<label for="%s">%s</label><select id="%s" name="%s">%s</select>'
                      % (key, html.escape(LABELS[key]), key, key, ''.join(opts)))
    l1, l2, color = shown
    return PAGE.format(
        saved='<div class="saved">Saved. The screen has changed.</div>' if saved else '',
        dark=' dark' if color == 'off' else '',
        bg=SWATCH.get(color, '#eef3f5'),
        l1=html.escape(l1), l2=html.escape(l2),
        fields='\n'.join(fields),
        swatch=json.dumps(SWATCH),
    )


class Shown:
    """The last frame drawn, as plain text, for the page's live preview."""

    def __init__(self):
        self._lock = threading.Lock()
        self._frame = (' ' * 16, ' ' * 16, 'white')

    def set(self, line1, line2, color, style):
        pieces = bigdigits.preview_map(style)
        with self._lock:
            self._frame = (lcd.as_text(line1, pieces), lcd.as_text(line2, pieces), color)

    def get(self):
        with self._lock:
            return self._frame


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
                l1, l2, c = shown.get()
                return self._send(200, json.dumps({'line1': l1, 'line2': l2, 'color': c}),
                                  'application/json')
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
