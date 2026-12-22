// sha256-simd.js - the stamp search in WebAssembly, four attempts at a time.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// A stamp search hashes the same block over and over with one 32-bit word of
// it counting up. So this writes a WebAssembly function for the block at hand:
// everything that doesn't depend on the counter is worked out once, here, and
// goes in as a constant. What's left runs on four counters side by side in
// 128-bit vectors. About five times as fast as the loop in sha256.js, which
// stays as the fallback for browsers without vectors (Safari before 16.4).
//
// The function only compares the first word of each hash. A group of four that
// may hold a winner is checked with the ordinary SHA-256, so nothing this file
// gets wrong could produce a stamp that isn't one.
import { compress, IV, K, padded, sha256, StampMiner } from "./sha256.js";

const u32 = (n) => { const o = []; do { const b = n & 0x7f; n >>>= 7; o.push(n ? b | 0x80 : b); } while (n); return o; };
const simd = (op) => [0xfd, ...u32(op)];
const ADD = simd(0xae), XOR = simd(0x51), OR = simd(0x50), SELECT = simd(0x52);
const LE_U = simd(0x3e), ANY_TRUE = simd(0x53), SPLAT = simd(0x11);
const get = (l) => [0x20, l], set = (l) => [0x21, l], tee = (l) => [0x22, l];
const shl = (n) => [0x41, n, ...simd(0xab)], shr = (n) => [0x41, n, ...simd(0xad)];   // n < 64
const vec = (a, b = a, c = a, d = a) => {
  const o = simd(12);
  for (const x of [a, b, c, d]) o.push(x & 255, (x >>> 8) & 255, (x >>> 16) & 255, x >>> 24);
  return o;
};
const vrot = (l, n) => [...get(l), ...shr(n), ...get(l), ...shl(32 - n), ...OR];
const vsig = (l, p, q, r, last) => [...vrot(l, p), ...vrot(l, q), ...XOR, ...(last ? [...get(l), ...shr(r)] : vrot(l, r)), ...XOR];
const rot = (x, n) => (x >>> n) | (x << (32 - n));
const sig = (x, p, q, r, last) => rot(x, p) ^ rot(x, q) ^ (last ? x >>> r : rot(x, r));

// Locals. 0 and 1 are the parameters, 2 the loop counter, the rest vectors.
const FIRST = 0, COUNT = 1, N = 2, STATE = 3, W = 11, T = 27, CTR = 28, MID = 29, VECTORS = 34;

/**
 * run(first, count): tries counters first, first + 1, ... and returns the offset
 * of the first group of four with a hash whose top word is <= top, or -1.
 * mid is the state before blocks[0]; word `at` of blocks[0] is the counter.
 */
function assemble(mid, blocks, at, top) {
  const code = [];
  const put = (...ops) => { for (const o of ops) for (const b of o) code.push(b); };
  put([0x03, 0x40], get(FIRST), get(N), [0x6a], SPLAT, vec(0, 1, 2, 3), ADD, set(CTR));
  for (let i = 0; i < 8; i++) put(vec(mid[i]), set(MID + i));
  blocks.forEach((words, bi) => {
    const w = words.map((x, i) => (bi === 0 && i === at ? null : x));   // null: depends on the counter
    let now = bi === 0 ? [...mid] : null;                               // the state, while it doesn't
    const s = Array.from({ length: 8 }, (_, i) => STATE + i);
    if (!now) for (let i = 0; i < 8; i++) put(get(MID + i), set(s[i]));
    for (let r = 0; r < 64; r++) {
      if (r >= 16) {
        // w[r] = w[r-16] + s0(w[r-15]) + w[r-7] + s1(w[r-2])
        let sum = 0, terms = 0;
        for (const [j, f] of [[r - 16], [r - 15, [7, 18, 3, true]], [r - 7], [r - 2, [17, 19, 10, true]]]) {
          if (w[j] !== null) { sum = (sum + (f ? sig(w[j], ...f) : w[j])) | 0; continue; }
          put(f ? vsig(W + (j & 15), ...f) : get(W + (j & 15)));
          if (terms++) put(ADD);
        }
        w[r] = terms ? null : sum;
        if (terms) put(...(sum ? [vec(sum), ADD] : []), set(W + (r & 15)));
      } else if (w[r] === null) {
        put(get(CTR), set(W + r));
      }
      if (now && w[r] !== null) {
        const [a, b, c, d, e, f, g, h] = now;
        const t = (h + sig(e, 6, 11, 25) + ((e & f) ^ (~e & g)) + K[r] + w[r]) | 0;
        now = [(t + sig(a, 2, 13, 22) + ((a & b) ^ (a & c) ^ (b & c))) | 0, a, b, c, (d + t) | 0, e, f, g];
        continue;
      }
      if (now) { for (let i = 0; i < 8; i++) put(vec(now[i]), set(s[i])); now = null; }
      const [a, b, c, d, e, f, g, h] = s;
      put(get(h), vsig(e, 6, 11, 25), ADD, get(f), get(g), get(e), SELECT, ADD);
      if (w[r] !== null) put(vec((K[r] + w[r]) | 0), ADD);
      else put(vec(K[r]), ADD, get(W + (r & 15)), ADD);
      put(tee(T), get(d), ADD, set(d));
      put(get(T), vsig(a, 2, 13, 22), ADD, get(c), get(b), get(a), get(b), XOR, SELECT, ADD, set(h));
      s.unshift(s.pop());   // the names move round, not the values
    }
    for (let i = 0; i < 8; i++) put(get(s[i]), get(MID + i), ADD, set(MID + i));
  });
  put(get(MID), vec(top), LE_U, ANY_TRUE, [0x04, 0x40], get(N), [0x0f, 0x0b]);
  put(get(N), [0x41, 4, 0x6a], tee(N), get(COUNT), [0x49, 0x0d, 0, 0x0b, 0x41, 0x7f, 0x0b]);
  const section = (id, b) => [id, ...u32(b.length), ...b];
  const body = [2, 1, 0x7f, VECTORS, 0x7b, ...code];
  return Uint8Array.from([0, 0x61, 0x73, 0x6d, 1, 0, 0, 0,
    ...section(1, [1, 0x60, 2, 0x7f, 0x7f, 1, 0x7f]), ...section(3, [1, 0]),
    ...section(7, [1, 3, 0x72, 0x75, 0x6e, 0, 0]), ...section(10, [1, ...u32(body.length), ...body])]);
}

/** Used like StampMiner. Throws where the browser has no WebAssembly vectors. */
export class SimdMiner {
  constructor(material, stampLen, targetWords, seed) {
    this.mlen = material.length;
    this.stampLen = stampLen;
    this.target = targetWords.map((x) => x >>> 0);
    const n = this.mlen + stampLen;
    this.buf = padded(new Uint8Array(n));
    this.buf.set(material);
    this.buf.set(seed.subarray(0, stampLen), this.mlen);
    this.view = new DataView(this.buf.buffer);
    this.at = (n & ~3) - 4;               // the last whole word of the stamp counts
    if (this.at < this.mlen) throw new Error("stamp too short to count in");
    const block = (off) => Array.from({ length: 16 }, (_, i) => this.view.getInt32(off + 4 * i));
    const first = this.at & ~63;
    const mid = Int32Array.from(IV), w = new Int32Array(64);
    for (let off = 0; off < first; off += 64) { w.set(block(off)); compress(mid, w); }
    const blocks = [];
    for (let off = first; off < this.buf.length; off += 64) blocks.push(block(off));
    const code = assemble([...mid], blocks, (this.at - first) / 4, this.target[0] | 0);
    this.search = new WebAssembly.Instance(new WebAssembly.Module(code)).exports.run;
    this.count = 0;
  }

  /** Tries n stamps, rounded up to a multiple of 4; returns the winning stamp bytes, or null. */
  run(n) {
    n = (n + 3) & ~3;
    while (n > 0) {
      const found = this.search(this.count, n);
      const tried = found < 0 ? n : found + 4, group = this.count + found;
      this.count = (this.count + tried) >>> 0;
      n -= tried;
      if (found < 0) break;
      for (let k = 0; k < 4; k++)
        if (this.wins(group + k)) return this.buf.slice(this.mlen, this.mlen + this.stampLen);
    }
    return null;
  }

  wins(count) {
    this.view.setUint32(this.at, count);
    const h = sha256(this.buf.subarray(0, this.mlen + this.stampLen));
    for (let i = 0; i < 8; i++) {
      const x = new DataView(h.buffer).getUint32(4 * i);
      if (x !== this.target[i]) return x < this.target[i];
    }
    return true;
  }
}

/** The fastest miner this browser can run. */
export function newMiner(...args) {
  try { return new SimdMiner(...args); } catch { return new StampMiner(...args); }
}
