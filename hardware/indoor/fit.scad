// fit.scad - the indoor box's interference checks: every one of these must render EMPTY.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Run through build.sh check. OpenSCAD refuses to export an empty object, and
// the build script treats exactly that refusal as a pass.
use <indoor.scad>

check = "";

module box() { ibase(); ilid(); }

// the boards, the cell, the button and the antenna, as in the outdoor case
if (check == "carrier_base") intersection() { ibase(); i_carrier_mesh(); }
if (check == "carrier_lid")  intersection() { ilid(); i_carrier_mesh(); }
if (check == "cell_base")    intersection() { ibase(); cell(); }
if (check == "cell_lid")     intersection() { ilid(); cell(); }
if (check == "heltec_base")  intersection() { ibase(); heltec_box(); }
if (check == "j1_base")      intersection() { ibase(); j1_box(); }
if (check == "j1_lid")       intersection() { ilid(); j1_box(); }
if (check == "lid_base")     intersection() { ilid(); ibase(); }
if (check == "ind_lid")      intersection() { ilid(); i_ind_mesh(); }
if (check == "ind_base")     intersection() { ibase(); i_ind_mesh(); }
if (check == "plunger_lid")  intersection() { ilid(); plunger_inplace(); }
if (check == "plunger_ind")  intersection() { i_ind_mesh(); plunger_inplace(); }
if (check == "sma_base")     intersection() { ibase(); sma_body(); }
if (check == "sma_contents") intersection() { sma_body(); union() { i_carrier_mesh(); heltec_box(); j1_box(); } }
if (check == "antenna_case") intersection() { sma_outside(); box(); }
if (check == "sdcard_access") intersection() { sd_access(); union() { ibase(); heltec_box(); cell(); sma_body(); j1_box(); } }
// what's new here: the USB lead, the lid screws and their nuts
if (check == "usb_base")     intersection() { usb_cable(); ibase(); }
if (check == "usb_contents") intersection() { usb_cable(); union() { i_carrier_mesh(); heltec_box(); j1_box(); cell(); } }
if (check == "screws_base")  intersection() { lid_screws(); ibase(); }
if (check == "screws_lid")   intersection() { lid_screws(); ilid(); }
if (check == "screws_contents") intersection() { lid_screws(); union() { i_carrier_mesh(); heltec_box(); cell(); i_ind_mesh(); sma_body(); usb_cable(); } }
// the long-life build's cradle in place of the holder
if (check == "cradle_case")  intersection() { cradle_placed(); box(); }
if (check == "tab_paths")    intersection() { tab_paths_placed(); union() { i_carrier_nobt1_mesh(); box(); cradle_placed(); } }
// the sill stand: its tongue in the box's socket, the lock screw, and the cable below
if (check == "stand_box")    intersection() { stand_placed(); box(); }
if (check == "stand_cable")  intersection() { stand_placed(); usb_cable(); }
if (check == "stand_screw")  intersection() { stand_screw(); union() { stand_placed(); ibase(); } }
if (check == "stand_antenna") intersection() { stand_placed(); sma_outside(); }
