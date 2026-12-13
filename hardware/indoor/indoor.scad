// indoor.scad - the indoor window box: the outdoor case's insides in a lighter shell.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// For a host's window, shelf or counter (../../SITING.md): same carrier, Heltec,
// cell and indicator board, laid out exactly as in the printed outdoor case, so
// its board positions, lid face, clamp posts and Heltec tray are the ones already
// checked there. What changes is everything the weather needed:
//   - 2.5 mm walls instead of 5, no gasket, no hinge, latches or corner bumpers,
//     no pole ribs, no vent
//   - the lid is held by four M3 screws into captive nuts: two long ones into
//     bosses in the corners by the Heltec, two short ones into brackets high on the
//     y = 0 wall, above the cell holder (the carrier fills the other corners, and its
//     locating pegs stand 2.4 mm proud, so a lid that hooks or slides in can't
//     get past them). A screwdriver opens it, nothing else
//   - power comes from the host's USB charger, through a cable port in the bottom
//     wall with a cable-tie anchor inside. The cell stays, so pulling the plug
//     doesn't crash the box or the microSD card (the firmware shuts down cleanly
//     on the power switch, SW2, which is reached with the lid off)
//   - the shared mount socket (../mounts/mount.scad) on the back, so it stands on
//     the sill stand or takes any other attachment
//
// Render one part:  openscad -D 'part="ibase"' -o stl/ibase.stl indoor.scad
// Parts: ibase, ilid, istand (its sill stand), plunger and boot (the outdoor case's); views iassembly, standing.
// Frame as in ../enclosure/case.scad: x along the cell (up when standing), y across, z out of the front.

include <../enclosure/case.scad>
use <../mounts/mount.scad>
include <../mounts/mount_dims.scad>

// The weather-proofing goes: these replace the outdoor case's values everywhere
// (OpenSCAD keeps the last assignment), and everything inside follows `inner`,
// which doesn't depend on them.
wall = 2.5;
r_out = 5.0;
part = "iassembly";

// ---- lid fixing: four M3 screws into captive nuts (5.5 mm across flats, 2.4 thick) ----------
boss_d = 7.5;
boss_at = [[4.0, inner[1] - 4.0], [inner[0] - 4.0, inner[1] - 4.0]];   // the corners by the Heltec, floor to lid
brk_xs = [28, 88];            // the brackets: clear of the clamp posts, the bezel and the label
brk_y = 1.5;                  // screw axis, 1.5 mm in from the y = 0 wall's inside
brk = [10, 4.5];              // bracket width (x) and depth (y)
brk_bot = 29.0;               // its flat underside; the holder below reaches z 19.9 within 5 mm of the wall
nut_top = lid_z - 1.8;        // every nut slot's top, 1.8 mm under the lid
screw_boss = 12;              // M3 x 12 into the bosses
screw_brk = 8;              // M3 x 8 into the brackets
// [x, y, length, how the nut's corners point]: each nut slides in flats-first along its slot
screws = [for (b = boss_at) [b[0], b[1], screw_boss, 90], for (x = brk_xs) [x, brk_y, screw_brk, 0]];

// ---- power: USB cable port in the bottom (x = 0) wall, level with the Heltec's USB-C ----
cport_y = heltec_at[1] + heltec[1] / 2;   // VERIFY: the USB-C receptacle centred on the Heltec's end
cport_z = heltec_at[2] + heltec_pcb_top + 1.6;   // VERIFY: receptacle centre above the Heltec's PCB
cport = [13, 8];              // passes a USB-C plug's overmould (12 x 7 assumed: VERIFY with the cable)
tie_x = 8;                    // cable-tie anchor: a bridge on the floor the tie goes under
plug = [22, 12, 7];           // the plug's overmould, length x width x height (VERIFY with the cable)
cable_bend = 15;              // standing, the cable leaves the bottom face and runs this far down before it can bend
stand_gap = 20;               // so the sill stand leaves this much room under the box (case.scad says 40, for its gland)

// the mount socket sits as on the outdoor case (case.scad's on_back(), mount_drop, mount_depth)
echo(str("indoor box: outer ", outer[0], " x ", outer[1], " x ", outer[2] + lid_t, " mm plus the ", mt_bh,
         " mm socket; sill stand drop ", mount_drop, " mm, depth ", mount_depth, " mm"));

module ibase() {
    difference() {
        union() {
            translate([-wall, -wall, -floor_t]) rbox(outer, r_out);
            on_back() mt_socket_block();
        }
        rbox([inner[0], inner[1], inner[2] + 1], r_in);
        on_back() mt_socket_cut();
        // the brackets' screw holes and nut slots run on into the wall
        for (x = brk_xs) {
            translate([x, brk_y, lid_z - screw_brk - 1]) cylinder(d = 3.2, h = screw_brk + 2, $fn = 24);
            translate([x - 3.3, brk_y - 5.9 / 2, nut_top - 2.6]) cube([brk[0] / 2 + 3.3 + 1, 5.9, 2.6]);
        }
        // USB cable port, a rounded slot
        translate([-wall - 1, cport_y, cport_z]) rotate([0, 90, 0]) hull()
            for (s = [-1, 1]) translate([0, s * (cport[0] - cport[1]) / 2, 0]) cylinder(d = cport[1], h = wall + 2, $fn = 32);
        // SMA bulkhead, as in the outdoor case (side wall near the top, D-flat)
        translate([sma_at[0], inner[1] - 1, sma_at[1]]) rotate([-90, 0, 0]) intersection() {
            cylinder(d = sma_d, h = wall + 2);
            translate([-sma_d / 2, -sma_flat / 2 + (sma_d - sma_flat) / 2, 0]) cube([sma_d, sma_flat, wall + 2]);
        }
    }
    // the shared inside, with the Heltec tray's USB-end wall notched to the floor for the plug
    difference() {
        base_inside();
        translate([tray_at[0] - 1, cport_y - plug[1] / 2 - 0.5, -0.01]) cube([tray_wall + 2, plug[1] + 1, heltec_floor + 5]);
    }
    // screw bosses in the two corners by the Heltec, each with a nut slot open toward y = 0
    for (b = boss_at) difference() {
        translate([b[0], b[1], 0]) cylinder(d = boss_d, h = lid_z, $fn = 40);
        translate([b[0], b[1], lid_z - screw_boss - 1]) cylinder(d = 3.2, h = screw_boss + 2, $fn = 24);
        translate([b[0] - 5.9 / 2, b[1] - boss_d, nut_top - 2.6]) cube([5.9, boss_d + 3.3, 2.6]);
    }
    // brackets on the y = 0 wall: a 45 degree underside so they print without support,
    // and a nut slot open to one side
    for (x = brk_xs) difference() {
        translate([x - brk[0] / 2, -0.01, 0]) hull() {
            translate([0, 0, brk_bot]) cube([brk[0], brk[1] + 0.01, lid_z - brk_bot]);
            translate([0, 0, brk_bot - brk[1]]) cube([brk[0], 0.01, 0.01]);
        }
        translate([x, brk_y, lid_z - screw_brk - 1]) cylinder(d = 3.2, h = screw_brk + 2, $fn = 24);
        translate([x - 3.3, brk_y - 5.9 / 2, nut_top - 2.6]) cube([brk[0] / 2 + 3.3 + 1, 5.9, 2.6]);
    }
    // cable-tie anchor: the tie runs through the tunnel and round the cable lying on top
    difference() {
        translate([tie_x, cport_y - 5, 0]) cube([6, 10, cport_z - 2.0]);
        translate([tie_x + 1.5, cport_y - 6, -0.01]) cube([3, 12, 2.0]);
    }
}

module ilid() {
    difference() {
        union() {
            translate([-wall, -wall, lid_z]) rbox([outer[0], outer[1], lid_t], r_out);
            lid_inside();
        }
        lid_face_cuts();
        for (s = screws) translate([s[0], s[1], lid_z - 1]) cylinder(d = 3.4, h = lid_t + 2, $fn = 24);
    }
    lid_front();
}

// ---- contents for the checks (the board meshes come from this folder's .check/) ------------
module i_carrier_mesh() { translate([bx - 100, by + 147, board_z]) import(".check/carrier.stl"); }
module i_carrier_nobt1_mesh() { translate([bx - 100, by + 147, board_z]) import(".check/carrier_nobt1.stl"); }
module i_ind_mesh() { translate([ind_at[0] + 100, ind_at[1] + 100, ind_back]) rotate([0, 0, -90]) import(".check/indicator.stl"); }
// the USB cable and its plug, pushed into the Heltec's end, the cable out through the port
// and down past the box's bottom face
module usb_cable() {
    plug_end = heltec_at[0];                       // the Heltec's USB end
    translate([plug_end - plug[0], cport_y - plug[1] / 2, cport_z - plug[2] / 2]) cube(plug);
    translate([-wall - cable_bend, cport_y, cport_z]) rotate([0, 90, 0])
        cylinder(d = 4, h = plug_end - plug[0] + wall + cable_bend + 0.01, $fn = 24);
}
// the four lid screws (pan heads on the lid) and their nuts
module lid_screws() {
    for (s = screws) {
        translate([s[0], s[1], lid_z + lid_t - s[2]]) cylinder(d = 3.0, h = s[2], $fn = 24);
        translate([s[0], s[1], lid_z + lid_t]) cylinder(d = 5.5, h = 2.0, $fn = 24);
        translate([s[0], s[1], nut_top - 2.5]) rotate([0, 0, s[3]]) cylinder(d = 6.35, h = 2.4, $fn = 6);
    }
}
module stand_placed() { attachment_placed("stand"); }
module stand_screw() { lock_screw_placed(); }

if (part == "ibase") ibase();
else if (part == "ilid") rotate([180, 0, 0]) translate([0, 0, -(lid_z + lid_t)]) ilid();
// the stand prints standing on its foot
else if (part == "istand") rotate([0, -90, 0]) translate([-stand_foot_x(mount_drop, stand_gap), 0, 0]) sill_stand(mount_drop, mount_depth, stand_gap);
// standing on its sill stand as a host would see it: up is up, the lid faces the room (-y)
else if (part == "standing") multmatrix([[0, -1, 0, 0], [0, 0, -1, 0], [1, 0, 0, 0], [0, 0, 0, 1]]) {
    color("whitesmoke") ibase();
    color("lightgrey") ilid();
    color("orange") stand_placed();
    color("dimgrey") sma_outside();
    color("black") usb_cable();
}
else if (part == "iassembly") {
    color("whitesmoke") ibase();
    color("lightgrey", 0.5) ilid();
    color("orange") stand_placed();
    contents();
}
