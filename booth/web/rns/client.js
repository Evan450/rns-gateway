// client.js - a booth visitor's Reticulum endpoint, talking to the box over a WebSocket.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The box treats each WebSocket as one more Reticulum interface: every binary
// frame is one raw packet, both ways. Everything that needs a key happens
// here, in the visitor's browser; the box only routes packets it can't read.
//
// What a transport node would normally do for a plain endpoint is small enough
// to do here: remember who announced and through which transport node, rewrite
// packets for anyone more than one hop away to go via that node, and match
// proofs to the messages they confirm.
import { concat, equal, hex, random } from "./bytes.js";
import { readAnnounce, makeAnnounce, stampMaterial } from "./announce.js";
import { destinationHash, encryptTo, Identity, nameHash, plainDestinationHash, verifyBy } from "./identity.js";
import { Link } from "./link.js";
import * as L from "./lxmf.js";
import * as P from "./packet.js";
import { DESTINATION_VALUE, LR_COST, mine, PR_COST, STAMP_LENGTH } from "./stamps.js";

const PATH_REQUEST_DEST = plainDestinationHash(nameHash("rnstransport", "path", "request"));
const PATH_WAIT_MS = 30000;

export class BoothClient extends EventTarget {
  constructor(identity, { displayName = "", announceStamp = null } = {}) {
    super();
    this.identity = identity;
    this.displayName = displayName;
    this.dest = destinationHash(L.NAME_HASH, identity.hash);
    this.announceStamp = announceStamp;
    this.instanceId = random(16);          // stands in for a transport identity in path requests
    this.paths = new Map();                // hex(dest) -> what its last announce said
    this.receipts = new Map();             // hex(truncated packet hash) -> pending delivery
    this.links = new Map();                // hex(link id) -> Link
    this.waiters = new Map();              // hex(dest) -> [resolve] waiting for a path
    this.seen = new Set();                 // packet hashes already handled (duplicates arrive)
    this.ws = null;
  }

  emit(type, detail) { this.dispatchEvent(new CustomEvent(type, { detail })); }

  // ---- connection ------------------------------------------------------------

  connect(url) {
    this.url = url;
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => { this.emit("status", { connected: true }); };
    ws.onclose = () => {
      this.emit("status", { connected: false });
      if (!this.closing) setTimeout(() => this.connect(url).catch(() => {}), 2000);
    };
    ws.onmessage = (e) => {
      if (e.data instanceof ArrayBuffer) this.handle(new Uint8Array(e.data)).catch((err) => this.emit("error", err));
    };
    this.ws = ws;
    return new Promise((resolve, reject) => {
      ws.addEventListener("open", () => resolve(), { once: true });
      ws.addEventListener("error", () => reject(new Error("can't reach the box")), { once: true });
    });
  }

  close() {
    this.closing = true;
    clearInterval(this.linkSweep);
    for (const link of this.links.values()) link.close();
    for (const list of this.waiters.values()) list.forEach((r) => r(null));
    this.waiters.clear();
    this.ws?.close();
  }

  get connected() { return this.ws?.readyState === 1; }

  transmit(raw) {
    if (!this.connected) throw new Error("not connected to the box");
    this.ws.send(raw);
  }

  // ---- announcing ourselves --------------------------------------------------

  /** Mines our announce stamp if we don't have one. The stamp doesn't depend on the display name. */
  async prepareStamp(onProgress) {
    if (!this.announceStamp) {
      const m = stampMaterial(this.dest, this.identity.pub, L.NAME_HASH);
      this.announceStamp = await mine(m, DESTINATION_VALUE, { onProgress });
    }
    return this.announceStamp;
  }

  async announce({ pathResponse = false } = {}) {
    await this.prepareStamp();
    const raw = await makeAnnounce(this.identity, L.NAME_HASH, L.announceAppData(this.displayName),
                                   this.announceStamp, { linkCost: LR_COST, pathResponse });
    this.transmit(raw);
    this.lastAnnounce = Date.now();
    return raw;
  }

  // ---- paths -----------------------------------------------------------------

  async requestPath(destHash) {
    const tag = random(16);
    const stamp = await mine(concat(destHash, tag), PR_COST, { stampLen: STAMP_LENGTH });
    this.transmit(P.pack({ destType: P.PLAIN, packetType: P.DATA, destHash: PATH_REQUEST_DEST,
                           data: concat(destHash, this.instanceId, tag, Uint8Array.of(0xc1, 0x00), stamp) }));
  }

  /** Resolves with the path entry, asking the network for it if needed. */
  async findPath(destHash, timeout = PATH_WAIT_MS) {
    const k = hex(destHash);
    if (this.paths.has(k)) return this.paths.get(k);
    let done = false;
    const found = new Promise((resolve) => {
      const list = this.waiters.get(k) || [];
      list.push((e) => { done = true; resolve(e); });
      this.waiters.set(k, list);
      setTimeout(() => { done = true; resolve(null); }, timeout);
    });
    // Ask again every 10 s while waiting: a request that arrives before the
    // box has heard of the destination is otherwise simply lost.
    (async () => {
      while (!done) {
        await this.requestPath(destHash).catch(() => {});
        for (let t = 0; t < 100 && !done; t++) await new Promise((r) => setTimeout(r, 100));
      }
    })();
    return found;
  }

  route(raw, entry) {
    // Directly attached (1 hop) goes as is; anything further goes via the
    // transport node that relayed its announce.
    return entry && entry.hops > 1 && entry.transportId ? P.viaTransport(raw, entry.transportId) : raw;
  }

  // ---- sending ---------------------------------------------------------------

  /**
   * Sends an LXMF message as one encrypted packet. Resolves once it's on the
   * wire with { id, delivered } where `delivered` resolves true when the
   * recipient's proof comes back.
   */
  async sendMessage(destHash, content, { title = "", onStage } = {}) {
    const bytes = new TextEncoder().encode(title + content).length;
    if (bytes > L.SINGLE_PACKET_MAX_CONTENT)
      throw new RangeError(`message is ${bytes} bytes; one packet carries ${L.SINGLE_PACKET_MAX_CONTENT}`);
    onStage?.("finding");
    const entry = await this.findPath(destHash);
    if (!entry) throw new Error("no path to that address yet");
    const timestamp = Date.now() / 1000;
    let stamp = null;
    if (entry.stampCost) {
      onStage?.("stamping");
      const id = L.messageId(this.dest, destHash, content, { title, timestamp });
      stamp = await mine(id, entry.stampCost, { stampLen: L.MESSAGE_STAMP_LENGTH });
    }
    onStage?.("sending");
    const msg = await L.makeMessage(this.identity, this.dest, destHash, content, { title, timestamp, stamp });
    const ciphertext = await encryptTo(entry.pub, msg.packed.subarray(16), entry.ratchet);
    const raw = P.pack({ destType: P.SINGLE, packetType: P.DATA, destHash, data: ciphertext });
    const ph = P.packetHash(raw);
    const delivered = new Promise((resolve) => {
      this.receipts.set(hex(ph.subarray(0, 16)), { hash: ph, pub: entry.pub, resolve, sent: Date.now() });
    });
    this.transmit(this.route(raw, entry));
    return { id: msg.id, delivered, packetHash: ph };
  }

  // ---- receiving -------------------------------------------------------------

  async handle(raw) {
    let pkt;
    try { pkt = P.unpack(raw); } catch { return; }
    const ph = hex(P.packetHash(raw));
    if (pkt.packetType !== P.ANNOUNCE) {
      if (this.seen.has(ph)) return;
      this.seen.add(ph);
      if (this.seen.size > 2000) this.seen.clear();
    }
    const k = hex(pkt.destHash);

    if (pkt.packetType === P.ANNOUNCE) return this.onAnnounce(pkt);
    if (pkt.destType === P.LINK || this.links.has(k)) {
      const link = this.links.get(k);
      if (link) await link.receive(pkt);
      return;
    }
    if (pkt.packetType === P.PROOF) return this.onProof(pkt);
    if (!equal(pkt.destHash, this.dest)) return;
    if (pkt.packetType === P.LINKREQUEST) return this.onLinkRequest(pkt);
    if (pkt.packetType === P.DATA && pkt.context === P.CTX.NONE) return this.onOpportunistic(pkt);
  }

  async onAnnounce(pkt) {
    const a = await readAnnounce(pkt);
    if (!a || equal(a.destHash, this.dest)) return;
    const k = hex(a.destHash);
    const old = this.paths.get(k);
    if (old && a.emitted < old.emitted) return;          // an older announce, replayed
    // RNS counts the hop onto this node when a packet arrives (Transport.inbound
    // does hops += 1); a peer the box relays to us is then 2 hops away and must
    // be sent to via the box.
    const entry = { ...a, hops: a.hops + 1, heard: Date.now() };
    if (equal(a.nameHash, L.NAME_HASH)) Object.assign(entry, L.readAnnounceAppData(a.appData), { lxmf: true });
    if (old && !entry.ratchet) entry.ratchet = old.ratchet;
    this.paths.set(k, entry);
    for (const resolve of this.waiters.get(k) || []) resolve(entry);
    this.waiters.delete(k);
    if (entry.lxmf) this.emit("peer", entry);
  }

  async onProof(pkt) {
    const r = this.receipts.get(hex(pkt.destHash));
    if (!r) return;
    let sig;
    if (pkt.data.length === 64) sig = pkt.data;
    else if (pkt.data.length === 96 && equal(pkt.data.subarray(0, 32), r.hash)) sig = pkt.data.subarray(32);
    else return;
    if (await verifyBy(r.pub, sig, r.hash)) {
      this.receipts.delete(hex(pkt.destHash));
      r.resolve(true);
    }
  }

  async deliver(packed, method) {
    const src = this.paths.get(hex(packed.subarray(16, 32)));
    const m = await L.readMessage(packed, src?.pub || null);
    if (!m || m.verified === false) return null;         // forged, or not for us
    m.method = method;
    m.sourceName = src?.displayName || null;
    this.emit("message", m);
    return m;
  }

  async onOpportunistic(pkt) {
    const plain = await this.identity.decrypt(pkt.data);
    if (!plain) return;
    const m = await this.deliver(concat(this.dest, plain), "packet");
    if (!m) return;
    const h = P.packetHash(pkt.raw);
    this.transmit(P.pack({ destType: P.SINGLE, packetType: P.PROOF, destHash: h.subarray(0, 16),
                           data: await this.identity.sign(h) }));
  }

  async onLinkRequest(pkt) {
    const link = await Link.accept(pkt, this.identity, (raw) => this.transmit(raw));
    if (!link) return;
    const k = hex(link.id);
    this.links.set(k, link);
    link.ondata = (plain) => this.deliver(plain, "link");
    link.onclose = () => this.links.delete(k);
    link.onrefused = () => this.emit("refused", { reason: "too-large" });
    // One sweep for all links: close any that has been silent for 10 minutes
    this.linkSweep ??= setInterval(() => {
      for (const l of this.links.values()) if (Date.now() - l.lastInbound > 600000) l.close();
    }, 60000);
  }
}

export { Identity };
