// announce.js - making and reading Reticulum announces, with RNS 1.6 stamps.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Announce data: public key (64) | name hash (10) | random hash (10)
//                [| ratchet (32) when the context flag is set] | signature (64) | app data
// The random hash is 5 random bytes then the time as a 5-byte big-endian
// integer. The signature covers destination hash, public key, name hash,
// random hash, ratchet and app data. Since RNS 1.6 the app data ends with an
// extension: 0xC1, a flags byte, a 14-byte stamp over
// (destination hash | public key | name hash), and the link request cost the
// destination asks for (fraction byte, then integer byte, last).
import { concat, equal, random } from "./bytes.js";
import { destinationHash, identityHash, verifyBy } from "./identity.js";
import * as P from "./packet.js";
import { costToBytes, STAMP_LENGTH } from "./stamps.js";

export const EXT_MARKER = 0xc1;
export const EXT_LENGTH = 2 + STAMP_LENGTH + 2;

export const stampMaterial = (destHash, pub, nh) => concat(destHash, pub, nh);

function randomHash() {
  const t = Math.floor(Date.now() / 1000);
  const tb = new Uint8Array(5);
  for (let i = 4, x = t; i >= 0; i--, x = Math.floor(x / 256)) tb[i] = x & 0xff;
  return concat(random(5), tb);
}

/** A complete announce packet for our destination. */
export async function makeAnnounce(identity, nh, appData, stamp, { linkCost, pathResponse = false } = {}) {
  const destHash = destinationHash(nh, identity.hash);
  const [ci, cf] = costToBytes(linkCost);
  const app = concat(appData || new Uint8Array(0), Uint8Array.of(EXT_MARKER, 0x00), stamp, Uint8Array.of(cf, ci));
  const rh = randomHash();
  const signature = await identity.sign(concat(destHash, identity.pub, nh, rh, app));
  return P.pack({
    destType: P.SINGLE, packetType: P.ANNOUNCE, destHash,
    context: pathResponse ? P.CTX.PATH_RESPONSE : P.CTX.NONE,
    data: concat(identity.pub, nh, rh, signature, app),
  });
}

/**
 * Reads an announce packet (already unpacked). Checks the signature and that
 * the destination hash belongs to the key; the stamp was the transport node's
 * job. Returns null if anything doesn't hold.
 */
export async function readAnnounce(pkt) {
  const d = pkt.data;
  if (d.length < 64 + 10 + 10 + 64) return null;
  const pub = d.slice(0, 64), nh = d.slice(64, 74), rh = d.slice(74, 84);
  let o = 84, ratchet = null;
  if (pkt.contextFlag) { ratchet = d.slice(o, o + 32); o += 32; }
  const signature = d.slice(o, o + 64);
  if (signature.length !== 64) return null;
  const app = d.slice(o + 64);
  const idHash = identityHash(pub);
  if (!equal(destinationHash(nh, idHash), pkt.destHash)) return null;
  if (!(await verifyBy(pub, signature, concat(pkt.destHash, pub, nh, rh, ratchet || new Uint8Array(0), app)))) return null;
  let appData = app, linkCost = null, stamped = false;
  if (app.length >= EXT_LENGTH && app[app.length - EXT_LENGTH] === EXT_MARKER) {
    const ext = app.slice(app.length - EXT_LENGTH);
    linkCost = (ext[EXT_LENGTH - 1] & 0x7f) + ext[EXT_LENGTH - 2] / 256;
    appData = app.slice(0, app.length - EXT_LENGTH);
    stamped = true;
  }
  let emitted = 0;
  for (let i = 5; i < 10; i++) emitted = emitted * 256 + rh[i];
  return {
    destHash: pkt.destHash, pub, nameHash: nh, identityHash: idHash, ratchet,
    appData: appData.length ? appData : null, linkCost, stamped, emitted,
    hops: pkt.hops, transportId: pkt.transportId || null, pathResponse: pkt.context === P.CTX.PATH_RESPONSE,
  };
}
