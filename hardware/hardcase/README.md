# rns-gateway hard case

The sturdy build: the same carrier, Heltec, indicator board and 18650 as the [printed case](../enclosure/README.md), inside a store-bought Pelican 1060 Micro case with the clear lid. The printed case is for getting a booth up fast. This one is for a booth meant to stay up. The design is [hardcase.scad](hardcase.scad), and [fit.scad](fit.scad) checks it.

![Exploded: bracket, case, tray with the boards, retainer](img/exploded.png)

## The front

Seen through the clear lid, it's laid out as in the user's sketch: FREE MESH BOOTH at the top, then the four lights with their names under them, and the stainless button to their right. The names are printed on the indicator board's silkscreen, white on green, about 10 mm under the lid. The antenna stands up from a jack in the side wall near the top.

![Front, through the lid: label, lights with names, button; the retainer below with the POWER hole](img/front.png)

The case's own hinge and latch are on its long sides, so they match the sketch's hinge-one-side, latch-the-other without any work. Which side the latch ends up on depends on which end you drill as the downward end. Drill so that **with the latch facing you, the gland end is on your right**. Then, from the front, the latch is on the left with the antenna, as in the printed case. The antenna goes on the latch side because the lid swings open toward the hinge side, and on the hinge side its edge would sweep past the antenna.

## Why a bought case

Printing is weakest at exactly the parts a case can't do without: the shell's layer bonds, the seal, the latch and the hinge. The Pelican 1060 replaces all four with a polycarbonate case rated IP67, with a real O-ring seal and a latch made for thousands of openings. The clear lid matters as much. The lights need no windows, because the whole lid is one, and the label is readable through it.

Sizes from Pelican's product page and spec sheet: inside 210 × 108 × 57 mm (8.25 × 4.25 × 2.25 in), the base 36.6 mm deep and the lid 17.5 mm; outside 251 × 142 × 67 mm. The Pelican 1120 (inside 185 × 121 × 85 mm) was the other candidate. It's roomier, but it has no clear lid, so the lights would need windows drilled and sealed.

## What you buy

| Part | For | Notes |
|---|---|---|
| Pelican 1060 Micro case, clear lid | the shell | Take the rubber liner out; the tray replaces it. |
| M12 nylon cable gland | panel lead | Through the downward end wall. |
| M12 breather vent plug | condensation | Same wall. The 1060 has no purge valve of its own. |
| SMA bulkhead jack with O-ring, u.FL pigtail (150 mm or longer), swivel stub antenna for 915 MHz | antenna | Through the latch-side wall near the top. The antenna is bent to point straight up. Keep its tip a few centimetres from the panel's frame. |
| 16 mm stainless anti-vandal momentary pushbutton, IP65 or better, with wire leads | booth button | In the lid. Stainless and flush, made for public use. |
| JST-SH 2-pin pre-crimped pigtail, two WAGO 221-412 lever splices | button wiring | The button's leads and the pigtail meet in the splices. The pigtail plugs into the indicator board's J2. No soldering. |
| 4 × M5 × 20 stainless button-head bolts, 4 bonded sealing washers, 4 M5 nyloc nuts and washers | bracket | The bonded washer seals each hole on the inside. |
| An attachment from [../mounts/](../mounts/README.md), and an M3 × 12 screw and nut to lock it | mount | The pole clamp (with 2 stainless hose clamps), the wall plate (with 4 wood screws), or this case's sill stand. |

## What you print (ASA)

- **Tray** (`stl/tray.stl`): drops into the base in place of the liner. It holds the carrier on keyed pegs, the Heltec in its outlined tray, and the indicator board on pegs and four hooks, raised so the lights sit 10 mm under the lid. The label is on a bar above them, between two columns that stand up to the lid in the top corners. Two fingers reach the end wall past the port nuts, so the tray can't slide down when the box hangs upright. It stands on rails with room under it for the bolt heads. Its four 2 mm holes are the drilling marks for the bracket.
- **Retainer** (`stl/retainer.stl`): a plate just under the lid. Posts reach down from it to clamp the carrier round its pegs, hold the Heltec at its ends, and keep the cell in its holder. Two columns on the tray carry it, with differently sized pins so it goes on one way. The lid sits 0.3 mm above it, so it touches only when something tries to move. A 10 mm hole marked POWER is right over the carrier's power switch (SW2), so a pen switches the booth off and on without lifting the plate out.
- **Bracket** (`stl/bracket.stl`): outside, on the back. Only four bosses touch the case, so feet or texture on its floor can't rock it. Hex pockets hold the nuts, so fitting it takes a screwdriver and nothing else. Its back carries the shared mount socket ([../mounts/](../mounts/README.md)), so the case takes the same pole clamp and wall plate as the printed boxes. Until 2026-12-09 the bracket had hose-clamp slots and a V-groove of its own, and only went on a pole.
- **Templates** (`stl/template_end.stl`, `stl/template_side.stl`, `stl/template_lid.stl`): marking guides, used once.

The label's letters and POWER are raised 0.6-0.8 mm on the same plastic, so in one colour they read only by their shadow. Pause the print at the letters' first layer and change to a dark filament. Every slicer can insert that pause, and it needs no other tool.

## Drilling, all with an ordinary drill and a step bit

1. **End wall:** pick the end that will face the ground: with the latch facing you, the right-hand end. Stand `template_end` on the floor against it. Mark through its two holes, then drill from outside, 12.5 mm for the gland and the vent. Each hole's size is printed beside it.
2. **Side wall:** lay `template_side` on the floor along the latch-side wall, text up, its GLAND END butted against the end wall. Mark through the hole in its upright and drill 6.5 mm for the SMA.
3. **Lid:** drop `template_lid` into the open lid, text up, the end marked GLAND END at the drilled end and the edge marked HINGE SIDE against the hinge. Mark through its hole and drill 16 mm. The button is off the centre line, so both markings have to match. If the text reads backwards, the template is upside down.
4. **Floor:** set the tray in the base, mark the floor through its four small holes, take the tray out and drill 5.5 mm.

Polycarbonate drills cleanly. Go slowly with the step bit, and deburr each hole so its O-ring or washer seals.

## How it goes together

1. Fit the gland, the vent and the SMA bulkhead, then screw the antenna on and bend it to point up. Bolt the bracket on: bolt heads inside with their bonded washers, nuts in the bracket's hex pockets.
2. Tray in. Carrier onto its pegs, then the panel lead through the gland into the WAGO terminal. Heltec into its tray, with the antenna pigtail from the SMA.
3. Indicator board onto its pegs; four hooks click over it. Its PicoBlade cable (200 mm, 1:1) goes to J4 on the carrier. The button's pigtail goes into J2.
4. Cell in, then the retainer onto its two pins.
5. Button into the lid. Its leads meet the pigtail in the two lever splices, with enough slack for the lid to open.
6. Close the latch. Lower the case onto its attachment's tongue until it stops, the drilled end down, and put the M3 lock screw in from above. On a pole, the solar panel goes above it.

## Checks

```
bash build.sh          # STLs into stl/, then the checks
bash build.sh check    # checks only
```

The same method as the printed case. Both populated boards are exported from KiCad with their real 3D models. They're intersected, together with the cell, the Heltec, the panel terminal, the port nuts and the button's space, against the tray, the retainer, each other and the case's inside. A further check confirms the retainer's hole leaves the power switch open from above. **All 25 pass (2026-12-09).** Six are for the shared mount ([../mounts/](../mounts/README.md)): the pole clamp and the wall plate (with its screws) against the bracket and the bolts, the lock screw against the bracket and the pole clamp, the bolts against the bracket, the nyloc nuts' way up into their pockets past the socket block, and the case's sill stand against the bracket, the bolts, the gland, its lead and the case's outside, modelled as a plain 251 × 142 × 67 mm box. The M5 × 20 bolts stand 5 mm proud of the bracket's back, beside the socket block and 2 mm short of where an attachment starts. Four are for the long-life build: the printed cradle from `../enclosure/cradle.scad` and the tabs' paths, against a carrier exported without its holder ([../SOLDERING.md](../SOLDERING.md#the-long-life-build)). The cradle sits in the same place as in the printed case: with the holder put back, both cases give the same 1,934 mm³ collision. The Heltec clamp posts land on its PCB edge, inside the envelope used for it, so that check cuts out their two landing spots instead of being dropped.

A mesh that fails to load renders as nothing and would pass everything, so both were measured in place. The carrier is at x 22–112, y 11.7–58.7. The indicator board is at x 168–188, y 29–99, with its switch top at z 49.0, 5 mm under the lid. Negative tests show the checks can fail:

| Change | Check | Overlap |
|---|---|---|
| Button moved 14 mm left, over the indicator board | button_all | 780 mm³ |
| Label bar widened 4 mm toward the button | button_all | 174 mm³ |
| SMA moved down the side wall onto a tray column | ports_all | 175 mm³ |
| Retainer's switch hole shrunk from 10 to 4 mm | sw2_access | 112 mm³ |
| Cell alone 2 mm higher, into the retainer's rib | (retainer ∩ cell) | 202 mm³ |
| Indicator board 7 mm higher, switch into the lid | ind_others | 50 mm³ |
| Socket cavity 0.5 mm off-centre | pole_bracket | 31.70 mm³ |
| M5 × 25 bolts instead of × 20 | pole_bracket / wall_bracket | 58.23 / 116.47 mm³ |
| Socket 1 mm towards the y = 0 bolts | nut_paths | 35.73 mm³ |
| Only 10 mm under the case on the stand, not 40 | stand_case | 105.80 mm³ |

The socket block's edge is flush with the flats of the y = 0 nuts' pockets, so moving it 1 mm blocks them: the nuts must go into their pockets before the bracket goes on, or slide in past that edge. This case's sill stand is 240 mm tall, which only fits a printer with a 250 mm or bigger bed, and it's sized from Pelican's published outside dimensions (VERIFY).

Since 2026-12-09, `build.sh` also fails a check whose render warns about an unknown module or variable, or a file that won't open: those render empty and used to count as a pass. The rule caught two broken checks on its first run, both new: one fit file didn't load the mount module, and the fourth corner bumper used the case's variables from a file that can't see them.

**Not checked: the bracket against the case's outside**, and the case's inside is modelled as a straight-walled box. Both need the real case. The sill stand is checked against the case's outside only as a plain 251 × 142 × 67 mm box built from Pelican's published size.

## Still to measure: every `VERIFY` in hardcase.scad

- **The case's inside.** The walls have draft, so the floor may be smaller than 210 × 108. The tray and retainer are drawn 1 mm inside all round to allow for that. Also the corner radius (12 mm assumed), whether the lid's inside matches the base's, and the floor's thickness and outside shape where the bracket bolts on.
- **The anti-vandal button:** 22 mm across its nut and 24 mm deep behind the panel assumed, plus 8 mm for its leads to bend. It now sits 16 mm from the hinge-side wall, so also check that its nut clears the lid's seal channel there.
- **Which way SW2 slides for "on".** Mark it beside the POWER hole once known.
- **Everything the printed case still lists:** the cell's height in its holder, the WAGO terminal, the Heltec's sockets.
