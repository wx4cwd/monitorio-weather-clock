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
- Today's and tomorrow's high, low and chance of rain, and sunrise and
  sunset, with a small weather picture (sun, moon, cloud, rain, snow,
  lightning, fog)
- A watch or advisory gets its own screen; a warning keeps the time on top
  and scrolls the alert underneath, with when it ends ("until 4:45 PM")
- A settings page on the box itself, on your phone or computer, with the
  screen drawn live as it is: your town or your own Davis station, which
  readings show and in what order and units, how they show, the forecast,
  12 or 24 hour time, date style, the calm color, lights off at night, and
  updates
- Davis weather stations: a WeatherLink Live on your network (found for
  you) or WeatherLink.com
- Updates itself from this page's releases, if you want it to

Not affiliated with monitor-io. It replaces the box's software; back up the
original card first (step 1) if you might want it back.

## What it needs

- A monitor-io box (an Orange Pi One inside, with a 16x2 screen and an RGB
  backlight)
- A microSD card (the original one is fine once it is backed up)
- A network cable: the Orange Pi One has no Wi-Fi

## Install

### The easy way: a ready-made card

1. **Back up the original card** (step 1 below).
2. **Download** `weather-clock-…-orangepione.img.xz` from the newest
   [release](https://github.com/wx4cwd/monitorio-weather-clock/releases/latest).
3. **Write it to the card** with [balenaEtcher](https://etcher.balena.io/) or
   Raspberry Pi Imager (both take the `.xz` file as it is).
4. **Put the card in the box, plug in the network cable, then the power.**
   The first start takes about five minutes: the box sets itself up and
   installs the clock from the internet. Then the screen says
   "Weather clock needs your town" and shows the box's address.
5. **Pick your town:** step 5 below.

The ready-made card is Armbian's own image for the Orange Pi One with the
clock added (`deploy/build-image.sh` makes it). Its first password is
Armbian's, `1234`: log in once with `ssh root@<address>` to change it, even
if you never need to again.

### Step by step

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

The forecast, the weather pictures and sunrise and sunset come from
Open-Meteo for every town, US included.

Both are free and need no account. Town search is Open-Meteo's, using
[GeoNames](https://www.geonames.org/). The clock keeps your town's time zone,
whatever the box itself is set to.

### A Davis weather station

On the Weather tab, under Source:

- **Davis WeatherLink Live**: press **Find on Network**. Every WeatherLink
  Live on your network is listed with its temperature; tap **Use**. Or type
  its address. The clock asks it every 15 seconds, over your network only:
  no internet and no account needed.
- **Davis WeatherLink.com**: enter an API key and secret from your
  weatherlink.com account (Account, then API Key v2), and a station ID if
  the account has more than one station. The clock asks every minute. The
  secret is kept on the clock and never shown on the page again.

With a WeatherLink Live, **Live Wind and Rain** (on by default) shows wind
and rain every 2.5 seconds from the unit's own network broadcast, beside
anything else on your network that listens to it.

Both read the outdoor station, the barometer, and the indoor sensor; solar
and UV show when the station has those sensors. With your town set in the
US, alerts come from the National Weather Service for that point. A
station's own low transmitter battery shows on the screen ("Station
battery / low").

The WeatherLink Live side was built and tested against a real one (a
Vantage Pro2). The WeatherLink.com side follows Davis's API documentation
and has not yet been tried with a real account.

### What shows, and how

On the Weather tab:

- **Readings**: turn each on or off and drag them into your order:
  temperature, wind, today's high and low, humidity and dew point, rain,
  pressure, solar and UV, indoor. Units for each: °F or °C, mph, km/h,
  knots or m/s, inches or millimeters, inHg or hPa.
- **How Readings Show**: two per screen, one per screen (its name on top),
  or the time on top with one reading below. The page draws each choice as
  the screen would show it, in your units.
- **Today's High and Low** are kept by the clock from the readings it gets,
  with the time of each, and survive a restart. A day the clock was off for
  part of covers only the part it saw; so do the month's records.
- **Forecast**: off, two days or five; the rain chance line from the
  chance you pick; sunrise and sunset; the moon's phase (worked out on the
  clock).
- **Alerts** can be turned off, and an emergency can stay steady red
  instead of flashing.
- **Your Alerts**, from your own readings: cold (at or below a temperature
  you pick), heat (feels like), high wind (gusts), rain starting after an
  hour dry, and the barometer falling fast (0.06 inHg in three hours). They
  show as an Alert screen with the cyan advisory light. All are off until you
  turn them on, and they never hide a failed check for weather service
  alerts: that stays magenta.
- **Today**: graphs of the last 24 hours of temperature, wind and gusts,
  and pressure, and today's and this month's records (high, low, top gust,
  wettest day). **Records** can also be a screen on the clock. The clock
  keeps a reading every five minutes for two days, and a summary of each day
  for over a year, and saves them every half hour.

### Home Lights

Where `/etc/weather-clock.json` names a Home Lights controller
(`"lights_url"`), a Lights tab offers: hide the screen when all are off,
show the names of the lights on, show the next event always, only in the
evening or never, show away mode, and call out lights still on after a time
you pick, with the backlight turned blue, green or white until 5 AM.

### A feed of your own

**Your own weather station.** Put `"feed_url": "https://…"` in
`/etc/weather-clock.json` and restart (`sudo systemctl restart weather-clock`).
The address must answer the way
[Dickson Weather's](https://dicksonweather.com/api/v1/conditions) does; that
shape is in `weatherclock/sources.py`.

## Backlight

The Look tab sets the backlight:

- **Colors**: one for the clock, and one each for weather, forecast (with sun
  and moon) and Home Lights screens, or Same as Clock. White, Warm White,
  Green, Blue, Purple, Color Cycle or Off. Red, yellow, cyan and magenta are
  kept for alerts.
- **Brightness**: 10% to 100%, and At Night (between Night Starts and Night
  Ends) either off or dimmed. Watches, warnings and emergencies always show
  at full brightness.
- **Light Effects**: colors change instantly or fade (Fast, Medium, Slow).
  Flash has its on and off times, Breathe its length, Color Cycle its speed.

**Alert Colors** sets the color for each alert level and for the clock not
being able to check for alerts (red, red, yellow, cyan and magenta to begin
with). **Test on the Clock** shows a pretend alert of any level on the real
screen for 45 seconds, marked Test, with its color, effect and sound as the
real one would have; Stop ends it. Each sound has a button to play it here in
the browser and one to play it on the clock, and Test Alarm rings the alarm
now (after a 20-second sunrise when that is the Wake Light).

The Weather tab's Alerts card picks Steady, Flash or Breathe for each alert
level, and the Sound tab's Wake Light can bring the light up like a sunrise
for 5 to 30 minutes before the alarm (how it lights while ringing is on the
Alarm Screens card).

The backlight pins are only on or off, so dimming switches them 200 times a
second from a process of their own (`weatherclock/glow.py`). On an Orange
Pi One that takes about 10% of one core while the light is partly on, and
nothing at full or off. To turn it off, set `"dimming": false` in the
`backlight` part of `/etc/weather-clock.json`: colors then show at full
brightness, Warm White as white and Purple as blue, and Flash still flashes.

## A SparkFun SerLCD instead of the box's screen

A SparkFun SerLCD (16x2 or 20x4, RGB backlight, Qwiic) needs four wires:
3.3 V, ground and the header's I2C pins 3 (SDA) and 5 (SCL), the same two the
battery clock module uses. Pick it on the settings page (System, Screen),
with its size, firmware and contrast; changing any of them restarts the
clock. If the clock cannot find the SerLCD when it starts, it goes back to the
installed screen, so the page is always there to switch back. The `backlight`
pins are not used: the screen drives its own.

A 20x4 has screens of its own (`weatherclock/wide.py`), built from the 16x2's
so the words, units, pictures and alerts are the same:

- **Time and date, then weather screens**: the 16x2's screens two at a time,
  the time and date sharing a screen with the first weather screen.
- **Big digits**: the big digits on the top two rows, the date and one reading
  below (two readings on the faces that already show the day).
- **Classic**: the date and the time with seconds on top, three readings at
  once below.

A warning or an emergency takes the bottom three rows, in whole words, with
the time on top. The alarm ringing, a message as it arrives, the network
screen and a held button show as on a 16x2, in the middle. The settings page
draws the screen at 20x4 too.

A screen at another address or on another bus is set in
`/etc/weather-clock.json`: `"serlcd": {"address": "0x72", "bus": 0}` (the bus
defaults to the header's own).

On SparkFun's own firmware every backlight color and custom character is
saved to the screen's memory, which wears out after about 100,000 writes. So
the clock holds the backlight steady there (dimming and alert colors still
work, Flash, Breathe and Color Cycle hold still, a sunrise steps once a
minute), saves a character only when it changes, and stops changing either
for the day past a set number. `firmware/openlcd/` has the clock's addition to
that firmware, two commands that save nothing; load it and set `"fast": true`
for every effect.

## Sound

The Sound tab plays a sound for weather alerts (warnings, watches or every
alert, once each when it starts; an emergency three times; optionally only
warnings at night) and runs an alarm clock (a time, days, a sound, and how
long it rings, with Stop Ringing on the page). Every sound has a play button
that plays it in the browser the way the clock's speaker would.

The Orange Pi One has no headphone jack, so the speaker is one of:

| Plays through | Wiring | Sounds like |
|---|---|---|
| USB Sound Adapter | A USB sound adapter (C-Media CM108 or CM119 chips work with no setup) on the micro-USB port through an OTG adapter, or on the USB port, into a small amp (PAM8302 or PAM8403) and a 2-3 W speaker | The real recordings |
| Pin: Piezo or Small Speaker | A passive piezo, or a small amp and speaker, between a free pin (PA6 by default) and ground | The same sounds as tones |
| Pin PA5: Hardware Tone | The same, on PA5 | Cleaner tones |
| Pin: Active Buzzer | An active buzzer on a free pin | The rhythm, at the buzzer's own pitch |

**The pin's place on the header** shows beside its name in the Pin list
(PA6 is header pin 7). Wire the other side to any free ground pin.

**The alarm can have a speaker of its own.** Alarm Plays Through, on the
Alarm Clock card, picks it: Same as Weather Alerts (the default), any of the
choices above on its own pin, or No Sound for a wake light alone. A passive
piezo by the bed on PA13 (header pin 8), say, while alerts play on a louder
speaker. Volume is shared.

**Buttons.** The Sound tab's Buttons card maps the board's own button (the
one beside the power jack) and an optional extra push button wired between a
free pin and any ground pin (PC0 on header pin 19, ground on pin 34). Each can
be Next Screen, Backlight Off/On, Alarm On/Off or Nothing. Everything acts
when the button is let go, so the screen can say first what letting go will
do: under 2 seconds is a press; held 2 seconds the screen says **Release to**
over what the hold does (Stop Alarm, Alarm Off); held 5 seconds it counts down
**Shut Down in 5** with a bar, and at 10 the clock shuts down safely (the
clock writes `/var/lib/weather-clock/poweroff-request` and the root unit
`weather-clock-poweroff.path` does the rest). Let go between 5 and 10 seconds
and it says **Shut Down / Canceled**. Holding the board's own button for five
seconds still shuts the clock down through logind: install.sh hands its short
press to the clock in `/etc/systemd/logind.conf.d/`.

**The alarm's screens.** While it rings: the time with its seconds, and
Wake Up between two bells with sound waves spreading out from them. A press
snoozes it (Snooze Length: 5, 9, 10 or 15 minutes; or stops it, by A Press
While Ringing); past the Snooze Limit a press stops it. While snoozed the top
line has a z in each corner around the time and the bottom says when it rings
again; a press shows how many minutes are left and a hold stops it. A stopped
alarm says **Alarm / Stopped** in the Stopped Color (green), then Good Morning
with today's high and low. The Alarm Screens card sets the backlight while
ringing (Normal, Full Brightness, Flash, Pulse or Color Cycle) and while
snoozed (Normal, Dim, Off or Slow Pulse), each one's color, and how long the
Snoozed, Alarm On, Alarm Off and Alarm Stopped notes show. A weather warning
or emergency still shows in its own color. Backlight Off never hides a
warning or the ringing alarm.

**Network screen.** Press the button past the last screen: the clock's name
and address, then Wi-Fi with its signal over the address and the network's
name (scrolling when it is long), then Ethernet when a cable is in. It shows
by itself for 10 seconds when the clock starts or its address changes, and
goes back after 20 seconds or the next press. Screen tab, Network Screen,
**Wi-Fi Signal As**: Bars (a four-bar meter), Percent or RSSI (dBm), the last
two beside a Wi-Fi symbol.

**Hardware Tone** uses the H3's own PWM, which comes out on PA5, the serial
console's input. To use it, turn the console off and the PWM add-on on in
`/boot/armbianEnv.txt` (`console=display`, and add `pwm` to `overlays=`),
then reboot.

**The sounds** are Weather Radio (the two-pitch warble of a classic weather
radio), Double Burst, Alarm Clock, Four Beeps, Short Short Long, Step Down,
Piezo Pulse, Alarm Rush, Rising, Outdoor Siren and Clear Tone. On a pin they
play as tones tracked from the recordings (`tools/make_pin_sounds.py`).

**Sound Maker** builds sounds of your own: notes (a pitch and a length) and
pauses, or start from a built-in sound and change it. They play on every
speaker, up to 12 of them, 15 seconds each.

**MAX98357A I2S amp.** For the real recordings without a USB adapter: a
MAX98357A on the header (VIN 2, GND 39, BCLK 27, LRC 28, DIN 37) and the boot
add-on `deploy/overlays/weather-clock-max98357a.dts` (`armbian-add-overlay`,
then reboot). Pin 37 is the monitor-io screen's D4, so that wire moves to pin
32 and `"d4": "PG8"` goes in `/etc/weather-clock.json` first. It plays as
Sound Card, and never above 75%: a full-volume steady tone browned out the
board and heated the transducer.

**Sound Tester.** The Sound tab's Sound Tester plays short test sounds on the
clock to find where the speaker in its case is loudest: one tone, a sweep from
one pitch to another, or Step Through, a beep at each of up to 16 pitches with
the one playing lit on the page (tap one to hear it again). Sine, square,
sawtooth or triangle waves, each held to a sine's power at the same volume, so
the loudest wave is the best match for the speaker rather than the one drawing
most from the amp; volume in 1% steps; steady or in bursts. No test sound has
more than 3 seconds of tone, and the amp's 75% cap still applies. The amp's
gain is wiring, not software, and the card lists it: GAIN unconnected 9 dB, to
GND 12 dB, 100k to GND 15 dB, to VIN 6 dB, 100k to VIN 3 dB.

**Amp Switch Pin.** The MAX98357A's SD pin wired to a free header pin (pin 12,
PD14, on the owner's clock) lets the clock switch the amp off between sounds.
Without it the amp plays 2 to 3 seconds of static after every sound, because
the audio driver keeps its clocks running for 5 seconds afterwards, and pops
if they stop sooner. With it, each sound starts on silence with the amp off,
the amp comes on, and it goes off again before the clocks stop. Speaker card,
Amp Switch Pin, shown when Plays Through is the sound card.

**Speaker Tuning.** Small speakers buzz or rattle on a few notes: the cone
flaps on low notes it cannot play, and some part of the speaker shakes at a
pitch or two of its own. The Sound tab's Speaker Tuning card fixes both before
the sound reaches the amp, for every sound on the speaker amp or a USB sound
card (a buzzer on a pin plays square waves and cannot be tuned):

- **Low Cut** (Off, 150, 250, 400, 600, 800, 1,000 or 1,200 Hz) takes away the low notes. This is
  the single biggest fix for a small speaker.
- **Bass** and **Treble** raise or lower each end by up to 12 dB.
- **Rattle Cuts** are narrow dips at the pitches that buzz, each with how deep
  and how wide, and a play button to hear that pitch with the cut.
- **Rattle Guard** (Off, Light, Strong) holds back the loudest moments of a
  sound, the ones most likely to rattle.
- **Find the Rattle** plays tones a third of an octave apart, 100 Hz to 8 kHz,
  at the clock's volume and without tuning. Answer Clean or Buzzes for each.
  It then plays closer pitches, a twelfth of an octave apart, around each one
  that buzzed, and offers a cut at the exact spot, or a Low Cut when the
  buzzing is all below 300 Hz or runs from the lowest tone up.
- **Play Before** and **Play After** play one sound without and with the
  tuning on screen, saved or not.

A tuned sound is never louder at its peak than the same sound untuned, so a
boost cannot clip or draw more from the amp than the volume allows. The
filters are pure Python (no numpy on the box): a 3-second sound tunes in about
0.8 s on the Orange Pi One and the 8-second siren in about 2 s, so the clock
tunes the alarm and alert sounds ahead of time whenever they or the tuning
change, and remembers the last few it played. The Sound Tester always plays
untuned, to hear the speaker as it is.

**Restarts and shutdowns say so on the screen.** Updating, Restarting, or
Shut Down / Safe to Unplug stays up while the clock is away, and Starting Up
shows as soon as it runs, before the network or the time.

**Hourly chime.** On the Sound tab: One Sound plays the chime sound on the
hour, Count the Hours plays it once for each hour (three times at 3
o'clock), and Say the Hour says it out loud. Chime Hours keeps it quiet
outside the hours you pick, and it never chimes over an alarm, a snooze or
the timer. Two sounds were made for it, Bell and Ding Dong, both pitched
above 1,000 Hz, where small speakers stay clean.

**The talking clock.** Say the Time, from a button (any of the three can be
set to it) or the Talking Clock card, says the time, the temperature and how
it feels, the sky, today's forecast high and rain chance, and any warning in
force. Say the Alert, on the Weather Alert Sound card, reads a new alert out
after its sound: "Tornado Warning, until 4:45 PM." Talking needs the speaker
amp or a USB sound card: a piezo on a pin cannot talk.

The voice is **Roger**, a natural voice recorded from
[ElevenLabs](https://elevenlabs.io) and kept on the clock, so it needs no
internet and no account. Each sentence is stitched from recorded pieces:
every hour and minute, every temperature from -30 to 120, the sky, the rain
chance, and the National Weather Service's alert names
(`weatherclock/voicebank.py` lists them). **Built-In** (eSpeak NG, installed
by an update) can say anything but sounds like a machine; it also fills in
any piece Roger has no recording of, such as a rare alert name.

To record a voice again, or a new piece added to the list (it records only
what is missing): `ELEVENLABS_API_KEY=... python3 tools/record_voice.py
roger`. What ElevenLabs sent is kept in `.voice-raw/`, so
`python3 tools/record_voice.py roger --retidy` changes the trimming without
recording again.

## Messages and reminders

**A message on the clock.** On the Screen tab, type up to 64 characters and
pick how long (10 minutes to a day, or until cleared). It shows for a few
seconds at once, then takes its turn with the other screens. It is kept
through a restart. Home Assistant can send one too.

**Reminders and countdowns.** Up to 20, on the Screen tab:

| Kind | Shows |
|---|---|
| Birthday | Happy Birthday over the name, on the day |
| Every Year | The name over Today |
| Once | A countdown: Vacation over In 5 Days, then Today |
| Every Week | Trash day and the like: the name over Today |

Show From starts one showing up to 30 days ahead ("Tomorrow", "In 3 Days"). A
weekly one shows at most the evening before, from 5 PM. February 29 waits
for a leap year.

## Trend arrows

On the Weather tab, Trend Arrows puts an up or down arrow beside the
temperature when it has moved 1.5°F or more in the last hour, and beside the
pressure when it is rising or falling (a sideways arrow when steady), in
place of the word. The temperature's trend comes from the readings the clock
keeps, so it starts after the clock has been running an hour.

## Phone notifications

Install the free [ntfy](https://ntfy.sh) app, subscribe to a topic (a long
name only you know, like `wxclock-k7f2q9`), and type the same topic on the
Network tab. The clock can send:

- new weather alerts (warnings, watches or every alert, once each; the
  alerts already in force when it starts are not news)
- an unexpected restart: it lost power, or its program stopped by itself
- a Wi-Fi reset, when the watchdog had to unplug and replug the adapter

Anyone who knows the topic can read what is sent, so do not use a short or
common word. Server stays empty for ntfy.sh, or names a server of your own.
Send a Test checks it end to end.

## Home Assistant

Turn on Home Assistant on the Network tab with your MQTT broker's address
(the Mosquitto add-on, usually your Home Assistant's own address, port 1883)
and a user name and password, and the clock appears under Settings, Devices
by itself, through MQTT discovery. It shows the temperature, humidity, wind,
pressure, the loudest alert, the Wi-Fi signal and the next alarm, and gives
Home Assistant a Message box, the backlight color, a Say the Time button and
an Alarm switch. The password is kept on the clock, never shown again and
left out of backups. The clock speaks MQTT itself, so nothing extra is
installed, and a broker that is down never reaches the screen.

## Health

The System tab's Health card shows when the clock last started and how the
time before ended: stopped for an update or a restart, the clock program
stopping by itself, or a power cut (with when the clock was last heard
from, to within five minutes), and how many of the last ten starts were
unexpected. It also shows the processor's temperature, the memory card's and
memory's free space, and how many times the Wi-Fi watchdog has reset the
adapter since the last start. A small heartbeat is written to the card every
five minutes for this, which an SD card does not notice.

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

**Keep the time with no internet: add a clock module.** A DS3231 module
(sold as ZS-042 or HW-084, a few dollars) with a CR2032 coin cell keeps the
time through power cuts. Four female-to-female jumper wires from its 6-pin
side to the Orange Pi's 40-pin header (pin 1 has the arrow):

| Module | Header pin |
|---|---|
| VCC | 1 (3.3 V) |
| SDA | 3 |
| SCL | 5 |
| GND | 25 (or 14, 20, 30, 34, 39: any ground the screen's cable leaves free) |

Never pins 2 or 4: those are 5 V, and the module's charging circuit would
then charge a CR2032, which must never be charged. On 3.3 V it cannot.

Installing turns on the header's I2C for it; reboot once after the first
install. The clock reads the module at boot and saves the internet's time to
it every hour. A new module holds no time until the internet has answered
once.

**Checking on it.** The settings page's System card shows the module's line:
found, its temperature (the DS3231 has its own sensor), whether its battery
kept the time through the last power cut, and how far off it was when the
internet answered. The chip measures no battery voltage; what it can say is
that it stopped (it lost power with no working battery), which the kernel's
driver reports by refusing to give the time. The board's own clock chip has
no battery and starts at 1970 after a power cut, which is how a power cut is
told from a reboot: only surviving a power cut proves the battery good. The
hourly save also reads the DS3231's control byte straight off the bus (a read
beside the driver, like `i2cget -f`) to catch a module set to stop on battery
(its EOSC bit). A screen joins the rotation for **Clock Board / Not Found**
(once a module has been seen), **Clock Battery / Dead, Replace It** or
**Clock Board / Stops on Battery**; Screen tab, What It Shows, Clock Board
Warnings turns it off. What it remembers is in
`/var/lib/weather-clock/clock-board.json`.

## More alarms, the timer, and a backup

**Alarms 2 and 3.** The Sound tab has two more alarm cards, each with its own
time, days and sound (Same as Alarm 1 by default); how long it rings, snooze,
the wake light and the alarm screens are shared. Holding the button (set to
Alarm On/Off) turns every alarm off and remembers which were on; the next
hold puts back the same ones. A bell sits in the top line's right corner
while any alarm is set, where that corner is free (Alarm Screens card, Bell
When an Alarm Is Set).

**Timer.** The Sound tab's Timer card starts a countdown (quick picks or any
minutes) and cancels it. While it runs the clock shows the time of day above
and the time left below, beside an hourglass; a weather warning still comes
first. At zero it rings for a minute with "Time's Up", and any button stops
it. Set the extra button's press or hold to Timer Start/Stop to start one at
the clock, for the Button Starts minutes.

**Backup.** System tab, Backup: Download Backup saves every changed setting
(wording, pictures, colors, alarms and the rest) as one file, and Restore
From a Backup puts them back, here or on another clock. The WeatherLink.com
key and secret are left out of the file.

## Your own words, or another language

The settings page's **Language** tab lists every phrase the screen shows,
grouped by screen (days and months, readings, the alarm, the button, the
Network screen and so on), each with a box. Type over a phrase to reword it;
an empty box keeps the original. Words in curly brackets, like `{time}`, are
where the clock puts a value, and may be moved anywhere in the phrase or left
out, but not renamed. The count beside each box is the phrase's length with a
sample value against the screen's 16 characters, and it says **Shows ?** for
a character the screen does not have: its character set has no accented
letters.

A preview at the top of the tab draws the phrase being typed as the clock
shows it, with sample values and its pictures.

**Export Language File** downloads only the phrases changed, with the
language's name, as `weather-clock-words-<name>.json`; **Import Language
File** loads one into the boxes (press Save to use it). Alert names such as
Tornado Warning come from the weather service and are not on the list.

**Pictures.** The same tab's Pictures card shows every picture the screen
draws: the alarm's bell, z, sun and power, the Network screen's Wi-Fi halves
and plug, the eight weather pictures, and a few to use in phrases (heart,
smile, arrows, drop, home, check, star). Click one to change its 5 by 8 dots,
or **New Picture** to make your own (a name of lowercase letters and digits);
**Show on Clock** puts it on the screen for 10 seconds. Changing a built-in
changes it everywhere it shows. Put any picture into a phrase as `{name}`,
or with the Insert a Picture buttons. The screen holds 8 pictures at a time
and a screen's own (the big digits, the weather pictures, the alarm's bell)
take some, so a phrase's picture takes a slot the two lines are not using;
with none free it shows as a blank. Language files carry your pictures too.
The animated sound waves, the signal bars and the big digits are drawn by
the clock and are not on the card.

## Network cable plugged in late

The Orange Pi One's network port cannot start with no cable in, and Linux
does not try again, so a box started before its cable was plugged in used to
stay offline until it was power cycled. The clock now tries again every few
seconds until the cable is in.

## Wi-Fi

The Orange Pi One has no Wi-Fi of its own, but a small USB Wi-Fi adapter works.
Tested: an RTL8188EUS "nano" adapter (USB ID `0bda:8179`) in the full-size USB
port. Most adapters with a driver built into Linux will work the same way.

1. Plug in the adapter and the network cable, and open the settings page.
2. Under **Wi-Fi**, pick your network, type its password, and press **Connect**.
   For a network that doesn't broadcast its name, pick **Other network** and
   type the name.
3. The line under **Wi-Fi** says when it is connected and gives its address.
   Unplug the cable after that.

The clock names itself `wxclock-XXXXXX.local`, from the last six characters of
the board's serial number, so `http://wxclock-XXXXXX.local` opens the settings
page whichever way it is connected. A name you set yourself is kept.

With both plugged in, the clock uses the cable. The password is saved only as
its WPA key, in `/etc/weather-clock-wifi.json`, which only root can read.

If Wi-Fi stays down for 3 minutes, the clock unplugs and replugs the adapter
in software, the same as pulling it out and pushing it back in, and tries again
every 15 minutes while it stays down. The screen says **Wi-Fi Reset** when it
does, and the **Wi-Fi** line on the settings page counts the resets. Small
USB adapters can stop hearing any network after the router drops them, and
this brings them back. It never happens while the cable is in, or when the
network turned down the password.

If the adapter disappears altogether, the clock restarts its USB connection
after 30 seconds (again every 5 minutes), which finds whatever is plugged in.
If it is still missing after 10 minutes, the whole clock restarts, at most
once every 6 hours, so a clock with its adapter pulled out does not keep
restarting.

The clock can't make its own setup network yet, so the first setup needs the
cable. That needs an adapter whose driver supports access-point mode, and the
RTL8188EUS adapter's driver does not.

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
