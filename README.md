# Weather clock

The old monitor-io box (Orange Pi One, 16x2 screen, RGB backlight) as a
clock with Dickson Weather on it.

- Line 1: `Sun 12/20 12:56p`
- Line 2, taking turns every 4 s: temperature and feels like, wind, humidity
  and dew point, rain today, pressure and trend
- An alert scrolls on line 2: a watch or advisory takes turns with the
  readings, a warning or emergency keeps line 2 to itself

Backlight, what wins first:

| Color | Means |
|---|---|
| red (flashing) | emergency |
| red | warning |
| yellow | watch |
| magenta | could not check for alerts (feed down, or weather.gov down) |
| cyan | advisory |
| white | all clear (`calm_color`) |

Magenta is never the calm color on purpose: no alert on the screen must only
mean somebody asked and the answer was none. A feed not heard from for 5
minutes reads "Weather offline", never the last all-clear.

`night_off`/`night_on` ("22:00", "06:00") turn the light off overnight,
except for a watch or worse.

Data: `https://dicksonweather.com/api/v1/conditions`, every 60 s.

## Try it on a Mac

    python3 -m weatherclock --preview
    python3 -m unittest

## On the box

1. Flash Armbian for the Orange Pi One (Debian, minimal) and plug in Ethernet.
2. Copy this folder over, then `sudo sh deploy/install.sh`.
3. The settings it installs already carry the box's wiring, read out of
   monitor-io's own screen program (Orange Pi One, 8-bit screen, RS PC7,
   E PA2, D0-D7 PA7 PA8 PA9 PA10 PA20 PG9 PG6 PG7, backlight red PA3,
   green PA0, blue PA1, each on when low). The original card is backed up
   at `~/Developer/monitor-io-backup/original-card.img`.
4. `python3 -m weatherclock --test-colors` checks the backlight pins;
   `sudo systemctl restart weather-clock` applies the settings.

Nothing outside Python's standard library except `python3-libgpiod` on the box.
