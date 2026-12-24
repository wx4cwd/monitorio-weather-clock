"""Updates the clock from its GitHub releases. Runs as root, apart from the
clock, started by systemd: every six hours by a timer, and at once when the
settings page leaves a request in the state folder.

  python3 -m weatherclock.update

What it does, by the `updates` setting:
  off   nothing at all (it does not even check)
  ask   checks, and writes what it found for the settings page to show; it
        installs only when somebody pressed Update on that page
  auto  checks, and installs a newer release by itself

Installing keeps the running copy as /opt/weather-clock.previous, runs the
new release's own deploy/install.sh, and watches the clock for 30 seconds.
A clock that does not stay up is put back the way it was, and the page says
the update failed. Only a release whose own version number matches its tag
is installed, so a mislabeled release is refused rather than installed under
the wrong number.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

try:                                   # the screen's Updating note (stopping.py)
    from .stopping import mark_update
except ImportError:                    # run on its own, outside the package
    def mark_update():
        pass

from . import __version__

REPO = 'wx4cwd/monitorio-weather-clock'
LATEST = 'https://api.github.com/repos/%s/releases/latest' % REPO
STATE = '/var/lib/weather-clock'
OPT = '/opt/weather-clock'
UA = 'monitorio-weather-clock-updater/%s' % __version__


def version(text):
    """'v1.2.3' or '1.2.3' as (1, 2, 3); None for anything else."""
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', (text or '').strip())
    return tuple(int(x) for x in m.groups()) if m else None


def newer(tag, installed=__version__):
    a, b = version(tag), version(installed)
    return a is not None and b is not None and a > b


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={'user-agent': UA,
                                               'accept': 'application/vnd.github+json'})
    return urllib.request.urlopen(req, timeout=timeout)


def latest():
    with _get(LATEST) as r:
        d = json.loads(r.read().decode('utf-8'))
    return d['tag_name'], d['tarball_url'], d.get('html_url')


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_status(state, status):
    tmp = os.path.join(state, 'update.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(status, f, indent=2)
    os.chmod(tmp, 0o644)
    os.replace(tmp, os.path.join(state, 'update.json'))


def unpack(tarball, into):
    """The release folder inside the tarball, checked: one top folder, holding
    an installer and a clock whose version is the tag's."""
    with tarfile.open(tarball) as t:
        for m in t.getmembers():
            # Checked here as well as by the 'data' filter, which Python older
            # than 3.12 does not have: plain files and folders only, all inside.
            parts = m.name.replace('\\', '/').split('/')
            if m.name.startswith('/') or '..' in parts or not (m.isfile() or m.isdir()):
                raise ValueError('the release holds %r, which is not a plain file inside it' % m.name)
        try:
            t.extractall(into, filter='data')
        except TypeError:                        # Python < 3.12: checked above
            t.extractall(into)
    tops = [d for d in os.listdir(into) if os.path.isdir(os.path.join(into, d))]
    if len(tops) != 1:
        raise ValueError('the release is not one folder')
    top = os.path.join(into, tops[0])
    for need in ('deploy/install.sh', 'weatherclock/__init__.py'):
        if not os.path.isfile(os.path.join(top, need)):
            raise ValueError('the release has no %s' % need)
    return top


def release_version(top):
    with open(os.path.join(top, 'weatherclock', '__init__.py')) as f:
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)', f.read())
    return m.group(1) if m else None


def healthy(seconds=30):
    """The clock came up and stayed up: active, and never restarted by systemd."""
    time.sleep(seconds)
    out = subprocess.run(['systemctl', 'show', 'weather-clock', '-p', 'ActiveState',
                          '-p', 'NRestarts'], capture_output=True, text=True).stdout
    vals = dict(line.split('=', 1) for line in out.split() if '=' in line)
    return vals.get('ActiveState') == 'active' and vals.get('NRestarts', '0') == '0'


def install(tag, url, log):
    with tempfile.TemporaryDirectory() as tmp:
        tarball = os.path.join(tmp, 'release.tar.gz')
        with _get(url, timeout=120) as r, open(tarball, 'wb') as f:
            shutil.copyfileobj(r, f)
        top = unpack(tarball, os.path.join(tmp, 'x'))
        got = release_version(top)
        if version(got) != version(tag):
            raise ValueError('release %s says it is version %s' % (tag, got))
        prev = OPT + '.previous'
        shutil.rmtree(prev, ignore_errors=True)
        shutil.copytree(OPT, prev, symlinks=True)
        log('installing %s' % tag)
        mark_update()                              # the screen says Updating, not a frozen reading
        subprocess.run(['sh', 'deploy/install.sh'], cwd=top, check=True, timeout=900,
                       stdout=sys.stdout, stderr=sys.stderr)
    os.sync()       # install.sh syncs too; this covers one from an older release
    if healthy():
        return True
    log('the clock did not stay up on %s; putting the old one back' % tag)
    shutil.rmtree(OPT, ignore_errors=True)
    shutil.copytree(prev, OPT, symlinks=True)
    os.sync()
    mark_update()
    subprocess.run(['systemctl', 'restart', 'weather-clock'])
    return False


def main(state=STATE):
    def log(msg):
        print(msg, flush=True)

    request_path = os.path.join(state, 'update-request')
    request = ''
    if os.path.exists(request_path):
        with open(request_path) as f:
            request = f.read(16).strip()
        os.remove(request_path)                 # first, so a crash cannot loop

    mode = read_json(os.path.join(state, 'settings.json'), {}).get('updates', 'ask')
    if mode == 'off' and not request:
        return 0

    status = read_json(os.path.join(state, 'update.json'), {})
    status.update({'installed': __version__, 'checked_at': int(time.time()), 'error': None})
    try:
        tag, url, page = latest()
    except Exception as e:
        status['error'] = 'Could not reach GitHub: %s' % (e or e.__class__.__name__)
        log(status['error'])
        write_status(state, status)
        return 1
    status.update({'latest': tag.lstrip('v'), 'notes': page})
    want = newer(tag) and (mode == 'auto' or request == 'install')
    if not newer(tag):
        log('version %s is the newest' % __version__)
    elif not want:
        log('version %s is out; waiting for Update on the settings page' % tag.lstrip('v'))
    if want:
        status['installing'] = True
        write_status(state, status)
        try:
            ok = install(tag, url, log)
        except Exception as e:
            ok = False
            status['error'] = 'The update failed: %s' % e
        status['installing'] = False
        log('installed %s' % tag if ok else (status['error'] or 'install failed'))
        if ok:
            status.update({'installed': tag.lstrip('v'), 'last_update': int(time.time())})
        elif not status['error']:
            status['error'] = 'Version %s did not start, so the old one was put back.' % tag.lstrip('v')
    write_status(state, status)
    return 0


if __name__ == '__main__':
    sys.exit(main())
