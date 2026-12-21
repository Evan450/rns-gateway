# microSD card: what it could be for

The user suggested an optional microSD slot on 2026-12-09 and asked to keep it out of the boards and cases until the idea was fleshed out. This page does the fleshing out: what a card would be good for beyond a power-safe message queue and logs, what it costs, and what would have to be true before it goes in. Later the same day the user asked for the card to be hooked up, so the socket is now on carrier rev B and the firmware mounts a card (see *What it costs in hardware*). What it's *used for* is still **Exploratory**: nothing is stored on a card yet.

## First, what the box already has

The pick, the Heltec V4.3 (R2), has 16 MB of flash. The firmware's partition table (`firmware/partitions.csv`) gives the program 4 MB (it uses about 1.4 MB) and settings a few KB. **About 12 MB is unused.** Even with a second 4 MB program slot for over-the-air updates, about 8 MB would still be free for a crash-safe file system (littlefs).

That changes what a card is *for*. LXMF messages are small: one fits in a single packet up to about 300 bytes, and a long one is a few KB. Ten megabytes holds thousands of them. So a card's real value isn't a bigger message queue. It's **bulk content and things an operator can swap by hand**, which flash can't do.

## What a card could do

Ordered by value for effort. The first group is cheap and low-risk. The last needs the most work.

### Cheap, low risk

1. **A setup card.** Put a `booth.txt` on a card: radio region and frequency, booth name, notice wording, WiFi name, what telemetry to keep. The box reads it at boot, applies it, and renames it to `booth.applied` so it isn't applied twice. Nobody needs a laptop, an app or a serial cable to set up a box. **No keys on the card, ever:** the box makes its own identity.
2. **Firmware updates and a known-good fallback.** The card carries a new firmware image, or a "last known good" one to fall back on after a bad update. This only stays safe if the box **checks a signature** before installing anything. Otherwise anyone with a card and a screwdriver can install their own firmware. ESP32-S3 Secure Boot v2 does that check in hardware.
3. **Crash dumps.** ESP-IDF can save a core dump after a crash. On a card there's room for many, so a box on a pole can be diagnosed after the fact.

### Fits the "public phone booth / BBS" idea

4. **A bulletin board that survives power cuts.** The user plans booths as free public phone booths or a public BBS. Posts would be kept on the card and readable two ways:
   - from the booth page, by WiFi visitors;
   - from the mesh, as **NomadNet pages**, which LoRa users read in NomadNet or MeshChat.

   microReticulum already does what serving pages needs: links, requests and responses, and resources for anything bigger than a packet. All four pass against Python RNS in `firmware/test/interop`. Posts are public by nature, so **there's nothing secret to steal**. The open question is moderation: who removes a bad post, and how.
5. **An offline library for visitors.** First aid, a local map, trail or park information, emergency numbers, community notices. Most useful where there's no signal, which is exactly where a booth would be. The operator updates it by swapping the card. Over WiFi this is quick. Over LoRa it's slow: at roughly 1 kbit/s, a 50 KB page takes about 7 minutes of airtime. So the mesh side should offer only small pages.
6. **A bigger, translated booth page.** Images, more themes, other languages, served from the card. The copy in flash stays as the fallback when there's no card.

### Most value, most work

7. **A real LXMF propagation node.** This is store-and-forward done properly. The box holds messages for people who are offline, delivers them when they reappear, and syncs with other propagation nodes. A booth visitor could leave, come back the next day and pick up replies. Python's `lxmd` defaults to 500 MB of storage and keeps messages for 30 days, which is card territory. The catch: microReticulum has **no LXMF at all**, so this means writing LXMF propagation in C++ and testing it against Python. That's a project of its own.
8. **Carrying messages between disconnected meshes ("sneakernet").** Two meshes that can't reach each other by radio swap a card by hand. The messages on it are encrypted end to end, so whoever carries it can't read them. This only makes sense once item 7 exists.

### Research data, if it's kept clean

9. **Long power history.** Months of solar, battery and temperature readings, plus the WiFi optimizer's record. That's how the "measured power management" claim gets real numbers, and how the optimizer's assumed costs get replaced with measured ones.
10. **Radio survey for siting.** How well the box hears the mesh over time, to judge antenna placement. **Counts and signal strengths only, with no addresses.** A log of who was heard when is a map of other people.

### Things a card should never hold

- The box's identity keys, or any visitor's.
- Packet captures.
- Anything linking addresses to times: who talked to whom, when. That includes "debug" logs.

## The theft question, answered properly

The user's worry is the right one: a card in a box on a pole can be stolen. There are four layers of defence, and the first one carries most of the weight.

1. **Keep less.** Public content (the board, the library) has nothing to steal. Messages are already encrypted end to end, so the leak is their metadata (recipient, time, size). Delete delivered messages promptly and expire the rest. Logs carry counters, not addresses.
2. **Encrypt what's private with a key that never leaves the chip.** For example, a key derived from the ESP32-S3's eFuse key through its HMAC peripheral. A stolen card on its own is then just noise.
3. **If the whole box is stolen:** that only holds if flash encryption and Secure Boot are on. Both are one-way eFuse settings, burned once per chip, and that's a provisioning decision to make deliberately, not by accident.
4. **Physical.** The slot goes inside the case, never on the outside. The Pelican 1060 takes a padlock. A lid switch that wipes the key on opening is possible, but probably overkill.

## What it costs in hardware

- **Pins: solved in rev B, without soldering.** The no-solder rule means the Heltec connects only through its battery socket and its GNSS port, and in rev A every GNSS-port pin was used. A card in SD mode needs 3 pins (clock, command, one data line), plus power switching and card detect. Three ways were on the table:
  - **An I2C-to-SPI bridge** (such as the SC18IS602B) on the existing bus. No new pins, but slow: tens of KB/s.
  - **Native SD on the carrier.** Rev B swaps the 4-bit PCA9536 for an 8-bit TCA9534 and moves charge-off and the charger's two status lines onto it. That frees GPIO40, 41 and 42 on the GNSS port for the card, and the expander's spare pins switch its power and read its detect switch. About 1 MB/s at 10 MHz. **This is what was built.** It's on the same board as the bridge would have been, so the bridge has no advantage left.
  - **A soldered add-on** on the Heltec's pin headers. Not needed.
  - The ESP32-S3 routes its SD controller to any pins, which is what makes the second option work.
- **Power.** A card idles at anywhere from a few hundred µA to a few mA depending on the brand, and draws tens of mA writing. On solar, put it behind a load switch and power it only when it's in use. Measure the actual card before believing any figure.
- **Cold and wear.** It has to be an industrial or high-endurance card rated for the site's winter (−25 °C or −40 °C). Consumer cards are rated 0–70 °C.
- **Power loss.** FAT, the usual card format, isn't crash-safe. The interior switch's clean shutdown covers planned power-offs, and the low-battery stop (`gw_lowbatt.h`) unmounts the card before a dying battery cuts the power. For anything still exposed, use littlefs on the card (esp_littlefs has an SD option, VERIFY), or only append and never rewrite.

## Where this leaves it

Without a card, flash already covers a power-safe message queue, settings and short logs. A card earns its place through items 1–6: setup, updates, the bulletin board and the library. Those are bulk or swappable data, and mostly public. The propagation node (7) is the biggest prize, but it's software first, and it needs LXMF in C++ whether or not there's a card.

**Decisions this needs from the user:** which of 1–10 matter, and with them how far to go on the theft question. The hookup is done: carrier rev B has the socket, and the firmware powers, mounts and unmounts a card, never formats one, and stores nothing on it until those decisions are made.
