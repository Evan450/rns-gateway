// bench_mine.mjs - how many stamp attempts per second one JS thread manages.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import { createHash, randomBytes } from "node:crypto";
import { sha256, StampMiner } from "../web/rns/sha256.js";
import { SimdMiner } from "../web/rns/sha256-simd.js";

// correctness first: against Node's own SHA-256 at every length that crosses a block edge
for (let n = 0; n < 200; n++) {
  const d = randomBytes(n);
  const a = Buffer.from(sha256(d)).toString("hex"), b = createHash("sha256").update(d).digest("hex");
  if (a !== b) throw new Error(`sha256 mismatch at length ${n}`);
}
const material = randomBytes(90);                 // an announce: dest + pubkey + name hash
for (const Miner of [StampMiner, SimdMiner]) {
  const miner = new Miner(material, 14, [0, 0, 0, 0, 0, 0, 0, 0], randomBytes(14));
  miner.run(400_000);                             // let the engine finish compiling it
  const N = 8_000_000;
  const t0 = performance.now();
  miner.run(N);
  const rate = N / ((performance.now() - t0) / 1000);
  console.log(`${Miner.name}: ${(rate / 1e6).toFixed(2)} M attempts/s on one thread; ` +
    [12.5, 15.8, 23.5, 25].map((cost) => `cost ${cost} in ${(2 ** cost / rate).toFixed(1)} s`).join(", ") + " on average");
}
