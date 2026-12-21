"""The box's own settings page: what the screen shows right now, and a menu
for each setting. Saving changes the screen at once.

It is on the home network only, with no password, so it offers only picks
from settings.CHOICES, a town found by the search (checked by
settings.clean_place), and two buttons that ask the updater to check or to
install the newest release. It reads nothing else from a request.

Wi-Fi is the one place a typed value goes further: a network name and its
password, checked by wifi.clean_request here and again by the root side,
handed over in RAM (wifi.Client), and never shown back. The page shows only
the network name and the state.
"""

import html
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, bigdigits, lcd, sources, wifi as wifimod
from .update import newer
from .font_a00 import FONT
from .settings import CHOICES, LABELS

ORDER = ['layout', 'time_format', 'date_format', 'time_seconds', 'weather_seconds',
         'calm_color', 'night_off', 'night_on', 'show_forecast', 'show_sun', 'show_icons',
         'show_lights', 'digit_style', 'weather_source', 'updates']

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
 h2 {{ font-size: 17px; margin: 28px 0 4px; }}
 .town {{ display: flex; gap: 8px; }}
 .town input {{ flex: 1; min-width: 0; font-size: 16px; padding: 10px; border-radius: 8px; border: 1px solid #c9ced4; }}
 .town button, .small {{ margin-top: 0; width: auto; padding: 10px 16px; }}
 .place {{ display: flex; justify-content: space-between; align-items: center; gap: 8px;
          background: #fff; border: 1px solid #d8dde2; border-radius: 8px; padding: 8px 10px; margin-top: 8px; }}
 .place button {{ margin: 0; width: auto; padding: 8px 14px; font-size: 15px; }}
 .now {{ margin: 6px 0 10px; }}
 .row {{ display: flex; gap: 8px; margin-top: 10px; }}
 .row button {{ margin: 0; }}
 .secondary {{ background: #e6e9ed; color: #1f2328; }}
 .warn {{ background: #fff8c5; color: #4d3800; padding: 10px 12px; border-radius: 8px; margin-top: 8px; }}
 input[type=password], .other input {{ width: 100%; box-sizing: border-box; font-size: 16px; padding: 10px;
          border-radius: 8px; border: 1px solid #c9ced4; }}
</style></head><body><main>
<h1>Weather Clock</h1>
{saved}
<div class="lcd"><canvas id="glass" width="{cw}" height="{ch}" role="img" aria-label="{alt}"></canvas></div>
<h2>Your town</h2>
<p class="now">{town}</p>
<form method="get" action="/" class="town">
<input name="find" value="{find}" placeholder="Town or ZIP code" aria-label="Town or ZIP code" maxlength="80">
<button type="submit">Search</button>
</form>
{matches}
<h2>Settings</h2>
<form method="post" action="/">
{fields}
<button type="submit">Save</button>
</form>
{wifi}
{version}
<p class="note">Alerts always win: red for a warning, yellow for a watch, cyan for an advisory,
magenta when the clock cannot check for alerts.</p>
<p class="note">Weather from the <a href="https://www.weather.gov/">National Weather Service</a>
and <a href="https://open-meteo.com/">Open-Meteo.com</a> (CC BY 4.0). Town search by
Open-Meteo, using <a href="https://www.geonames.org/">GeoNames</a>.</p>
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
const pick = document.getElementById('wifi-ssid'), other = document.getElementById('wifi-other');
if (pick && other) {{
  const show = () => {{ other.hidden = pick.value !== ''; }};
  pick.addEventListener('change', show); show();
}}
const wnow = document.getElementById('wifi-now');
if (wnow) setInterval(async () => {{
  try {{ wnow.textContent = (await (await fetch('/wifi', {{cache: 'no-store'}})).json()).text; }} catch (e) {{}}
}}, 3000);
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


def _ago(ts):
    if not ts:
        return 'never'
    m = int((time.time() - ts) // 60)
    if m < 2:
        return 'just now'
    if m < 120:
        return '%d minutes ago' % m
    return '%d hours ago' % (m // 60)


def town_html(current):
    loc = current.get('location')
    src = sources.which(current)
    if src == 'feed':
        host = urllib.parse.urlparse(current.get('feed_url') or '').hostname or 'its own feed'
        where = 'Weather comes from %s.' % html.escape(host)
        if loc:
            where += ' The clock keeps %s time.' % html.escape(loc['label'])
        return where
    if not loc:
        return 'Not set yet. Search for your town, then pick it.'
    names = {'nws': 'the National Weather Service', 'open_meteo': 'Open-Meteo'}
    text = '<strong>%s</strong>. Weather from %s.' % (html.escape(loc['label']), names.get(src, src))
    if src == 'open_meteo':
        text += ('<div class="warn">Open-Meteo has no weather alerts, so the light only '
                 'ever shows the calm color.</div>')
    return text


def matches_html(find, results, error=None):
    if not find:
        return ''
    if error:
        return '<div class="warn">Could not search right now: %s</div>' % html.escape(error)
    if not results:
        return '<div class="warn">No town called &ldquo;%s&rdquo;.</div>' % html.escape(find)
    out = []
    for r in results:
        hidden = ''.join('<input type="hidden" name="%s" value="%s">' % (k, html.escape(str(r[k])))
                         for k in ('name', 'label', 'latitude', 'longitude', 'country_code', 'timezone'))
        out.append('<form method="post" action="/place" class="place"><span>%s</span>%s'
                   '<button type="submit">Use this</button></form>' % (html.escape(r['label']), hidden))
    return ''.join(out)


def version_html(status):
    if status is None:
        return ''
    latest = status.get('latest')
    lines = ['<h2>Version</h2>', '<p class="now">Version %s.' % html.escape(__version__)]
    if latest and newer(latest):
        lines.append(' Version <strong>%s</strong> is out.' % html.escape(latest))
    elif status.get('checked_at'):
        lines.append(' Up to date.')
    lines.append(' Checked %s.</p>' % _ago(status.get('checked_at')))
    if status.get('installing'):
        lines.append('<div class="warn">Updating now. The screen will blink when it restarts.</div>')
    if status.get('error'):
        lines.append('<div class="warn">%s</div>' % html.escape(status['error']))
    lines.append('<form method="post" action="/update" class="row">'
                 '<button class="secondary" name="action" value="check">Check now</button>')
    if latest and newer(latest):
        lines.append('<button name="action" value="install">Update to %s</button>' % html.escape(latest))
    lines.append('</form>')
    return ''.join(lines)


def wifi_words(st):
    """One sentence for where Wi-Fi stands. Never carries a password: the
    status file has none to carry."""
    if st is None:
        return 'Wi-Fi setup is not running yet.'
    if not st.get('adapter'):
        return 'No Wi-Fi adapter is plugged in.'
    name = st.get('saved') or ''
    state = st.get('state')
    if state == 'connected':
        how = wifimod.strength(st.get('signal'))
        return 'Connected to %s%s. Address %s.' % (name, ' (%s signal)' % how if how else '',
                                                  st.get('address') or 'not yet')
    if state == 'connecting':
        return 'Connecting to %s…' % name
    if state == 'wrong_password':
        return '%s turned down the password. Check it and try again.' % name
    if state == 'not_found':
        return 'Can\'t find %s. Check the name, and that the clock is in range.' % name
    return 'Not set up. Pick a network below.'


def wifi_html(st, note=''):
    parts = ['<h2>Wi-Fi</h2>', '<p class="now" id="wifi-now">%s</p>' % html.escape(wifi_words(st))]
    if note:
        parts.append(note)
    if not st or not st.get('adapter'):
        return ''.join(parts)
    opts = []
    for n in st.get('networks') or []:
        label = '%s (%s%s)' % (n['ssid'], wifimod.strength(n.get('signal')), '' if n.get('secure') else ', open')
        sel = ' selected' if n['ssid'] == st.get('saved') else ''
        opts.append('<option value="%s"%s>%s</option>' % (html.escape(n['ssid']), sel, html.escape(label)))
    opts.append('<option value="">Other network (type its name)</option>')
    parts.append('<form method="post" action="/wifi">'
                 '<label for="wifi-ssid">Network</label><select id="wifi-ssid" name="ssid">%s</select>'
                 '<div class="other" id="wifi-other"><label for="wifi-name">Network name</label>'
                 '<input id="wifi-name" name="other" maxlength="32" autocomplete="off" autocapitalize="off" spellcheck="false"></div>'
                 '<label for="wifi-pass">Password</label>'
                 '<input type="password" id="wifi-pass" name="password" maxlength="64" autocomplete="off" placeholder="Leave empty for an open network">'
                 '<button name="action" value="connect">Connect</button></form>' % ''.join(opts))
    row = ['<form method="post" action="/wifi" class="row">',
           '<button class="secondary" name="action" value="scan">Look again</button>']
    if st.get('saved'):
        row.append('<button class="secondary" name="action" value="forget">Forget %s</button>'
                   % html.escape(st['saved']))
    row.append('</form>')
    parts.append(''.join(row))
    parts.append('<p class="note">With both plugged in, the clock uses the cable. Wi-Fi takes over '
                 'when the cable is out. The address can change when it does.</p>')
    return ''.join(parts)


def page(current, state, saved=False, find='', results=None, error=None, status=None,
         wifi=None, wifi_note=''):
    fields = []
    for key in ORDER:
        if key == 'show_lights' and not current.get('lights_url'):
            continue                          # only where install named a Home Lights
        opts = []
        for value, label in CHOICES[key]:
            if value == 'feed' and not current.get('feed_url'):
                continue                      # only offered where install named a feed
            v = '' if value is None else str(value)
            sel = ' selected' if current.get(key) == value else ''
            opts.append('<option value="%s"%s>%s</option>' % (html.escape(v), sel, html.escape(label)))
        fields.append('<label for="%s">%s</label><select id="%s" name="%s">%s</select>'
                      % (key, html.escape(LABELS[key]), key, key, ''.join(opts)))

    look = LOOKS.get(current.get('lcd_look'), LOOKS['positive'])
    return PAGE.format(
        saved='<div class="saved">Saved. The screen has changed.</div>' if saved else '',
        town=town_html(current), find=html.escape(find),
        matches=matches_html(find, results, error), version=version_html(status),
        wifi=wifi_html(wifi.status(), wifi_note) if wifi else '',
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
                 'text': (lcd.as_text(line1, bigdigits.preview_map(style or 'rounded')).strip() + ' / '
                          + lcd.as_text(line2, bigdigits.preview_map(style or 'rounded')).strip())}
        with self._lock:
            self._state = state

    def get(self):
        with self._lock:
            return dict(self._state)


def handler(settings, shown, geocode=sources.geocode, state_dir=None, wifi=None):
    def status():
        if not state_dir:
            return None
        try:
            with open(os.path.join(state_dir, 'update.json')) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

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
                q = urllib.parse.parse_qs(path.query or '')
                saved = q.get('saved') == ['1']
                note = ('<div class="saved">Sent. The line above changes as it connects.</div>'
                        if q.get('wifi') == ['1'] else '')
                find = (q.get('find') or [''])[-1].strip()[:80]
                results, error = None, None
                if find:
                    try:
                        results = geocode(find)
                    except Exception as e:
                        error = str(e) or e.__class__.__name__
                return self._send(200, page(settings.current(), shown.get(), saved,
                                            find, results, error, status(), wifi, note))
            if path.path == '/now':
                return self._send(200, json.dumps(shown.get()), 'application/json')
            if path.path == '/wifi' and wifi:
                return self._send(200, json.dumps({'text': wifi_words(wifi.status())}), 'application/json')
            return self._send(404, 'Not found', 'text/plain; charset=utf-8')

        def do_POST(self):
            where = urllib.parse.urlparse(self.path).path
            if where not in ('/', '/place', '/update') and not (where == '/wifi' and wifi):
                return self._send(404, 'Not found', 'text/plain; charset=utf-8')
            n = int(self.headers.get('content-length') or 0)
            if n > 4096:
                return self._send(413, 'Too large', 'text/plain; charset=utf-8')
            form = urllib.parse.parse_qs(self.rfile.read(n).decode('utf-8', 'replace'),
                                         keep_blank_values=True)
            form = {k: v[-1] for k, v in form.items()}
            if where == '/wifi':
                action = form.get('action')
                ssid = form.get('ssid') or ''
                hidden = not ssid
                problem = wifi.ask(action, ssid or form.get('other') or '', form.get('password') or '', hidden)
                if problem:
                    note = '<div class="warn">%s</div>' % html.escape(problem)
                    return self._send(400, page(settings.current(), shown.get(), status=status(),
                                                wifi=wifi, wifi_note=note))
                return self._send(303, '', extra=[('location', '/?wifi=1' if action == 'connect' else '/')])
            if where == '/place':
                if not settings.update({'location': form}):
                    return self._send(400, 'That place could not be used.', 'text/plain; charset=utf-8')
            elif where == '/update':
                action = form.get('action')
                if action not in ('check', 'install') or not state_dir:
                    return self._send(400, 'Unknown request', 'text/plain; charset=utf-8')
                # The updater (root, started by a systemd path unit) reads
                # only this one word; it never runs anything named here.
                with open(os.path.join(state_dir, 'update-request'), 'w') as f:
                    f.write(action)
                return self._send(303, '', extra=[('location', '/')])
            else:
                settings.update(form)
            return self._send(303, '', extra=[('location', '/?saved=1')])

        def log_message(self, *args):
            pass                          # quiet: a phone polling /now every second

    return H


def serve(settings, shown, port=80, host='0.0.0.0', state_dir=None, geocode=sources.geocode, wifi=None):
    srv = ThreadingHTTPServer((host, port), handler(settings, shown, geocode, state_dir, wifi))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
