#!/bin/sh
# Builds a ready-to-flash card image: the official Armbian minimal image for
# the Orange Pi One with the weather clock added. Flash it, plug in the
# network cable, power on, and the clock installs itself on the first boot
# (it needs the internet once, for python3-libgpiod).
#
# Run as root on Linux (the box itself works; it needs about 1.9 GB free):
#   sudo sh deploy/build-image.sh /path/to/Armbian_..._minimal.img.xz
# Writes weather-clock-<version>-orangepione.img.xz in the current folder.
#
# Nothing here runs code from the image: it only mounts the image's
# partition, copies files in and makes the systemd links by hand, so it
# works on any Linux, whatever its processor.
set -eu
src=$(cd "$(dirname "$0")/.." && pwd)
in=$1
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$src/weatherclock/__init__.py")
out="weather-clock-$version-orangepione.img"
work=$(mktemp -d)
cleanup() {
  umount "$work/mnt" 2>/dev/null || true
  [ -n "${loop:-}" ] && losetup -d "$loop" 2>/dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT

echo "Unpacking $in"
xz -dc "$in" > "$out"
# Short of room (on the box itself), the download can go once unpacked.
[ "${REMOVE_INPUT:-}" = 1 ] && rm -f "$in"
loop=$(losetup -f --show -P "$out")
mkdir "$work/mnt"
mount "${loop}p1" "$work/mnt"
root="$work/mnt"

[ -f "$root/boot/armbianEnv.txt" ] || { echo "not an Armbian image"; exit 1; }

echo "Adding the clock"
mkdir -p "$root/opt/weather-clock/release"
cp -r "$src/weatherclock" "$root/opt/weather-clock/"
cp -r "$src/weatherclock" "$src/deploy" "$src/README.md" "$src/LICENSE" "$root/opt/weather-clock/release/"
install -m 0644 "$src/deploy/weather-clock.example.json" "$root/etc/weather-clock.json"

# The header's I2C for a clock module, set now so the first boot needs no
# second reboot. Same edit install.sh makes.
env="$root/boot/armbianEnv.txt"
if ! grep -Eq '^overlays=(.* )?i2c0( |$)' "$env"; then
  if grep -q '^overlays=' "$env"; then
    sed -i 's/^overlays=\(.*\)$/overlays=\1 i2c0/; s/^overlays= /overlays=/' "$env"
  else
    echo 'overlays=i2c0' >> "$env"
  fi
fi

# First boot: install.sh, once, retried every minute until the network is up.
install -m 0644 "$src/deploy/weather-clock-firstboot.service" "$root/etc/systemd/system/"
mkdir -p "$root/etc/systemd/system/multi-user.target.wants"
ln -sf /etc/systemd/system/weather-clock-firstboot.service \
  "$root/etc/systemd/system/multi-user.target.wants/weather-clock-firstboot.service"

sync
umount "$root"
losetup -d "$loop"; loop=
echo "Packing $out.xz (a few minutes)"
xz -T0 -6 -f "$out"
sha256sum "$out.xz" > "$out.xz.sha256"
ls -la "$out.xz"
