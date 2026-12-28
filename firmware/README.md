# rns-gateway firmware

The gateway's ESP32-S3 firmware (ESP-IDF v6.1.1, C). It has never run on a real board, because there isn't one yet. It runs in Espressif's QEMU emulator against a simulated carrier and lights board, and it's tested there.

**Status, 2026-12-09:** the box's own housekeeping is written and tested: power switch and safe shutdown, the four lights and the booth button, battery and charger readings, and a status page. The Reticulum stack is built in and its cryptography checked on the emulated chip against Python RNS 1.6.2 (see *Reticulum stack*). The transport node runs and serves the booth: the page from flash, a WebSocket per visitor, and announce replay. In the emulator a visitor messages a Python LXMF user and gets the verified reply (see *The booth and the transport node*). The booth's WiFi access point and its captive-portal DNS are written; the DNS is tested in the emulator, but the access point only compiles, because QEMU has no WiFi. The microSD card on carrier rev B is powered, mounted and reported, and tested in the emulator against a real FAT image. LoRa speaks RNode's air format over the SX1262 and is an interface of the transport node: in the emulator, against a model of the chip, the box hears announces made by Python RNS from an RNode-style peer and sends them back out as transport (see *LoRa*). It also visits a Meshtastic channel now and then, listen-only, and counts the Meshtastic nodes it hears (see *Noticing Meshtastic*). Its SPI and the Heltec's RF front end only compile. Not written yet: keeping anything but the identity across reboots.

## Layout

- `components/gw_core/`: board logic in plain C with no ESP-IDF calls, so the same files build into the PC tests.
  - `gw_power`: the interior switch and its safe-shutdown handshake with the carrier's TCA9534 (U4, address 0x21). It owns the expander's output and direction registers, so the charger's charge-off and the card's power go through it too (`gw_power_set_outputs`), and nothing else can drop the hold by accident.
  - `gw_lights`: the indicator board's TCA9534 lights and the button. A lit light costs 8.7 mA, so Power holds steady for 10 s after switching on or a button press and then blips for 40 ms every 4 s (0.09 mA on average), and Fault and a low battery light up for a tenth of every second.
  - `gw_ina228`: the battery monitor.
  - `gw_battery`: the BQ24650 status pins and the Battery light.
  - `gw_optim` and `gw_relay`: the WiFi timeout optimizer, and when WiFi is up in the relay profile (see below).
  - `gw_dns`: the captive-portal DNS replies: every A query gets the box's address.
- `components/gw_board/`: the board backend. `board_hw.c` drives the real I2C controller and GPIOs. `board_sim.c` sends the same requests over UART1 to the simulator. Kconfig `GW_SIM` picks one.
- `components/microreticulum/`: the Reticulum stack as an ESP-IDF component. Its sources aren't stored here (see `third_party/`). Ours in it:
  - `gw_rns.cpp`: the on-chip selftest.
  - `gw_node.cpp`: the transport node, its booth and uplink interfaces, and announce replay.
  - `gw_posix.c`: `nanosleep`, which the stack calls and ESP-IDF lacks.
- `third_party/`: `fetch.py` clones microReticulum and its libraries at pinned commits into `third_party/src/` (gitignored) and applies `patches/`. `build.py` runs it first; it needs git and Python 3.12+.
- `main/`: the app. Boot record in NVS, the power, UI and telemetry tasks, the network (`net.c`: the WiFi access point, or Ethernet in QEMU; the booth page, `/status`, the DNS), the booth's WebSockets (`visitors.c`), switching WiFi off when it's quiet (`wifi.c`) and the microSD card (`sd.c`).
- `pack_booth.py`: gzips `../booth/web` into `main/booth_files.c` (gitignored). `build.py` runs it before every build, so the page in flash is always the page in the repo.
- `test/interop/run.sh`: the live interop test against Python RNS, on Linux or WSL (see *Reticulum stack*).
- `test/host/`: the PC tests. `corelib.py` compiles `gw_core` into a DLL with MSYS2 gcc, and pytest drives it through ctypes, against the chip models in `../sim/devices.py`.
- `../sim/`: the board simulator and the emulator tests (see below).

## Why ESP-IDF, not PlatformIO + Arduino

The project README proposed PlatformIO + Arduino-ESP32. The firmware went to ESP-IDF instead, for three reasons:

- **The emulator.** Espressif's QEMU is built and tested against ESP-IDF, and ESP-IDF ships the Ethernet driver it emulates (OpenETH).
- **Power management.** The power phase needs dynamic frequency scaling, light sleep and wake sources. ESP-IDF exposes those directly; Arduino hides most of them.
- **No lock-out.** Arduino-ESP32 could still be pulled in as an ESP-IDF component. It wasn't needed: microReticulum builds on plain ESP-IDF with the small patches listed under *Reticulum stack*.

## Building

You need ESP-IDF v6.1.1 in `~/esp/esp-idf-v6.1.1`, or set `IDF_PATH`. Install its tools once, **from PowerShell**. ESP-IDF refuses to run when it sees Git Bash's `MSYSTEM` variable.

```powershell
cd ~\esp\esp-idf-v6.1.1
py -3.13 tools\idf_tools.py install --targets=esp32s3 required qemu-xtensa
py -3.13 tools\idf_tools.py install-python-env
```

Then build from this folder, from either shell:

```powershell
py -3.13 build.py qemu
```

```powershell
py -3.13 build.py hw
```

`build.py` handles two problems:

- **Spaces in the path.** ESP-IDF mishandles them, and this repo lives under `Programs (Scripts)`. The script builds through a junction at `%TEMP%\rnsgw-firmware`; the output still lands in `build-qemu/` or `build-hw/` here.
- **The emulator image.** The qemu build also writes `build-qemu/flash.bin` (16 MB, the Heltec's size) and `qemu_efuse.bin`.

The first build takes about 10 minutes. Rebuilds take about a minute.

## The emulator

Espressif's QEMU fork (`qemu-xtensa`, 9.2.2 build of 2026-04-17, free, installed by `idf_tools.py` above) emulates the ESP32-S3: both cores, flash, timers, UARTs and an Ethernet MAC.

It has no I2C controller, no SX1262 and no WiFi. So the qemu build's board backend sends each I2C and GPIO request as a text line on UART1, and `../sim/boardsim.py` answers from register-level models of the INA228 and the two TCA9534s (the carrier's and the indicator board's). The models are written from the datasheets, power-on defaults included. Everything above that one file is the code that will run on the real board. Ethernet stands in for WiFi: TCP 80 and UDP 53 are forwarded to ports on 127.0.0.1. QEMU does emulate the ESP32-S3's SD controller, so `Sim(sd_image=...)` puts a disk image in the card slot and the board's `card_in` works the socket's detect switch.

`boardsim.py` also plays the power supply:

- The Heltec is powered while the switch is on, the carrier's expander holds the supply on, or USB is plugged in.
- When none of those holds, QEMU is killed on the spot and every chip resets.
- Deep sleep stops QEMU but leaves the board as it is, and the firmware boots again when its time is up, 300 times faster than it asked for.
- Turning the switch back on boots QEMU again on the same flash file, so NVS survives.

To watch it boot (the console prints the status page's address):

```powershell
py -3.13 ..\sim\boardsim.py
```

### Three things QEMU gets wrong, found here

- **The boot hang.** With ESP-IDF's default USB-serial secondary console, the boot hangs before `app_main`: the console's connection monitor waits for a PLL calibration flag that QEMU never sets. GDB attached to QEMU found it. `sdkconfig.qemu` turns that console off.
- **No task watchdog.** The task watchdog runs on the timer-group watchdog, and QEMU doesn't emulate it: 32 s of deliberate hang produced no interrupt and no reset. So the reset-mid-shutdown tests crash the firmware on purpose (`abort()`), which takes the same path from the reboot on. A strict expected-failure test will start failing if a newer QEMU gains the watchdog.
- **Warm resets are incomplete.** A reset inside QEMU leaves the peripherals and the interrupt routing as they were. About one crash-reboot in five then hung in an interrupt storm inside `uart_driver_install` (GDB again). A real chip resets all of that. So `boardsim.py` runs QEMU with `-no-reboot` and starts a fresh QEMU on the same flash for every reset, keeping the board's state: 0 hangs in 30 runs afterwards. The cost is that the firmware reports every reset as `power-on` in the emulator. The tests check the simulator's own reset event instead, and the reset-reason line is only verified on hardware, once there is some.

The tunnel itself had to be hardened along the way. A reset can strike mid-line, and the half line left behind merged with the next request. The simulator choked on the merged line, and an untagged protocol would have paired every later reply with the wrong request anyway. Every request now carries a sequence number that its reply must echo. The firmware throws away replies with the wrong number, and the simulator answers junk with an error instead of dying.

## Tests

```powershell
py -3.13 -m pytest test\host
```

```powershell
py -3.13 -m pytest ..\sim
```

- **Host, 121 tests, about 9 s.**
  - Meshtastic: the header read field by field at values that show a misplaced byte or bit, hops, relayed copies counted once, the fewest hops kept, impossible senders refused, the table's eviction; on the chip model, hearing a Meshtastic node only on a visit, the chip set as Meshtastic sets its radio and put back after, deaf to Reticulum while away, a queued packet held until the visit ends, repeated visits, a damaged frame, and no visits unless asked.
  - LoRa: RNode's frame split and reassembly, including its odd cases, cross-checked both ways against a peer written separately; bitrate and preamble against RNode's formulas; chip set-up as RNode does it; send and receive of one- and two-frame packets; waiting for a frame already on the air; collisions; other channels; a full queue; no chip at all.
  - Power: handshake ordering, debounce, timeouts, reboot with the switch off, a reset expander, USB. The expander's other outputs (charge-off, card power) can't move the hold, survive a glitch restore, and stay put when the hold drops.
  - DNS: answers, every name, AAAA and other opcodes, responses never answered, eight kinds of malformed packet, and 20,000 random or mangled packets.
  - Lights and button: light patterns, the average current of the ones that can last for days, the UI task never sleeping through a change, button debounce.
  - Battery: INA228 calibration and sign handling, no reading passed off as new before the chip has one, charger decoding.
  - Low battery: stopping on a flat cell but not on a dip, not on USB, starting only once it has recovered, and a stop voltage checked against the charger's own limit, worked out from design.py.
  - Relay profile: up under a visitor and long enough after a press, off when nobody comes, a page load's pauses teaching nothing, months of quiet, the clock wrapping, and 20,000 random steps in which nobody ever finds it off while using it.
  - Optimizer: cost formula, break-even presets, learning, tracking a change, the guard against an adversary, save and load, damaged state.
- **Optimizer evaluation, 4 tests, about 2 s.** A cut-down `optim_eval` run that fails if the learner stops paying its way or the guard stops containing it.
- **Reticulum on the chip, 2 tests, about 5 s.** The firmware's selftest in QEMU matches Python RNS on 14 checks, and the stamp it mines is handed to Python RNS to confirm when `RNSGW_RNS_PYTHON` names a Python with RNS 1.6 (e.g. `wsl -e /home/you/rnsgw-interop/venv/bin/python`); without it that last step skips.
- **The booth on the firmware, 5 tests, 40 s to 3 min** (`../sim/test_booth.py`; most of the spread is the visitor's announce stamp, mined in JavaScript). Needs WSL with RNS 1.6 and LXMF, and Node; skips without them.
  - The node starts with a new identity and joins the uplink, and the identity survives a power cycle.
  - The page comes from flash gzipped, byte-identical to `booth/web`, and revalidates with a 304.
  - Unknown paths and captive-portal probes redirect to `/`.
  - A visitor (`booth/test/talk.mjs`) gets Mesh Echo replayed at 3 hops, messages it through the firmware and rnsd, and gets the verified echo over a link. The peer validates the visitor's signature, so the visitor's announce crossed the box too.

  3 of 3 consecutive runs passed after patch 0006; before it, the replay failed whenever the visitor arrived soon after the peer's announce.
- **Many visitors at once, 5 tests, about a minute and a half** (`../sim/test_visitors.py`): a quiet visitor keeps their place while 30 other connections load pages, three phones loading pages at once are all served with every connection taken, a burst of 64 packets arrives whole and in order (with the server idle, and stuck on a slow phone), and a visitor who vanished costs the others nothing. All but the idle burst fail on the firmware from before `visitors.c`.
- **The relay profile, 4 tests, about a minute and a quarter** (`../sim/test_relay.py`): the box goes off the air after 10 s of quiet (a test option; minutes in real life) and a press brings it back within 3 s, a visitor with the page open keeps it up, a phone's connection checks don't, and what it learned survives switching off.
- **Emulator, 22 tests plus 1 expected failure, about a minute and three quarters.** The real firmware in QEMU:
  - The Power light holds steady for 10 s after switching on, then blips, and a press brings it back.
  - An emulator that can't start says why at once, instead of the test waiting two minutes for a silent box.
  - Boot takes the hold.
  - With visits shortened to 3 s every 10 s by a test option, the box hears two Meshtastic nodes on LongFast, one directly and one relayed from two hops out, reports them on `/status`, and is back on its own channel and hearing Python RNS announces afterwards.
  - Two announces from Python RNS, sent by an RNode-style peer on the simulated air (one frame, and two), go back out over LoRa as transport: HEADER_2, one hop, the box's identity, the rest byte-identical. The front end is on transmit only while transmitting.
  - Switch-off shuts down cleanly, and the next boot reports a clean power-off.
  - Pulling the battery is reported as unclean.
  - Wrecking the settings partition costs the boot count, not the identity.
  - A reset in the middle of a shutdown still finishes it (see below).
  - A reset expander gets its hold back.
  - The DNS answers every name with the box, over UDP from the PC.
  - A card going in is powered and mounted (a 64 MB FAT16 image, sized right), and coming out is unmounted and unpowered.
  - A card that won't mount is left byte-for-byte untouched, never formatted, and not power-cycled over and over.
  - Switch-off unmounts the card before the shutdown completes.
  - Telemetry matches the battery model to the datasheet's resolution.
  - The Battery light follows charging, low battery and a charger fault.
  - A flat battery puts the box to sleep with everything off, it writes nothing to flash while it waits, and it starts again once the cell has recovered. The switch still cuts the power while it's asleep, and USB keeps it running.
  - The status page answers over emulated Ethernet.
  - The booth button counts presses.
  - On USB, switch-off halts the firmware, and switching back on restarts it.

Both suites were checked by breaking the code on purpose. In the host suite, the wrong register order, no debounce, and an unsigned current reading were each caught. In the emulator suite, skipping the clean-shutdown write failed exactly the three tests that depend on it. In the optimizer, reversing the learning rule failed 5 tests, and removing Fixed Share failed 1 (tracking). The Reticulum selftest caught a real bug before it was fixed (6 of 14 checks failed; see *Reticulum stack*), and the live packet test fails without patch 0001. Leaving out the SX1262 errata fix (*LoRa*) makes the modem hear nothing on the chip model.

## Reticulum stack

**Decision (confirmed 2026-12-09):** use [microReticulum](https://github.com/attermann/microReticulum) (Apache-2.0) where it does what we need, and customise it where it doesn't. Checked against Python RNS 1.6.2, current on PyPI, it didn't as released. What we build is upstream master `5dd9af9` plus its open [pull request 117](https://github.com/attermann/microReticulum/pull/117) (proof-of-work stamps, head `395eb2e`), plus seven patches of ours. `third_party/fetch.py` pins every commit.

**Why the pull request.** RNS 1.6.2 silently drops announces, path requests and link requests that don't carry a valid proof-of-work stamp. Released microReticulum makes no stamps, so stock 1.6 nodes ignore it. The PR adds stamps for all three, mined in 50 ms slices so the watchdog stays fed, with announce stamps saved so a restart never re-mines.

**Our patches** (`third_party/patches/`, each with its reason in its header):

| Patch | What was wrong | How it was found |
|---|---|---|
| microReticulum 0001 | The path table and known destinations were only set up in transport mode. An endpoint couldn't remember any identity it heard, so it couldn't talk to anyone. | All four live scenarios failed with `remember: failed to store identity`. With the patch they pass; without it the packet scenario fails again. |
| microReticulum 0002 | The CMake-built interop tests set their UDP ports in a file that never reads them, so every test bound `0.0.0.0:4242` and never met its Python peer. The packet test also gave up after 30 s, sooner than a full-cost stamp often takes. | The C++ side's log: `Binding UDP socket 3 to 0.0.0.0:4242`. Test-only. |
| microReticulum 0003 | The PR's last commit moved stamp mining into a new `stamp_tick()`, but its loopback test still pumped only the old jobs loop, so the test failed. | Failed on the PR exactly as published. Test-only. |
| microReticulum 0004 | `std::isnan` doesn't compile under ESP-IDF's C library, which defines `isnan` as a macro, and `Type.h` relied on glibc to include `<cmath>`. | The ESP-IDF build. |
| microReticulum 0005 | X25519 private keys weren't clamped as RFC 7748 (and Python) clamp them. Keys microReticulum generates, and keys Python RNS generates, are already clamped (OpenSSL clamps at generation: 2,000 of 2,000 checked), so everyday identities were unaffected. Any other key, such as one derived from a hash or a test vector, became **a different identity** from Python's. Upstream pull request 92 fixes the loading half. The stamps PR needs the other half too: once loading clamps, its mined link keys stop matching and every stamped link request aborts (3 of 3 live link tests failed with that half removed). | The on-chip selftest, whose identity comes from a hash: 6 of 14 checks failed. The native build failed them identically, and the RFC 7748 §6.1 test vector failed until the patch, then matched. |
| microReticulum 0006 | A path request that arrived while the destination's own announce was still waiting to be rebroadcast got no answer. The response went into the announce table with `std::map::insert`, which keeps the existing entry. Python RNS 1.6.2 assigns, replacing it (the pending announce is held and put back afterwards, which microReticulum also does). | The booth test on the emulated chip: a visitor who connected within ~20 s of the peer's announce got no replay of it, though the node had asked for one (`replay=1`). Passed by hand at 571 s of uptime, failed in the suite at 42 s. |
| microReticulum 0007 | `Transport::inbound()` sets a lock that stops `jobs()` and `stamp_tick()`, and several early returns left it set: a frame too short for its header (3 to 18 bytes, or under 35 for a header-2 packet), a cached-packet replay, a link request dropped while clamping its MTU, and any exception. Link upkeep, receipt timeouts, announce retransmits, path requests and stamp mining then stopped until a later packet cleared it. Python RNS clears it on a failed unpack. A guard now clears it however `inbound()` returns. Every interface also drops frames too short for a Reticulum header before they reach the stack (`gw_rnsframe.h`), since a booth visitor, the uplink or LoRa noise can send any length. | Upstream issue [123](https://github.com/attermann/microReticulum/issues/123). The patch's own `test_inbound_lock` fails on every short length without it; `test/host/test_rnsframe.py` pins the gateway's check. |
| Crypto 0001 | The library only used the ESP32's hardware random number generator under the Arduino core. Under plain ESP-IDF it had **no hardware entropy**, and said so only in a compiler warning. | Reading `RNG.cpp` before trusting it with keys. The component now turns that warning into a build error. |

Upstream status (2026-12-09): 0001 is upstream issue [74](https://github.com/attermann/microReticulum/issues/74); 0005's loading half is pull request [92](https://github.com/attermann/microReticulum/pull/92); 0002's port bug is issue [120](https://github.com/attermann/microReticulum/issues/120); 0004 and Crypto 0001 are issue [121](https://github.com/attermann/microReticulum/issues/121), with the TLSF clash; 0006 is issue [122](https://github.com/attermann/microReticulum/issues/122), and is on master too; 0003, 0002's timeout and the clash between pull requests 92 and 117 are in a [comment on 117](https://github.com/attermann/microReticulum/pull/117#issuecomment-7552758796). Drop each patch when its fix is merged and the pin moves past it. Two more upstream slips are cosmetic and left alone: `randomnum()` repeats its first random byte (it's only logged), and a `Packet` debug dump drops one string.

**What's verified, and how:**

- **Live interop on the PC**, `test/interop/run.sh` in WSL. It builds exactly the firmware's pins and patches natively, then runs microReticulum's 20 unit tests and its four live scenarios against Python RNS 1.6.2 over UDP:
  - packet exchange, both ways, with Python accepting our stamped announce;
  - link set-up and teardown;
  - a request/response round trip;
  - a full resource transfer.

  All pass: 12 of 12 scenario runs on 2026-12-09, and once more from a clean start in 91 s.
- **On the emulated chip**, `../sim/test_rns.py`. The firmware's selftest recomputes, on the Xtensa build, what Python RNS 1.6.2 computed for a fixed identity (`../sim/rns_vectors.py` writes the expected values):
  - the identity, destination and name hashes;
  - an Ed25519 signature, byte for byte, and a rejected forgery;
  - an X25519 shared secret;
  - a stamp Python mined, valid, with the right value, and rejected when tampered with;
  - a stamp mined on the chip, which Python RNS then validates;
  - the hardware RNG giving fresh bytes.

  14 of 14 pass.
- **Memory.** The hardware build uses the ESP32-S3R2's 2 MB of PSRAM: `malloc()` puts blocks over 16 KB there, and smaller ones too once the chip's own RAM is full. A board without it still boots. The emulator build leaves it off, so the emulator tests also show the chip's own 512 KB is enough for what they do. How much is free on a real board, with WiFi running, isn't measured.
- **Size.** With the stack linked in, the hardware build was 518 KB (66% of the app partition free) and the emulator build 614 KB (60% free). With the transport node, web server and booth page added: 760 KB (51% free) and 912 KB (41% free). With WiFi, the card and LoRa the hardware build reached 1,406 KB, 94% of the stock 1.5 MB slot, so `partitions.csv` now gives the app 4 MB (66% free; the emulator build 76%), keeping NVS at the same offset. About 12 MB of flash is still unallocated. How much of that is the stack itself wasn't measured.

**Things the ESP-IDF component handles** (`components/microreticulum/CMakeLists.txt`):

- microReticulum's bundled TLSF allocator is renamed (`tlsf_rename.h`). Otherwise it collides with ESP-IDF's heap, or, if simply dropped, silently binds to ESP-IDF's TLSF, whose functions take different arguments.
- Defining `ESP32` to unlock Crypto's ESP32 code was tried and rejected. It changes `AES.h`'s class layout for Crypto but not for microReticulum, the kind of mismatch that corrupts memory quietly.
- C++ exceptions are on (`sdkconfig.defaults`): microReticulum throws on bad packets and keys.

**Where the identity's randomness comes from:** the ESP32's `esp_random()` is only truly random while the radio is on, or after `bootloader_random_enable()`, which must be off again before anything uses the radio. The box's identity is created once, at first boot, and lives forever, so `main/ident.c` makes it with that source on, before anything else starts. QEMU can't show this.

**Not done yet:** a filesystem in flash for the stack, a TCP server interface for WiFi clients, and anything on real hardware. The transport node and the booth are in (see *The booth and the transport node*). Upstream still lacks ratchets and Channel/Buffer. Mining costs on real hardware are the PR's estimates (announce stamp 5–7 min once per destination, each link request 12–30 s), not measurements.

## The booth and the transport node

`gw_node.cpp` runs Reticulum's transport node in one task, which owns the whole stack because microReticulum isn't thread-safe. The web server's task only queues work for it, and the node hands packets back through a queue in `visitors.c`.

- **One interface per visitor.** Each booth WebSocket becomes an interface of its own, the way Python's `TCPServerInterface` spawns one per client. Transport then sends a packet only to the visitor it's for, rather than to everyone at the booth. They're in gateway mode, so the box goes looking for paths its visitors ask about.
- **Announce replay.** RNS 1.6 passes on one announce per address per hour, so a visitor who walks up would usually see nobody. The node remembers the last 64 destinations it heard (up to 6 hours old). When a visitor connects, it calls the stack's own path-request answer for each one still in the path table, which resends the cached announce to that visitor alone. It skips destinations whose path has gone, because asking would send path requests out over every other interface, LoRa included.
- **One phone can't hold up the rest.** One web server serves every phone, one at a time, and ESP-IDF's defaults let a single phone stop it. `visitors.c` fixes three cases, each shown first on the firmware without it:
  - *Someone walks out of range with the page open.* Their connection still looks alive but takes nothing, and every packet for them held the server up. The status page took 14.9 s, and they were never let go. Now the first packet waits a quarter of a second at most, later ones are dropped, and after 10 s the box hangs up. The status page's worst was 0.24 s. With nothing being sent to them, TCP keepalive finds them after a minute and a half.
  - *A page going to a slow phone.* The server did nothing else meanwhile, and other tasks can leave it only six jobs. Of 64 packets sent to a visitor then, none had arrived after 8 s. Now the visitors' packets go out while the page waits.
  - *A full house.* With every connection in use the server closes the one idle longest, which was the visitor quietly waiting for a reply. Now visitors keep their place, and the connections browsers leave open after loading a page go first. It keeps 16 connections instead of 12.
  - *Throwing out the newcomer.* To clear a seat, ESP-IDF's server leaves itself a message, sometimes two, and by the second one the newcomer is sitting there. With three phones loading pages at once, 2 to 5 of every 600 got nothing. `CONFIG_HTTPD_QUEUE_WORK_BLOCKING` makes it clear the seat on the spot, and `visitors.c` hangs up without leaving messages either.
- **The uplink.** A TCP client that speaks Python RNS's `TCPInterface` framing (HDLC), reconnecting every 5 s. In the emulator this is how the box reaches a real Python RNS mesh: `sdkconfig.qemu` points it at `10.0.2.2:42420`, the PC as QEMU sees it. Off in the hardware build (`CONFIG_GW_UPLINK_HOST` empty).
- **The identity** is made once and kept in a flash partition of its own (`ident`). The settings partition is erased when it can't be read, so the box can still run, and that used to take the identity with it: everyone's paths through the box would have led nowhere. The `ident` partition is never erased. If it can't be read, the box runs on a temporary identity and says so on the console. Nothing else survives a reboot yet: the stack is given microStore's no-op filesystem and keeps its tables in RAM, so paths are relearned after a restart.
- **The page** is served gzipped from flash with an ETag, so a returning visitor gets a 304. Its scripts are good for a minute without asking again, because each of a phone's stamp workers loads three of them: loading the page and minting an address is 20 requests, where it was 44. Unknown URLs redirect to `/`, which is what phones need to show a captive portal. 128 KB of page is 46 KB gzipped, and the whole firmware grew from 614 KB to 912 KB with the node, the web server and the page (41% of the app partition still free).
- **The box's own destinations aren't announced yet** (probe, remote management): each announce stamp takes minutes to mine on this chip, and nothing needs them so far.

Two things learned on the way:

- **ESP-IDF 6 no longer calls a WebSocket URI's handler for the handshake.** Older examples rely on that call, with method GET, to notice a client arriving. Here it never comes, so the visitor was never opened. Arrivals now use `ws_post_handshake_cb` (`CONFIG_HTTPD_WS_POST_HANDSHAKE_CB_SUPPORT`).
- **`nanosleep` doesn't exist** in ESP-IDF 6.1.1's C library for this chip, and microReticulum's `OS::sleep()` calls it outside Arduino. The link failed once `Transport::start` came in. `gw_posix.c` provides it without touching the upstream sources.

Not done: persistence beyond the identity, per-visitor rate limits, and a TCP server interface for Sideband and MeshChat on the booth's WiFi.

## WiFi timeout optimizer

`gw_core/gw_optim.c` learns how long to keep the access point up after the last activity, separately for each situation: six 4-hour blocks of the day (or "clock unknown"), each with a good-battery and a low-battery band.

- **Method.** The "experts" approach to power management (Dhiman & Rosing, ICCAD 2006). Eight candidate timeouts, from 10 s to never, are the experts. Their weights follow Hedge (Freund & Schapire, 1997) with Fixed Share (Herbster & Warmuth, 1998), so the learner keeps up when a site changes, and it acts on the highest-weight timeout.
- **Fast learning.** Once the next activity arrives, the length of the gap tells exactly what every timeout would have cost, so the learner learns from all eight at once.
- **Size.** 628 bytes of state, with no floating-point work beyond a few `expf` calls per idle gap.
- **Fallback.** The preset is the break-even ("ski rental") timeout for the costs, T = (wake + miss) / on-power: the textbook answer when the costs are known and the traffic isn't. The preset stays in charge while a context has fewer than 10 gaps of data, and whenever the learner hasn't been at least 2% cheaper than the preset over the last ~100 gaps. Damaged saved state (bad CRC, impossible numbers) also brings the preset back. The learner keeps learning in the background so it can take over again.
- **The knob.** `miss_j` says how many joules a visitor finding WiFi off is "worth". That's a judgement call, not a measurement.

`../sim/optim_eval.py` replays 56 simulated days of traffic for five kinds of site through the C code. It compares fixed timeouts, the preset, the learner and two hindsight oracles, and writes [../sim/optim_report.md](../sim/optim_report.md). Its settings were tuned with `--tune` on separate training traces.

Results with the assumed energy costs (VERIFY on the board):

- **The break-even preset alone saves 24–40% over the first-guess 2 minutes**, at the miss settings where 2 minutes was far off.
- **The learner adds 13–18% over that preset when misses are cheap (10 J)**, closing 83–99% of the gap to the hindsight ceiling.
- **At 50–200 J the preset is already within about 1–2% of the ceiling.** The learner lands between −0.4% and +2.2% there, held in check by the guard.

### On the box: the relay profile

The access point is the box's biggest load. By Heltec's own figures the board takes 170 mA with it on and 75 mA with only LoRa listening, so a day with it always on is about 4.1 Ah, more than one 18650 holds. There are two profiles, picked when the firmware is built:

- **Gateway** (`build.py hw`): WiFi is always up, for mains power or a big panel.
- **Relay** (`build.py relay`): WiFi goes off when nobody uses the booth, and LoRa keeps listening. The booth button brings it back.

How relay decides (`gw_core/gw_relay.c`, run by `main/wifi.c`):

- **In use** means a visitor has the page open (their WebSocket), someone loads a page, or a phone joins. The connection checks a phone in a pocket sends all day don't count.
- **After the last use** it waits as long as the optimizer says, at first the break-even preset. `GW_WIFI_MISS_J` sets how much a visitor finding it off matters: the default of 50 J starts at 3 minutes, 10 J at 30 s, 200 J at 15 minutes.
- **After a press, or switching on,** it stays up for at least 3 minutes (`GW_WIFI_HOLD_S`), so there's time to find the network and open the page.
- **What it learns** is saved when the box is switched off, and otherwise every 6 hours at most, to spare the flash. The box has no clock yet, so it learns one pattern for the whole day rather than one per 4-hour block.
- **While WiFi is off a phone can't see the booth at all**, so a relay box needs a sign that says to press the button. The uplink goes over WiFi too, so a box with one should stay on gateway.

In both profiles the CPU runs at 160 MHz when there's work and 80 when there isn't, which by the ESP32-S3 datasheet takes an idle chip from 27.6 mA to 22.0. In the emulator it's at 80 MHz 83% of the time in the first 40 seconds, starting up included. Light sleep would save far more in relay, but the radio's interrupt line and the node are still polled 100 times a second; that's worth changing once there's a board to measure.

Not run on a board: QEMU has no WiFi, so there the emulated network goes deaf instead, and `esp_wifi_stop()` and `esp_wifi_start()` themselves are untested.

## A hardware question the emulator raised, answered

The carrier's expander holds the power on, so it has to keep its own supply when the ESP32 resets. Up to carrier rev B it ran from the GNSS port's switched 3.3 V, and the emulator showed what would happen if that rail dropped during a reset: the expander resets, the hold goes with it, and a watchdog reset during a shutdown cuts the power instead of finishing.

Heltec's V4.2 and V4.3 schematics show that it does drop. A 10k pull-up (R21) switches the rail off whenever GPIO34 isn't driven. So carrier rev C runs its chips from GNSS pin 6, which is always on, and the firmware no longer drives GPIO34. A reset during a shutdown now finishes it, which is tested.
## Stopping before the battery is too flat

Nothing in the hardware stops the box from running its cell down. With the switch on, the power is on, and the cell's protector only cuts in at 2.4 V. That would be a trap for a solar box. Below about 3.03 V the charger treats the cell as damaged and gives it only 100 mA for 30 minutes, and the box takes 75 to 170 mA from the same place. It could sit flat in full sun, day after day.

So `gw_lowbatt.c` stops first:

- **Below 3.20 V**, three readings in a row, it closes the network and the card, records why, and goes into deep sleep. Three readings, because a transmission can dip the voltage for a moment.
- **Every 10 minutes** (`GW_LOWBATT_SLEEP_S`) it wakes for about half a second and looks. It blinks the Battery light twice, so someone who has just switched it on can see what's wrong.
- **From 3.50 V** it starts again, and the boot is recorded as `low-battery`, not `unclean`. The gap between the two voltages stops a cell that springs back once the load is gone from starting the box over and over.
- **Asleep, everything it can switch off is off:** the radio and its front end, the lights, the card, and the power monitor's conversions. The power hold is released too, so the interior switch cuts the power directly.
- **On USB** it does nothing: the cell isn't being drained.

Stopping goes through a restart, so there's one way into deep sleep, from a fresh boot with nothing running. **Not verified without a board:** the sleep current, and that the frozen pins really keep the front end off. The 3.20 V and 3.50 V are chosen from the charger's datasheet and design.py, not measured on a cell.

## The booth's WiFi and captive portal

On the real board, `net.c` starts an open access point (`GW_WIFI_SSID`, default "Free Mesh Booth", channel 6, at most 8 phones) with no internet behind it. A phone finds the booth page three ways at once:

- DHCP hands out the box as the DNS server, and the page's URL in option 114 (RFC 8910), which newer phones use directly.
- The DNS (`gw_dns.c`, hand-written, about 60 lines) answers every A query with the box's own address. AAAA gets no answer, so phones fall back to IPv4.
- The phone's connectivity check (`connectivitycheck.gstatic.com`, `captive.apple.com` and the like) therefore lands on the box's web server, which redirects it to `/`, and the phone opens the page as a sign-in sheet.

`/status` reports the DNS's answer count and the number of phones connected. **Not verified without a board:** the access point itself, which phones honour option 114, and whether visitors can see each other's traffic: ESP-IDF has no client-isolation switch for its access point, so that needs checking with two phones.

## LoRa

The box joins a LoRa mesh the way an RNode on Python RNS does, so it hears RNodes and other boxes and they hear it. Two layers, both plain C in `gw_core` so the host tests build them:

- **`gw_rnode.c`, the air format** (from `RNode_Firmware`). A packet of up to 254 bytes is one frame behind a 1-byte header (a random sequence in the top nibble). A longer one, up to 508, is two frames carrying the same header with the split flag set. Receiving follows RNode's rules exactly, including what it does with a stray half or a new sequence mid-packet. RNode itself sends a third, header-only frame for a packet of exactly 508 bytes, an off-by-one in its split test; this one doesn't.
- **`gw_lora.c`, the modem.** Drives the SX1262 over a radio bus that the board supplies (SPI, BUSY, reset, DIO1, the front end). It sets the chip up as RNode does: its sync word, the preamble from RNode's 24 ms target, low data rate optimisation when symbols pass 16 ms, its PA and over-current settings, and Semtech's errata fixes. One of those matters: SetPacketParams quietly undoes the IQ fix, so it's reapplied after every call, and without it the radio never hears anything while its own transmissions still work. Listening is continuous. A send queues up to 4 packets and drops beyond that (Reticulum expects a radio to drop). Before talking it waits for the channel to be free, counting a preamble or header in progress as busy, plus a random backoff in RNode's slot size.

`gw_node.cpp` registers it as one more interface (full mode, MTU 508, bitrate from the settings, so Transport paces announces to the channel), and `/status` has a `lora` section: on, packets and frames each way, CRC errors, drops, timeouts, last RSSI and SNR.

**The radio is off until an operator sets a frequency** (`GW_LORA_FREQ_HZ`, default 0). The legal band, bandwidth and power depend on where the box stands, and the settings must match the mesh it joins. Spreading factor 8, 125 kHz, coding rate 4/5 are the defaults; the chip's own output defaults to 2 dBm, as RNode powers up, before the Heltec's amplifier.

**The Heltec V4's front end** changed between revisions: V4.2 has a GC1109, V4.3 a KCT8103L, and they're driven differently. `board_hw.c` powers it, reads which one it is from the enable pin, and drives it for receive and transmit as RNode_Firmware and Meshtastic do. Every pin is **VERIFY on a board**.

**The emulator's radio** is `sim/radio.py`: an SX1262 at command level (written from the datasheet: modes, registers, the buffer, IRQs, time on air, and the errata trap above) and the air between radios, where frames reach radios on the same frequency, spreading factor, bandwidth and sync word, and overlapping frames arrive as CRC errors. `RNodePeer` is another radio speaking RNode's format, written separately from `gw_rnode.c` so the two check each other. `MeshtasticPeer` puts Meshtastic packets on the air, its header written from Meshtastic's source separately from `gw_mesht.c`. The QEMU build talks to the model through the board tunnel and runs at SF7/250 kHz to keep tests quick.

Not verified without a board: the SPI wiring and front-end pins, range and signal quality, the TX power the antenna really sees, and the real chip's timing around BUSY.

## Noticing Meshtastic

Most LoRa radios in US towns run Meshtastic, which doesn't speak Reticulum ([../SITING.md](../SITING.md#a-reality-check-on-whos-on-the-air)). The box doesn't join that mesh, but it no longer acts as if it weren't there. Every so often the radio leaves Reticulum's channel for a Meshtastic preset's, listens, and comes back. It sends nothing there and decrypts nothing.

What it can read is the 16-byte header Meshtastic sends in the clear so relays can forward what they can't decrypt (`gw_mesht.h` lays it out, from the Meshtastic firmware's `RadioInterface.h`). That gives the sending node, its packet number, and how many hops the packet has come (`hop_start - hop_limit`; senders older than Meshtastic 2.3 leave it unknown). `gw_mesht.c` keeps the last 32 nodes heard, forgetting whoever was heard longest ago, with each one's fewest hops, last RSSI and SNR, and packet count. It tells a relayed copy of a packet from a new one by its sender and number, so a busy mesh isn't counted twice.

The air settings come from Meshtastic's source: sync word 0x2B (RadioLib writes it to the SX126x as `0x24 0xB4`, against Reticulum's `0x14 0x24`), a 16-symbol preamble, explicit header, CRC on, and low data rate optimisation from 16 ms symbols. The default channel is the US LongFast preset with a blank channel name: 250 kHz, SF11, 4/5, in slot 20 of 104 between 902 and 928 MHz, which is 906.875 MHz. The slot is Meshtastic's djb2 hash of the preset's name, computed here; the frequency matches Meshtastic's own documentation. Other presets and regions change all four settings, so they're Kconfig options (`GW_MESHT_FREQ_HZ`, `_BW_HZ`, `_SF`, `_CR`).

**What a visit costs.** While the radio is away it is deaf to Reticulum, and what Reticulum queues waits for it to come back (up to 4 packets, as always). The defaults are 30 s every 600 s (`GW_MESHT_LISTEN_S`, `GW_MESHT_EVERY_S`): deaf 30 of every 630 s, 4.8 %. The first visit is a minute after the radio starts. A visit starts only when no frame is arriving and nothing is waiting to go out; if Reticulum keeps the queue busy, it goes anyway once a whole period late. Coming back, the modem listens a while before talking, since traffic went on without it. `GW_MESHT_LISTEN_S` 0 turns visits off.

`/status` has a `meshtastic` section: whether visits are on, how many and for how long, packets, relayed copies, damaged frames, nodes remembered, nodes heard in the last hour and how many of those were in range directly, the strongest of them, and seconds since anything was heard (-1 for never). The serial log reports each visit.

Not verified: that RadioLib's mapping of 0x2B to `0x24 0xB4` is what a real Meshtastic node puts on the air (it's this project's reading of RadioLib, and the chip model only checks that both sides use the same registers), whether 30 s in 600 is enough to catch a quiet mesh, and anything on a real radio.

## The microSD card

`sd.c` handles carrier rev B's card: 1-bit SD mode on GPIO42/41/40 at 10 MHz (`GW_SD_FREQ_KHZ`), powered through the expander's P5, detected on P6, polled every second. A card that goes in is powered and mounted as FAT at `/sd`, and one that comes out is unmounted and powered off with its pins released, so nothing drives an unpowered card. Switch-off unmounts it before the box cuts its own power. A card that won't mount is reported and left alone until it's taken out: **it is never formatted**, because it may hold someone's data. `/status` reports whether a card is in, mounted, its size, free space and clock.

That's all it does. What the box keeps on a card, and how a stolen card stays harmless, is undecided (`../hardware/SD_CARD.md`), so nothing writes to it yet. Not verified without a board: signal quality over the GNSS cable at 10 MHz, and real cards' power-up times.

## License

GPL-3.0-or-later, `Copyright (C) 2026 Discover! Interactive`.
