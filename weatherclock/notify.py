"""Phone notifications, through ntfy (ntfy.sh, or a server of your own):
the free ntfy app on a phone subscribes to a topic, and the clock posts to
that topic. Nothing to sign up for; the topic's name is the only key, so it
should be a long one nobody would guess.

What can be sent, each turned on separately on the Network tab:
  a new weather alert (warnings, watches or every alert, like the sound)
  the clock starting after losing power, or after its program stopped
  the Wi-Fi adapter being reset (wifi.py's watchdog)

Sending happens on its own thread, so a slow or missing internet never holds
up the screen, and a notification that cannot be sent is dropped after a
few tries rather than piling up.
"""

import queue
import re
import threading
import time
import urllib.request

DEFAULT_SERVER = 'https://ntfy.sh'
TOPIC = re.compile(r'[A-Za-z0-9_-]{6,64}')
SERVER = re.compile(r'https?://[A-Za-z0-9.-]{1,253}(:\d{1,5})?')
LOUD = {'warning': ('warning', 'emergency'),
        'watch': ('watch', 'warning', 'emergency'),
        'advisory': ('advisory', 'watch', 'warning', 'emergency')}
PRIORITY = {'emergency': 'max', 'warning': 'high', 'watch': 'default', 'advisory': 'low'}
TRIES = 3


def target(cfg):
    """The URL to post to, or None when notifications are not set up."""
    topic = cfg.get('ntfy_topic') or ''
    if not TOPIC.fullmatch(topic):
        return None
    server = (cfg.get('ntfy_server') or DEFAULT_SERVER).rstrip('/')
    if not SERVER.fullmatch(server):
        server = DEFAULT_SERVER
    return '%s/%s' % (server, topic)


def _header(text):
    """A header value: one line of plain ASCII (ntfy reads UTF-8 titles only
    when encoded, so anything else becomes '?')."""
    return ''.join(c if 32 <= ord(c) < 127 else '?' for c in ' '.join(str(text).split()))[:200]


def post(url, title, body, priority='default', tags='', opener=urllib.request.urlopen):
    req = urllib.request.Request(url, data=body.encode('utf-8'), method='POST')
    req.add_header('Title', _header(title))
    req.add_header('Priority', priority)
    if tags:
        req.add_header('Tags', _header(tags))
    with opener(req, timeout=10) as r:
        return r.status


class Notifier:
    def __init__(self, settings, opener=urllib.request.urlopen, sleep=time.sleep):
        self.settings, self.opener, self.sleep = settings, opener, sleep
        self.q = queue.Queue(maxsize=20)
        self._seen = None
        self.last = None                    # (when, words) for the page
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def send(self, title, body, priority='default', tags='', force=False):
        """Queue one; answers why it was not, or None."""
        if not target(self.settings.current()):
            return 'Set a topic first'
        try:
            self.q.put_nowait((title, body, priority, tags))
        except queue.Full:
            return 'Too many waiting'
        if self._thread is None:            # no thread (tests): send now
            self._deliver(*self.q.get_nowait())
        return None

    def _run(self):
        while True:
            item = self.q.get()
            self._deliver(*item)

    def _deliver(self, title, body, priority, tags):
        url = target(self.settings.current())
        if not url:
            return
        for n in range(TRIES):
            try:
                post(url, title, body, priority, tags, self.opener)
                self.last = (time.time(), 'Sent: %s' % title)
                return
            except Exception as e:           # no internet, a refusal: try again a little later
                self.last = (time.time(), "Couldn't send %s: %s" % (title, e))
                if n + 1 < TRIES:
                    self.sleep(30 * (n + 1))

    # --- what is worth telling --------------------------------------------

    def check_alerts(self, w, cfg, now=None):
        """A new weather alert loud enough for the Notify For setting. Like
        the sound, the alerts in force when the clock starts are not news."""
        alerts = {(a.get('event'), a.get('tier'), a.get('ends')): a
                  for a in (w or {}).get('alerts') or [] if a.get('event')}
        if self._seen is None:
            self._seen = set(alerts)
            return []
        new = [alerts[k] for k in alerts if k not in self._seen]
        self._seen = set(alerts)
        which = cfg.get('ntfy_alerts') or 'off'
        sent = []
        for a in new:
            if a.get('tier') not in LOUD.get(which, ()):
                continue
            body = a['event']
            if now is not None:
                from . import screens
                body += screens.until_text(a.get('ends'), now, cfg.get('time_format') or '12h')
            self.send(a['event'], body, PRIORITY.get(a.get('tier'), 'default'), 'warning')
            sent.append(a['event'])
        return sent

    def restarted(self, ended, cfg, when_text):
        """The clock started after its last run ended without being stopped."""
        if not cfg.get('ntfy_restarts') or ended.get('how') not in ('power', 'crashed'):
            return False
        if ended['how'] == 'power':
            body = 'The weather clock lost power or restarted by itself%s.' % (
                ', last heard at %s' % when_text if when_text else '')
        else:
            body = 'The weather clock program stopped by itself and started again%s.' % (
                ', last heard at %s' % when_text if when_text else '')
        self.send('Weather Clock Restarted', body, 'default', 'electric_plug')
        return True

    def wifi_reset(self, cfg, resets):
        if not cfg.get('ntfy_wifi'):
            return False
        self.send('Weather Clock Wi-Fi Reset',
                  'Wi-Fi was down, so the clock reset its Wi-Fi adapter (%d time%s so far).'
                  % (resets, '' if resets == 1 else 's'), 'low', 'signal_strength')
        return True
