// core.test.mjs - the booth's Reticulum primitives against known answers from Python RNS.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
// Run: node --test booth/test   (vectors.json comes from booth/dev/vectors.py)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { hex, unhex, utf8 } from "../web/rns/bytes.js";
import * as C from "../web/rns/crypto.js";
import { pack, unpack } from "../web/rns/msgpack.js";
import { Identity, nameHash, destinationHash, plainDestinationHash } from "../web/rns/identity.js";
import * as P from "../web/rns/packet.js";
import { readAnnounce } from "../web/rns/announce.js";
import { TAB, targetFromCost, targetWords, stampValid, mine, PR_COST, LR_COST, DESTINATION_VALUE } from "../web/rns/stamps.js";
import { sha256, StampMiner } from "../web/rns/sha256.js";
import { SimdMiner, newMiner } from "../web/rns/sha256-simd.js";

const V = JSON.parse(readFileSync(new URL("./vectors.json", import.meta.url)));

test("vectors come from RNS 1.6", () => assert.match(V.rns_version, /^1\.6\./));

test("WebCrypto has X25519 and Ed25519 here", async () => assert.equal(await C.init(), "webcrypto"));

test("all 256 cost mantissas match Python's table", () => {
  assert.equal(TAB.length, V.tab.length);
  V.tab.forEach((x, i) => assert.equal(TAB[i], BigInt(x), `entry ${i}`));
});

test("cost targets match Python", () => {
  for (const [cost, t] of Object.entries(V.targets))
    assert.equal(targetFromCost(Number(cost)).toString(16).padStart(64, "0"), t, `cost ${cost}`);
});

test("stamps Python mined are valid here, and a tampered one isn't", () => {
  for (const s of V.stamp_check) {
    assert.equal(stampValid(unhex(s.stamp), s.cost, unhex(s.material)), true);
    const bad = unhex(s.stamp); bad[0] ^= 0x80;
    assert.equal(stampValid(bad, s.cost + 4, unhex(s.material)), false);
  }
});

test("a stamp mined here is valid by the same rule", async () => {
  const material = unhex("00".repeat(32));
  const s = await mine(material, 12, { workers: 0 });
  assert.equal(s.length, 14);
  assert.ok(stampValid(s, 12, material));
});

// What the fast miner may get wrong depends on where the counter falls in a
// block and how many blocks follow it, so every length up to two blocks is tried.
test("the fast miner finds exactly the stamps plain SHA-256 finds, at every length", () => {
  const TRIES = 4096, COST = 9, seed = Uint8Array.from({ length: 14 }, (_, i) => 17 * i + 3);
  const target = targetWords(COST);
  let found = 0;
  for (let mlen = 0; mlen <= 130; mlen++) {
    const material = sha256(Uint8Array.of(mlen));
    const m = new Uint8Array(mlen).map((_, i) => material[i % 32] ^ i);
    const at = ((mlen + 14) & ~3) - 4 - mlen;        // the stamp's last whole word counts from 0
    const want = [];
    for (let v = 0; v < TRIES; v++) {
      const s = seed.slice();
      new DataView(s.buffer).setUint32(at, v);
      if (stampValid(s, COST, m)) want.push(hex(s));
    }
    const got = [];
    const miner = new SimdMiner(m, 14, target, seed);
    for (let v = 0; v < TRIES; v += 4) {             // one group of four at a time; it reports the first in each
      miner.count = v;
      const s = miner.run(4);
      if (s) got.push(hex(s));
    }
    const firsts = want.filter((s, i) => {
      const n = (x) => new DataView(unhex(x).buffer).getUint32(at) >>> 2;
      return i === 0 || n(want[i - 1]) !== n(s);
    });
    assert.deepEqual(got, firsts, `material of ${mlen} bytes`);
    found += got.length;
  }
  assert.ok(found > 500, `only ${found} stamps to compare`);
});

test("a small stamp doesn't start workers, which would each ask the box for their files", async () => {
  globalThis.Worker = class { constructor() { throw new Error("started a worker"); } };
  try {
    const material = new Uint8Array(32).fill(5);
    for (const [cost, stampLen] of [[PR_COST, 14], [LR_COST, 14], [8, 32]])   // a path, a link, a message
      assert.ok(stampValid(await mine(material, cost, { stampLen, workers: 4 }), cost, material));
    await assert.rejects(mine(material, DESTINATION_VALUE, { workers: 4 }), /started a worker/);
  } finally {
    delete globalThis.Worker;
  }
});

test("the fast miner keeps going until it wins, and doesn't repeat itself", () => {
  const material = new Uint8Array(80).fill(7), target = targetWords(16);
  const miner = newMiner(material, 14, target, new Uint8Array(14));
  assert.ok(miner instanceof SimdMiner);
  const won = new Set();
  for (let i = 0; i < 100 && won.size < 5; i++) {
    const s = miner.run(50001);                      // not a multiple of four on purpose
    if (!s) continue;
    assert.ok(stampValid(s, 16, material));
    assert.ok(!won.has(hex(s)));
    won.add(hex(s));
  }
  assert.equal(won.size, 5);
});

test("a browser without WebAssembly vectors still mines", () => {
  const { Module } = WebAssembly;
  WebAssembly.Module = function () { throw new WebAssembly.CompileError("invalid value type 0x7b"); };
  try {
    const miner = newMiner(new Uint8Array(32), 14, targetWords(10), new Uint8Array(14));
    assert.ok(miner instanceof StampMiner);
    assert.ok(stampValid(miner.run(200000), 10, new Uint8Array(32)));
  } finally {
    WebAssembly.Module = Module;
  }
});

test("msgpack encodes exactly as umsgpack", () => {
  // the Python reprs, rebuilt as JS values
  const js = [null, true, false, 0, 1, 127, 128, 255, 256, 65535, 65536, 2 ** 32, -1, -32, -33, -129, -40000,
              1765280000.125, null, "", "booth", "é".repeat(40), new Uint8Array(0), Uint8Array.of(0, 255),
              utf8.encode("x".repeat(300)), [], [1, [2, utf8.encode("3")]], new Map(),
              new Map([[1, utf8.encode("a")], [2, "b"]]), [1765280000.5, new Uint8Array(0), utf8.encode("hello"), new Map()]];
  V.msgpack.forEach((s, i) => {
    if (s.value === "0.0") return;                     // JS has no float zero distinct from int 0; f64() covers it
    assert.equal(hex(pack(js[i])), s.packed, `sample ${s.value}`);
    assert.deepEqual(pack(unpack(unhex(s.packed))), unhex(s.packed), `round trip ${s.value}`);
  });
});

for (const be of ["webcrypto", "javascript"]) {
  test(`an identity from the same 64 bytes has Python's public key and hashes [${be}]`, async () => {
    await C.init(be);
    const id = await Identity.fromBytes(unhex(V.identity.prv));
    assert.equal(hex(id.pub), V.identity.pub);
    assert.equal(hex(id.hash), V.identity.hash);
    const nh = nameHash("lxmf", "delivery");
    assert.equal(hex(nh), V.identity.lxmf_name_hash);
    assert.equal(hex(destinationHash(nh, id.hash)), V.identity.lxmf_dest);
    assert.equal(hex(plainDestinationHash(nameHash("rnstransport", "path", "request"))), V.path_request_dest);
  });

  test(`Ed25519 signatures equal Python's byte for byte [${be}]`, async () => {
    await C.init(be);
    const id = await Identity.fromBytes(unhex(V.identity.prv));
    assert.equal(hex(await id.sign(unhex(V.sign.message))), V.sign.signature);
  });

  test(`HKDF matches, with and without salt [${be}]`, async () => {
    await C.init(be);
    assert.equal(hex(await C.hkdf(64, unhex(V.hkdf.ikm), unhex(V.hkdf.salt), null)), V.hkdf.okm);
    assert.equal(hex(await C.hkdf(64, unhex(V.hkdf.ikm), null, null)), V.hkdf.okm_nosalt);
  });

  test(`a Python token decrypts, ours round-trips, and a flipped bit is refused [${be}]`, async () => {
    await C.init(be);
    const key = unhex(V.token.key);
    assert.equal(hex(await C.tokenDecrypt(key, unhex(V.token.token))), V.token.plaintext);
    const t = await C.tokenEncrypt(key, unhex(V.token.plaintext));
    assert.equal(hex(await C.tokenDecrypt(key, t)), V.token.plaintext);
    t[20] ^= 1;
    assert.equal(await C.tokenDecrypt(key, t), null);
  });

  test(`what Python encrypted to our identity decrypts here [${be}]`, async () => {
    await C.init(be);
    const id = await Identity.fromBytes(unhex(V.identity.prv));
    assert.equal(hex(await id.decrypt(unhex(V.encrypted_to_me.ciphertext))), V.encrypted_to_me.plaintext);
  });

  test(`a Python LXMF peer's stamped announce reads correctly [${be}]`, async () => {
    await C.init(be);
    const a = await readAnnounce(P.unpack(unhex(V.peer.announce_raw)));
    assert.ok(a, "signature and destination hash check out");
    assert.equal(hex(a.destHash), V.peer.lxmf_dest);
    assert.equal(hex(a.pub), V.peer.pub);
    assert.equal(a.stamped, true);
    assert.equal(a.linkCost, V.peer.link_cost);   // LXMF lowers it from the 12.5 default
    assert.equal(a.ratchet && hex(a.ratchet), V.peer.ratchet);
    const peerData = unpack(a.appData);
    assert.equal(new TextDecoder().decode(peerData[0]), V.peer.display_name);
    const raw = unhex(V.peer.announce_raw); raw[raw.length - 40] ^= 1;   // inside the signed part
    assert.equal(await readAnnounce(P.unpack(raw)), null);
  });
}

test("packet hashes ignore hops and the transport ID", () => {
  const raw = P.pack({ destType: P.SINGLE, packetType: P.DATA, destHash: new Uint8Array(16).fill(7), data: utf8.encode("hi") });
  const moved = P.viaTransport(raw, new Uint8Array(16).fill(9));
  moved[1] = 3;
  assert.equal(P.unpack(moved).headerType, P.HEADER_2);
  assert.equal(hex(P.unpack(moved).transportId), "09".repeat(16));
  assert.equal(hex(P.packetHash(moved)), hex(P.packetHash(raw)));
});
