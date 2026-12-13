// crypto.js - Reticulum's primitives, from WebCrypto where the browser allows it, else plain JS.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Browsers only expose crypto.subtle on HTTPS or localhost. The box serves the
// booth over plain HTTP, so there the pure-JS backend (purecrypto.js) does the
// work; on a secure origin WebCrypto does it (native and constant-time).
// Everything takes raw key bytes, so callers never see the difference.
//
// The one thing assembled here is Reticulum's "Token": AES-256-CBC with PKCS#7
// padding, then HMAC-SHA256 over IV||ciphertext, keyed by the first half of a
// 64-byte key (Fernet without its version and timestamp fields).
import { concat, equal, fromB64url, random, unhex } from "./bytes.js";
import * as J from "./purecrypto.js";

const subtle = globalThis.crypto?.subtle;
const X_PKCS8 = unhex("302e020100300506032b656e04220420");    // RFC 8410 wrappers for raw 32-byte keys
const E_PKCS8 = unhex("302e020100300506032b657004220420");

let web = null;                                               // null until probed

/** Picks the backend: "webcrypto" if this origin has X25519 + Ed25519 in WebCrypto, else "javascript". */
export async function init(force) {
  if (force) { web = force === "webcrypto"; return backend(); }
  if (web === null) {
    try {
      await subtle.generateKey({ name: "Ed25519" }, false, ["sign"]);
      await subtle.generateKey({ name: "X25519" }, false, ["deriveBits"]);
      web = true;
    } catch { web = false; }
  }
  return backend();
}
export const backend = () => (web ? "webcrypto" : "javascript");
async function useWeb() { if (web === null) await init(); return web; }

const xKey = (raw) => subtle.importKey("pkcs8", concat(X_PKCS8, raw), { name: "X25519" }, true, ["deriveBits"]);
const eKey = (seed) => subtle.importKey("pkcs8", concat(E_PKCS8, seed), { name: "Ed25519" }, true, ["sign"]);

export async function x25519PublicBytes(raw) {
  if (!(await useWeb())) return J.x25519Public(raw);
  return fromB64url((await subtle.exportKey("jwk", await xKey(raw))).x);
}
export async function x25519(raw, peerPub) {
  if (!(await useWeb())) return J.x25519(raw, peerPub);
  const pub = await subtle.importKey("raw", peerPub, { name: "X25519" }, false, []);
  return new Uint8Array(await subtle.deriveBits({ name: "X25519", public: pub }, await xKey(raw), 256));
}
/** A fresh X25519 key pair: { priv: raw bytes, pub } */
export async function x25519Ephemeral() {
  const priv = random(32);
  return { priv, pub: await x25519PublicBytes(priv) };
}

export async function ed25519PublicBytes(seed) {
  if (!(await useWeb())) return J.ed25519Public(seed);
  return fromB64url((await subtle.exportKey("jwk", await eKey(seed))).x);
}
export async function sign(seed, data) {
  if (!(await useWeb())) return J.ed25519Sign(seed, data);
  return new Uint8Array(await subtle.sign({ name: "Ed25519" }, await eKey(seed), data));
}
export async function verify(pub, signature, data) {
  if (!(await useWeb())) return J.ed25519Verify(pub, signature, data);
  try {
    const k = await subtle.importKey("raw", pub, { name: "Ed25519" }, false, ["verify"]);
    return await subtle.verify({ name: "Ed25519" }, k, signature, data);
  } catch { return false; }
}

export async function hmac(key, data) {
  if (!(await useWeb())) return J.hmac256(key, data);
  const k = await subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await subtle.sign("HMAC", k, data));
}

/** RFC 5869 HKDF-SHA256. An empty or missing salt means 32 zero bytes, as in RNS. */
export async function hkdf(length, ikm, salt, info) {
  if (!(await useWeb())) return J.hkdf256(length, ikm, salt, info);
  const k = await subtle.importKey("raw", ikm, "HKDF", false, ["deriveBits"]);
  const bits = await subtle.deriveBits(
    { name: "HKDF", hash: "SHA-256", salt: salt && salt.length ? salt : new Uint8Array(32), info: info || new Uint8Array(0) },
    k, length * 8);
  return new Uint8Array(bits);
}

async function cbcEncrypt(key, iv, plaintext) {
  if (!(await useWeb())) return J.aes256CbcEncrypt(key, iv, plaintext);
  const k = await subtle.importKey("raw", key, "AES-CBC", false, ["encrypt"]);
  return new Uint8Array(await subtle.encrypt({ name: "AES-CBC", iv }, k, plaintext));   // pads PKCS#7
}
async function cbcDecrypt(key, iv, ciphertext) {
  if (!(await useWeb())) return J.aes256CbcDecrypt(key, iv, ciphertext);
  try {
    const k = await subtle.importKey("raw", key, "AES-CBC", false, ["decrypt"]);
    return new Uint8Array(await subtle.decrypt({ name: "AES-CBC", iv }, k, ciphertext));
  } catch { return null; }
}

export async function tokenEncrypt(key, plaintext) {
  if (key.length !== 64) throw new Error("token key must be 64 bytes");
  const iv = random(16);
  const signed = concat(iv, await cbcEncrypt(key.subarray(32), iv, plaintext));
  return concat(signed, await hmac(key.subarray(0, 32), signed));
}

/** Returns the plaintext, or null if the HMAC or padding is wrong. */
export async function tokenDecrypt(key, token) {
  if (key.length !== 64 || token.length < 16 + 16 + 32) return null;
  const signed = token.subarray(0, token.length - 32);
  if (!equal(await hmac(key.subarray(0, 32), signed), token.subarray(token.length - 32))) return null;
  return cbcDecrypt(key.subarray(32), signed.subarray(0, 16), signed.subarray(16));
}
