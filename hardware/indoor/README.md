# rns-gateway indoor box

The indoor window box: the same carrier, Heltec, indicator board and 18650 as the printed outdoor case ([../enclosure/](../enclosure/README.md)), in a lighter shell for a host's windowsill, shelf or counter ([../../SITING.md](../../SITING.md)). It stands upright on a printed sill stand, back to the glass, and runs from the host's USB charger. The design is [indoor.scad](indoor.scad), and [fit.scad](fit.scad) checks that nothing collides.

![Standing on its sill stand](img/indoor_standing.png)

## What's the same, and what's not

Everything inside comes from the outdoor case, through two modules shared by both: `base_inside()` (the carrier's standoffs and keyed pegs, its support pads, the Heltec's tray) and the lid's `lid_inside()`, `lid_face_cuts()` and `lid_front()` (clamp posts, the cell rib, the Heltec posts, the indicator board's standoffs, hooks and light shrouds, the windows, the button bore, the label). Splitting them out of [../enclosure/case.scad](../enclosure/case.scad) changed nothing there: its base and lid rendered to the same volumes as before the split, 126,054.4 and 46,261.6 mm³. The mount socket has since replaced the base's pole ribs, which took the base to 119,423 mm³.

What the weather needed is gone:

| Outdoor case | Indoor box |
|---|---|
| 5 mm walls, 8 mm corner radius | 2.5 mm walls, 5 mm radius |
| Gasket groove and tongue, hinge, two latches, four TPU corner bumpers | A plain lid on four M3 screws |
| M12 gland for the solar panel's lead, a vent | A slot in the bottom wall for a USB-C lead, and a cable-tie anchor inside |
| TPU boot over the button | Optional: the plunger alone works as a button indoors |

Both carry the same mount socket on the back ([../mounts/](../mounts/README.md)), so this box also takes the pole clamp or the wall plate. Its own sill stand prints from here (`part="istand"`), with 20 mm under the box for the USB lead.

Outside it's 115 × 93.6 × 42.3 mm with the lid on, plus 7 mm for the socket on the back. The outdoor case is 120 × 98.6 × 42.3 mm. Base and lid together are 123,718 mm³ of plastic against the outdoor case's 165,685 mm³, 25 % less, and there's no hinge or latch to print in ASA. The sill stand is another 70,599 mm³.

## How it goes together

1. **Nuts:** four M3 nuts slide into their slots before anything else. Two go in the bosses in the corners by the Heltec, from the inside. Two go in the brackets high on the wall by the cell, from the side.
2. **Carrier board, Heltec, cell** go in as in the outdoor case: the carrier onto its two keyed pegs, the Heltec into its tray, the cell into its holder. The long-life build's cradle ([../SOLDERING.md](../SOLDERING.md)) fits here too.
3. **USB lead:** the USB-C plug goes into the Heltec through the notch in its tray's end wall. The lead runs out through the slot in the bottom wall. A cable tie goes through the tunnel under the anchor and round the lead, so a tug outside pulls on the anchor, not the Heltec's socket.
4. **Antenna:** the same SMA bulkhead, u.FL pigtail and swivel stub antenna as outdoors, in the side wall near the top. Turn the antenna to point straight up.
5. **Lid:** with the indicator board and plunger fitted as in the outdoor case (steps 5 and 6 there, without the boot if you like), the lid goes on and takes two M3 × 12 screws in the corners by the Heltec and two M3 × 8 by the cell. All four heads sit on the face.
6. **Stand:** lower the box onto the stand's tongue until it stops. Gravity holds it. An M3 × 12 screw down through the top of the socket, into a nut in the tongue, locks it where it shouldn't lift off.

## Power, and where not to put it

The host's USB charger runs the Heltec, and the Heltec's own charger keeps the cell topped up. The cell stays in the box on purpose: pulling the plug doesn't crash the box or the microSD card, and the firmware still shuts down cleanly when the power switch, SW2, is slid off with the lid open.

**The Heltec's charger has no temperature check** ([../README.md](../README.md), the service caveat under the carrier's table). The carrier's solar charger has one, but it isn't in use without a panel. Charging a lithium cell when it's hot wears it and, past its limits, isn't safe. A box in a window that takes afternoon sun can get much hotter than the room. Until someone measures the inside of a box in a sunny window, put it where the sun doesn't reach it, or use a north-facing window.

## Checks

`./build.sh` (Git Bash) rebuilds the STLs and runs the 27 interference checks: `./build.sh stl` for the parts only, `./build.sh check` for the checks only, which need KiCad to export the boards' meshes into `.check/`. Every check passes: 19 come out empty and 8 touch at faces with zero overlap. Since 2026-12-09, `build.sh` also fails a check whose render warns about an unknown module or variable, or a file that won't open: those render empty and used to count as a pass.

The checks cover the same boards, cell, button, antenna and microSD access as the outdoor case, plus what's new here: the USB plug and lead against the base and the boards, the four lid screws and their nuts against the base, the lid and everything inside, the long-life cradle in place of the holder, and the sill stand against the box, the lock screw, the lead and the antenna.

Each new check was run once against a deliberate mistake, to show it can fail. Each mistake was caught:

| Mistake | Check | Overlap found |
|---|---|---|
| Brackets 11 mm lower | carrier_base | 6.47 mm³ (the cell holder) |
| No notch in the tray wall for the plug | usb_base | 6.84 mm³ |
| Bracket nut slots 5.0 mm wide instead of 5.9 | screws_base | 7.95 mm³ |
| Boss nuts turned corners-first into their slots | screws_base | 0.84 mm³ |
| Stand 0.5 mm off-centre in the socket | stand_box | 31.70 mm³ |
| Only 2 mm under the box for the lead, not 20 | stand_cable | 48.08 mm³ |

The brackets have room to spare: the cell holder under them reaches only 19.9 mm up within 5 mm of the wall, so they could sit 5 mm lower than they do and still clear it.

## Not verified

- **Nothing has been printed.** The base prints floor-down, which leaves the socket's roof as a 43.6 mm bridge. It has 0.4 mm of clearance over the tongue to take some sag, and how much a real printer sags there is unknown.
- **The USB-C lead's plug** is modelled as a 22 × 12 × 7 mm overmould on the Heltec's socket, centred 1.6 mm above its board (VERIFY both with the real lead and board). A plug bigger than that won't pass the slot or the tray notch.
- **The window itself.** Low-E coated glass blocks a lot of radio ([../../SITING.md](../../SITING.md)). A window site needs a range test before a host is promised anything.
