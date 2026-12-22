// stamp-worker.js - one Web Worker's share of a stamp search.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import { newMiner } from "./sha256-simd.js";

self.onmessage = (e) => {
  const { material, target, stampLen, seed } = e.data;
  const miner = newMiner(new Uint8Array(material), stampLen, target, new Uint8Array(seed));
  let attempts = 0, told = performance.now();
  for (;;) {
    const s = miner.run(50000);
    attempts += 50000;
    if (s) { self.postMessage({ stamp: s }); return; }
    if (performance.now() - told > 150) { self.postMessage({ attempts }); told = performance.now(); }
  }
};
