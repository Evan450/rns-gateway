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
import { TAB, targetFromCost, stampValid, mine } from "../web/rns/stamps.js";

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
