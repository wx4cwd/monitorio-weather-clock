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
for p in python3 python3-libgpiod i2c-tools tzdata; do
  dpkg -s "$p" >/dev/null 2>&1 || need="$need $p"
done
if [ -n "$need" ]; then
  apt-get update
  apt-get install -y $need
fi

getent group gpio >/dev/null || groupadd --system gpio
getent group i2c  >/dev/null || groupadd --system i2c
id weatherclock >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin weatherclock

install -m 0644 deploy/99-weather-clock-gpio.rules /etc/udev/rules.d/
udevadm control --reload && udevadm trigger

mkdir -p /opt/weather-clock
rm -rf /opt/weather-clock/weatherclock
cp -r weatherclock /opt/weather-clock/
[ -f /etc/weather-clock.json ] || install -m 0644 deploy/weather-clock.example.json /etc/weather-clock.json

for unit in weather-clock.service weather-clock-update.service \
            weather-clock-update.timer weather-clock-update.path; do
  install -m 0644 "deploy/$unit" /etc/systemd/system/
done
systemctl daemon-reload
systemctl enable weather-clock weather-clock-update.timer weather-clock-update.path
systemctl start weather-clock-update.timer weather-clock-update.path
systemctl restart weather-clock   # an update must replace the running copy
systemctl --no-pager status weather-clock | head -5
