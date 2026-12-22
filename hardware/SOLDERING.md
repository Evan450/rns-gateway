# Soldering instead of plugging

The user asked on 2026-12-09 whether the current hardware could have its parts soldered together instead of plugged together. They also said the carrier shouldn't be soldered to the Heltec. This page goes through each join. Status: **assessment**, except the cell: the user asked for the long-life build on 2026-12-09, and it's designed below ([The long-life build](#the-long-life-build)).

## Short answer

Both boards come out of the fab house soldered, so none of their parts needs an iron: JLCPCB or PCBWay solder every part on the carrier and the indicator board. What gets put together by hand is the set of joins *between* things: two cables to the Heltec, one to the lid, the panel lead, the antenna and the cell.

Nothing in the current design needs soldering, and nothing has to change to keep it that way. That includes the microSD card. Rev A of the carrier would have needed the Heltec's pin headers soldered on to reach a card. Rev B frees three GNSS-port pins by moving the charger's signals to the carrier's I²C expander, and the card uses those.

Soldering would earn its place at one join only: the cell, by using a cell with tabs instead of the holder, for a box meant to stay up for years unopened. Every other join is better plugged, because it's made on site or because it has to come apart for service.

## Join by join

| Join | Today | Could it be soldered? | Verdict |
|---|---|---|---|
| Carrier to Heltec (battery and GNSS port) | Two keyed cables | Not without lifting the Heltec's sockets. The Heltec is also the part most likely to be swapped: a dead radio, or a newer board. | **Plug**, as the user said. |
| Carrier to indicator board (J4 to J1) | 4-wire PicoBlade cable | Not onto the current pads: the PicoBlade footprints are surface-mount, 1.25 mm pitch, too small and weak for a hand-soldered wire. A rev would need four through-hole pads. The indicator board rides on the lid, so a soldered cable bends at a solder joint every time the box opens, which is where wires break, and the lid can no longer come off. | **Plug.** |
| Panel lead to J1 (WAGO 2601) | Push-in terminal | Yes: J1 is through-hole, so a wire fits its holes. But the panel is wired on site, often from a ladder, through a gland, and has to come off when the box is taken down. | **Plug.** |
| Antenna: SMA bulkhead, u.FL pigtail to the Heltec | Screw and snap | Coax soldered straight to the Heltec's RF pad changes the match, and it's skilled work. The u.FL is the weak point (rated for few matings), but it's mated once at assembly. | **Plug.** A dab of silicone over the u.FL after fitting is the usual guard against vibration. |
| 18650 cell | Keystone 1042 holder, factory-soldered | Yes, with a cell that has welded tabs, soldered by the tabs, never the can. See below. | **Best candidate**, for a long-life build only. |
| Thermistor | 0603 on the board (C3 is open) | If C3 moves it to a lead on the cell, that lead can be soldered at the board end, because the cell and lead are replaced together. | Decide with C3. |
| External button (indicator J2, JST-SH) | Optional pre-made lead | Anti-vandal buttons usually have solder lugs, so that end is soldered anyway. The board end has the same small-pad problem as J4. | **Plug** at the board. |
| Heltec pin headers | Not fitted | Possible, but rev B needs none of those pins. | **Leave off.** |
| microSD socket (carrier J5) | Factory-soldered | Already soldered. The user's last resort, a soldered add-on board, isn't needed. | Done. |

## The cell, in more detail

The holder is the join most likely to cause trouble over years: spring contacts work loose with vibration, oxidise, and add resistance in the cold, exactly when the cell can least afford it. A tabbed cell soldered to the board removes all of that. It can also sit flat on the thermistor, which settles the open part of C3.

Against it:

- **It's a hand step.** No fab house puts a lithium cell through reflow, so someone solders it after assembly. That's what the no-solder setup rule exists to avoid.
- **Nobody can swap the cell on site.** Today a flat or failed cell is a 30-second job. Soldered, the board comes out.
- **Soldering near a charged cell needs care.** Use tabs long enough that the iron never heats the can, and fit the cell partly charged.
- **Pads alone are a weak mount.** A 47 g cell hanging on two surface pads gets shaken loose. The design below gives the cell a mechanical mount, so the joints only carry current.

The reverse-cell FET and the protector stay, because a tabbed cell can still be soldered backwards.

## The long-life build

**No board change and no case change.** The holder's own pads take the tabs: they're 7.5 × 6.5 mm, 39.69 mm either side of the holder's centre, about 7 mm beyond each end of a 65 mm cell. The carrier is ordered with BT1 marked do-not-fit, so the fab house leaves the holder off.

What holds the cell is a printed **cradle** ([enclosure/cradle.scad](enclosure/cradle.scad), `enclosure/stl/cradle.stl`). Two saddles hold the cell at exactly the height the holder would (cell top 21.5 mm above the board), so each case's cell rib clamps it as it clamps a cell in the holder: the lid rib in the printed case, the retainer rib in the hard case. Two printed pins push through the cradle into the holder's two 3.45 mm peg holes, so it can't creep along the board into a tab. The cradle stays inside the holder's outline and stops at ±31 mm, short of the tabs' paths. A "+" is cut into its top at the + end (the right-hand end, pad 1).

Pegs moulded onto the cradle's underside would need the whole plate supported to print, which is why the pins are separate: everything prints flat with no supports, and the file lays out a spare pin.

**Parts.** One 18650 with welded tabs of **pure nickel**, 5–6 mm wide, 0.15–0.2 mm thick, and at least 22 mm long at each end, running straight out along the axis. Each tab has to drop about 12 mm down the cell's end and then run about 7 mm out to its pad. Pure nickel takes solder with ordinary flux, and nickel-plated steel strip barely does, so ask which it is. An **unprotected** cell is the right one, because the carrier has its own protector (U2). A protected cell is a few millimetres longer and is also fine for the cradle, but it gains nothing.

**Steps** (bench work, before the box goes anywhere):

1. Print the cradle in the case's plastic (ASA or PETG). Press both pins into it.
2. Fit the cell at storage charge (about 3.6–3.8 V), not full.
3. Bend each tab into an L, down the end face and then out along the board, so it lies flat on its pad with the cell seated in the cradle. Bend with pliers away from the cell, never levering against the weld.
4. Push the cradle's pins into the holder's peg holes and seat the cell, + end at the "+" mark.
5. Tin each pad, flux the tab, and solder it with a hot iron (60 W class), 2–3 seconds per joint. The iron touches the tab and pad only, never the can.
6. Fit the board in the case as usual. If the Power light doesn't come on for the first 10 seconds, the cell is backwards: Q4 is blocking it, as designed. Unsolder and turn it round.

Replacing the cell becomes a bench job: two joints to unsolder, a minute's work, but not something to do up a pole.

**Checked** (in both cases' `build.sh check`, against the carrier exported without BT1):

- The cradle and pins against every other part on the carrier.
- The cradle against the case parts.
- The cradle against the cell: touching, no overlap.
- Each tab's path from the cell's end to its pad: clear of everything.

Negative tests show each check can fail. With the holder left in, the cradle collides with it by 1,934 mm³ and the tab paths by 453 mm³. Lifting the cradle 1 mm bites 219 mm³ into the cell. Moving it 1 mm puts the pins 7.6 mm³ into the board, so they really do sit in the holes. The board exported without BT1 is 6,141 mm³ lighter than with it, so the holder really is gone from that mesh.

**Still VERIFY:**

- The real tabs' length, width and metal, from the supplier.
- How tightly the printed pins fit the cradle and the board on a real printer.
- Whether the cell rib clamps firmly. The cradle is built to the case's assumed cell height (21.5 mm), so the cradle and the rib agree with each other by construction, whatever the real holder turns out to be.
- The thermistor (TH1) still sits beside the cell, not under it, as in the holder build.
