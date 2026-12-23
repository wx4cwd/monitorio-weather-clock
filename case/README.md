# A case for the weather clock

A 3D-printed desk case for a monitor-io box turned weather clock. It holds:

- the Orange Pi One;
- the monitor-io 16x2 screen (Winstar WH1602B-CFH-JT#, RGB backlight);
- a ZS-042 / HW-84 DS3231 clock module;
- a speaker: an Adafruit 1785 surface transducer on the lid and an Adafruit MAX98357A
  I2S amp board;
- optionally, a 16 mm push button (Adafruit 1505) on the lid.

The original monitor-io case covers every port. This one leaves all of them open:

| Where | Ports |
|---|---|
| Back | micro USB, HDMI, microSD, DC barrel jack (power in) |
| Right side | Ethernet, USB-A |

The microSD card comes out through the back without opening the case: there is a scoop
in the wall for your fingernail.

The Pi's power button is inside, but a 3 mm hole low on the left side, near the back, lines
up with it. Push a paperclip or a 2 mm hex key straight in, about 30 mm. A ring inside
guides it onto the button. The clock uses that button too: a short press does the clock's
button action (snooze, next screen), and holding it for 5 seconds shuts the clock down.

![Front](previews/front.png)
![Back, with the ports](previews/back.png)
![Left side, with the power button hole](previews/left.png)
![Opened up](previews/exploded.png)

## Power

Power goes in the **barrel jack**: 5 V, at least 2 A, 4.0 x 1.7 mm, centre positive. The
micro USB port does not power the board. Orange Pi's user manual says it "cannot be used
as power input".

## Files

| File | What it is |
|---|---|
| `weather_clock_case.scad` | OpenSCAD source. Every size is a setting at the top, and the Customizer lists them all. |
| `stl/tray.stl` | The bottom: floor, the Pi's and the amp's standoffs, the clock module's clip. Prints as it lies. |
| `stl/shell.stl` | The top: walls, screen face and top. Already flipped upside down for printing. |
| `stl/shell_button.stl` | The same top with a hole for the 16 mm button. Print this one instead of `shell.stl` if you want the button. |
| `stl/fit_test.stl` | Only the back and right walls with the Pi's standoffs. **Print this first.** |
| `previews/` | The pictures on this page. `section.png` is a cut down the middle, `clip.png` the clock module's clip, `wifi.png` the Wi-Fi dongle, `speaker.png` the lid from underneath, with the transducer, `button.png` the button. |

## Print the fit test first

Orange Pi never published a dimensioned drawing of the One, so the hole and port positions
were scaled from Orange Pi's own photos. They are good to about 1 mm, and the openings
have extra room for that.

The fit test takes under an hour. To check it:

1. Screw the Pi onto its four standoffs.
2. Plug in a cable at every port.

If anything is off, measure it, change the matching setting in the `.scad` file, and print
the fit test again. The settings to look at are `pi_holes`, `back_ports`, `side_ports`,
`side_gap` and `back_gap`.

The screen's numbers come from Winstar's own drawing and need no test.

## Print settings

These are for a Bambu Lab printer with a 0.4 mm nozzle:

- **Filament: PETG.** The H3 chip runs warm, and PLA can soften in a closed box.
- 0.2 mm layers, 3 walls, 15-20 % infill.
- **No supports**, on either part.
- The shell prints upside down, standing on its top, as the STL is laid out.
- The speaker panel on the lid's left half is 1.6 mm thick, the rest of the lid 2.5. It
  prints first, flat on the bed, and needs nothing special.
- The screen window's edges are bevelled at 45 degrees. Its bottom edge prints as a 66 mm
  bridge; Bambu Studio's default bridge settings handle it.

## Hardware

| Qty | Part | For |
|---|---|---|
| 4 | M2.5 x 6 pan or socket head | Pi to its standoffs |
| 4 | M2 x 6 pan or socket head | screen to its posts |
| 3 | #4 x 3/8" flat head (or M2.5 x 10 countersunk) | shell to tray, from underneath |
| 4 | rubber bumpers, about 8 mm across and 2 mm tall (3M SJ5302 or similar) | feet |
| 1 | Adafruit 1785 surface transducer, 26 mm | speaker, stuck under the lid |
| 1 | Adafruit MAX98357A I2S amp (product 3006, or a clone of the same size) | drives the transducer |
| 2 | M2.5 x 5 pan head | amp to its standoffs |
| 5 | jumper wires, female end | amp to the 40-pin header |
| 1 | Adafruit 1505 16 mm momentary button (optional) | in `shell_button.stl` only |

Every screw cuts its own thread in the plastic, so no heat-set inserts are needed. Don't
overtighten them.

## Putting it together

1. **Screen into the shell.** Set the screen face down onto its four posts, with its pin
   row at the top, then fit the four M2 screws. Leave its wires on.
2. **Pi into the tray.** Fit the microSD first if you like. Put the Pi on its standoffs,
   ports to the back and right, then fit the four M2.5 screws.
3. **Clock module into its clip.** It goes battery side up, with its angled pins toward
   the front. Set it between the four corner stops and press down until the four fingers
   click over its edges. To take it out, ease the two fingers at one end outward.
4. **Wire it.** The clock module's jumpers go on the 40-pin header:

   | Clock module | Header pin |
   |---|---|
   | VCC | 1 |
   | SDA | 3 |
   | SCL | 5 |
   | GND | 25 |

   Then plug the screen's wires back on the header where they were, except its D4 wire:
   that one now goes on pin 32, because the amp uses pin 37. Pin 1 is at the end
   of the header nearest the clock module.
5. **Speaker.** See [Speaker](#speaker) below: the amp screws to the floor in front of
   the Pi, and the transducer sticks under the lid.
6. **Close it.** Fold the spare wire into the space above the board, then lower the shell
   straight down. Its notches drop over the ports, and the tab in the back right corner
   clicks into the tray.
7. **Screw it shut.** Turn it over and fit the three flat head screws. Stick the four
   bumpers in their pockets.

To open it again, take out the three screws, then put a small flat screwdriver under the
tab at the back right corner and ease it outward as you lift the shell.

## Wi-Fi

The Orange Pi One has no Wi-Fi of its own. A **USB nano dongle** in the USB-A port on the
right side is the simple way, and it stays plugged in with the case closed. The port's lip
sits about at the outside of the wall, so the dongle's body sticks out of the side, about
15-20 mm for the usual nano kind (an RTL8188EUS one is about 15 x 7 mm across).

The opening at that port is 8.5 mm wide and 16.5 mm tall, so a body up to about 8 x 16 mm
goes through it even if the port sits a little deeper than estimated. For a bigger dongle,
measure its body and change `dongle` at the top of the `.scad` file.

![The dongle on the right side](previews/wifi.png)

A Wi-Fi module inside the case would still need one of the board's two USB ports: USB-A,
or micro USB with an OTG adapter. That closes off a port again, and the signal gets no
better behind the board's metal ports.

## Speaker

The transducer has no cone. Stuck to the inside of the lid, it shakes the lid, and the lid
makes the sound. The lid's left half is thinner there (1.6 mm, against 2.5 elsewhere) and
has no ribs, so it can flex. The chip vents right beside it let the sound inside the case
out too.

![The lid from underneath: the thin panel, its three guides and the transducer](previews/speaker.png)

The amp is the purple board in front of the Pi in the opened-up picture at the top.

**Transducer.** Solder two wires to its tabs first: the current version comes without
wires. Then peel the tape and press its flat 26 mm face onto the thin panel, between the
three short curved guides. Press hard for a few seconds. For a permanent fix, its maker
suggests glue instead of the tape. Keep anything else off the panel: it damps the sound.

**Amp.** The MAX98357A screws to two short standoffs on the floor in front of the Pi,
under the right half of the 40-pin header, where pins 27 to 39 are. Its speaker end (the
two holes) goes toward the screen and its row of seven pins toward the Pi. There is only
about 5 mm of room above the board's front edge, under the back of the screen, so leave
the terminal block and the header strip off and solder wires straight on:

- the transducer's two wires to the **+** and **-** pads beside the holes;
- jumper wires with a female end on the other end to the pin row, so they go straight up
  to the header.

Then fit the two M2.5 x 5 screws. Longer screws come out through the floor.

| Amp | Header pin |
|---|---|
| VIN | 2 (5 V) |
| GND | 39 |
| BCLK | 27 |
| LRC | 28 |
| DIN | 37 |
| GAIN, SD | not connected |
| + and - | the transducer's two wires |

The MAX98357A has no volume knob: the clock sets the volume in software. With GAIN left
unconnected it runs at 9 dB of gain.

## Optional button

`shell_button.stl` has a hole for Adafruit's 16 mm panel mount button (product 1505)
through the lid at the back right, behind the chip vents. The hole is round with one flat
side, so the button can't turn. The vents under its nut are a little shorter to leave it
a flat spot. Push the button up through the hole from inside, then screw its nut on from
inside.

It needs about 22 mm below the lid for its body, tabs and wires, so it sits over the
Pi's HDMI port, where nothing below it is that tall. Wire its two tabs to header pins 19
and 20 (20 is a ground); the clock uses it for snooze and alarm on/off.

To have the hole somewhere else, change `btn_at` in the
`.scad` file, and the checks there tell you if it hits anything.

![The optional button](previews/button.png)

## Where the numbers come from

- **Orange Pi One:**
  - 69 x 48 mm and the power wording: Orange Pi's product page and its user manual, v3.2.
  - Hole and port positions: scaled from Orange Pi's official top-view photos.
- **Screen:** Winstar's WH1602B-CFH-JT# specification, page 9:
  - board 80 x 36;
  - frame 71.2 x 25.2;
  - viewing area 66 x 16;
  - four 2.5 mm holes, 75 x 31 apart;
  - frame 8.6 mm deep on that sheet, 8.9 mm on later drawings (the posts suit both).
- **Clock module:** 38 x 22 mm, the size sellers give. Measure yours and change
  `rtc_size` if it differs.
- **Transducer:** its datasheet, linked from Adafruit's page for product 1785: 26 mm
  across and 12.5 mm tall, with an 18 mm step on one face.
- **Amp:** 19.4 x 17.8 x 3.0 mm from Adafruit's page for product 3006; the two holes,
  0.5 inch apart and 0.1 inch in from the edges, from the fab print in its guide.
- **Button:** Adafruit's drawing for product 1505: M16 x 1 thread, a 16 mm hole with a flat
  15 mm across, 13 mm of body behind the panel and 5.3 mm solder tabs.
- **Power button:** 8.2 mm from the board's port edge, scaled from the same photos as
  the ports. If the paperclip misses it, change `power_at` and print the shell again.
