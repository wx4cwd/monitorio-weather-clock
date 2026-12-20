# monitor-io weather clock

monitor-io shut down, but the boxes still work. This turns one into a desk
clock with the weather for your town, and a backlight that changes color for
weather alerts.

```
   12:56:07 PM        48°F  feels 42°F       Tornado Warning un
 Sun 12/20/2026      Wind WSW 17 mph       ← red, scrolling
```

- The time and date, then the weather two lines at a time: temperature and
  feels like, wind, humidity and dew point, pressure
- A watch or advisory gets its own screen; a warning keeps the time on top
  and scrolls the alert underneath
- A settings page on the box itself, on your phone or computer: your town,
  12 or 24 hour time, date style, how long each screen shows, the calm
  color, lights off at night, and updates
- Updates itself from this page's releases, if you want it to

Not affiliated with monitor-io. It replaces the box's software; back up the
original card first (step 1) if you might want it back.

## What it needs

- A monitor-io box (an Orange Pi One inside, with a 16x2 screen and an RGB
  backlight)
- A microSD card (the original one is fine once it is backed up)
- A network cable: the Orange Pi One has no Wi-Fi

## Install

1. **Back up the original card.** Take the card out of the box and copy it
   to a file: on Windows with Win32 Disk Imager's "Read", on a Mac or Linux
   computer with `sudo dd if=/dev/diskN of=monitor-io.img bs=4m` (find
   `diskN` with `diskutil list` or `lsblk`, and check it twice).
2. **Flash Armbian.** Download Armbian for the
   [Orange Pi One](https://www.armbian.com/orange-pi-one/), the minimal
   Debian image, and write it to the card with
   [balenaEtcher](https://etcher.balena.io/) or Raspberry Pi Imager. If the
   download crawls, Armbian's site may have picked a far-away mirror: try a
   different one from its mirror list.
3. **First boot.** Put the card back, plug in the network cable and power.
   Find the box's address in your router's list of devices, then
   `ssh root@<address>`. The first password is `1234`; Armbian then asks you
   to choose a new one and make a user.
4. **Install the clock.** In that same window:

   ```
   curl -fsSL https://raw.githubusercontent.com/wx4cwd/monitorio-weather-clock/main/get.sh | sudo sh
   ```

5. **Pick your town.** The screen shows the box's address. Open
   `http://<address>` on a phone or computer on the same network, search for
   your town or ZIP code, and press "Use this". The weather appears within
   a minute.

## The colors

| Color | Means |
|---|---|
| red, flashing | an emergency (such as a Tornado Emergency) |
| red | a warning |
| yellow | a watch |
| magenta | the clock could not check for alerts, or has not had the time yet |
| cyan | an advisory |
| white | all clear (or green, blue or off: your choice) |

Magenta is never the calm color on purpose: a screen with no alert on it
only ever means the clock asked and the answer was none. Weather it has not
heard from in a while reads "Weather offline", never the last all-clear.

## Where the weather comes from

| Your town | Weather | Alerts |
|---|---|---|
| In the US | [National Weather Service](https://www.weather.gov/): the nearest station that reported recently | Yes, for your exact location |
| Anywhere else | [Open-Meteo](https://open-meteo.com/) (weather data by Open-Meteo.com, CC BY 4.0) | None, so the light stays the calm color |

Both are free and need no account. Town search is Open-Meteo's, using
[GeoNames](https://www.geonames.org/). The clock keeps your town's time zone,
whatever the box itself is set to.

**Your own weather station.** Put `"feed_url": "https://…"` in
`/etc/weather-clock.json` and restart (`sudo systemctl restart weather-clock`).
The address must answer the way
[Dickson Weather's](https://dicksonweather.com/api/v1/conditions) does; that
shape is in `weatherclock/sources.py`.

## Updates

On the settings page, under Updates:

- **Show new versions here** (the first choice): the box checks every six
  hours and the page offers an Update button
- **Install new versions by themselves**
- **Never check**

An update keeps a copy of the version before it. If the new one does not
stay running for 30 seconds, the old one is put back and the page says so.

## Power cuts

The box has no clock battery. After a power cut it shows "Setting the time"
in magenta until it has the time from the internet, rather than a wrong time.

## If your screen stays blank

The wiring here was read out of monitor-io's own screen program, on one box:
an 8-bit screen on RS PC7, E PA2, D0-D7 PA7 PA8 PA9 PA10 PA20 PG9 PG6 PG7,
and a backlight on red PA3, green PA0, blue PA1, each on when its pin is
low. If your box was built differently, edit `/etc/weather-clock.json`.
`sudo python3 -m weatherclock --test-colors` (from `/opt/weather-clock`)
steps through every backlight color. An issue on this page with a photo of
your board helps.

## On a computer

```
python3 -m weatherclock --preview --web-port 8080
python3 -m unittest
```

`--preview` draws the screen in the terminal. Nothing outside Python's
standard library is needed except `python3-libgpiod` on the box.

## Credits

The screen font on the settings page is the HD44780's own character set, from
[luma.lcd](https://github.com/rm-hull/luma.lcd) (MIT); see
`README-VENDORED.md`. MIT licensed; see `LICENSE`.
