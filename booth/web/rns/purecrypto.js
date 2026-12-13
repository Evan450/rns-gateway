// purecrypto.js - X25519, Ed25519, SHA-512, AES-256-CBC, HMAC and HKDF in plain JavaScript.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Why this exists: browsers only offer WebCrypto's crypto.subtle on HTTPS or
// localhost, and the box serves the booth over plain HTTP on its own WiFi. So
// on the real box this file IS the cryptography; WebCrypto is used instead
// wherever the browser has it (crypto.js decides).
//
// Written from the standards: RFC 7748 (X25519), RFC 8032 (Ed25519), FIPS
// 180-4 (SHA-512), FIPS 197 (AES), RFC 2104 (HMAC), RFC 5869 (HKDF). Constants
// that are derived (SHA-512's round constants, the AES S-box) are computed
// here rather than typed in. The tests check every function against Python
// RNS, the RFC vectors and Node's own implementations.
//
// Caveat, stated plainly: the curve arithmetic uses BigInt, which is not
// constant-time. Timing attacks need an attacker measuring this phone's CPU
// while it signs; WebCrypto, where available, has no such weakness.
import { concat } from "./bytes.js";
import { sha256 } from "./sha256.js";

// ---- SHA-512 -------------------------------------------------------------------

const M64 = (1n << 64n) - 1n;
function iroot(n, k) {                       // floor(n^(1/k)) for BigInt n
  let x = 1n << BigInt(Math.ceil(n.toString(2).length / k) + 1);
  for (;;) {
    const y = ((BigInt(k) - 1n) * x + n / x ** BigInt(k - 1)) / BigInt(k);
    if (y >= x) return x;
    x = y;
  }
}
const PRIMES = (() => { const p = []; for (let n = 2; p.length < 80; n++) if (p.every((q) => n % q)) p.push(n); return p; })();
const K512 = PRIMES.map((p) => iroot(BigInt(p) << 192n, 3) & M64);       // cube roots, fractional 64 bits
const IV512 = PRIMES.slice(0, 8).map((p) => iroot(BigInt(p) << 128n, 2) & M64);  // square roots
const rotr = (x, n) => ((x >> n) | (x << (64n - n))) & M64;

export function sha512(data) {
  const n = data.length, total = Math.ceil((n + 17) / 128) * 128;
  const buf = new Uint8Array(total);
  buf.set(data); buf[n] = 0x80;
  const bits = BigInt(n) * 8n;
  for (let i = 0; i < 16; i++) buf[total - 1 - i] = Number((bits >> BigInt(8 * i)) & 0xffn);
  const h = IV512.slice();
  const w = new Array(80);
  const dv = new DataView(buf.buffer);
  for (let off = 0; off < total; off += 128) {
    for (let i = 0; i < 16; i++) w[i] = dv.getBigUint64(off + i * 8);
    for (let i = 16; i < 80; i++) {
      const s0 = rotr(w[i - 15], 1n) ^ rotr(w[i - 15], 8n) ^ (w[i - 15] >> 7n);
      const s1 = rotr(w[i - 2], 19n) ^ rotr(w[i - 2], 61n) ^ (w[i - 2] >> 6n);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & M64;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let i = 0; i < 80; i++) {
      const S1 = rotr(e, 14n) ^ rotr(e, 18n) ^ rotr(e, 41n);
      const t1 = (hh + S1 + ((e & f) ^ (~e & M64 & g)) + K512[i] + w[i]) & M64;
      const S0 = rotr(a, 28n) ^ rotr(a, 34n) ^ rotr(a, 39n);
      const t2 = (S0 + ((a & b) ^ (a & c) ^ (b & c))) & M64;
      hh = g; g = f; f = e; e = (d + t1) & M64; d = c; c = b; b = a; a = (t1 + t2) & M64;
    }
    [a, b, c, d, e, f, g, hh].forEach((x, i) => { h[i] = (h[i] + x) & M64; });
  }
  const out = new Uint8Array(64);
  const ov = new DataView(out.buffer);
  h.forEach((x, i) => ov.setBigUint64(i * 8, x));
  return out;
}

// ---- field and scalar arithmetic -------------------------------------------------

const P = (1n << 255n) - 19n;
const L = (1n << 252n) + 27742317777372353535851937790883648493n;
const mod = (a, m = P) => { const r = a % m; return r >= 0n ? r : r + m; };
function pow(b, e, m = P) {
  let r = 1n; b = mod(b, m);
  while (e > 0n) { if (e & 1n) r = (r * b) % m; b = (b * b) % m; e >>= 1n; }
  return r;
}
const inv = (a) => pow(a, P - 2n);
const leToBig = (b) => { let x = 0n; for (let i = b.length - 1; i >= 0; i--) x = (x << 8n) | BigInt(b[i]); return x; };
const bigToLe = (x, n = 32) => { const o = new Uint8Array(n); for (let i = 0; i < n; i++) { o[i] = Number(x & 0xffn); x >>= 8n; } return o; };

// ---- X25519 (RFC 7748) ----------------------------------------------------------------

export function x25519(scalar, u) {
  const k = Uint8Array.from(scalar);
  k[0] &= 248; k[31] &= 127; k[31] |= 64;              // clamp, as every X25519 does
  const kn = leToBig(k);
  const ub = Uint8Array.from(u); ub[31] &= 127;
  const x1 = mod(leToBig(ub));
  let x2 = 1n, z2 = 0n, x3 = x1, z3 = 1n, swap = 0n;
  for (let t = 254n; t >= 0n; t--) {
    const kt = (kn >> t) & 1n;
    if (swap ^ kt) { [x2, x3] = [x3, x2]; [z2, z3] = [z3, z2]; }
    swap = kt;
    const A = mod(x2 + z2), AA = (A * A) % P, B = mod(x2 - z2), BB = (B * B) % P, E = mod(AA - BB);
    const C = mod(x3 + z3), D = mod(x3 - z3), DA = (D * A) % P, CB = (C * B) % P;
    x3 = mod((DA + CB) ** 2n); z3 = mod(x1 * mod((DA - CB) ** 2n));
    x2 = (AA * BB) % P; z2 = mod(E * (AA + 121665n * E));
  }
  if (swap) { [x2, x3] = [x3, x2]; [z2, z3] = [z3, z2]; }
  return bigToLe(mod(x2 * inv(z2)));
}
const X25519_BASE = bigToLe(9n);
export const x25519Public = (scalar) => x25519(scalar, X25519_BASE);

// ---- Ed25519 (RFC 8032) -----------------------------------------------------------------

const D = mod(-121665n * inv(121666n));
const SQRT_M1 = pow(2n, (P - 1n) / 4n);
function recoverX(y, sign) {
  const y2 = (y * y) % P;
  const u = mod(y2 - 1n), v = mod(D * y2 + 1n);
  let x = mod(u * pow(v, 3n) * pow(u * pow(v, 7n), (P - 5n) / 8n));
  const vx2 = mod(v * x * x);
  if (vx2 === mod(-u)) x = mod(x * SQRT_M1);
  else if (vx2 !== u) return null;
  if (x === 0n && sign) return null;
  if ((x & 1n) !== BigInt(sign)) x = P - x;
  return x;
}
const BY = mod(4n * inv(5n));
const BASE = [recoverX(BY, 0), BY, 1n, mod(recoverX(BY, 0) * BY)];
const ZERO = [0n, 1n, 1n, 0n];

function add([X1, Y1, Z1, T1], [X2, Y2, Z2, T2]) {
  const A = mod((Y1 - X1) * (Y2 - X2)), B = mod((Y1 + X1) * (Y2 + X2));
  const C = mod(2n * T1 * T2 * D), Dd = mod(2n * Z1 * Z2);
  const E = B - A, F = Dd - C, G = Dd + C, H = B + A;
  return [mod(E * F), mod(G * H), mod(F * G), mod(E * H)];
}
function mul(s, Pt) {
  let Q = ZERO;
  for (let i = BigInt(s.toString(2).length - 1); i >= 0n; i--) {
    Q = add(Q, Q);
    if ((s >> i) & 1n) Q = add(Q, Pt);
  }
  return Q;
}
function encode([X, Y, Z]) {
  const zi = inv(Z), x = mod(X * zi), y = mod(Y * zi);
  const b = bigToLe(y);
  b[31] |= Number(x & 1n) << 7;
  return b;
}
function decode(b) {
  if (b.length !== 32) return null;
  const c = Uint8Array.from(b);
  const sign = c[31] >> 7; c[31] &= 127;
  const y = leToBig(c);
  if (y >= P) return null;
  const x = recoverX(y, sign);
  return x === null ? null : [x, y, 1n, mod(x * y)];
}
function expand(seed) {
  const h = sha512(seed);
  const a = Uint8Array.from(h.subarray(0, 32));
  a[0] &= 248; a[31] &= 127; a[31] |= 64;
  return { a: leToBig(a), prefix: h.subarray(32) };
}

export const ed25519Public = (seed) => encode(mul(expand(seed).a, BASE));

export function ed25519Sign(seed, msg) {
  const { a, prefix } = expand(seed);
  const A = encode(mul(a, BASE));
  const r = mod(leToBig(sha512(concat(prefix, msg))), L);
  const R = encode(mul(r, BASE));
  const k = mod(leToBig(sha512(concat(R, A, msg))), L);
  return concat(R, bigToLe(mod(r + k * a, L)));
}

export function ed25519Verify(pub, sig, msg) {
  if (sig.length !== 64 || pub.length !== 32) return false;
  const A = decode(pub), R = decode(sig.subarray(0, 32));
  const S = leToBig(sig.subarray(32));
  if (!A || !R || S >= L) return false;
  const k = mod(leToBig(sha512(concat(sig.subarray(0, 32), pub, msg))), L);
  // S·B == R + k·A, compared by encoding (cofactorless, as OpenSSL does)
  const lhs = encode(mul(S, BASE)), rhs = encode(add(R, mul(k, A)));
  return lhs.every((x, i) => x === rhs[i]);
}

// ---- HMAC-SHA256 and HKDF -----------------------------------------------------------------

export function hmac256(key, data) {
  let k = key.length > 64 ? sha256(key) : key;
  const kp = new Uint8Array(64); kp.set(k);
  const ip = kp.map((x) => x ^ 0x36), op = kp.map((x) => x ^ 0x5c);
  return sha256(concat(op, sha256(concat(ip, data))));
}

export function hkdf256(length, ikm, salt, info) {
  const prk = hmac256(salt && salt.length ? salt : new Uint8Array(32), ikm);
  const out = new Uint8Array(length);
  let t = new Uint8Array(0);
  for (let i = 0, o = 0; o < length; i++) {
    t = hmac256(prk, concat(t, info || new Uint8Array(0), Uint8Array.of(i + 1)));
    out.set(t.subarray(0, Math.min(32, length - o)), o);
    o += 32;
  }
  return out;
}

// ---- AES-256-CBC (FIPS 197) ---------------------------------------------------------------------

const xtime = (a) => ((a << 1) ^ (a & 0x80 ? 0x1b : 0)) & 0xff;
function gmul(a, b) { let p = 0; while (b) { if (b & 1) p ^= a; a = xtime(a); b >>= 1; } return p; }
const SBOX = new Uint8Array(256), INV_SBOX = new Uint8Array(256);
(() => {
  for (let i = 0; i < 256; i++) {
    let x = 0;
    if (i) for (x = 1; gmul(i, x) !== 1; x++);         // multiplicative inverse in GF(2^8)
    let s = x;
    for (let r = 1; r <= 4; r++) s ^= ((x << r) | (x >> (8 - r))) & 0xff;
    SBOX[i] = s ^ 0x63; INV_SBOX[SBOX[i]] = i;
  }
})();

function expandKey(key) {                                // 32-byte key -> 15 round keys
  const w = new Uint8Array(240);
  w.set(key);
  let rcon = 1;
  for (let i = 32; i < 240; i += 4) {
    let t = w.slice(i - 4, i);
    if (i % 32 === 0) {
      t = Uint8Array.of(SBOX[t[1]] ^ rcon, SBOX[t[2]], SBOX[t[3]], SBOX[t[0]]);
      rcon = xtime(rcon);
    } else if (i % 32 === 16) t = t.map((b) => SBOX[b]);
    for (let j = 0; j < 4; j++) w[i + j] = w[i - 32 + j] ^ t[j];
  }
  return w;
}

function encryptBlock(w, s) {
  for (let i = 0; i < 16; i++) s[i] ^= w[i];
  for (let round = 1; round <= 14; round++) {
    for (let i = 0; i < 16; i++) s[i] = SBOX[s[i]];
    // ShiftRows (state is column-major)
    let t = s[1]; s[1] = s[5]; s[5] = s[9]; s[9] = s[13]; s[13] = t;
    t = s[2]; s[2] = s[10]; s[10] = t; t = s[6]; s[6] = s[14]; s[14] = t;
    t = s[15]; s[15] = s[11]; s[11] = s[7]; s[7] = s[3]; s[3] = t;
    if (round !== 14) for (let c = 0; c < 16; c += 4) {
      const a0 = s[c], a1 = s[c + 1], a2 = s[c + 2], a3 = s[c + 3], x = a0 ^ a1 ^ a2 ^ a3;
      s[c] ^= x ^ xtime(a0 ^ a1); s[c + 1] ^= x ^ xtime(a1 ^ a2);
      s[c + 2] ^= x ^ xtime(a2 ^ a3); s[c + 3] ^= x ^ xtime(a3 ^ a0);
    }
    for (let i = 0; i < 16; i++) s[i] ^= w[round * 16 + i];
  }
}

function decryptBlock(w, s) {
  for (let i = 0; i < 16; i++) s[i] ^= w[224 + i];
  for (let round = 13; round >= 0; round--) {
    let t = s[13]; s[13] = s[9]; s[9] = s[5]; s[5] = s[1]; s[1] = t;
    t = s[2]; s[2] = s[10]; s[10] = t; t = s[6]; s[6] = s[14]; s[14] = t;
    t = s[3]; s[3] = s[7]; s[7] = s[11]; s[11] = s[15]; s[15] = t;
    for (let i = 0; i < 16; i++) s[i] = INV_SBOX[s[i]];
    for (let i = 0; i < 16; i++) s[i] ^= w[round * 16 + i];
    if (round !== 0) for (let c = 0; c < 16; c += 4) {
      const a0 = s[c], a1 = s[c + 1], a2 = s[c + 2], a3 = s[c + 3];
      s[c] = gmul(a0, 14) ^ gmul(a1, 11) ^ gmul(a2, 13) ^ gmul(a3, 9);
      s[c + 1] = gmul(a0, 9) ^ gmul(a1, 14) ^ gmul(a2, 11) ^ gmul(a3, 13);
      s[c + 2] = gmul(a0, 13) ^ gmul(a1, 9) ^ gmul(a2, 14) ^ gmul(a3, 11);
      s[c + 3] = gmul(a0, 11) ^ gmul(a1, 13) ^ gmul(a2, 9) ^ gmul(a3, 14);
    }
  }
}

export function aes256CbcEncrypt(key, iv, plaintext) {
  const w = expandKey(key);
  const pad = 16 - (plaintext.length % 16);
  const data = new Uint8Array(plaintext.length + pad);
  data.set(plaintext); data.fill(pad, plaintext.length);
  let prev = iv;
  for (let o = 0; o < data.length; o += 16) {
    const b = data.subarray(o, o + 16);
    for (let i = 0; i < 16; i++) b[i] ^= prev[i];
    encryptBlock(w, b);
    prev = b;
  }
  return data;
}

/** Returns the plaintext, or null if the padding is wrong. */
export function aes256CbcDecrypt(key, iv, ciphertext) {
  if (!ciphertext.length || ciphertext.length % 16) return null;
  const w = expandKey(key);
  const out = new Uint8Array(ciphertext.length);
  let prev = iv;
  for (let o = 0; o < ciphertext.length; o += 16) {
    const b = ciphertext.slice(o, o + 16);
    decryptBlock(w, b);
    for (let i = 0; i < 16; i++) out[o + i] = b[i] ^ prev[i];
    prev = ciphertext.subarray(o, o + 16);
  }
  const pad = out[out.length - 1];
  if (pad < 1 || pad > 16) return null;
  for (let i = out.length - pad; i < out.length; i++) if (out[i] !== pad) return null;
  return out.slice(0, out.length - pad);
}
