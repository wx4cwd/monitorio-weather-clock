// Weather Clock Case
// A desk wedge for a monitor-io box turned weather clock: an Orange Pi One, the monitor-io
// 16x2 screen (Winstar WH1602B-CFH-JT#, RGB backlight) and a ZS-042 / HW-84 DS3231 clock
// module. Replaces the original monitor-io case, which covers every port.
//
// Layout, from the front: the screen on a face that leans back (20 deg), then the Pi lying
// flat behind it with its 40-pin header toward the screen. Every port stays open:
//   back        micro USB, full-size HDMI, microSD (with a fingernail scoop), DC barrel jack
//   right side  Ethernet, USB-A (a nano Wi-Fi dongle stays plugged in and pokes out here)
// Power comes in on the barrel jack, 5 V 2 A. The micro USB is OTG only: the Orange Pi One
// user manual says it "cannot be used as power input".
// The clock module snaps into a clip on the floor, left of the Pi, battery side up.
// Speaker: an Adafruit 1785 surface transducer sticks under a thinner panel on the lid's
// left half and makes the lid the speaker; its MAX98357A I2S amp screws to two short
// standoffs on the floor in front of the Pi, under the 40-pin header. An optional 16 mm button goes through the lid at the
// back right (button = true).
// A 3 mm hole in the left wall lines up with the Pi's power button: push a paperclip or a
// 2 mm hex key straight in, about 30 mm, and a ring inside guides it onto the button.
//
// Parts
//   tray    Floor, the low walls, the Pi's standoffs, and the clips for the clock module
//           and the amp's standoffs.
//           Underneath: four rubber foot pockets and three countersunk screw holes.
//   shell   Everything above the board: the walls, the top, the screen face with the
//           screen's window and posts, and three pillars that come down to the floor and
//           take the screws from underneath. The port openings are notches open at the
//           bottom edge, so the shell lowers straight down over the ports. The back right
//           corner, where the Pi leaves no room for a screw, has a springy tab in the right
//           wall that clicks into a groove in the tray. To open the case, take out the three
//           screws, then ease the tab out from below with a small flat screwdriver.
//   fit_test  The back and right walls with the Pi's standoffs only, about 45 min to print.
//           Print this first: if the Pi drops onto its standoffs and every plug goes in,
//           print the rest.
//
// The board's numbers are NOT from an official drawing: Orange Pi never published a
// dimensioned one. Holes and ports were scaled from Orange Pi's own top-view photos,
// good to about +-1 mm, so the openings have extra room (port_fit). Change them below
// if your calipers disagree, then print fit_test again.
// The screen's numbers ARE from Winstar's drawing (WH1602B-CFH-JT# spec, page 9).
//
// Hardware
//   4x M2.5 x 6 pan or socket head   Pi to the standoffs (self tapping)
//   4x M2 x 6 pan or socket head     screen to its posts (self tapping)
//   3x #4 x 3/8" flat head           shell to tray, from underneath (or M2.5 x 10)
//   4x rubber bumpers                8 mm across, about 2 mm tall (3M SJ5302 or similar)
//   2x M2.5 x 5 pan head              amp to its standoffs (self tapping)
//   Adafruit 1785 transducer, MAX98357A amp, and optionally an Adafruit 1505 16 mm button
//
// Units mm. X across (+X = right, facing the screen), Y front to back (0 = the front
// bottom edge), Z up (0 = the desk, not counting the feet).

/* [Part] */
part = "assembly"; // [assembly, exploded, lid_inside, tray, shell, fit_test, tray_print, shell_print, fit_test_print, section]
cut_x = -37;       // section: where the cut is (-37 = through the clock module)

/* [Case] */
tilt     = 20;     // screen face, back from vertical
H        = 47;     // overall height
D        = 95;     // overall depth: room between the screen and the Pi for the amp and
                   // the screen's jumper wires
W_in     = 100;    // inside width: screen 80 plus room for the two front pillars
wall     = 2.5;
case_r   = 2.5;    // outside edge radius

/* [Orange Pi One] */
standoff = 5;      // floor to the bottom of the board: leads underneath stick out 2-3 mm
pcb_t    = 1.6;
side_gap = 2.2;    // board edge to the right wall. Ethernet and USB-A stick out ~4-6 mm past
                   // the board, so their faces end about flush with the outside
back_gap = 0.5;    // board edge to the back wall. HDMI sticks out ~3.4 mm
port_fit = 0.5;    // room around each port: the positions are +-1 mm estimates
m25_tap  = 2.1;    // M2.5 self tapping into the standoffs

/* [Wi-Fi dongle] */
// A nano dongle (the RTL8188EUS one is about 15 x 7 mm) stays plugged into the USB-A port and
// pokes out the right side. Its body starts at the port's lip, which sits about at the outside
// of the wall, so the opening there is widened to let a body up to this size through.
dongle   = [8.5, 16.5];   // width, height of the opening at the USB-A port
dongle_body = [7, 15, 18];  // the reference model: width, height, how far it sticks out

/* [Screen: Winstar WH1602B-CFH-JT#] */
lcd_pcb   = [80, 36];
lcd_u0    = 10;    // the board's bottom edge, up the face from its foot
bezel_h   = 8.9;   // metal frame front to board front: 8.6 on the 2007 sheet, 8.9 on later
                   // drawings. The posts use 8.9; with an 8.6 frame it floats 0.3 off the glass
lcd_depth = 13.5;  // overall, frame front to the back of the parts behind the board
lcd_holes = [75, 31];   // 4x 2.5 mm holes, each 2.5 mm in from both edges
lcd_va    = [66, 16];   // viewing area
lcd_va_at = [7.55, 10.3];  // viewing area's left and top edge, from the board's left and top
lcd_post_d = 4.6;  // the pads are 5.0; the frame starts 4.95 in from the left edge
m2_tap    = 1.7;
win_bevel = 45;    // the window's edges slope this far from straight through the whole wall,
                   // so looking down at the screen the edge doesn't hide the top row

/* [Clock module: ZS-042 / HW-84] */
rtc_size  = [22, 38];   // measure yours: sellers list 37-38 x 22
rtc_fit   = 0.6;
rtc_ledge = 3.5;   // the board rests on corner ledges, components down, battery up
rtc_finger_t = 1.0;     // the four snap fingers: thin enough to bend in PETG
rtc_lip   = 0.6;   // how far each finger's lip reaches over the board's edge

/* [Power button] */
power_hole = 3.0;  // a paperclip or a 2 mm hex key goes through it to the Pi's power button

/* [Back corner hook] */
hook_w    = 7.6;   // the springy tab on the shell's right wall, at the back corner
hook_t    = 1.4;
hook_lip  = 0.7;
hook_top  = 18;    // where the tab joins the wall: taller bends more easily

/* [Speaker: Adafruit 1785 surface transducer + MAX98357A amp] */
// The transducer has no cone: stuck to the lid, it makes the lid the speaker. Its size is
// from its datasheet: a 26 mm body 7.5 mm tall with an 18 mm step, 12.5 mm overall.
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
amp_at    = [16, 21];    // the board's front left corner, on the floor in front of the Pi,
                         // under the header's pins 27 to 39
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
s4_pilot = 2.3;
s4_clear = 3.0;
s4_head  = 6.0;
pillar_d = 6.5;

/* [Underneath] */
foot_d   = 8.6;
foot_dep = 0.6;

/* [Vents] */
vent_w = 1.6;

$fn = 40;
sph = 20;
eps = 0.01;

// ---------- derived ----------
st = sin(tilt); ct = cos(tilt); tt = tan(tilt);
xi0 = -W_in / 2;  xi1 = W_in / 2;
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
back_ports = [
    [9.7,  11.5, -2.2, 5.6],    // micro USB OTG: room for the plug's overmold
    [25.7, 14.8 + 2 * port_fit, -port_fit, 6 + port_fit],   // HDMI
    [43.7, 14,   -0.8, 2.8],    // microSD
    [59.75, 9 + 2 * port_fit, -port_fit, 11 + port_fit]];   // DC jack, 5 V in
// right edge: [by center, opening width, opening bottom, opening top]
side_ports = [
    [20.95, 16.9 + 2 * port_fit, -port_fit, 13.5 + port_fit],   // Ethernet
    [34.5,  max(6.2 + 2 * port_fit, dongle[0]), -port_fit,
            max(15 + port_fit, dongle[1] - port_fit)]];             // USB-A, stands on its side
sd_bx  = 43.7;
h3_bx  = [30, 30];                   // the H3 chip, for the vents

// the inside profile, inset d from the outside, in (Y, Z)
function inset_pts(d) = [[d * tt + d / ct, d], [D - d, d], [D - d, H - d], [(H - d) * tt + d / ct, H - d]];
function face_y(z) = z * tt + wall / ct;   // inside of the screen face at height z

// pillars: two at the front corners beside the screen, one at the back left. The back
// right corner is the board's, so that side is held by the other three.
pillar_y0 = face_y(split) + pillar_d / 2 + 0.3;
pillars = [[xi0 + 4, pillar_y0], [xi1 - 4, pillar_y0], [xi0 + 4, yi1 - 3.5]];

// clock module pocket, against the left wall, header end toward the front. The left
// fingers keep 1 mm from the wall so they can bend out as the board snaps in.
rtc_in = rtc_size + [rtc_fit, rtc_fit];
rtc_x0 = xi0 + 1 + rtc_finger_t;     // inside of the pocket
rtc_y1 = pillars[2][1] - pillar_d / 2 - 0.4 - 1;   // 1 mm end stops behind it
rtc_y0 = rtc_y1 - rtc_in[1];
rtc_pcb_top = wall + rtc_ledge + pcb_t;

// the Pi's power button sticks out of its left edge, 8.2 mm from the port edge (estimate)
power_at = [Xb - 69 - 1.8, Yb - 8.2, pcb_top + 1.75];   // the button's face
ring_x   = -29;                      // guide ring for the paperclip, short of the button

// back right corner hook: [y from, y to] along the right wall
hook_y = [yi1 - 2 - hook_w, yi1 - 2];
hook_z0 = 2.6;                       // the tab's bottom

feet = [[X0 + 9, 9], [X1 - 9, 9], [X0 + 9, D - 9], [X1 - 9, D - 9]];

// ---------- helpers ----------
module csk4(len = 10) {   // 82 deg countersink, head at z = 0 facing -Z, shank going +Z
    translate([0, 0, -1]) cylinder(d = s4_clear, h = len + 1);
    translate([0, 0, -eps]) cylinder(d1 = s4_head, d2 = s4_clear, h = ((s4_head - s4_clear) / 2) / tan(41) + eps);
    translate([0, 0, -5]) cylinder(d = s4_head, h = 5);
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
    let(c = bw(sd_bx, 0)) translate([c[0], D - 1.3, pcb_top + 1]) rotate([-90, 0, 0])
        hull() for (dx = [-6, 6]) translate([dx, 0, 0]) cylinder(r = 3.5, h = 5);
}

// ---------- screen ----------
lcd_x0 = -lcd_pcb[0] / 2;
function lcd_hole_pts() = [for (sx = [-1, 1], su = [0, 1]) [sx * lcd_holes[0] / 2, lcd_u0 + 2.5 + su * lcd_holes[1]]];
module lcd_posts() {
    on_face() for (h = lcd_hole_pts()) translate([h[0], h[1], -wall - bezel_h]) linear_extrude(bezel_h + 0.5) teardrop(lcd_post_d / 2);
}
module lcd_post_holes() {
    on_face() for (h = lcd_hole_pts()) translate([h[0], h[1], -wall - bezel_h - 1]) cylinder(d = m2_tap, h = 7 + 1);
}
module lcd_window() {
    va0 = [lcd_x0 + lcd_va_at[0], lcd_u0 + lcd_pcb[1] - lcd_va_at[1] - lcd_va[1]];
    b = wall * tan(win_bevel);
    // one sloped frame on all four sides. Printed upside down, the bottom edge's slope is
    // 25 deg from flat, a bit steeper than the 20 deg of a straight cut, so it bridges as well
    on_face() hull() {
        translate([va0[0], va0[1], -wall - 1]) cube([lcd_va[0], lcd_va[1], 1]);
        translate([va0[0] - b, va0[1] - b, -eps]) cube([lcd_va[0] + 2 * b, lcd_va[1] + 2 * b, 1]);
    }
}

// ---------- shell ----------
module pillar(p, z0) {
    // round below the split, tied to the nearest walls above it
    translate([p[0], p[1], z0]) cylinder(d = pillar_d, h = H - z0);
    hull() {
        translate([p[0], p[1], split]) cylinder(d = pillar_d, h = H - split);
        translate([p[0] < 0 ? xi0 - 1 : xi1 + 1 - pillar_d, p[1] - pillar_d / 2, split]) cube([pillar_d, pillar_d, H - split]);
    }
}
// guide ring near the power button, held up by a web from the top
module power_guide() {
    hull() {
        translate([ring_x, power_at[1], power_at[2]]) rotate([0, 90, 0]) cylinder(d = power_hole + 2.4, h = 2);
        translate([ring_x, power_at[1] - (power_hole + 2.4) / 2, H - wall - eps]) cube([2, power_hole + 2.4, eps]);
    }
}
module power_cuts() {
    translate([X0 - 1, power_at[1], power_at[2]]) rotate([0, 90, 0]) {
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
                union() { for (p = pillars) pillar(p, wall + 0.2); lcd_posts(); power_guide(); }
                inner();
            }
        }
        port_cuts();
        power_cuts();
        hook_frees();
        speaker_panel();
        lcd_window();
        lcd_post_holes();
        for (p = pillars) translate([p[0], p[1], wall]) cylinder(d = s4_pilot, h = 12);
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
    hook_tab();
    spk_guides();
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

// ---------- tray ----------
// The board sits on four corner ledges, components down, battery up. A stop at each corner
// keeps it from sliding, and four fingers at the ends of the long sides snap their lips over
// its edges. Everything stays within 3 mm of the corners and 1 mm of the edges: the
// header's pins are in the middle of each end, and the battery holder in the middle.
module rtc_finger(sx, top = rtc_pcb_top) {   // sx = -1 left, +1 right; built at x = 0 (the board's edge)
    h = top + 0.1 - wall;            // finger up to the lip's underside
    mirror([sx < 0 ? 1 : 0, 0, 0]) {
        translate([0, 0, wall - eps]) cube([rtc_finger_t, 4, h + 1.2 + eps]);
        // lip: flat underneath, 45 deg on top so the board pushes the finger out
        translate([0, 0, wall + h]) rotate([90, 0, 0]) mirror([0, 0, 1])
            linear_extrude(4) polygon([[eps, 0], [-rtc_lip, 0], [-rtc_lip, 0.4], [0, 0.4 + rtc_lip], [eps, 0.4 + rtc_lip]]);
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
        translate([cx ? x0 + w : x0, cy ? y0 + l - 4.5 : y0 + 0.5, 0]) rtc_finger(cx ? 1 : -1);
    }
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
            // the right wall is 1 mm thicker where the hook's groove goes
            translate([xi1 - 1, hook_y[0] - 1.5, wall - eps]) cube([1 + eps, yi1 - hook_y[0] + 1.5 + eps, split - wall + eps]);
        }
        port_cuts();
        // hook: a recess the tab sits flush in, and the groove its lip clicks into. The recess
        // runs 1.4 mm below the tab so a small screwdriver can pull it out to open the case.
        translate([X1 - hook_t - 0.1, hook_y[0] - 0.2, 1.2]) cube([hook_t + 1.1, hook_w + 0.4, split]);
        translate([X1 - hook_t - 0.1 - hook_lip - 0.2, hook_y[0] - 0.2, hook_z0 - 0.2]) cube([hook_lip + 0.2 + eps, hook_w + 0.4, hook_lip + 0.9 + 0.5]);
        for (h = pi_holes) let(c = bw(h[0], h[1])) translate([c[0], c[1], pcb_bot - 6]) cylinder(d = m25_tap, h = 7);
        for (h = amp_holes) translate([amp_at[0] + h[0], amp_at[1] + h[1], 0.8]) cylinder(d = m25_tap, h = 5);
        for (p = pillars) translate([p[0], p[1], 0]) csk4(wall + 1);
        for (f = feet) translate([f[0], f[1], -1]) cylinder(d = foot_d, h = foot_dep + 1);
    }
}

// ---------- fit test ----------
ft_x0 = Xb - 69 - 4;
ft_y0 = Yb - 48 - 4;
module fit_region() { translate([ft_x0, ft_y0, -1]) cube([X1 - ft_x0 + 1, D - ft_y0 + 1, pcb_top + 18]); }
module fit_test() {
    intersection() {
        union() { tray(); shell(); }
        fit_region();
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
        at(55.3, -3) translate([0, 0, pcb_top]) cube([8.9, 13.3, 11]);             // DC jack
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
        color("Silver") translate([lcd_x0 + 4.95, lcd_u0 + lcd_pcb[1] - 5.7 - 25.2, -wall - bezel_h]) cube([71.2, 25.2, bezel_h]);
        color("LightGreen") translate([lcd_x0 + lcd_va_at[0], lcd_u0 + lcd_pcb[1] - lcd_va_at[1] - lcd_va[1], -wall - 0.3]) cube([lcd_va[0], lcd_va[1], 0.2]);
        // parts behind the board
        color("DimGray") translate([lcd_x0, lcd_u0, -wall - lcd_depth]) cube([lcd_pcb[0], lcd_pcb[1], lcd_depth - bezel_h - pcb_t]);
        // the harness plug on the 18-pin row along the top edge
        %translate([lcd_x0 + 8 - 1.3, lcd_u0 + lcd_pcb[1] - 2.5 - 1.3, -wall - bezel_h - pcb_t - 20]) cube([43.18 + 2.6, 2.6, 20]);
    }
}
module rtc() {
    x0 = rtc_x0 + rtc_fit / 2; y0 = rtc_y0 + rtc_fit / 2; z0 = wall + rtc_ledge;
    color("MediumBlue") translate([x0, y0, z0]) cube([rtc_size[0], rtc_size[1], pcb_t]);
    color("Silver") translate([x0 + rtc_size[0] / 2, y0 + rtc_size[1] / 2 + 3, z0 + pcb_t]) cylinder(d = 21, h = 5.5);
    hx = x0 + (rtc_size[0] - 6 * 2.54) / 2;   // 6 pins, 2.54 apart, centred on the end
    color("Black") translate([hx, y0 - 6, z0 - 2.5]) cube([6 * 2.54, 8, 2.5]);    // angled header, front
    %translate([hx, y0 - 20, z0 - 2.6]) cube([6 * 2.54, 14, 2.6]);               // jumper plugs on it
}

// ---------- checks ----------
lcd_low_z = lcd_u0 * ct - (wall + lcd_depth) * st;   // the screen's lowest back corner
echo(str("Screen's lowest back corner ", lcd_low_z, " mm above the desk; floor top at ", wall));
assert(lcd_low_z > wall + 0.5, "screen hits the floor: raise lcd_u0");
assert(rtc_x0 + rtc_in[0] + rtc_finger_t < power_at[0] - 1, "clock pocket hits the Pi's power button: widen W_in");
assert(power_at[2] - power_hole / 2 - 1.2 > rtc_pcb_top + 0.4, "power guide ring hits the clock module");
assert(rtc_y1 + 1 < pillars[2][1] - pillar_d / 2, "clock pocket hits the back left pillar");
assert(power_at[1] + power_hole / 2 < pillars[2][1] - pillar_d / 2, "power hole cuts the back left pillar");
// the screen's harness plug, its top back corner (the plug model below)
plug_u = lcd_u0 + lcd_pcb[1] - 2.5 + 1.3;
plug_w = wall + bezel_h + pcb_t + 20;
plug_y = plug_u * st + plug_w * ct;
assert(spk_at[1] - spk_d / 2 > plug_y - 1 || spk_z1 - spk_h > plug_u * ct - plug_w * st + 1, "transducer hits the screen's plug");
assert(spk_at[1] + spk_d / 2 + 1 < power_at[1] - (power_hole + 2.4) / 2, "transducer hits the power button guide");
assert(panel_y[1] < power_at[1] - (power_hole + 2.4) / 2, "speaker panel cuts the power button guide's post");
assert(panel_x[1] < bw(h3_bx[0], h3_bx[1])[0] - 20 - vent_w / 2 - 1, "speaker panel runs into the chip vents");
assert(spk_at[0] - spk_d / 2 > panel_x[0] && spk_at[0] + spk_d / 2 < panel_x[1] && spk_at[1] - spk_d / 2 > panel_y[0] && spk_at[1] + spk_d / 2 < panel_y[1], "transducer is off its panel");
assert(amp_at[1] + amp_size[1] <= Yb - 48 - 0.2, "amp runs under the Pi");
// the button: clear of the Ethernet jack, the transducer and the back wall
assert(!button || H - wall - btn_depth > pcb_top + 13.5 + 0.5 || btn_at[0] + 7.75 < Xb - 17.8, "button hits the Ethernet jack");
assert(!button || btn_at[1] + btn_nut / 2 <= yi1 + 0.01, "button's nut hits the back wall");
assert(!button || btn_at[0] - btn_nut / 2 > panel_x[1] + 2, "button's nut sits on the speaker panel");
// the screen's back face, its height above the floor at depth y
function lcd_back_z(y) = let(w = wall + lcd_depth, u = (y - w * ct) / st) u * ct - w * st;
assert(lcd_back_z(amp_at[1]) > amp_pcb_top + amp_parts + 0.5, "amp's parts hit the screen");
assert(lcd_back_z(amp_at[1] + 3) > amp_pcb_top + 5, "wires on the amp's speaker pads hit the screen");
echo(str("Above the amp's front edge: ", lcd_back_z(amp_at[1]) - amp_pcb_top, " mm"));
assert((lcd_u0 + lcd_holes[1] + 2.5 + lcd_post_d * 0.71) * ct < H - wall, "screen's top posts reach the top: raise H");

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
    pi_one(); lcd(); rtc(); dongle(); transducer(); amp(); button_model();
}
if (part == "exploded") {
    color("SteelBlue") tray();
    pi_one(); rtc(); amp();
    translate([0, 0, 45]) { color("LightSteelBlue") shell(); lcd(); transducer(); button_model(); }
}
if (part == "section") {   // everything right of cut_x, seen from the left
    intersection() {
        union() { color("SteelBlue") tray(); color("LightSteelBlue") shell(); }
        translate([cut_x, -5, -5]) cube([100, D + 10, H + 10]);
    }
    intersection() {
        union() { pi_one(); lcd(); rtc(); transducer(); amp(); button_model(); }
        translate([cut_x, -5, -5]) cube([100, D + 10, H + 10]);
    }
}
if (part == "lid_inside") {   // the shell from underneath, with the transducer on its panel
    color("LightSteelBlue") shell(); transducer(); button_model();
}
if (part == "tray") tray();
if (part == "shell") shell();
if (part == "fit_test") fit_test();
if (part == "tray_print") tray();
if (part == "shell_print") translate([0, 0, H]) rotate([180, 0, 0]) shell();
if (part == "fit_test_print") fit_test();
