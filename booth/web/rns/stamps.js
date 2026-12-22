// stamps.js - Reticulum 1.6 proof-of-work stamps: cost -> target, checking, and mining.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// A stamp of a given cost is a byte string s such that sha256(material || s),
// read as a big-endian number, is at most the cost's target, about
// 2^(256 - cost). Costs are fixed point with 8 fractional bits, and RNS turns
// the fraction into a mantissa from a 256-entry table of floor(2^33 * 2^(f/256)); that
// table is recomputed here, and the tests check all 256 entries against
// Python's.
//
// Announces need cost 23.5 on a default node (we mine to 25, as RNS does, so
// slightly stricter nodes accept us too), path requests 15.8, and link requests
// whatever the destination announced.
import { concat, random } from "./bytes.js";
import { sha256 } from "./sha256.js";
import { newMiner } from "./sha256-simd.js";

export const COST_FP_BITS = 8, COST_FP = 256, MANTISSA_BITS = 33, STAMP_COST_CAP = 100;
export const STAMP_LENGTH = 14;
export const DESTINATION_COST = 23.5, DESTINATION_VALUE = 25.0, PR_COST = 15.8, LR_COST = 12.5;
const WORKER_COST = 18;   // below this it's done in less time than workers take to start

export const TAB = Array.from({ length: COST_FP }, (_, f) => BigInt(Math.floor(2 ** MANTISSA_BITS * 2 ** (f / COST_FP))));

export function costToFp(cost) {
  return Math.max(0, Math.min(Math.floor(cost * COST_FP + 0.5), STAMP_COST_CAP * COST_FP));
}
/** Two bytes, integer part first: what an announce's extension carries for its link cost. */
export function costToBytes(cost) {
  const fp = costToFp(cost);
  return [(fp >> COST_FP_BITS) & 0xff, fp & 0xff];
}

export function targetFromCost(cost) {
  const fp = costToFp(cost);
  const rem = 256 * COST_FP - fp;
  const i = Math.floor(rem / COST_FP), f = rem % COST_FP;
  return (TAB[f] << BigInt(i)) >> BigInt(MANTISSA_BITS);
}

/** The target as 8 big-endian 32-bit words, clamped to 2^256 - 1. */
export function targetWords(cost) {
  let t = targetFromCost(cost);
  const max = (1n << 256n) - 1n;
  if (t > max) t = max;
  const w = [];
  for (let k = 7; k >= 0; k--) w.push(Number((t >> BigInt(32 * k)) & 0xffffffffn));
  return w;
}

function asBig(bytes) {
  let x = 0n;
  for (const b of bytes) x = (x << 8n) | BigInt(b);
  return x;
}

export function stampValid(stamp, cost, material) {
  return asBig(sha256(concat(material, stamp))) <= targetFromCost(cost);
}

const now = () => (globalThis.performance ? performance.now() : Date.now());

/**
 * Mines a stamp. In a browser it spreads a big one over Web Workers, one per
 * core. Small ones, and all of them under Node, run in slices on this thread:
 * each worker asks the box for its files, and a small stamp takes milliseconds.
 * onProgress(attempts) is called a few times a second. Resolves to the stamp.
 */
export async function mine(material, cost, { stampLen = STAMP_LENGTH, onProgress, signal, workers } = {}) {
  const target = targetWords(cost);
  const nWorkers = workers ?? (typeof Worker !== "undefined" ? Math.max(1, Math.min(8, (navigator.hardwareConcurrency || 2) - 1)) : 0);
  if (nWorkers > 0 && cost >= WORKER_COST) return mineInWorkers(material, target, stampLen, nWorkers, onProgress, signal);

  const miner = newMiner(material, stampLen, target, random(stampLen));
  let attempts = 0, last = now();
  for (;;) {
    if (signal?.aborted) throw new DOMException("stamp mining cancelled", "AbortError");
    const s = miner.run(20000);
    attempts += 20000;
    if (s) return s;
    if (now() - last > 50) {
      onProgress?.(attempts);
      last = now();
      await new Promise((r) => setTimeout(r, 0));
    }
  }
}

function mineInWorkers(material, target, stampLen, n, onProgress, signal) {
  return new Promise((resolve, reject) => {
    const url = new URL("./stamp-worker.js", import.meta.url);
    const ws = [];
    const counts = new Array(n).fill(0);
    const stop = () => ws.forEach((w) => w.terminate());
    signal?.addEventListener("abort", () => { stop(); reject(new DOMException("stamp mining cancelled", "AbortError")); });
    for (let i = 0; i < n; i++) {
      const w = new Worker(url, { type: "module" });
      w.onmessage = (e) => {
        if (e.data.stamp) { stop(); resolve(new Uint8Array(e.data.stamp)); }
        else { counts[i] = e.data.attempts; onProgress?.(counts.reduce((a, b) => a + b, 0)); }
      };
      w.onerror = (e) => { stop(); reject(e); };
      w.postMessage({ material, target, stampLen, seed: random(stampLen) });
      ws.push(w);
    }
  });
}
