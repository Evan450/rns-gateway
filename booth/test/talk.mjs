// talk.mjs - one booth visitor, from the command line: join a box, message a peer, wait for the echo.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Drives the very modules the page uses. sim/test_booth.py runs it against the
// real firmware in QEMU; it works against any box with a booth WebSocket.
//
//   node talk.mjs --ws ws://127.0.0.1:8080/ws --peer <hex address> [--backend javascript|webcrypto]
//                 [--expect-replay] [--reply-method link|packet]
//
// Prints one JSON object per line as things happen, then {"event": "done"}.
// Exits 0 only if every step worked.
import { parseArgs } from "node:util";
import { unhex } from "../web/rns/bytes.js";
import { BoothClient, Identity } from "../web/rns/client.js";
import * as C from "../web/rns/crypto.js";

const { values: a } = parseArgs({
  options: {
    ws: { type: "string" },
    peer: { type: "string" },
    backend: { type: "string", default: "javascript" },
    "expect-replay": { type: "boolean", default: false },
    "reply-method": { type: "string", default: "link" },
  },
});
const say = (o) => console.log(JSON.stringify(o));
const within = (p, ms, what) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error("timed out: " + what)), ms))]);

async function main() {
  await C.init(a.backend);
  const client = new BoothClient(await Identity.generate(), { displayName: "Booth Tester" });
  try {
    const t0 = Date.now();
    await client.prepareStamp();
    say({ event: "stamp", seconds: (Date.now() - t0) / 1000 });
    await within(client.connect(a.ws), 10000, "connecting");
    say({ event: "connected" });
    await client.announce();
    // As the page does: give the announce a head start on the first message
    await new Promise((r) => setTimeout(r, 3000));

    const known = client.paths.get(a.peer);
    say({ event: "replay", heard: !!known, hops: known?.hops ?? null });
    if (a["expect-replay"] && !known) throw new Error("the box didn't replay the peer's announce");
    // Forget it either way, so the path-request route is exercised too
    client.paths.delete(a.peer);

    const text = "hello from the booth, via the firmware";
    const incoming = new Promise((resolve) => {
      client.addEventListener("message", (e) => { if (e.detail.content === "echo: " + text) resolve(e.detail); });
    });
    const sent = await within(client.sendMessage(unhex(a.peer), text), 60000, "path + send");
    const p = client.paths.get(a.peer);
    say({ event: "sent", hops: p?.hops ?? null });
    const delivered = await within(sent.delivered, 60000, "the peer's proof");
    say({ event: "delivered", ok: delivered });
    if (delivered !== true) throw new Error("no delivery proof");
    const echo = await within(incoming, 90000, "the reply");
    say({ event: "echo", verified: echo.verified, from: echo.sourceName, method: echo.method });
    if (!echo.verified || echo.method !== a["reply-method"]) throw new Error("the echo wasn't verified, or came the wrong way");
    // Linger so our proof of the echo goes out before the socket closes
    await new Promise((r) => setTimeout(r, 2000));
    say({ event: "done" });
    return 0;
  } finally {
    client.close();
  }
}

main().then((code) => process.exit(code), (e) => { say({ event: "error", reason: String(e?.message ?? e) }); process.exit(1); });
