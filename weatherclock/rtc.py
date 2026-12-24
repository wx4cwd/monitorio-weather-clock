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

What it remembers (STATE, for the screen's note and the settings page):
- `seen`: a module was found once. Only then is a missing one news; a box
  that never had one says nothing.
- `battery`: 'dead' when the module had stopped at boot (it lost power with no
  battery behind it), 'good' when it kept the time through a POWER CUT. A
  plain reboot proves nothing, since the header's power never went away; the
  board's own clock chip (sun6i-rtc, no battery) tells the two apart, because
  it starts at 1970 after a power cut and holds the time through a reboot.
  So 'dead' stays until a power cut it survives.
- `off_by`: how far the module was from internet time at the first save after
  starting, in seconds.
"""

import errno
import fcntl
import json
import os
import struct
import sys
import time

TWI0 = '1c2ac00.i2c'                 # the H3's I2C on header pins 3 (SDA) and 5 (SCL)
ADDRESS = 0x68
MARK = '/run/weather-clock-rtc'      # /run is emptied at boot: "set from the module this boot"
SYNCED = '/run/systemd/timesync/synchronized'
MIN_YEAR = 2026
STATE = '/var/lib/weather-clock/clock-board.json'
CHECKED = '/run/weather-clock-rtc-checked'   # off_by is measured once a boot
NAMES = ('ds1307', 'ds3231')         # the kernel's DS3231 driver is rtc-ds1307
I2C_SLAVE_FORCE = 0x0706             # talk to 0x68 although the kernel's driver holds it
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


def probe(rtc, rtc_dir='/sys/class/rtc'):
    """'ok', 'stopped' (the kernel refuses a module whose oscillator stopped:
    EINVAL), or 'gone' (it no longer answers on the header)."""
    try:
        with open(os.path.join(rtc_dir, rtc, 'since_epoch')) as f:
            secs = int(f.read().strip())
    except OSError as e:
        return 'stopped' if e.errno == errno.EINVAL else 'gone'
    except ValueError:
        return 'gone'
    return 'ok' if time.gmtime(secs).tm_year >= MIN_YEAR else 'stopped'


def power_was_cut(rtc_dir='/sys/class/rtc'):
    """True when the board's own battery-less clock starts at 1970 (the power
    was off), False when it held the time (a reboot), None if it cannot say."""
    for n in sorted(os.listdir(rtc_dir)) if os.path.isdir(rtc_dir) else []:
        try:
            with open(os.path.join(rtc_dir, n, 'name')) as f:
                if 'sun6i' not in f.read():
                    continue
            with open(os.path.join(rtc_dir, n, 'since_epoch')) as f:
                return time.gmtime(int(f.read().strip())).tm_year < 2000
        except (OSError, ValueError):
            return None
    return None


def read_state(path=STATE):
    try:
        with open(path) as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE):
    """Onto the card at once (Armbian holds writes for minutes)."""
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w') as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except OSError as e:
        log('Could not remember the clock module: %s' % e)


def load(rtc_dir='/sys/class/rtc', i2c_dir='/sys/bus/i2c/devices', synced=SYNCED,
         mark=MARK, set_clock=None, modprobe=None, wait=5.0, state=STATE):
    cut = power_was_cut(rtc_dir)
    rtc = attach(rtc_dir, i2c_dir, modprobe, wait)
    if rtc is None:
        return 0
    secs = read_seconds(rtc, rtc_dir)
    known = read_state(state)
    known['seen'] = True
    if secs is None:
        known['battery'] = 'dead'
    elif cut:
        known['battery'], known['proven'] = 'good', secs
    write_state(known, state)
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
         dev_dir='/dev', write=None, modprobe=None, wait=5.0, state=STATE, checked=CHECKED):
    if not os.path.exists(synced):
        log('The internet has not set the time yet; not saving a guess.')
        return 0
    rtc = attach(rtc_dir, i2c_dir, modprobe, wait)
    if rtc is None:
        return 0
    known = read_state(state)
    first = not os.path.exists(checked)
    if first or not known.get('seen'):
        known['seen'] = True
        bus = header_bus(i2c_dir)
        regs = read_registers('i2c-%d' % bus, dev_dir) if bus is not None else None
        if regs:
            # EOSC (control bit 7) set means the oscillator stops on battery:
            # the time is lost at every power cut however good the cell is.
            known['stops_on_battery'] = bool(regs[0] & 0x80)
        secs = read_seconds(rtc, rtc_dir)
        if first and secs is not None:
            known['off_by'] = int(round(secs - time.time()))
        write_state(known, state)
        try:
            open(checked, 'w').close()
        except OSError:
            pass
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


def read_registers(bus, dev_dir='/dev'):
    """The DS3231's control (0x0E) and status (0x0F) bytes, read straight
    off the header bus, or None. Two plain reads beside the kernel's driver
    (i2cget -f does the same); never a write, which could fight it."""
    try:
        fd = os.open(os.path.join(dev_dir, bus), os.O_RDWR)
    except OSError:
        return None
    try:
        fcntl.ioctl(fd, I2C_SLAVE_FORCE, ADDRESS)
        os.write(fd, bytes([0x0E]))
        data = os.read(fd, 2)
        return (data[0], data[1]) if len(data) == 2 else None
    except OSError:
        return None
    finally:
        os.close(fd)


def board_temp(rtc, rtc_dir='/sys/class/rtc'):
    """The module's own temperature sensor, in degrees C, or None."""
    hw = os.path.join(rtc_dir, rtc, 'device', 'hwmon')
    try:
        for h in os.listdir(hw):
            with open(os.path.join(hw, h, 'temp1_input')) as f:
                return int(f.read().strip()) / 1000.0
    except (OSError, ValueError):
        pass
    return None


def board_status(rtc_dir='/sys/class/rtc', state=STATE):
    """What the screen and the settings page say about the module:
    {'state': 'none'|'missing'|'battery'|'ok', 'note': (top, bottom) or None,
     'line': text for the page}."""
    known = read_state(state)
    rtc = find_rtc(rtc_dir)
    now = probe(rtc, rtc_dir) if rtc else 'gone'
    if now == 'gone':
        if known.get('seen'):
            from .words import say
            return {'state': 'missing', 'note': (say('c.board'), say('c.notfound')),
                    'line': 'Not found (it was fitted before). Check that it is seated on the header.'}
        return {'state': 'none', 'note': None, 'line': 'Not fitted'}
    if known.get('battery') == 'dead':
        from .words import say
        return {'state': 'battery', 'note': (say('c.battery'), say('c.dead')),
                'line': 'Battery dead: it lost the time when the power was off. After a new CR2032, '
                        'unplug the clock for a minute to check it.'}
    if known.get('stops_on_battery'):
        from .words import say
        return {'state': 'battery', 'note': (say('c.board'), say('c.stops')),
                'line': 'Set to stop on battery (its EOSC bit), so it loses the time at every power cut.'}
    line = 'Found'
    temp = board_temp(rtc, rtc_dir)
    if temp is not None:
        line += ', %d°F (%d°C)' % (round(temp * 9 / 5 + 32), round(temp))
    if now == 'stopped':
        line = 'Found, not set yet'
    if known.get('battery') == 'good':
        line += ', battery good (kept the time through a power cut)'
    off = known.get('off_by')
    if isinstance(off, int) and abs(off) >= 2:
        line += ', was %d seconds off at start' % abs(off)
    return {'state': 'ok', 'note': None, 'line': line}


def main(argv):
    if len(argv) != 2 or argv[1] not in ('load', 'save'):
        print('usage: python3 -m weatherclock.rtc load|save', file=sys.stderr)
        return 2
    return load() if argv[1] == 'load' else save()


if __name__ == '__main__':
    sys.exit(main(sys.argv))
