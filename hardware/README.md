# rns-gateway hardware

What the box is built from: the board choice, the small carrier board of our own that the off-grid build needs, the indicator board for the lid, and two outdoor enclosures: a quick printed one and a sturdier one built round a store-bought hard case. Paper only so far; nothing is bought.

**Order of preference** (the user's): a ready-made board if one fits, our own board only where nothing ready-made does. Either way the box gets an enclosure of our own, because it will live outdoors.

## What the main board has to do

| # | Requirement | Why |
|---|---|---|
| B1 | ESP32-S3 | WiFi + enough CPU for transport, the booth's web server and crypto at once. |
| B2 | SX1262 on 915 MHz, external antenna connector | Same radio as stock RNodes, so the LoRa air format matches. An external antenna is needed for range and for the enclosure. |
| B3 | PSRAM, 8 MB preferred, 2 MB enough for what's built | Path table, booth web app, mailbox, WiFi buffers, all at once. |
| B4 | No screen, or one that can be left off | Saves power and money. Nobody looks at it on a pole. |
| B5 | Solar charging built in, suited to a small panel | The hard part of off-grid. |
| B6 | Battery voltage readable without a constant leak | Telemetry, and the power profiles depend on it. |
| B7 | Rails that firmware can switch off (radio front end, peripherals) | Power profiles. |
| B8 | Operating temperature that covers the coldest winter night where it's sited | It's outdoors. |
| B9 | Schematic published | We have to know what we're powering. This is how the charger findings below were checked. |
| B10 | Already used by RNode/RTNode firmware | Pin maps and quirks are known. |
| B11 | Under about $30 | Cheap enough to deploy more than one. |

## Candidates

Facts from the makers' pages and schematics, read 2026-12-08, and Heltec's again on 2026-12-21. **Charger details come from reading each schematic directly**, because neither maker states them in the text.

| | Heltec WiFi LoRa 32 V4.3, **R2** | RAK3312 core + RAK19007 base (WisBlock) | Seeed XIAO ESP32S3 + Wio-SX1262 kit |
|---|---|---|---|
| B1/B2 | ESP32-S3R2, SX1262 + KCT8103L front end (GC1109 on V4.2; up to 28 dBm), IPEX for LoRa and WiFi | ESP32-S3, SX1262 up to 22 dBm, IPEX | ESP32-S3, SX1262 |
| B3 PSRAM / flash | 2 MB / 16 MB (the R8 version has 8 MB, but doesn't fit our carrier: see the pick) | 8 MB / 16 MB | 8 MB / 8 MB |
| B4 screen | Heltec's page offers "No Display". Not confirmed for the R2 in stock; an OLED can also just stay off | None | None |
| B5 charger | **Consonance CN3165**, a solar charger (4.4–6 V input, sets its current from what the panel can supply), 540 mA (`I=1188/R13`, R13 = 2.2 kΩ). Solar input on its own SH1.25 connector through a P-FET that switches the panel out when USB is plugged in. Heltec: solar input 4.7–6 V. | **TP4054**, a plain linear USB charger (no input regulation), about 350 mA. Solar goes through a Schottky diode with a 5.6 V zener clamp. RAK: panel "must not exceed 5.5 V". | USB charging only, no solar input |
| Cold-charge cutoff | **None.** The CN3165 has a TEMP pin for a thermistor, but V4.2's schematic ties it to ground, which turns the check off. | **None.** The TP4054 has no temperature input. | None |
| B6 battery reading | Divider (390 k / 100 k) switched on by a GPIO (`ADC_Ctrl`), so it doesn't drain the battery between readings | Fixed 1 M / 1.5 M divider, always connected | — |
| B7 switchable rails | LoRa front end (`VFEM_Ctrl`), `Vext` for peripherals, GNSS | Switched 3.3 V (`3V3_S`, IO2) | — |
| B8 operating temp | −20 to 70 °C on the product page; −40 to 85 °C in the R8's datasheet | Base −35 to 75 °C; core −40 °C (min) | not checked |
| Published currents | "< 20 µA" low-power, condition not stated | LoRa RX 25.46 mA, TX 140 mA @ 22 dBm, light sleep 241 µA, deep sleep 8–9 µA | not checked |
| B9 schematic | Yes (V4.2, V4.3 R2 and V4.3 R8) | Yes | Yes |
| B10 RNode / RTNode | Both | Not in either | Both |
| B11 price | $19.90–26.90 (Heltec's R8 page; the R2's price not checked) | about $34 as a kit (Rokland) | about $10–13 |

## Pick (proposed): Heltec V4.3 with the ESP32-S3**R2**, not the R8

**Check this before buying.** Until 2026-12-21 this page picked the R8, and our carrier can't work with it. The two look alike and share the name, but the R8's eight-line memory takes GPIO33–37, so Heltec moved other signals onto the pins our cable to the GNSS port uses:

| Signal on the port | What the carrier uses it for | On the R2 | On the R8 |
|---|---|---|---|
| GPIO42 (pin 1) | The microSD card's clock | Free | Also switches the port's supply (`VGNSS_Ctrl`), and has 100 nF to ground, which would flatten a clock |
| GPIO40 (pin 3) | The card's data | Free | Also switches the `Vext` supply |

The R2's memory is 2 MB instead of 8 MB. The firmware runs in the emulator with no PSRAM at all, so 2 MB is headroom, not a squeeze. Order the version whose description says **ESP32-S3R2 or 2 MB PSRAM**. Firmware for one version doesn't run properly on the other.

It's the only one with a real solar charger on the board, and the cheapest that meets B1–B7. It switches its own radio front end and battery divider off, which is exactly what the power profiles need, and the Reticulum firmware world already knows it.

Its gaps, and how each one closes:

1. **No cold-charge cutoff.** Lithium cells must not be charged below freezing. On a winter morning, sun on the panel while the battery is still frozen is exactly that case. Fix: the carrier board (below) does the solar charging with a charger whose thermistor input stops charging when the cell is too cold or too hot. The RAK has the same gap and a weaker charger, so this isn't a reason to switch boards.
2. **−20 °C rating**, on the product page. (The R8's datasheet says −40 °C, with much the same parts.) The Front Range's coldest nights can go below −20 °C. Fix: an insulated battery and electronics compartment, so the board sees something warmer than the air, plus logging to find out how much warmer.
3. **The solar input is limited to 4.7–6 V.** A "5 V" panel's open-circuit voltage on a cold, bright day can exceed its label. Fix: the Heltec's solar input isn't used at all. The carrier's charger takes 5–28 V.
4. **The 28 dBm front end** is more transmit power than we need, and its RX current is unknown. Fix: run it at low power and measure. The front-end rail can be switched off when LoRa is idle, if RX doesn't need it; that has to be checked.
5. **Boards change between revisions.** V4.3's front end isn't V4.2's, and the R8 moved pins. Check the marking on the chip and the GNSS port's pins against V4.3's schematic when the board arrives, before plugging the carrier in.

Runner-up: RAK3312 + RAK19007. It has the better cold rating and published currents, but a weaker charger and a 5.5 V panel limit. The XIAO kit stays the cheapest firmware dev board, but has no solar charging at all.

## Carrier board (ours, small)

This is the one board we design. It holds what the ready-made board lacks, and it sits beside the Heltec in the case, joined to it by two keyed cables (see [Setup without soldering](#setup-without-soldering)). Two layers, as small as its connectors allow. The circuit lives in [carrier/design.py](carrier/design.py), which generates the schematic; part values and the arithmetic behind them are in its comments.

**The carrier does the solar charging itself, and the Heltec's solar input stays unused.** The first idea was to keep the Heltec's charger and put a temperature-controlled switch in front of its 6 V solar input. The datasheets ruled that out (2026-12-08):

- **A clamp can't hold a panel.** The obvious one-chip switch, TI's TPS25947 eFuse, has a 5.7 V clamp option, but its datasheet says the input "must be limited to the selected Output Voltage Clamp threshold". So the clamp only handles brief spikes, not a panel sitting above it.
- **A cutoff locks itself out.** A panel's no-load voltage rises in the cold. If it's above 6 V, a cutoff opens, which removes the load, so the voltage stays above 6 V and the cutoff never closes again. The box would stop charging on exactly the bright cold days that matter.

A charger built for panels avoids both problems, and it has the temperature cutoff built in.

| # | Function | Approach |
|---|---|---|
| C1 | **Solar charger with a hardware temperature cutoff** | **TI BQ24650**, a solar charge controller (synchronous buck). From its datasheet: 5–28 V panel input (33 V absolute max, input overvoltage trip at 32 V typ). MPPT by holding the panel at a voltage set by a divider on `MPPSET`. A thermistor window on `TS` with cold at 73.5 % and hot at 47.5 % of `VREF`, set by a divider matched to our thermistor (a Murata NCP18XH103, 10k, B 3380). The chip suspends charging outside that window, with no firmware involved. At most 15 µA drawn from the battery when the panel is dark. Charge current is set by a sense resistor, sized to the panel. Firmware can switch charging off (pull `MPPSET` low) but can't override the temperature check. |
| C1a | Thermistor fails safe | Divider chosen so an open thermistor reads as too cold and a shorted one as too hot, so either fault stops charging. Checked by calculation in the schematic notes. |
| C2 | Panel input protection | Reverse-polarity protection (an SS34 Schottky in series, ahead of everything) and an SMAJ24A TVS diode after it, so a reversed panel can't drive the TVS forwards. The TVS starts to conduct at 26.7 V or more, and holds small surges and static below the BQ24650's 33 V absolute max. A surge at its full 400 W rating would reach 38.9 V, above that limit, so it doesn't cover a nearby lightning strike. Panel class: **9 V nominal** (open-circuit about 11 V, so still far under 28 V on the coldest morning). A 12 V panel also fits (open-circuit about 21–22 V, around 25 V in deep cold), with less margin. |
| C3 | Battery: one 18650 in an SMD holder, thermistor next to the cell | The goal is a thermistor that reads the cell, not the board, so a sun-warmed box can't fool it while the cell is still frozen. **Open:** on the current board TH1 is an 0603 beside the holder, not touching the cell, because a lead taped to the cell would mean hand assembly. If the Keystone 1042's base is open underneath, TH1 moves under the cell with a thermal pad; otherwise a pre-made thermistor lead on a keyed plug. Decide with the holder in hand. |
| C4 | Current measurement as built | A 0.1 Ω shunt between the battery node and the Heltec's battery lead, so it measures the Heltec's draw plus the microSD card's (U5 is fed after the shunt), read by an INA228 (20-bit, fine enough for sleep currents) on I²C. Fitted at the factory, not optional, because the power budget in the main README is unmeasured until this exists. |
| C5 | Connectors | Panel: WAGO 2601 push-in terminal, no screwdriver. To the Heltec: a 2-pin cable to its battery socket and an 8-pin cable to its GNSS port, which carries the microSD card's three signals, I²C and 3.3 V. (Rev A used those three pins for charge-off and the charger's two status lines; rev B moved them to U4. Rev C takes the 3.3 V from the port's always-on pin 6 instead of its switched pin 7.) Also a cell protector (DW01A + FS8205A) and a reversed-cell FET, because the person fitting the cell may put it in backwards. |
| C6 | Mounting | Holes that match the enclosure's standoffs. |
| C7 | microSD card (rev B) | J5, a Molex 104031-0811 push-pull socket with a detect switch, in the strip right of the cell holder, its slot facing the cable gap. 1-bit SD mode on GPIO42 (clock), 41 (command) and 40 (data), through 33 Ω series resistors, with 10k pull-ups to the card's own rail. U5, a TLV75733P regulator enabled by U4's P5, powers the card only while it's in use; U4's P6 reads the detect switch. About 1 MB/s at the firmware's 10 MHz clock. An I²C-to-SPI bridge on the existing bus was the other way to reach a card without soldering; it was dropped because it does the same job about 50 times slower on the same board. What a card is *for* is still open: see [SD_CARD.md](SD_CARD.md). |

**Service caveat:** the Heltec's own charger still charges from its USB port, with no temperature check. USB is for servicing with the lid open, so don't leave a USB lead plugged in on a cold day.

Alternative to check if the BQ24650 is hard to source: Consonance CN3791 (same idea: MPPT set by a divider, a thermistor input, wide panel input). Its datasheet couldn't be fetched from the maker's site today, so none of its figures are verified.

### Checks the carrier board must pass before anything is ordered

This is what keeps it from shorting the first time it's plugged in, and from wasting space:

- **ERC** (electrical rules, schematic): zero errors. Every power pin driven, no outputs fighting, no unconnected pins that aren't marked as intentionally unconnected.
- **DRC** (design rules, layout) against the fab house's real limits (JLCPCB's or PCBWay's trace, gap, drill and annular-ring minimums, loaded as the board's rules): zero errors, **zero unrouted nets**, no copper too close to the edge.
- **Both run from the command line** through [tools/check_board.py](tools/check_board.py), so they run on every change, the same way `check_layout.py` runs for the repo. A board with any error doesn't get exported for ordering. The script also fails if a rule has been switched off in the project, unless the script lists that rule with a reason. Run it as `py -3.13 hardware/tools/check_board.py hardware/carrier/carrier.kicad_pro`; its tests are `py -3.13 -m pytest hardware/tools`.
- **Power-path review** by hand: each rail traced from connector to load, every part's absolute maximum checked against the worst case (cold panel open-circuit voltage, full battery, USB plugged in at the same time).
- **Fit check**: the populated board's 3D export from KiCad, the cell, the Heltec and the panel terminal, intersected with the case in OpenSCAD ([enclosure/](enclosure/README.md), `bash enclosure/build.sh check`). Rev A was 90 mm long, set by the holder. Rev B is 106 mm: the extra 16 mm at the right-hand end holds the card socket, its regulator and its pull-ups.

**Status, 2026-12-21:** carrier rev C (73 parts) passes `check_board.py` with 0 problems (ERC, DRC with every rule on, schematic parity). Rev C changes rev B's circuit in two places and moves no part: the 3.3 V supply comes from GNSS pin 6, and R20–R22 have new values (both under [the power switch](#power-switch-and-safe-shutdown)). Each board folder holds only its parts (`design.py`) and placement (`layout.py`); the shared generators in [tools/](tools/) build the schematic (`py -3.13 tools/gen_schematic.py carrier`) and the routed PCB (KiCad's python running `tools/gen_pcb.py carrier`), using [tools/route.py](tools/route.py), our own router, since KiCad ships none. Before ordering, it still needs: the switching loop and VBAT run reviewed by hand, the `verify` items in design.py, LCSC stock numbers for factory assembly, and the C3 thermistor decision.
- **Simulation** of the power switch in the ngspice that ships with KiCad, with every part at its datasheet's worst figure rather than its typical one: [tools/test_power_switch.py](tools/test_power_switch.py), which reads the values from design.py. It runs with the other board tests.
- **First power-up** on a current-limited bench supply, with the rails checked for shorts by meter first. Not straight onto the battery.

## Setup without soldering

The person putting a box up shouldn't need a soldering iron, a meter, or to know which way round anything goes. Every rule below follows from that.

- **The carrier comes assembled from the fab house.** JLCPCB or PCBWay solders every part, so every part needs a stock number they carry. Checking that is an open item, and it can swap parts.
- **Nothing is wired by hand.** The Heltec joins the carrier by two ready-made cables with keyed plugs (Molex PicoBlade, 1.25 mm) that fit one way only, and a third goes to the indicator board on the lid. The panel goes into a push-in terminal. The antenna screws onto a bulkhead jack, and its pigtail clicks onto the Heltec.
- **A backwards cell damages nothing, but don't leave it in.** The reverse-cell FET blocks it, and the holder is marked. The box just doesn't start until the cell is turned round. If the sun is on the panel meanwhile, the charger's own voltage turns that FET partly on. In simulation it then passes the charger's 100 mA recovery current through the backwards cell and gets hot (0.5 W, 0.66 W at most, in a part rated for 0.9 W at 70 °C) until the charger's 30-minute limit stops it. That drains about 50 mAh from the cell each time the sun comes back.
- **The booth button and lights come on one board.** The [indicator board](indicator/design.py) clips to the lid's underside and joins the carrier's I2C bus through J4. A plunger under a TPU boot presses its tactile switch. It replaced an earlier plan for a plunger onto the Heltec's own USER button. That button is GPIO0, a boot-strap pin that enters download mode if it's held at power-up, and its position on the board was never confirmed.
- **One power switch, inside, and it can't corrupt anything.** SW2 on the carrier is reached with the lid open. Switching it on powers the Heltec at once, in hardware. Switching it off cuts nothing by itself. It tells the firmware, and the firmware cuts the power once it's safe. The handshake is below.
- **Parts that go together one way go together only that way.** The board, the Heltec tray and the lid are keyed in the case so they can't go in rotated.

## Power switch and safe shutdown

Pulling the battery can catch the ESP32 in the middle of a flash write: the Reticulum identity, the path table or the config. The interior switch exists so that turning the box off never does that. On the carrier:

- **SW2** grounds `PWR_SWn` when it's on. Through one half of D4 (a BAT54C), that pulls the gate of **Q6**, a P-FET in the Heltec's supply, low, and the Heltec gets power.
- When SW2 is off, Q6 stays on only while **Q7** holds its gate low. Q7 is driven by `PWR_HOLD`.
- **U4** is a TCA9534 8-bit expander at I2C address 0x21 (rev A had a 4-bit PCA9536 at 0x41). Its P0 reads `PWR_SENSE`, through D4's other half, so it never sees the cell's voltage: 0 means the switch is on. Its P1 drives `PWR_HOLD`. The other pins took over what rev A did with Heltec GPIOs: P2 charge-off, P3 and P4 the charger's two status lines, P5 the card's power, P6 the card's detect switch.

What the firmware has to do:

1. At boot, set P1 to an output and drive it high (hold). Do this early, before anything is written to flash.
2. Poll P0 about every 200 ms. The I2C bus is already running for the INA228 and the lights.
3. When P0 reads 1 (switch off): stop accepting new work, finish or abandon any flash write cleanly, unmount the card and power it off, and turn the Fault light off and blink Power fast as a "shutting down" sign. Then drive P1 low. Power drops within microseconds.
4. If USB is plugged in, the Heltec stays up on USB power after step 3. The firmware should then stay halted, not reboot-loop.
5. Stop before the cell is too flat for the charger to bring it back: nothing on the carrier does ([firmware/README.md](../firmware/README.md#stopping-before-the-battery-is-too-flat)).

If the firmware hangs during step 3, the ESP32's hardware watchdog resets it. U4's output latch doesn't reset with it, so power stays held, the rebooted firmware sees the switch off, and it finishes the shutdown. **That needs U4 to keep its own supply through the reset, and on rev B it wouldn't have.** Rev B took 3.3 V from the GNSS port's pin 7, which a Heltec GPIO switches, and Heltec's schematics (V4.2, V4.3) put a 10k pull-up on that switch that turns it off whenever the ESP32 lets go. Rev C uses pin 6, which is always on. A firmware bug that never handles the switch would keep the box on. Pulling the cell is the fallback, as it is today.

**Off has to stay off in the heat.** With the box switched off, Q6's gate is held only by R20 and R22, while D4 leaks backwards into the dead 3.3 V supply and Q7 leaks to ground. Leakage climbs steeply with temperature. Rev B's 1 MΩ, 100 kΩ and 1 MΩ for R20–R22 left 1.0 V on the gate at 25 °C at the datasheets' maximum leakage, and Q6 may start to conduct from 0.5 V. Even at a tenth of that leakage it passed 0.5 V at 60 °C, so a box switched off in the sun could have turned itself back on. Rev C's 47 kΩ, 470 kΩ and 47 kΩ leave 0.34 V at 60 °C at the maximum leakage.

Costs: about 180 µA through R20 and R22 while the box runs, a quarter of a percent of the 75 mA its LoRa receiver takes. When off, nothing is drawn but leakage.

## Enclosure (ours, either way)

| # | Requirement | Approach |
|---|---|---|
| E1 | Rain, snow and dust: IP65 is the target | Lid with a compressed gasket (printed TPU or O-ring cord in a groove), cable glands, no straight-through holes. |
| E2 | Sun: UV and heat | ASA rather than PLA or PETG, in a light colour. Summer charging stops above about 45 °C, so the box mustn't become an oven. A sunshade lip if logging says it's needed. |
| E3 | Cold | Insulated inner compartment for the battery and board (see gap 2). |
| E4 | Condensation | A breathable vent membrane, so pressure changes don't pump moist air in through the seal. |
| E5 | Antennas | LoRa through an SMA bulkhead in a side wall near the top, with a swivel stub antenna bent to point up, as in the user's sketch. An upright antenna radiates sideways, so the panel above costs little. Keep its tip a few centimetres from the panel's frame. WiFi can stay inside, because ASA is transparent to radio, unless range tests say otherwise. |
| E6 | Panel | On its own bracket above the box, angled for winter sun at the site's latitude. Because it's above the box, it also keeps rain off it. Cable through a gland. |
| E7 | Booth use | The lid is the front, laid out as in the user's sketch: a "free mesh booth" label at the top, then four status lights (Power, Activity, Battery, Fault) with their names under them and a sealed push button to their right that wakes the booth. Lights and button are on the indicator board behind the lid. The real on/off switch is inside (see the power switch section). |
| E8 | Service | USB reachable by opening the lid. No tools needed. |
| E9 | Mounting | One mount socket on every box, with swappable attachments: pole clamp, wall plate, sill stand ([mounts/](mounts/README.md)). |
| E10 | Snap-together, no tools | The lid closes on latches, not screws. Where it's hinged, the hinge pins are screws put in once at assembly, never undone to open the box. Latches are printed cantilever hooks sized so ASA bends well inside its strain limit, so they survive being opened many times. The gasket compresses because of how far the latches pull the lid down, not because of how tight someone turns a screw. |
| E11 | Drops | Wall thickness and inside corner radii chosen for a fall onto concrete, not for minimum plastic. Corners carry TPU bumpers. Heavy parts (the cell) sit in their own pocket against the floor, so in a fall they hit the case, not the boards. Boards sit on standoffs with clearance on every side, so the case can flex without bending a board. |

Built, the quick case: [enclosure/](enclosure/README.md). 120 × 98.6 × 42.3 mm outside (104 mm long before carrier rev B). The lid swings open on a hinge and shuts on two latches, the gasket squeeze is set by a hard stop, and there are TPU corner bumpers. The front follows the user's sketch, and the antenna stands up from a jack on the side near the top. 37 checks pass: interference against both real board meshes, the shared mount's attachments, the lid swung open at four angles, the antenna outside, and a finger's room to reach the card slot with the lid open. (Until 2026-12-09 the check list also printed two empty "ok n" lines from a broken line continuation; they're gone.) Still to measure with the real parts: the cell's height in the holder, the WAGO terminal, the Heltec's sockets, the switch height, the SMA jack and the antenna.


Built, the hard case: [hardcase/](hardcase/README.md). The same boards inside a store-bought Pelican 1060 Micro case, which is IP67 and has a clear lid, so the lights show through it. A printed tray and retainer hold everything. Through the lid, the front follows the user's sketch: the label at the top, the lights with their names under them, and the stainless anti-vandal pushbutton to their right. The antenna stands up from a jack in the latch-side wall near the top, and a hole in the retainer reaches the power switch. A printed bracket bolts through the floor, with bonded sealing washers, and carries the shared mount socket. Every hole is drilled with a step bit, marked out by printed templates. 25 interference checks pass with carrier rev B, six of them for the shared mount; the case has 96 mm to spare along its length, so the wider board moved nothing. The card sits under the retainer, so changing one means lifting the retainer out. The case's inside and the bracket against its outside need the real case.

Built, the indoor box: [indoor/](indoor/README.md). For a host's windowsill or shelf, powered from their USB charger. The quick case's insides (the shared `base_inside()` and lid modules) in a 2.5 mm shell, 115 × 93.6 × 42.3 mm, with no gasket, hinge, latches, gland or bumpers: the lid takes four M3 screws, a USB-C lead comes in through the bottom wall and is tied to an anchor, and a printed sill stand holds it upright on the shared mount socket. 27 interference checks pass, and each new one was shown to catch a deliberate mistake. Nothing printed; the USB plug's size and the Heltec's socket height are still to measure, and the Heltec's USB charger has no temperature check, so the box stays out of direct sun.

To see them: [renders/](renders/README.md) builds one page, `renders/hardware.html`, that shows each of the three boxes on the pole clamp, the wall plate, the sill stand or on its own, in 3D, with an exploded view, the lid swung open, a section cut and either cell build. Every part in it is OpenSCAD's render of the real module, placed as the .scad files place it. It's also online, to view without downloading anything: [the 3D page](https://claude.ai/artifact/BJa275ZQe5f1WWy9faT3T2).

## Indicator board (ours, tiny)

A 70 × 20 mm board for the back of the lid: [indicator/design.py](indicator/design.py) and [layout.py](indicator/layout.py), built by the same tools as the carrier. A TCA9534 I2C expander (address 0x20) drives four 0603 LEDs, Power green, Activity yellow, Battery orange and Fault red, at about 8.7 mA each while lit. That's a tenth of what the board takes with its WiFi off, so the firmware only holds a light steady for minutes or while the sun is charging the battery: Power blips every 4 s, and Fault and a low battery blink once a second. They're 13 mm apart, so each name fits under its light on the front, and the button is to their right. It also reads the booth's 6 × 6 mm tactile switch, and a JST-SH socket takes an external button in parallel. The LED colours are the ~2 V kind, because blue and white would barely light from 3.3 V. The expander's pins power up as inputs, so an unprogrammed board stays dark. It joins the carrier through J4, because every Heltec GPIO on the GNSS port is already used. **Status, 2026-12-08:** `check_board.py` PASS with 0 problems, 14 parts. Still open: LCSC stock numbers and LED brightness in daylight.

## The long-life build (soldered cell)

The same carrier and either case, with one change: BT1, the cell holder, is left off, and a cell with welded nickel tabs is soldered to the holder's own pads. A printed cradle (`enclosure/cradle.scad`) holds the cell at exactly the holder's height, so each case's cell rib clamps it as before, and the tabs only carry current. Of every join in the box, only the cell gains from soldering. [SOLDERING.md](SOLDERING.md#the-long-life-build) has the parts, the steps and what's left to verify. **Status, 2026-12-09:** designed and fit-checked in both cases; nothing built.

## Ideas parked (not in the design)

- **What a microSD card stores.** The socket is on carrier rev B (C7), and the firmware powers, mounts and reports a card, but stores nothing on it. Which uses matter, and how a stolen card is kept harmless, are the user's to decide: [SD_CARD.md](SD_CARD.md).

## Tools

- **KiCad 10.0.8** for the carrier board. Installed 2026-12-08 through winget, for the current user only, in `%LOCALAPPDATA%\Programs\KiCad\10.0` (4.47 GB); open it from the Start menu as "KiCad 10.0". `kicad-cli.exe` is in its `bin\` folder, and the check script finds it there.
- **OpenSCAD 2026.11.12** (`~/Applications`), **FreeCAD 1.1**, **Blender 5.3**: already installed.

## Sources

- Heltec V4: [wiki](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/), [product page](https://heltec.org/project/wifi-lora-32-v4/), [V4.2 schematic](https://resource.heltec.cn/download/WiFi_LoRa_32_V4/Schematic/WiFi_LoRa_32_V4.2.pdf), [V4.3 R2 schematic](https://resource.heltec.cn/download/WiFi_LoRa_32_V4/Schematic/HTIT-WB32LAF_V4.3.pdf), [V4 R8 schematic](https://resource.heltec.cn/download/WiFi_LoRa_32_V4-R8/Schematic/HTIT-WBR8H_V4.3.2.pdf), [V4 R8 datasheet](https://resource.heltec.cn/download/WiFi_LoRa_32_V4-R8/datasheet/WiFi_LoRa_32_V4R8.pdf)
- SMAJ24A: [Littelfuse part at Digi-Key](https://www.digikey.com/en/products/detail/littelfuse-inc/SMAJ24A/762500) (38.9 V clamp at 10.3 A).
- RAK: [RAK19007 datasheet](https://docs.rakwireless.com/product-categories/wisblock/rak19007/datasheet/) (schematic image on that page), [RAK3312 datasheet](https://docs.rakwireless.com/product-categories/wisblock/rak3312/datasheet/), [Rokland kit listing](https://store.rokland.com/products/wismesh-rak3312-starter-kit-with-meshtastic-firmware)
- CN3165 input range: [LCSC](https://www.lcsc.com/product-detail/C559035.html).
- [BQ24650 datasheet](https://www.ti.com/lit/ds/symlink/bq24650.pdf) (SLUSA75B), [TPS25947 datasheet](https://www.ti.com/lit/ds/symlink/tps25947.pdf) (SLVSFC9C, the rejected eFuse), [TMP390](https://www.ti.com/product/TMP390) (looked at for C1 and dropped: it senses its own die temperature, not the cell's).
- XIAO kit: [Seeed wiki](https://wiki.seeedstudio.com/wio_sx1262_with_xiao_esp32s3_kit/)
