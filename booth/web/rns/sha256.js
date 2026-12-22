// sha256.js - SHA-256 in plain JavaScript, synchronous, with a fast path for stamp mining.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// WebCrypto's digest() is asynchronous and costs a promise per call, which is
// fine for the handful of hashes a message needs and hopeless for the millions
// a proof-of-work stamp takes. Mining hashes material||stamp over and over with
// only the stamp changing, so the blocks before the stamp are compressed once
// (the "midstate") and each attempt costs one or two compressions. Where the
// browser can, sha256-simd.js does the same about five times as fast.

export const K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);
export const IV = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];

// One compression of the 16 big-endian words w[0..15] into state (8 words, updated in place).
// w must have room for 64 words; it is used as the message schedule.
export function compress(state, w) {
  for (let i = 16; i < 64; i++) {
    const a = w[i - 15], b = w[i - 2];
    const s0 = ((a >>> 7) | (a << 25)) ^ ((a >>> 18) | (a << 14)) ^ (a >>> 3);
    const s1 = ((b >>> 17) | (b << 15)) ^ ((b >>> 19) | (b << 13)) ^ (b >>> 10);
    w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
  }
  let a = state[0], b = state[1], c = state[2], d = state[3];
  let e = state[4], f = state[5], g = state[6], h = state[7];
  for (let i = 0; i < 64; i++) {
    const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
    const t1 = (h + S1 + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
    const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
    const t2 = (S0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
    h = g; g = f; f = e; e = (d + t1) | 0;
    d = c; c = b; b = a; a = (t1 + t2) | 0;
  }
  state[0] = (state[0] + a) | 0; state[1] = (state[1] + b) | 0;
  state[2] = (state[2] + c) | 0; state[3] = (state[3] + d) | 0;
  state[4] = (state[4] + e) | 0; state[5] = (state[5] + f) | 0;
  state[6] = (state[6] + g) | 0; state[7] = (state[7] + h) | 0;
}

/** The message with SHA-256's padding: a whole number of 64-byte blocks. */
export function padded(data) {
  const n = data.length, total = Math.ceil((n + 9) / 64) * 64;
  const buf = new Uint8Array(total);
  buf.set(data);
  buf[n] = 0x80;
  const bits = n * 8;
  const dv = new DataView(buf.buffer);
  dv.setUint32(total - 8, Math.floor(bits / 0x100000000));
  dv.setUint32(total - 4, bits >>> 0);
  return buf;
}

function loadBlock(buf, off, w) {
  for (let i = 0; i < 16; i++) {
    const j = off + i * 4;
    w[i] = (buf[j] << 24) | (buf[j + 1] << 16) | (buf[j + 2] << 8) | buf[j + 3];
  }
}

function wordsToBytes(state) {
  const out = new Uint8Array(32);
  for (let i = 0; i < 8; i++) {
    out[i * 4] = state[i] >>> 24; out[i * 4 + 1] = state[i] >>> 16;
    out[i * 4 + 2] = state[i] >>> 8; out[i * 4 + 3] = state[i];
  }
  return out;
}

/** SHA-256 of a Uint8Array, as a 32-byte Uint8Array. */
export function sha256(data) {
  const buf = padded(data);
  const state = Int32Array.from(IV);
  const w = new Int32Array(64);
  for (let off = 0; off < buf.length; off += 64) {
    loadBlock(buf, off, w);
    compress(state, w);
  }
  return wordsToBytes(state);
}

/**
 * Searches for a stamp such that sha256(material || stamp), read as a
 * big-endian 256-bit number, is <= target (8 unsigned 32-bit words, most
 * significant first). The stamp starts as `seed` (stampLen random bytes) and
 * its last four bytes count up, so separate workers given separate seeds never
 * repeat each other's work.
 */
export class StampMiner {
  constructor(material, stampLen, targetWords, seed) {
    this.mlen = material.length;
    this.stampLen = stampLen;
    this.target = Uint32Array.from(targetWords);
    this.buf = padded(new Uint8Array(this.mlen + stampLen));
    this.buf.set(material);
    this.buf.set(seed.subarray(0, stampLen), this.mlen);
    this.first = Math.floor(this.mlen / 64) * 64;   // first block the stamp touches
    this.mid = Int32Array.from(IV);
    this.w = new Int32Array(64);
    for (let off = 0; off < this.first; off += 64) {
      loadBlock(this.buf, off, this.w);
      compress(this.mid, this.w);
    }
    this.state = new Int32Array(8);
    this.ctr = this.mlen + stampLen - 4;             // where the counter lives
    const b = this.buf, c = this.ctr;
    this.count = ((b[c] << 24) | (b[c + 1] << 16) | (b[c + 2] << 8) | b[c + 3]) >>> 0;
  }

  /** Tries up to n stamps; returns the winning stamp bytes, or null. */
  run(n) {
    const b = this.buf, c = this.ctr, w = this.w, st = this.state, t = this.target;
    const end = this.buf.length;
    for (let k = 0; k < n; k++) {
      const v = this.count = (this.count + 1) >>> 0;
      b[c] = v >>> 24; b[c + 1] = v >>> 16; b[c + 2] = v >>> 8; b[c + 3] = v;
      st.set(this.mid);
      for (let off = this.first; off < end; off += 64) {
        loadBlock(b, off, w);
        compress(st, w);
      }
      // hash <= target, word by word (unsigned)
      for (let i = 0; i < 8; i++) {
        const h = st[i] >>> 0;
        if (h < t[i]) return b.slice(this.mlen, this.mlen + this.stampLen);
        if (h > t[i]) break;
        if (i === 7) return b.slice(this.mlen, this.mlen + this.stampLen);
      }
    }
    return null;
  }
}
