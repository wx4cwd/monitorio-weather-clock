# The SerLCD's firmware, with two commands that save nothing

SparkFun's SerLCD runs its own firmware, OpenLCD (MIT licensed,
github.com/sparkfun/OpenLCD). Every backlight and custom character command
in it saves to the chip's EEPROM, rated for about 100,000 writes, so the clock
holds the backlight steady and saves characters sparingly on a stock screen
(see `weatherclock/serlcd.py`).

`openlcd-weather-clock.patch` adds two commands that change only what is
showing:

| Bytes | What it does |
|---|---|
| `0x7C 0x3A` *r g b* | The backlight color, 0-255 each, not saved |
| `0x7C 0x3B` *n* + 8 rows | Custom character *n* (0-7), not saved, and no restart of the screen |

Everything else is unchanged, so the screen still starts in the last color
saved the ordinary way. With it loaded, set `"fast": true` in the `serlcd`
part of `/etc/weather-clock.json` and every backlight effect works.

The patch is against OpenLCD v1.4 (commit 88bf6f6, February 2020) and adds
182 bytes. It compiles (checked December 2026 with `arduino-cli`) but has not
yet run on a screen.

## Loading it

You need a 3.3 V USB-to-serial adapter that brings out **DTR**: SparkFun's
FTDI Basic 3.3V (DEV-09873) plugs straight onto the screen's 6-pin header;
any FTDI-style one works with its jumper on 3.3 V. Never 5 V on the header's
`+` pin: it is the ATmega's own supply.

1. Download OpenLCD from GitHub and apply the patch from its top folder:
   `patch -p1 < openlcd-weather-clock.patch`
2. In the Arduino IDE, add SparkFun's board package (SparkFun AVR Boards) and
   choose **SparkFun SerLCD** as the board: it runs at 11.0592 MHz.
3. Add the SoftPWM and LiquidCrystalFast libraries (SparkFun's hookup guide
   links both).
4. Plug the adapter in, `-` to GND and `R` to DTR, open
   `firmware/OpenLCD/OpenLCD.ino` and press Upload.

Saved settings (address, contrast, colors) survive an upload. If an upload
ever goes wrong, the bootloader takes another, and an AVR programmer on the
header's SDI, SDO, SCK and RST pins can put the bootloader back.
