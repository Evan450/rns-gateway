#!/usr/bin/env python3
# build.py - the 3D viewer of every box and mount, built from the .scad sources.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#
# Every part is rendered by OpenSCAD from the real modules in ../enclosure,
# ../indoor, ../hardcase and ../mounts, in its assembled position, then welded,
# quantised and packed with the viewer (src/) into one self-contained page,
# hardware.html, that opens from disk with no server and no network.
#
#   py -3.13 build.py           render what changed, write hardware.html
#   py -3.13 build.py --force   render everything again
#   py -3.13 build.py --open    ... and open the page
#
# The board meshes come from each box's .check/ (its build.sh check exports them
# from KiCad), so run that first after a board changes. Nothing here invents a
# dimension: positions, explode directions aside, are the .scad files' own, and
# the printed volumes are checked against the numbers the READMEs quote.

import argparse
import base64
import concurrent.futures as cf
import datetime
import gzip
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import webbrowser
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HW = HERE.parent
CACHE = HERE / ".cache"
SRC = HERE / "src"
OUT = HERE / "hardware.html"
OSC = Path(os.environ.get("OPENSCAD", Path.home() / "Applications/OpenSCAD-2026.11.12-x86-64/openscad.com"))

# ---- helpers placed after each box's file is included ------------------------------------
# These only split a module into the pieces an exploded view needs, or stand in
# for a bought part the .scad files draw as a check envelope. Each says which.

COMMON = r"""
// the lock screw and its nut, split from mt_lock_screw() (../mounts/mount.scad);
// the nut is drawn as a hex rather than the check's box
module r_lock_screw() on_back() translate([mt_blen - mt_cbore, 0, mt_screw_z]) {
    rotate([0, -90, 0]) cylinder(d = 3.0, h = 12, $fn = 24);
    rotate([0, 90, 0]) cylinder(d = 5.5, h = 2.0, $fn = 24);
}
module r_lock_nut() on_back() translate([mt_nut_x + 0.15, 0, mt_screw_z]) rotate([0, 90, 0])
    cylinder(d = 5.5 / cos(30), h = 2.4, $fn = 6);
module r_origin() on_back() cube(1);
"""

PRINTED_CASE = r"""
// bumpers_all() (case.scad), one corner at a time
module r_bumper(i) {
    if (i == 0) translate([-wall + r_out, -wall + r_out, -floor_t]) bumper();
    if (i == 1) translate([inner[0] + wall - r_out, -wall + r_out, -floor_t]) mirror([1, 0, 0]) bumper();
    if (i == 2) translate([inner[0] + wall - r_out, inner[1] + wall - r_out, -floor_t]) mirror([1, 0, 0]) mirror([0, 1, 0]) bumper();
    if (i == 3) translate([-wall + r_out, inner[1] + wall - r_out, -floor_t]) mirror([0, 1, 0]) bumper();
}
// the boot in its seat: the groove lid_face_cuts() leaves at lid_z + lid_t - 1.6
module r_boot() translate([btn_xy()[0], btn_xy()[1], lid_z + lid_t - 1.6]) boot();
// stand-in: the hinge's M3 x 35 screws and nylocs (case.scad draws only their holes)
module r_hinge_screws() for (g = hinge_groups) translate([g, hinge_axis[0], hinge_axis[1]]) rotate([0, 90, 0]) {
    translate([0, 0, -2.2]) cylinder(d = 5.5, h = 2.2, $fn = 32);
    translate([0, 0, -0.01]) cylinder(d = 3, h = 35, $fn = 20);
    translate([0, 0, 3 * knuckle + 2 * knuckle_gap]) cylinder(d = 5.5 / cos(30), h = 4, $fn = 6);
}
"""

INDOOR = r"""
// lid_screws() (indoor.scad), screws and nuts apart
module r_lid_screws() for (s = screws) {
    translate([s[0], s[1], lid_z + lid_t - s[2]]) cylinder(d = 3.0, h = s[2], $fn = 24);
    translate([s[0], s[1], lid_z + lid_t]) cylinder(d = 5.5, h = 2.0, $fn = 24);
}
module r_lid_nuts() for (s = screws) translate([s[0], s[1], nut_top - 2.5]) rotate([0, 0, s[3]]) cylinder(d = 6.35, h = 2.4, $fn = 6);
"""

HARDCASE = r"""
// stand-in for the bought Pelican 1060: the 3 mm shell hardcase.scad's own
// assembly view draws, split at the base's rim, with a rim band out to the
// outside size it assumes (case_out) and the holes the README says to drill
module r_shell(z0, z1) translate([-3, -3, z0]) rbox([interior[0] + 6, interior[1] + 6, z1 - z0], r_case + 3);
module r_rim(z0, z1) translate([-case_end, interior[1] / 2 - case_out[1] / 2, z0]) rbox([case_out[0], case_out[1], z1 - z0], 16);
module r_pelican_base() difference() {
    union() { r_shell(-case_floor_t, base_depth); r_rim(base_depth - 8, base_depth); }
    case_inside();
    for (y = [gland_y, vent_y]) translate([-10, y, port_z]) rotate([0, 90, 0]) cylinder(d = 12.5, h = 20);
    translate([sma_x, interior[1] - 1, port_z]) rotate([-90, 0, 0]) cylinder(d = sma_d, h = 10);
    for (b = bolts) translate([b[0], b[1], -10]) cylinder(d = 5.5, h = 20);
}
module r_pelican_lid() difference() {
    union() { r_shell(base_depth, lid_face + 3); r_rim(base_depth, base_depth + 6); }
    case_inside();
    translate([btn_at[0], btn_at[1], lid_face - 1]) cylinder(d = btn_hole, h = 10);
}
// ports() split: the gland and vent nuts inside the end wall, the SMA's inside the side wall
module r_ports_in() for (y = [gland_y, vent_y]) translate([0, y, port_z]) rotate([0, 90, 0]) { cylinder(d = 19, h = 5, $fn = 6); cylinder(d = 12, h = 9); }
module r_sma_in() translate([sma_x, interior[1], port_z]) rotate([90, 0, 0]) { cylinder(d = 9.5, h = 3, $fn = 6); cylinder(d = 6.5, h = 10); }
// the antenna outside, as case.scad's sma_outside() draws it, on this case's jack
module r_antenna() translate([sma_x, interior[1] + 3, port_z]) {
    rotate([-90, 0, 0]) { cylinder(d = 9.5, h = 3, $fn = 6); cylinder(d = 6.4, h = 9); }
    translate([0, 14, 0]) { sphere(d = 11); rotate([0, 90, 0]) cylinder(d = 10, h = 150); }
    translate([0, 9, 0]) rotate([-90, 0, 0]) cylinder(d = 10, h = 5);
}
// stand-in: the anti-vandal pushbutton, from button_env()'s numbers (btn_body)
module r_button() translate([btn_at[0], btn_at[1], 0]) {
    translate([0, 0, lid_face - btn_body[1]]) cylinder(d = 16, h = btn_body[1], $fn = 48);
    translate([0, 0, lid_face - 4]) cylinder(d = btn_body[0], h = 4, $fn = 6);
    translate([0, 0, lid_face + 3]) cylinder(d = 19, h = 1.5, $fn = 48);
    translate([0, 0, lid_face + 3]) cylinder(d = 12, h = 2.6, $fn = 48);
}
// bolt_hw() split, with the heads it leaves out (pan heads on the floor's inside face)
module r_bolts() for (b = bolts) translate([b[0], b[1], 0]) {
    translate([0, 0, -20]) cylinder(d = 5, h = 20.01, $fn = 24);
    cylinder(d = 8.5, h = 3.3, $fn = 32);
}
module r_bolt_nuts() for (b = bolts) translate([b[0], b[1], br_z0 + 0.5]) cylinder(d = 8 / cos(30), h = 5, $fn = 6);
"""

PRINTED_ECHO = r"""
echo(RJ = [["board_z", board_z], ["board_top", board_top], ["ind_back", ind_back], ["ind_t", ind[2]],
    ["lid_z", lid_z], ["lid_t", lid_t], ["inner", inner], ["outer", outer], ["wall", wall], ["floor_t", floor_t],
    ["hinge_axis", hinge_axis], ["mount_drop", mount_drop], ["mount_depth", mount_depth],
    ["stand_gap", stand_gap], ["foot_x", stand_foot_x(mount_drop, stand_gap)]]);
"""
HARDCASE_ECHO = r"""
echo(RJ = [["board_z", board_z], ["board_top", board_top], ["ind_back", ind_back], ["ind_t", ind[2]],
    ["interior", interior], ["base_depth", base_depth], ["lid_face", lid_face], ["case_floor_t", case_floor_t],
    ["case_out", case_out], ["case_end", case_end], ["mount_drop", mount_drop], ["mount_depth", mount_depth],
    ["stand_gap", stand_gap], ["foot_x", stand_foot_x(mount_drop, stand_gap)]]);
"""
MOUNT_ECHO = r"""
echo(RJ = [["mt_len", mt_len], ["mt_blen", mt_blen], ["mt_bw", mt_bw], ["mt_bh", mt_bh], ["pc_t", pc_t],
    ["pc_w", pc_w], ["pc_v", pc_v], ["pc_slot", pc_slot], ["pc_slot_z", pc_slot_z], ["pc_slot_xs", pc_slot_xs],
    ["wp_t", wp_t], ["wp", wp], ["st_t", st_t]]);
"""


def P(id, label, expr, mat, ex=(0, 0, 0), **kw):
    """One part: `expr` is the OpenSCAD statement that draws it in the box's frame."""
    d = dict(id=id, label=label, expr=expr, mat=mat, ex=list(ex))
    d.update(kw)
    return d


def attachments(file, stand_note):
    return [
        P("pole", "Pole clamp", 'attachment_placed("pole");', "mount", mount=["pole"], fixed=True, printed=True,
          group="Mount", src="mounts/mount.scad · pole_clamp()", callout=True,
          note="Two stainless hose clamps up to 12.7 mm wide go through its slots and round the pole. "
               "A 90° V-groove down its back centres a round pole and seats a square post on its corners."),
        P("wall", "Wall plate", 'attachment_placed("wall");', "mount", mount=["wall"], fixed=True, printed=True,
          group="Mount", src="mounts/mount.scad · wall_plate()", callout=True,
          note="Four countersunk 4 mm wood screws, outside the socket's footprint: reachable until the box goes on."),
        P("wall_screws", "Wood screws, 4 mm", "wall_screws_placed();", "steel", mount=["wall"], fixed=True,
          group="Mount", src="mounts/mount.scad · wall_screws()", standin=True,
          note="As driven, heads flush. A common size, not a chosen part."),
        P("stand", "Sill stand", 'attachment_placed("stand");', "mount", mount=["stand"], fixed=True, printed=True,
          group="Mount", src=f"{file} · sill_stand()", callout=True, note=stand_note),
        P("lock_nut", "Lock nut, M3", "r_lock_nut();", "steel", mount=["pole", "wall", "stand"], fixed=True,
          lock=True, ex=(0, 0, 14), group="Mount", src="mounts/mount.scad · mt_lock_screw()",
          note="Sits in the slot in the tongue's top end."),
        P("lock_screw", "Lock screw, M3 × 12", "r_lock_screw();", "steel", mount=["pole", "wall", "stand"],
          lock=True, ex=(55, 0, 0), group="Mount", src="mounts/mount.scad · mt_lock_screw()", callout=True,
          note="Optional: down through the socket's top into the nut in the tongue, for sites where the box "
               "mustn't lift off (anywhere outdoors, or where it could be knocked upward)."),
    ]


def boards(file, carrier, carrier_nobt1, ind, z_board, z_ind, lift):
    """The carrier (either build), the long-life cradle, the cell, the Heltec and the indicator board."""
    c, h, cr, ce, i = lift
    return [
        P("carrier", "Carrier board (rev B)", f"{carrier}();", "pcb", ex=(0, 0, c), variant="holder", pcb=z_board,
          group="Electronics", src="carrier/carrier.kicad_pcb (KiCad export)", callout=True,
          note="The populated carrier, exported from KiCad: solar charger, power switching, the panel terminal "
               "and the Keystone 1042 cell holder (BT1)."),
        P("carrier_nobt1", "Carrier board, no BT1", f"{carrier_nobt1}();", "pcb", ex=(0, 0, c), variant="longlife",
          pcb=z_board, group="Electronics", src="carrier/carrier.kicad_pcb (KiCad export, BT1 left off)",
          callout=True, note="The long-life build leaves the holder off and solders a tabbed cell to its pads."),
        P("cradle", "Cell cradle", "cradle_placed();", "print2", ex=(0, 0, cr), variant="longlife", printed=True,
          group="Electronics", src="enclosure/cradle.scad · cradle_assembled()", callout=True,
          note="Holds the tabbed cell where the holder sat, at the same height, located by two printed pins in "
               "the holder's peg holes. The tabs only carry current."),
        P("cell", "18650 cell", "cell();", "cell", ex=(0, 0, ce), group="Electronics", callout=True,
          src=f"{file} · cell()", note="18.6 × 65.5 mm: the largest 18650 expected. Held from above by a rib."),
        P("heltec", "Heltec WiFi LoRa 32 V4", "heltec_box();", "module", ex=(0, 0, h), group="Electronics",
          standin=True, callout=True, src=f"{file} · heltec_box()",
          note="Its envelope from Heltec's drawing, 51.7 × 25.4 × 10.7 mm (a stand-in block), in its tray."),
        P("indicator", "Indicator board", f"{ind}();", "pcb", ex=(0, 0, i), pcb=z_ind, lid=True,
          group="Electronics", src="indicator/indicator.kicad_pcb (KiCad export)", callout=True,
          note="Four lights and the booth button's switch, parts facing the front."),
    ]


BOXES = {
    "outdoor": dict(
        label="Printed outdoor case", short="Outdoor",
        file="enclosure/case.scad", helpers=COMMON + PRINTED_CASE, echo=PRINTED_ECHO,
        blurb="Printed in ASA for a pole or a wall outside: 5 mm walls, a gasketed lid hinged like a door with "
              "two latches, TPU corner bumpers. The cable gland and vent point down; the antenna stands up from "
              "an SMA bulkhead in the side wall.",
        lid="hinge",
        checks={"pole": ["pole_box", "lock_screw", "bumpers_socket"], "wall": ["wall_box", "bumpers_socket"],
                "stand": ["stand_box", "stand_ports", "bumpers_socket"]},
        parts=[
            P("base", "Base", "base();", "print", printed=True, xray=True, group="Shell",
              src="enclosure/case.scad · base()", callout=True,
              note="5 mm walls, 8 mm corner radius, gasket groove in the rim, the mount socket on the back, "
                   "gland and vent in the bottom wall, SMA bulkhead in the side wall."),
            P("lid", "Lid", "lid();", "print_lid", ex=(0, 0, 150), printed=True, xray=True, lid=True, group="Shell",
              src="enclosure/case.scad · lid()", callout=True,
              note="The front: hinged on the right, two latches on the left, the label, four light windows and "
                   "the button's bore. A hard stop sets the gasket's squeeze, not how hard anyone pushes."),
            P("bumper0", "Corner bumper, bottom right", "r_bumper(0);", "tpu", ex=(-22, -22, -4), printed=True, group="Shell",
              src="enclosure/case.scad · bumper()", note="TPU boot pressed over a vertical corner, lip under the floor."),
            P("bumper1", "Corner bumper, top right", "r_bumper(1);", "tpu", ex=(22, -22, -4), printed=True, group="Shell",
              src="enclosure/case.scad · bumper()", callout=True,
              note="TPU boot pressed over a vertical corner, lip under the floor."),
            P("bumper2", "Corner bumper, top left", "r_bumper(2);", "tpu", ex=(22, 22, -4), printed=True, group="Shell",
              src="enclosure/case.scad · bumper()", note="TPU boot pressed over a vertical corner, lip under the floor."),
            P("bumper3", "Corner bumper, bottom left", "r_bumper(3);", "tpu", ex=(-22, 22, -4), printed=True, group="Shell",
              src="enclosure/case.scad · bumper()", note="TPU boot pressed over a vertical corner, lip under the floor."),
            P("hinge_screws", "Hinge screws, M3 × 35", "r_hinge_screws();", "steel", ex=(-45, 0, 0),
              group="Hardware", standin=True, src="renders/build.py · r_hinge_screws()",
              note="Stainless, with nyloc nuts: one per group of three knuckles. case.scad draws only their holes."),
            *boards("enclosure/case.scad", "carrier_mesh", "carrier_nobt1_mesh", "ind_mesh", ("board_z", "board_top"),
                    ("ind_back", "ind_top"), (40, 52, 62, 85, 110)),
            P("plunger", "Button plunger", "plunger_inplace();", "print", ex=(0, 0, 128), printed=True, lid=True,
              group="Hardware", src="enclosure/case.scad · plunger()",
              note="Carries a press from the boot down to the indicator board's switch. Its collar keeps it in "
                   "the lid's counterbore."),
            P("boot", "Button boot", "r_boot();", "tpu", ex=(0, 0, 178), printed=True, lid=True, group="Hardware",
              src="enclosure/case.scad · boot()", callout=True,
              note="TPU 95A dome: seals the bore and gives a press you can feel."),
            P("sma_in", "SMA bulkhead", "sma_body();", "brass", ex=(0, -22, 0), group="Hardware",
              src="enclosure/case.scad · sma_body()", note="Inside the side wall; a D-flat stops it turning."),
            P("antenna", "Antenna", "sma_outside();", "rubber", ex=(0, 45, 0), group="Outside", standin=True,
              src="enclosure/case.scad · sma_outside()", callout=True,
              note="A swivel stub on the SMA jack, bent to point up (stand-in)."),
            P("ports", "Cable gland and vent", "ports_outside();", "nylon", ex=(-40, 0, 0), group="Outside",
              standin=True, src="enclosure/case.scad · ports_outside()", callout=True,
              note="M12 gland for the panel lead, its lead straight for 15 mm, and the breathable vent plug "
                   "beside it, both pointing down (sizes still to verify)."),
            *attachments("enclosure/case.scad",
                         "Sized for this box: 40 mm clear under it for the gland and its lead."),
        ],
    ),
    "indoor": dict(
        label="Indoor window box", short="Indoor",
        file="indoor/indoor.scad", helpers=COMMON + PRINTED_CASE + INDOOR, echo=PRINTED_ECHO,
        blurb="The outdoor case's insides in a 2.5 mm shell for a host's sill, shelf or counter: no gasket, hinge, "
              "latches or bumpers, the lid held by four M3 screws, power from the host's USB charger. "
              "The cell stays, so pulling the plug doesn't crash it.",
        lid=None,
        checks={"stand": ["stand_box", "stand_cable", "stand_screw", "stand_antenna"]},
        parts=[
            P("ibase", "Base", "ibase();", "print", printed=True, xray=True, group="Shell",
              src="indoor/indoor.scad · ibase()", callout=True,
              note="2.5 mm walls; bosses and brackets with captive nuts for the lid screws; the USB cable port "
                   "and a cable-tie anchor in the bottom wall; the mount socket on the back."),
            P("ilid", "Lid", "ilid();", "print_lid", ex=(0, 0, 150), printed=True, xray=True, group="Shell",
              src="indoor/indoor.scad · ilid()", callout=True,
              note="The outdoor lid's face, held by four M3 screws. A screwdriver opens it, nothing else."),
            *boards("enclosure/case.scad", "i_carrier_mesh", "i_carrier_nobt1_mesh", "i_ind_mesh", ("board_z", "board_top"),
                    ("ind_back", "ind_top"), (40, 52, 62, 85, 110)),
            P("plunger", "Button plunger", "plunger_inplace();", "print", ex=(0, 0, 128), printed=True,
              group="Hardware", src="enclosure/case.scad · plunger()",
              note="Carries a press from the boot down to the indicator board's switch."),
            P("boot", "Button boot", "r_boot();", "tpu", ex=(0, 0, 178), printed=True, group="Hardware",
              src="enclosure/case.scad · boot()", note="The outdoor case's TPU dome."),
            P("lid_nuts", "Lid nuts, M3", "r_lid_nuts();", "steel", ex=(0, 0, 136), group="Hardware",
              src="indoor/indoor.scad · lid_screws()", note="Captive, slid flats-first into their slots."),
            P("lid_screws", "Lid screws, M3", "r_lid_screws();", "steel", ex=(0, 0, 195), group="Hardware",
              src="indoor/indoor.scad · lid_screws()", callout=True,
              note="M3 × 12 into the corner bosses by the Heltec, M3 × 8 into the brackets over the cell."),
            P("sma_in", "SMA bulkhead", "sma_body();", "brass", ex=(0, -22, 0), group="Hardware",
              src="enclosure/case.scad · sma_body()", note="Inside the side wall."),
            P("antenna", "Antenna", "sma_outside();", "rubber", ex=(0, 45, 0), group="Outside", standin=True,
              src="enclosure/case.scad · sma_outside()", callout=True, note="A swivel stub, bent to point up."),
            P("usb", "USB-C lead", "usb_cable();", "nylon", ex=(-45, 0, 0), group="Outside", standin=True,
              src="indoor/indoor.scad · usb_cable()", callout=True,
              note="From the host's charger into the Heltec's USB-C, out through the bottom wall: the plug's "
                   "overmould and lead as assumed (to verify with the cable)."),
            *attachments("indoor/indoor.scad",
                         "Sized for this box: 20 mm clear under it for the USB lead."),
        ],
    ),
    "hardcase": dict(
        label="Pelican 1060 hard case", short="Hard case",
        file="hardcase/hardcase.scad", helpers=COMMON + HARDCASE, echo=HARDCASE_ECHO,
        blurb="The sturdy build: a bought Pelican 1060 (IP67, clear lid) replaces the shell, seal, latch and hinge. "
              "A printed tray and retainer hold the boards inside; a bracket bolted through the floor carries the "
              "same mount socket.",
        lid="pelican",
        checks={"pole": ["pole_bracket", "lock_screw", "nut_paths", "bolts_bracket"],
                "wall": ["wall_bracket", "nut_paths", "bolts_bracket"],
                "stand": ["stand_case", "nut_paths", "bolts_bracket"]},
        parts=[
            P("pbase", "Pelican 1060 base", "r_pelican_base();", "pelican", ex=(0, 0, 30), xray=True, group="Shell", standin=True,
              src="renders/build.py · r_pelican_base()", callout=True,
              note="Bought, not printed: polycarbonate, IP67. Drawn as hardcase.scad's 3 mm shell (interior "
                   "210 × 108 × 36.6 mm, to verify) with a rim out to its assumed 251 × 142 mm outside, and the "
                   "drilled holes: gland, vent, SMA and the bracket's four bolts."),
            P("plid", "Pelican clear lid", "r_pelican_lid();", "clear", ex=(0, 0, 200), lid=True, group="Shell",
              standin=True, src="renders/build.py · r_pelican_lid()", callout=True,
              note="The whole lid is the light window. One 16 mm hole for the pushbutton."),
            P("tray", "Tray", "tray();", "print", ex=(0, 0, 62), printed=True, group="Inside",
              src="hardcase/hardcase.scad · tray()", callout=True,
              note="Drops into the base on rails; holds the carrier, the Heltec and the indicator board, and is the "
                   "template for the bracket's holes."),
            *boards("hardcase/hardcase.scad", "carrier_mesh", "carrier_nobt1_mesh", "ind_mesh", ("board_z", "board_top"),
                    ("ind_back", "ind_top"), (85, 94, 104, 122, 142)),
            P("retainer", "Retainer", "retainer();", "print2", ex=(0, 0, 165), printed=True, group="Inside",
              src="hardcase/hardcase.scad · retainer()", callout=True,
              note="A plate just under the lid: its posts clamp the boards and the cell down, and the lid holds it "
                   "down. A hole in it reaches the carrier's power switch."),
            P("button", "Pushbutton, 16 mm", "r_button();", "steel", ex=(0, 0, 228), lid=True, group="Hardware",
              standin=True, src="renders/build.py · r_button()", callout=True,
              note="Stainless anti-vandal pushbutton through the lid (stand-in from button_env()'s sizes)."),
            P("ports_in", "Gland and vent nuts", "r_ports_in();", "nylon", ex=(30, 0, 30), group="Hardware",
              standin=True, src="hardcase/hardcase.scad · ports()", note="Lock nuts inside the end wall."),
            P("sma_in", "SMA bulkhead", "r_sma_in();", "brass", ex=(0, -22, 30), group="Hardware",
              src="hardcase/hardcase.scad · ports()", note="In the latch-side wall near the top."),
            P("antenna", "Antenna", "r_antenna();", "rubber", ex=(0, 45, 30), group="Outside", standin=True,
              src="renders/build.py · r_antenna()", callout=True,
              note="The same swivel stub as the printed case, on this case's jack."),
            P("ports", "Cable gland and vent", "ports_outside();", "nylon", ex=(-40, 0, 30), group="Outside",
              standin=True, src="hardcase/hardcase.scad · ports_outside()", callout=True,
              note="M12 gland with its lead, and the M12 breather vent, in the downward end wall."),
            P("bolts", "Bracket bolts, M5 × 20", "r_bolts();", "steel", ex=(0, 0, 46), group="Hardware",
              src="hardcase/hardcase.scad · bolt_hw()", callout=True,
              note="Down through the floor from inside, each hole sealed by a bonded washer. Heads drawn here; "
                   "the tray stands on rails over them."),
            P("bracket", "Mount bracket", "bracket();", "print", ex=(0, 0, 0), printed=True, group="Mount",
              src="hardcase/hardcase.scad · bracket()", callout=True,
              note="Bolts through the case's floor and carries the shared socket. Only its bosses touch the case, "
                   "so the floor's texture can't rock it."),
            P("bolt_nuts", "Bracket nuts, M5 nyloc", "r_bolt_nuts();", "steel", ex=(0, 0, -6), group="Hardware",
              src="hardcase/hardcase.scad · bolt_hw()", note="In hex pockets, so only a screwdriver is needed."),
            *attachments("hardcase/hardcase.scad",
                         "Sized from Pelican's outside size: 40 mm clear under the case for the gland and its lead."),
        ],
    ),
}

# each printed part's own print file, committed by its box's build.sh: the same solid,
# turned to print, so the same volume if this export and that file are both current
COMMITTED_STL = {
    ("outdoor", "base"): "enclosure/stl/base.stl", ("outdoor", "lid"): "enclosure/stl/lid.stl",
    ("outdoor", "plunger"): "enclosure/stl/plunger.stl", ("outdoor", "boot"): "enclosure/stl/boot.stl",
    ("outdoor", "bumper0"): "enclosure/stl/bumper.stl", ("outdoor", "stand"): "enclosure/stl/stand.stl",
    ("outdoor", "pole"): "mounts/stl/pole.stl", ("outdoor", "wall"): "mounts/stl/wall.stl",
    ("indoor", "ibase"): "indoor/stl/ibase.stl", ("indoor", "ilid"): "indoor/stl/ilid.stl",
    ("indoor", "stand"): "indoor/stl/istand.stl",
    ("hardcase", "tray"): "hardcase/stl/tray.stl", ("hardcase", "retainer"): "hardcase/stl/retainer.stl",
    ("hardcase", "bracket"): "hardcase/stl/bracket.stl", ("hardcase", "stand"): "hardcase/stl/stand.stl",
}

# what the READMEs quote (mm^3): reported, so a stale figure shows up
README_VOLUMES = [
    ("mounts/README.md: pole clamp", [("outdoor", "pole")], 58327),
    ("mounts/README.md: wall plate", [("outdoor", "wall")], 35387),
    ("indoor/README.md: indoor sill stand", [("indoor", "stand")], 70599),
    ("indoor/README.md: indoor base + lid", [("indoor", "ibase"), ("indoor", "ilid")], 123718),
    ("indoor/README.md: outdoor base + lid", [("outdoor", "base"), ("outdoor", "lid")], 165685),
    ("indoor/README.md: outdoor base", [("outdoor", "base")], 119423),
]


# ---- OpenSCAD ------------------------------------------------------------------------------------
def source_digest():
    h = hashlib.sha1()
    for d in ("enclosure", "indoor", "hardcase", "mounts"):
        for f in sorted((HW / d).glob("*.scad")):
            h.update(f.name.encode()); h.update(f.read_bytes())
        for f in sorted((HW / d / ".check").glob("*.stl")) if (HW / d / ".check").exists() else []:
            if f.name in ("carrier.stl", "carrier_nobt1.stl", "indicator.stl"):
                st = f.stat(); h.update(f"{f}{st.st_size}{st.st_mtime_ns}".encode())
    return h.hexdigest()


def wrapper(box, body):
    b = BOXES[box]
    return f'include <../../{b["file"]}>\npart = "none";\n{b["helpers"]}\n{body}\n'


# an unknown module or a file that won't open renders empty, not an error: treat them as one
BAD = re.compile(r"Can't open|Ignoring unknown|^WARNING: .*undefined|^ERROR:")


def openscad(name, text, out_ext, digest, force):
    scad = CACHE / f"{name}.scad"
    out = CACHE / f"{name}.{out_ext}"
    key = CACHE / f"{name}.key"
    k = hashlib.sha1((digest + text).encode()).hexdigest()
    if not force and out.exists() and key.exists() and key.read_text() == k:
        return out, False
    scad.write_text(text, encoding="utf-8")
    args = [str(OSC), "--backend=manifold", "-D", 'part="none"', "-o", str(out), str(scad)]
    if out_ext == "stl":
        args[1:1] = ["--export-format", "binstl"]
    r = subprocess.run(args, capture_output=True, text=True, cwd=CACHE)
    log = r.stdout + r.stderr
    bad = [l for l in log.splitlines() if BAD.search(l)]
    if r.returncode != 0 or bad or not out.exists() or "top level object is empty" in log:
        raise RuntimeError(f"{name}: OpenSCAD failed\n" + "\n".join(bad or log.splitlines()[-8:]))
    key.write_text(k)
    return out, True


def read_echo(path):
    for line in path.read_text().splitlines():
        if line.startswith("ECHO: RJ = "):
            return dict(json.loads(line[len("ECHO: RJ = "):]))
    raise RuntimeError(f"no RJ echo in {path}")


# ---- meshes --------------------------------------------------------------------------------------
def read_stl(path):
    b = path.read_bytes()
    n = struct.unpack_from("<I", b, 80)[0] if len(b) >= 84 else -1
    if 84 + 50 * n == len(b):
        rec = np.frombuffer(b, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
        return rec["v"].astype(np.float32)
    if b.lstrip().startswith(b"solid"):      # ASCII, as the boxes' build.sh writes them
        v = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", b)
        return np.array(v, dtype=np.float32).reshape(-1, 3, 3)
    raise RuntimeError(f"{path}: not an STL")


def weld(tris):
    verts, inv = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    idx = inv.reshape(-1, 3).astype(np.uint32)
    ok = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])
    return verts, idx[ok]


def volume(tris):
    t = tris.astype(np.float64)
    return float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6.0)


class Pack:
    """Unique meshes, each stored once: a part that is another's mesh moved is stored as an offset."""

    def __init__(self):
        self.meshes, self.blob = [], bytearray()

    def add(self, verts, idx):
        lo = verts.min(0)
        rel = verts - lo
        for m in self.meshes:
            if m["nv"] == len(verts) and m["nt"] == len(idx) and np.array_equal(m["_idx"], idx) \
                    and np.allclose(m["_rel"], rel, atol=2e-3):
                return m["id"], (lo - m["_lo"]).tolist()
        hi = verts.max(0)
        ext = np.where(hi - lo > 0, hi - lo, 1.0)
        scl = ext / 65535.0
        q = np.round(rel / scl).astype("<u2")
        mid = f"m{len(self.meshes)}"
        while len(self.blob) % 4:
            self.blob.append(0)
        off = len(self.blob)
        self.blob += q.tobytes()
        while len(self.blob) % 4:
            self.blob.append(0)
        wide = len(verts) > 65535
        self.blob += idx.astype("<u4" if wide else "<u2").tobytes()
        self.meshes.append(dict(id=mid, o=off, nv=len(verts), nt=len(idx), w=wide,
                                org=[round(float(x), 5) for x in lo], scl=[float(x) for x in scl],
                                lo=[round(float(x), 3) for x in lo], hi=[round(float(x), 3) for x in hi],
                                _idx=idx, _rel=rel, _lo=lo))
        return mid, [0.0, 0.0, 0.0]


def git_state():
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HW).stdout.strip()
        # only what shapes a part: a README edit in these folders doesn't make the page uncommitted
        dirty = subprocess.run(["git", "status", "--porcelain", "--", *(f"{d}/*.scad" for d in (
                                "enclosure", "indoor", "hardcase", "mounts")), "carrier/*.kicad_pcb",
                                "indicator/*.kicad_pcb"], capture_output=True, text=True, cwd=HW).stdout.strip()
        return sha + ("+uncommitted" if dirty else "")
    except OSError:
        return "unknown"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="render every part again")
    ap.add_argument("--open", action="store_true", help="open the page when it's written")
    ap.add_argument("-j", type=int, default=4, help="OpenSCAD processes at once (default 4)")
    a = ap.parse_args()
    if not OSC.exists():
        sys.exit(f"OpenSCAD not found at {OSC} (set OPENSCAD)")
    CACHE.mkdir(exist_ok=True)
    for d in ("enclosure", "indoor", "hardcase"):
        for f in ("carrier.stl", "carrier_nobt1.stl", "indicator.stl"):
            if not (HW / d / ".check" / f).exists():
                sys.exit(f"missing {d}/.check/{f}: run {d}/build.sh check first (it exports the boards from KiCad)")
    digest = source_digest()

    jobs = []   # (name, text, ext)
    for box, b in BOXES.items():
        jobs.append((f"{box}__echo", wrapper(box, b["echo"]), "echo"))
        jobs.append((f"{box}__origin", wrapper(box, "r_origin();"), "stl"))
        for p in b["parts"]:
            jobs.append((f"{box}__{p['id']}", wrapper(box, p["expr"]), "stl"))
    jobs.append(("mount__echo", "include <../../mounts/mount.scad>\n" + MOUNT_ECHO, "echo"))

    done, rendered = {}, 0
    with cf.ThreadPoolExecutor(a.j) as ex:
        futs = {ex.submit(openscad, n, t, e, digest, a.force): n for n, t, e in jobs}
        for f in cf.as_completed(futs):
            out, fresh = f.result()
            done[futs[f]] = out
            rendered += fresh
            if fresh:
                print(f"  rendered {futs[f]}", flush=True)
    print(f"{rendered} rendered, {len(jobs) - rendered} from cache")

    pack = Pack()
    scene = dict(generated=datetime.date.today().isoformat(), source=git_state(),
                 openscad=OSC.parent.name.replace("OpenSCAD-", ""), mount=read_echo(done["mount__echo"]),
                 boxes={}, meshes=None)
    vols = {}
    for box, b in BOXES.items():
        dims = read_echo(done[f"{box}__echo"])
        dims["ind_top"] = dims["ind_back"] + dims["ind_t"]
        org = read_stl(done[f"{box}__origin"]).reshape(-1, 3).min(0)
        parts = []
        for p in b["parts"]:
            tris = read_stl(done[f"{box}__{p['id']}"])
            verts, idx = weld(tris)
            mid, off = pack.add(verts, idx)
            q = {k: v for k, v in p.items() if k not in ("expr",)}
            q.update(mesh=mid, off=[round(x, 4) for x in off], tris=int(len(idx)))
            if p.get("printed"):
                vols[(box, p["id"])] = volume(tris)
                q["vol"] = round(vols[(box, p["id"])])
            if "pcb" in p:
                q["pcb"] = [dims[p["pcb"][0]], dims[p["pcb"][1]]]
            parts.append(q)
        scene["boxes"][box] = dict(label=b["label"], short=b["short"], blurb=b["blurb"], file=b["file"],
                                   lid=b["lid"], checks=b["checks"], origin=[round(float(x), 4) for x in org],
                                   dims=dims, parts=parts)

    print("\nprinted volumes against each part's committed print file:")
    worst = 0.0
    for key, rel in COMMITTED_STL.items():
        want = volume(read_stl(HW / rel))
        err = abs(vols[key] - want) / want
        worst = max(worst, err)
        print(f"  {'ok  ' if err < 0.001 else 'DIFF'} {key[0]} {key[1]}: {vols[key]:,.0f} mm3 ({rel}: {want:,.0f}, {err * 100:.2f} %)")
    print("printed volumes against the figures the READMEs quote:")
    for what, keys, want in README_VOLUMES:
        got = sum(vols[k] for k in keys)
        err = abs(got - want) / want
        print(f"  {'ok  ' if err < 0.005 else 'DIFF'} {what}: {got:,.0f} mm3 (README {want:,}, {err * 100:.2f} %)")

    blob = bytes(pack.blob)
    gz = gzip.compress(blob, 9, mtime=0)
    scene["meshes"] = [{k: v for k, v in m.items() if not k.startswith("_")} for m in pack.meshes]
    page = (SRC / "viewer.html").read_text(encoding="utf-8")
    page = page.replace("/*{{STYLE}}*/", (SRC / "viewer.css").read_text(encoding="utf-8"))
    page = page.replace("/*{{SCRIPT}}*/", (SRC / "viewer.js").read_text(encoding="utf-8"))
    page = page.replace("{{SCENE}}", json.dumps(scene, separators=(",", ":")))
    page = page.replace("{{MESHES}}", base64.b64encode(gz).decode())
    tmp = OUT.with_suffix(".html.tmp")
    tmp.write_text(page, encoding="utf-8", newline="\n")
    if tmp.stat().st_size < 100_000:
        sys.exit("refusing to write a page that small: something went wrong")
    tmp.replace(OUT)
    ntris = sum(m["nt"] for m in pack.meshes)
    print(f"\n{len(pack.meshes)} unique meshes from {sum(len(b['parts']) for b in BOXES.values())} parts, "
          f"{ntris:,} triangles, {len(blob) / 1e6:.1f} MB packed, {len(gz) / 1e6:.1f} MB gzipped")
    print(f"wrote {OUT.relative_to(HW.parent)} ({OUT.stat().st_size / 1e6:.1f} MB)")
    if worst >= 0.001:
        print("WARNING: a part's volume differs from its committed print file: rerun that box's build.sh stl, "
              "or this export is placing something wrong")
        return 1
    if a.open:
        webbrowser.open(OUT.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
