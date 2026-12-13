// identity.js - Reticulum identities and destination hashes.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// An identity is an X25519 key (encryption) and an Ed25519 key (signing):
// 64 private bytes, 64 public bytes, and a 16-byte hash of the public half.
// A destination's hash is sha256(name_hash || identity_hash)[:16], where the
// name hash is the first 10 bytes of sha256("app.aspect.aspect").
//
// Encrypting to an identity: a fresh X25519 key agrees a secret with the
// recipient's key (or the ratchet key it last announced), HKDF turns that into
// a 64-byte Token key salted with the recipient's identity hash, and the
// ephemeral public key goes in front of the token.
import { concat, random, utf8 } from "./bytes.js";
import * as C from "./crypto.js";
import { sha256 } from "./sha256.js";

export const truncated = (b) => b.slice(0, 16);
export const identityHash = (pub) => truncated(sha256(pub));
export const nameHash = (app, ...aspects) => sha256(utf8.encode([app, ...aspects].join("."))).slice(0, 10);
export const destinationHash = (nh, idHash) => truncated(sha256(concat(nh, idHash)));
export const plainDestinationHash = (nh) => truncated(sha256(nh));

export class Identity {
  static async generate() { return Identity.fromBytes(random(64)); }

  static async fromBytes(prv) {
    const id = new Identity();
    id.prv = Uint8Array.from(prv);
    id.x = id.prv.subarray(0, 32);
    id.ed = id.prv.subarray(32, 64);
    id.pub = concat(await C.x25519PublicBytes(id.x), await C.ed25519PublicBytes(id.ed));
    id.hash = identityHash(id.pub);
    return id;
  }

  sign(data) { return C.sign(this.ed, data); }

  /** Decrypts a token sent to this identity; null if it isn't for us. */
  async decrypt(ciphertext) {
    if (ciphertext.length < 32 + 64) return null;
    const shared = await C.x25519(this.x, ciphertext.subarray(0, 32));
    const key = await C.hkdf(64, shared, this.hash, null);
    return C.tokenDecrypt(key, ciphertext.subarray(32));
  }
}

/** Encrypts to someone's public key (64 bytes), or to their announced ratchet if given. */
export async function encryptTo(pub, plaintext, ratchet = null) {
  const eph = await C.x25519Ephemeral();
  const shared = await C.x25519(eph.priv, ratchet || pub.subarray(0, 32));
  const key = await C.hkdf(64, shared, identityHash(pub), null);
  return concat(eph.pub, await C.tokenEncrypt(key, plaintext));
}

export function verifyBy(pub, signature, data) {
  return C.verify(pub.subarray(32, 64), signature, data);
}
