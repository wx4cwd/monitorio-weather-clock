// Weather Clock Case
// A desk wedge for a monitor-io box turned weather clock: an Orange Pi One, a screen and a
// ZS-042 / HW-84 DS3231 clock module. Replaces the original monitor-io case, which covers
// every port. Two screens (screen):
//   "16x2"        Adafruit 398, a 16x2 character screen, RGB backlight, black on colour
//   "serlcd2004"  SparkFun 20x4 SerLCD, RGB backlight, Qwiic (LCD-16398). Its case is wider
//                 and taller: the speaker moves onto the face, left of the screen
//
// Layout, from the front: the screen on a face that leans back (20 deg), then the Pi lying
// flat behind it with its 40-pin header toward the screen. The ports stay open:
//   back        full-size HDMI, microSD, DC barrel jack. The micro
//               USB is closed off (otg_open = true opens it)
//   right side  Ethernet, USB-A (a nano Wi-Fi dongle stays plugged in and pokes out here)
// Power comes in on the barrel jack, 5 V 2 A. The micro USB is OTG only: the Orange Pi One
// user manual says it "cannot be used as power input".
// The clock module snaps into a clip on the floor, left of the Pi, battery side up.
// Speaker: the 8 ohm speaker from a Ring Chime (2nd gen) sits face up under a grille in the
// lid's left half, its foam pressed onto the lid, with a printed cap screwed on behind it that
// seals the pocket behind it (speaker = "dell" keeps the Dell OptiPlex speaker's slide-in
// holder, "transducer" the older Adafruit 1785 surface transducer). Its MAX98357A I2S amp
// screws to two short standoffs on the floor in front of the Pi, under the 40-pin header. An
// optional 16 mm button goes through the lid at the back right (button = true).
//
// Parts
//   tray    Floor, the low walls, the Pi's standoffs, and the clips for the clock module
//           and the amp's standoffs.
//           Underneath: four counterbored screw holes, and a small hole under the clock
//           module's power LED. The rubber feet stick straight on.
//   shell   Everything above the board: the walls, the top, the screen face with the
//           screen's window and posts, and three pillars that come down to the floor and
//           take the screws from underneath. The port openings are notches open at the
//           bottom edge, so the shell lowers straight down over the ports. The back right
//           corner, where the Pi leaves no room for a pillar, has a post that lands on the
//           Pi's own corner hole: one long screw from underneath goes up through the floor,
//           the standoff and the board into it. To open the case, take out the four screws.
//   power_key  The flat power button, printed lying flat: it snaps into the shell's fork.
//   speaker_cap  The cap that closes the pocket behind the speaker (back_volume says how big).
//           Prints on its open face.
//   speaker_test  A square of the lid with only the speaker's holder, about 20 min: try the
//           speaker's fit on it, with the cap, first.
//   fit_test  The back and right walls with the Pi's standoffs only, about 45 min to print.
//           Print this first: if the Pi drops onto its standoffs and every plug goes in,
//           print the rest.
//
// The board's numbers are NOT from an official drawing: Orange Pi never published a
// dimensioned one. Holes and ports were scaled from Orange Pi's own top-view photos,
// good to about +-1 mm, so the openings have extra room (port_fit). Change them below
// if your calipers disagree, then print fit_test again.
// The 16x2 screen's numbers ARE from Adafruit's drawing for product 398 (rgblcddimensions.gif).
// The SerLCD's board, holes, frame, header and Qwiic plug are from SparkFun's drawing
// (SerLCD_Qwiic_20x4_Dimensions_Top_Down); its overall depth from SparkFun's product page.
// Its viewing area and frame height aren't published: those two are to check with calipers.
//
// Hardware
//   3x M2 x 6 pan or socket head     Pi to the standoffs (self tapping)
//   1x M2 x 12 pan or socket head    back right corner: up through the floor and the Pi's
//                                    corner hole into the shell's post (self tapping)
//   4x M2 x 6 pan or socket head     screen to its posts (self tapping. The SerLCD's holes
//                                    are for 2-56 screws: M2 goes through them)
//   3x M2 x 12 pan or socket head    shell to tray, from underneath (self tapping)
//   4x rubber bumpers                8 mm across, about 2 mm tall (3M SJ5302 or similar)
//   2x M2 x 4 pan head                amp to its standoffs (self tapping; not longer)
//   2x M2 x 6 pan or socket head     speaker cap to the lid, or the face (self tapping)
//   Ring Chime (2nd gen) 8 ohm speaker, MAX98357A amp, and optionally an Adafruit 1505 16 mm button
//
// Units mm. X across (+X = right, facing the screen), Y front to back (0 = the front
// bottom edge), Z up (0 = the desk, not counting the feet).

/* [Part] */
screen = "16x2";   // [16x2, serlcd2004] which screen
part = "assembly"; // [assembly, exploded, lid_inside, led_check, speaker_test, speaker_test_view, tray, shell, fit_test, tray_print, shell_print, fit_test_print, speaker_test_print, cap_print, key_print, key_view, section]
cut_x = -37;       // section: where the cut is (-37 = through the clock module)

/* [Case] */
tilt     = 20;     // screen face, back from vertical
H_16x2   = 47;     // overall height, with the 16x2 screen
H_serlcd = 70;     // with the SerLCD: its board is 60 tall
H        = screen == "serlcd2004" ? H_serlcd : H_16x2;
D        = 95;     // overall depth: room between the screen and the Pi for the amp and
                   // the screen's jumper wires
W_in     = 100;    // inside width, right of the centre line and left of it, with the speaker in
                   // the lid. With the speaker on the face (ring_mount), the left wall moves
                   // out to make room for it beside the screen
wall     = 2.5;
case_r   = 2.5;    // outside edge radius

/* [Orange Pi One] */
standoff = 5;      // floor to the bottom of the board: leads underneath stick out 2-3 mm
pcb_t    = 1.6;
side_gap = 2.2;    // board edge to the right wall. Ethernet and USB-A stick out ~4-6 mm past
                   // the board, so their faces end about flush with the outside
back_gap = 0.5;    // board edge to the back wall. HDMI sticks out ~3.4 mm
port_fit = 0.5;    // room around each port: the positions are +-1 mm estimates
otg_open = false;  // an opening for the micro USB (OTG only, it can't power the board)
sd_scoop = false;  // a fingernail scoop round the microSD slot: not needed, the slot is push to eject
board_tap = 1.7;   // the Pi's and the amp's screws self tap into their standoffs: 1.7 for M2
                   // (2.1 for M2.5)

/* [Wi-Fi dongle] */
// A nano dongle (the RTL8188EUS one is about 15 x 7 mm) stays plugged into the USB-A port and
// pokes out the right side. Its body starts at the port's lip, which sits about at the outside
// of the wall, so the opening there is widened to let a body up to this size through.
dongle   = [8.5, 16.5];   // width, height of the opening at the USB-A port
dongle_body = [7, 15, 18];  // the reference model: width, height, how far it sticks out

/* [Screen: Adafruit 398, 16x2] */
// Each screen's numbers, seen from the front, the board's header edge at the top
a398_pcb   = [80, 36];
a398_u0    = 10;    // the board's bottom edge, up the face from its foot
a398_bezel = 8.9;   // metal frame front to board front: 8.6 +-0.3 on the drawing. The posts
                    // use the top of that, so the frame never presses on the window: an 8.6
                    // frame floats 0.3 off it. Calipered, set it to yours
a398_depth = 13.0;  // overall, frame front to the back of the parts behind the board (max)
a398_holes = [75, 31];   // 4 holes, centred on the board: 3.2 mm across since 2016 (2.5 on
                         // the drawing). The M2 screws' heads still cover them
a398_va    = [64.5, 16.4];   // viewing area
a398_va_at = [7.75, 10.1];   // viewing area's left and top edge, from the board's left and top
                             // (centred left to right)
a398_frame = [71.3, 26.3];   // the metal frame
a398_frame_at = [4.35, 5.15];   // its left and top edge, from the board's
a398_pins  = [8, 1.75];  // the 18-pin row along the top edge: pin 1's centre from the board's
                         // left edge, seen from the front, and the row's from the top edge.
                         // Solder the header on this row, not the one along the bottom
a398_pin_n = 18;
a398_plug  = 20;    // the jumpers' plugs on the header and their wires' bend, straight back
a398_post_d = 4.6;  // clear of the frame, which starts 4.35 in from the left, 5.15 from the top

a398_cx    = 0;     // the board's centre, across
a398_conn  = [[a398_pins[0] - 1.3, a398_pins[0] + (a398_pin_n - 1) * 2.54 + 1.3, a398_pins[1] - 1.3, a398_pins[1] + 1.3, a398_plug, 30]];
                    // what plugs into it, for the clearance checks: [left, right (from the
                    // board's left edge), top, bottom (down from its top edge), how far behind
                    // the board, how far the speaker cap also keeps clear below it]

/* [Screen: SparkFun 20x4 SerLCD, RGB, Qwiic (LCD-16398)] */
// From SparkFun's dimension drawing (in inches; here in mm), seen from the front. SparkFun says
// boards vary a little, so the posts' holes and the window have some room.
sl_pcb   = [97.79, 60.20];   // 3.850 x 2.370 in. The product page says 97.67 x 60.23
sl_u0    = 10;
sl_bezel = 10.0;    // CHECK: frame front to board front. Not published: 15.32 overall, less the
                    // board and the parts behind it. Set high, so the frame never presses on the
                    // window. Caliper yours and set it
sl_depth = 15.32;   // overall, frame front to the back of the board's parts (SparkFun's product page)
sl_holes = [92.71, 55.12];   // 4 holes 0.1 in from each edge: 3.650 x 2.170 in apart. They're
                             // 2.54 across, for 2-56 screws; M2 fits through
sl_frame = [87.63, 42.42];   // the LCD's frame: 3.450 x 1.670 in
sl_frame_at = [5.08, 8.89];  // 0.200 in from the left, 0.350 from the top
sl_va    = [83.63, 38.42];   // CHECK: the window. The viewing area isn't on the drawing, so it's
sl_va_at = [7.08, 10.89];    // the frame less 2 mm all round. Caliper the glass and set it
sl_cx    = -1.5;    // the board's centre, across: 1.5 left of the middle, for room at the right
sl_pins  = [9.91, 2.54, 16]; // the header row along the top edge: pin 1 at 0.390 in from the
                    // left, 0.1 in down, 16 pins. Seen from the front the first 6 are the
                    // 6-pin programming (FTDI) header
sl_qwiic = [54.36, 60.96, 9.02];   // the Qwiic socket on the back: 2.140 to 2.400 in from the
                    // left, 0.355 in down from the top. It's right-angled: the plug goes in
                    // from the right (seen from the front)
sl_conn  = [[sl_qwiic[0], sl_qwiic[1] + 18, 0, sl_qwiic[2], 5.5, 0],   // the Qwiic plug, and its
                    // cable leaving flat to the right, toward the Pi
            [sl_pins[0] + 2.5 * 2.54 - 10, sl_pins[0] + 2.5 * 2.54 + 10, sl_pins[1] - 3.5, sl_pins[1] + 3.5, 30, 0]];
                    // a USB serial adapter plugged straight onto the 6-pin header from behind,
                    // with the shell off, for firmware updates: kept clear
sl_post_d = 4.6;

// the screen in use
sl = screen == "serlcd2004";
lcd_pcb   = sl ? sl_pcb   : a398_pcb;
lcd_u0    = sl ? sl_u0    : a398_u0;
bezel_h   = sl ? sl_bezel : a398_bezel;
lcd_depth = sl ? sl_depth : a398_depth;
lcd_holes = sl ? sl_holes : a398_holes;
lcd_va    = sl ? sl_va    : a398_va;
lcd_va_at = sl ? sl_va_at : a398_va_at;
lcd_frame = sl ? sl_frame : a398_frame;
lcd_frame_at = sl ? sl_frame_at : a398_frame_at;
lcd_cx    = sl ? sl_cx    : a398_cx;
lcd_conn  = sl ? sl_conn  : a398_conn;
lcd_post_d = sl ? sl_post_d : a398_post_d;
m2_tap    = 1.7;
win_flare = 1.2;   // chamfer around the window, outside
win_ribs  = 0;     // snap-off ribs across the window that hold its bottom edge up while it
                   // prints, if you'd rather not use the slicer's supports there
win_rib   = [0.8, 1.0];  // each rib's width, and how far it comes out from the inside of the wall

/* [Clock module: ZS-042 / HW-84] */
rtc_size  = [22, 38];   // measure yours: sellers list 37-38 x 22
rtc_fit   = 0.6;
rtc_ledge = 3.5;   // the board rests on corner ledges, components down, battery up
rtc_finger_t = 1.0;     // the four snap fingers: thin enough to bend in PETG
rtc_finger_w = 6;       // and how long each is along the board's edge
rtc_lip   = 1.0;   // how far each finger's lip reaches over the board's edge (0.6 let it
                   // pop out when the wires were moved)
rtc_turned = true; // its 4-pin end (the wires, coming straight up) toward the front, the
                   // 6-pin end toward the back, with that header taken off: the flat
                   // button passes over it. false = the 6-pin end, with its angled header
                   // and the wires, toward the front
rtc_led   = [3, 12.75];   // its power LED, looking down on the board battery up with the
                          // 6-pin end toward you: from the board's right edge and that end.
                          // A hole in the floor under it lets the LED show underneath
rtc_led_d = 3;

/* [Power button] */
// "bar": a flat printed button. It stands out of a slot in the left wall and slides
// through a fork hanging from the lid onto the Pi's power button. "hole": a round hole
// for a paperclip or a 2 mm hex key instead
power_key = "bar";
power_hole = 3.0;
key_w     = 5;     // the bar's width and thickness: it prints lying flat
key_t     = 2.4;
key_wide  = 8;     // its middle is wider, so it can't come out through the slot
key_out   = 1.2;   // how far it stands out of the wall
key_gap   = 0.3;   // from its tip to the Pi's button, at rest
key_press = 0.5;   // how far past touching it can push the button: then its wide part stops
key_long  = 2;     // the tip reaches this much further in than the model says: on the first
                   // print it took a long press to click the Pi's button
key_fit   = 0.3;   // room around it in the slot and the fork
key_brace = screen != "16x2";   // a web from the fork to the left wall, above the bar: in a
                   // taller case the fork hangs too far to stop the bar on its own

/* [Back right corner] */
// The Pi fills that corner, so it's held through the Pi's own corner hole: a post comes
// down from the lid onto the board, and one M2 x 12 from underneath goes up through the
// floor, the standoff and the board into it ("screw"). "hook" is the older springy tab.
back_corner = "screw";
corner_tip  = 4.6;   // the post's foot on the board, narrow to clear the micro USB jack
corner_d    = 6.5;   // the post above the jack
hook_w    = 7.6;   // the springy tab on the shell's right wall, at the back corner
hook_t    = 1.4;
hook_lip  = 0.7;
hook_top  = 18;    // where the tab joins the wall: taller bends more easily

/* [Speaker + MAX98357A amp] */
speaker   = "ring";  // [ring, dell, transducer]
// ring: the 8 ohm speaker out of a Ring Chime (2nd gen), under a grille in the lid or the face
// (ring_mount). A ring hanging from the lid holds it, pressing its soft foam onto the lid so the foam seals it
// against the grille, and a printed cap (speaker_cap.stl) screws on behind it with two M2 x 6
// screws and closes a sealed pocket behind it, like the box it came out of. Its numbers are
// calipered, and the fit (ring, clamp, foam squeeze) is confirmed on a print of speaker_test
// with the cap.
ring_d     = 35.75;   // the speaker's diameter
ring_rim   = 2.25;    // its rim (the mounting edge), front to back
ring_depth = 5;       // the speaker alone, rim front to the back of the magnet
ring_foam  = 3;       // the foam ring on its front edge (8 mm overall with it)
ring_press = 1.0;     // how much the foam is squeezed: 1 of its 3 mm, so it seals but isn't flat
ring_clamp = 1.5;     // how far in from the edge the cap presses on the back of the rim:
                      // confirmed, the cap sits flat
ring_air   = 3;       // the cap's pocket goes at least this far past the magnet
ring_mount = screen == "serlcd2004" ? "face" : "lid";   // [lid, face]
                      // lid: face up under the lid's left half. face: on the screen face, left
                      // of the screen, facing the listener, its cap going straight back
back_volume_lid  = 10;   // cm3 of air sealed behind the speaker. More air behind the cone gives
back_volume_face = 20;   // a fuller sound: past what the cap holds (about 3.8), a well goes on
                      // behind it, deep enough for this much. In the lid the well is half round,
                      // from the cap's back half, over the clock module's battery and the Pi;
                      // on the face it's the whole cap, going straight back. 0 = the shallow cap
back_volume = ring_mount == "face" ? back_volume_face : back_volume_lid;
ring_well_min = 16;   // the well's back stays this high above the desk: 3 mm over the clock
                      // module's battery, 7 over the Pi
ring_well_y = 1;      // in the lid, the well's inside starts this far behind the speaker's centre:
                      // its front wall stays behind the Pi's 40-pin header and the wires on it
ring_grille = 12.5;   // the grille's holes stay inside this radius, inside the foam ring
ring_at    = [-26.5, 55];   // its centre on the lid
ring_face_gap  = 3;   // on the face: its holder's edge to the screen's board
ring_face_side = 1.5; // and to the left wall, which moves out for it
ring_face_u    = 45;  // its centre, up the face from its foot: its top screw stays clear of the
                      // lid, its bottom edge clear of the front left pillar
ring_fit   = 0.3;
// dell: a Dell OptiPlex internal speaker (Dell part 029MKK, 8 ohm, 23 mm) slides in under
// the lid, cone up under a grille, like it slid into the OptiPlex. Its numbers are calipered.
dell_cup   = [23.06, 15.85];       // the cup: diameter, depth from the front rim
dell_wings = [28.3, 6.35, 0.9];    // the two side wings: tip to tip, width, thickness
dell_tab   = [1.6, 3];             // the small tab opposite the latch: width, how far it sticks out
dell_latch = [7.75, 5, 13.35, 6, 1.56];   // the latch: width, reach out from the cup,
                                   // front rim to under its foot, foot length, upright's thickness
dell_wire  = 6.5;                  // front rim down to where the wire comes out
dell_at    = [-21, 61];            // the cup's centre on the lid. It goes in tab first, toward
                                   // the front, latch last
dell_slide = 3.8;                  // how far it slides from where it drops in
dell_catch = 0.6;                  // the bump the latch clicks over at the end of the slide:
                                   // 0.4 if it's too stiff, 0.8 if it slides out, 0 = none
dell_tab_slot = 1.65;              // the open slot the small tab drops into at the front, which
                                   // keeps the speaker straight: the tab is 1.6 wide
dell_fit   = 0.3;
// transducer: an Adafruit 1785 surface transducer sticks to a thinner panel and makes the lid
// the speaker. Its size is from its datasheet: a 26 mm body 7.5 mm tall with an 18 mm step.
spk_d     = 26;
spk_h     = 12.5;
spk_at    = [-27, D - 30];   // its centre on the lid, off the panel's centre: an off-centre
                         // exciter rings less at the panel's own notes
panel_x   = [-44, -6];   // the thin panel on the lid's left half, left of the chip vents,
panel_y   = [22, D - 15];    // in front of the power button guide. No ribs: it has to flex
panel_t   = 1.6;         // the panel's thickness; the rest of the lid is 2.5
amp_size  = [17.8, 19.4]; // Adafruit MAX98357A (product 3006), across x front to back: its
                         // speaker end (terminal block and 2 holes) at the front, its 7-pin
                         // row at the back, nearest the Pi. Adafruit's page says 19.4 x 17.8;
                         // its drawing 0.7 x 0.75 inch
amp_t     = 1.6;
amp_parts = 1.4;         // the parts on top: 3.0 overall, without the terminal block
amp_holes = [[2.54, 2.54], [15.24, 2.54]];   // from the board's left edge and its speaker end,
                         // 0.1 inch in from each, 0.5 inch apart (Adafruit's drawing)
amp_at    = [16, screen == "serlcd2004" ? 23.5 : 21];   // the board's front left corner, on the
                         // floor in front of the Pi, under the header's pins 27 to 39. The
                         // SerLCD is deeper, so its back hangs lower: the amp sits 2.5 further back
amp_ledge = 2;           // the standoffs' height off the floor

/* [Optional button: Adafruit 1505, 16 mm panel mount momentary] */
// Off by default. Its drawing: an M16 x 1 thread with one flat (the panel hole is 16 round
// with a flat 15 across), 13 mm of body behind the panel, then 5.3 mm solder tabs. It goes
// through the lid at the back right, over the Pi's HDMI port, where nothing below it is
// taller than the Ethernet jack. The nut needs a flat spot, so the chip vents there are shorter.
button    = false;
btn_at    = [22, D - 14];    // its centre on the lid
btn_hole  = [16.3, 15.2];   // round, and across the flat
btn_nut   = 23;          // the nut's corner to corner, plus room to turn it
btn_depth = 13 + 5.3 + 4;   // under the lid: body, tabs, and the wires' solder joints

/* [Fasteners] */
// underneath: four M2 x 12 pan or socket heads, all the same, sunk flush in counterbores.
// Three go up into the shell's pillars, the fourth through the Pi's corner (back_corner).
base_clear = 2.4;
base_head  = [4.4, 2.2];   // the counterbores: M2 socket heads are 3.8 across and 2.0 tall
base_boss  = 1.7;   // a ring on the floor under each pillar, so 2 mm of floor stays above a head
pillar_d = 6.5;

/* [Underneath] */
foot_d   = 8.6;
foot_dep = 0;      // pockets for the bumpers: 0 = none, they stick straight on the flat floor
                   // (shallow pockets didn't print cleanly)

/* [Vents] */
vent_w = 1.6;

$fn = 40;
sph = 20;
eps = 0.01;

// ---------- derived ----------
st = sin(tilt); ct = cos(tilt); tt = tan(tilt);
ring_face = speaker == "ring" && ring_mount == "face";
ring_in  = ring_d + 2 * ring_fit;               // the holder's bore
ring_od  = ring_in + 2 * 1.6;
lcd_x0 = lcd_cx - lcd_pcb[0] / 2;               // the screen's board, its left edge
ring_face_at = [lcd_x0 - ring_face_gap - ring_od / 2, ring_face_u];   // the speaker on the face
xi0 = ring_face ? min(-W_in / 2, ring_face_at[0] - ring_od / 2 - ring_face_side) : -W_in / 2;
xi1 = W_in / 2;
X0 = xi0 - wall;  X1 = xi1 + wall;
yi1 = D - wall;                      // inside of the back wall
pcb_bot = wall + standoff;
pcb_top = pcb_bot + pcb_t;
split   = pcb_top - 0.3;             // tray walls end just under the board's top face

// The Pi, rotated 180 deg: its port edge (micro USB, HDMI, SD, DC) against the back wall,
// its Ethernet/USB edge against the right wall, its header toward the screen.
// Board coords (bx, by): bx from the Ethernet/USB edge, by from the port edge.
Xb = xi1 - side_gap;                 // world X of the board's Ethernet edge
Yb = yi1 - back_gap;                 // world Y of the board's port edge
function bw(bx, by) = [Xb - bx, Yb - by];

pi_holes = [[3, 3], [66, 3], [3, 45], [66, 45]];
// back edge: [bx center, opening width, opening bottom, opening top] (Z from the board top)
back_ports = concat(otg_open ? [
    [9.7,  11.5, -2.2, 5.6]] : [],   // micro USB OTG: room for the plug's overmold
   [[25.7, 14.8 + 2 * port_fit, -port_fit, 6 + port_fit],   // HDMI
    [42.7, 12,   -0.8, 2.8],    // microSD: fitted on the first print
    [59.75, 9 + 2 * port_fit, -port_fit, 6]]);   // DC jack, 5 V in: its top fitted on the first print
// right edge: [by center, opening width, opening bottom, opening top]
side_ports = [
    [20.95, 16.9 + 2 * port_fit, -port_fit, 13.5 + port_fit],   // Ethernet
    [34.5,  max(6.2 + 2 * port_fit, dongle[0]), -port_fit,
            max(15 + port_fit, dongle[1] - port_fit)]];             // USB-A, stands on its side
sd_bx  = 42.7;
h3_bx  = [30, 30];                   // the H3 chip, for the vents

// the inside profile, inset d from the outside, in (Y, Z)
function inset_pts(d) = [[d * tt + d / ct, d], [D - d, d], [D - d, H - d], [(H - d) * tt + d / ct, H - d]];
function face_y(z) = z * tt + wall / ct;   // inside of the screen face at height z

// pillars: two at the front corners beside the screen, one at the back left. The back
// right corner is the board's: a post through the Pi's corner hole holds it (back_corner).
pillar_y0 = face_y(split) + pillar_d / 2 + 0.3;
pillars = [[xi0 + 4, pillar_y0], [xi1 - 4, pillar_y0], [xi0 + 4, yi1 - 3.5]];

// clock module pocket, against the left wall (rtc_turned says which end is where). The left
// fingers keep 1 mm from the wall so they can bend out as the board snaps in.
rtc_in = rtc_size + [rtc_fit, rtc_fit];
rtc_x0 = xi0 + 1 + rtc_finger_t;     // inside of the pocket
rtc_y1 = pillars[2][1] - pillar_d / 2 - 0.4 - 1;   // 1 mm end stops behind it
rtc_y0 = rtc_y1 - rtc_in[1];
rtc_pcb_top = wall + rtc_ledge + pcb_t;
rtc_led_x = rtc_turned ? rtc_x0 + rtc_fit / 2 + rtc_led[0] : rtc_x0 + rtc_fit / 2 + rtc_size[0] - rtc_led[0];
rtc_led_y = rtc_turned ? rtc_y1 - rtc_fit / 2 - rtc_led[1] : rtc_y0 + rtc_fit / 2 + rtc_led[1];

// the Pi's power button sticks out 1.35 mm past its left edge, its centre 8 mm from the
// port edge (calipered)
power_at = [Xb - 69 - 1.35, Yb - 8, pcb_top + 1.75];   // the button's face
ring_x   = -29;                      // the fork (or the paperclip's guide ring), short of the button
// the flat button: a narrow bar, wider in the middle, kept clear of the back left pillar
key_y1 = pillars[2][1] - pillar_d / 2 - key_fit - 0.4;   // its back edge
key_y0 = key_y1 - key_w;
key_x0 = X0 - key_out;               // its outer end, at rest
key_x1 = power_at[0] - key_gap + key_long;      // its tip
key_mid = [xi0, ring_x - key_gap - key_press];   // the wide part: wall to fork, less its travel

// back right corner: the Pi's hole there (board hole [3, 3])
corner_at = bw(pi_holes[0][0], pi_holes[0][1]);
// back right corner hook: [y from, y to] along the right wall
hook_y = [yi1 - 2 - hook_w, yi1 - 2];
hook_z0 = 2.6;                       // the tab's bottom

// where the bumpers go: in from the corners, clear of the three screw heads
feet = [[X0 + 16, 9], [X1 - 16, 9], [X0 + 16, D - 9], [X1 - 16, D - 9]];

// ---------- helpers ----------
module base_screw(len) {   // a clearance hole up from z = 0, with the head's counterbore
    translate([0, 0, -1]) cylinder(d = base_clear, h = len + 1);
    translate([0, 0, -1]) cylinder(d = base_head[0], h = base_head[1] + 1);
}
module extrude_x(x0, x1) { translate([x0, 0, 0]) rotate([90, 0, 90]) linear_extrude(x1 - x0) children(); }
// the screen face's frame: local X = X, local Y up the face from its foot, local Z out of it.
// The face's inside is at local Z = -wall.
module on_face() { multmatrix([[1, 0, 0, 0], [0, st, -ct, 0], [0, ct, st, 0], [0, 0, 0, 1]]) children(); }
module teardrop(r) { hull() { circle(r = r); rotate(45) square(r); } }   // point toward +Y

// ---------- shell body ----------
module outer() {
    hull() for (p = inset_pts(case_r), x = [X0 + case_r, X1 - case_r]) translate([x, p[0], p[1]]) sphere(r = case_r, $fn = sph);
}
module inner() { extrude_x(xi0, xi1) polygon(inset_pts(wall)); }
module body() { difference() { outer(); inner(); } }
module below(z) { translate([X0 - 5, -5, -5]) cube([X1 - X0 + 10, D + 10, z + 5]); }
module above(z) { translate([X0 - 5, -5, z]) cube([X1 - X0 + 10, D + 10, H + 5]); }

module port_cuts() {
    for (p = back_ports) let(c = bw(p[0], 0))
        translate([c[0] - p[1] / 2, yi1 - 1, pcb_top + p[2]]) cube([p[1], wall + 2, p[3] - p[2]]);
    // Ethernet and USB-A share one opening: apart, the strip between them would be ~1 mm.
    // One square opening, as tall as the taller of the two, so its top edge stays level
    let(top = max([for (p = side_ports) p[3]]), bot = min([for (p = side_ports) p[2]]))
    hull() for (p = side_ports) let(c = bw(0, p[0]))
        translate([xi1 - 1, c[1] - p[1] / 2, pcb_top + bot]) cube([wall + 2, p[1], top - bot]);
    // fingernail scoop around the microSD slot, so the card's end can be reached from outside
    if (sd_scoop) let(c = bw(sd_bx, 0)) translate([c[0], D - 1.3, pcb_top + 1]) rotate([-90, 0, 0])
        hull() for (dx = [-6, 6]) translate([dx, 0, 0]) cylinder(r = 3.5, h = 5);
}

// ---------- screen ----------
lcd_hole_u0 = lcd_u0 + (lcd_pcb[1] - lcd_holes[1]) / 2;   // the bottom holes, up the face
function lcd_hole_pts() = [for (sx = [-1, 1], su = [0, 1]) [lcd_cx + sx * lcd_holes[0] / 2, lcd_hole_u0 + su * lcd_holes[1]]];
module lcd_posts() {
    on_face() for (h = lcd_hole_pts()) translate([h[0], h[1], -wall - bezel_h]) linear_extrude(bezel_h + 0.5) teardrop(lcd_post_d / 2);
}
module lcd_post_holes() {
    on_face() for (h = lcd_hole_pts()) translate([h[0], h[1], -wall - bezel_h - 1]) cylinder(d = m2_tap, h = 7 + 1);
}
module lcd_window() {
    va0 = [lcd_x0 + lcd_va_at[0], lcd_u0 + lcd_pcb[1] - lcd_va_at[1] - lcd_va[1]];
    // straight through, the size of the screen's viewing area, with a small chamfer outside.
    // Printed upside down its bottom edge is a long ceiling: let the slicer support it
    on_face() difference() {
        hull() {
            translate([va0[0], va0[1], -wall - 1]) cube([lcd_va[0], lcd_va[1], wall + 1 - win_flare]);
            translate([va0[0] - win_flare, va0[1] - win_flare, -eps]) cube([lcd_va[0] + 2 * win_flare, lcd_va[1] + 2 * win_flare, 1]);
        }
        if (win_ribs > 0) for (i = [1 : win_ribs])
            translate([va0[0] + i * lcd_va[0] / (win_ribs + 1) - win_rib[0] / 2, va0[1] - win_flare - 1, -wall - 2])
                cube([win_rib[0], lcd_va[1] + 2 * win_flare + 2, 2 + win_rib[1]]);
    }
}

// ---------- shell ----------
// the back right corner's post: it lands on the Pi's corner hole, narrow for the first
// 3.5 mm to clear the micro USB jack, then wider up to the lid
module corner_post() {
    translate([corner_at[0], corner_at[1], pcb_top]) {
        cylinder(d = corner_tip, h = 3.5 + eps);
        translate([0, 0, 3.5]) cylinder(d1 = corner_tip, d2 = corner_d, h = 1);
        translate([0, 0, 4.5 - eps]) cylinder(d = corner_d, h = H - pcb_top - 4.5);
    }
}
module pillar(p, z0) {
    // round below the split, tied to the nearest walls above it
    translate([p[0], p[1], z0]) cylinder(d = pillar_d, h = H - z0);
    hull() {
        translate([p[0], p[1], split]) cylinder(d = pillar_d, h = H - split);
        translate([p[0] < 0 ? xi0 - 1 : xi1 + 1 - pillar_d, p[1] - pillar_d / 2, split]) cube([pillar_d, pillar_d, H - split]);
    }
}
// the flat button, in place: narrow where it goes through the wall and the fork
module power_key_bar() {
    z0 = power_at[2] - key_t / 2;
    translate([key_x0, key_y0, z0]) cube([key_x1 - key_x0, key_w, key_t]);
    translate([key_mid[0], key_y1 - key_wide, z0]) cube([key_mid[1] - key_mid[0], key_wide, key_t]);
}
// the fork it slides in, hanging from the lid, open at the bottom: the bar snaps up into it
module key_fork() {
    yo0 = key_y0 - key_fit; yo1 = key_y1 + key_fit;     // the opening
    zb = power_at[2] - key_t / 2 - key_fit;             // the bar's underside, with room
    zl = zb - 0.6;                                      // the lips' bottom
    difference() {
        translate([ring_x, yo0 - 1.6, zl]) cube([2, yo1 - yo0 + 3.2, H - wall - zl + eps]);
        translate([ring_x - 1, yo0, zl - 1]) cube([4, yo1 - yo0, power_at[2] + key_t / 2 + key_fit - zl + 1]);
    }
    // lips: 0.35 in from each arm, ramped underneath so the bar pushes past them
    for (s = [0, 1]) translate([ring_x, s ? yo1 : yo0, 0]) mirror([0, s ? 1 : 0, 0])
        rotate([90, 0, 90]) linear_extrude(2) polygon([[0, zl], [0.35, zl + 0.35], [0.35, zb], [0, zb]]);
}
// the fork's web: a plate from its back arm to the left wall, from above the bar to the lid
module key_web() {
    z0 = power_at[2] + key_t / 2 + key_fit + 2;
    translate([xi0 - eps, key_y1 + key_fit, z0]) cube([ring_x + 2 - xi0 + eps, 1.6, H - wall - z0 + eps]);
}
// guide ring near the power button, held up by a web from the top
module power_guide() {
    if (power_key == "bar") { key_fork(); if (key_brace) key_web(); } else hull() {
        translate([ring_x, power_at[1], power_at[2]]) rotate([0, 90, 0]) cylinder(d = power_hole + 2.4, h = 2);
        translate([ring_x, power_at[1] - (power_hole + 2.4) / 2, H - wall - eps]) cube([2, power_hole + 2.4, eps]);
    }
}
module power_cuts() {
    if (power_key == "bar")
        translate([X0 - 1, key_y0 - key_fit, power_at[2] - key_t / 2 - key_fit]) cube([wall + 2, key_w + 2 * key_fit, key_t + 2 * key_fit]);
    else translate([X0 - 1, power_at[1], power_at[2]]) rotate([0, 90, 0]) {
        cylinder(d = power_hole, h = ring_x + 3 - X0);
        cylinder(d1 = power_hole + 2, d2 = power_hole, h = 1 + 1);   // lead-in outside
    }
}
// back right corner: a springy tab in the right wall, its lip snaps into a groove in the tray
module hook_tab() {
    x1 = X1; x0 = X1 - hook_t;
    translate([x0, hook_y[0], hook_z0]) cube([hook_t, hook_w, split - hook_z0 + 0.5]);
    translate([0, hook_y[1], 0]) rotate([90, 0, 0]) linear_extrude(hook_w)
        polygon([[x0 + eps, hook_z0], [x0 - hook_lip, hook_z0 + hook_lip], [x0 - hook_lip, hook_z0 + hook_lip + 0.9], [x0 + eps, hook_z0 + hook_lip + 0.9]]);
}
module hook_frees() {   // slits beside the tab and a thinner wall behind it, so it bends
    for (y = [hook_y[0] - 0.8, hook_y[1]]) translate([xi1 - 1, y, split - 1]) cube([wall + 2, 0.8, hook_top - split + 1]);
    translate([xi1 - 1, hook_y[0], split - 1]) cube([1 + wall - hook_t, hook_w, hook_top - split + 1]);
}
module shell() {
    difference() {
        union() {
            intersection() { body(); above(split); }
            intersection() {
                union() { for (p = pillars) pillar(p, wall + base_boss + 0.2); lcd_posts(); power_guide(); if (back_corner == "screw") corner_post(); }
                inner();
            }
        }
        port_cuts();
        power_cuts();
        if (back_corner == "hook") hook_frees();
        if (back_corner == "screw") translate([corner_at[0], corner_at[1], pcb_top - 1]) cylinder(d = board_tap, h = 8 + 1);
        if (speaker == "transducer") speaker_panel();
        if (speaker == "dell") dell_grille();
        if (speaker == "ring") ring_grille_holes();
        lcd_window();
        lcd_post_holes();
        for (p = pillars) translate([p[0], p[1], wall]) cylinder(d = board_tap, h = base_boss + 12);
        // vents: warm air leaves the top over the H3 and the back wall above the ports;
        // it comes in low on the left wall
        let(c = bw(h3_bx[0], h3_bx[1]))
            for (i = [-4:4]) let(x = c[0] + i * 5,
                    y1 = button && abs(x - btn_at[0]) < btn_nut / 2 + 1 ? min(c[1] + 16, btn_at[1] - btn_nut / 2 - 1) : c[1] + 16)
                translate([x - vent_w / 2, c[1] - 16, H - wall - 1]) cube([vent_w, y1 - c[1] + 16, wall + 2]);
        if (button) button_hole();
        for (i = [-6:6]) translate([i * 6 - vent_w / 2, yi1 - 1, 28]) cube([vent_w, wall + 2, 12]);
        for (i = [0:9]) translate([X0 - 1, 18 + i * 6 - vent_w / 2, split + 3]) cube([wall + 2, vent_w, 14]);
    }
    if (back_corner == "hook") hook_tab();
    if (speaker == "transducer") spk_guides();
    if (speaker == "dell") dell_holder();
    if (speaker == "ring") ring_holder();
}
module button_hole() {
    translate([btn_at[0], btn_at[1], H - wall - 1]) linear_extrude(wall + 2)
        intersection() { circle(d = btn_hole[0]); square([btn_hole[1], btn_hole[0] + 1], center = true); }
}
// the lid is thinner where the transducer goes, so it flexes
module speaker_panel() {
    translate([0, 0, H - wall - eps]) linear_extrude(wall - panel_t + eps)
        offset(r = 3) offset(delta = -3) translate([panel_x[0], panel_y[0]]) square([panel_x[1] - panel_x[0], panel_y[1] - panel_y[0]]);
}
// three short arcs, 1 mm tall, to centre the transducer when it goes on
module spk_guides() {
    translate([spk_at[0], spk_at[1], H - panel_t - 1]) for (a = [30, 150, 270]) rotate(a - 20)
        rotate_extrude(angle = 40) translate([spk_d / 2 + 0.4, 0]) square([0.8, 1 + eps]);
}

// ---------- the Dell speaker's holder, under the lid ----------
// Built in the speaker's own frame: x across, y along the slide (the latch end +y, toward the
// back), z down from the lid's underside. The wings slide under two rails, the small tab
// into an open slot at the front that keeps it straight, and at the end the latch clicks
// down over a low bump. To take it out, lift the latch's foot off the bump and slide it back.
// The speaker needs one change: shave down the little nub that stands up past the front rim
// at the end opposite the latch (the wires' side), or it rocks on it instead of sitting flat.
dell_r  = dell_cup[0] / 2;
dell_wt = dell_wings[0] / 2;                  // a wing's tip, from the centre
dell_up = dell_r + dell_latch[1];             // the latch upright's back face, from the centre
dell_tab_y = dell_r + dell_tab[1];            // the tab's tip, from the centre
dell_lip_z = dell_wings[2] + dell_fit;        // under the rails' and bridge's lips
dell_rail_z = dell_lip_z + 1.2;               // how far the rails hang below the lid
module at_dell() { translate([dell_at[0], dell_at[1], H - wall]) mirror([0, 0, 1]) children(); }
module dell_holder() difference() { dell_holder_solid(); dell_slots(); }
module dell_holder_solid() at_dell() {
    c = dell_fit; w0 = -dell_wings[1] / 2; w1 = dell_wings[1] / 2;
    for (sx = [-1, 1]) mirror([sx < 0 ? 1 : 0, 0, 0]) {
        // rail: a post beside the wing's tip, a stop in front, a lip over the wing's front part
        translate([dell_wt + c, w0 - c - 1.2, -eps]) cube([2, w1 - w0 + dell_slide + 2 * c + 1.2, dell_rail_z + eps]);
        translate([dell_r + 1, w0 - c - 1.2, -eps]) cube([dell_wt + c - dell_r - 1 + eps, 1.2, dell_rail_z + eps]);
        translate([dell_r + 0.8, w0 - c, dell_lip_z]) cube([dell_wt + c - dell_r - 0.8 + eps, dell_slide - 0.3, 1.2]);
    }
    // the small tab's block: an open slot it slides into, with a stop at the end
    bw2 = dell_tab[0] / 2 + c;
    translate([-bw2 - 1.4, -dell_tab_y - c - 1.2, -eps]) cube([2 * bw2 + 2.8, dell_tab_y + c + 1.2 - (dell_r + 0.4), dell_rail_z + eps]);
    // the latch's bump: a ramp the upright climbs, a flat, and a straight drop in front of it
    if (dell_catch > 0) rotate([90, 0, 90]) translate([0, 0, -3]) linear_extrude(6)
        polygon([[dell_up + c, -eps], [dell_up + c, dell_catch], [dell_up + c + 0.5, dell_catch], [dell_up + c + 2, -eps]]);
}
// cut from the holder: the small tab's open slot, right through the block
module dell_slots() at_dell() {
    c = dell_fit;
    translate([-dell_tab_slot / 2, -dell_tab_y - c, -1]) cube([dell_tab_slot, dell_tab_y + c, dell_rail_z + 2]);
}
// the grille over the cone: 2 mm holes, 3.2 apart
module dell_grille() at_dell() for (i = [-3:3], j = [-3:3]) let(x = (i + (j % 2) / 2) * 3.2, y = j * 3.2 * 0.866)
    if (norm([x, y]) < dell_r - 3.5) translate([x, y, -wall - 1]) cylinder(d = 2, h = wall + 2, $fn = 16);

// ---------- tray ----------
// The board sits on four corner ledges, components down, battery up. A stop at each corner
// keeps it from sliding, and four fingers at the ends of the long sides snap their lips over
// its edges. Everything stays within 3 mm of the corners and 1 mm of the edges: the
// header's pins are in the middle of each end, and the battery holder in the middle.
module rtc_finger(sx, top = rtc_pcb_top) {   // sx = -1 left, +1 right; built at x = 0 (the board's edge)
    h = top + 0.1 - wall;            // finger up to the lip's underside
    mirror([sx < 0 ? 1 : 0, 0, 0]) {
        translate([0, 0, wall - eps]) cube([rtc_finger_t, rtc_finger_w, h + 1.2 + eps]);
        // lip: flat underneath, 45 deg on top so the board pushes the finger out
        translate([0, 0, wall + h]) rotate([90, 0, 0]) mirror([0, 0, 1])
            linear_extrude(rtc_finger_w) polygon([[eps, 0], [-rtc_lip, 0], [-rtc_lip, 0.4], [0, 0.4 + rtc_lip], [eps, 0.4 + rtc_lip]]);
    }
}
module rtc_pocket() {
    x0 = rtc_x0; y0 = rtc_y0; w = rtc_in[0]; l = rtc_in[1];
    for (cx = [0, 1], cy = [0, 1]) {
        lx = cx ? x0 + w - 3 : x0;
        // ledge under the corner
        translate([lx, cy ? y0 + l - 3 : y0, wall - eps]) cube([3, 3, rtc_ledge + eps]);
        // end stop just past the corner
        translate([lx, cy ? y0 + l : y0 - 1, wall - eps]) cube([3, 1, rtc_ledge + pcb_t + 0.5]);
        // finger beside the corner
        translate([cx ? x0 + w : x0, cy ? y0 + l - 0.5 - rtc_finger_w : y0 + 0.5, 0]) rtc_finger(cx ? 1 : -1);
    }
}
// ---------- the Ring Chime speaker's seat, under the lid ----------
// Built in its own frame, z measured down from the lid's underside. The foam touches the lid,
// squeezed to ring_fz; the rim sits below it, inside a short ring that hangs from the lid; the
// cap closes against the ring's end, pressing on the back of the rim, and screws into two
// posts beside the ring. A small hole in the cap's side lets the wires out: a dab of glue or
// Blu-Tack in it keeps the pocket sealed. For back_volume, a well goes further down from the
// cap's back half. The cap's front edge is cut back where it would sit on the screen's plug.
ring_fz  = ring_foam - ring_press;              // the foam, squeezed
ring_z1  = ring_fz + ring_rim;                  // the back of the rim: where the cap closes
ring_cav = [ring_in - 2 * ring_clamp, ring_depth - ring_rim + ring_air];   // the pocket: across, deep
ring_cap_t = 1.6;
ring_cap_h = ring_cav[1] + ring_cap_t;          // the cap, contact face to back
// the air behind the speaker: the pocket, less the speaker's frame and magnet behind the rim
// (all of it counted as solid, so the real figure is a little more), then the well under it
function seg_area(r, d) = r * r * acos(d / r) * PI / 180 - d * sqrt(r * r - d * d);   // a circle past a chord
ring_mag_r = [(ring_d - 2 * ring_clamp - 1) / 2, 7];
ring_mag_v = PI * (ring_depth - ring_rim) / 3 * (ring_mag_r[0] ^ 2 + ring_mag_r[0] * ring_mag_r[1] + ring_mag_r[1] ^ 2);
ring_air0  = PI * (ring_cav[0] / 2) ^ 2 * ring_cav[1] - ring_mag_v;
ring_well_yy = ring_face ? -ring_od : ring_well_y;   // on the face the well is the whole cap
ring_well_a = ring_face ? PI * (ring_cav[0] / 2) ^ 2 : seg_area(ring_cav[0] / 2, ring_well_y);
ring_well_t = 2;                                // the well's front wall
ring_well_max = ring_face ? 60 : H - wall - ring_z1 - ring_cap_h - ring_well_min;
ring_well  = back_volume * 1000 <= ring_air0 ? 0 : min(ring_well_max, (back_volume * 1000 - ring_air0) / ring_well_a);
ring_ear_r = ring_od / 2 + 2.6;                 // the screws, from the centre
ring_ears  = ring_face ? [90, 270] : [45, 225];  // and their angles: on the face, above and below
                                                // it, so the case is no wider for them
ring_ear_d = 7;
ring_head_up = 2;                               // the screw heads sit this far above the contact face
// the wire hole faces the amp: on the face, toward where the amp sits, seen from the front
amp_c = [amp_at[0] + amp_size[0] / 2, amp_at[1] + amp_size[1] / 2, wall + amp_ledge];
ring_wire_a = ring_face ? atan2(amp_c[1] * st + amp_c[2] * ct - ring_face_at[1], amp_c[0] - ring_face_at[0])
                        : atan2(amp_at[1] - ring_at[1], amp_at[0] - ring_at[0]);
// the holder's frame: z measured into the case from the inside of the lid, or of the face
module at_ring() {
    if (ring_face) on_face() translate([ring_face_at[0], ring_face_at[1], -wall]) mirror([0, 0, 1]) children();
    else translate([ring_at[0], ring_at[1], H - wall]) mirror([0, 0, 1]) children();
}
// and back: world shapes into the holder's frame
module to_ring() {
    if (ring_face) mirror([0, 0, 1]) translate([-ring_face_at[0], -ring_face_at[1], wall])
        multmatrix([[1, 0, 0, 0], [0, st, ct, 0], [0, -ct, st, 0], [0, 0, 0, 1]]) children();
    else mirror([0, 0, 1]) translate([-ring_at[0], -ring_at[1], -(H - wall)]) children();
}
module ring_holder() at_ring() difference() {
    union() {
        translate([0, 0, -eps]) cylinder(d = ring_od, h = ring_z1 + eps);
        for (a = ring_ears) rotate(a) translate([ring_ear_r, 0, -eps]) cylinder(d = 5.5, h = ring_z1 + eps);
    }
    translate([0, 0, -1]) cylinder(d = ring_in, h = ring_z1 + 2);
    for (a = ring_ears) rotate(a) translate([ring_ear_r, 0, ring_z1 - 5]) cylinder(d = board_tap, h = 5 + 1);
}
// the grille over the cone: 2 mm holes, 3.2 apart
module ring_grille_holes() at_ring() for (i = [-5:5], j = [-5:5]) let(x = (i + (j % 2) / 2) * 3.2, y = j * 3.2 * 0.866)
    if (norm([x, y]) < ring_grille - 1) translate([x, y, -wall - 1]) cylinder(d = 2, h = wall + 2, $fn = 16);
// the cap, in the holder's frame: its contact face at ring_z1, its back at ring_z1 + ring_cap_h
module ring_cap() difference() {
    union() {
        hull() {
            cylinder(d = ring_od, h = ring_cap_h);
            for (a = ring_ears) rotate(a) translate([ring_ear_r, 0, 0]) cylinder(d = ring_ear_d, h = ring_cap_h);
        }
        if (ring_well > 0) intersection() {
            cylinder(d = ring_od, h = ring_cap_h + ring_well);
            translate([-ring_od, ring_well_yy - ring_well_t, 0]) cube([2 * ring_od, 2 * ring_od, ring_cap_h + ring_well]);
        }
    }
    difference() {
        ring_cavity();
        in_cap_frame() lcd_keepout(1 + 1.2);     // keep 1.2 of wall over the plug
    }
    in_cap_frame() lcd_keepout(1);               // and 1 mm of air
    for (a = ring_ears) rotate(a) translate([ring_ear_r, 0, 0]) {
        translate([0, 0, -1]) cylinder(d = base_clear, h = ring_cap_h + 2);
        translate([0, 0, ring_head_up]) cylinder(d = base_head[0], h = ring_cap_h);
    }
    rotate(ring_wire_a) translate([ring_cav[0] / 2 - 1, 0, ring_cav[1] / 2]) rotate([0, 90, 0]) cylinder(d = 2.4, h = 10, $fn = 16);
}
// the air inside the cap, in its frame
module ring_cavity() {
    translate([0, 0, -1]) cylinder(d = ring_cav[0], h = ring_cav[1] + 1);
    if (ring_well > 0) intersection() {
        translate([0, 0, -1]) cylinder(d = ring_cav[0], h = ring_cav[1] + ring_well + 1);
        translate([-ring_od, ring_well_yy, -1]) cube([2 * ring_od, 2 * ring_od, ring_cav[1] + ring_well + 1]);
    }
}
module ring_cap_placed() at_ring() translate([0, 0, ring_z1]) ring_cap();
// world shapes into the cap's frame (contact face at z = 0, its back toward +z)
module in_cap_frame() translate([0, 0, -ring_z1]) to_ring() children();
// the speaker itself, foam squeezed
module ring_speaker() at_ring() {
    color("Black") difference() { cylinder(d = ring_d - 0.4, h = ring_fz); translate([0, 0, -1]) cylinder(d = ring_d - 6, h = ring_fz + 2); }
    color("DimGray") translate([0, 0, ring_fz]) cylinder(d = ring_d, h = ring_rim);
    color("DimGray") translate([0, 0, ring_fz + ring_rim - eps]) cylinder(d1 = ring_d - 2 * ring_clamp - 1, d2 = 14, h = ring_depth - ring_rim);
}

// The amp screws to two short standoffs at its speaker end, and its other end rests on a
// bar clear of the 7-pin row's solder joints.
amp_pcb_top = wall + amp_ledge + amp_t;
module amp_mount() {
    for (h = amp_holes) translate([amp_at[0] + h[0], amp_at[1] + h[1], wall - eps]) cylinder(d = 5, h = amp_ledge + eps);
    translate([amp_at[0] + 2, amp_at[1] + amp_size[1] - 6, wall - eps]) cube([amp_size[0] - 4, 1.5, amp_ledge + eps]);
}
module tray() {
    difference() {
        union() {
            intersection() { body(); below(split); }
            for (h = pi_holes) let(c = bw(h[0], h[1])) translate([c[0], c[1], wall - eps]) cylinder(d = 6, h = standoff + eps);
            rtc_pocket();
            amp_mount();
            for (p = pillars) translate([p[0], p[1], wall - eps]) cylinder(d = pillar_d, h = base_boss + eps);
            // the right wall is 1 mm thicker where the hook's groove goes
            if (back_corner == "hook") translate([xi1 - 1, hook_y[0] - 1.5, wall - eps]) cube([1 + eps, yi1 - hook_y[0] + 1.5 + eps, split - wall + eps]);
        }
        port_cuts();
        // hook: a recess the tab sits flush in, and the groove its lip clicks into. The recess
        // runs 1.4 mm below the tab so a small screwdriver can pull it out to open the case.
        if (back_corner == "hook") translate([X1 - hook_t - 0.1, hook_y[0] - 0.2, 1.2]) cube([hook_t + 1.1, hook_w + 0.4, split]);
        if (back_corner == "hook") translate([X1 - hook_t - 0.1 - hook_lip - 0.2, hook_y[0] - 0.2, hook_z0 - 0.2]) cube([hook_lip + 0.2 + eps, hook_w + 0.4, hook_lip + 0.9 + 0.5]);
        for (h = pi_holes) let(c = bw(h[0], h[1])) translate([c[0], c[1], pcb_bot - 6]) cylinder(d = board_tap, h = 7);
        // the corner screw: straight through, with its head sunk in underneath
        if (back_corner == "screw") translate([corner_at[0], corner_at[1], 0]) base_screw(pcb_bot + 1);
        for (h = amp_holes) translate([amp_at[0] + h[0], amp_at[1] + h[1], 0.8]) cylinder(d = board_tap, h = 5);
        translate([rtc_led_x, rtc_led_y, -1]) cylinder(d = rtc_led_d, h = wall + 2);
        for (p = pillars) translate([p[0], p[1], 0]) base_screw(wall + base_boss + 1);
        if (foot_dep > 0) for (f = feet) translate([f[0], f[1], -1]) cylinder(d = foot_d, h = foot_dep + 1);
    }
}

// ---------- fit test ----------
ft_x0 = Xb - 69 - 4;
ft_y0 = Yb - 48 - 4;
module fit_region() { translate([ft_x0, ft_y0, -1]) cube([X1 - ft_x0 + 1, D - ft_y0 + 1, pcb_top + 18]); }
module fit_test() {
    difference() {
        intersection() {
            union() { tray(); shell(); }
            fit_region();
        }
        // the corner post hangs from the lid, which the test leaves out
        if (back_corner == "screw") translate([corner_at[0], corner_at[1], pcb_top - eps]) cylinder(d = corner_d + 0.2, h = 20);
    }
}

// ---------- reference shapes ----------
module pi_one() {
    module at(bx, by) { translate([Xb - bx, Yb - by, 0]) rotate([0, 0, 180]) children(); }
    color("RoyalBlue") at(0, 0) translate([0, 0, pcb_bot]) cube([69, 48, pcb_t]);
    color("Silver") {
        at(9.7 - 3.75, -0.7) translate([0, 0, pcb_top]) cube([7.5, 5.7, 3]);        // micro USB
        at(18.3, -3.4) translate([0, 0, pcb_top]) cube([14.8, 12, 6]);             // HDMI
        at(36.2, -0.2) translate([0, 0, pcb_top]) cube([15, 14.5, 2]);             // microSD
        at(55.3, -3) translate([0, 0, pcb_top]) cube([8.9, 13.3, 5.5]);            // DC jack
        at(-5, 12.5) translate([0, 0, pcb_top]) cube([22.8, 16.9, 13.5]);          // Ethernet
        at(-5, 31.4) translate([0, 0, pcb_top]) cube([22.6, 6.2, 15]);             // USB-A
        at(65.2, 7) translate([0, 0, pcb_top]) cube([5.6, 2.2, 3.5]);              // power switch
    }
    color("Black") at(9.2, 41.4) translate([0, 0, pcb_top]) cube([50.8, 5, 8.5]);   // 40-pin header
    %at(9.2, 41.4) translate([0, 0, pcb_top]) cube([50.8, 5, 17]);                 // jumper plugs on it
}
module lcd() {
    on_face() {
        color("DarkGreen") translate([lcd_x0, lcd_u0, -wall - bezel_h - pcb_t]) cube([lcd_pcb[0], lcd_pcb[1], pcb_t]);
        color("Silver") translate([lcd_x0 + lcd_frame_at[0], lcd_u0 + lcd_pcb[1] - lcd_frame_at[1] - lcd_frame[1], -wall - bezel_h]) cube([lcd_frame[0], lcd_frame[1], bezel_h]);
        color("LightGreen") translate([lcd_x0 + lcd_va_at[0], lcd_u0 + lcd_pcb[1] - lcd_va_at[1] - lcd_va[1], -wall - 0.3]) cube([lcd_va[0], lcd_va[1], 0.2]);
        // parts behind the board
        color("DimGray") translate([lcd_x0, lcd_u0, -wall - lcd_depth]) cube([lcd_pcb[0], lcd_pcb[1], lcd_depth - bezel_h - pcb_t]);
        // what plugs into it: the harness on the 16x2's pin row; the SerLCD's Qwiic plug, and
        // the room for a programming adapter
        for (b = lcd_conn) %translate([lcd_x0 + b[0], lcd_u0 + lcd_pcb[1] - b[3], -wall - bezel_h - pcb_t - b[4]]) cube([b[1] - b[0], b[3] - b[2], b[4]]);
    }
}
// what the speaker's cap keeps out of: what plugs in (below), and the screen itself, grown by g
module lcd_keepout(g) {
    lcd_plug_zone(g);
    on_face() translate([lcd_x0 - g, lcd_u0 - g, -wall - lcd_depth - g]) cube([lcd_pcb[0] + 2 * g, lcd_pcb[1] + 2 * g, lcd_depth + g]);
}
// what plugs in, grown by g, and (b[5]) everything that far below it
module lcd_plug_zone(g) on_face() for (b = lcd_conn) let(g0 = b[5] > 0 ? 0 : g)
    translate([lcd_x0 + b[0] - g, lcd_u0 + lcd_pcb[1] - b[3] - b[5] - g0, -wall - bezel_h - pcb_t - b[4] - g]) cube([b[1] - b[0] + 2 * g, b[3] - b[2] + b[5] + g + g0, b[4] + 2 * g]);
module rtc() {
    x0 = rtc_x0 + rtc_fit / 2; y0 = rtc_y0 + rtc_fit / 2; z0 = wall + rtc_ledge;
    color("MediumBlue") translate([x0, y0, z0]) cube([rtc_size[0], rtc_size[1], pcb_t]);
    color("Red") translate([rtc_led_x - 0.8, rtc_led_y - 0.4, z0 - 0.8]) cube([1.6, 0.8, 0.8]);   // power LED, underneath
    // the battery holder sits toward the 4-pin end
    color("Silver") translate([x0 + rtc_size[0] / 2, y0 + rtc_size[1] / 2 + (rtc_turned ? -3 : 3), z0 + pcb_t]) cylinder(d = 21, h = 5.5);
    if (rtc_turned) {   // the 4-pin end at the front: straight pins up, and the jumpers' plugs on them
        hx = x0 + (rtc_size[0] - 4 * 2.54) / 2;
        color("Black") translate([hx, y0 + 0.5, z0 + pcb_t]) cube([4 * 2.54, 2.54, 2.5]);
        %translate([hx, y0 + 0.5, z0 + pcb_t + 2.5]) cube([4 * 2.54, 2.54, 14]);
    } else {
        hx = x0 + (rtc_size[0] - 6 * 2.54) / 2;   // 6 pins, 2.54 apart, centred on the end
        color("Black") translate([hx, y0 - 6, z0 - 2.5]) cube([6 * 2.54, 8, 2.5]);    // angled header, front
        %translate([hx, y0 - 20, z0 - 2.6]) cube([6 * 2.54, 14, 2.6]);               // jumper plugs on it
    }
}

// ---------- checks ----------
lcd_low_z = lcd_u0 * ct - (wall + lcd_depth) * st;   // the screen's lowest back corner
echo(str("Screen's lowest back corner ", lcd_low_z, " mm above the desk; floor top at ", wall));
assert(lcd_low_z > wall + 0.5, "screen hits the floor: raise lcd_u0");
assert(rtc_x0 + rtc_in[0] + rtc_finger_t < power_at[0] - 1, "clock pocket hits the Pi's power button: widen W_in");
assert(power_at[2] - power_hole / 2 - 1.2 > rtc_pcb_top + 0.4, "power guide ring hits the clock module");
assert(rtc_y1 + 1 < pillars[2][1] - pillar_d / 2, "clock pocket hits the back left pillar");
assert(min([for (f = feet) norm([f[0] - rtc_led_x, f[1] - rtc_led_y])]) > (foot_d + rtc_led_d) / 2 + 1, "clock LED hole sits under a foot");
assert(min([for (f = feet, p = pillars) norm([f[0] - p[0], f[1] - p[1]])]) > (foot_d + base_head[0]) / 2 + 1, "a foot covers a screw head");
assert(power_key != "hole" || power_at[1] + power_hole / 2 < pillars[2][1] - pillar_d / 2, "power hole cuts the back left pillar");
assert(power_key != "bar" || (key_y0 < power_at[1] - 0.5 && power_at[1] + 0.5 < key_y1), "the flat button's tip misses the Pi's button");
assert(power_key != "bar" || key_mid[1] - key_mid[0] > 5, "the flat button's wide part is too short");
assert(back_corner != "screw" || min([for (f = feet) norm([f[0] - corner_at[0], f[1] - corner_at[1]])]) > (foot_d + base_head[0]) / 2 + 1, "a foot covers the corner screw");
assert(back_corner != "screw" || corner_at[0] + corner_d / 2 < xi1 && corner_at[1] + corner_d / 2 < yi1, "corner post hits a wall");
assert(back_corner != "screw" || Xb - (9.7 - 3.75) < corner_at[0] - corner_tip / 2 - 0.4, "corner post's foot hits the micro USB jack");
// the screen's harness plug, its top back corner (the plug model below)
plug_u = lcd_u0 + lcd_pcb[1] - lcd_conn[0][2];
plug_w = wall + bezel_h + pcb_t + lcd_conn[0][4];
plug_y = plug_u * st + plug_w * ct;
assert(speaker != "transducer" || spk_at[1] - spk_d / 2 > plug_y - 1 || spk_z1 - spk_h > plug_u * ct - plug_w * st + 1, "transducer hits the screen's plug");
assert(speaker != "transducer" || spk_at[1] + spk_d / 2 + 1 < power_at[1] - (power_hole + 2.4) / 2, "transducer hits the power button guide");
assert(speaker != "transducer" || panel_y[1] < power_at[1] - (power_hole + 2.4) / 2, "speaker panel cuts the power button guide's post");
assert(speaker != "transducer" || panel_x[1] < bw(h3_bx[0], h3_bx[1])[0] - 20 - vent_w / 2 - 1, "speaker panel runs into the chip vents");
assert(speaker != "transducer" || spk_at[0] - spk_d / 2 > panel_x[0] && spk_at[0] + spk_d / 2 < panel_x[1] && spk_at[1] - spk_d / 2 > panel_y[0] && spk_at[1] + spk_d / 2 < panel_y[1], "transducer is off its panel");
assert(amp_at[1] + amp_size[1] <= Yb - 48 - 0.2, "amp runs under the Pi");
// the button: clear of the Ethernet jack, the transducer and the back wall
assert(!button || H - wall - btn_depth > pcb_top + 13.5 + 0.5 || btn_at[0] + 7.75 < Xb - 17.8, "button hits the Ethernet jack");
assert(!button || btn_at[1] + btn_nut / 2 <= yi1 + 0.01, "button's nut hits the back wall");
assert(speaker != "transducer" || !button || btn_at[0] - btn_nut / 2 > panel_x[1] + 2, "button's nut sits on the speaker panel");
// the screen's back face, its height above the floor at depth y
function lcd_back_z(y) = let(w = wall + lcd_depth, u = (y - w * ct) / st) u * ct - w * st;
assert(lcd_back_z(amp_at[1]) > amp_pcb_top + amp_parts + 0.5, "amp's parts hit the screen");
assert(lcd_back_z(amp_at[1] + 3) > amp_pcb_top + 5, "wires on the amp's speaker pads hit the screen");
echo(str("Above the amp's front edge: ", lcd_back_z(amp_at[1]) - amp_pcb_top, " mm"));
assert((lcd_hole_u0 + lcd_holes[1] + lcd_post_d * 0.71) * ct < H - wall, "screen's top posts reach the top: raise H");
// the screen fits between the walls, under the lid, and its posts stay off its frame
assert(lcd_cx + lcd_pcb[0] / 2 + 0.5 < xi1 && lcd_x0 - 0.5 > xi0, "screen's board hits the side walls: widen W_in");
assert((lcd_u0 + lcd_pcb[1]) * ct - (wall + bezel_h) * st < H - wall - 1, "screen's board hits the lid: raise H");
function rect_dist(p, r) = norm([max(r[0] - p[0], 0, p[0] - r[1]), max(r[2] - p[1], 0, p[1] - r[3])]);
lcd_frame_r = [lcd_x0 + lcd_frame_at[0], lcd_x0 + lcd_frame_at[0] + lcd_frame[0],
               lcd_u0 + lcd_pcb[1] - lcd_frame_at[1] - lcd_frame[1], lcd_u0 + lcd_pcb[1] - lcd_frame_at[1]];
echo(str("Screen's posts to its frame: ", min([for (h = lcd_hole_pts()) rect_dist(h, lcd_frame_r)]) - lcd_post_d / 2, " mm"));
assert(min([for (h = lcd_hole_pts()) rect_dist(h, lcd_frame_r)]) > lcd_post_d / 2 + 0.2, "screen's posts sit on its frame: make lcd_post_d smaller");
assert(lcd_va_at[0] >= lcd_frame_at[0] && lcd_va_at[1] >= lcd_frame_at[1] && lcd_va_at[0] + lcd_va[0] <= lcd_frame_at[0] + lcd_frame[0]
    && lcd_va_at[1] + lcd_va[1] <= lcd_frame_at[1] + lcd_frame[1], "screen's viewing area runs off its frame");
echo(str("Screen: ", screen, ", case ", H, " mm tall; the board's top edge ", (lcd_u0 + lcd_pcb[1]) * ct - (wall + bezel_h) * st, " mm above the desk"));

// the Dell speaker where it ends up (at = 0) or where it drops in (at = dell_slide)
module dell_speaker(at = 0) at_dell() translate([0, at, 0]) {
    color("DimGray") cylinder(r = dell_r, h = dell_cup[1]);
    color("DimGray") translate([-dell_wt, -dell_wings[1] / 2, 0]) cube([2 * dell_wt, dell_wings[1], dell_wings[2]]);
    color("DimGray") translate([-dell_tab[0] / 2, -dell_tab_y, 0]) cube([dell_tab[0], dell_tab[1] + 1, dell_wings[2]]);
    color("Black") {   // the latch: arm, upright and foot. The arm sits about 1 mm in from the rim
        translate([-dell_latch[0] / 2, dell_r - 1, 1.1]) cube([dell_latch[0], dell_latch[1] + 1, 1.3]);
        translate([-dell_latch[0] / 2, dell_up - dell_latch[4], 0]) cube([dell_latch[0], dell_latch[4], dell_latch[2]]);
        translate([-dell_latch[0] / 2, dell_up - eps, dell_latch[2] - 1.5]) cube([dell_latch[0], dell_latch[3], 1.5]);
    }
    %rotate(215) translate([dell_r - 1, -2, dell_wire - 2]) cube([9, 4, 4]);   // wire and its glue
}
module speaker_model() {
    if (speaker == "ring") { ring_speaker(); color("SlateGray") ring_cap_placed(); }
    if (speaker == "dell") dell_speaker();
    if (speaker == "transducer") transducer();
}
// the Dell speaker clears the screen's plug, the power button guide and the chip vents
dell_back = dell_at[1] + dell_up + dell_latch[3];
assert(speaker != "dell" || dell_at[1] - dell_r > plug_y + 1 || H - wall - dell_cup[1] > plug_u * ct - plug_w * st + 1, "Dell speaker hits the screen's plug");
assert(speaker != "dell" || dell_at[1] + dell_r + dell_slide < power_at[1] - (power_hole + 2.4) / 2 - 1 || dell_at[0] - dell_r > ring_x + 2 + 1, "Dell speaker hits the power button guide");
assert(speaker != "dell" || dell_at[0] - dell_latch[0] / 2 > ring_x + 2 + 1 || dell_back + dell_slide < power_at[1] - (power_hole + 2.4) / 2 - 1, "Dell speaker's latch hits the power button guide");
assert(speaker != "dell" || dell_at[0] + dell_wt + dell_fit + 2 < bw(h3_bx[0], h3_bx[1])[0] - 20 - vent_w / 2 - 0.4, "Dell speaker's rails run into the chip vents");
assert(speaker != "dell" || dell_at[0] - dell_wt - dell_fit - 2 > xi0 + 1, "Dell speaker's rails hit the left wall");
assert(speaker != "dell" || dell_at[1] - dell_tab_y - dell_fit - 1.2 > (H - wall) * tt + wall / ct + 1, "Dell speaker's front bridge runs into the screen face");
assert(speaker != "dell" || !button || btn_at[0] - btn_nut / 2 > dell_at[0] + dell_wt + dell_fit + 2 + 1 || btn_at[1] - btn_nut / 2 > dell_back + 1, "button's nut sits on the Dell speaker's rail");
echo(str("Dell speaker: cup bottom ", H - wall - dell_cup[1], " mm above the desk; latch's foot ends at y ", dell_back, "; plug ends at y ", plug_y));
// the Ring speaker's seat clears the walls, the chip vents, the screen face and the power button's fork
ring_reach = max(ring_od / 2, ring_ear_r + ring_ear_d / 2);
assert(speaker != "ring" || ring_face || ring_at[0] - ring_od / 2 > xi0 + 0.5 && ring_at[0] + max([for (a = ring_ears) ring_ear_r * cos(a)]) - ring_ear_d / 2 > xi0 + 0.5 && ring_at[0] + min([for (a = ring_ears) ring_ear_r * cos(a)]) - ring_ear_d / 2 > xi0 + 0.5, "Ring speaker's seat hits the left wall");
assert(speaker != "ring" || ring_face || ring_at[0] + max(ring_od / 2, max([for (a = ring_ears) ring_ear_r * cos(a)]) + ring_ear_d / 2) < bw(h3_bx[0], h3_bx[1])[0] - 20 - vent_w / 2 - 0.4, "Ring speaker's seat runs into the chip vents");
assert(speaker != "ring" || ring_face || ring_at[1] + min(-ring_od / 2, min([for (a = ring_ears) ring_ear_r * sin(a)]) - ring_ear_d / 2) > (H - wall) * tt + wall / ct + 1, "Ring speaker's seat runs into the screen face");
assert(speaker != "ring" || ring_face || ring_at[1] + max(ring_od / 2, max([for (a = ring_ears) ring_ear_r * sin(a)]) + ring_ear_d / 2) < key_y0 - key_fit - 1.6 - 1 || ring_at[0] - ring_reach > ring_x + 2 + 1, "Ring speaker's seat hits the power button's fork");
assert(speaker != "ring" || ring_cav[0] > ring_d - 2 * ring_clamp - 0.1, "Ring speaker's cap presses past ring_clamp");
assert(speaker != "ring" || ring_face || ring_well == 0 || ring_at[1] + ring_well_y - ring_well_t > Yb - 41.4 + 2, "Ring speaker's well hits the Pi's 40-pin header");
assert(speaker != "ring" || ring_face || ring_well == 0 || ring_at[1] + ring_well_y - ring_well_t > rtc_y0 + rtc_fit / 2 + 0.5 + 2.54 + 4, "Ring speaker's well hits the clock module's wires");
ring_air_v = ring_air0 + ring_well * ring_well_a;
ring_fit_note = back_volume * 1000 > ring_air_v + 50 ? str(" (", back_volume, " won't fit)") : "";
if (!ring_face) echo(str("Ring speaker: in the lid; cap's back ", H - wall - ring_z1 - ring_cap_h, " mm above the desk", ring_well > 0 ? str(", its well's ", H - wall - ring_z1 - ring_cap_h - ring_well, " (", ring_well, " deep)") : "",
    "; about ", round(ring_air_v / 100) / 10, " cm3 of air behind the speaker", ring_fit_note));
// on the face: clear of the screen's board and its posts, the lid, the floor and the clock
// module's wires. The cap's back is a disc ring_back deep, square to the face
ring_back = ring_z1 + ring_cap_h + ring_well;
function on_face_pt(u, w) = [u * st + w * ct, u * ct - w * st];   // a point up the face and into it: [y, z]
ring_low  = on_face_pt(ring_face_at[1] - ring_od / 2, wall + ring_back);   // the cap's back, lowest point
ring_top_u = ring_face_at[1] + max(ring_od / 2, ring_ear_r + ring_ear_d / 2);
if (ring_face) {
    assert(ring_face_at[0] + ring_od / 2 < lcd_x0 - 1 && ring_face_at[0] + ring_od / 2 < lcd_hole_pts()[0][0] - lcd_post_d / 2 - 1, "Ring speaker hits the screen's board or its posts");
    assert(on_face_pt(ring_top_u, wall)[1] < H - wall - 1, "Ring speaker's top screw reaches the lid: lower ring_face_u");
    assert(ring_low[1] > wall + 2, "Ring speaker's cap reaches the floor: raise ring_face_u or make back_volume smaller");
    assert(ring_low[0] < rtc_y0 - 2 || ring_face_at[0] - ring_od / 2 > rtc_x0 + rtc_in[0] + 1, "Ring speaker's cap reaches the clock module");
    echo(str("Ring speaker: on the face, left of the screen, its centre ", -ring_face_at[0], " mm left of the middle and ", ring_face_at[1],
        " up the face; its cap goes ", ring_back, " mm back (", ring_well, " of well), its lowest point ", ring_low[1], " mm above the desk at y ", ring_low[0],
        "; about ", round(ring_air_v / 100) / 10, " cm3 of air behind the speaker", ring_fit_note));
}
echo(str("Case: ", X1 - X0, " wide, ", D, " deep, ", H, " tall"));

// the transducer, its 26 mm face taped to the panel
spk_z1 = H - panel_t;                 // the panel's underside
module transducer() {
    color("Gainsboro") translate([spk_at[0], spk_at[1], spk_z1 - 7.5]) cylinder(d = spk_d, h = 7.5);
    color("Gainsboro") translate([spk_at[0], spk_at[1], spk_z1 - spk_h]) cylinder(d = 18, h = spk_h - 7.5 + eps);
    %translate([spk_at[0] - spk_d / 2 - 5, spk_at[1] - 3, spk_z1 - 7.5]) cube([5, 6, 5]);   // solder tabs and wires
}
module amp() {
    x0 = amp_at[0]; y0 = amp_at[1];
    color("Purple") translate([x0, y0, wall + amp_ledge]) cube([amp_size[0], amp_size[1], amp_t]);
    color("Purple") translate([x0 + 1, y0 + 1, amp_pcb_top]) cube([amp_size[0] - 2, amp_size[1] - 2, amp_parts]);
    // soldered wires: the 7-pin row at the back, the speaker pads at the front
    %translate([x0 + 0.8, y0 + amp_size[1] - 2.54 - 1.5, amp_pcb_top]) cube([amp_size[0] - 1.6, 3, 8]);
    %translate([x0 + 3, y0 + 3, amp_pcb_top]) cube([amp_size[0] - 6, 4, 5]);
}

// the button under the lid: body and nut, tabs and wires
module button_model() if (button) {
    color("Black") translate([btn_at[0], btn_at[1], H]) cylinder(d = 13, h = 5);
    color("DimGray") translate([btn_at[0], btn_at[1], H - wall - 2.5]) cylinder(d = btn_nut - 2, h = 2.5, $fn = 6);
    color("Black") translate([btn_at[0], btn_at[1], H - wall - 13]) cylinder(d = 15.5, h = 13);
    %translate([btn_at[0] - 6, btn_at[1] - 2, H - wall - btn_depth]) cube([12, 4, btn_depth - 13]);
}

// a nano Wi-Fi dongle in the USB-A port, for the previews and the overlap check
module dongle() {
    c = bw(-5, 34.5);   // the USB-A port's lip
    color("DimGray") translate([c[0], c[1] - dongle_body[0] / 2, pcb_top + 7.5 - dongle_body[1] / 2])
        cube([dongle_body[2], dongle_body[0], dongle_body[1]]);
}

// ---------- output ----------
if (part == "assembly") {
    color("SteelBlue") tray();
    color("LightSteelBlue") shell();
    pi_one(); lcd(); rtc(); dongle(); speaker_model(); amp(); button_model();
    if (power_key == "bar") color("Orange") power_key_bar();
}
if (part == "exploded") {
    color("SteelBlue") tray();
    pi_one(); rtc(); amp();
    translate([0, 0, H - 2]) { color("LightSteelBlue") shell(); lcd(); speaker_model(); button_model(); if (power_key == "bar") color("Orange") power_key_bar(); }
}
if (part == "section") {   // everything right of cut_x, seen from the left
    intersection() {
        union() { color("SteelBlue") tray(); color("LightSteelBlue") shell(); }
        translate([cut_x, -5, -5]) cube([100, D + 10, H + 10]);
    }
    intersection() {
        union() { pi_one(); lcd(); rtc(); speaker_model(); amp(); button_model(); }
        translate([cut_x, -5, -5]) cube([100, D + 10, H + 10]);
    }
}
if (part == "lid_inside") {   // the shell from underneath, with the speaker in place
    color("LightSteelBlue") shell(); speaker_model(); button_model();
}
if (part == "led_check") {   // the tray from above, the clock module see-through, its LED in red
    color("SteelBlue") tray();
    %translate([rtc_x0 + rtc_fit / 2, rtc_y0 + rtc_fit / 2, wall + rtc_ledge]) cube([rtc_size[0], rtc_size[1], pcb_t]);
    color("Red") translate([rtc_led_x, rtc_led_y, wall + rtc_ledge - 0.8]) cylinder(d = 2, h = 0.8);
    color("Black") translate([0, -9, 0]) linear_extrude(1) text("FRONT (screen side)", size = 5, halign = "center");
}
// a piece of the lid with only the speaker's holder, upside down as it prints: try the
// speaker's fit on it before printing the shell (about 15-20 min)
module speaker_test() if (ring_face) {   // the same piece, cut square to the face
    translate([0, 0, wall]) intersection() {
        to_ring() shell();
        let(r = ring_ear_r + ring_ear_d / 2 + 1, rx = ring_od / 2 + 2)
            translate([max(-rx, xi0 - ring_face_at[0] + eps), -r, -wall - 1]) cube([rx + min(rx, lcd_x0 - ring_face_at[0] - 0.5) , 2 * r, ring_z1 + wall + 2]);
    }
} else translate([0, 0, H]) rotate([180, 0, 0]) intersection() {
    shell();
    if (speaker == "ring") let(r = ring_ear_r + ring_ear_d / 2 + 1)
        translate([max(ring_at[0] - r, xi0 + eps), ring_at[1] - r, H - wall - ring_z1 - 1]) cube([2 * r, 2 * r, ring_z1 + wall + 2]);
    else translate([dell_at[0] - 17.5, dell_at[1] - 16.5, H - wall - 4]) cube([35, 36, wall + 5]);
}
if (part == "speaker_test") speaker_test();
if (part == "speaker_test_view") {   // the test piece with the speaker in place, and where it drops in
    color("LightSteelBlue") speaker_test();
    if (ring_face) translate([0, 0, wall]) to_ring() { ring_speaker(); color("SlateGray") at_ring() translate([0, 0, ring_z1 + 12]) ring_cap(); }
    else translate([0, 0, H]) rotate([180, 0, 0]) {
        if (speaker == "ring") { ring_speaker(); color("SlateGray") translate([0, 0, -12]) ring_cap_placed(); }
        else { dell_speaker(); %dell_speaker(dell_slide); }
    }
}
if (part == "tray") tray();
if (part == "shell") shell();
if (part == "fit_test") fit_test();
if (part == "tray_print") tray();
if (part == "shell_print") translate([0, 0, H]) rotate([180, 0, 0]) shell();
if (part == "fit_test_print") fit_test();
if (part == "speaker_test_print") speaker_test();
if (part == "cap_print") ring_cap();   // its flat contact face on the plate
if (part == "key_print") translate([-key_x0, -key_y0, -(power_at[2] - key_t / 2)]) power_key_bar();
if (part == "key_view") {   // the flat button in place: the shell cut away above it
    color("SteelBlue") tray();
    color("LightSteelBlue") intersection() { shell(); translate([X0 - 5, -5, -5]) cube([X1 - X0 + 10, D + 10, power_at[2] + key_t / 2 + key_fit + 4 + 5]); }
    color("Orange") power_key_bar();
    pi_one(); rtc();
}
