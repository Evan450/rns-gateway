# test_optim.py - the WiFi timeout learner (gw_optim.c), on the PC.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import math
import random

import pytest

from corelib import Optimizer

S = 1000


@pytest.fixture
def opt(core_lib):
    o = Optimizer(core_lib, on_w=0.28, wake_j=1.7, miss_j=50.0, low_x=3.0)
    o.params()
    return o


def feed(o, ctx, gaps):
    used = []
    for g in gaps:
        c = o.choose(ctx)
        used.append(c)
        o.observe(ctx, c, g)
    return used


def test_counterfactual_cost_matches_the_formula(opt):
    # 2 min timeout, 45 s gap: on for 45 s, no wake
    assert opt.cost(120 * S, 45 * S, False) == pytest.approx(0.28 * 45)
    # 2 min timeout, 10 min gap: on for 2 min, then a wake and a miss
    assert opt.cost(120 * S, 600 * S, False) == pytest.approx(0.28 * 120 + 1.7 + 50)
    # low battery triples the energy, not the visitor's inconvenience
    assert opt.cost(120 * S, 600 * S, True) == pytest.approx(3 * (0.28 * 120 + 1.7) + 50)
    # never-off arm never misses
    assert opt.cost(0xFFFFFFFF, 3600 * S, False) == pytest.approx(0.28 * 3600)


def test_new_context_uses_the_preset(opt):
    ctx = opt.context(10, False)
    used = feed(opt, ctx, [40 * S] * 9)
    assert all(c[3] == 1 and c[0] == 180 * S for c in used)   # under min_gaps: preset


def test_preset_is_the_break_even_timeout(core_lib):
    # T = (x*wake + miss) / (x*on): 184.6 s with a good battery -> 180 s arm;
    # 65.6 s with energy counted triple -> 60 s arm.
    o = Optimizer(core_lib, on_w=0.28, wake_j=1.7, miss_j=50.0, low_x=3.0)
    assert [o.arms_ms[o.preset_arm(b)] for b in (0, 1)] == [180 * S, 60 * S]
    # miss 10 J: 41.8 s, nearer 30 s than 60 s on a log scale
    o = Optimizer(core_lib, on_w=0.28, wake_j=1.7, miss_j=10.0, low_x=3.0)
    assert o.arms_ms[o.preset_arm(0)] == 30 * S
    # it never picks "never" by itself, however dear a miss is
    o = Optimizer(core_lib, on_w=0.28, wake_j=1.7, miss_j=1e6, low_x=3.0)
    assert o.arms_ms[o.preset_arm(0)] == 900 * S


def test_short_gaps_rule_out_the_shortest_timeout(opt):
    # Every gap is under 30 s, so every timeout from 30 s up costs the same
    # (on for the whole gap, never misses) and only 10 s is worse. The learner
    # must drop 10 s and treat the rest as the tie they are.
    ctx = opt.context(10, False)
    rnd = random.Random(1)
    feed(opt, ctx, [rnd.uniform(12, 25) * S for _ in range(200)])
    w = opt.weights(ctx)
    assert w[0] < 0.01
    assert max(w[1:]) - min(w[1:]) < 1e-3
    used = feed(opt, ctx, [15 * S] * 50)
    # merely equal to the preset is not enough to take over (margin -2%)
    assert all(c[3] and c[0] == 180 * S for c in used)
    assert all(c[2] != 0 for c in used)         # and its own pick is never 10 s


def test_learns_that_long_gaps_mean_switch_off_fast(opt):
    # Visitors 1-3 hours apart: no timeout catches the next one, so the
    # cheapest is the shortest.
    ctx = opt.context(2, False)
    rnd = random.Random(2)
    feed(opt, ctx, [rnd.uniform(3600, 10800) * S for _ in range(150)])
    w = opt.weights(ctx)
    assert max(range(8), key=w.__getitem__) == 0


def test_contexts_learn_separately(opt):
    day, night = opt.context(12, False), opt.context(1, False)
    feed(opt, day, [20 * S] * 100)
    feed(opt, night, [7200 * S] * 100)
    wd, wn = opt.weights(day), opt.weights(night)
    assert max(range(8), key=wd.__getitem__) == 1
    assert max(range(8), key=wn.__getitem__) == 0
    assert opt.weights(opt.context(18, False)) == pytest.approx([1 / 8] * 8)


def test_clock_unknown_and_battery_bands_are_their_own_contexts(opt):
    ctxs = {opt.context(h, low) for h in range(24) for low in (False, True)}
    ctxs |= {opt.context(-1, False), opt.context(-1, True)}
    assert len(ctxs) == 14
    assert opt.context(-1, False) not in {opt.context(h, False) for h in range(24)}


def test_fixed_share_tracks_a_change(opt):
    ctx = opt.context(14, False)
    feed(opt, ctx, [20 * S] * 300)            # weeks of short gaps
    feed(opt, ctx, [7200 * S] * 150)          # then the site goes quiet
    w = opt.weights(ctx)
    # The tuned (steady) settings need ~109 two-hour gaps, about nine quiet
    # days, to leave the long timeouts behind (measured 2026-12-09); 150 gives
    # room. 10 s against 30 s is worth only ~5 J a gap, so their order can lag.
    assert w[0] + w[1] > 0.85
    assert sum(w[3:]) < 0.05
    assert min(w) >= 0.01 / 8 * 0.99           # nobody is ever written off


def test_falls_back_when_the_learner_does_worse_than_the_preset(opt):
    # An adversary: each gap is exactly what punishes the arm the learner picked.
    ctx = opt.context(9, False)
    opt.params(min_gaps=5)
    fell_back = 0
    for _ in range(400):
        c = opt.choose(ctx)
        t = opt.arms_ms[c[2]]
        gap = t + 1 if t < 0xFFFFFFFF else 3600 * S
        opt.observe(ctx, c, gap)
        fell_back += c[3]
    assert fell_back > 200   # the preset was in charge most of the time


def test_save_and_load_round_trip(opt, core_lib):
    ctx = opt.context(10, False)
    feed(opt, ctx, [20 * S] * 60)
    blob = opt.save()
    other = Optimizer(core_lib)
    assert other.load(blob)
    assert other.weights(ctx) == pytest.approx(opt.weights(ctx))


def test_damaged_state_is_refused_and_presets_return(opt, core_lib):
    ctx = opt.context(10, False)
    feed(opt, ctx, [20 * S] * 60)
    blob = bytearray(opt.save())
    blob[20] ^= 0x40                          # one flipped bit in a weight
    other = Optimizer(core_lib)
    assert not other.load(bytes(blob))
    assert other.weights(ctx) == pytest.approx([1 / 8] * 8)
    assert other.choose(ctx)[3] == 1          # preset again


def test_weights_stay_normalised_and_finite(opt):
    ctx = opt.context(20, True)
    rnd = random.Random(3)
    feed(opt, ctx, [rnd.choice([1, 50, 600, 7200, 86400]) * S for _ in range(2000)])
    w = opt.weights(ctx)
    assert sum(w) == pytest.approx(1.0, abs=1e-4)
    assert all(math.isfinite(x) and x > 0 for x in w)
