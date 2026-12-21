// e2e.test.mjs - the booth client against a real Reticulum network: rnsd as the box, a stock LXMF user beyond it.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Starts booth/dev/mesh.sh in WSL (Python RNS 1.6 + LXMF) and drives the very
// modules the page uses, from Node. Skips if WSL or the Python isn't there.
// Set RNSGW_PY to the Python to use (default ~/mr/venv/bin/python in WSL).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { unhex } from "../web/rns/bytes.js";
import { BoothClient, Identity } from "../web/rns/client.js";
import * as C from "../web/rns/crypto.js";

const MESH = fileURLToPath(new URL("../dev/mesh.sh", import.meta.url));
const wslPath = (p) => p.replace(/^([A-Za-z]):/, (_, d) => `/mnt/${d.toLowerCase()}`).replace(/\\/g, "/");
const haveWsl = process.platform === "win32" ? spawnSync("wsl", ["-e", "true"]).status === 0 : true;
// WSL here doesn't forward its localhost to Windows, so the bridge listens on
// all interfaces and the test dials WSL's own address.
const HOST = process.platform === "win32" && haveWsl
  ? spawnSync("wsl", ["-e", "hostname", "-I"]).stdout.toString().trim().split(/\s+/)[0] : "127.0.0.1";

function startMesh(reply, port) {
  const args = [wslPath(MESH), "--reply", reply, "--port", String(port), "--bind", process.platform === "win32" ? "0.0.0.0" : "127.0.0.1", "--exit-with-stdin"];
  const env = process.env.RNSGW_PY ? `RNSGW_PY=${process.env.RNSGW_PY} ` : "";
  const proc = process.platform === "win32"
    ? spawn("wsl", ["-e", "bash", "-c", `${env}bash ${args.map((a) => `'${a}'`).join(" ")}`], { stdio: ["pipe", "pipe", "inherit"] })
    : spawn("bash", args, { stdio: ["pipe", "pipe", "inherit"] });
  const events = [];
  const watchers = [];
  let buf = "";
  proc.stdout.on("data", (d) => {
    buf += d.toString();
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      const ev = line.startsWith("READY ") ? { event: "READY", address: line.slice(6) } : (() => { try { return JSON.parse(line); } catch { return null; } })();
      if (!ev) continue;
      events.push(ev);
      for (const w of [...watchers]) if (w.pred(ev)) { watchers.splice(watchers.indexOf(w), 1); w.resolve(ev); }
    }
  });
  return {
    events,
    waitFor(pred, ms, what) {
      const hit = events.find(pred);
      if (hit) return Promise.resolve(hit);
      return new Promise((resolve, reject) => {
        const w = { pred, resolve: (ev) => { clearTimeout(timer); resolve(ev); } };
        watchers.push(w);
        const timer = setTimeout(() => reject(new Error(`timed out waiting for ${what}; peer said: ${JSON.stringify(events)}`)), ms);
      });
    },
    stop() { proc.stdin.end(); setTimeout(() => proc.kill(), 3000).unref(); },
  };
}

// A timer left running keeps Node alive after the last test, for up to its full length.
const within = (p, ms, what) => {
  let timer;
  const late = new Promise((_, rej) => { timer = setTimeout(() => rej(new Error("timed out: " + what)), ms); });
  return Promise.race([p, late]).finally(() => clearTimeout(timer));
};
const nextMessage = (client, pred) => new Promise((resolve) => {
  const f = (e) => { if (pred(e.detail)) { client.removeEventListener("message", f); resolve(e.detail); } };
  client.addEventListener("message", f);
});

async function exchange(reply, port, backend) {
  await C.init(backend);
  // Mine our stamp before the mesh starts, so the visitor walks up the moment
  // it's ready. Mined afterwards, the random time it takes hid a race: the
  // peer has a stamp to mine too, and called itself ready before it had.
  const client = new BoothClient(await Identity.generate(), { displayName: "Booth Tester" });
  const t0 = Date.now();
  await client.prepareStamp();
  const stampSeconds = (Date.now() - t0) / 1000;
  const mesh = startMesh(reply, port);
  try {
    const ready = await mesh.waitFor((e) => e.event === "READY", 120000, "the mesh to start and the peer to announce");
    await within(client.connect(`ws://${HOST}:${port}/ws`), 10000, "connecting");
    await client.announce();
    // As the page does: give the announce a head start on the first message,
    // or the peer gets the message before it knows our key
    await new Promise((r) => setTimeout(r, 3000));

    // The bridge, like the box should, replayed the peer's announce on connect...
    assert.ok(client.paths.has(ready.address), "the box replayed the peer's announce to a new visitor");
    // ...but forget it, so sending has to ask the network for a path
    client.paths.delete(ready.address);
    const text = `hello from the booth (${reply})`;
    const incoming = nextMessage(client, (m) => m.content === "echo: " + text);
    const sent = await within(client.sendMessage(unhex(ready.address), text), 40000, "path + send");
    const got = await mesh.waitFor((e) => e.event === "message", 30000, "the peer to get it");
    assert.equal(await within(sent.delivered, 30000, "the peer's proof"), true);
    assert.equal(got.content, text);
    assert.equal(got.method, "opportunistic");
    assert.equal(got.signature_validated, true, "the peer accepted our stamped announce and verified us");

    const echo = await within(incoming, 60000, "the reply");
    assert.equal(echo.verified, true);
    assert.equal(echo.sourceName, "Mesh Echo");
    assert.equal(echo.method, reply === "direct" ? "link" : "packet");
    await mesh.waitFor((e) => e.event === "reply_delivered", 30000, "the peer to see our proof");
    return { stampSeconds, path: client.paths.get(ready.address) };
  } finally {
    client.close();
    mesh.stop();
  }
}

// "javascript" is what the box's plain-HTTP page uses; "webcrypto" is a secure origin.
test("over a link, as Sideband replies [javascript crypto, as on the box]",
     { skip: !haveWsl && "no WSL", timeout: 240000 }, async () => {
  const r = await exchange("direct", 18080, "javascript");
  assert.equal(r.path.hops, 2, "the peer is beyond the box");
  console.log(`  announce stamp mined in ${r.stampSeconds.toFixed(1)} s on one thread`);
});

test("as single packets [javascript crypto, as on the box]",
     { skip: !haveWsl && "no WSL", timeout: 240000 }, async () => {
  await exchange("opportunistic", 18090, "javascript");
});

test("over a link, as Sideband replies [webcrypto]",
     { skip: !haveWsl && "no WSL", timeout: 240000 }, async () => {
  await exchange("direct", 18100, "webcrypto");
});
