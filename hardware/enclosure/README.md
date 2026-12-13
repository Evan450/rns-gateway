# rns-gateway enclosure

The quick outdoor case for the carrier board, the Heltec, the indicator board and one 18650: everything printed, for getting a booth up fast. The sturdier build, in a store-bought Pelican case, is [../hardcase/](../hardcase/README.md). It opens like a door, on a hinge, and snaps shut on two latches. It's built to survive drops. The design is [case.scad](case.scad), and [fit.scad](fit.scad) checks that nothing inside collides with it.

![Exploded view](img/exploded.png)

## Size

Outside: 120 × 98.6 × 42.3 mm with the lid on, plus the 7 mm mount socket on the back and the hinge knuckles on one side. Inside: 110 × 88.6 × 35.8 mm, 16 mm longer since carrier rev B added the card socket. The walls are 5 mm, the floor 3 mm and the lid 3.5 mm. The outer corners have an 8 mm radius.

The box is 6.1 mm deeper than it was before the lights board grew to 70 mm for the names under its lights. A board that wide can't sit beside the cell, so it sits over it, and its locating pegs need 0.4 mm of air above the cell's top.

## How it goes together

Nothing needs a tool except the hinge, which is two screws done once. Nothing goes in the wrong way.

1. **Carrier board** drops onto two pegs, 3.0 mm and 2.3 mm across, matching its 3.2 mm and 2.5 mm holes. Turned round, it won't sit down. The panel lead comes in through the M12 gland and pushes into the WAGO terminal.
2. **Heltec** drops into its tray. The tray follows the board's outline and leaves the USB end open for a service lead. The two keyed PicoBlade cables go from the carrier's top edge to the Heltec.
3. **Cell** goes into the holder, matching the + marked on the board. A cell put in backwards is blocked, not damaged.
4. **Gasket:** a 2 mm TPU or silicone cord pressed into the groove in the wall's top.
5. **Booth button:** with the lid upside down, the plunger drops collar-first into the bore from the inside, and the TPU boot snaps over the bore on the outside.
6. **Indicator board** pushes onto the lid's underside, parts first. Two pegs (2.0 and 2.5 mm, in its 2.2 and 2.7 mm holes) let it go on one way only, and four hooks click over its back. It holds the plunger in. Its 4-way PicoBlade cable goes to J4 on the carrier's top edge. Like J2 and J3, J4 opens onto the cable gap. Order the cable 1:1 (straight through), not reversed.
7. **Hinge**, once: line the lid's two knuckles up between the base's, push a stainless M3 × 35 screw through each set of three and put a nyloc nut on it. Tighten only until the lid swings freely.
8. **Lid** swings shut and two latches click. Two posts on the lid clamp the carrier down round its pegs, two more hold the Heltec, and a rib stops the cell leaving its holder in a fall.
9. **Antenna:** an SMA bulkhead jack goes through the D-shaped hole in the side wall near the top, on the latch side. The flat stops it turning when the antenna is screwed on. Inside, a u.FL-to-SMA pigtail goes to the Heltec, which sits right behind that wall. Outside, a swivel stub antenna screws on and is bent to point straight up.
10. **Bumpers:** four TPU corner boots press onto the base's corners.

The box hangs upright on the shared mount ([../mounts/](../mounts/README.md)): a dovetail socket on its back takes the pole clamp (two hose clamps round a pole or railing), the wall plate, or a sill stand printed for this box (`part="stand"`), and an M3 lock screw keeps it from lifting off outdoors. Until 2026-12-09 the base had two ribs with hose-clamp slots instead, so it could only go on a pole. The solar panel goes above it, angled, so it shades the box from rain. The downward wall carries the gland and the vent, so water runs off both. The lid faces whoever walks up.

The antenna stands on the side, as in the sketch. An upright antenna radiates sideways, all round, so the panel above it costs little. Keep its tip a few centimetres from the panel's metal frame. The jack is on the side wall rather than the top one because the Heltec's antenna socket is right behind that wall, so the pigtail stays short.

From the front, the hinge is on the right and the latches and antenna are on the left. That's the sketch mirrored. The sketch has the latches and antenna together on one side too. The Heltec is on that side of the box, and the antenna has to be near it.

![Front: the label at the top, then the four lights with their names under them and the button to the right, in a bezel](img/lid_top.png)

![The lid swung open on its hinge](img/swing.png)

## Lights and button

The lid is the face people see, so the [indicator board](../indicator/) sits behind it. It's laid out as in the user's sketch: "FREE MESH BOOTH" at the top, and below it a bezel round the four lights, Power, Activity, Battery and Fault, with each name under its light and the button to their right. The LEDs shine through windows where the lid is thinned to 0.6 mm, and a shallow ring round each window shows where the light is while it's off. Each window has its own shroud tube down to the board, so one light can't bleed into its neighbour. The names are cut 0.6 mm into the face. The main label is raised letters in a recess, flush with the face. The board's 6 × 6 mm tactile switch is under the button. The plunger carries the press from the TPU boot to the switch.

The windows only glow if the lid is printed in white or natural ASA. A 0.6 mm skin of dark plastic stops the light.

## Why it holds up

| Concern | What the design does | Checked by |
|---|---|---|
| Rain (IP65 target) | A tongue on the lid squeezes a 2 mm cord 25 % into a 2.6 mm groove. The lid lands on a hard stop, so the squeeze is set by the geometry, not by how hard anyone pushes. | `assert` in case.scad |
| Latches wearing out | Cantilever arms 14 mm long and 2.2 mm thick bend 0.8 mm to pass the catch. That's 1.3 % peak strain, under half of what ASA yields at, so they survive being opened many times. | `assert` in case.scad (fails above 2 %) |
| Indicator board hooks | The arms grow from 1.5 mm pockets inside the lid, which makes them 8 mm long. At 1.2 mm thick, reaching 0.5 mm over the board, that's 1.4 % strain. | `assert` in case.scad (fails above 2 %) |
| Water at the button and lights | The button bore is under a TPU boot. The windows aren't holes: 0.6 mm of lid is left over each light. | — |
| Lid hinge | Two groups of three knuckles, each on a stainless M3 screw. The axis is level with the lid's hard stop and 0.8 mm outside the wall, so the hinge-side tongue lifts almost straight out of the gasket groove. | lid swung 15°, 45°, 90° and 135°, checked against the base and everything inside |
| Drops | 5 mm walls, large corner radii, TPU corner bumpers. The boards are clamped by lid posts rather than held by snaps a fall could spring open. (The pole ribs that doubled as a crumple zone are gone; the mount socket replaced them.) | not tested: needs a printed case and a drop |
| Condensation | M12 breathable vent plug on the downward wall. | — |
| Sun | Print in ASA, light colour. | — |

## Building and checking

```
bash build.sh          # STLs into stl/, then the checks
bash build.sh check    # checks only
```

The checks export both populated boards from KiCad (`kicad-cli pcb export stl`, the real 3D models). They intersect them, the cell, the Heltec, the panel terminal, the plunger and the SMA jack with the base, the lid and each other. The lid is also swung open on its hinge, and the antenna outside is checked against the box, the latch arms and the corner bumper. A check passes when the overlap has no volume. Faces that only touch, like the board resting on its standoffs, come out as a flat sheet and pass as contact. `stl_volume.py` measures the overlap. To prove a check can fail, raising the cell 5 mm into the lid gives a 1,639 mm³ overlap. Shrinking the indicator board's gap from 4.9 to 3.0 mm gives 6.4 mm³ against the lid. Lowering the plunger 0.5 mm gives 7.8 mm³ against the switch, which proves the plunger really lands on the actuator.

The hinge and antenna checks have negative tests too, each run on a copy of case.scad:

- The pivot moved inside the wall makes the lid swing into the base: 583 mm³ at 15°.
- The knuckles moved 0.6 mm closer to the wall give 35.7 mm³ against the lid.
- The antenna jack moved into the corner bumper's reach gives 88.0 mm³.
- The upper latch moved over the antenna gives 143.9 mm³.

The bumper-to-knuckle check failed only when a knuckle was moved onto the corner *and* the bumper made 10 mm taller: 22.9 mm³. The bumpers stop 1.3 mm below the knuckles' braces, so they clear in height as well as in plan.

A mesh that fails to load renders as nothing, and nothing passes every check. So the indicator mesh's position was measured after transforming it: x 60–80, y 8.3–78.3, as `on_ind()` says. Its top, the switch actuator, is at z 35.9, 0.1 mm above the lid underside.

Results on 2026-12-09, with carrier rev B: all 37 checks pass. Six of them are for the shared mount ([../mounts/](../mounts/README.md)): the pole clamp, the wall plate and its screws, and this box's sill stand against the base and the four corner bumpers, the stand against the gland, its lead, the vent and the antenna, the lock screw and its nut against the base and the pole clamp, and the bumpers against the socket. Four of them are for the long-life build's cell cradle ([cradle.scad](cradle.scad), see [../SOLDERING.md](../SOLDERING.md#the-long-life-build)), against a carrier exported without its holder. The carrier, cell, Heltec and panel terminal are checked against the base and the lid, and the lid against the base. The indicator board is checked against the lid, the base and everything else inside. The plunger is checked against the lid and the switch, and the SMA jack against the base and the boards. The lid is checked open at four angles, against the base and the contents. The knuckles are checked against the bumpers, and the antenna against the bumper and the box. With the lid open, a finger-sized space in front of the microSD slot is checked clear of the base, the Heltec, the cell, the SMA jack and the panel terminal.

The mount checks were each run against a deliberate mistake, on a copy of case.scad, and each caught it:

| Mistake | Check | Overlap |
|---|---|---|
| Socket cavity 0.5 mm off-centre | pole_box, wall_box, stand_box | 31.70 mm³ each |
| Only 10 mm under the box on the stand, not 40 | stand_ports | 1,125.84 mm³ |
| Socket 9 mm towards the hinge side | bumpers_socket | 30.28 mm³ |

The first try at the off-centre test moved the socket and the attachment together and proved nothing, so the mistake now moves only the socket's cavity. The bumpers clear the socket block by about 7.5 mm across (they reach y 10.94, the block starts at 18.4).

Since 2026-12-09, `build.sh` also fails a check whose render warns about an unknown module or variable, or a file that won't open: those render empty and used to count as a pass. The rule caught two broken checks on its first run, both new: one fit file didn't load the mount module, and the fourth corner bumper used the case's variables from a file that can't see them.

Print the base and lid in ASA, and the boot and bumpers in TPU 95A. The plunger can be either. The long-life build adds `stl/cradle.stl` (the cradle and its pins, one spare), in ASA, flat, no supports. The hard case uses the same cradle.

## Still to measure: every `VERIFY` in case.scad

The checks are only as good as the stand-in sizes they use. Each of these needs the real part in hand before anything is printed for real:

- **Cell top above the board: 21.5 mm assumed.** KiCad's holder model is 16.3 mm tall and has no cell in it. The cell is assumed 18.6 mm across.
- **WAGO 2601-1102 height (10 mm assumed)** and which side its wires go in. KiCad has no 3D model for it.
- **Heltec V4.3:** the PCB's top-face height, where the clamp posts land.
- **Tactile switch actuator height: 5.0 mm assumed** (6 × 6 × 5 mm part). The plunger (4.9 mm long) and the counterbore that keeps it in both depend on it. `case.scad` asserts that they still fit.
- **SMA bulkhead jack:** nut 9.5 mm across the corners and body 10 mm deep inside the wall, assumed. Also the D-flat (6.1 mm) for the jack actually bought.
- **Swivel stub antenna:** the bend's reach from the wall (14 mm assumed) and the whip's diameter (10 mm). The antenna checks use those.
- **Where the Heltec's battery and GNSS sockets are**, to confirm the cable route and the 9 mm bend gap.

FreeCAD isn't in this loop. The KiCad mesh dropped straight into OpenSCAD gave a real-geometry check with one tool fewer, so the fan project's FreeCAD step wasn't needed here.
