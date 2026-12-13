// stamp-worker.js - one Web Worker's share of a stamp search.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import { StampMiner } from "./sha256.js";

self.onmessage = (e) => {
  const { material, target, stampLen, seed } = e.data;
  const miner = new StampMiner(new Uint8Array(material), stampLen, target, new Uint8Array(seed));
  let attempts = 0;
  for (;;) {
    const s = miner.run(50000);
    attempts += 50000;
    if (s) { self.postMessage({ stamp: s }); return; }
    if (attempts % 500000 === 0) self.postMessage({ attempts });
  }
};
