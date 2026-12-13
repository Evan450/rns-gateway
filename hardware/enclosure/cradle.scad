// cradle.scad - the long-life build's cell cradle: holds a tabbed 18650 where the
// Keystone 1042 holder would sit, at the same height, so neither case changes.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The long-life build leaves BT1 (the holder) off the carrier and solders a cell
// with welded nickel tabs to the holder's own pads (hardware/SOLDERING.md). The
// tabs only carry current: this cradle and the case's cell rib (lid rib in the
// printed case, retainer rib in the hard case) hold the cell, as they hold it in
// the holder today. Two printed pins locate the cradle in the holder's two 3.45 mm
// peg holes, so it can't creep into the tabs.
//
// Frame: origin at the holder's centre on the carrier's top face, x along the
// cell (+x is the cell's + end, carrier pad 1, the right-hand end in the layout),
// y across, z up. The cases place it with cradle_placed() at the holder's spot.
// Hole and pad positions are read from carrier.kicad_pcb (BT1 at 145, 135.5, 180 deg).
//
// Print: cradle on its base plate, no supports; pins standing on end. PETG or ASA,
// as the case. Push both pins into the cradle before fitting it.

cr_holes = [[27.62, 8], [-27.62, -8]];    // the holder's two 3.45 mm peg holes
cr_pad_x = 39.69;                         // the holder's SMD pads, 7.5 x 6.5 mm, at +-x
cr_half_w = 9.9;                          // inside the holder body (+-10.35) and its courtyard (+-10.83)
cr_plate = [62, 1.6];                     // stops at +-31: the tabs come down past each end of the cell
cr_saddle_x = 24;                         // saddle centres, +-x
cr_saddle_w = 8;
cr_pin_d = 3.15;                          // slips into the board's 3.45 hole; pressed into the cradle's 3.1
cr_pin_len = 3.0;                         // through the 1.6 mm plate and the 1.6 mm board, 0.2 short

function cr_axis(cell_d, cell_top) = cell_top - cell_d / 2;

module cradle(cell_d = 18.6, cell_top = 21.5) {
    axis = cr_axis(cell_d, cell_top);
    r = cell_d / 2 + 0.15;
    difference() {
        union() {
            translate([-cr_plate[0] / 2, -cr_half_w, 0]) cube([cr_plate[0], 2 * cr_half_w, cr_plate[1]]);
            // saddles stop 2 mm under the axis, so their cheeks stay over 0.6 mm thick
            for (x = [-cr_saddle_x, cr_saddle_x])
                translate([x - cr_saddle_w / 2, -cr_half_w, 0]) cube([cr_saddle_w, 2 * cr_half_w, axis - 2]);
        }
        translate([-cr_plate[0], 0, axis]) rotate([0, 90, 0]) cylinder(r = r, h = 2 * cr_plate[0], $fn = 120);
        for (h = cr_holes) translate([h[0], h[1], -1]) cylinder(d = 3.1, h = cr_plate[1] + 2, $fn = 32);
        // "+" cut into the plate's top at the + end, so the cell goes in the right way
        translate([14, 0, cr_plate[1] - 0.6]) {
            cube([5, 1.2, 1.2], center = true);
            cube([1.2, 5, 1.2], center = true);
        }
    }
}

// The pins as fitted: from the board's underside up through the plate.
module cradle_pins() {
    for (h = cr_holes) translate([h[0], h[1], -1.6]) cylinder(d = cr_pin_d, h = cr_pin_len, $fn = 32);
}

module cradle_assembled(cell_d = 18.6, cell_top = 21.5) {
    cradle(cell_d, cell_top);
    cradle_pins();
}

// Where each tab runs: down the cell's end face and along to its pad. Nothing
// but the tab may be in here (fit checks). x from the cell's end to the pad's far edge.
module tab_paths(cell_len = 65.5, cell_d = 18.6, cell_top = 21.5) {
    axis = cr_axis(cell_d, cell_top);
    for (s = [-1, 1])
        translate([s > 0 ? cell_len / 2 : -cr_pad_x - 3.75, -4, 0.01])
            cube([cr_pad_x + 3.75 - cell_len / 2, 8, axis]);
}

module cradle_print() {
    translate([0, 0, 0]) cradle();
    for (i = [0, 1, 2]) translate([-10 + 10 * i, 20, 0]) cylinder(d = cr_pin_d, h = cr_pin_len, $fn = 32);   // one spare
}

cradle_print();
