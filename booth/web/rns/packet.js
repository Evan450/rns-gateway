// packet.js - Reticulum's packet header: packing, unpacking and packet hashes.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
//   byte 0  header type (bit 6), context flag (5), transport type (4),
//           destination type (3-2), packet type (1-0)
//   byte 1  hops
//   [16]    transport ID, header type 2 only (the next transport hop)
//   16      destination hash
//   1       context
//   ...     data
//
// A packet's hash covers the low nibble of the flags and everything after the
// addressing that transport nodes rewrite (hops and transport ID), so it is the
// same at every hop. Proofs are addressed to its first 16 bytes.
import { concat } from "./bytes.js";
import { sha256 } from "./sha256.js";

export const HEADER_1 = 0, HEADER_2 = 1;
export const BROADCAST = 0, TRANSPORT = 1;
export const SINGLE = 0, GROUP = 1, PLAIN = 2, LINK = 3;
export const DATA = 0, ANNOUNCE = 1, LINKREQUEST = 2, PROOF = 3;
export const CTX = {
  NONE: 0x00, RESOURCE: 0x01, RESOURCE_ADV: 0x02, RESOURCE_REQ: 0x03, RESOURCE_HMU: 0x04,
  RESOURCE_PRF: 0x05, RESOURCE_ICL: 0x06, RESOURCE_RCL: 0x07, REQUEST: 0x09, RESPONSE: 0x0a,
  PATH_RESPONSE: 0x0b, CHANNEL: 0x0e, KEEPALIVE: 0xfa, LINKIDENTIFY: 0xfb, LINKCLOSE: 0xfc,
  LINKPROOF: 0xfd, LRRTT: 0xfe, LRPROOF: 0xff,
};
export const MTU = 500;
// Largest plaintext one encrypted packet carries (RNS Packet.ENCRYPTED_MDU)
export const ENCRYPTED_MDU = 383;

export function pack({ headerType = HEADER_1, contextFlag = 0, transportType = BROADCAST, destType, packetType,
                       hops = 0, transportId = null, destHash, context = CTX.NONE, data }) {
  const flags = (headerType << 6) | (contextFlag << 5) | (transportType << 4) | (destType << 2) | packetType;
  const raw = concat(Uint8Array.of(flags, hops), headerType === HEADER_2 ? transportId : new Uint8Array(0),
                     destHash, Uint8Array.of(context), data);
  if (raw.length > MTU) throw new RangeError(`packet of ${raw.length} bytes exceeds the ${MTU}-byte MTU`);
  return raw;
}

export function unpack(raw) {
  if (raw.length < 19) throw new RangeError("packet too short");
  const f = raw[0];
  const p = {
    raw, flags: f, headerType: (f >> 6) & 1, contextFlag: (f >> 5) & 1, transportType: (f >> 4) & 1,
    destType: (f >> 2) & 3, packetType: f & 3, hops: raw[1],
  };
  let o = 2;
  if (p.headerType === HEADER_2) {
    if (raw.length < 35) throw new RangeError("packet too short");
    p.transportId = raw.slice(2, 18); o = 18;
  }
  p.destHash = raw.slice(o, o + 16);
  p.context = raw[o + 16];
  p.data = raw.slice(o + 17);
  return p;
}

export function hashablePart(raw) {
  const header2 = (raw[0] >> 6) & 1;
  return concat(Uint8Array.of(raw[0] & 0x0f), raw.subarray(header2 ? 18 : 2));
}
export const packetHash = (raw) => sha256(hashablePart(raw));

/** Rewrites a header-1 packet to go via a transport node, as RNS Transport.outbound does. */
export function viaTransport(raw, transportId) {
  return concat(Uint8Array.of((HEADER_2 << 6) | (TRANSPORT << 4) | (raw[0] & 0x0f), raw[1]), transportId, raw.subarray(2));
}
