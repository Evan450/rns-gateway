// link.js - accepting Reticulum links, the way replies from Sideband arrive.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// LXMF clients deliver "directly" over a link by default. The initiator's link
// request carries its ephemeral X25519 key (stamped to the cost we announced),
// an Ed25519 key, and optionally 3 signalling bytes (MTU and mode). The link ID
// is the truncated hash of the request without those signalling bytes.
//
// We answer with an ephemeral key of our own, signed by our identity, both
// sides derive a 64-byte Token key with HKDF salted by the link ID, and from
// then on packets addressed to the link ID are encrypted with it. Each data
// packet we accept gets a proof (its hash, signed), which is what turns a
// Sideband message's tick into "delivered".
//
// Only what a message needs is here: no outgoing links, requests or resources.
import { concat, equal } from "./bytes.js";
import * as C from "./crypto.js";
import { unpack as mpUnpack } from "./msgpack.js";
import * as P from "./packet.js";
import { identityHash, truncated, verifyBy } from "./identity.js";
import { sha256 } from "./sha256.js";

export const PENDING = 0, ACTIVE = 2, CLOSED = 4;
const MODE_AES256_CBC = 0x01;

function signalling(mtu, mode) {
  const v = (mtu & 0x1fffff) + (((mode << 5) & 0xe0) << 16);
  return Uint8Array.of((v >> 16) & 0xff, (v >> 8) & 0xff, v & 0xff);
}

export class Link {
  /** Answers a link request to our destination. send(raw) puts a packet on the wire. */
  static async accept(pkt, identity, send) {
    const d = pkt.data;
    if (d.length !== 64 && d.length !== 67) return null;
    const link = new Link();
    link.peerPub = d.slice(0, 32);
    link.peerSigPub = d.slice(32, 64);
    let mtu = P.MTU, mode = MODE_AES256_CBC;
    if (d.length === 67) {
      mtu = ((d[64] << 16) | (d[65] << 8) | d[66]) & 0x1fffff;
      mode = (d[64] & 0xe0) >> 5;
      if (mode !== MODE_AES256_CBC) return null;
    }
    const hp = P.hashablePart(pkt.raw);
    link.id = truncated(sha256(d.length > 64 ? hp.subarray(0, hp.length - (d.length - 64)) : hp));
    link.identity = identity;
    link.send = send;
    link.status = PENDING;
    link.remoteIdentity = null;
    link.mtu = Math.min(mtu || P.MTU, P.MTU);

    const eph = await C.x25519Ephemeral();
    link.key = await C.hkdf(64, await C.x25519(eph.priv, link.peerPub), link.id, null);
    const sig = signalling(link.mtu, mode);
    const signature = await identity.sign(concat(link.id, eph.pub, identity.pub.subarray(32, 64), sig));
    send(P.pack({ destType: P.LINK, packetType: P.PROOF, destHash: link.id, context: P.CTX.LRPROOF,
                  data: concat(signature, eph.pub, sig) }));
    link.lastInbound = Date.now();
    return link;
  }

  async sendData(plaintext, context = P.CTX.NONE) {
    const data = context === P.CTX.KEEPALIVE ? plaintext : await C.tokenEncrypt(this.key, plaintext);
    const raw = P.pack({ destType: P.LINK, packetType: P.DATA, destHash: this.id, context, data });
    this.send(raw);
    return raw;
  }

  async prove(pkt) {
    const h = P.packetHash(pkt.raw);
    this.send(P.pack({ destType: P.LINK, packetType: P.PROOF, destHash: this.id,
                       data: concat(h, await this.identity.sign(h)) }));
  }

  close() {
    if (this.status === CLOSED) return;
    this.status = CLOSED;
    this.sendData(this.id, P.CTX.LINKCLOSE).catch(() => {});
    this.onclose?.();
  }

  /** Handles a packet addressed to this link. Calls this.ondata(plaintext) for messages. */
  async receive(pkt) {
    if (this.status === CLOSED) return;
    this.lastInbound = Date.now();
    if (pkt.packetType !== P.DATA) return;
    const c = pkt.context;
    if (c === P.CTX.KEEPALIVE) {
      if (pkt.data.length === 1 && pkt.data[0] === 0xff) await this.sendData(Uint8Array.of(0xfe), P.CTX.KEEPALIVE);
      return;
    }
    const plain = await C.tokenDecrypt(this.key, pkt.data);
    if (plain === null) return;
    if (c === P.CTX.LRRTT) {
      try { this.rtt = mpUnpack(plain); } catch { /* the value is advisory */ }
      this.status = ACTIVE;
      this.onestablished?.();
    } else if (c === P.CTX.NONE) {
      if (this.status === PENDING) { this.status = ACTIVE; this.onestablished?.(); }
      await this.prove(pkt);
      await this.ondata?.(plain, pkt);
    } else if (c === P.CTX.LINKIDENTIFY) {
      if (plain.length === 128) {
        const pub = plain.slice(0, 64);
        if (await verifyBy(pub, plain.slice(64, 128), concat(this.id, pub))) this.remoteIdentity = { pub, hash: identityHash(pub) };
      }
    } else if (c === P.CTX.LINKCLOSE) {
      if (equal(plain, this.id)) { this.status = CLOSED; this.onclose?.(); }
    } else if (c === P.CTX.RESOURCE_ADV) {
      // Too big for one packet: the booth can't take resources yet. Refuse
      // it the way RNS's Resource.reject does (the resource hash, sent back
      // as RESOURCE_RCL), so the sender fails at once instead of timing out.
      try {
        const adv = mpUnpack(plain);
        const h = adv instanceof Map ? adv.get("h") : null;
        if (h instanceof Uint8Array) await this.sendData(h, P.CTX.RESOURCE_RCL);
      } catch { /* malformed advertisement: nothing to refuse */ }
      this.onrefused?.();
    }
  }
}
