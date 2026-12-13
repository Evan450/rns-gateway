// purecrypto.test.mjs - the plain-JS cryptography the box's HTTP page relies on.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
// Checked against the RFC test vectors and, on random inputs, against Node's
// own (OpenSSL) implementations.
import assert from "node:assert/strict";
import { createCipheriv, createHash, createHmac, diffieHellman, generateKeyPairSync, hkdfSync, randomBytes, sign as nodeSign } from "node:crypto";
import { test } from "node:test";
import { hex, unhex } from "../web/rns/bytes.js";
import * as J from "../web/rns/purecrypto.js";

test("SHA-512 matches OpenSSL at every length across two block edges", () => {
  for (let n = 0; n < 300; n++) {
    const d = randomBytes(n);
    assert.equal(hex(J.sha512(d)), createHash("sha512").update(d).digest("hex"), `length ${n}`);
  }
});

test("X25519: RFC 7748 section 6.1", () => {
  const a = unhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a");
  const b = unhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb");
  assert.equal(hex(J.x25519Public(a)), "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a");
  assert.equal(hex(J.x25519Public(b)), "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f");
  const shared = "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742";
  assert.equal(hex(J.x25519(a, J.x25519Public(b))), shared);
  assert.equal(hex(J.x25519(b, J.x25519Public(a))), shared);
});

test("X25519: RFC 7748 section 5.2", () => {
  assert.equal(hex(J.x25519(unhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4"),
                            unhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c"))),
               "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552");
  assert.equal(hex(J.x25519(unhex("4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d"),
                            unhex("e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493"))),
               "95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957");
});

test("X25519 agrees with OpenSSL on random keys", () => {
  for (let i = 0; i < 8; i++) {
    const a = generateKeyPairSync("x25519"), b = generateKeyPairSync("x25519");
    const aPrv = a.privateKey.export({ format: "der", type: "pkcs8" }).subarray(-32);
    const bPub = b.publicKey.export({ format: "der", type: "spki" }).subarray(-32);
    assert.equal(hex(J.x25519Public(aPrv)), hex(a.publicKey.export({ format: "der", type: "spki" }).subarray(-32)));
    assert.equal(hex(J.x25519(aPrv, bPub)), diffieHellman({ privateKey: a.privateKey, publicKey: b.publicKey }).toString("hex"));
  }
});

test("Ed25519: RFC 8032 section 7.1, tests 1 and 2", () => {
  const s1 = unhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60");
  assert.equal(hex(J.ed25519Public(s1)), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a");
  const sig1 = J.ed25519Sign(s1, new Uint8Array(0));
  assert.equal(hex(sig1), "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b");
  assert.ok(J.ed25519Verify(J.ed25519Public(s1), sig1, new Uint8Array(0)));
  const s2 = unhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb");
  assert.equal(hex(J.ed25519Public(s2)), "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c");
  assert.equal(hex(J.ed25519Sign(s2, Uint8Array.of(0x72))), "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00");
});

test("Ed25519 agrees with OpenSSL on random keys and messages, and rejects tampering", () => {
  for (let i = 0; i < 8; i++) {
    const { privateKey, publicKey } = generateKeyPairSync("ed25519");
    const seed = privateKey.export({ format: "der", type: "pkcs8" }).subarray(-32);
    const pub = publicKey.export({ format: "der", type: "spki" }).subarray(-32);
    const msg = randomBytes(i * 37);
    assert.equal(hex(J.ed25519Public(seed)), hex(pub));
    const sig = J.ed25519Sign(seed, msg);
    assert.equal(hex(sig), hex(nodeSign(null, msg, privateKey)));
    assert.ok(J.ed25519Verify(pub, sig, msg));
    const bad = Uint8Array.from(sig); bad[i] ^= 1;
    assert.equal(J.ed25519Verify(pub, bad, msg), false);
    assert.equal(J.ed25519Verify(pub, sig, Uint8Array.of(...msg, 0)), false);
  }
});

test("AES-256-CBC with PKCS#7 matches OpenSSL, and bad padding is refused", () => {
  for (const n of [0, 1, 15, 16, 17, 100, 383]) {
    const key = randomBytes(32), iv = randomBytes(16), pt = randomBytes(n);
    const c = createCipheriv("aes-256-cbc", key, iv);
    const expect = Buffer.concat([c.update(pt), c.final()]);
    const got = J.aes256CbcEncrypt(key, iv, pt);
    assert.equal(hex(got), expect.toString("hex"), `length ${n}`);
    assert.equal(hex(J.aes256CbcDecrypt(key, iv, got)), hex(pt));
  }
  const key = randomBytes(32), iv = randomBytes(16);
  const ct = J.aes256CbcEncrypt(key, iv, randomBytes(20));
  ct[ct.length - 1] ^= 0x55;
  assert.equal(J.aes256CbcDecrypt(key, iv, ct), null);
});

test("HMAC-SHA256 and HKDF match OpenSSL", () => {
  for (const n of [0, 32, 64, 65, 200]) {
    const key = randomBytes(n), data = randomBytes(n + 3);
    assert.equal(hex(J.hmac256(key, data)), createHmac("sha256", key).update(data).digest("hex"));
  }
  const ikm = randomBytes(32), salt = randomBytes(16), info = randomBytes(5);
  assert.equal(hex(J.hkdf256(64, ikm, salt, info)), Buffer.from(hkdfSync("sha256", ikm, salt, info, 64)).toString("hex"));
  assert.equal(hex(J.hkdf256(64, ikm, null, null)), Buffer.from(hkdfSync("sha256", ikm, Buffer.alloc(32), Buffer.alloc(0), 64)).toString("hex"));
});

test("speed: one signature and one key agreement, in milliseconds", () => {
  const seed = randomBytes(32), t0 = performance.now();
  J.ed25519Sign(seed, randomBytes(100));
  const t1 = performance.now();
  J.x25519(randomBytes(32), J.x25519Public(randomBytes(32)));
  const t2 = performance.now();
  console.log(`  Ed25519 sign ${(t1 - t0).toFixed(1)} ms, X25519 public + shared ${(t2 - t1).toFixed(1)} ms`);
});
