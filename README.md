# rns-gateway

A small, cheap ESP32-S3 + LoRa box that's two things at once. It's a **free public "phone booth"**: anyone nearby joins its WiFi with their own phone and can message the Reticulum network from a web page the box serves, with no app and no account. All the while it's a **Reticulum transport node** passing traffic between a LoRa radio network and WiFi. It's built to run off a solar panel and battery eventually; mains power is fine for now.

Status: **hardware designed; firmware started, emulator-tested only.** The box's housekeeping firmware (power switch and safe shutdown, lights, button, battery, a status page) runs in Espressif's QEMU against simulated chips. See [firmware/README.md](firmware/README.md). The Reticulum stack (microReticulum, patched) is built into the firmware and its cryptography checked against Python RNS 1.6.2 on the emulated chip. The transport node runs and serves the booth: in the emulator, a visitor on the page from the box's flash messages a Python LXMF user and gets the verified reply. LoRa (RNode's air format), the booth's WiFi access point and captive-portal DNS, and the microSD card are written too, and LoRa and the card are tested in the emulator against models of the chips. Nothing here has run on real hardware, and nothing is bought yet. Where boxes go is in [SITING.md](SITING.md): hosts' private property, not public right-of-way. Everything under *Decisions* is a proposal until confirmed.

**See the hardware in 3D:** [all three enclosures on every mount, assembled and exploded](https://claude.ai/artifact/BJa275ZQe5f1WWy9faT3T2), an interactive page you can turn, take apart and cut open. It's built from this repo's OpenSCAD files by [hardware/renders](hardware/renders/README.md).

## What it does

```
  LoRa side                 the box (ESP32-S3)                    WiFi side
                     ┌──────────────────────────────┐
  RNodes, other  ◄──►│ LoRa interface (SX1262)      │
  transport nodes,   │                              │ TCP client ──► PC/NAS rnsd, public entrypoints
  handhelds          │   Reticulum transport        │ TCP server ◄── Sideband, MeshChat on LAN or AP
                     │   (paths, announces, queue)  │ HTTP + WS  ◄── booth: any phone browser, no app
                     │                              │
                     │ power manager, battery/solar │
                     └──────────────────────────────┘
```

1. **Traffic manager.** One Reticulum transport instance with several interfaces. Packets, announces and path requests move between them under Reticulum's own rules, so we don't invent a routing scheme. On top of that we add the things a slow radio link needs: per-interface announce rate caps, so the WiFi side's flood of announces doesn't eat the LoRa airtime, plus a queue with priorities and airtime accounting.
2. **Gateway both ways.** People with Reticulum software (Sideband, MeshChat, NomadNet, rnsd) connect over WiFi by TCP, or the box dials out to a backbone. Stock software, no changes. People with nothing use the booth.
3. **Off-grid.** Same firmware, two power profiles. *Gateway*: WiFi always up, for mains or a big panel. *Relay*: LoRa always listening, WiFi asleep until someone presses the booth button. Both are in the firmware, picked when it's built ([how relay decides](firmware/README.md#on-the-box-the-relay-profile)). Waking WiFi on a schedule, or because a client needs it, isn't written. Battery voltage, solar input and temperature are reported over Reticulum, so the box can be watched remotely.

## The booth

The booth and the bridge run **at the same time**. There's no mode switch. To the transport node, the booth is one more interface, like the TCP server. The ESP32-S3 has two cores, so the radio and routing can stay on one core while WiFi and the web server use the other. Whether the RAM is enough is the real question (see *Known risks*).

The browser client is built and tested against Python RNS: see [booth/README.md](booth/README.md). The firmware serves it from flash and gives each visitor an interface of their own: see [firmware/README.md](firmware/README.md#the-booth-and-the-transport-node).

**Using it.** Walk up, join the open network (e.g. `Free Mesh Booth`), and the captive portal opens the booth page. You pick a display name or stay blank, see who's reachable (LXMF addresses the box has heard announce), and send a message. Replies show up on the same page.

**Mostly anonymous, by design:**

- **Your identity is made in your browser**, a fresh Reticulum identity per visit by default. The box never holds anyone's private keys. It only carries already-encrypted packets over a WebSocket, so it can't read booth messages any more than any other Reticulum transport node can.
- **Coming back for replies** is opt-in: "keep this identity" stores it in that browser only. Without it, the identity is gone when the tab closes.
- **Replies to someone who left** wait in a small mailbox on the box, held for a few days and encrypted to the recipient, so the box stores ciphertext only. That's the same idea as an LXMF propagation node, scaled down to flash.
- **No logging** of who joined. Phones randomise their WiFi MAC per network anyway.
- **Honest limits:** this is anonymity from the box and its owner, not from radio. LoRa transmissions can be direction-found, and a Reticulum packet's destination hash is visible on the air, even though its content isn't.

**Abuse controls**, since it's free and public:

- **Not an internet hotspot.** The AP serves the booth page and Reticulum, nothing else. That keeps it from being a free tunnel and keeps the legal and abuse surface small.
- Client isolation, so booth users can't see each other's phones.
- Per-client rate limits and a message size cap.
- **The booth gets a fixed share of LoRa airtime**, so heavy booth use can't starve the bridge traffic passing through.

**From the LoRa side:** the booth announces its own address, so people on the mesh know it's there. An optional public notice board ("leave a note at the booth") can come later. It would be unencrypted by nature, so it stays separate from messaging.

## Decisions (proposed unless marked confirmed)

| Question | Proposal | Why |
|---|---|---|
| Reticulum stack on the chip | **[microReticulum](https://github.com/attermann/microReticulum)** (C++ port, Apache-2.0) as a library. **Confirmed 2026-12-09**, on the condition that it does what we need, customised where it doesn't. Built on its unmerged stamps pull request plus seven patches of ours ([why](firmware/README.md#reticulum-stack)) | The crypto and packet format have to match the Python reference byte for byte. Rewriting X25519/Ed25519/AES/HKDF in C++ teaches nothing a library doesn't, and one wrong byte breaks interop. We hand-write what's ours: the gateway, the interfaces, the booth, power management. Hand-rolling the stack can be a later phase, kept behind a flag with an interop test against Python RNS. |
| Firmware | **Our own** on ESP-IDF (changed from PlatformIO + Arduino-ESP32 on 2026-12-08: it has the emulator, and the power-management control phase 5 needs; why in [firmware/README.md](firmware/README.md#why-esp-idf-not-platformio--arduino)), not a fork of RTNode/RNode | Forks carry RNode-modem code we don't need, and none have a power-management structure to build on. The LoRa air format will match RNode's, so we stay compatible with stock RNodes. Pins live in a per-board map, so the custom board is one more entry. |
| Hardware | **Ready-made main board + a small carrier board of ours + our own enclosure** | See *Hardware*. Ready-made is preferred, and we only design what no ready-made board covers. |
| Booth client | Static web app served from flash, keys kept in the browser | See *The booth*. |
| Licence | GPL-3.0, `Copyright (C) 2026 Discover! Interactive`, like the rest of the repo | microReticulum's Apache-2.0 is GPL-3.0 compatible. |
| Region | US 915 MHz ISM | Keep TX power within legal limits and modest to start. |

## Hardware

Full survey, requirements and checks: [hardware/README.md](hardware/README.md). In short (proposed, not confirmed):

- **Main board: Heltec WiFi LoRa 32 V4.3, the version with the ESP32-S3R2.** Not the R8: it uses the pins our carrier plugs into ([why](hardware/README.md#pick-proposed-heltec-v43-with-the-esp32-s3r2-not-the-r8)). A ready-made board, as preferred. It's the only candidate with a real solar charger on board (CN3165), and it can switch its own radio front end and battery divider off. About $20–27.
- **Carrier board: ours, small.** It adds what no ready-made board has. The main one is a hardware cutoff that stops solar charging when the battery is below freezing or too hot: both the Heltec and the RAK runner-up have that check disabled or missing. It also protects the panel input and makes power draw measurable inside the box. It must pass ERC and DRC with zero errors, plus a fit check, before anything is ordered.
- **Enclosure: ours, either way.** Outdoor ASA, gasketed and vented, with the LoRa antenna outside and an insulated battery compartment.
- **Firmware dev boards:** the same Heltec, or the cheaper XIAO ESP32S3 + Wio-SX1262 kit. You need two either way to test a LoRa link.

## Power budget

**Nothing measured yet.** The table gets filled from a USB power meter or an INA219 on the bench, not from datasheets. Panel and battery sizing is computed from these rows, not guessed.

| State | Current @ 3.7 V | Measured |
|---|---|---|
| Deep sleep | | no |
| LoRa RX, WiFi off (relay profile idle) | | no |
| LoRa RX + WiFi STA connected, modem sleep (gateway idle) | | no |
| LoRa RX + WiFi AP, no booth users | | no |
| Booth in use (one phone, page open) | | no |
| LoRa TX burst | | no |

Sizing: daily Wh = Σ(state current × hours) × 3.7 V. Battery = daily Wh × days of autonomy ÷ usable fraction. Panel = daily Wh ÷ worst-month sun hours ÷ charge efficiency.

## Plan

Design first, hardware later.

- **D1. Carrier board.** KiCad schematic and layout from [hardware/README.md](hardware/README.md)'s C1–C6. *Done when* ERC and DRC report zero errors and zero unrouted nets from the command-line check script, and the power path has been reviewed against every part's absolute maximums.
- **D2. Enclosure.** OpenSCAD, from E1–E9, with the carrier board's STEP, the Heltec and the battery fit-checked in FreeCAD.

Then hardware:

0. **Bring-up.** Install ESP-IDF ([firmware/README.md](firmware/README.md#building)). Flash stock RNode firmware onto both boards and prove a LoRa link to the PC's RNS. *Done when* `rnstatus` shows the RNode interface passing announces.
1. **Baseline.** Flash an existing transport firmware ([RTNode-HeltecV4](https://github.com/jrl290/RTNode-HeltecV4) on the Heltec, or [rtnode-xiao-s3](https://github.com/afolog/rtnode-xiao-s3) on a XIAO) and measure its power draw and throughput. That's the number to beat, so "more efficient" is a measurement, not a claim.
2. **Core firmware.** microReticulum transport + LoRa interface (RNode air format) + TCP client to a backbone. Logic that isn't hardware-specific builds natively too (microReticulum supports Linux; the WSL rig here), so it can be tested against Python RNS with no radio. *Done when* a Sideband message crosses LoRa ↔ the PC's RNS through the box.
3. **Local side.** WiFi AP or LAN TCP server for stock apps. Announce rate caps and airtime accounting.
4. **Booth.** Captive portal, the browser client (pure-JS crypto, because the box serves plain HTTP and browsers keep WebCrypto for secure origins; built 2026-12-09), LXMF send/receive, the WebSocket packet pipe, the ciphertext mailbox, and the abuse controls. *Done when* a phone with no app messages a Sideband user on the LoRa side and gets the reply.
5. **Power.** Relay vs gateway profiles, WiFi duty cycling, the booth button, light sleep between LoRa packets where the radio allows it, telemetry. Measured against phase 1.
6. **Carrier board, built.** Order it, power it up on a current-limited supply, and prove the temperature cutoff with the battery thermistor in a freezer. Panel and battery sizes come from phase 5's measurements.
7. **Off-grid build.** Panel, battery, the printed enclosure, a week outdoors with logging, including a cold night.

## Where the boxes go

Not on public right-of-way: a box beside a sidewalk takes a city permit (about $500 to start, plus insurance naming the city for as long as it stands), whatever the box is for. Boxes go on private property whose owner agrees, starting with node 0 at home, then friends' and neighbours' places with height, then cafés, libraries, community rooms and radio clubs, plus pop-up booths at events. [SITING.md](SITING.md) has the reasoning, what a host is promised, and what it changes in the hardware (a wall/rail mount, an indoor window box, host USB power before solar). Proposal; the user decides.

## Known risks

- **Few Reticulum radios nearby yet.** Most LoRa users in US towns run Meshtastic, which doesn't interoperate with Reticulum. A box's radio neighbours are other Reticulum boxes and RNodes, mostly ours at first ([SITING.md](SITING.md#a-reality-check-on-whos-on-the-air)).

- **Announce stamps: confirmed and handled (2026-12-09).** RNS 1.6.2 drops announces, path requests and link requests that carry no proof-of-work stamp, and released microReticulum makes none. Upstream pull request 117 adds them; with it, Python RNS 1.6.2 accepted our stamped announce in every live test. The cost is real: an announce stamp is about 33 million SHA-256 rounds, mined once per destination and saved (the PR estimates 5–7 minutes of compute on an ESP32-S3), and each link request costs another 12–30 s. The PC's own rns-bridge still runs RNS 1.5.4.
- **microReticulum maturity: confirmed.** Checking it against Python RNS 1.6.2 found four bugs that matter to us (endpoints couldn't remember anyone; X25519 keys not made by a clamping generator, such as hash-derived ones, loaded as a different identity; the CMake interop tests could never reach their peer; the stamps PR's own test pump was stale), plus portability gaps for plain ESP-IDF. All are patched here and listed in [firmware/README.md](firmware/README.md#reticulum-stack). Two were already reported upstream (issue 74, pull request 92); the rest were reported on 2026-12-09 (issues 120 and 121, and a comment on pull request 117). Ratchets and Channel/Buffer are still unimplemented upstream.
- **RAM with everything on at once.** The path table, announce cache, WiFi buffers, the web server and booth WebSockets all compete. RTNode caps the path table at 24 entries on ESP32. PSRAM is the escape hatch: the Heltec R2 has 2 MB and the XIAO 8 MB.
- **Browser crypto.** Ed25519/X25519 in WebCrypto depends on the browser version. The JS fallback covers older phones.
- **Captive portals vary.** Some phones show the portal page in a cut-down browser that may block WebSockets or storage. Test with iOS and Android, and keep a plain "open in browser" link.

## Prior art

Read before building, so we only build what's missing:

- [attermann/microReticulum_Firmware](https://github.com/attermann/microReticulum_Firmware): RNode fork with microReticulum, standalone transport node. WiFi transport is UDP on port 4242. Power management is on its roadmap.
- [jrl290/RTNode-HeltecV4](https://github.com/jrl290/RTNode-HeltecV4) and forks ([RTNode-2400](https://github.com/5ugAv/RTNode-2400), [rtnode-xiao-s3](https://github.com/afolog/rtnode-xiao-s3)): LoRa ↔ TCP backbone transport nodes with a web config portal. The XIAO fork switches WiFi off after 10 idle minutes. None publish power figures.
- [dobrevit/RetiMesh_Node](https://github.com/dobrevit/RetiMesh_Node): ESP32-S3 AP with a captive portal that bridges stock RNS apps onto LoRa. Its web page is a status page and an unencrypted bulletin board, not a Reticulum client. The nearest thing to the booth, minus the messaging.
- [markqvist/RNode_Firmware](https://github.com/markqvist/RNode_Firmware): the official modem firmware, 1.86. A modem for a host running Python RNS, not a standalone node.

Related, not published here: `rns-bridge` (Reticulum ↔ chat apps on a PC) and `fan` (the OpenSCAD → FreeCAD → Blender flow the enclosure will use), both in the author's own working folder beside this one.

## License

GPL-3.0, full text in [LICENSE](LICENSE). Copyright (C) 2026 Discover! Interactive.
