"""Is the box's time known, or only the guess it booted with?

The Orange Pi One has no battery for its clock chip, so after a power cut it
boots at the last time it saved (fake-hwclock), however long ago that was.
systemd-timesyncd writes /run/systemd/timesync/synchronized once it has the
time from the internet, and /run is emptied at every boot, so the file
existing means "set since this boot".

A clock module with a battery (a DS3231) settles it too: a box whose kernel
read the time from a real battery-backed clock at boot is set as well. That
is checked by name, so the board's own battery-less chip never counts.

Where neither applies (a Mac running the preview), the time is the
computer's own and is taken as known.
"""

import os

SYNCED = '/run/systemd/timesync/synchronized'
TIMESYNCD = ('/usr/lib/systemd/system/systemd-timesyncd.service',
             '/lib/systemd/system/systemd-timesyncd.service')
BATTERY_CLOCKS = ('ds3231', 'ds1307', 'rtc-ds1307', 'pcf8563', 'pcf85063')


class TimeCheck:
    def __init__(self, synced=SYNCED, timesyncd=TIMESYNCD, rtc_dir='/sys/class/rtc', check=None):
        self.synced, self.rtc_dir = synced, rtc_dir
        if check is None:
            check = any(os.path.exists(p) for p in timesyncd)
        self.check = check
        self._known = not check

    def _battery_clock(self):
        try:
            for name in os.listdir(self.rtc_dir):
                with open(os.path.join(self.rtc_dir, name, 'name')) as f:
                    chip = f.read().lower()      # once: a second read() is empty
                if any(b in chip for b in BATTERY_CLOCKS):
                    return True
        except OSError:
            pass
        return False

    def known(self):
        """Once known it stays known: a network that drops later does not
        make a running clock wrong."""
        if not self._known:
            self._known = os.path.exists(self.synced) or self._battery_clock()
        return self._known
