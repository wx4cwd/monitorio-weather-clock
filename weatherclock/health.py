"""How the clock is keeping: when it last started, whether the time before
that ended cleanly, and the box's temperature, memory card and memory, for
the System tab's Health card.

The clock leaves a trail in the state folder (health.json): a heartbeat
every five minutes, and a clean mark when it stops on purpose (a restart, an
update, a shutdown: everything systemd stops with SIGTERM). At the next start
the trail says how the last run ended:

  clean        it was stopped, and says why
  crashed      no clean mark, and the box itself did not restart: the clock
               program stopped by itself and systemd started it again
  power        no clean mark, and the box restarted too: the power went, or
               the board browned out. The last heartbeat says when, to
               within five minutes.

Which of the last two it was comes from the kernel's boot id, which changes
at every boot. The heartbeat is fsynced: Armbian holds writes to the card in
memory for up to ten minutes, so without it a power cut would erase exactly
the heartbeat that says when it happened. One small write every five minutes
is about a hundred thousand a year, which an SD card's wear levelling does
not notice.
"""

import json
import os
import shutil
import time

BEAT_EVERY = 300
KEEP_STARTS = 10
BOOT_ID = '/proc/sys/kernel/random/boot_id'


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def boot_id(path=BOOT_ID):
    return _read(path) or ''


class Health:
    def __init__(self, path=None, clock=time.time, boot=boot_id):
        self.path, self._clock = path, clock
        self.trail = {}
        if path:
            try:
                with open(path) as f:
                    d = json.load(f)
                if isinstance(d, dict):
                    self.trail = d
            except (OSError, ValueError):
                pass
        now = clock()
        last = self.trail
        starts = [s for s in last.get('starts') or [] if isinstance(s, dict)]
        if last.get('started'):
            if last.get('clean'):
                how = 'clean'
            elif last.get('boot') and last.get('boot') == boot():
                how = 'crashed'
            else:
                how = 'power'
            ended = {'how': how, 'why': last.get('why') if how == 'clean' else None,
                     'last_seen': last.get('stopped') if how == 'clean' else last.get('beat')}
        else:
            ended = {'how': 'first', 'why': None, 'last_seen': None}
        self.ended = ended                         # how the run before this one ended
        starts.append(dict(ended, at=round(now)))
        self.trail = {'started': round(now), 'beat': round(now), 'boot': boot(), 'clean': False,
                      'starts': starts[-KEEP_STARTS:]}
        self._beat_at = now
        self.wifi_resets, self.wifi_reset_at = 0, None    # since this start (wifi.py's watchdog)
        self._write()

    def wifi_reset(self, when=None):
        self.wifi_resets += 1
        self.wifi_reset_at = when or self._clock()

    @property
    def unexpected(self):
        """The run before this one ended without being stopped."""
        return self.ended['how'] in ('crashed', 'power')

    def beat(self):
        now = self._clock()
        if now - self._beat_at >= BEAT_EVERY:
            self._beat_at = now
            self.trail['beat'] = round(now)
            self._write()

    def stopped(self, why):
        """Stopping on purpose: the next start reads this as clean."""
        self.trail.update(clean=True, why=why or 'restart', stopped=round(self._clock()))
        self._write()

    def starts(self):
        return list(reversed(self.trail.get('starts') or []))

    def _write(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(self.trail, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except OSError:
            pass                                   # a full or read-only card never stops the clock


# --- the box ----------------------------------------------------------------

def cpu_temp(path='/sys/class/thermal/thermal_zone0/temp'):
    """The processor's temperature in °C, or None."""
    v = _read(path)
    try:
        return int(v) / 1000 if v is not None else None
    except ValueError:
        return None


def card_space(path='/'):
    """(free bytes, total bytes) of the memory card, or None."""
    try:
        u = shutil.disk_usage(path)
        return u.free, u.total
    except OSError:
        return None


def memory(path='/proc/meminfo'):
    """(available bytes, total bytes), or None."""
    text = _read(path)
    if not text:
        return None
    got = {}
    for line in text.splitlines():
        k, _, v = line.partition(':')
        try:
            got[k] = int(v.split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    if 'MemTotal' in got and 'MemAvailable' in got:
        return got['MemAvailable'], got['MemTotal']
    return None


WHY_WORDS = {'update': 'an update', 'restart': 'a restart', 'reboot': 'a restart of the whole clock',
             'poweroff': 'a shutdown'}


def ended_words(ended, fmt_time):
    """One line for how a run ended. `fmt_time` turns seconds since 1970
    into a time for the page."""
    how = ended.get('how')
    seen = ended.get('last_seen')
    at = (' · last heard %s' % fmt_time(seen)) if seen else ''
    if how == 'clean':
        return 'Stopped for %s' % WHY_WORDS.get(ended.get('why'), 'a restart')
    if how == 'crashed':
        return 'The clock program stopped by itself%s' % at
    if how == 'power':
        return 'Lost power, or the whole clock restarted by itself%s' % at
    return 'First start'


def size_words(n):
    if n >= 1 << 30:
        return '%.1f GB' % (n / (1 << 30))
    return '%d MB' % round(n / (1 << 20))
