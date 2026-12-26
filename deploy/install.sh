#!/bin/sh
# Installs or updates the clock. Run as root from the release's folder:
#   sudo sh deploy/install.sh
# Safe to run again: it keeps /etc/weather-clock.json (the wiring) and
# everything saved on the settings page (/var/lib/weather-clock). The updater
# runs this same script for every new release.
set -eu
cd "$(dirname "$0")/.."

# Only what is missing, so an update with no new packages needs no apt.
need=""
for p in python3 python3-libgpiod i2c-tools tzdata wpasupplicant avahi-daemon alsa-utils; do
  dpkg -s "$p" >/dev/null 2>&1 || need="$need $p"
done
if [ -n "$need" ]; then
  apt-get update
  apt-get install -y $need
fi
# The talking clock's voice (weatherclock/speech.py), about 10 MB. Optional:
# without it the Sound tab says the voice is not installed, so a download
# that fails (no internet, a busy mirror) never stops an update. The next
# update tries again.
if ! dpkg -s espeak-ng >/dev/null 2>&1; then
  { apt-get update && apt-get install -y --no-install-recommends espeak-ng; } \
    || echo "The talking clock's voice was not installed; the next update tries again."
fi

getent group gpio >/dev/null || groupadd --system gpio
getent group i2c  >/dev/null || groupadd --system i2c
id weatherclock >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin weatherclock

install -m 0644 deploy/99-weather-clock-gpio.rules /etc/udev/rules.d/
# Only the pins' and dimming's devices: a trigger of everything replays the
# Wi-Fi adapter too, and the network blinks.
udevadm control --reload && udevadm trigger --subsystem-match=gpio --subsystem-match=pwm

# What the network watchers run, before this copy: they are restarted below
# only if it changed. Restarting the Wi-Fi watcher drops the address for a
# couple of seconds, and coming back while the network still remembered the
# old announcement made avahi think the name was taken and switch to
# wxclock-XXXXXX-2.local (seen on 1.4.3's update, 22 Dec 2026).
was() { cat "$@" 2>/dev/null | md5sum; }
link_was=$(was /etc/systemd/system/weather-clock-link.service /opt/weather-clock/weatherclock/link.py)
wifi_was=$(was /etc/systemd/system/weather-clock-wifi.service /opt/weather-clock/weatherclock/wifi.py)
net_was=$(was /etc/systemd/network/40-weather-clock-wifi.network /etc/systemd/network/10-netplan-all-eth-interfaces.network.d/weather-clock.conf)

mkdir -p /opt/weather-clock
rm -rf /opt/weather-clock/weatherclock
cp -r weatherclock /opt/weather-clock/
[ -f /etc/weather-clock.json ] || install -m 0644 deploy/weather-clock.example.json /etc/weather-clock.json

# Turn on the header's I2C (pins 3 and 5) for a battery clock module. Those
# pins are free on every monitor-io box, so this is harmless without one; it
# takes effect at the next reboot.
env=/boot/armbianEnv.txt
if [ -f "$env" ] && grep -q '^overlay_prefix=sun8i-h3' "$env" \
   && ! grep -Eq '^overlays=(.* )?i2c0( |$)' "$env"; then
  cp "$env" "$env.before-weather-clock"
  if grep -q '^overlays=' "$env"; then
    sed -i 's/^overlays=\(.*\)$/overlays=\1 i2c0/; s/^overlays= /overlays=/' "$env"
  else
    echo 'overlays=i2c0' >> "$env"
  fi
  echo "Turned on the header I2C for a clock module. Reboot once to use one."
fi

for unit in weather-clock.service weather-clock-update.service \
            weather-clock-update.timer weather-clock-update.path \
            weather-clock-poweroff.service weather-clock-poweroff.path \
            weather-clock-rtc.service weather-clock-rtc-save.service \
            weather-clock-rtc-save.timer weather-clock-link.service \
            weather-clock-wifi.service; do
  install -m 0644 "deploy/$unit" /etc/systemd/system/
done
# A name that stays put when the address changes: wxclock-XXXXXX.local
python3 -m weatherclock.hostname || echo "Could not set the clock's name"
systemctl enable --now avahi-daemon 2>/dev/null || true

# An address for a Wi-Fi adapter once the settings page has joined a network
mkdir -p /etc/systemd/network
install -m 0644 deploy/40-weather-clock-wifi.network /etc/systemd/network/
# The cable counts for "online" only when it is plugged in (the time waits on online)
mkdir -p /etc/systemd/network/10-netplan-all-eth-interfaces.network.d
install -m 0644 deploy/weather-clock-cable-optional.conf \
    /etc/systemd/network/10-netplan-all-eth-interfaces.network.d/weather-clock.conf
[ "$(was /etc/systemd/network/40-weather-clock-wifi.network /etc/systemd/network/10-netplan-all-eth-interfaces.network.d/weather-clock.conf)" = "$net_was" ] || networkctl reload 2>/dev/null || true
# The log reaches the card every minute, so a power cut leaves the minutes before it
journal_was=$(was /etc/systemd/journald.conf.d/weather-clock.conf)
mkdir -p /etc/systemd/journald.conf.d /var/log/journal
install -m 0644 deploy/weather-clock-journald.conf /etc/systemd/journald.conf.d/weather-clock.conf
[ "$(was /etc/systemd/journald.conf.d/weather-clock.conf)" = "$journal_was" ] \
  || systemctl restart systemd-journald 2>/dev/null || true
# Armbian keeps /var/log in memory (zram) and copies it to the card only once a
# day and at a clean shutdown, so the minute's sync above reached memory, not
# the card: the board froze during Find the Rattle (26 Dec 2026) and every line
# after that night's copy was gone. Off, /var/log is the card itself. Takes
# effect at the next start.
ramlog=/etc/default/armbian-ramlog
if [ -f "$ramlog" ] && grep -q '^ENABLED=true' "$ramlog"; then
    sed 's/^ENABLED=true/ENABLED=false/' "$ramlog" > "$ramlog.new" && mv "$ramlog.new" "$ramlog"
fi
# The board's button: a short press is the clock's, a long one still shuts
# down. logind reads this on reload; only when it changed.
logind_was=$(was /etc/systemd/logind.conf.d/50-weather-clock-logind.conf)
mkdir -p /etc/systemd/logind.conf.d
install -m 0644 deploy/50-weather-clock-logind.conf /etc/systemd/logind.conf.d/
[ "$(was /etc/systemd/logind.conf.d/50-weather-clock-logind.conf)" = "$logind_was" ] \
  || systemctl reload systemd-logind 2>/dev/null || systemctl kill -s HUP systemd-logind 2>/dev/null || true
# Onto the card now. Armbian keeps writes in memory for up to 10 minutes to
# spare the card, and a power cut 3 minutes after the 1.4.8 update left every
# file it wrote empty, so the clock could not start at all (24 Dec 2026).
sync
systemctl daemon-reload
rm -f /var/lib/weather-clock/poweroff-request    # never left over from before
systemctl enable weather-clock weather-clock-update.timer weather-clock-update.path weather-clock-poweroff.path \
  weather-clock-rtc.service weather-clock-rtc-save.timer weather-clock-link.service \
  weather-clock-wifi.service
systemctl start weather-clock-update.timer weather-clock-update.path weather-clock-poweroff.path weather-clock-rtc-save.timer
[ "$(was /etc/systemd/system/weather-clock-link.service /opt/weather-clock/weatherclock/link.py)" = "$link_was" ] \
  || systemctl restart weather-clock-link.service
[ "$(was /etc/systemd/system/weather-clock-wifi.service /opt/weather-clock/weatherclock/wifi.py)" = "$wifi_was" ] \
  || systemctl restart weather-clock-wifi.service
systemctl restart weather-clock   # an update must replace the running copy
systemctl --no-pager status weather-clock | head -5
