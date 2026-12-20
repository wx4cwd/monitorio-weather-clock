#!/bin/sh
# Run on the box, from this folder's parent: sudo sh deploy/install.sh
# Safe to run again: it keeps an existing /etc/weather-clock.json.
set -eu
cd "$(dirname "$0")/.."

apt-get install -y python3 python3-libgpiod i2c-tools
timedatectl set-timezone America/Chicago

getent group gpio >/dev/null || groupadd --system gpio
getent group i2c  >/dev/null || groupadd --system i2c
id weatherclock >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin weatherclock

install -m 0644 deploy/99-weather-clock-gpio.rules /etc/udev/rules.d/
udevadm control --reload && udevadm trigger

mkdir -p /opt/weather-clock
rm -rf /opt/weather-clock/weatherclock
cp -r weatherclock /opt/weather-clock/
[ -f /etc/weather-clock.json ] || install -m 0644 deploy/weather-clock.example.json /etc/weather-clock.json

install -m 0644 deploy/weather-clock.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable weather-clock
systemctl restart weather-clock   # an update must replace the running copy
systemctl --no-pager status weather-clock | head -5
