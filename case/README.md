# A case for the weather clock

A 3D-printed desk case for a monitor-io box turned weather clock. It holds:

- the Orange Pi One;
- the monitor-io 16x2 screen (Winstar WH1602B-CFH-JT#, RGB backlight);
- a ZS-042 / HW-84 DS3231 clock module.

The original monitor-io case covers every port. This one leaves all of them open:

| Where | Ports |
|---|---|
| Back | micro USB, HDMI, microSD, DC barrel jack (power in) |
| Right side | Ethernet, USB-A |

The microSD card comes out through the back without opening the case: there is a scoop
in the wall for your fingernail.

The Pi's power button is inside, but a 3 mm hole low on the left side, near the back, lines
up with it. Push a paperclip or a 2 mm hex key straight in, about 30 mm. A ring inside
guides it onto the button.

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
| `stl/tray.stl` | The bottom: floor, the Pi's standoffs, the clock module's clip. Prints as it lies. |
| `stl/shell.stl` | The top: walls, screen face and top. Already flipped upside down for printing. |
| `stl/fit_test.stl` | Only the back and right walls with the Pi's standoffs. **Print this first.** |
| `previews/` | The pictures on this page. `section.png` is a cut down the middle, `clip.png` the clock module's clip, `wifi.png` the Wi-Fi dongle. |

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
- The screen window's edges are bevelled at 45 degrees. Its bottom edge prints as a 66 mm
  bridge; Bambu Studio's default bridge settings handle it.

## Hardware

| Qty | Part | For |
|---|---|---|
| 4 | M2.5 x 6 pan or socket head | Pi to its standoffs |
| 4 | M2 x 6 pan or socket head | screen to its posts |
| 3 | #4 x 3/8" flat head (or M2.5 x 10 countersunk) | shell to tray, from underneath |
| 4 | rubber bumpers, about 8 mm across and 2 mm tall (3M SJ5302 or similar) | feet |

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

   Then plug the screen's wires back on the header where they were. Pin 1 is at the end
   of the header nearest the clock module.
5. **Close it.** Fold the spare wire into the space above the board, then lower the shell
   straight down. Its notches drop over the ports, and the tab in the back right corner
   clicks into the tray.
6. **Screw it shut.** Turn it over and fit the three flat head screws. Stick the four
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
- **Power button:** 8.2 mm from the board's port edge, scaled from the same photos as
  the ports. If the paperclip misses it, change `power_at` and print the shell again.
