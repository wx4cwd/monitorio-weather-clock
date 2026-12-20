"""A battery clock module (DS3231, often sold as ZS-042 or HW-084).

The Orange Pi One's own clock chip has no battery, so after a power cut it
boots at the last time fake-hwclock saved, however long ago that was. A DS3231
on the header's I2C pins (3 and 5) keeps real time with its coin cell.

Run as root by two systemd units:
  python3 -m weatherclock.rtc load   at boot, before the clock starts: if a
      module answers and holds a believable time, set the system clock from it
      and leave MARK, which is how the clock screen knows the time is real.
  python3 -m weatherclock.rtc save   every hour: once the internet has set the
      time (timesyncd's SYNCED file), write it to the module.

Rules that look fussy and are not:
- Save ONLY after the internet set the time. Saving the guessed boot time
  would put the guess into the battery clock and make it look real next boot.
- A module whose oscillator stopped (new, or its battery died) refuses to be
  read (the kernel answers EINVAL), and a year before MIN_YEAR is not believed.
  Either way the screen keeps saying "Setting the time" until the internet
  answers, which is the same rule as without a module.
- If the internet already set the time this boot, load leaves it alone.
- No module at all is the ordinary case for most boxes: load says so and
  exits 0, and the device it tried is removed again.
"""

import fcntl
import os
import struct
import sys
import time

TWI0 = '1c2ac00.i2c'                 # the H3's I2C on header pins 3 (SDA) and 5 (SCL)
ADDRESS = 0x68
MARK = '/run/weather-clock-rtc'      # /run is emptied at boot: "set from the module this boot"
SYNCED = '/run/systemd/timesync/synchronized'
MIN_YEAR = 2026
NAMES = ('ds1307', 'ds3231')         # the kernel's DS3231 driver is rtc-ds1307
RTC_SET_TIME = 0x4024700a            # _IOW('p', 0x0a, struct rtc_time), 9 ints


def log(msg):
    print(msg, flush=True)


def find_rtc(rtc_dir='/sys/class/rtc'):
    """The module's rtcN name, or None. Matched by driver name, so the
    board's own battery-less sun6i-rtc never counts."""
    try:
        names = sorted(os.listdir(rtc_dir))
    except OSError:
        return None
    for n in names:
        try:
            with open(os.path.join(rtc_dir, n, 'name')) as f:
                chip = f.read().lower()
        except OSError:
            continue
        if any(x in chip for x in NAMES):
            return n
    return None


def header_bus(i2c_dir='/sys/bus/i2c/devices'):
    """The bus number of the header's I2C, which the i2c0 overlay turns on.
    Found by its hardware address, because the numbering moves (the HDMI port
    has an I2C bus too, and it was bus 0 until the overlay went on)."""
    try:
        names = sorted(os.listdir(i2c_dir))
    except OSError:
        return None
    for n in names:
        if n.startswith('i2c-') and TWI0 in os.path.realpath(os.path.join(i2c_dir, n)):
            return int(n[4:])
    return None


def attach(rtc_dir='/sys/class/rtc', i2c_dir='/sys/bus/i2c/devices', modprobe=None, wait=5.0):
    """Ask the kernel to look for a DS3231 at 0x68 on the header bus.
    Returns the rtcN name, or None when there is no module."""
    found = find_rtc(rtc_dir)
    if found:
        return found
    bus = header_bus(i2c_dir)
    if bus is None:
        log('The header I2C bus is off (no i2c0 overlay), so no clock module.')
        return None
    (modprobe or _modprobe)('rtc-ds1307')
    dev = os.path.join(i2c_dir, 'i2c-%d' % bus)
    client = os.path.join(i2c_dir, '%d-%04x' % (bus, ADDRESS))
    if not os.path.exists(client):
        try:
            with open(os.path.join(dev, 'new_device'), 'w') as f:
                f.write('ds3231 0x%02x\n' % ADDRESS)
        except OSError as e:
            log('Could not ask for a clock module: %s' % e)
            return None
    end = time.monotonic() + wait
    while time.monotonic() < end:
        found = find_rtc(rtc_dir)
        if found:
            return found
        time.sleep(0.1)
    try:                                  # nothing answered: tidy up
        with open(os.path.join(dev, 'delete_device'), 'w') as f:
            f.write('0x%02x\n' % ADDRESS)
    except OSError:
        pass
    log('No clock module answered on the header.')
    return None


def _modprobe(name):
    os.system('modprobe %s >/dev/null 2>&1' % name)


def read_seconds(rtc, rtc_dir='/sys/class/rtc'):
    """Seconds since 1970 held by the module, or None when it cannot be
    believed (stopped oscillator, or a year before MIN_YEAR)."""
    try:
        with open(os.path.join(rtc_dir, rtc, 'since_epoch')) as f:
            secs = int(f.read().strip())
    except (OSError, ValueError):
        return None
    if time.gmtime(secs).tm_year < MIN_YEAR:
        return None
    return secs


def load(rtc_dir='/sys/class/rtc', i2c_dir='/sys/bus/i2c/devices', synced=SYNCED,
         mark=MARK, set_clock=None, modprobe=None, wait=5.0):
    rtc = attach(rtc_dir, i2c_dir, modprobe, wait)
    if rtc is None:
        return 0
    secs = read_seconds(rtc, rtc_dir)
    if secs is None:
        log('Clock module found, but it holds no time yet (new, or its battery '
            'ran down). It is set once the internet answers.')
        return 0
    if os.path.exists(synced):
        log('The internet already set the time; leaving it.')
    else:
        (set_clock or _set_clock)(secs)
        log('Time set from the clock module: %s UTC'
            % time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(secs)))
    with open(mark, 'w') as f:
        f.write('%d\n' % secs)
    return 0


def _set_clock(secs):
    time.clock_settime(time.CLOCK_REALTIME, float(secs))


def save(rtc_dir='/sys/class/rtc', i2c_dir='/sys/bus/i2c/devices', synced=SYNCED,
         dev_dir='/dev', write=None, modprobe=None, wait=5.0):
    if not os.path.exists(synced):
        log('The internet has not set the time yet; not saving a guess.')
        return 0
    rtc = attach(rtc_dir, i2c_dir, modprobe, wait)
    if rtc is None:
        return 0
    (write or _write)(os.path.join(dev_dir, rtc))
    log('Saved the time to the clock module.')
    return 0


def _write(path):
    # Start of a second, so the module is not set up to a second behind.
    time.sleep(1 - (time.time() % 1))
    t = time.gmtime()
    buf = struct.pack('9i', t.tm_sec, t.tm_min, t.tm_hour, t.tm_mday, t.tm_mon - 1,
                      t.tm_year - 1900, (t.tm_wday + 1) % 7, t.tm_yday - 1, 0)
    fd = os.open(path, os.O_RDONLY)
    try:
        fcntl.ioctl(fd, RTC_SET_TIME, buf)
    finally:
        os.close(fd)


def main(argv):
    if len(argv) != 2 or argv[1] not in ('load', 'save'):
        print('usage: python3 -m weatherclock.rtc load|save', file=sys.stderr)
        return 2
    return load() if argv[1] == 'load' else save()


if __name__ == '__main__':
    sys.exit(main(sys.argv))
