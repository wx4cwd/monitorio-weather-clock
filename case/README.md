# A case for the weather clock

A 3D-printed desk case for a monitor-io box turned weather clock. It holds:

- the Orange Pi One;
- a 16x2 screen with an RGB backlight (Adafruit 398, black text on a colour backlight), or
  a SparkFun 20x4 SerLCD in a wider version of the case (see
  [The 20x4 SerLCD version](#the-20x4-serlcd-version));
- a ZS-042 / HW-84 DS3231 clock module;
- a speaker: the 8 ohm speaker out of a Ring Chime (2nd gen), sealed in under the lid, and
  an Adafruit MAX98357A I2S amp board;
- optionally, a 16 mm push button (Adafruit 1505) on the lid.

The original monitor-io case covers every port. This one leaves them open:

| Where | Ports |
|---|---|
| Back | HDMI, microSD, DC barrel jack (power in) |
| Right side | Ethernet, USB-A |

The micro USB is closed off: it can't power the board, and the clock doesn't use it. Set
`otg_open = true` in the `.scad` file to open it again.

The microSD card comes out through the back without opening the case: push it in and it
clicks and pops out.

The Pi's power button is inside, but a flat printed button stands out of a slot low on the
left side, near the back, and pushes it. Inside, the button is a bar that runs about 30 mm
to the Pi, through a fork that hangs from the lid. Its wider middle keeps it from falling
out, and stops it pressing the Pi's button too hard. The clock uses that button too: a short press does the clock's
button action (snooze, next screen), and holding it for 5 seconds shuts the clock down.

![The flat power button inside, with the shell cut away above it](previews/power_key.png)

`power_key = "hole"` in the `.scad` file gives the older round hole for a paperclip instead.

![Front](previews/front.png)
![Back, with the ports](previews/back.png)
![Left side, with the power button](previews/left.png)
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
| `stl/power_key.stl` | The flat power button, about 5 minutes. Prints lying flat. |
| `stl/fit_test.stl` | Only the back and right walls with the Pi's standoffs. **Print this first.** |
| `stl/speaker_cap.stl` | The cap that screws on behind the speaker and seals about 10 cm³ of air behind it. Prints on its flat open face. |
| `stl/speaker_cap_small.stl` | The shallow cap instead, about 4 cm³, with no well. |
| `stl/speaker_test.stl` | A square of the lid with only the speaker's holder on it, about 20 minutes. Print it with the cap to try the speaker's fit before the shell. |
| `stl/*_serlcd.stl` | The SerLCD version: `tray_serlcd`, `shell_serlcd` (or `shell_button_serlcd`), `power_key_serlcd`, `speaker_cap_serlcd` (about 20 cm³) or `speaker_cap_small_serlcd`. It shares `fit_test.stl` and `speaker_test.stl`. |
| `screw_guide.pdf` | Which screw goes where, with pictures: a page to print and keep by the bench. |
| `previews/` | The pictures on this page. `section.png` is a cut through the speaker, `clip.png` the clock module's clip, `clock_led.png` where its LED hole is, `wifi.png` the Wi-Fi dongle, `speaker.png` the lid from underneath with the speaker, `speaker_test.png` the test piece, `speaker_cap.png` the speaker's cap, `button.png` the button. |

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

The screen's numbers come from Adafruit's own drawing and need no test. Solder its header
on the row of 18 pins along the top edge (pin 1 at the left, seen from the front), not
the row along the bottom: the case leaves room for the wires at the top.

## The 20x4 SerLCD version

There is a second version of the case for SparkFun's 20x4 SerLCD (RGB backlight, Qwiic,
LCD-16398). Set `screen = "serlcd2004"` at the top of the `.scad` file to switch to it. The
16x2 version stays exactly as it was.

![The SerLCD version, with the speaker on the face](previews/front_serlcd.png)

**It's bigger: 149 mm wide, 95 deep and 70 tall** (the 16x2 one is 105 x 95 x 47). The
screen's board is 98 x 60 mm, and the speaker moves out of the lid onto the face, beside it.

**The speaker.** It sits on the face, left of the screen, facing you, behind its own round
grille. Its centre is 73 mm left of the middle, 45 mm up the face. The ring that holds it,
the 1.5 mm clamp on its rim and the 1 mm squeeze on its foam are the same as the tested
ones, so `speaker_test.stl` tests this fit too. Only two things are different:
- its two screws sit above and below it, not on the diagonal, so the case is no wider for
  them;
- the cap's well is the whole cap, going straight back behind the speaker.

The cap seals about **20 cm³** of air (`back_volume_face`; 19.9 measured in the model), twice
the lid version's, for a fuller sound. Anything from 0 (`speaker_cap_small_serlcd.stl`,
about 4 cm³) to about 24 fits. Past that, the cap gets too near the clock module. The cap reaches
30 mm back from the face, clear of the screen and everything under it.

Fit it the same way as the lid version: with the shell upside down, drop the speaker into
the ring on the inside of the face, foam first, and screw the cap on. Feed the wires out
through the small hole in its side, which faces the amp, and seal the hole with hot glue.
The wires need to be about 20 cm to reach the amp.

![Inside the shell: the speaker's cap behind the face, left of the screen](previews/inside_serlcd.png)
![A cut through the speaker: the cap goes straight back from the face](previews/section_serlcd.png)
![The SerLCD version's speaker cap](previews/speaker_cap_serlcd.png)

**The screen's sizes** come from SparkFun's dimension drawing for the 20x4 Qwiic version:
- the board: 3.850 x 2.370 in (97.8 x 60.2 mm);
- four 0.1 in holes, 0.1 in from each edge (92.7 x 55.1 apart);
- the LCD's frame: 87.6 x 42.4, centred;
- the header row along the top edge;
- the Qwiic socket.

The overall depth, 15.32 mm, is from SparkFun's product page. Two numbers aren't published:
**check them with calipers before printing.**

| Setting | Now | What to measure |
|---|---|---|
| `sl_bezel` | 10.0 | front of the LCD's frame to the front of the board. The posts hold the frame this far behind the face. Set high, so the frame never presses on the window |
| `sl_va`, `sl_va_at` | 83.6 x 38.4, 7.1 in, 10.9 down | the window. It's the frame less 2 mm all round. Measure the lit glass and set it if you want a tighter window |

The holes are for 2-56 screws. The same M2 x 6 screws as the 16x2's go through them and
tap into the posts. SparkFun says boards vary a little. The window is generous, and the
posts' holes are 2.54 mm, so there's room either way.

**Qwiic and wires.** The Qwiic socket is on the back of the board, near the top edge,
right-angled: its plug goes in from the right, seen from the front. The case leaves room
behind it for the plug and for the cable to leave flat toward the Pi. A Qwiic-to-female
jumper cable (100 mm or longer) goes to the 40-pin header:

| SerLCD (Qwiic) | Header pin |
|---|---|
| 3.3 V (red) | 1 |
| GND (black) | 6 |
| SDA (blue) | 3 |
| SCL (yellow) | 5 |

The clock module uses pins 1, 3 and 5 too: both are on the same I2C bus, so those wires
have to share the pins. No contrast pot, no backlight wires.

**Firmware updates.** The 6-pin programming header is the left end of the pin row along
the top edge, seen from the front. Solder a straight 6-pin header there, pins pointing back.
With the case open (the shell lifted off), a USB serial adapter plugs straight onto it from
behind. The case keeps a 20 mm wide, 30 mm deep space behind it clear.

**Other changes in this version:**
- the amp sits 2.5 mm further back, because the deeper screen hangs lower over it;
- the clock module moves to the new left wall, about 44 mm further from the Pi: its
  jumpers have to reach the header (4 inch ones do);
- the flat power button is longer (77 mm), and a thin web stiffens its fork;
- with the shell upside down to print, the speaker's ring and its two screw posts stick out
  of the face sideways, so let the slicer support them as well as the window.

`screw_guide.pdf` shows the 16x2 version, but the screws are the same: one more pair for
the speaker's cap, into its posts on the face.

![The SerLCD version opened up](previews/exploded_serlcd.png)

## Print settings

These are for a Bambu Lab printer with a 0.4 mm nozzle:

- **Filament: PETG.** The H3 chip runs warm, and PLA can soften in a closed box.
- 0.2 mm layers, 3 walls, 15-20 % infill.
- **Supports on the shell, for the screen window only.** The window goes straight through
  the wall, with a small chamfer outside. Upside down its bottom edge is a 66 mm ceiling, so
  turn on supports in Bambu Studio and let it support that edge (tree supports, or paint
  them on just there). The tray needs none.
- The shell prints upside down, standing on its top, as the STL is laid out.
- The speaker's holder under the lid is a plain ring and two posts, with no overhangs.

## Hardware

| Qty | Part | For |
|---|---|---|
| 3 | M2 x 6 pan or socket head | Pi to its standoffs |
| 4 | M2 x 6 pan or socket head | screen to its posts |
| 4 | M2 x 12 pan or socket head | shell to tray, from underneath: three into the shell's pillars, one up through the Pi's back right corner |
| 4 | rubber bumpers, about 8 mm across and 2 mm tall (3M SJ5302 or similar) | feet, stuck on the flat floor |
| 1 | The speaker from a Ring Chime (2nd gen): 8 ohm, 35.75 mm, with a foam ring on its front | speaker, under the lid |
| 2 | M2 x 6 pan or socket head screws | the speaker's cap (self tapping) |
| 1 | Adafruit MAX98357A I2S amp (product 3006, or a clone of the same size) | drives the speaker |
| 2 | M2 x 4 pan head | amp to its standoffs |
| 5 | jumper wires, female end | amp to the 40-pin header |
| 1 | Adafruit 1505 16 mm momentary button (optional) | in `shell_button.stl` only |

Every screw cuts its own thread in the plastic, so no heat-set inserts are needed. Don't
overtighten them. They're all M2; to use M2.5 instead, set `board_tap` to 2.1, `base_clear`
to 2.9 and `base_head` to [5.1, 2.7].

## Putting it together

1. **Screen into the shell.** Pull the supports out of the window first. Set the screen
   face down onto its four posts, with its pin row at the top, then fit the four M2 screws.
   Leave its wires on. Then the power button: with the shell still upside down, put the
   bar's narrow end out through the slot in the left wall from inside, and press its other
   end into the fork near the middle until it clicks.
2. **Pi into the tray.** Fit the microSD first if you like. Put the Pi on its standoffs,
   ports to the back and right, then fit three M2 x 6 screws. Leave the back right corner's
   hole empty: the long screw goes there in step 7.
3. **Clock module into its clip.** It goes battery side up, with its 4-pin end (the wires)
   toward the front. The 6-pin end goes toward the back, with its angled header taken off,
   so the power button's bar passes over it. Set it between the four corner stops and press
   down until the four fingers click over its edges. To take it out, ease the two fingers at
   one end outward.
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
   the Pi, and the speaker sits under the lid with its cap screwed on behind it.
6. **Close it.** Fold the spare wire into the space above the board, then lower the shell
   straight down. Its notches drop over the ports, and the post in the back right corner
   lands on the Pi's corner hole.
7. **Screw it shut.** Turn it over and fit the four M2 x 12 screws. Their heads sink flush
   into the floor. Three go into the shell's pillars. The one in the back right corner goes
   up through the Pi into the post: snug it, don't crank it. Stick the four bumpers on about 16 mm in from the sides, clear of the screw heads and the small LED
   hole. `screw_guide.pdf` shows where each screw and foot goes.

To open it again, take out the four screws underneath and lift the shell off.

Earlier versions held the back right corner with a springy tab that clicked into the tray.
It could snap off, so the corner screw replaced it (`back_corner = "hook"` brings it back).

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
or micro USB with an OTG adapter (and `otg_open = true`). That closes off a port again, and the signal gets no
better behind the board's metal ports.

## Speaker

The speaker is the one out of a Ring Chime (2nd gen): 8 ohm, 35.75 mm across, with a soft
foam ring on its front edge. It sits face up under a round grille in the lid's left half.
The case presses its foam lightly against the lid, so sound goes out through the grille
instead of leaking round its sides, and a printed cap closes a sealed pocket behind it, like
the box it came out of. Without that seal, the sound from its back cancels the sound from
its front, and a small speaker sounds thin.

1. Solder its two wires first, long enough to reach the amp (about 15 cm).
2. Turn the shell upside down. Drop the speaker into the ring under the grille, foam side
   down, so the foam rests on the lid.
3. Feed the wires out through the small hole in the side of the cap
   (`stl/speaker_cap.stl`), set the cap over the speaker's back, and fit its two M2 x 6
   screws. Tighten them until the cap sits flat on the ring: that squeezes the foam by
   1 mm of its 3, enough to seal without flattening it.
4. Put a dab of hot glue or Blu-Tack in the wire hole, around the wires, so the pocket stays
   sealed.

**The pocket.** More air behind the cone gives a fuller sound, so the cap seals about
10 cm³ of air behind the speaker (`back_volume`, in cm³). That's counting the speaker's
frame and magnet as solid, so the real figure is a little more. The cap alone holds about
4 cm³. For the rest, a well goes 15 mm further down from the cap's back half, over the
clock module's battery and the Pi. It stays behind the 40-pin header and the wires on it.
Its back ends 17.6 mm above the desk. Set `back_volume` to 0 for the shallow cap
(`stl/speaker_cap_small.stl`). Anything in between makes a shallower well. The most that
fits is about 10.7. The cap prints with its open face on the plate. That face is the one
that seals against the ring, so it comes out flat. Its inside walls are smooth. A little
loose polyfill inside is optional.

The cap's front edge is cut back to stay 1 mm clear of the screen's plug.

![The speaker's cap: the shallow part over the speaker and the well behind it](previews/speaker_cap.png)

The cap presses on the back of the speaker's rim, 1.5 mm in from its edge (`ring_clamp`),
so the cap's pocket is 32.8 mm across. How hard the foam is squeezed is `ring_press` (1 mm).
**The fit is confirmed on a print:** `stl/speaker_test.stl` with the cap. The speaker slid
into the ring without forcing. The cap sat flat, and its M2 screws closed it firmly with no
rattle. The foam was lightly squeezed all the way round. The 10 cm³ cap has the same ring,
clamp and squeeze. Only the room behind the speaker changed.

![The lid from underneath, with the speaker's cap screwed on](previews/speaker.png)
![The test piece upside down as it prints, with the speaker in it and the cap above](previews/speaker_test.png)

The Dell OptiPlex speaker (Dell part 029MKK) still works: set `speaker` to `"dell"` for its
slide-in holder.
The earlier Adafruit 1785 transducer still works: set `speaker` to `"transducer"` for its
thin panel and guides.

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

- the speaker's two wires (red and black) to the **+** and **-** pads beside the holes;
- jumper wires with a female end on the other end to the pin row, so they go straight up
  to the header.

Then fit the two M2 x 4 screws. A 6 mm one comes out through the floor.

| Amp | Header pin |
|---|---|
| VIN | 2 (5 V) |
| GND | 39 |
| BCLK | 27 |
| LRC | 28 |
| DIN | 37 |
| SD | 12, optional: the clock's Amp Switch Pin setting turns the amp off between sounds |
| GAIN | not connected |
| + and - | the speaker's two wires |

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
and 34 (34 is a ground); the clock uses it for snooze and alarm on/off.

To have the hole somewhere else, change `btn_at` in the
`.scad` file, and the checks there tell you if it hits anything.

![The optional button](previews/button.png)

## Where the numbers come from

- **Orange Pi One:**
  - 69 x 48 mm and the power wording: Orange Pi's product page and its user manual, v3.2.
  - Hole and port positions: scaled from Orange Pi's official top-view photos.
- **Screen:** Adafruit's dimension drawing for product 398 (`rgblcddimensions.gif`, linked
  from its product page):
  - board 80 x 36;
  - frame 71.3 x 26.3, 4.35 in from the left edge and 5.15 down from the top;
  - viewing area 64.5 x 16.4, 10.1 down from the top;
  - four holes 75 x 31 apart, 2.5 in from the edges: 3.2 mm across since 2016, says
    Adafruit's page (2.5 on the drawing);
  - the 18-pin row 1.75 mm down from the top edge, pin 1 8 mm in from the left;
  - frame 8.6 ±0.3 deep, 13.0 overall at most. The posts suit 8.9 (`bezel_h`), so the frame
    never presses on the window. Caliper yours and set it.
- **Clock module:** 38 x 22 mm, the size sellers give. Measure yours and change
  `rtc_size` if it differs. Its power LED, measured on one: 12.75 mm from the 6-pin end
  and 3 mm from the right edge, looking down at it battery side up with that end toward
  you (`rtc_led`); the hole follows the board when it's turned (`rtc_turned`). The tray
  has a 3 mm hole under it, so the LED shows underneath.
- **Ring Chime speaker:** calipered: 35.75 across; rim 2.25 thick; 5 mm deep from the rim's
  front to the back of the magnet; 8 mm with its foam ring, so the foam is 3 mm. Marked
  "KS 36". Its flat rim takes the cap 1.5 mm in from the edge (`ring_clamp`): confirmed on
  the test print, the cap sits flat.
- **Dell speaker:** calipered: cup 23.06 across and 15.85 deep; wings 28.3 tip to tip,
  6.35 wide, 0.9 thick; latch 7.75 wide, reaching 5 mm out from the cup, its foot 13.35
  below the rim and 6 mm long.
- **Transducer:** its datasheet, linked from Adafruit's page for product 1785: 26 mm
  across and 12.5 mm tall, with an 18 mm step on one face.
- **Amp:** 19.4 x 17.8 x 3.0 mm from Adafruit's page for product 3006; the two holes,
  0.5 inch apart and 0.1 inch in from the edges, from the fab print in its guide.
- **Button:** Adafruit's drawing for product 1505: M16 x 1 thread, a 16 mm hole with a flat
  15 mm across, 13 mm of body behind the panel and 5.3 mm solder tabs.
- **Power button:** calipered: it stands 1.35 mm out of the board's left edge, its centre
  8 mm from the port edge (`power_at`). The flat button's bar is 2 mm longer than that
  says it needs to be (`key_long`): on the first print it took a long press to click.
