// fit.scad - interference checks for the hard case: every one must render EMPTY
// (or come out as faces that only touch). Run through build.sh check.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
use <hardcase.scad>
use <../mounts/mount.scad>

check = "";

// The long-life build (../enclosure/cradle.scad), as in the printed case's checks
if (check == "cradle_parts")    intersection() { cradle_placed(); carrier_nobt1_mesh(); }
if (check == "cradle_case")     intersection() { cradle_placed(); union() { tray(); retainer(); case_shell(); } }
if (check == "cradle_cell")     intersection() { cradle_placed(); cell(); }
if (check == "tab_paths")       intersection() { tab_paths_placed(); union() { carrier_nobt1_mesh(); tray(); retainer(); cradle_placed(); } }

module contents() { carrier_mesh(); cell(); heltec_box(); j1_box(); }

if (check == "tray_case")         intersection() { tray(); case_shell(); }
if (check == "retainer_case")     intersection() { retainer(); case_shell(); }
if (check == "tray_retainer")     intersection() { tray(); retainer(); }
if (check == "carrier_tray")      intersection() { tray(); carrier_mesh(); }
if (check == "carrier_retainer")  intersection() { retainer(); carrier_mesh(); }
if (check == "cell_tray")         intersection() { tray(); cell(); }
if (check == "cell_retainer")     intersection() { retainer(); cell(); }
if (check == "heltec_tray")       intersection() { tray(); heltec_box(); }
// the posts that clamp the Heltec land on its PCB edge, inside its envelope: everything else must miss it
if (check == "heltec_retainer")   intersection() { retainer(); difference() { heltec_box(); heltec_post_zone(); } }
if (check == "j1_parts")          intersection() { j1_box(); union() { tray(); retainer(); } }
if (check == "ind_tray")          intersection() { tray(); ind_mesh(); }
if (check == "ind_others")        intersection() { ind_mesh(); union() { retainer(); contents(); case_shell(); } }
if (check == "button_all")        intersection() { button_env(); union() { tray(); retainer(); ind_mesh(); contents(); } }
if (check == "ports_all")         intersection() { ports(); union() { tray(); retainer(); contents(); ind_mesh(); } }
// the hole in the retainer leaves the power switch open from above
if (check == "sw2_access")        intersection() { retainer(); sw2_column(); }

// the shared mount (../mounts/): each attachment against the bracket and its bolts, the
// lock screw, the nuts' way into their pockets past the socket, and the sill stand
// against the case's outside (a plain box: VERIFY) and what comes out of its bottom
if (check == "pole_bracket")  intersection() { attachment_placed("pole"); union() { bracket(); bolt_hw(); } }
if (check == "wall_bracket")  intersection() { union() { attachment_placed("wall"); wall_screws_placed(); } union() { bracket(); bolt_hw(); } }
if (check == "stand_case")    intersection() { attachment_placed("stand"); union() { bracket(); bolt_hw(); case_outer_env(); ports_outside(); } }
if (check == "lock_screw")    intersection() { lock_screw_placed(); union() { bracket(); attachment_placed("pole"); } }
if (check == "nut_paths")     intersection() { nut_paths(); on_back() mt_socket_block(); }
if (check == "bolts_bracket") intersection() { bolt_hw(); bracket(); }
