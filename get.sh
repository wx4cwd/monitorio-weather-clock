#!/bin/sh
# Installs the weather clock on a monitor-io box running Armbian:
#
#   curl -fsSL https://raw.githubusercontent.com/wx4cwd/monitorio-weather-clock/main/get.sh | sudo sh
#
# It downloads the newest release and runs its deploy/install.sh. Run it
# again any time; it keeps your settings.
set -eu
REPO=wx4cwd/monitorio-weather-clock

if [ "$(id -u)" != 0 ]; then
  echo "Please run this with sudo (or as root)." >&2
  exit 1
fi
for p in python3 curl; do
  command -v "$p" >/dev/null 2>&1 || { apt-get update; apt-get install -y python3 curl ca-certificates; break; }
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
url=$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest" |
      python3 -c 'import json, sys; print(json.load(sys.stdin)["tarball_url"])')
curl -fsSL "$url" | tar -xz -C "$tmp"
cd "$tmp"/*/
sh deploy/install.sh

ip=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "Done. On a phone or computer on the same network, open:"
echo "  http://${ip:-<this box's address>}"
echo "and search for your town."
