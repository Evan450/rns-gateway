# Where the boxes go

Status: **developed proposal**, 2026-12-09. Nothing here is decided; the user chooses. This replaces the original idea of boxes on poles around town.

## Why not poles around town

The user found that putting a box beside a sidewalk costs about $500 to start, whatever the box is for. That's right, and it's worse than the fee:

- **The strip beside a sidewalk is public right-of-way**, usually even when a homeowner mows it. Anything placed there needs the city's permission. A box on its own pole is an "encroachment" or, because it's a radio, a "small wireless facility".
- **The fees are set for phone companies.** The FCC's 2018 small-cell order treats as reasonable $500 per application (up to five devices), $1,000 for each new pole, and about $270 a year per device for using the right-of-way. Cities can charge more if they can justify it. Plain encroachment permits run in the same range, for example $577 to $766 in one California city.
- **The city usually wants insurance.** A certificate naming the city as an additional insured, often $0.5–1 million of cover, kept up for as long as the box stands. That's a yearly bill, not a one-off.
- **Utility and traffic poles are worse.** They belong to the utility or the city, and attaching anything takes a pole-attachment agreement.

None of that changes because the box is free, public, off-grid or on its own pole. For a project with no income, public right-of-way is out.

## The plan instead: other people's property, with their say-so

Every working community mesh found so far does the same thing: nodes go on private property whose owner has agreed. The Arizona Meshtastic community has a "host a node" page for property owners. NYC Mesh and Sudo Mesh put radios on volunteers' roofs. Private property needs no right-of-way permit. What it needs is the owner's yes, and for renters the landlord's too.

That also answers the worry that nobody would use a box except as a dumb relay. A box beside a sidewalk is somewhere people pass. A box in a café, a library or a community room is somewhere people sit down, have time, and may already have a reason to message someone.

In order, cheapest and most certain first:

1. **Node 0 at home.** The highest spot the user has: a roof, an attic, or an upstairs window. It costs nothing and needs nobody's permission. It proves range, battery life and the firmware on real hardware, and every later box needs something to talk to.
2. **Friends', family's and neighbours' places with height.** A second-storey window or a roof line two or three streets away. It turns one box into a mesh, and those hosts already trust the user.
3. **Hosts where people linger:**
   - cafés and small businesses;
   - public libraries;
   - places of worship and community centres;
   - makerspaces;
   - ham radio clubs, which often already have tower sites with permission in place, and members who know RF.

   Each of these is a booth that gets visitors as well as a relay. A library or a club decides for itself; no city permit is involved when the box sits on or in their building.
4. **Pop-up booths at events** where the organiser agrees: preparedness fairs, ham fests, markets, festivals, campgrounds. Battery and solar make the box portable already. Nothing is left standing, so it needs no permit beyond the organiser's.

**Not:** sidewalks and the strip beside them, parks, utility poles, or public land of any kind, unless the body that owns it says yes in writing.

## What a host is promised

A one-page host agreement, written for owners rather than lawyers, modelled on what the Arizona community promises:

- **It's a radio and a WiFi hotspot with no internet.** It never connects to the host's network unless they ask.
- **No drilling or permanent changes** unless the host asks. It clamps to a railing or post, or stands on a sill.
- **The host can unplug it or ask for it to be removed** at any time, and gets the phone number of who to call.
- **What it draws:** a phone charger's worth of USB power at most, if the host offers power (the real figure is a measurement for node 0), or nothing from the host if it runs on its own panel.
- **The public notice the booth already shows**: the operator can't read messages and isn't responsible for misuse. The host isn't either.
- **A record kept by the operator**, as the Sudo Mesh install guide suggests: the site, the owner's contact, and when it went up.

It's deliberately not a contract with liability clauses, in the same spirit as the booth's notice not being a click-through. If a business or a library asks for insurance, that's the point to stop and think, not a reason to buy cover by default.

## What this changes in the hardware

The design assumed one outdoor box on its own pole. Hosted sites are mostly the other way round:

| Was | Now | Change |
|---|---|---|
| Own pole, hose clamps | A host's railing, fence post, balcony or wall | **Designed, 2026-12-09:** every box now has the same mount socket on its back ([hardware/mounts/](hardware/mounts/README.md)), and the attachment is what changes: a pole clamp for posts and railings, a wall plate for a wall or fence board, a sill stand for a windowsill. A host who moves a box swaps the attachment. Nothing printed yet. |
| Solar first | Host's USB power first, solar where there's none | The Heltec runs from USB and its own charger keeps the cell topped up, so a host-powered box can skip the panel and its mount. That charger has **no temperature check** (the carrier's solar charger does, but it isn't used without a panel), so a USB-powered box belongs out of direct sun. |
| Always outdoors | Often **indoors, at a window** | The printed case is enough indoors. The antenna wants to be close to the glass. **Low-E coated glass blocks a lot of radio**, so a window site needs a range test (VERIFY). The booth's WiFi reaches less far outside through a window. |
| One design | Outdoor host box and indoor window box | Same boards. **Designed, 2026-12-09:** [hardware/indoor/](hardware/indoor/README.md), 2.5 mm walls, no gasket, hinge, latches, gland or bumpers, a USB lead in through the bottom, and a printed sill stand on the shared mount socket. Nothing printed yet. |

## A reality check on who's on the air

The box speaks **Reticulum** in RNode's air format. Most people running LoRa radios in US towns today run **Meshtastic**, a different protocol on the same band. The two don't hear each other as messages. So, for now:

- A box's LoRa neighbours are other Reticulum boxes and RNodes, which means mostly the user's own until others join.
- The booth's WiFi visitors don't depend on that: they reach whoever the box can reach, including the wider Reticulum network over the uplink where a host offers internet. Today that uplink is off in the hardware build.
- The box can at least tell a Meshtastic mesh is there. Since 2026-12-09 its radio visits Meshtastic's default channel now and then, listen-only, and counts the nodes it hears and how far off they are ([firmware/README.md](firmware/README.md#noticing-meshtastic)). Before picking a site, that count says how busy the local Meshtastic mesh is.
- Bridging to Meshtastic would bring every local Meshtastic user into reach. It's a large piece of work with its own design questions, and it's only noted here as a lead.

That's another reason to start with node 0 and a few friends' sites: the mesh is ours to grow, not one to plug into.

## Not legal advice

Rules differ by city, county and HOA, and this page is a survey, not a ruling. Before a site goes up, check the city's own right-of-way and sign rules, any HOA or lease, and keep the radio within the band and power limits for the region (`GW_LORA_FREQ_HZ` and `GW_LORA_TX_DBM` stay the operator's job).

## Sources

- FCC 2018 small-cell order, fee safe harbours: [Davis Wright Tremaine summary](https://dwt.com/insights/2018/10/fcc-releases-wireless-infrastructure-deployment-de), [Federal Register text](https://www.govinfo.gov/content/pkg/FR-2018-10-15/pdf/2018-22234.pdf), [NACo](https://www.naco.org/articles/fcc-curtails-local-authority-vote-speed-5g-deployment).
- Encroachment permits and insurance: [Portland right-of-way insurance](https://www.portland.gov/transportation/permitting/row-insurance), [Minneapolis encroachment permits](https://www.minneapolismn.gov/business-services/licenses-permits-inspections/streets-sidewalks-utilities/city-property-row/encroachment-permit/), [San Bruno permits](https://sanbruno.ca.gov/383/Permits), [Richmond guidelines](https://www.rva.gov/sites/default/files/2026-03/Guidelines%20for%20Initiating%20an%20Encroachment%20Approval%20Process%202023-07-13%20FINAL.pdf).
- Community hosting practice: [Arizona Meshtastic "host a node"](https://azmsh.net/docs/host-a-node.html), [Sudo Mesh mounting guide](https://github.com/sudomesh/mounting), [Sudo Room install notes](https://sudoroom.org/wiki/Mesh/Install), [Hackaday: Meshtastic, a tale of two cities](https://hackaday.com/2025/10/09/meshtastic-a-tale-of-two-cities).
