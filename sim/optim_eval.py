# optim_eval.py - run the firmware's WiFi timeout learner against simulated booth traffic.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""How much does learning the WiFi timeout actually save over the preset?

Generates weeks of booth traffic for several kinds of site, then replays the
idle gaps through:
  - every fixed timeout, including the 2-minute preset;
  - the break-even ("ski rental") timeout, T = (wake + miss) / on-power, the
    textbook 2-competitive answer when you know the costs but not the traffic;
  - the learner: firmware/components/gw_core/src/gw_optim.c, built into a DLL
    and called through ctypes, so this is the code the chip will run;
  - two hindsight oracles, which see the whole trace first: the best single
    timeout, and the best timeout per context. Nothing online can beat the
    second; it is the ceiling.

Energy figures are assumptions until the board is measured (VERIFY): the
access point costs 0.28 W more than WiFi off (75 mA at 3.7 V) and a restart
1.7 J. What a visitor finding WiFi off "costs" (miss_j) is a value judgement,
so every result is given at three settings of it.

    python optim_eval.py              # writes optim_report.md next to this file
"""
from __future__ import annotations

import math
import random
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "firmware" / "test" / "host"))
import corelib  # noqa: E402

DAY = 86400.0
ON_W, WAKE_J, LOW_X = 0.28, 1.7, 3.0
NEVER = 0xFFFFFFFF


# --- traffic -----------------------------------------------------------------------

def rate_cafe(h, weekend):
    r = 3.0 if 8 <= h < 20 else 1.0 if 20 <= h < 23 else 0.05
    return r * (1.5 if weekend else 1.0)


def rate_trail(h, weekend):
    return (2.0 if weekend else 0.6) if 6 <= h < 18 else 0.01


def rate_commuter(h, weekend):
    r = 6.0 if h in (7, 8, 16, 17) else 0.5 if 6 <= h < 20 else 0.02
    return r * (0.3 if weekend else 1.0)


@dataclass
class Site:
    name: str
    what: str
    rate: object            # (hour, weekend, day) -> visitors per hour
    clock: bool = True


SITES = [
    Site("cafe", "busy by day, quiet at night, busier at weekends",
         lambda h, w, d: rate_cafe(h, w)),
    Site("trailhead", "a few walkers by day, crowds at weekends, nobody at night",
         lambda h, w, d: rate_trail(h, w)),
    Site("commuter", "rush-hour peaks on weekdays",
         lambda h, w, d: rate_commuter(h, w)),
    Site("seasonal", "a cafe for four weeks, then it closes and only walkers come",
         lambda h, w, d: rate_cafe(h, w) if d < 28 else rate_trail(h, w)),
    Site("no-clock cafe", "the cafe, but the box never learns the time of day",
         lambda h, w, d: rate_cafe(h, w), clock=False),
]


def visits(site: Site, days: int, rnd: random.Random) -> list[float]:
    """Visitor arrival times (s), a Poisson process thinned to the hourly rate."""
    peak = max(site.rate(h, w, d) for h in range(24) for w in (0, 1) for d in (0, days - 1))
    t, out = 0.0, []
    while True:
        t += rnd.expovariate(peak / 3600.0)
        if t >= days * DAY:
            return out
        d = int(t // DAY)
        if rnd.random() < site.rate(int(t % DAY // 3600), d % 7 >= 5, d) / peak:
            out.append(t)


def activity(arrivals: list[float], rnd: random.Random) -> list[float]:
    """Each visitor does a handful of things: reading, typing, and sometimes
    waiting minutes for a reply to come back over LoRa."""
    ev = []
    for a in arrivals:
        t = a
        for _ in range(1 + int(rnd.expovariate(1 / 3.5))):
            ev.append(t)
            if rnd.random() < 0.3:
                t += rnd.uniform(120, 480)                       # waiting on LoRa
            else:
                t += rnd.lognormvariate(math.log(45), 0.8)       # reading, typing
    ev.sort()
    return ev


@dataclass
class Gap:
    start: float
    length_ms: int
    hour: int
    low: bool


def gaps(site: Site, days: int, seed: int) -> list[Gap]:
    rnd = random.Random(seed)
    cloudy = {d for d in range(days) if rnd.random() < 0.25}   # battery runs low those nights
    ev = activity(visits(site, days, rnd), rnd)
    out = []
    for a, b in zip(ev, ev[1:]):
        d, h = int(a // DAY), int(a % DAY // 3600)
        low = (d in cloudy and h >= 20) or ((d - 1) in cloudy and h < 8)
        out.append(Gap(a, max(1, int((b - a) * 1000)), h, low))
    return out


# --- policies ----------------------------------------------------------------------

def cost(t_ms, g_ms, low, miss_j):
    x = LOW_X if low else 1.0
    c = x * ON_W * min(g_ms, t_ms) / 1000.0
    return c + (x * WAKE_J + miss_j if g_ms > t_ms else 0.0)


def physical(t_ms, g_ms):
    """(radio-on joules, wakes) for one gap: what the battery and visitors see."""
    j = ON_W * min(g_ms, t_ms) / 1000.0
    if g_ms > t_ms:
        return j + WAKE_J, 1
    return j, 0


@dataclass
class Result:
    cost: float = 0.0
    joules: float = 0.0
    wakes: int = 0
    preset_share: float = 0.0

    def add(self, t_ms, g, miss_j):
        self.cost += cost(t_ms, g.length_ms, g.low, miss_j)
        j, w = physical(t_ms, g.length_ms)
        self.joules += j
        self.wakes += w


def run_fixed(t_ms, gs, miss_j):
    r = Result()
    for g in gs:
        r.add(t_ms, g, miss_j)
    return r


def run_preset(lib, gs, miss_j):
    """The firmware's fallback: the arm nearest break-even, per battery band."""
    o = corelib.Optimizer(lib, ON_W, WAKE_J, miss_j, LOW_X)
    arm = [o.arms_ms[o.preset_arm(b)] for b in (0, 1)]
    r = Result()
    for g in gs:
        r.add(arm[g.low], g, miss_j)
    return r


def run_learner(lib, gs, miss_j, clock, params=None):
    o = corelib.Optimizer(lib, ON_W, WAKE_J, miss_j, LOW_X)
    if params:
        o.params(**params)
    r, preset = Result(), 0
    for g in gs:
        ctx = o.context(g.hour if clock else -1, g.low)
        c = o.choose(ctx)
        r.add(c[0], g, miss_j)
        preset += c[3]
        o.observe(ctx, c, g.length_ms)
    r.preset_share = preset / max(len(gs), 1)
    return r


def run_oracles(arms, gs, miss_j, clock):
    best_single = min((run_fixed(a, gs, miss_j) for a in arms), key=lambda r: r.cost)
    by_ctx: dict = {}
    for g in gs:
        by_ctx.setdefault(((g.hour // 4) if clock else -1, g.low), []).append(g)
    per_ctx = Result()
    for sub in by_ctx.values():
        b = min((run_fixed(a, sub, miss_j) for a in arms), key=lambda r: r.cost)
        per_ctx.cost += b.cost
        per_ctx.joules += b.joules
        per_ctx.wakes += b.wakes
    return best_single, per_ctx


# --- the study -----------------------------------------------------------------------

MISSES = (10.0, 50.0, 200.0)
GUESS_MS = 120000   # the 2-minute timeout first guessed for the relay profile


def study(days=56, seeds=(1, 2, 3, 4, 5), misses=MISSES, lib=None, params=None):
    lib = lib or corelib.build(Path(tempfile.mkdtemp(prefix="gwopt-")))
    arms = [lib.host_opt_arm_ms(a) for a in range(8)]
    rows = []
    for site in SITES:
        traces = [gaps(site, days, s) for s in seeds]
        for miss in misses:
            agg = {k: Result() for k in ("guess", "preset", "learner", "best1", "bestctx")}
            pshare = 0.0
            for gs in traces:
                for key, r in (("guess", run_fixed(GUESS_MS, gs, miss)),
                               ("preset", run_preset(lib, gs, miss)),
                               ("learner", run_learner(lib, gs, miss, site.clock, params)),
                               *zip(("best1", "bestctx"), run_oracles(arms, gs, miss, site.clock))):
                    a = agg[key]
                    a.cost += r.cost
                    a.joules += r.joules
                    a.wakes += r.wakes
                    if key == "learner":
                        pshare += r.preset_share
            n_days = days * len(seeds)
            rows.append(dict(site=site, miss=miss, n_gaps=sum(map(len, traces)) / len(seeds),
                             agg=agg, n_days=n_days, preset_share=pshare / len(seeds)))
    return rows


def pct(a, b):
    return 100.0 * (b - a) / b if b else 0.0


def tune(lib, grid, days=28, seeds=(101, 102, 103)):
    """Pick the learner's settings on training traces only (never the report's
    seeds). Score: the learner's total cost relative to the preset's, summed
    over every site and miss setting, so no one case dominates."""
    import itertools
    keys = list(grid)
    traces = {(s.name, sd): gaps(s, days, sd) for s in SITES for sd in seeds}
    presets = {(k, m): run_preset(lib, gs, m).cost for k, gs in traces.items() for m in MISSES}
    scored = []
    for combo in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, combo))
        score = 0.0
        for (name, sd), gs in traces.items():
            clock = next(s.clock for s in SITES if s.name == name)
            for m in MISSES:
                score += run_learner(lib, gs, m, clock, params).cost / presets[((name, sd), m)]
        scored.append((score / (len(traces) * len(MISSES)), params))
    scored.sort(key=lambda x: x[0])
    return scored


def report(rows, days, seeds, params, tuned) -> str:
    out = ["# WiFi timeout optimizer: results",
           "",
           f"Generated by `optim_eval.py`: {days} simulated days per site, test seeds "
           f"{', '.join(map(str, seeds))}, the firmware's own `gw_optim.c` through ctypes. "
           "Energy figures are assumptions until the board is measured (0.28 W for the access "
           "point, 1.7 J a restart). Re-run the script after changing the learner or the assumptions.",
           "",
           f"Learner settings: {', '.join(f'{k}={v}' for k, v in params.items())}. {tuned}",
           "",
           "Columns:",
           "",
           "- **Guess** is the 2-minute timeout first proposed.",
           "- **Preset** is the firmware's fallback: the break-even timeout for the costs, "
           "per battery band.",
           "- **Saving** is the drop in total cost (radio energy, plus `miss` joules for every "
           "visitor who finds WiFi off).",
           "- **Of possible** is how much of the gap between the preset and the per-context "
           "hindsight oracle the learner closed. The oracle sees the whole trace first, so nothing "
           "online can beat it.",
           "- **On preset** is the share of gaps where the guard kept the preset in charge.",
           "",
           "| Site | miss (J) | Guess: Wh/day, wakes/day | Preset: Wh/day, wakes/day "
           "| Learner: Wh/day, wakes/day | Preset vs guess | Learner vs preset | Of possible | On preset |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a, nd = r["agg"], r["n_days"]
        gu, p, lr, oc = a["guess"], a["preset"], a["learner"], a["bestctx"]
        closed = (p.cost - lr.cost) / (p.cost - oc.cost) * 100 if p.cost > oc.cost * 1.0001 else float("nan")
        out.append(f"| {r['site'].name} | {r['miss']:.0f} "
                   f"| {gu.joules / 3600 / nd:.2f}, {gu.wakes / nd:.1f} "
                   f"| {p.joules / 3600 / nd:.2f}, {p.wakes / nd:.1f} "
                   f"| {lr.joules / 3600 / nd:.2f}, {lr.wakes / nd:.1f} "
                   f"| {pct(p.cost, gu.cost):+.1f}% | {pct(lr.cost, p.cost):+.1f}% "
                   f"| {closed:.0f}% | {r['preset_share'] * 100:.0f}% |")
    out += ["", "Sites:", ""]
    out += [f"- **{s.name}**: {s.what}." for s in SITES]
    out.append("")
    return "\n".join(out)


def main():
    lib = corelib.build(Path(tempfile.mkdtemp(prefix="gwopt-")))
    params, tuned = {}, "These are the defaults in gw_opt_init."
    if "--tune" in sys.argv:
        grid = dict(eta=[0.2, 0.5, 1.0, 2.0], share=[0.002, 0.01, 0.03],
                    decay=[0.95, 0.99], min_gaps=[10, 30], margin=[0.0, 0.03])
        scored = tune(lib, grid)
        for s, p in scored[:5]:
            print(f"{s:.4f}  {p}")
        print(f"worst {scored[-1][0]:.4f}  {scored[-1][1]}")
        params = scored[0][1]
        tuned = (f"Tuned with --tune over {len(scored)} combinations on separate training "
                 "traces (seeds 101-103, 28 days); the defaults in gw_opt_init should match.")
    days, seeds = 56, (1, 2, 3, 4, 5)
    rows = study(days, seeds, lib=lib, params=params or None)
    shown = params or dict(eta=0.2, share=0.002, decay=0.99, margin=-0.02, min_gaps=10)
    text = report(rows, days, seeds, shown, tuned)
    path = HERE / "optim_report.md"
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(path)
    print(text)


if __name__ == "__main__":
    main()
