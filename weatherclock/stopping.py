"""What the screen says while the clock stops, and as it starts.

The screen keeps the last thing written to it for as long as it has power,
so without this a restart, an update or a shutdown leaves a frozen reading
up, which looks like a clock that has hung. Just before the program exits it
writes what is happening instead, and that stays up until it is back:

  Updating          an update is replacing the clock (update.py leaves a
                    mark in the clock's own /run directory first)
  Restarting        the settings page's Restart, or systemd restarting it
  Restarting        the whole box rebooting
  Shut Down         the box powering off (a five-second hold on its
                    button, or a shutdown): the screen keeps its power on
                    this board, so "Safe to Unplug" stays readable

The board's own boot, before the program runs, can show nothing: the screen
keeps whatever was last written, which is one of these.
"""

import os
import subprocess

MARK = '/run/weather-clock/updating'

# Phrase keys (words.py), so the Language tab rewords these too.
KEYS = {
    'start': ('stop.start', None),
    'update': ('stop.update', 'stop.update2'),
    'restart': ('stop.restart', 'stop.restart2'),
    'reboot': ('stop.restart', 'stop.reboot2'),
    'poweroff': ('stop.off', 'stop.off2'),
}


def lines(reason):
    from .words import say
    a, b = KEYS[reason]
    return say(a), say(b) if b else ''


def jobs():
    """systemd's queued jobs, as text (empty if it cannot be asked)."""
    try:
        return subprocess.run(['systemctl', 'list-jobs', '--no-legend', '--plain'],
                              capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def why(mark=MARK, ask=jobs):
    """Why the clock is being stopped: 'update', 'reboot', 'poweroff' or
    'restart'. The update's mark comes first: an update restarts the clock
    through systemd like anything else."""
    if os.path.exists(mark):
        return 'update'
    queued = ask()
    if 'reboot.target' in queued or 'kexec.target' in queued:
        return 'reboot'
    if 'poweroff.target' in queued or 'halt.target' in queued:
        return 'poweroff'
    return 'restart'


def mark_update(mark=MARK):
    """Called by the updater (root) before it restarts the clock."""
    try:
        with open(mark, 'w') as f:
            f.write('updating\n')
    except OSError:
        pass             # no clock running to tell: nothing is lost
