The booth: the web page the box serves to anyone on its WiFi, a complete Reticulum + LXMF client that runs in the phone's browser, with no app and no account.

Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.

## What it does

A visitor's browser makes its own Reticulum identity, announces it as an LXMF address (stamped, so Python RNS 1.6 and Sideband accept it), finds paths to people on the mesh, and sends and receives end-to-end encrypted LXMF messages. The box only carries raw packets: each WebSocket is one more interface on its transport node, one packet per binary frame. It never sees a private key or a plaintext message.

Messages arrive either way a real LXMF client sends them: as single opportunistic packets, or over a link (Sideband's default for replies), which the booth accepts as the responder.

## The page

`web/index.html`, `style.css`, `app.js`, `mesht.js` and `icon.svg`: 56 KB, or 120 KB with the protocol modules (42 KB gzipped). No build step, and nothing fetched from the internet (the box has none).

- **Welcome.** A visitor picks a display name (or stays Anonymous) and decides whether to be kept on this phone. Their address starts minting the moment the page opens, with a progress ring, so it's usually ready by the time they've typed a name.
- **Home.** Conversations, newest first, with unread counts, and "Heard on the mesh": every LXMF address the box has heard announce, with a signal-bar hop count ("right by the booth", "3 hops from the booth"). "Message an address" takes any 32-character address, with or without spaces.
- **Meshtastic nearby.** Below the people heard, when the box is listening for Meshtastic ([../firmware/README.md](../firmware/README.md#noticing-meshtastic)): how many Meshtastic radios it heard in the last hour and how many are in reach of the booth, with a plain note that they're on a different kind of mesh and can't get messages from here. Before any are heard it says the booth is listening; after an hour of silence, when the last one was. It comes from the box's `/status`, asked at load and then at most every 5 minutes while the page is on screen, because each request flashes the box's activity light. The dev bridge has no `/status`, so there the section stays hidden. `mesht.js` writes the sentence and `test/mesht.test.mjs` checks it.
- **Chat.** Bubbles with day separators. A message shows what it's waiting on ("Looking for a route…", "Doing the proof of work they ask for…"), then one tick when it's sent and two teal ticks when the recipient's proof comes back. After 90 s with no proof it says "sent, no receipt yet". A failure says why and offers Try again. A byte counter appears near the 287-byte limit. Incoming messages from someone whose announce hasn't been heard are marked "sender not verified yet".
- **You.** The visitor's address (tap to copy, with a fallback because the clipboard API needs HTTPS), rename, the keep switch, and "Start over as someone new".
- **Looks.** Night-radio dark by default, and warm paper in daylight, following the phone's setting, because the booth stands outdoors. Two-pane layout on wide screens. Avatars take two hues from the address. Animations respect reduced-motion settings.
- **Privacy.** Nothing is stored unless the visitor turns on "Remember me". Then the identity, its stamp, the name and the last 200 messages per conversation go into that browser's localStorage, so a returning visitor skips minting. All text from the mesh goes into the page as text, never as HTML.
- **Optional `booth.json`.** `{"name": ..., "tagline": ..., "notice": ...}` renames the booth and rewords its notice. Without it, the page says "Mesh Booth".
- **A public-resource notice, not an agreement.** The welcome screen and the "you" sheet both say the booth is public, that messages come from the people who send them, and that whoever runs the booth can't read them and isn't responsible for how people use it. Nobody has to accept anything to get in. The wording is the operator's to set and check (`notice` in `booth.json`). A click-through agreement can be added later if one is wanted.

## What the box does for the page

Learned by running the page against Python RNS. All three are now in the firmware (`firmware/main/net.c` and `firmware/components/microreticulum/gw_node.cpp`), and `sim/test_booth.py` checks them on the emulated chip:

- **It replays recent announces to each new visitor.** RNS 1.6 transport nodes pass on one announce per address per hour (`DEFAULT_AR_TARGET` 3600 s, 5 extra allowed). Without a replay, someone who walks up sees nobody until people happen to announce again. The firmware remembers the last 64 destinations it heard, up to 6 hours old. When a visitor connects, it answers for each one still in its path table as if the visitor had sent a path request, so the stack resends the cached announce. `dev/bridge.py` does the same for the stand-in box.
- **It serves `.js` as `text/javascript`.** Module scripts and workers refuse anything else.
- **It redirects unknown URLs to `/`**, which makes phones show the page as a captive portal. A redirect rather than `index.html` itself, so the page's relative links still resolve from the root.

The page keeps its own announces under that rate: on joining, reconnecting and renaming, plus every 2 hours. It waits 3 s after its first announce before sending, so the announce reaches the recipient first and the first message verifies.

## Layout

- `web/`: the page (above).
- `web/rns/`: the protocol, as plain ES modules with no dependencies and no build step.
  - `crypto.js` picks a backend. Browsers only expose WebCrypto on HTTPS or localhost, and the box serves plain HTTP, so **on the real box the pure-JS backend in `purecrypto.js` does all the cryptography**. WebCrypto is used wherever the origin allows it.
  - `purecrypto.js`: X25519, Ed25519, SHA-512, AES-256-CBC, HMAC and HKDF written from the RFCs. About 5 ms per signature and 3 ms per key agreement on a desktop.
  - `stamps.js`, `stamp-worker.js`, `sha256-simd.js` and `sha256.js`: stamp mining.
    - *The big one.* A visitor can't message anyone until their announce has a cost-25 stamp, 33 million tries on average. Mining starts at page load, because the stamp doesn't depend on the display name, and spreads over Web Workers, one per core.
    - *Four tries at a time.* `sha256-simd.js` writes a WebAssembly function for the stamp at hand, with everything that doesn't change from try to try worked out beforehand. On one desktop thread that's 18 million tries a second against 3.1 million for the plain JavaScript in `sha256.js`: 1.9 s on average for the big stamp instead of 10.7 s. In Chromium on a 20-core PC with 8 workers, six of them took 0.12–0.83 s. Not timed on a phone yet. Browsers without WebAssembly vectors (Safari before 16.4) use the JavaScript.
    - *The small ones* (paths, links, most messages) take milliseconds, so they run on the page's own thread. A worker costs the box three requests, and eight of them for every small stamp was more than loading the page.
  - `packet.js`, `announce.js`, `identity.js`, `link.js`, `lxmf.js`, `msgpack.js`, `bytes.js`: the wire formats.
  - `client.js`: `BoothClient`, which ties it together and emits `peer`, `message`, `status` and `refused` events.
- `dev/`: tools to run the booth without the hardware.
  - `bridge.py` plays the box. It serves `web/` and pipes each WebSocket into an rnsd as an HDLC-framed TCP connection. Standard library only.
  - `mesh.sh` starts a whole little network in WSL: an rnsd as the box's transport node, the bridge, and `mesh_peer.py`, a Python LXMF user ("Mesh Echo") who answers every message. Like a real client, the peer announces at start and then hourly. When a message arrives before its sender's announce, the peer asks the network for the sender's path and then replies.
  - `vectors.py` writes `test/vectors.json` from real RNS 1.6.2 and LXMF 1.3.2.
- `test/`: `node --test` suites.

## Testing

```
node --test test/core.test.mjs test/purecrypto.test.mjs test/mesht.test.mjs
node --test --test-concurrency=1 test/e2e.test.mjs
```

Name the files: on Windows, `node --test test/` fails without running anything.

- `core.test.mjs` checks every format and primitive against the vectors from Python RNS. The crypto-dependent tests run twice, once per backend. The fast stamp miner has to find exactly the stamps plain SHA-256 finds, at every material length up to 130 bytes.
- `bench_mine.mjs` isn't a test: `node test/bench_mine.mjs` prints both miners' speed.
- `mesht.test.mjs` checks the Meshtastic line for every state the box can report, and for odd numbers.
- `purecrypto.test.mjs` checks the pure-JS crypto against the RFC 7748 and RFC 8032 vectors and against Node's OpenSSL on random inputs.
- `e2e.test.mjs` needs WSL with RNS and LXMF in `~/mr/venv`. It starts `mesh.sh`, has a booth client message the Python peer through the transport node, and waits for the verified echo, both over a link and as single packets, and with each crypto backend. About two minutes.

- **On the real firmware:** `sim/test_booth.py` (run with the other emulator tests, `py -3.13 -m pytest sim`) boots the firmware in QEMU and puts it where the stand-in box was. It checks the page comes from flash, then runs `test/talk.mjs`, a one-visitor command-line client built on the page's modules: join, get Mesh Echo replayed, message it, and wait for the verified echo over a link. `mesh.sh --box-port N` is the mode it uses: no bridge, and rnsd waits for the firmware's uplink.

To try the page by hand, run `bash dev/mesh.sh --bind 0.0.0.0` in WSL and open the bridge's address. This WSL doesn't forward its localhost to Windows, so use WSL's own IP address (`wsl hostname -I`). That's also the realistic case: a non-localhost HTTP page, where the browser gives no WebCrypto and the page uses its own JavaScript crypto, as on the box. On a localhost or HTTPS origin, add `?crypto=javascript` to force the same path.

Use a port other than 18080, 18090 and 18100 for this: the end-to-end tests use them, and the box takes the port plus 100 and 101. For debugging the box, `BOOTH_RNS_LOGLEVEL=7` logs everything to `rnsd.log`, and `kill -ABRT` on its rnsd writes every thread's stack there. `kill -USR1` on the mesh peer does the same for the peer, into `/tmp/mesh_peer_<pid>.stacks`.

## Limits (v1)

- **No resources.** Messages too big for one packet arrive from LXMF as resources. The booth refuses them, and the sender sees the transfer fail. Messages the booth sends are capped at one packet (287 bytes of content).
- **No ratchets on the booth's side.** The booth encrypts to a peer's announced ratchet, but doesn't announce one of its own. A visit is short and the identity is thrown away at the end by default, which buys most of the same forward secrecy.
- **Timing.** The pure-JS curve arithmetic uses BigInt and isn't constant-time. Exploiting that means measuring the visitor's own phone while it signs.
