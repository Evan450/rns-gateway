// lxmf.js - LXMF messages (the format Sideband, MeshChat and NomadNet speak).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// A message is: destination hash (16) | source hash (16) | signature (64) |
// msgpack([timestamp, title, content, fields(, stamp)]).
// Its ID is sha256(destination | source | packed payload without the stamp),
// and the signature covers destination | source | that payload | ID.
//
// Sent as one encrypted packet ("opportunistic"), the destination hash is left
// off because the packet header already carries it. Over a link, all of it is
// sent. Announces for LXMF carry msgpack([display name, stamp cost, features,
// precise stamp cost]); older peers put the bare display name there instead.
import { concat, equal, fromUtf8, utf8 } from "./bytes.js";
import { nameHash, verifyBy } from "./identity.js";
import { f64, pack, unpack } from "./msgpack.js";
import { sha256 } from "./sha256.js";

export const APP = "lxmf", ASPECT = "delivery";
export const NAME_HASH = nameHash(APP, ASPECT);
export const LXMF_OVERHEAD = 16 + 16 + 64 + 8 + 8;
// Most title + content + fields bytes one encrypted packet can carry (LXMF's ENCRYPTED_PACKET_MAX_CONTENT)
export const SINGLE_PACKET_MAX_CONTENT = 383 - LXMF_OVERHEAD + 16;
export const MESSAGE_STAMP_LENGTH = 32;

export function announceAppData(displayName) {
  // No features advertised: the booth can't take compressed resource transfers.
  return pack([displayName ? utf8.encode(displayName) : null, null, [], null]);
}

export function readAnnounceAppData(app) {
  if (!app || !app.length) return { displayName: null, stampCost: null };
  if ((app[0] >= 0x90 && app[0] <= 0x9f) || app[0] === 0xdc) {
    try {
      const d = unpack(app);
      const name = d[0] instanceof Uint8Array ? fromUtf8.decode(d[0]).replace(/\0/g, "").trim() : null;
      let cost = typeof d[3] === "number" ? d[3] : typeof d[1] === "number" ? d[1] : null;
      return { displayName: name || null, stampCost: cost && cost > 0 ? cost : null };
    } catch { return { displayName: null, stampCost: null }; }
  }
  return { displayName: fromUtf8.decode(app).trim() || null, stampCost: null };
}

/** Builds and signs a message. Returns { packed, id, payloadForStamp }. */
export async function makeMessage(source, sourceDest, destHash, content, { title = "", fields = new Map(), timestamp, stamp } = {}) {
  const payload = [f64(timestamp ?? Date.now() / 1000), utf8.encode(title), utf8.encode(content), fields];
  const hashed = concat(destHash, sourceDest, pack(payload));
  const id = sha256(hashed);
  const signature = await source.sign(concat(hashed, id));
  if (stamp) payload.push(stamp);
  return { packed: concat(destHash, sourceDest, signature, pack(payload)), id };
}

/** Just the message ID, for mining a stamp before signing. */
export function messageId(sourceDest, destHash, content, { title = "", fields = new Map(), timestamp }) {
  return sha256(concat(destHash, sourceDest, pack([f64(timestamp), utf8.encode(title), utf8.encode(content), fields])));
}

/**
 * Reads a packed message (with its destination hash in front). If the
 * sender's public key is known the signature is checked; otherwise
 * `verified` is null, as LXMF does for an unknown source.
 */
export async function readMessage(packed, sourcePub = null) {
  if (packed.length < 16 + 16 + 64 + 1) return null;
  const destHash = packed.slice(0, 16), sourceHash = packed.slice(16, 32), signature = packed.slice(32, 96);
  let packedPayload = packed.slice(96);
  let payload;
  try { payload = unpack(packedPayload); } catch { return null; }
  if (!Array.isArray(payload) || payload.length < 4) return null;
  let stamp = null;
  if (payload.length > 4) {
    stamp = payload[4];
    // LXMF re-packs the first four fields to rebuild what was signed; keep the
    // timestamp's type (float64 from every LXMF client, but check)
    const [ts, ...rest] = payload.slice(0, 4);
    packedPayload = pack([packedPayload[1] === 0xcb ? f64(ts) : ts, ...rest]);
  }
  const id = sha256(concat(destHash, sourceHash, packedPayload));
  const verified = sourcePub ? await verifyBy(sourcePub, signature, concat(destHash, sourceHash, packedPayload, id)) : null;
  const text = (b) => (b instanceof Uint8Array ? fromUtf8.decode(b) : typeof b === "string" ? b : "");
  return {
    destHash, sourceHash, id, verified, stamp,
    timestamp: Number(payload[0]), title: text(payload[1]), content: text(payload[2]),
    fields: payload[3] instanceof Map ? payload[3] : new Map(),
  };
}

export const sameHash = equal;
