// fit.scad - interference checks: every one of these must render EMPTY.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Run through build.sh check. OpenSCAD refuses to export an empty object, and
// the build script treats exactly that refusal as a pass.
use <case.scad>
use <../mounts/mount.scad>

check = "";

// The long-life build (cradle.scad): the cradle and its pins against everything
// but the holder it replaces, and the tabs' paths kept clear.
if (check == "cradle_parts")  intersection() { cradle_placed(); carrier_nobt1_mesh(); }
if (check == "cradle_case")   intersection() { cradle_placed(); union() { base(); lid(); } }
if (check == "cradle_cell")   intersection() { cradle_placed(); cell(); }
if (check == "tab_paths")     intersection() { tab_paths_placed(); union() { carrier_nobt1_mesh(); base(); lid(); cradle_placed(); } }

if (check == "carrier_base") intersection() { base(); carrier_mesh(); }
if (check == "carrier_lid")  intersection() { lid(); carrier_mesh(); }
if (check == "cell_lid")     intersection() { lid(); cell(); }
if (check == "cell_base")    intersection() { base(); cell(); }
if (check == "heltec_base")  intersection() { base(); heltec_box(); }
if (check == "j1_base")      intersection() { base(); j1_box(); }
if (check == "j1_lid")       intersection() { lid(); j1_box(); }
if (check == "lid_base")     intersection() { lid(); base(); }
if (check == "ind_lid")      intersection() { lid(); ind_mesh(); }
if (check == "ind_base")     intersection() { base(); ind_mesh(); }
if (check == "ind_contents") intersection() { ind_mesh(); union() { carrier_mesh(); heltec_box(); cell(); } }
if (check == "plunger_lid")  intersection() { lid(); plunger_inplace(); }
if (check == "plunger_ind")  intersection() { ind_mesh(); plunger_inplace(); }
if (check == "sma_base")     intersection() { base(); sma_body(); }
if (check == "sma_contents") intersection() { sma_body(); union() { carrier_mesh(); heltec_box(); j1_box(); } }
// the lid swings open on its hinge without hitting the base or anything inside it
module inside_parts() { carrier_mesh(); heltec_box(); cell(); sma_body(); j1_box(); }
for (a = [15, 45, 90, 135]) {
    if (check == str("swing", a, "_base"))     intersection() { lid_open(a); base(); }
    if (check == str("swing", a, "_contents")) intersection() { lid_open(a); inside_parts(); }
}
if (check == "bumper_hinge") intersection() { bumpers_hinge_side(); union() { hinge_base(); hinge_lid(); } }
// the antenna outside: clear of the corner bumper, the latch arms and the box
if (check == "antenna_bumper") intersection() { sma_outside(); bumper_antenna_corner(); }
if (check == "antenna_case")   intersection() { sma_outside(); union() { base(); lid(); } }
// with the lid open, a card can go in and come out: nothing in the way of the slot
if (check == "sdcard_access")  intersection() { sd_access(); union() { base(); heltec_box(); cell(); sma_body(); j1_box(); } }
// the shared mount (../mounts/): each attachment against the box and its bumpers,
// the lock screw, and the sill stand against what comes out of the box
if (check == "pole_box")    intersection() { attachment_placed("pole"); union() { base(); bumpers_all(); } }
if (check == "wall_box")    intersection() { union() { attachment_placed("wall"); wall_screws_placed(); } union() { base(); bumpers_all(); } }
if (check == "stand_box")   intersection() { attachment_placed("stand"); union() { base(); lid(); bumpers_all(); } }
if (check == "stand_ports") intersection() { attachment_placed("stand"); union() { ports_outside(); sma_outside(); } }
if (check == "lock_screw")  intersection() { lock_screw_placed(); union() { base(); attachment_placed("pole"); } }
if (check == "bumpers_socket") intersection() { bumpers_all(); on_back() mt_socket_block(); }
