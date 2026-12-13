# rns-gateway renders

One page, [hardware.html](hardware.html), that shows each of the three boxes on each of its mounts in 3D, assembled or exploded, and lets you turn it, cut it open and pick out any part. It is built by [build.py](build.py) from the .scad files in the folders next to this one, and it opens straight from disk: no server, no network, nothing to install. It is also published online, to view without downloading anything: [the 3D page](https://claude.ai/artifact/BJa275ZQe5f1WWy9faT3T2). That copy is republished by hand after a rebuild, so it can lag the one here.

## What it shows

Twelve configurations: the printed outdoor case, the indoor window box and the Pelican 1060 hard case, each on the pole clamp, the wall plate, its own sill stand, or on nothing. Every box carries the same dovetail socket (see [mounts/](../mounts/README.md)), so every attachment fits every box; the panel says which pairings the box's `build.sh check` actually fit-checks, and says so plainly where it doesn't (the indoor box is only checked on its stand).

For each one:

- **Explode** pulls the box apart along the directions each part leaves in when you take it apart: the box slides up out of its attachment first, then the lid comes off, the boards lift out of the base, the screws back out. Callouts name each part on the exploded view.
- **Lid** swings the outdoor case's lid open on its hinge and the Pelican lid open on its own. The indoor box's lid is screwed down, so the slider is off for it.
- **Section** cuts the whole assembly with a plane you slide across it, with the cut faces shaded so you can see wall thicknesses and what sits behind them.
- **Cell** switches between the two builds: the BT1 holder on the carrier, or the long-life build (the carrier without BT1, plus the cradle and its cell).
- **Lock screw** shows or hides the optional M3 screw and nut that lock the tongue in the socket. It starts on for the pole and wall, where a box could be lifted off, and off for the stand.
- **X-ray** makes the shells see-through, so the boards show without exploding anything.
- **Surroundings** draws what the box is fixed to: a pole with two hose clamps through the clamp's slots, a stretch of board siding, a window sill with glass.
- Click a part, in the view or in the parts list, to highlight it and see what it is, which module draws it and, for a printed part, its volume. From there, *Focus* turns the camera to it and *Isolate* hides everything else.

Keys: `E` explode, `X` x-ray, `F` fit to view, `1`–`5` front, side, back, top and three-quarter views, `Esc` clear the selection. The address bar keeps the configuration (`#indoor/stand/exploded/longlife`), so a link opens on the same view.

It needs a browser with WebGL2 and `DecompressionStream`: any current Chrome, Edge, Firefox or Safari. On a narrow screen the panels stack below the view.

## What is real and what isn't

Every part is OpenSCAD's render of the real module, placed where the .scad files place it. Nothing is modelled twice. The printed parts are the same solids the print files are exported from, and the build proves it (below). The boards are KiCad's own meshes of `carrier.kicad_pcb` and `indicator.kicad_pcb`.

Three kinds of thing are not that, and the page marks them:

- **Stand-ins** (marked *stand-in*) are parts we buy, drawn as simple shapes to the size the .scad files allow for: the Heltec board, the antenna, the cable gland and vent, the indoor box's USB-C lead, the M3 hinge screws, the wall screws, and the Pelican base, lid and pushbutton.
- **Surroundings** (marked *illustrative*) are only there to show what the box is fixed to. The pole is a 48.3 mm (1½ in) pipe and the siding, sill and window are a guess at a typical house.
- **Explode distances** are the one thing this folder invents. The directions follow the .scad files' own frame; how far each part travels is chosen in `build.py` so nothing overlaps on screen.

## Building it

```
py -3.13 build.py           render what changed, write hardware.html
py -3.13 build.py --force   render every part again
py -3.13 build.py --open    ... and open the page
py -3.13 build.py -j 8      run 8 OpenSCAD processes at once (default 4)
```

It needs numpy and OpenSCAD 2026.11 or later with the Manifold backend, looked for at `~/Applications/OpenSCAD-2026.11.12-x86-64/openscad.com`; set `OPENSCAD` to use another. A full render is 76 OpenSCAD runs and took 13 s here at `-j 4`. Each part is cached in `.cache/` (ignored by git) against a digest of every .scad file and the board meshes, so after a change only the affected parts render again.

The board meshes come from each box's `.check/` folder, which is not in git: run `./build.sh check` in `enclosure/`, `indoor/` and `hardcase/` once on a fresh checkout, and again after a board changes, so KiCad exports them. The build stops and says which one is missing.

`hardware.html` is committed, so the page can be opened without building it. Rebuild and commit it with any change to a .scad file that moves or reshapes a part.

## What the build checks

Two things, every run:

1. **Every printed part against its print file.** Fifteen printed parts (the outdoor base, lid, plunger, boot, bumper and stand, the pole clamp and wall plate, the indoor base, lid and stand, and the hard case's tray, retainer, bracket and stand) are compared by volume against the STLs committed under each box's `stl/`. If any differs by 0.1 % or more, the build fails. All fifteen match exactly as of 2026-12-12.
2. **Every current volume a README quotes.** The six figures in [mounts/](../mounts/README.md) and [indoor/](../indoor/README.md) that describe the parts as they are now are listed in `README_VOLUMES` in build.py. A mismatch is reported, not enforced, because a README can lag the model without the model being wrong. All six match as of 2026-12-12. The first build found one stale: indoor/README.md still gave the outdoor base and lid as 172,316 mm³, their volume before the mount socket replaced the pole ribs in 776e640a. They are now 165,685 mm³. When a README quotes a new volume, add it to the list.

The fit checks themselves (do parts overlap?) are not run here. They belong to each box's `build.sh check`, and the page only names them.

## Files

- [build.py](build.py): renders every part, checks the volumes, packs the meshes and writes the page.
- [src/viewer.html](src/viewer.html), [src/viewer.css](src/viewer.css), [src/viewer.js](src/viewer.js): the viewer, hand-written WebGL2 with no libraries. The build inlines all three, with the meshes, into `hardware.html`.
- [hardware.html](hardware.html): the built page, about 1.2 MB (69 parts, 44 distinct meshes, 150,322 triangles).

Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later, like the rest of rns-gateway.
