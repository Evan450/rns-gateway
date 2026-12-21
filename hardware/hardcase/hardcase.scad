// hardcase.scad - the sturdy build: everything inside a store-bought Pelican 1060.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Render one part:  openscad -D 'part="tray"' -o stl/tray.stl hardcase.scad
// Printed parts: tray, retainer, bracket, stand, template_end, template_side, template_lid.
// The pole clamp and wall plate fit every box and print from ../mounts/mount.scad.
// Previews: assembly, exploded.
//
// The case is bought, not printed: a Pelican 1060 Micro case with the clear lid,
// rated IP67, polycarbonate. It replaces everything printing is weakest at (the
// shell, the seal, the latch and the hinge), and the clear lid means the lights
// need no windows: the whole lid is one. What we print sits inside it:
//   tray      drops into the base; holds the carrier, the Heltec and the
//             indicator board, and is the template for the bracket's four holes
//   retainer  a plate just under the lid; its posts clamp the boards and the
//             cell down, and the lid holds it down. A hole in it reaches the
//             carrier's power switch.
//   bracket   outside, on the back: bolts through the floor and carries the
//             shared mount socket (../mounts/), so the case takes the same pole
//             clamp, wall plate or sill stand as the printed boxes
//   template_end, template_side, template_lid   marking guides for the holes to drill
//
// The front, seen through the lid, is laid out as in the user's sketch: the label
// at the top, then the four lights with their names under them (printed on the
// indicator board) and the button to their right. The antenna stands up from a
// jack in the latch-side wall near the top. The case's own hinge and latch are on
// its long sides; drilling the right end makes the latch the left side.
//
// Holes to drill, all with an ordinary drill and a step bit, none of them a
// melting or welding job: M12 cable gland and M12 breather vent in the downward
// end wall; the SMA bulkhead in the latch-side wall near the top; 16 mm in the
// lid for a stainless anti-vandal pushbutton;
// four 5.5 mm in the floor for the bracket's bolts, each sealed by a bonded washer.
//
// Frame: x along the case's length, x=0 the inside face of the end wall that
// faces the ground; y across; z up from the inside of the floor. Seen from the
// front (through the lid), up is +x and right is -y, as in the printed case.
// The latch is on the y=max wall, the hinge on y=0: with the latch facing you,
// the gland end is the right-hand end.
// Everything that still needs the real case or part measured is marked VERIFY.

use <../enclosure/cradle.scad>
use <../mounts/mount.scad>
include <../mounts/mount_dims.scad>

part = "assembly";
$fn = 48;

// ---- the case: Pelican 1060 (pelican.com product page and spec sheet) ----------------------
interior = [210, 108];        // VERIFY: 8.25 x 4.25 in; the walls have draft, so the floor may be smaller
base_depth = 36.6;            // VERIFY: 1.44 in, floor to the base's rim
lid_depth = 17.5;             // VERIFY: 0.69 in
lid_face = base_depth + lid_depth;   // inside face of the closed lid
r_case = 12;                  // VERIFY: inside corner radius
case_floor_t = 3.0;           // VERIFY: floor thickness, sets the bracket's bolt length
fit = 1.0;                    // tray and retainer outline inside the case's: room for the draft

// ---- what goes in (same parts and sizes as ../enclosure/case.scad) ---------------------------
board = [106, 47, 1.6];       // carrier rev B and C (rev A: 90)
standoff = 4.0;
cell_top = 21.5;              // VERIFY: as in the printed case
cell_d = 18.6;
cell_len = 65.5;
heltec = [51.7, 25.4, 10.7];
heltec_floor = 3.0;
heltec_pcb_top = 1.6;         // VERIFY
cable_gap = 9.0;
tray_wall = 1.6;
H1 = [3.0, 3.0, 3.2];         // carrier locating holes (../carrier/layout.py)
H2 = [87.0, 21.5, 2.5];
j1_env = [15.6, 9.6, 10.0];   // VERIFY: WAGO 2601-1102

// The printed case's layout, moved bodily: its inside corner sits at (qx, qy) here,
// and its floor is the tray's top face, qz up.
feet = 6.0;                   // tray stands on rails this tall: room for the bolt heads under it
tray_t = 3.0;
qx = 20; qy = (interior[1] - 88.6) / 2; qz = feet + tray_t;
cx0 = qx + 2; cy0 = qy + 2;   // carrier origin (its top-left corner in KiCad's view)
function on_board(p) = [cx0 + p[0], cy0 + board[1] - p[1]];
board_z = qz + standoff;
board_top = board_z + board[2];
htray = [heltec[0] + 2 * tray_wall + 0.6, heltec[1] + 2 * tray_wall + 0.6];
htray_at = [cx0 + 34, cy0 + board[1] + cable_gap];
heltec_at = [htray_at[0] + tray_wall + 0.3, htray_at[1] + tray_wall + 0.3, qz + heltec_floor];
hb = on_board([45, 35.5]);    // cell holder centre

// Indicator board (../indicator/layout.py), parts face up so the lights shine
// through the clear lid. Board-local (x, y) -> (ind_at.x - y, ind_at.y - x).
ind = [70, 20, 1.6];
ind_at = [188.0, 99.0];       // its top-left corner seen from the front: lights at the top, button to their right
ind_face = 44.0;              // its parts face: 10 mm under the lid
ind_back = ind_face - ind[2];
ind_leds = [11.0, 24.0, 37.0, 50.0];
ind_led_y = 4.0;
IH1 = [66.5, 17.5, 2.2];
IH2 = [12.0, 17.0, 2.7];
function on_ind(p) = [ind_at[0] - p[1], ind_at[1] - p[0]];
ind_hooks = [[6, 1], [57, 1], [22, -1], [42, -1]];   // [local x along an edge, +1 top edge, -1 bottom]

// ---- store-bought parts through the walls ------------------------------------------------------
port_z = 18.0;                // gland, vent and SMA centres, halfway up the base's walls
gland_y = on_board([0, 12])[1];     // in line with the panel terminal's wire entry
vent_y = gland_y + 33.6;
sma_x = 178.0;                // SMA in the latch-side (y=max) wall, near the top, clear of the
                              // indicator board's hooks and pegs inside
gland_d = 12.5; vent_d = 12.5; sma_d = 6.6;
btn_at = [ind_at[0] - ind_led_y, 16.0];   // lid button: level with the lights, to their right
btn_hole = 16.0;
btn_body = [22, 24];          // VERIFY: anti-vandal switch nut across corners, depth behind the panel
bolts = [[60, 24], [160, 24], [60, 84], [160, 84]];   // bracket bolts through the floor

module rbox(size, r) {
    hull() for (x = [r, size[0] - r], y = [r, size[1] - r])
        translate([x, y, 0]) cylinder(r = r, h = size[2]);
}
module case_inside(h = lid_face) { rbox([interior[0], interior[1], h], r_case); }
module outline(h) { translate([fit, fit, 0]) rbox([interior[0] - 2 * fit, interior[1] - 2 * fit, h], r_case - fit); }

// ---- tray ---------------------------------------------------------------------------------------
cols_low = [[17, 100, 4.0], [118, 6, 3.0]];   // [x, y, pin d]: carry the retainer, pins key it
cols_high = [[204, 14.5], [204, 93.5]];       // up to the lid, tucked into the top end's corners
module tray() {
    difference() {
        union() {
            // floor, cut back at the end wall round the gland, vent and SMA nuts;
            // two fingers still reach the wall, so the tray can't slide down the pole
            translate([0, 0, feet]) difference() {
                outline(tray_t);
                translate([-1, 28, -1]) cube([15, interior[1] - 44, tray_t + 2]);
            }
            // rails it stands on, clear of the bolt heads
            for (y = [4, 52, 100]) translate([14, y, 0]) cube([182, 4, feet + 0.01]);
        }
        // marking holes: set the tray in the case and mark the floor through these
        for (b = bolts) translate([b[0], b[1], -1]) cylinder(d = 2.0, h = feet + tray_t + 2);
    }
    // carrier standoffs, keyed pegs and support pads, as in the printed case
    for (h = [H1, H2]) translate([on_board(h)[0], on_board(h)[1], qz]) {
        cylinder(d = h[2] + 3.0, h = standoff);
        cylinder(d = h[2] - 0.2, h = standoff + board[2] + 1.6);
        translate([0, 0, standoff + board[2] + 1.6]) cylinder(d1 = h[2] - 0.2, d2 = h[2] - 1.2, h = 0.8);
    }
    for (p = [[45, 2], [45, 45], [85, 44], [20, 23], [70, 23]])
        translate([on_board(p)[0], on_board(p)[1], qz]) cylinder(d = 4, h = standoff);
    // Heltec tray
    translate([htray_at[0], htray_at[1], qz]) difference() {
        cube([htray[0], htray[1], heltec_floor + 4]);
        translate([tray_wall, tray_wall, heltec_floor]) cube([htray[0] - 2 * tray_wall, htray[1] - 2 * tray_wall, 10]);
        translate([tray_wall + 3, tray_wall + 3, -1]) cube([htray[0] - 2 * tray_wall - 6, htray[1] - 2 * tray_wall - 6, heltec_floor + 2]);
        translate([-1, tray_wall + 4, heltec_floor]) cube([tray_wall + 2, htray[1] - 2 * tray_wall - 8, 10]);
    }
    // columns: two carry the retainer, two stand up to the lid at the far end
    for (c = cols_low) translate([c[0], c[1], qz]) {
        cylinder(d = 8, h = ret_z - qz);
        cylinder(d = c[2] - 0.2, h = ret_z - qz + 2.5);
    }
    for (c = cols_high) translate([c[0], c[1], qz]) cylinder(d = 8, h = lid_face - 0.3 - qz);
    // indicator board: two columns with keyed pegs, one plain support, four hooks
    for (h = [IH1, IH2]) translate([on_ind(h)[0], on_ind(h)[1], qz]) {
        cylinder(d = h[2] + 3.0, h = ind_back - qz, $fn = 32);
        cylinder(d = h[2] - 0.2, h = ind_back - qz + ind[2] + 1.0, $fn = 32);
        translate([0, 0, ind_back - qz + ind[2] + 1.0]) cylinder(d1 = h[2] - 0.2, d2 = h[2] - 1.2, h = 0.8, $fn = 32);
    }
    translate([on_ind([24, 3])[0], on_ind([24, 3])[1], qz]) cylinder(d = 4, h = ind_back - qz);
    for (h = ind_hooks) ind_hook(h[0], h[1]);
    // the label on a bar above the lights, its letters level with the board's parts face
    translate([label_bar[0], label_bar[1], qz]) difference() {
        cube([label_bar[2] - label_bar[0], label_bar[3] - label_bar[1], ind_face - qz]);
        translate([1.6, 1.6, -1]) cube([label_bar[2] - label_bar[0] - 3.2, label_bar[3] - label_bar[1] - 3.2, ind_face - qz - 2]);
    }
    label_letters();
}

module label_letters(lift = 0) {
    translate([(label_bar[0] + label_bar[2]) / 2, (label_bar[1] + label_bar[3]) / 2, ind_face - 0.01 + lift]) rotate([0, 0, -90])
        linear_extrude(0.61) text("FREE MESH BOOTH", size = 5.0, halign = "center", valign = "center",
                                  font = "Liberation Sans:style=Bold");
}
label_bar = [195, 20, 205, 88];   // x0, y0, x1, y1: between the board's top hooks, the
                                  // corner columns and the button
hook_t = 1.6;
hook_w = 8.0;
hook_catch = 0.5;
hook_L = ind_face + 0.1 - qz;  // the arms rise from the tray floor
hook_strain = 1.5 * hook_t * hook_catch / (hook_L * hook_L);
assert(hook_strain < 0.02, str("indicator hook strain too high: ", hook_strain));
function hook_x(side) = side > 0 ? ind_at[0] + 0.2 : ind_at[0] - ind[1] - 0.2 - hook_t;
module ind_hook(lx, side) {
    // arm beside the board's edge; the catch's flat underside locks over the parts face
    y = on_ind([lx, 0])[1];
    x = hook_x(side);
    top = ind_face + 0.1 + 2.0;
    translate([x, y - hook_w / 2, qz]) cube([hook_t, hook_w, top - qz]);
    xi = side > 0 ? x : x + hook_t;
    translate([0, y - hook_w / 2, 0]) hull() {
        translate([xi - side * (0.2 + hook_catch) - (side > 0 ? 0 : 0.01), 0, ind_face + 0.1]) cube([0.01, hook_w, 0.6]);
        translate([xi - (side > 0 ? 0.01 : 0), 0, ind_face + 0.1]) cube([0.01, hook_w, 2.0]);
    }
}

// ---- retainer: a plate just under the lid, posts down onto everything below ---------------------
ret_t = 3.0;
ret_top = lid_face - 0.3;     // the lid touches it only when something tries to move
ret_z = ret_top - ret_t;
ret_x = [14, 122];
module retainer() {
    difference() {
        union() {
            translate([ret_x[0], fit, ret_z]) cube([ret_x[1] - ret_x[0], interior[1] - 2 * fit, ret_t]);
            // clamp tubes round the carrier's pegs
            for (h = [H1, H2]) translate([on_board(h)[0], on_board(h)[1], board_top + 0.2]) difference() {
                cylinder(d = h[2] + 3.0, h = ret_z - board_top - 0.2 + 0.01);
                translate([0, 0, -1]) cylinder(d = h[2] + 0.4, h = 4.5);
            }
            // Heltec clamp posts at its two short ends
            for (x = [heltec_at[0] + 2, heltec_at[0] + heltec[0] - 2])
                translate([x, heltec_at[1] + heltec[1] / 2, heltec_at[2] + heltec_pcb_top + 0.2])
                    cylinder(d = 3.5, h = ret_z - heltec_at[2] - heltec_pcb_top - 0.2 + 0.01);
            // cell rib, 0.8 mm over the cell
            translate([hb[0] - 30, hb[1] - 1.5, board_top + cell_top + 0.8]) cube([60, 3, ret_z - board_top - cell_top - 0.8 + 0.01]);
        }
        for (c = cols_low) translate([c[0], c[1], ret_z - 1]) cylinder(d = c[2] + 0.3, h = ret_t + 2);
        // hole over the carrier's power switch, SW2: slide it with a pen, no need to lift the plate
        translate([sw2_at[0], sw2_at[1], ret_z - 1]) cylinder(d = sw2_hole, h = ret_t + 2);
        translate([sw2_at[0] - 9.5, sw2_at[1], ret_top - 0.8]) cube([7, 24, 1], center = true);
    }
    power_letters();
}
module power_letters(lift = 0) {
    translate([sw2_at[0] - 9.5, sw2_at[1], ret_top - 0.81 + lift]) rotate([0, 0, -90])
        linear_extrude(0.81) text("POWER", size = 4, halign = "center", valign = "center",
                                  font = "Liberation Sans:style=Bold");
}
sw2_at = on_board([79.3, 18.5]);   // ../carrier/layout.py
sw2_hole = 10.0;                   // 0.5 mm clear of the H2 clamp tube

// ---- bracket: outside, under the floor; carries the shared mount socket ----------------------------
br = [140, 88, 8];
br_at = [(bolts[0][0] + bolts[1][0]) / 2 - br[0] / 2, interior[1] / 2 - br[1] / 2];
br_z0 = -case_floor_t - 4 - br[2];        // the bracket's back face
module bracket() {
    z0 = br_z0;
    difference() {
        union() {
            translate([br_at[0], br_at[1], z0]) rbox(br, 6);
            // only bosses touch the case, so feet or texture on its floor don't rock it
            for (b = bolts) translate([b[0], b[1], z0 + br[2] - 0.01]) cylinder(d = 16, h = 4.01);
            on_back() mt_socket_block();
        }
        for (b = bolts) {
            translate([b[0], b[1], z0 - 1]) cylinder(d = 5.5, h = br[2] + 6);
            // hex pocket: the nyloc nut can't turn, so only a screwdriver is needed
            translate([b[0], b[1], z0 - 1]) cylinder(d = 9.4, h = 1 + 5.5, $fn = 6);
        }
        on_back() mt_socket_cut();
    }
}

// ---- mount: the shared socket on the bracket's back (../mounts/mount.scad) -------------------------
// The socket's closed end flush with the bracket's top edge, centred across. The bolt
// tips (M5 x 20 from the inside face of the floor) stand 5 mm proud of the bracket's
// back, beside the socket block and 2 mm short of where any attachment starts.
module on_back() { translate([br_at[0] + br[0] - mt_blen, interior[1] / 2, br_z0 - mt_bh]) children(); }
case_out = [251, 142, 67];    // VERIFY: Pelican's outside size; assumed centred on the inside, floor 3 mm
case_end = (case_out[0] - interior[0]) / 2;
mount_drop = br_at[0] + br[0] - mt_blen + case_end;      // the case's bottom end, below the tongue's root
mount_depth = mt_bh - br_z0 - case_floor_t + case_out[2];
stand_gap = 40;               // room under the case on the sill stand: the gland and its lead
module attachment_placed(name) { on_back() attachment(name, mount_drop, mount_depth, stand_gap); }
module lock_screw_placed() { on_back() mt_lock_screw(); }
module wall_screws_placed() { on_back() wall_screws(); }
// the case's outside as a plain box, for the stand's check (VERIFY: corners, lips, latch and hinge)
module case_outer_env() {
    translate([-case_end, interior[1] / 2 - case_out[1] / 2, -case_floor_t]) cube(case_out);
}
// the bracket's bolts as fitted: M5 x 20 shanks from the floor's inside face, nyloc nuts
// (8 mm across flats, 5 mm thick) pulled up into their pockets
module bolt_hw() {
    for (b = bolts) translate([b[0], b[1], 0]) {
        translate([0, 0, -20]) cylinder(d = 5, h = 20, $fn = 24);
        translate([0, 0, br_z0 + 0.5]) cylinder(d = 8 / cos(30), h = 5, $fn = 6);
    }
}
// the way each nut goes in: straight up into its pocket from behind
module nut_paths() { for (b = bolts) translate([b[0], b[1], br_z0 - 15]) cylinder(d = 9.4, h = 15.01, $fn = 6); }
// the gland's dome nut and lead outside the bottom end wall, and the vent (VERIFY: the wall's thickness)
module ports_outside() {
    for (y = [gland_y, vent_y]) translate([-3, y, port_z]) rotate([0, -90, 0]) {
        cylinder(d = 19, h = 20);
        if (y == gland_y) cylinder(d = 6, h = 35);
    }
}

// ---- marking templates ----------------------------------------------------------------------------
module template_end() {
    // sits on the floor against the end wall; push a pen or an awl through each hole,
    // then drill from outside at the marks
    difference() {
        union() {
            intersection() { outline(2); translate([0, 0, 0]) cube([30, interior[1], 2]); }
            translate([fit, 14, 0]) cube([2, interior[1] - 28, base_depth - 4]);
        }
        for (y = [gland_y, vent_y]) translate([-1, y, port_z]) rotate([0, 90, 0]) cylinder(d = 2, h = 6);
    }
    for (l = [[gland_y, "GLAND 12.5"], [vent_y, "VENT 12.5"]])
        translate([fit + 2 - 0.01, l[0], port_z + 4]) rotate([90, 0, 90])
            linear_extrude(0.6) text(l[1], size = 2.2, halign = "center", font = "Liberation Sans:style=Bold");
}
module template_side() {
    // lies on the floor along the latch-side wall, its end against the gland end wall;
    // the upright at the far end marks the SMA hole
    difference() {
        union() {
            translate([fit, interior[1] - fit - 12, 0]) cube([sma_x + 10 - fit, 12, 2]);
            translate([sma_x - 10, interior[1] - fit - 2, 0]) cube([20, 2, port_z + 10]);
        }
        translate([sma_x, interior[1] - fit - 3, port_z]) rotate([-90, 0, 0]) cylinder(d = 2, h = 6);
    }
    translate([sma_x, interior[1] - fit - 2 + 0.01, port_z + 4]) rotate([90, 0, 0])
        linear_extrude(0.6) text("SMA 6.5", size = 2.2, halign = "center", font = "Liberation Sans:style=Bold");
    for (l = [[30, "GLAND END"], [100, "LATCH SIDE WALL"]]) translate([l[0], interior[1] - fit - 6, 1.99])
        linear_extrude(0.6) text(l[1], size = 3.5, halign = "center", valign = "center", font = "Liberation Sans:style=Bold");
}
module template_lid() {
    // drops into the open lid, text up: GLAND END at the drilled end, HINGE SIDE against
    // the hinge. The button is off the centre line, so both have to match.
    difference() {
        outline(2);
        translate([btn_at[0], btn_at[1], -1]) cylinder(d = 2, h = 4);
        for (x = [25, 75]) translate([x, 20, -1]) rbox([40, interior[1] - 40, 4], 6);
        translate([170, 32, -1]) rbox([25, interior[1] - 52, 4], 6);
    }
    translate([12, interior[1] / 2, 1.99]) rotate([0, 0, 90])
        linear_extrude(0.6) text("GLAND END", size = 4, halign = "center", font = "Liberation Sans:style=Bold");
    translate([100, 9, 1.99])
        linear_extrude(0.6) text("HINGE SIDE", size = 4, halign = "center", valign = "center", font = "Liberation Sans:style=Bold");
}

// ---- contents as solids, for the fit checks and previews -----------------------------------------
module carrier_mesh() { translate([cx0 - 100, cy0 + 147, board_z]) import(".check/carrier.stl"); }
module ind_mesh() { translate([ind_at[0] + 100, ind_at[1] + 100, ind_back]) rotate([0, 0, -90]) import(".check/indicator.stl"); }
module cell() { translate([hb[0] - cell_len / 2, hb[1], board_top + cell_top - cell_d / 2]) rotate([0, 90, 0]) cylinder(d = cell_d, h = cell_len); }
// The long-life build: no BT1, a tabbed cell in the printed cradle (../enclosure/cradle.scad)
module carrier_nobt1_mesh() { translate([cx0 - 100, cy0 + 147, board_z]) import(".check/carrier_nobt1.stl"); }
module cradle_placed() { translate([hb[0], hb[1], board_top]) cradle_assembled(cell_d, cell_top); }
module tab_paths_placed() { translate([hb[0], hb[1], board_top]) tab_paths(cell_len, cell_d, cell_top); }
module heltec_box() { translate(heltec_at) cube(heltec); }
// where the retainer's two posts land on the Heltec's bare PCB edge, inside its envelope on purpose
module heltec_post_zone() { for (x = [heltec_at[0] + 2, heltec_at[0] + heltec[0] - 2]) translate([x, heltec_at[1] + heltec[1] / 2, heltec_at[2] + heltec_pcb_top]) cylinder(d = 3.7, h = 50); }
// the space above the power switch that a pen goes down through
module sw2_column() { translate([sw2_at[0], sw2_at[1], board_top]) cylinder(d = 8, h = 60); }
module j1_box() { p = on_board([6.5, 10.25]); translate([p[0] - 5.9, p[1] - 6.6, board_top]) cube(j1_env); }
// store-bought parts, inside the case: nut and body of each port, the lid button with room for its leads
module ports() {
    for (y = [gland_y, vent_y]) translate([0, y, port_z]) rotate([0, 90, 0]) { cylinder(d = 19, h = 5, $fn = 6); cylinder(d = 12, h = 9); }
    translate([sma_x, interior[1], port_z]) rotate([90, 0, 0]) { cylinder(d = 9.5, h = 3, $fn = 6); cylinder(d = 6.5, h = 10); }
}
module button_env() { translate([btn_at[0], btn_at[1], lid_face - btn_body[1] - 8]) cylinder(d = btn_body[0], h = btn_body[1] + 8); }
// everything outside the case's inside: what no printed part may reach into
module case_shell() { difference() { translate([-50, -50, -50]) cube([interior[0] + 100, interior[1] + 100, lid_face + 100]); case_inside(); } }

if (part == "tray") tray();
else if (part == "retainer") rotate([180, 0, 0]) translate([0, 0, -ret_top]) retainer();
else if (part == "bracket") bracket();             // prints back-down, bosses up
// this case's sill stand prints standing on its foot (VERIFY: sized from Pelican's outside dimensions)
else if (part == "stand") rotate([0, -90, 0]) translate([-stand_foot_x(mount_drop, stand_gap), 0, 0]) sill_stand(mount_drop, mount_depth, stand_gap);
else if (part == "template_end") rotate([0, -90, 0]) template_end();
else if (part == "template_side") rotate([-90, 0, 0]) template_side();  // prints with the upright flat on the bed, its text face up
else if (part == "template_lid") template_lid();
else if (part == "front") {       // what you see through the clear lid, for the README picture
    color("dimgrey") difference() { translate([-3, -3, -case_floor_t]) rbox([interior[0] + 6, interior[1] + 6, 1], r_case + 3); }
    color("whitesmoke") tray();
    color("green") carrier_mesh();
    color("silver") cell();
    color("steelblue") heltec_box();
    color("darkgreen") ind_mesh();
    color("orange") retainer();
    color("black") translate([btn_at[0], btn_at[1], lid_face]) cylinder(d = 19, h = 1);
    // printed in a second colour (a filament change at the letters' first layer)
    color("black") { label_letters(0.05); power_letters(0.05); }
    // the light names are silkscreen on the board, which the KiCad mesh doesn't carry
    color("white") for (i = [0 : 3]) translate([on_ind([ind_leds[i], ind_led_y + 4.2])[0], on_ind([ind_leds[i], 0])[1], ind_face + 0.1])
        rotate([0, 0, -90]) linear_extrude(0.1) text(["Power", "Activity", "Battery", "Fault"][i], size = 1.5,
                                                       halign = "center", valign = "center", font = "Liberation Sans");
    color("yellow") for (x = ind_leds) translate([on_ind([x, ind_led_y])[0], on_ind([x, 0])[1], ind_face]) cylinder(d = 2, h = 1);
}
else if (part == "assembly" || part == "exploded") {
    e = part == "exploded" ? 1 : 0;
    color("lightgrey", 0.25) difference() { translate([-3, -3, -case_floor_t]) rbox([interior[0] + 6, interior[1] + 6, lid_face + 3 + case_floor_t], r_case + 3); case_inside(); translate([-5, -5, base_depth]) cube([interior[0] + 10, interior[1] + 10, 100]); }
    color("whitesmoke") tray();
    color("green") carrier_mesh();
    color("silver", 0.6) cell();
    color("steelblue") heltec_box();
    color("darkgreen") ind_mesh();
    color("gold") ports();
    color("dimgrey") button_env();
    color("orange") translate([0, 0, e * 40]) retainer();
    color("tan") translate([0, 0, -e * 30]) bracket();
}
