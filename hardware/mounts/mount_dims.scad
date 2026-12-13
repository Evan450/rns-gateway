// mount_dims.scad - the mount interface's numbers. `include` this wherever they're
// needed (OpenSCAD's `use` brings modules across files, not variables).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.

mt_len = 60;          // tongue length, along the slide
mt_wb = 30;           // tongue width at its root (on the attachment)
mt_wt = 42;           // ... at its top: 45 degree flanks, so it prints without support
mt_h = 6;             // tongue height: room for the lock screw's M3 nut (5.5 mm across flats)
mt_clr = 0.4;         // socket clearance per flank, measured across: 0.28 mm square to the 45 degree face
mt_clr_z = 0.4;       // socket clearance over the tongue's top
mt_bh = 7.0;          // socket block height behind the box's back
mt_end = 4.5;         // the socket's closed end wall
mt_bw = mt_wt + 2 * mt_clr + 2 * 4.5;   // block width: 4.5 mm of wall beside the cavity's widest part
mt_blen = mt_len + mt_end;              // block length
mt_screw_z = mt_h / 2;                  // lock screw axis height above the box's back face
mt_cbore = 2.5;                         // the screw head's counterbore in the end wall
mt_nut_x = mt_len - 4 - 2.6;            // the nut's slot: 4 mm in from the tongue's top end
st_t = 4.0;                             // attachment plate thickness
