// case.scad - outdoor enclosure for the rns-gateway: carrier board, Heltec, one 18650.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Render one part:  openscad -D 'part="base"' -o stl/base.stl case.scad
// Parts: base, lid, plunger, boot, bumper, stand, assembly (preview with stand-in contents).
// The pole clamp and wall plate fit every box and print from ../mounts/mount.scad.
//
// Frame: x along the cell, y across, z up; (0,0,0) is the inside corner of the
// floor. Mounted upright (on a pole, a wall or the sill stand: the shared mount
// socket on its back, ../mounts/), the x=0 wall faces the ground (cable gland
// and vent point down, so water runs off them) and the x=max wall faces the sky,
// under the solar panel, which is mounted above the box and shades it from rain.
// The lid is the front, laid out as in the user's sketch: the label at the top,
// then the four lights with their names under them and the button to their
// right, on the indicator board clipped to the lid's underside. The lid is a
// door: hinged on the right (seen from the front), latched on the left, where the
// antenna stands up from an SMA bulkhead near the top of the side wall.
//
// Rules this file is held to (hardware/README.md, E1-E11):
//   - closes on two latches against a hinge, no screws to open it; the gasket's
//     squeeze is set by a hard stop, not by how hard anyone pushes
//   - every part inside goes in one way only: the board's two locating pegs
//     differ in size, the Heltec's tray is shaped to its outline
//   - built for drops: 5 mm walls, 8 mm outer corner radius, TPU corner bumpers,
//     the cell held from above by a lid rib, the boards clamped by lid posts
//     rather than by snaps that a fall could spring
// Everything that still needs a real part measured is marked VERIFY.

use <cradle.scad>
use <../mounts/mount.scad>
include <../mounts/mount_dims.scad>

part = "assembly";
$fn = 64;

// ---- contents (mm) -------------------------------------------------------------
board   = [106, 47, 1.6];     // carrier rev B and C, from carrier.kicad_pcb (rev A: 90 wide, no card socket)
standoff = 4.0;               // floor to carrier underside: clears the WAGO's pins and the holder's pegs
cell_top = 21.5;              // VERIFY: Keystone 1042 + 18650, top of cell above the board's top face
parts_top = 4.2;              // tallest part besides the cell (inductor L1), from the STEP export
heltec  = [51.7, 25.4, 10.7]; // Heltec WiFi LoRa 32 V4 envelope, from Heltec's drawing
heltec_floor = 3.0;           // tray floor to Heltec underside (clears bottom-side parts)
heltec_pcb_top = 1.6;         // VERIFY: Heltec underside to its PCB top face (where the clamp posts land)
cable_gap = 9.0;              // carrier's connector edge to the Heltec tray: room for the PicoBlade plugs to bend

// Locating holes on the carrier (board-local, KiCad's frame: y down from the connector edge)
H1 = [3.0, 3.0, 3.2];
H2 = [87.0, 21.5, 2.5];

// Indicator board (../indicator/layout.py, same numbers): parts face up against the
// lid's underside. Board-local coordinates are KiCad's top view, x right and y
// down, which is also how the board looks through the lid from the front. Seen
// from the front, up is +x and right is -y, so local (x, y) -> case
// (ind_at.x - y, ind_at.y - x).
ind = [70, 20, 1.6];
ind_at = [80.0, 78.3];        // case (x, y) of the board's top-left corner seen from the front
ind_gap = 4.9;                // lid underside to the board's parts face: clears the switch body
ind_leds = [11.0, 24.0, 37.0, 50.0];   // LED x (layout.py LED_X); all at y = ind_led_y
ind_led_y = 4.0;
ind_sw = [63.0, 9.5];         // tactile switch centre (layout.py SW)
sw_top = 5.0;                 // VERIFY: switch actuator top above the board (6 x 6 x 5 mm part)
IH1 = [66.5, 17.5, 2.2];      // locating holes (layout.py HOLES): different sizes, one way in
IH2 = [12.0, 17.0, 2.7];
light_names = ["Power", "Activity", "Battery", "Fault"];
function on_ind(p) = [ind_at[0] - p[1], ind_at[1] - p[0]];

// ---- shell -----------------------------------------------------------------------
wall = 5.0;
floor_t = 3.0;
lid_t = 3.5;
r_out = 8.0;                  // outer vertical corner radius: big, so a corner drop spreads the load
clr = 2.0;                    // contents to inner wall
tray_wall = 1.6;

inner = [clr + board[0] + clr,
         clr + board[1] + cable_gap + tray_wall + heltec[1] + tray_wall + clr,
         // tall enough for the cell, and for the indicator board's locating pegs (1.8 mm
         // through its back) to clear the cell's top by 0.4 mm
         standoff + board[2] + max(cell_top + 2.6, cell_top + 2.2 + ind[2] + ind_gap)];
outer = [inner[0] + 2 * wall, inner[1] + 2 * wall, floor_t + inner[2]];
r_in = r_out - wall;

// carrier board placement: board-local (x, y) -> case (bx + x, by + board_y - y)
bx = clr; by = clr;
board_z = standoff;                       // underside
board_top = standoff + board[2];
function on_board(p) = [bx + p[0], by + board[1] - p[1]];

// Heltec tray, behind the carrier's connector edge, over J2/J3
tray = [heltec[0] + 2 * tray_wall + 0.6, heltec[1] + 2 * tray_wall + 0.6];
tray_at = [bx + 34, by + board[1] + cable_gap];
heltec_at = [tray_at[0] + tray_wall + 0.3, tray_at[1] + tray_wall + 0.3, heltec_floor];

// ---- seal ------------------------------------------------------------------------
cord = 2.0;                   // TPU or silicone cord gasket, laid in the groove
groove_w = 2.4;
groove_d = 2.6;
squeeze = 0.25;               // fraction of the cord's height the closed lid compresses
tongue = groove_d - cord * (1 - squeeze);  // tongue length below the lid's hard-stop face
assert(tongue > 0.6 && tongue < groove_d - 0.8, "tongue must squeeze the cord without bottoming out");
echo(str("gasket: ", cord, " mm cord squeezed ", squeeze * 100, " % by a ", tongue, " mm tongue"));

// ---- latches -----------------------------------------------------------------------
latch_L = 14.0;               // free length of each cantilever arm
latch_t = 2.2;
latch_w = 12.0;
catch_d = 1.0;                // catch's outward reach from the wall
latch_gap = 0.3;
latch_y = catch_d - 0.2;      // how far the arm bends to pass the catch
strain = 1.5 * latch_t * latch_y / (latch_L * latch_L);
// ASA yields around 4-5 % strain; a latch meant to be opened hundreds of times
// should stay under half of that.
assert(strain < 0.02, str("latch strain too high: ", strain));
echo(str("latch: bends ", latch_y, " mm, peak strain ", round(strain * 1000) / 10, " % (ASA, keep under 2 %)"));
latch_xs = [outer[0] * 0.25, outer[0] * 0.6];    // the upper one 12 mm clear of the antenna's nut
catch_z = outer[2] - 11.0;    // underside of the catch ledge, measured from the base's bottom

// ---- openings ------------------------------------------------------------------------
gland_d = 12.5;               // M12 cable gland (panel lead), downward wall
vent_d = 12.5;                // M12 breathable vent plug, downward wall
sma_d = 6.6;                  // SMA bulkhead for the antenna, left side wall near the top
sma_flat = 6.1;               // D-flat so the bulkhead can't turn when the antenna is tightened
gland_at = [on_board([0, 12])[1], 11.0];   // y, z: in line with J1's wire entry
vent_at = [inner[1] - 18, 14.0];
// x, z on the y=max wall: above the Heltec, clear of the corner bumper (antenna_bumper check)
// and 12 mm from the upper latch, room for fingers on the antenna
sma_at = [inner[0] - r_in - 11, 24.0];

module rbox(size, r) {
    hull() for (x = [r, size[0] - r], y = [r, size[1] - r])
        translate([x, y, 0]) cylinder(r = r, h = size[2], $fn = 32);   // a multiple of 4, so the flat walls land exactly on size
}

// ---- base ------------------------------------------------------------------------------
module catch() {
    // wedge: sloped top so the hook rides over it, flat underside it locks under
    hull() {
        cube([latch_w, 0.01, 4]);
        translate([0, -catch_d, 0]) cube([latch_w, catch_d, 0.8]);
    }
}

module base() {
    difference() {
        union() {
            translate([-wall, -wall, -floor_t]) rbox(outer, r_out);
            for (x = latch_xs)
                translate([x - wall + latch_w / 2, inner[1] + wall, catch_z - floor_t])
                    rotate([0, 0, 180]) catch();
            hinge_base();
            on_back() mt_socket_block();
        }
        hinge_pin_holes();
        rbox([inner[0], inner[1], inner[2] + 1], r_in);
        // gasket groove in the wall's top face
        translate([0, 0, inner[2] - groove_d]) difference() {
            translate([-wall / 2 - groove_w / 2, -wall / 2 - groove_w / 2, 0])
                rbox([inner[0] + wall + groove_w, inner[1] + wall + groove_w, groove_d + 1], r_in + wall / 2 + groove_w / 2);
            translate([-wall / 2 + groove_w / 2, -wall / 2 + groove_w / 2, -1])
                rbox([inner[0] + wall - groove_w, inner[1] + wall - groove_w, groove_d + 3], r_in + wall / 2 - groove_w / 2);
        }
        // downward wall: cable gland and vent
        translate([-wall - 1, gland_at[0], gland_at[1]]) rotate([0, 90, 0]) cylinder(d = gland_d, h = wall + 2);
        translate([-wall - 1, vent_at[0], vent_at[1]]) rotate([0, 90, 0]) cylinder(d = vent_d, h = wall + 2);
        // side wall: SMA bulkhead with a D-flat, so screwing the antenna on can't turn it
        translate([sma_at[0], inner[1] - 1, sma_at[1]]) rotate([-90, 0, 0]) intersection() {
            cylinder(d = sma_d, h = wall + 2);
            translate([-sma_d / 2, -sma_flat / 2 + (sma_d - sma_flat) / 2, 0]) cube([sma_d, sma_flat, wall + 2]);
        }
        // the shared mount socket: any attachment's tongue slides up into it
        on_back() mt_socket_cut();
    }
    base_inside();
}

// ---- mount: the shared socket on the back (../mounts/mount.scad) ---------------------------
// The mount frame placed on this box: the socket's closed end flush with the top
// (x = max) wall, centred across the back. The indoor box uses the same placement.
module on_back() { translate([inner[0] + wall - mt_blen, inner[1] / 2, -floor_t - mt_bh]) children(); }
mount_drop = inner[0] + 2 * wall - mt_blen;              // the box's bottom face, below the tongue's root
mount_depth = mt_bh + floor_t + inner[2] + lid_t;        // how far the box stands out from the mount
stand_gap = 40;               // room under the box on the sill stand: the gland and its lead come out of the bottom
module attachment_placed(name) { on_back() attachment(name, mount_drop, mount_depth, stand_gap); }
module lock_screw_placed() { on_back() mt_lock_screw(); }
module wall_screws_placed() { on_back() wall_screws(); }
// the M12 gland outside the bottom wall, its dome nut (VERIFY: 19 mm across, 20 mm out)
// and the panel lead straight on 15 mm before it can bend; the vent plug beside it
module ports_outside() {
    translate([-wall, gland_at[0], gland_at[1]]) rotate([0, -90, 0]) {
        cylinder(d = 19, h = 20);
        cylinder(d = 6, h = 35);
    }
    translate([-wall, vent_at[0], vent_at[1]]) rotate([0, -90, 0]) cylinder(d = 16, h = 10);   // VERIFY
}

// The carrier's standoffs and pegs, its support pads and the Heltec's tray: the
// inside of the base, shared with the indoor box (../indoor/indoor.scad).
module base_inside() {
    // carrier standoffs and keyed pegs
    for (h = [H1, H2]) {
        p = on_board(h);
        translate([p[0], p[1], 0]) {
            cylinder(d = h[2] + 3.0, h = standoff);
            cylinder(d = h[2] - 0.2, h = standoff + board[2] + 1.6);
            translate([0, 0, standoff + board[2] + 1.6]) cylinder(d1 = h[2] - 0.2, d2 = h[2] - 1.2, h = 0.8);
        }
    }
    // extra support pads under the board, clear of the WAGO terminal's pins
    for (p = [[45, 2], [45, 45], [85, 44], [20, 23], [70, 23]])
        translate([on_board(p)[0], on_board(p)[1], 0]) cylinder(d = 4, h = standoff);
    // Heltec tray: walls follow its outline, with a gap at the USB end for the lead
    translate([tray_at[0], tray_at[1], 0]) difference() {
        cube([tray[0], tray[1], heltec_floor + 4]);
        translate([tray_wall, tray_wall, heltec_floor]) cube([tray[0] - 2 * tray_wall, tray[1] - 2 * tray_wall, 10]);
        translate([tray_wall + 3, tray_wall + 3, -1]) cube([tray[0] - 2 * tray_wall - 6, tray[1] - 2 * tray_wall - 6, heltec_floor + 2]);
        translate([-1, tray_wall + 4, heltec_floor]) cube([tray_wall + 2, tray[1] - 2 * tray_wall - 8, 10]);  // USB end
    }
}

// ---- lid -------------------------------------------------------------------------------
lid_z = inner[2];             // the lid's hard-stop face sits on the wall's top
post_d = 6.0;

module hook() {
    // flat top locks under the catch; sloped bottom rides over it
    hull() {
        translate([0, 0, 0.8]) cube([latch_w, 0.01, 1.2]);
        translate([0, 0, 0]) cube([latch_w, catch_d + latch_gap - 0.2, 0.01]);
        translate([0, 0, 1.99]) cube([latch_w, catch_d + latch_gap - 0.2, 0.01]);
    }
}

module latch_arm() {
    // arm hangs from the lid's edge, outside the wall; tab at the bottom for a thumb
    hook_top = catch_z - floor_t;                       // in the case frame
    arm_top = lid_z;
    arm_bot = hook_top - 2.0 - 1.5;
    translate([0, -catch_d - latch_gap - latch_t, arm_bot]) cube([latch_w, latch_t, arm_top - arm_bot]);
    translate([0, -catch_d - latch_gap, hook_top - 2.0 - 0.1]) hook();   // 0.1 mm under the catch with the lid on its hard stop
    translate([0, -catch_d - latch_gap - latch_t - 2.5, arm_bot]) cube([latch_w, 2.5 + latch_t, 1.5]);  // thumb tab
}

module lid() {
    difference() {
        union() {
            translate([-wall, -wall, lid_z]) rbox([outer[0], outer[1], lid_t], r_out);
            // tongue into the gasket groove
            translate([0, 0, lid_z - tongue]) difference() {
                translate([-wall / 2 - groove_w / 2 + 0.3, -wall / 2 - groove_w / 2 + 0.3, 0])
                    rbox([inner[0] + wall + groove_w - 0.6, inner[1] + wall + groove_w - 0.6, tongue + 0.01], r_in + wall / 2 + groove_w / 2 - 0.3);
                translate([-wall / 2 + groove_w / 2 - 0.3, -wall / 2 + groove_w / 2 - 0.3, -1])
                    rbox([inner[0] + wall - groove_w + 0.6, inner[1] + wall - groove_w + 0.6, tongue + 2], r_in + wall / 2 - groove_w / 2 + 0.3);
            }
            for (x = latch_xs)
                translate([x - wall + latch_w / 2, inner[1] + wall, 0]) rotate([0, 0, 180]) latch_arm();
            hinge_lid();
            lid_inside();
        }
        lid_face_cuts();
        hinge_pin_holes();
    }
    lid_front();
}

// The lid's inside (clamp posts, cell rib, Heltec posts, the indicator board's
// standoffs and light shrouds), the cuts in its front face, and what stands on
// the face (label, snap hooks): shared with the indoor box.
module lid_inside() {
    // clamp posts: tubes that press the carrier down round its locating pegs
    for (h = [H1, H2]) {
        p = on_board(h);
        translate([p[0], p[1], board_top + 0.2]) difference() {
            cylinder(d = h[2] + 3.0, h = lid_z - board_top - 0.2 + 0.01);
            translate([0, 0, -1]) cylinder(d = h[2] + 0.4, h = 4.5);
        }
    }
    // cell rib: keeps the 18650 in its holder if the box is dropped
    hb = on_board([45, 35.5]);
    // (it stops short of the indicator board, which itself sits 1 mm over the rest of the cell)
    rib_end = min(hb[0] + 30, hook_x(-1) - 1.0);
    translate([hb[0] - 30, hb[1] - 1.5, board_top + cell_top + 0.8]) cube([rib_end - hb[0] + 30, 3, lid_z - board_top - cell_top - 0.8 + 0.01]);
    // Heltec clamp posts at its two short ends (pads, so they land on bare PCB edge)
    for (x = [heltec_at[0] + 2, heltec_at[0] + heltec[0] - 2])
        translate([x, heltec_at[1] + heltec[1] / 2, heltec_at[2] + heltec_pcb_top + 0.2])
            cylinder(d = 3.5, h = lid_z - heltec_at[2] - heltec_pcb_top - 0.2 + 0.01);
    // indicator board standoffs, with keyed pegs through its two holes
    for (h = [IH1, IH2]) {
        p = on_ind(h);
        translate([p[0], p[1], 0]) {
            translate([0, 0, ind_back + ind[2]]) cylinder(d = h[2] + 3.0, h = ind_gap + 0.01, $fn = 32);
            translate([0, 0, ind_back - 1.0]) cylinder(d = h[2] - 0.2, h = ind[2] + 1.01, $fn = 32);
            translate([0, 0, ind_back - 1.8]) cylinder(d1 = h[2] - 1.2, d2 = h[2] - 0.2, h = 0.81, $fn = 32);
        }
    }
    // light shrouds: one tube per LED, so one light can't bleed into its neighbour's window
    for (x = ind_leds) {
        p = on_ind([x, ind_led_y]);
        translate([p[0], p[1], lid_z - ind_gap + 0.3]) cylinder(d = 4.6, h = ind_gap - 0.3 + 0.01);
    }
}
module lid_face_cuts() {
    // button bore, with a counterbore on the inside for the plunger's collar
    translate([btn_xy()[0], btn_xy()[1], lid_z - 1]) cylinder(d = 6.4, h = lid_t + 2);
    translate([btn_xy()[0], btn_xy()[1], lid_z - 1]) cylinder(d = 8.6, h = 1 + collar_room);
    // light windows: 0.6 mm of lid left over each LED, thin enough to glow through
    for (x = ind_leds) {
        p = on_ind([x, ind_led_y]);
        translate([p[0], p[1], lid_z - ind_gap]) cylinder(d = 3.0, h = ind_gap + lid_t - window_t);
    }
    // pockets the board's snap hooks grow from, so their arms are long enough to bend
    for (h = ind_hooks) translate([hook_x(h[1]) - 0.5, on_ind([h[0], 0])[1] - hook_w / 2 - 0.5, lid_z - 1])
        cube([hook_t + 1.0, hook_w + 1.0, 1 + hook_pocket]);
    // boot seat: a groove the TPU boot's lip snaps into
    translate([btn_xy()[0], btn_xy()[1], lid_z + lid_t - 1.6]) difference() {
        cylinder(d = 15, h = 2);
        translate([0, 0, -1]) cylinder(d = 12, h = 4);
    }
    // recessed label panel; the letters stand back up inside it (below)
    translate([label_x - 7, label_y - 38, lid_z + lid_t - 0.8]) cube([14, 76, 1]);
    // each light's name, cut 0.6 mm into the face under its window, reading across
    for (i = [0 : 3]) {
        p = on_ind([ind_leds[i], ind_led_y]);
        translate([names_x, p[1], lid_z + lid_t - 0.6]) rotate([0, 0, -90])
            linear_extrude(1) text(light_names[i], size = 2.2, halign = "center", valign = "center",
                                   font = "Liberation Sans:style=Bold");
    }
    // a ring round each light, so you can see where it is while it's off
    for (x = ind_leds) {
        p = on_ind([x, ind_led_y]);
        translate([p[0], p[1], lid_z + lid_t - 0.4]) difference() {
            cylinder(d = 5.6, h = 1, $fn = 40);
            translate([0, 0, -1]) cylinder(d = 4.4, h = 3, $fn = 40);
        }
    }
    // the sketch's bezel: a groove round the lights, their names and the button
    translate([0, 0, lid_z + lid_t - 0.6]) difference() {
        translate([bezel[0] - 1, bezel[1] - 1, 0]) rbox([bezel[2] - bezel[0] + 2, bezel[3] - bezel[1] + 2, 1], 5);
        translate([bezel[0], bezel[1], -1]) rbox([bezel[2] - bezel[0], bezel[3] - bezel[1], 3], 4);
    }
}
module lid_front() {
    // raised letters, flush with the lid's face, so they print cleanly and don't hold water.
    // Seen from the front, up is +x, so the label is turned to read across the face.
    translate([label_x, label_y, lid_z + lid_t - 0.81]) rotate([0, 0, -90])
        linear_extrude(0.81) text("FREE MESH BOOTH", size = 5, halign = "center", valign = "center",
                                  font = "Liberation Sans:style=Bold");
    // snap hooks that hold the indicator board up against its standoffs
    for (h = ind_hooks) ind_hook(h[0], h[1]);
}

label_x = ind_at[0] + 7.5;    // main label at the top, above the lights, as sketched
label_y = inner[1] / 2;
names_x = on_ind([0, ind_led_y])[0] - 4.5;   // light names just under their windows
// the bezel groove's inside edge: x from below the button to above the lights, y across all of it
bezel = [btn_xy()[0] - 8.5, on_ind([ind_sw[0], 0])[1] - 9.5, on_ind([0, ind_led_y])[0] + 3.5, on_ind([ind_leds[0], 0])[1] + 7.5];

// ---- hinge: the lid swings open like a door, on the y=0 side --------------------------------
// Two groups of three knuckles (base, lid, base), each on its own stainless
// M3 x 35 screw with a nyloc nut. The axis sits level with the lid's hard-stop
// face, so the tongue on the hinge side lifts almost straight out of its groove.
hinge_r = 3.5;                // knuckle radius: its top is flush with the lid's face
hinge_axis = [-wall - hinge_r - 0.8, lid_z];    // y, z: 0.6-0.8 mm clear of the wall and the lid's edge
knuckle = 9.6;
knuckle_gap = 0.4;
hinge_groups = [12, 52];      // x where each group starts, clear of the corner bumpers
module knuckle_at(x) { translate([x, hinge_axis[0], hinge_axis[1]]) rotate([0, 90, 0]) cylinder(r = hinge_r, h = knuckle); }
module hinge_base() {
    // outer knuckles, each braced down the wall at 45 degrees so it prints without support
    for (g = hinge_groups, x = [g, g + 2 * (knuckle + knuckle_gap)]) hull() {
        knuckle_at(x);
        translate([x, -wall - 1, hinge_axis[1] - hinge_r - 8]) cube([knuckle, 1.01, hinge_r + 7.5]);
    }
}
module hinge_lid() {
    for (g = hinge_groups) hull() {
        knuckle_at(g + knuckle + knuckle_gap);
        translate([g + knuckle + knuckle_gap, -wall - 1, hinge_axis[1] + 0.6]) cube([knuckle, 1.01, lid_t - 0.6]);
    }
}
module hinge_pin_holes() {
    for (g = hinge_groups) translate([g - 1, hinge_axis[0], hinge_axis[1]]) rotate([0, 90, 0])
        cylinder(d = 3.2, h = 3 * knuckle + 2 * knuckle_gap + 2, $fn = 24);
}
window_t = 0.6;
ind_back = lid_z - ind_gap - ind[2];         // the indicator board's back face
function btn_xy() = on_ind(ind_sw);

// The board's snap hooks: [board-local x along an edge, +1 top edge (y=0) or -1 bottom (y=20)].
// Clear of the locating holes, and of the lid post over the carrier's H2.
ind_hooks = [[6, 1], [57, 1], [22, -1], [42, -1]];
hook_t = 1.2;
hook_w = 8.0;
hook_catch = 0.5;             // how far each hook reaches over the board's back
hook_pocket = 1.5;            // the arm grows from this far up inside the lid
hook_L = hook_pocket + ind_gap + ind[2];
hook_strain = 1.5 * hook_t * hook_catch / (hook_L * hook_L);
assert(hook_strain < 0.02, str("indicator hook strain too high: ", hook_strain));
echo(str("indicator hooks: bend ", hook_catch, " mm, peak strain ", round(hook_strain * 1000) / 10, " %"));
function hook_x(side) = side > 0 ? ind_at[0] + 0.2 : ind_at[0] - ind[1] - 0.2 - hook_t;
module ind_hook(lx, side) {
    y = on_ind([lx, 0])[1];
    x = hook_x(side);
    translate([x, y - hook_w / 2, ind_back - 2.1]) cube([hook_t, hook_w, lid_z + hook_pocket - ind_back + 2.1]);
    // catch: flat top locks over the board's back, 0.1 mm clear of it; slope below rides the edge in
    xi = side > 0 ? x : x + hook_t;              // the arm's face toward the board
    translate([0, y - hook_w / 2, 0]) hull() {
        translate([xi - side * (0.2 + hook_catch) - (side > 0 ? 0 : 0.01), 0, ind_back - 0.1 - 0.6]) cube([0.01, hook_w, 0.6]);
        translate([xi - (side > 0 ? 0.01 : 0), 0, ind_back - 0.1 - 2.0]) cube([0.01, hook_w, 2.0]);
    }
}

// ---- booth button: plunger and sealing boot ---------------------------------------------
// The plunger stands on the indicator board's tactile switch and carries the press
// from the TPU boot down through the lid. Its collar sits in the lid's counterbore,
// so it can't be pushed out through the front, and the board keeps it from falling in.
collar_room = 1.4;            // counterbore depth: the collar's 1.2 mm plus 0.2 mm play
sw_top_z = ind_back + ind[2] + sw_top;
assert(sw_top_z > lid_z - 0.01 && sw_top_z + 1.2 < lid_z + collar_room, "switch top must leave the collar inside its counterbore");
plunger_len = lid_z + lid_t + 1.5 - sw_top_z;   // stands 1.5 mm proud under the boot
module plunger() {
    // print standing on the collar
    cylinder(d = 8.0, h = 1.2);
    cylinder(d = 6.0, h = plunger_len);
}

module boot() {
    // TPU (95A) dome: seals the bore, gives a press you can feel. Print in TPU.
    difference() {
        union() {
            cylinder(d = 14.6, h = 1.6);                            // lip that snaps into the seat
            translate([0, 0, 1.6]) cylinder(d1 = 14, d2 = 9, h = 3);
        }
        translate([0, 0, -0.01]) cylinder(d = 11.6, h = 1.2);
        translate([0, 0, 1.19]) cylinder(d1 = 10.8, d2 = 6.6, h = 2.6);
    }
}

// ---- drop protection ------------------------------------------------------------------------
bumper_t = 3.0;
bumper_h = 26;
module bumper() {
    // TPU corner boot: pressed over a vertical corner of the base, lip under the floor
    difference() {
        intersection() {
            translate([-bumper_t, -bumper_t, -bumper_t]) cylinder(r = r_out + bumper_t, h = bumper_h + bumper_t);
            translate([-r_out - bumper_t, -r_out - bumper_t, -bumper_t]) cube([r_out + bumper_t + 14, r_out + bumper_t + 14, bumper_h + bumper_t]);
            translate([-r_out - bumper_t, -r_out - bumper_t, -bumper_t]) cube([r_out + bumper_t + 0.01, 30, bumper_h + bumper_t]);
        }
        translate([0, 0, 0]) cylinder(r = r_out - 0.3, h = bumper_h + 1);
        translate([0, 0, bumper_t + 1.5]) cylinder(r = r_out + 0.1, h = bumper_h);
    }
}

// ---- contents as solids, for the fit checks (fit.scad) and the preview -------------------
cell_d = 18.6;                // VERIFY: largest 18650 we expect; some protected cells are 18.8
cell_len = 65.5;
j1_env = [15.6, 9.6, 10.0];   // VERIFY: WAGO 2601-1102 body height; KiCad has no 3D model for it

// The populated carrier exported by kicad-cli (pcb export stl) into .check/: KiCad's
// page frame puts the board at x 100..190, y -147..-100, so shift it onto the standoffs.
module carrier_mesh() { translate([bx - 100, by + 147, board_z]) import(".check/carrier.stl"); }
// The same without BT1, for the long-life build (cradle.scad replaces the holder)
module carrier_nobt1_mesh() { translate([bx - 100, by + 147, board_z]) import(".check/carrier_nobt1.stl"); }
module cradle_placed() { hb = on_board([45, 35.5]); translate([hb[0], hb[1], board_top]) cradle_assembled(cell_d, cell_top); }
module tab_paths_placed() { hb = on_board([45, 35.5]); translate([hb[0], hb[1], board_top]) tab_paths(cell_len, cell_d, cell_top); }
module cell() {
    hb = on_board([45, 35.5]);
    translate([hb[0] - cell_len / 2, hb[1], board_top + cell_top - cell_d / 2]) rotate([0, 90, 0]) cylinder(d = cell_d, h = cell_len);
}
module heltec_box() { translate(heltec_at) cube(heltec); }
// The microSD card (carrier J5, slot facing the connector edge) and a finger
// coming down to push it in or out: the card's 15 mm length beyond the board
// edge plus 6 mm, 14 mm across, from the board up past the cell's top.
sd_at = [98.0, 7.6];          // ../carrier/layout.py J5
module sd_access() {
    p = on_board([sd_at[0], 0]);
    translate([p[0] - 7, p[1] + 0.5, board_top + 0.5]) cube([14, 21, cell_top + 4]);
}
// The populated indicator board, exported the same way: page (100..146, -120..-100),
// turned so its parts face the lid and its local axes land as on_ind() says.
module ind_mesh() { translate([ind_at[0] + 100, ind_at[1] + 100, ind_back]) rotate([0, 0, -90]) import(".check/indicator.stl"); }
// SMA bulkhead jack inside the wall: nut (9.5 mm across corners) and the jack body
module sma_body() { translate([sma_at[0], inner[1], sma_at[1]]) rotate([90, 0, 0]) { cylinder(d = 9.5, h = 3, $fn = 6); cylinder(d = 6.5, h = 10); } }
module plunger_inplace() { translate([btn_xy()[0], btn_xy()[1], sw_top_z]) plunger(); }
module j1_box() {
    // J1 sits at board (6.5, 10.25) rotated so its wire entry faces the x=0 wall
    p = on_board([6.5, 10.25]);
    translate([p[0] - 5.9, p[1] - 6.6, board_top]) cube(j1_env);
}

// ---- stand-in contents for the preview -----------------------------------------------------
// the lid with everything clipped to it, swung open `a` degrees on its hinge
module lid_open(a) {
    translate([0, hinge_axis[0], hinge_axis[1]]) rotate([a, 0, 0]) translate([0, -hinge_axis[0], -hinge_axis[1]]) {
        lid(); ind_mesh(); plunger_inplace();
    }
}
// TPU corner bumpers on the two hinge-side corners, where the knuckles are nearest
module bumper_antenna_corner() {
    translate([inner[0] + wall - r_out, inner[1] + wall - r_out, -floor_t]) mirror([1, 0, 0]) mirror([0, 1, 0]) bumper();
}
// outside the wall: the SMA's thread and nut, a swivel stub antenna bent to point up (+x)
module sma_outside() {
    translate([sma_at[0], inner[1] + wall, sma_at[1]]) {
        rotate([-90, 0, 0]) { cylinder(d = 9.5, h = 3, $fn = 6); cylinder(d = 6.4, h = 9); }
        translate([0, 14, 0]) { sphere(d = 11); rotate([0, 90, 0]) cylinder(d = 10, h = 150); }
        translate([0, 9, 0]) rotate([-90, 0, 0]) cylinder(d = 10, h = 5);
    }
}
// all four corner boots
module bumpers_all() {
    bumpers_hinge_side();
    bumper_antenna_corner();
    translate([-wall + r_out, inner[1] + wall - r_out, -floor_t]) mirror([0, 1, 0]) bumper();
}
module bumpers_hinge_side() {
    translate([-wall + r_out, -wall + r_out, -floor_t]) bumper();
    translate([inner[0] + wall - r_out, -wall + r_out, -floor_t]) mirror([1, 0, 0]) bumper();
}

module contents() {
    color("green") translate([bx, by, board_z]) cube(board);
    color("silver") { hb = on_board([45, 35.5]); translate([hb[0] - 44, hb[1] - 10.9, board_top]) cube([88, 21.8, cell_top]); }
    color("steelblue") translate(heltec_at) cube(heltec);
    color("darkgreen") translate([ind_at[0] - ind[1], ind_at[1] - ind[0], ind_back]) cube([ind[1], ind[0], ind[2]]);
}

if (part == "base") base();
else if (part == "lid") rotate([180, 0, 0]) translate([0, 0, -(lid_z + lid_t)]) lid();
else if (part == "plunger") plunger();
else if (part == "boot") boot();
else if (part == "bumper") bumper();
// this box's sill stand prints standing on its foot
else if (part == "stand") rotate([0, -90, 0]) translate([-stand_foot_x(mount_drop, stand_gap), 0, 0]) sill_stand(mount_drop, mount_depth, stand_gap);
else if (part == "assembly") {
    color("whitesmoke") base();
    color("lightgrey", 0.5) lid();
    contents();
}
else if (part == "lid_inplace") lid();
else if (part == "swing") {      // lid open 100 degrees on its hinge, for the README picture
    color("whitesmoke") base();
    color("lightgrey") lid_open(100);
    contents();
}
else if (part == "open") {       // base with the real carrier mesh and stand-ins, lid off
    color("whitesmoke") base();
    color("green") carrier_mesh();
    color("silver", 0.6) cell();
    color("steelblue") heltec_box();
}
else if (part == "exploded") {
    color("whitesmoke") base();
    color("green") carrier_mesh();
    color("silver", 0.6) cell();
    color("steelblue") heltec_box();
    color("gold") sma_body();
    color("darkgreen") translate([0, 0, 25]) ind_mesh();
    color("orange") translate([btn_xy()[0], btn_xy()[1], sw_top_z + 35]) plunger();
    color("lightgrey") translate([0, 0, 45]) lid();
    color("dimgrey") translate([btn_xy()[0], btn_xy()[1], lid_z + 100]) boot();
}
