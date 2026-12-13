# rns-gateway mounts

The interchangeable mount: one dovetail socket on the back of every box, and printed attachments that carry the matching tongue. A host who moves a box somewhere its old mount can't go swaps the attachment, not the box. [mount_dims.scad](mount_dims.scad) holds the interface's numbers and [mount.scad](mount.scad) the socket, the tongue, the lock screw and the attachments.

## The interface

The socket is a 64.5 × 51.8 × 7 mm block on the box's back, with its closed end at the top: flush with the top of the printed boxes, and with the top edge of the hard case's bracket. The tongue is 60 mm long, 30 mm wide at its root and 42 mm at its top (45 degree flanks, so both halves print without support), and 6 mm high. The socket leaves 0.4 mm of clearance across each flank and over the tongue's top, and its mouth flares 1 mm a side so the tongue finds its way in.

The box is lowered onto the tongue until the socket's closed end sits on the tongue's top, so gravity seats it and the socket's open end faces down, where water drains out. An optional M3 × 12 pan-head screw goes down through the socket's top into an M3 nut in a slot in the tongue, for sites where the box mustn't lift off: anywhere outdoors, or anywhere it could be knocked upward. The screw head sits in a counterbore at the top of the box's back, reachable from above.

| Box | Where the socket is |
|---|---|
| Printed outdoor case ([../enclosure/](../enclosure/README.md)) | On the back, in place of the old pole ribs |
| Indoor box ([../indoor/](../indoor/README.md)) | On the back, placed the same way (both use `on_back()` from case.scad) |
| Pelican hard case ([../hardcase/](../hardcase/README.md)) | On the bracket that bolts through the case's floor |

## Attachments

| Attachment | For | Prints from | Plastic |
|---|---|---|---|
| **Pole clamp** (`pole_clamp()`) | A pole, post, railing or downpipe. Two stainless hose clamps up to 12.7 mm wide go through its slots and round the pole. A 90 degree V-groove down its back centres a round pole and seats a square post on its corners. | `mount.scad`, `part="pole"` | 58,327 mm³ |
| **Wall plate** (`wall_plate()`) | A wall, fence board, window frame or the side of a shelf. Four countersunk 4 mm wood screws, outside the socket's footprint, so they're reachable until the box goes on. | `mount.scad`, `part="wall"` | 35,387 mm³ |
| **Sill stand** (`sill_stand()`) | A windowsill, shelf or desk. Holds the box upright, back to the glass, with room under it for whatever leaves its bottom face. | each box's own file, `part="stand"` (`"istand"` for the indoor box) | 70,599 mm³ (indoor box) |

The pole clamp and wall plate are the same part for every box. The sill stand isn't: its foot has to sit below the box's bottom, and each box's bottom is a different distance below its socket, with a different amount sticking out of it (a USB lead on the indoor box; the gland, its lead and the vent on the other two). So each box's file prints a stand sized for it.

## Checks

Each box's `build.sh` checks every attachment against it: the attachment's tongue against the socket, the plate against the box's back and its corner bumpers, the wall plate's screws, the lock screw and its nut, and the sill stand against the box and everything that comes out of it. The hard case also checks its bracket's bolt tips against each attachment, and that the bracket's nuts can still go up into their pockets past the socket. The boxes' READMEs list the results, and the deliberate mistakes each new check was shown to catch.

`./build.sh` here only renders the pole clamp and wall plate into `stl/`.

## Not verified

- **Nothing printed.** Each socket prints with its open face on the bed, which leaves a 43.6 mm bridge over the cavity. The 0.4 mm over the tongue's top allows for some sag. Whether a 0.4 mm clearance per flank slides freely, or rattles, depends on the printer. That needs a test print of one socket and one tongue before anything else.
- **Strength.** The socket's end wall carries the box's whole weight on a gravity seat, and the tongue's root carries it on the attachment. Neither has been load-tested. The Pelican case with its contents is the heaviest box.
- **Hose clamp sizes** and the wood screws are common sizes, not chosen parts.
