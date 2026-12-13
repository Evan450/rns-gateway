// msgpack.js - the subset of MessagePack that Reticulum and LXMF use, matching Python's umsgpack.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Byte-for-byte agreement matters: an LXMF message is identified by the hash of
// its packed payload, and the receiver re-packs part of it to check the
// signature. So integers take their smallest form, strings and binaries their
// shortest length prefix, and floats are always 64-bit, as umsgpack does.
//
// JavaScript can't tell 1.0 from 1, so a value meant as a float is wrapped:
// f64(x). Maps decode to Map, so integer keys (LXMF fields) survive.

export class F64 { constructor(v) { this.value = v; } }
export const f64 = (v) => new F64(v);

const te = new TextEncoder();
const td = new TextDecoder("utf-8");

export function pack(value) {
  const out = [];
  const push8 = (x) => out.push(x & 0xff);
  const pushN = (x, n) => { for (let i = n - 1; i >= 0; i--) out.push(Number((BigInt(x) >> BigInt(8 * i)) & 0xffn)); };
  const bytes = (b) => { for (const x of b) out.push(x); };

  function int(v) {
    if (v >= 0) {
      if (v < 128) push8(v);
      else if (v < 0x100) { push8(0xcc); pushN(v, 1); }
      else if (v < 0x10000) { push8(0xcd); pushN(v, 2); }
      else if (v < 0x100000000) { push8(0xce); pushN(v, 4); }
      else { push8(0xcf); pushN(v, 8); }
    } else {
      if (v >= -32) push8(0x100 + v);
      else if (v >= -128) { push8(0xd0); pushN(0x100 + v, 1); }
      else if (v >= -32768) { push8(0xd1); pushN(0x10000 + v, 2); }
      else if (v >= -2147483648) { push8(0xd2); pushN(0x100000000 + v, 4); }
      else { push8(0xd3); pushN((1n << 64n) + BigInt(v), 8); }
    }
  }

  function len(n, fix, fixMax, c8, c16, c32) {
    if (fix !== null && n <= fixMax) push8(fix | n);
    else if (c8 !== null && n < 0x100) { push8(c8); pushN(n, 1); }
    else if (n < 0x10000) { push8(c16); pushN(n, 2); }
    else { push8(c32); pushN(n, 4); }
  }

  function enc(v) {
    if (v === null || v === undefined) push8(0xc0);
    else if (v === false) push8(0xc2);
    else if (v === true) push8(0xc3);
    else if (v instanceof F64) {
      const dv = new DataView(new ArrayBuffer(8));
      dv.setFloat64(0, v.value);
      push8(0xcb); bytes(new Uint8Array(dv.buffer));
    } else if (typeof v === "number") {
      if (!Number.isInteger(v)) return enc(f64(v));
      int(v);
    } else if (typeof v === "bigint") int(v);
    else if (typeof v === "string") {
      const b = te.encode(v);
      len(b.length, 0xa0, 31, 0xd9, 0xda, 0xdb); bytes(b);
    } else if (v instanceof Uint8Array) {
      len(v.length, null, 0, 0xc4, 0xc5, 0xc6); bytes(v);
    } else if (Array.isArray(v)) {
      len(v.length, 0x90, 15, null, 0xdc, 0xdd); v.forEach(enc);
    } else if (v instanceof Map) {
      len(v.size, 0x80, 15, null, 0xde, 0xdf);
      for (const [k, x] of v) { enc(k); enc(x); }
    } else if (typeof v === "object") {
      const e = Object.entries(v);
      len(e.length, 0x80, 15, null, 0xde, 0xdf);
      for (const [k, x] of e) { enc(k); enc(x); }
    } else throw new TypeError("can't msgpack " + typeof v);
  }

  enc(value);
  return Uint8Array.from(out);
}

export function unpack(buf) {
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let p = 0;
  const u = (n) => { let x = 0; for (let i = 0; i < n; i++) x = x * 256 + buf[p++]; return x; };
  const take = (n) => { if (p + n > buf.length) throw new RangeError("msgpack: truncated"); const b = buf.slice(p, p + n); p += n; return b; };
  const arr = (n) => { const a = []; for (let i = 0; i < n; i++) a.push(dec()); return a; };
  const map = (n) => { const m = new Map(); for (let i = 0; i < n; i++) { const k = dec(); m.set(k, dec()); } return m; };

  function dec() {
    if (p >= buf.length) throw new RangeError("msgpack: truncated");
    const c = buf[p++];
    if (c < 0x80) return c;
    if (c >= 0xe0) return c - 0x100;
    if ((c & 0xf0) === 0x80) return map(c & 0x0f);
    if ((c & 0xf0) === 0x90) return arr(c & 0x0f);
    if ((c & 0xe0) === 0xa0) return td.decode(take(c & 0x1f));
    switch (c) {
      case 0xc0: return null;
      case 0xc2: return false;
      case 0xc3: return true;
      case 0xc4: return take(u(1));
      case 0xc5: return take(u(2));
      case 0xc6: return take(u(4));
      case 0xca: { const v = dv.getFloat32(p); p += 4; return v; }
      case 0xcb: { const v = dv.getFloat64(p); p += 8; return v; }
      case 0xcc: return u(1);
      case 0xcd: return u(2);
      case 0xce: return u(4);
      case 0xcf: { const v = dv.getBigUint64(p); p += 8; return v <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(v) : v; }
      case 0xd0: { const v = dv.getInt8(p); p += 1; return v; }
      case 0xd1: { const v = dv.getInt16(p); p += 2; return v; }
      case 0xd2: { const v = dv.getInt32(p); p += 4; return v; }
      case 0xd3: { const v = dv.getBigInt64(p); p += 8; return Math.abs(Number(v)) <= Number.MAX_SAFE_INTEGER ? Number(v) : v; }
      case 0xd9: return td.decode(take(u(1)));
      case 0xda: return td.decode(take(u(2)));
      case 0xdb: return td.decode(take(u(4)));
      case 0xdc: return arr(u(2));
      case 0xdd: return arr(u(4));
      case 0xde: return map(u(2));
      case 0xdf: return map(u(4));
      case 0xd4: case 0xd5: case 0xd6: case 0xd7: case 0xd8: {   // fixext: skip
        const n = { 0xd4: 1, 0xd5: 2, 0xd6: 4, 0xd7: 8, 0xd8: 16 }[c]; take(1 + n); return null;
      }
      case 0xc7: { const n = u(1); take(1 + n); return null; }
      case 0xc8: { const n = u(2); take(1 + n); return null; }
      case 0xc9: { const n = u(4); take(1 + n); return null; }
      default: throw new Error("msgpack: bad byte 0x" + c.toString(16));
    }
  }
  const v = dec();
  return v;
}
