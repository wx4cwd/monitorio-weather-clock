"""Is the box's time known, or only the guess it booted with?

The Orange Pi One has no battery for its clock chip, so after a power cut it
boots at the last time it saved (fake-hwclock), however long ago that was.
systemd-timesyncd writes /run/systemd/timesync/synchronized once it has the
time from the internet, and /run is emptied at every boot, so the file
existing means "set since this boot".

A clock module with a battery (a DS3231) settles it too, but only when the
time was actually READ from it this boot: weatherclock.rtc leaves MARK in
/run after setting the clock from a module that holds a believable time. A
module merely being present is not enough: a new one, or one whose battery
ran down, holds no time at all.

Where neither applies (a Mac running the preview), the time is the
computer's own and is taken as known.
"""

import os

SYNCED = '/run/systemd/timesync/synchronized'
TIMESYNCD = ('/usr/lib/systemd/system/systemd-timesyncd.service',
             '/lib/systemd/system/systemd-timesyncd.service')
from .rtc import MARK


class TimeCheck:
    def __init__(self, synced=SYNCED, timesyncd=TIMESYNCD, mark=MARK, check=None):
        self.synced, self.mark = synced, mark
        if check is None:
            check = any(os.path.exists(p) for p in timesyncd)
        self.check = check
        self._known = not check

    def known(self):
        """Once known it stays known: a network that drops later does not
        make a running clock wrong."""
        if not self._known:
            self._known = os.path.exists(self.synced) or os.path.exists(self.mark)
        return self._known
