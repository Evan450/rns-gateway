// mount.scad - the interchangeable mount: one socket on every box, many attachments.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Each box carries the same dovetail socket on its back. Every attachment (sill
// stand, wall plate, pole clamp, window suction plate, camera adapter) carries the
// matching tongue. So a host who moves the box somewhere the old mount can't go
// swaps the attachment, not the box.
//
// Mount frame, used by everything in this file: the box's back face (the socket
// block's outer face) is z = 0 and the box is at +z. The attachment is at z < 0,
// with its tongue standing up into +z. The tongue slides in along +x, which is UP
// on a box hung upright: the box is lowered onto the tongue until the socket's
// closed top end sits on the tongue's top. Gravity seats it. An optional M3 x 12
// lock screw goes down through the socket's top end into a nut in the tongue, for
// sites where the box shouldn't lift off (outdoors). Both live in this frame; each
// box places mt_socket_block()/mt_socket_cut() with its own transform, and each
// attachment's plate stops at x = mt_len, clear of the screw's head.

include <mount_dims.scad>

// trapezoid in the y-z plane: width wb at z = 0, wt at z = h, extruded along x
module mt_trapezoid(len, wb, wt, h) {
    rotate([90, 0, 90]) linear_extrude(len)
        polygon([[-wb / 2, 0], [wb / 2, 0], [wt / 2, h], [-wt / 2, h]]);
}

// ---- the box side ------------------------------------------------------------------
module mt_socket_block() {
    translate([0, -mt_bw / 2, 0]) cube([mt_blen, mt_bw, mt_bh]);
}

module mt_socket_cut() {
    hc = mt_h + mt_clr_z;
    wb = mt_wb + 2 * mt_clr;
    // the dovetail cavity, open at x = 0, closed by the end wall at x = mt_len
    translate([-1, 0, -0.01]) mt_trapezoid(mt_len + 1, wb, wb + 2 * hc, hc + 0.01);
    // its mouth flares 1 mm a side over the first 4 mm, so the tongue finds its way in
    translate([-1, 0, -0.01]) hull() {
        mt_trapezoid(0.01, wb + 2, wb + 2 + 2 * hc, hc + 0.01);
        translate([5, 0, 0]) mt_trapezoid(0.01, wb, wb + 2 * hc, hc + 0.01);
    }
    // lock screw: clearance hole through the end wall, counterbored for its head
    translate([mt_len - 1, 0, mt_screw_z]) rotate([0, 90, 0]) cylinder(d = 3.4, h = mt_end + 2, $fn = 24);
    translate([mt_blen - mt_cbore, 0, mt_screw_z]) rotate([0, 90, 0]) cylinder(d = 6.2, h = mt_cbore + 1, $fn = 32);
}

// ---- the attachment side --------------------------------------------------------------
module mt_tongue() {
    difference() {
        intersection() {
            mt_trapezoid(mt_len, mt_wb, mt_wt, mt_h);
            // lead-in: the bottom end chamfered 45 degrees, which also prints without support
            hull() {
                translate([mt_h, -mt_wt, 0]) cube([mt_len - mt_h, 2 * mt_wt, mt_h]);
                translate([0, -mt_wt, 0]) cube([mt_len, 2 * mt_wt, 0.01]);
            }
        }
        // lock screw: its hole along the slide, and a slot from the top for an M3 nut
        translate([mt_nut_x - 8, 0, mt_screw_z]) rotate([0, 90, 0]) cylinder(d = 3.2, h = mt_len, $fn = 24);
        translate([mt_nut_x, -5.9 / 2, -0.8]) cube([2.7, 5.9, mt_h + 1]);
    }
}

// The lock screw (M3 x 12, pan head) and its nut as fitted, for the fit checks
module mt_lock_screw() {
    translate([mt_blen - mt_cbore, 0, mt_screw_z]) rotate([0, -90, 0]) cylinder(d = 3.0, h = 12, $fn = 24);
    translate([mt_blen - mt_cbore, 0, mt_screw_z]) rotate([0, 90, 0]) cylinder(d = 5.5, h = 2.0, $fn = 24);
    translate([mt_nut_x + 0.15, -5.5 / 2, mt_screw_z - 2.75]) cube([2.4, 5.5, 5.5]);
}

// ---- attachments ------------------------------------------------------------------------
// Each is in the mount frame: its tongue at x 0..mt_len on z >= 0, the rest at z <= 0.

// Sill stand: stands the box upright on a windowsill, shelf or desk, its back to
// the glass. The box hangs on the tongue and clears the foot by `gap`, so the
// foot only stops it tipping; a box with a cable out of its bottom face asks for
// room to bend it. `drop` is how far below the tongue's root the box's bottom
// face is (each box says), `depth` how far the box stands out from its back.
function stand_foot_x(drop, gap = 2) = -drop - gap - st_t;
module sill_stand(drop, depth, gap = 2, width = 60) {
    foot_x = stand_foot_x(drop, gap);
    front = depth + 25;                     // the foot reaches 25 mm past the box's front
    back = 25;                              // and 25 mm behind its back
    translate([foot_x, -width / 2, -st_t]) cube([mt_len - foot_x, width, st_t]);    // back plate
    translate([foot_x, -width / 2, -back]) cube([st_t, width, back + front]);       // foot
    // gussets behind the plate, out of the box's way
    for (y = [-width / 2, width / 2 - st_t])
        translate([foot_x + st_t, y + st_t, -st_t]) rotate([90, 0, 0])
            linear_extrude(st_t) polygon([[0, 0], [0, -(back - st_t)], [back * 1.6, 0]]);
    mt_tongue();
}

// Pole clamp: two stainless hose clamps through the slots, round a pole, post or
// railing behind. A 90 degree V-groove down the back centres a round pole and
// seats a square post on its corners. Prints tongue up, the groove's 45 degree
// faces on the bed side.
pc_t = 14;                    // plate thickness
pc_w = 60;
pc_slot = [14, 2.5];          // for clamps up to 12.7 mm (1/2 in) wide
pc_slot_z = -3.5;             // the slots' top, under the tongue; the groove's apex is at their floor
pc_slot_xs = [10, 45];
pc_v = 8;                     // groove depth
module pole_clamp() {
    difference() {
        translate([-5, -pc_w / 2, -pc_t]) cube([mt_len + 5, pc_w, pc_t]);
        for (x = pc_slot_xs) translate([x - pc_slot[0] / 2, -pc_w / 2 - 1, pc_slot_z - pc_slot[1]]) cube([pc_slot[0], pc_w + 2, pc_slot[1]]);
        translate([mt_len / 2 - 2.5, 0, -pc_t]) rotate([0, 90, 0]) rotate([0, 0, 45]) cube([pc_v * sqrt(2), pc_v * sqrt(2), mt_len + 12], center = true);
    }
    mt_tongue();
}

// Wall plate: four countersunk wood screws (4 mm, 8 mm heads) into a wall, a
// fence board, a window frame or a shelf's side. The holes sit outside the box's
// socket block, so they're reachable until the box goes on and hidden after.
wp_t = 5;
wp = [mt_len + 6, 72];        // x from -6, y across
wp_holes = [[6, -31], [6, 31], [54, -31], [54, 31]];
module wall_plate() {
    difference() {
        translate([-6, -wp[1] / 2, -wp_t]) cube([wp[0], wp[1], wp_t]);
        for (h = wp_holes) translate([h[0], h[1], -wp_t - 1]) {
            cylinder(d = 4.5, h = wp_t + 2, $fn = 24);
            translate([0, 0, wp_t + 1 - 4.25]) cylinder(d1 = 0, d2 = 8.5, h = 4.26, $fn = 32);   // 90 degree countersink
        }
    }
    mt_tongue();
}
// the wood screws as driven, heads flush, for the fit checks
module wall_screws() {
    for (h = wp_holes) translate([h[0], h[1], 0]) {
        translate([0, 0, -4.25]) cylinder(d1 = 0, d2 = 8.0, h = 4.0, $fn = 32);
        translate([0, 0, -40]) cylinder(d = 4.0, h = 40, $fn = 24);
    }
}

// Every attachment, by name, for the boxes' files and checks
module attachment(name, drop = 0, depth = 0, gap = 2) {
    if (name == "pole") pole_clamp();
    else if (name == "wall") wall_plate();
    else if (name == "stand") sill_stand(drop, depth, gap);
}

// Printing the attachments that fit every box (each box's file prints its own sill
// stand, sized to it). Render one: openscad -D 'part="pole"' -o stl/pole.stl mount.scad
// Both print tongue up.
part = "";
if (part == "pole") translate([0, 0, pc_t]) pole_clamp();
else if (part == "wall") translate([0, 0, wp_t]) wall_plate();
