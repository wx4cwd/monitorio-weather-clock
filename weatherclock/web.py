"""The box's own settings page: what the screen shows right now, and the
settings in five tabs (Screen, Look, Weather, Network, System). A pick takes
effect the moment it is chosen; without JavaScript each tab has a Save button.

It is on the home network only, with no password, so it offers only picks
from settings.CHOICES, a town found by the search (checked by
settings.clean_place), the updater's two words, and a restart of the clock
program itself. It reads nothing else from a request.

Wi-Fi is the one place a typed value goes further: a network name and its
password, checked by wifi.clean_request here and again by the root side,
handed over in RAM (wifi.Client), and never shown back. The page shows only
the network name and the state.

The page is one document: every tab is drawn, and the script shows one at a
time by the address's #tab, so Back works and a link can open a tab. With no
script, all five are shown one under another.
"""

import html
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, bigdigits, lcd, rtc, sources, wifi as wifimod
from .update import newer
from .font_a00 import FONT
from .settings import CHOICES, LABELS

TABS = [
    ('screen', 'Screen', 'What the screen shows, and for how long.'),
    ('look', 'Look', 'The backlight and the characters.'),
    ('weather', 'Weather', 'Your town, and the weather screens.'),
    ('network', 'Network', 'How the clock reaches your network.'),
    ('system', 'System', 'This clock, its version and updates.'),
]

# Which settings go where: (tab, card heading, keys)
CARDS = [
    ('screen', 'What it shows', ['layout', 'time_format', 'date_format']),
    ('screen', 'Timing', ['time_seconds', 'weather_seconds']),
    ('look', 'Backlight', ['calm_color', 'night_off', 'night_on']),
    ('look', 'Characters', ['show_icons', 'digit_style']),
    ('weather', 'Screens', ['show_forecast', 'show_sun', 'show_lights', 'weather_source']),
]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weather Clock</title>
<style>
 * { box-sizing: border-box; }
 body { font: 16px -apple-system, system-ui, sans-serif; margin: 0; background: #f4f5f7; color: #1f2328; }
 a { color: #1f6feb; }
 .side { position: sticky; top: 0; z-index: 5; background: #f4f5f7; padding: 14px 16px 0;
         box-shadow: 0 1px 0 #dde1e6; }
 .head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
 .head h1 { font-size: 20px; margin: 0; }
 .head span { font-size: 13px; color: #57606a; overflow-wrap: anywhere; text-align: right; }
 .lcd { background: #1f2328; border-radius: 12px; padding: 10px; }
 canvas { display: block; width: 100%; height: auto; border-radius: 6px; }
 nav { display: flex; gap: 2px; margin-top: 12px; overflow-x: auto; }
 nav a { flex: 1; text-align: center; padding: 10px 4px 11px; font-size: 15px; font-weight: 600; color: #57606a;
         text-decoration: none; border-bottom: 3px solid transparent; white-space: nowrap; }
 nav a b { font-weight: 600; }
 nav a small { display: none; }
 nav a.on { color: #1f6feb; border-color: #1f6feb; }
 .content { max-width: 560px; margin: 0 auto; padding: 8px 16px 40px; }
 .tab > h2.title { display: none; }
 .lead { display: none; }
 h3 { font-size: 13px; font-weight: 600; color: #57606a; text-transform: uppercase; letter-spacing: .04em;
      margin: 22px 0 8px; }
 .card { background: #fff; border: 1px solid #d8dde2; border-radius: 12px; overflow: hidden; }
 .field { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 14px;
          border-top: 1px solid #eceff2; }
 .field:first-child, .kv:first-child, .net:first-child { border-top: 0; }
 .field label { flex: 1; font-weight: 500; }
 .field .pick { display: flex; align-items: center; gap: 6px; flex: none; max-width: 62%; }
 .field select { font-size: 15px; padding: 7px 8px; border-radius: 8px; border: 1px solid #c9ced4;
                 background: #fff; max-width: 100%; }
 .ok { font-size: 13px; color: #116329; font-weight: 600; white-space: nowrap; }
 .ok[hidden] { display: none; }
 .note { color: #57606a; font-size: 14px; margin: 10px 2px; }
 .banner { background: #dafbe1; color: #116329; padding: 10px 12px; border-radius: 8px; margin-top: 14px; }
 .warn { background: #fff8c5; color: #4d3800; padding: 10px 12px; border-radius: 8px; margin-top: 8px; font-size: 14px; }
 button { font: inherit; font-size: 16px; font-weight: 600; padding: 10px 16px; border: 0; border-radius: 8px;
          background: #1f6feb; color: #fff; cursor: pointer; }
 button.sec { background: #e6e9ed; color: #1f2328; }
 .row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
 .save { margin-top: 12px; }
 .js .save { display: none; }
 .status { display: flex; gap: 12px; align-items: center; padding: 14px; }
 .status b { display: block; }
 .status small { display: block; color: #57606a; }
 .dot { width: 10px; height: 10px; border-radius: 50%; background: #8c959f; flex: none; }
 .dot.connected { background: #2da44e; }
 .dot.connecting { background: #d4a72c; }
 .dot.wrong_password, .dot.not_found { background: #cf222e; }
 .net { border-top: 1px solid #eceff2; }
 .net summary, .net .line { display: flex; align-items: center; gap: 10px; padding: 13px 14px; cursor: pointer; list-style: none; }
 .net .line { cursor: default; }
 .net summary::-webkit-details-marker { display: none; }
 .net .name { flex: 1; overflow-wrap: anywhere; }
 .net .tick { color: #1f6feb; font-weight: 700; width: 16px; flex: none; }
 .net[open] summary .name { font-weight: 700; }
 .net form { padding: 0 14px 14px 40px; }
 .net input { display: block; width: 100%; font-size: 16px; padding: 10px; border-radius: 8px;
              border: 1px solid #c9ced4; margin-bottom: 10px; }
 .other summary .name { color: #1f6feb; }
 .bars { display: inline-flex; gap: 2px; align-items: flex-end; height: 14px; flex: none; }
 .bars i { display: block; width: 3px; background: #c9ced4; border-radius: 1px; }
 .bars i.f { background: #1f2328; }
 .lock { font-size: 12px; flex: none; width: 14px; text-align: center; }
 .kv { display: flex; justify-content: space-between; gap: 12px; padding: 12px 14px; border-top: 1px solid #eceff2; }
 .kv span:first-child { white-space: nowrap; }
 .kv span:last-child { color: #57606a; text-align: right; overflow-wrap: anywhere; }
 .town { display: flex; gap: 8px; padding: 0 14px 14px; }
 .town input { flex: 1; min-width: 0; font-size: 16px; padding: 9px; border-radius: 8px; border: 1px solid #c9ced4; }
 .place { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 10px 14px;
          border-top: 1px solid #eceff2; }
 .place button { padding: 8px 14px; font-size: 15px; }
 .js .tab { display: none; }
 .js .tab.on { display: block; }
 @media (min-width: 900px) {
   body { background: #eef0f3; }
   .shell { display: grid; grid-template-columns: 380px 1fr; gap: 32px; max-width: 1120px; margin: 0 auto;
            padding: 32px; }
   .side { top: 32px; align-self: start; padding: 0; box-shadow: none; background: none; }
   nav { flex-direction: column; gap: 4px; margin-top: 18px; overflow: visible; }
   nav a { text-align: left; border: 0; border-radius: 10px; padding: 10px 14px; }
   nav a small { display: block; font-weight: 400; font-size: 13px; color: #8a929b; margin-top: 2px;
                 overflow: hidden; text-overflow: ellipsis; }
   nav a.on { background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.06), 0 0 0 1px #d8dde2; }
   .content { max-width: 620px; margin: 0; padding: 0; }
   .tab > h2.title { display: block; font-size: 24px; margin: 2px 0 4px; }
   .lead { display: block; color: #57606a; margin: 0 0 6px; }
 }
</style></head><body>
<script>document.body.className = 'js';</script>
<div class="shell">
<aside class="side">
<div class="head"><h1>Weather Clock</h1><span>%%NAME%%</span></div>
<div class="lcd"><canvas id="glass" width="%%CW%%" height="%%CH%%" role="img" aria-label="%%ALT%%"></canvas></div>
<nav id="tabs">%%NAV%%</nav>
</aside>
<div class="content" data-start="%%START%%">
%%BANNER%%
%%TABS%%
</div>
</div>
<script>
// Draws the screen dot for dot: the same character codes the box sends it,
// the chip's own font for codes 32-255, the box's custom shapes for 0-7.
const FONT = %%FONT%%;
const LOOK = %%LOOK%%;
let state = %%STATE%%;
const DOT = 4, PITCH = 5, PAD = 10, CW = 5 * PITCH, CH = 8 * PITCH, GAP = PITCH;
function draw() {
  const cv = document.getElementById('glass'), g = cv.getContext('2d');
  const c = LOOK[state.color] || LOOK.white;
  g.fillStyle = c.bg; g.fillRect(0, 0, cv.width, cv.height);
  state.codes.forEach((row, r) => row.forEach((code, col) => {
    const rows = code < 8 ? state.glyphs[code] || [0,0,0,0,0,0,0,0] : FONT[code] || [0,0,0,0,0,0,0,0];
    const x0 = PAD + col * (CW + GAP), y0 = PAD + r * (CH + GAP);
    for (let y = 0; y < 8; y++) for (let x = 0; x < 5; x++) {
      g.fillStyle = (rows[y] >> (4 - x)) & 1 ? c.on : c.off;
      g.fillRect(x0 + x * PITCH, y0 + y * PITCH, DOT, DOT);
    }
  }));
  cv.setAttribute('aria-label', state.text);
}
async function tick() {
  try {
    const r = await fetch('/now', {cache: 'no-store'});
    state = await r.json();
    draw();
  } catch (e) {}
}
draw();
setInterval(tick, 500);

// Tabs: one shown at a time, chosen by the address's #name.
const names = [...document.querySelectorAll('.tab')].map(t => t.id.slice(4));
function show() {
  const want = location.hash.slice(1);
  const tab = names.includes(want) ? want : (document.querySelector('.content').dataset.start || 'screen');
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + tab));
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === tab));
}
window.addEventListener('hashchange', show);
show();

// A pick takes effect at once: each menu is sent on its own when it changes.
document.querySelectorAll('form.auto select').forEach(sel => sel.addEventListener('change', async () => {
  const ok = sel.parentElement.querySelector('.ok');
  try {
    const r = await fetch('/', {method: 'POST', headers: {'x-auto': '1'},
                                body: new URLSearchParams([[sel.name, sel.value]])});
    if (!r.ok) throw new Error();
    ok.textContent = '\\u2713 Saved';
  } catch (e) {
    ok.textContent = 'Not saved';
  }
  ok.hidden = false;
  clearTimeout(ok.t);
  ok.t = setTimeout(() => { ok.hidden = true; }, 2500);
}));

// One network open at a time; its password box gets the cursor.
document.querySelectorAll('details.net').forEach(d => d.addEventListener('toggle', () => {
  if (!d.open) return;
  document.querySelectorAll('details.net').forEach(o => { if (o !== d) o.open = false; });
  const box = d.querySelector('input:not([type=hidden])');
  if (box) box.focus();
}));

const wnow = document.getElementById('wifi-now');
if (wnow) setInterval(async () => {
  try {
    const w = await (await fetch('/wifi', {cache: 'no-store'})).json();
    wnow.textContent = w.text;
    document.getElementById('wifi-dot').className = 'dot ' + w.state;
  } catch (e) {}
}, 3000);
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

e = html.escape


def _ago(ts):
    if not ts:
        return 'never'
    m = int((time.time() - ts) // 60)
    if m < 2:
        return 'just now'
    if m < 120:
        return '%d minutes ago' % m
    return '%d hours ago' % (m // 60)


def _span(secs):
    if secs < 3600:
        return '%d minutes' % max(1, secs // 60)
    if secs < 2 * 86400:
        h = secs // 3600
        return '1 hour' if h == 1 else '%d hours' % h
    return '%d days' % (secs // 86400)


# --- what the box itself can say (read-only, as the weatherclock user) ------

def _wired(net='/sys/class/net'):
    try:
        names = sorted(os.listdir(net))
    except OSError:
        return None
    for n in names:
        if n.startswith('e') and not os.path.exists(os.path.join(net, n, 'wireless')):
            try:
                with open(os.path.join(net, n, 'carrier')) as f:
                    plugged = f.read().strip() == '1'
            except OSError:
                plugged = False                 # an interface that is down has no carrier to read
            addr = None
            if plugged:
                r = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'dev', n], capture_output=True, text=True)
                parts = r.stdout.split()
                if 'inet' in parts:
                    addr = parts[parts.index('inet') + 1].split('/')[0]
            return {'plugged': plugged, 'address': addr}
    return None


def system_facts():
    facts = {'name': socket.gethostname() + '.local'}
    try:
        with open('/proc/uptime') as f:
            facts['uptime'] = int(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    chip = rtc.find_rtc()
    if not chip:
        facts['battery_clock'] = 'Not fitted'
    else:
        secs = rtc.read_seconds(chip)
        if secs is None:
            facts['battery_clock'] = 'Found · not set yet'
        elif abs(secs - time.time()) <= 5:
            facts['battery_clock'] = 'Found · on time'
        else:
            facts['battery_clock'] = 'Found · %d seconds off' % abs(secs - time.time())
    try:
        facts['wired'] = _wired()
    except OSError:
        facts['wired'] = None
    return facts


# --- the pieces of the page -------------------------------------------------

def field(key, current):
    opts = []
    for value, label in CHOICES[key]:
        if value == 'feed' and not current.get('feed_url'):
            continue                          # only offered where install named a feed
        v = '' if value is None else str(value)
        sel = ' selected' if current.get(key) == value else ''
        opts.append('<option value="%s"%s>%s</option>' % (e(v), sel, e(label)))
    return ('<div class="field"><label for="%s">%s</label><span class="pick">'
            '<select id="%s" name="%s">%s</select><span class="ok" hidden></span></span></div>'
            % (key, e(LABELS[key]), key, key, ''.join(opts)))


def cards(tab, current, title=True):
    out = []
    for t, heading, keys in CARDS:
        if t != tab:
            continue
        keys = [k for k in keys if not (k == 'show_lights' and not current.get('lights_url'))]
        if heading and title:
            out.append('<h3>%s</h3>' % e(heading))
        out.append('<div class="card">%s</div>' % ''.join(field(k, current) for k in keys))
    return ('<form method="post" action="/" class="auto">%s'
            '<button class="save" type="submit">Save</button></form>' % ''.join(out))


def town_html(current):
    loc = current.get('location')
    src = sources.which(current)
    if src == 'feed':
        host = urllib.parse.urlparse(current.get('feed_url') or '').hostname or 'its own feed'
        where = 'Weather comes from %s.' % e(host)
        if loc:
            where += ' The clock keeps %s time.' % e(loc['label'])
        return where
    if not loc:
        return 'Not set yet. Search for your town, then pick it.'
    names = {'nws': 'the National Weather Service', 'open_meteo': 'Open-Meteo'}
    text = '<b>%s</b><small>Weather from %s</small>' % (e(loc['label']), names.get(src, src))
    if src == 'open_meteo':
        text += ('<div class="warn">Open-Meteo has no weather alerts, so the light only '
                 'ever shows the calm color.</div>')
    return text


def matches_html(find, results, error=None):
    if not find:
        return ''
    if error:
        return '<div class="place"><span class="warn">Could not search right now: %s</span></div>' % e(error)
    if not results:
        return '<div class="place">No town called &ldquo;%s&rdquo;.</div>' % e(find)
    out = []
    for r in results:
        hidden = ''.join('<input type="hidden" name="%s" value="%s">' % (k, e(str(r[k])))
                         for k in ('name', 'label', 'latitude', 'longitude', 'country_code', 'timezone'))
        out.append('<form method="post" action="/place" class="place"><span>%s</span>%s'
                   '<button type="submit">Use this</button></form>' % (e(r['label']), hidden))
    return ''.join(out)


def weather_tab(current, find, results, error):
    return ('<h3>Your town</h3><div class="card"><div class="status"><div>%s</div></div>'
            '<form method="get" action="/" class="town">'
            '<input name="find" value="%s" placeholder="Change town or ZIP code" '
            'aria-label="Town or ZIP code" maxlength="80">'
            '<button class="sec" type="submit">Search</button></form>%s</div>'
            '%s'
            '<p class="note">Weather from the <a href="https://www.weather.gov/">National Weather Service</a> '
            'and <a href="https://open-meteo.com/">Open-Meteo.com</a> (CC BY 4.0). Town search by '
            'Open-Meteo, using <a href="https://www.geonames.org/">GeoNames</a>.</p>'
            % (town_html(current), e(find), matches_html(find, results, error), cards('weather', current)))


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


def bars(signal):
    n = 0 if signal is None else 4 if signal >= -55 else 3 if signal >= -67 else 2 if signal >= -75 else 1
    return ('<span class="bars" aria-hidden="true">%s</span>'
            % ''.join('<i class="%s" style="height:%dpx"></i>' % ('f' if k < n else '', 4 + 3 * k)
                      for k in range(4)))


def network_tab(st, wired, note=''):
    state = st.get('state', 'none') if st and st.get('adapter') else 'none'
    parts = ['<h3>Wi-Fi</h3><div class="card"><div class="status"><span class="dot %s" id="wifi-dot"></span>'
             '<div><b id="wifi-now">%s</b></div></div></div>' % (e(state), e(wifi_words(st)))]
    if note:
        parts.append(note)
    if st and st.get('adapter'):
        rows = []
        nets = sorted(st.get('networks') or [], key=lambda n: n['ssid'] != st.get('saved'))  # yours first
        for n in nets:
            here = n['ssid'] == st.get('saved')
            secure = n.get('secure')
            summary = ('<summary><span class="tick">%s</span><span class="name">%s</span>'
                       '<span class="lock">%s</span>%s</summary>'
                       % ('✓' if here else '', e(n['ssid']), '🔒' if secure else '', bars(n.get('signal'))))
            hidden = '<input type="hidden" name="ssid" value="%s">' % e(n['ssid'])
            if here:
                rows.append('<div class="net"><div class="line">%s</div></div>'
                            % summary[len('<summary>'):-len('</summary>')])
                continue
            if secure:
                body = ('<form method="post" action="/wifi">%s'
                        '<input type="password" name="password" maxlength="64" autocomplete="off" '
                        'placeholder="Password for %s" aria-label="Password for %s">'
                        '<button name="action" value="connect">Connect</button></form>'
                        % (hidden, e(n['ssid']), e(n['ssid'])))
            else:
                body = ('<form method="post" action="/wifi">%s<input type="hidden" name="password" value="">'
                        '<button name="action" value="connect">Join this open network</button></form>' % hidden)
            rows.append('<details class="net">%s%s</details>' % (summary, body))
        rows.append('<details class="net other"><summary><span class="tick"></span>'
                    '<span class="name">Other network…</span></summary>'
                    '<form method="post" action="/wifi"><input type="hidden" name="ssid" value="">'
                    '<input name="other" maxlength="32" autocomplete="off" autocapitalize="off" '
                    'spellcheck="false" placeholder="Network name" aria-label="Network name">'
                    '<input type="password" name="password" maxlength="64" autocomplete="off" '
                    'placeholder="Password (empty for an open network)" aria-label="Password">'
                    '<button name="action" value="connect">Connect</button></form></details>')
        parts.append('<h3>Networks</h3><div class="card">%s</div>' % ''.join(rows))
        forget = ('<button class="sec" name="action" value="forget">Forget %s</button>' % e(st['saved'])
                  if st.get('saved') else '')
        parts.append('<form method="post" action="/wifi" class="row">'
                     '<button class="sec" name="action" value="scan">Look again</button>%s</form>' % forget)
    if wired is not None:
        if wired.get('plugged'):
            how = 'Plugged in' + (' · %s' % wired['address'] if wired.get('address') else '')
        else:
            how = 'Unplugged'
        parts.append('<h3>Wired</h3><div class="card"><div class="kv"><span>Cable</span><span>%s</span></div></div>'
                     % e(how))
    parts.append('<p class="note">With both plugged in, the clock uses the cable. Wi-Fi takes over '
                 'when the cable is out.</p>')
    return ''.join(parts)


def system_tab(current, status, facts, can_restart):
    rows = [('Name', facts.get('name'))]
    if facts.get('battery_clock'):
        rows.append(('Battery clock', facts['battery_clock']))
    if facts.get('uptime') is not None:
        rows.append(('Running for', _span(facts['uptime'])))
    parts = ['<h3>This clock</h3><div class="card">%s</div>'
             % ''.join('<div class="kv"><span>%s</span><span>%s</span></div>' % (e(k), e(v or ''))
                       for k, v in rows)]
    latest = (status or {}).get('latest')
    line = ''
    if status is not None:
        if latest and newer(latest):
            line = 'Version %s is out' % latest
        elif status.get('checked_at'):
            line = 'Up to date'
        if status.get('checked_at'):
            line += (' · ' if line else '') + 'checked %s' % _ago(status.get('checked_at'))
    parts.append('<h3>Version</h3><form method="post" action="/" class="auto"><div class="card">'
                 '<div class="kv"><span>Version %s</span><span>%s</span></div>%s</div>'
                 '<button class="save" type="submit">Save</button></form>'
                 % (e(__version__), e(line), field('updates', current)))
    if status and status.get('installing'):
        parts.append('<div class="warn">Updating now. The screen will blink when it restarts.</div>')
    if status and status.get('error'):
        parts.append('<div class="warn">%s</div>' % e(status['error']))
    buttons = []
    if status is not None:
        buttons.append('<form method="post" action="/update"><button class="sec" name="action" value="check">'
                       'Check now</button></form>')
        if latest and newer(latest):
            buttons.append('<form method="post" action="/update"><button name="action" value="install">'
                           'Update to %s</button></form>' % e(latest))
    if can_restart:
        buttons.append('<form method="post" action="/restart"><button class="sec">Restart clock</button></form>')
    if buttons:
        parts.append('<div class="row">%s</div>' % ''.join(buttons))
    return ''.join(parts)


def nav_html(current, st, facts):
    loc = current.get('location')
    if st and st.get('state') == 'connected':
        net = 'Wi-Fi · %s' % st.get('saved')
    elif (facts.get('wired') or {}).get('plugged'):
        net = 'Cable'
    else:
        net = 'Wi-Fi and cable'
    hints = {'screen': 'Layout, time, date', 'look': 'Colors, night, digits',
             'weather': loc['label'] if loc else 'Pick your town',
             'network': net, 'system': 'Version %s' % __version__}
    return ''.join('<a href="#%s" data-tab="%s"><b>%s</b><small>%s</small></a>'
                   % (k, k, e(name), e(hints[k])) for k, name, _ in TABS)


def page(current, state, saved=False, find='', results=None, error=None, status=None,
         wifi=None, wifi_note='', facts=None, can_restart=False, start=''):
    facts = facts if facts is not None else {}
    st = wifi.status() if wifi else None
    bodies = {
        'screen': cards('screen', current) + '<p class="note">Changes show on the screen right away.</p>',
        'look': cards('look', current) + ('<p class="note">Alerts always win: red for a warning, yellow for a '
                                          'watch, cyan for an advisory, magenta when the clock cannot check '
                                          'for alerts.</p>'),
        'weather': weather_tab(current, find, results, error),
        'network': network_tab(st, facts.get('wired'), wifi_note) if wifi else
                   '<p class="note">Network settings are not available here.</p>',
        'system': system_tab(current, status, facts, can_restart),
    }
    tabs = ''.join('<section class="tab" id="tab-%s"><h2 class="title">%s</h2><p class="lead">%s</p>%s</section>'
                   % (k, e(name), e(lead), bodies[k]) for k, name, lead in TABS)
    look = LOOKS.get(current.get('lcd_look'), LOOKS['positive'])
    fill = {
        'NAME': e(facts.get('name') or ''),
        'CW': str(CANVAS[0]), 'CH': str(CANVAS[1]),
        'ALT': e(state['text']),
        'NAV': nav_html(current, st, facts),
        'START': e(start or ('weather' if find else '')),
        'BANNER': '<div class="banner">Saved. The screen has changed.</div>' if saved else '',
        'TABS': tabs,
        'FONT': _js(FONT), 'LOOK': _js(look), 'STATE': _js(state),
    }
    # One pass over the template alone: a town or a network name that spells
    # %%STATE%% is never read as a slot.
    return re.sub(r'%%([A-Z]+)%%', lambda m: fill[m.group(1)], PAGE)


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


def handler(settings, shown, geocode=sources.geocode, state_dir=None, wifi=None,
            facts=None, restart=None):
    facts = facts or system_facts

    def status():
        if not state_dir:
            return None
        try:
            with open(os.path.join(state_dir, 'update.json')) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def render(**kw):
        try:
            box = facts()
        except Exception:
            box = {}
        return page(settings.current(), shown.get(), status=status(), wifi=wifi, facts=box,
                    can_restart=restart is not None, **kw)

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

        def _go(self, where):
            return self._send(303, '', extra=[('location', where)])

        def do_GET(self):
            path = urllib.parse.urlparse(self.path)
            if path.path == '/':
                q = urllib.parse.parse_qs(path.query or '')
                note = ('<div class="banner">Sent. The line above changes as it connects.</div>'
                        if q.get('wifi') == ['1'] else '')
                find = (q.get('find') or [''])[-1].strip()[:80]
                results, error = None, None
                if find:
                    try:
                        results = geocode(find)
                    except Exception as ex:
                        error = str(ex) or ex.__class__.__name__
                return self._send(200, render(saved=q.get('saved') == ['1'], find=find, results=results,
                                              error=error, wifi_note=note, start='network' if note else ''))
            if path.path == '/now':
                return self._send(200, json.dumps(shown.get()), 'application/json')
            if path.path == '/wifi' and wifi:
                st = wifi.status()
                return self._send(200, json.dumps({'text': wifi_words(st),
                                                   'state': (st or {}).get('state', 'none')}),
                                  'application/json')
            return self._send(404, 'Not found', 'text/plain; charset=utf-8')

        def do_POST(self):
            where = urllib.parse.urlparse(self.path).path
            known = {'/', '/place', '/update'} | ({'/wifi'} if wifi else set()) | \
                    ({'/restart'} if restart else set())
            if where not in known:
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
                problem = wifi.ask(action, ssid or form.get('other') or '', form.get('password') or '',
                                   not ssid)
                if problem:
                    note = '<div class="warn">%s</div>' % e(problem)
                    return self._send(400, render(wifi_note=note, start='network'))
                return self._go('/?wifi=1#network' if action == 'connect' else '/#network')
            if where == '/place':
                if not settings.update({'location': form}):
                    return self._send(400, 'That place could not be used.', 'text/plain; charset=utf-8')
                return self._go('/?saved=1#weather')
            if where == '/update':
                action = form.get('action')
                if action not in ('check', 'install') or not state_dir:
                    return self._send(400, 'Unknown request', 'text/plain; charset=utf-8')
                # The updater (root, started by a systemd path unit) reads
                # only this one word; it never runs anything named here.
                with open(os.path.join(state_dir, 'update-request'), 'w') as f:
                    f.write(action)
                return self._go('/#system')
            if where == '/restart':
                self._go('/#system')
                restart()
                return None
            kept = settings.update(form)
            if self.headers.get('x-auto') == '1':           # one menu, sent by the page's script
                return self._send(200 if kept else 400, json.dumps({'kept': sorted(kept)}), 'application/json')
            return self._go('/?saved=1')

        def log_message(self, *args):
            pass                          # quiet: a phone polling /now every second

    return H


def restart_soon(delay=1.0):
    """Stop the clock program a moment after answering; systemd starts it
    again (Restart=always), so the page comes back by itself."""
    threading.Timer(delay, os._exit, (0,)).start()


def serve(settings, shown, port=80, host='0.0.0.0', state_dir=None, geocode=sources.geocode, wifi=None,
          facts=None, restart=None):
    srv = ThreadingHTTPServer((host, port), handler(settings, shown, geocode, state_dir, wifi, facts, restart))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
