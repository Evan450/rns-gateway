# test_route.py - checks for the carrier board's grid router.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The router's promise is clearance by construction; these hold it to that.

Plain numpy, no KiCad needed. The full proof is check_board.py's DRC on the
real board; these catch a broken router before a two-minute board run does.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from route import Result, Router, Shape, prune  # noqa: E402


def board_with_wall():
    """Two pads of net A with a pad of net B straight between them."""
    r = Router(0, 0, 20, 10)
    a1 = Shape("A", (0,), "rect", (3.0, 5.0, 1.0, 1.0))
    a2 = Shape("A", (0,), "rect", (17.0, 5.0, 1.0, 1.0))
    wall = Shape("B", (0,), "rect", (10.0, 5.0, 1.0, 6.0))
    for s in (a1, a2, wall):
        r.add(s, pad=True)
    return r, a1, a2, wall


def gap(track, shape):
    """Copper-to-copper distance between a routed track and a shape, sampled finely."""
    _, _, x1, y1, x2, y2, w = track
    n = max(int(math.hypot(x2 - x1, y2 - y1) / 0.01), 1)
    xs = np.array([x1 + (x2 - x1) * k / n for k in range(n + 1)])
    ys = np.array([y1 + (y2 - y1) * k / n for k in range(n + 1)])
    return float(shape.dist(xs, ys).min()) - w / 2


def test_routes_around_a_foreign_pad_with_clearance():
    r, a1, a2, wall = board_with_wall()
    r.join_tree("A", a1)
    assert r.connect("A", a2, 0.25)
    assert r.result.tracks
    for t in r.result.tracks:
        if t[1] == 0:
            assert gap(t, wall) >= r.clr - 1e-6, t


def test_tracks_keep_off_the_board_edge():
    r, a1, a2, _ = board_with_wall()
    r.join_tree("A", a1)
    assert r.connect("A", a2, 0.25)
    for (_, _, x1, y1, x2, y2, w) in r.result.tracks:
        for (x, y) in ((x1, y1), (x2, y2)):
            assert r.edge + w / 2 - 1e-6 <= x <= 20 - r.edge - w / 2 + 1e-6
            assert r.edge + w / 2 - 1e-6 <= y <= 10 - r.edge - w / 2 + 1e-6


def test_fully_walled_pad_fails_instead_of_shorting():
    r = Router(0, 0, 20, 10)
    a1 = Shape("A", (0, 1), "rect", (3.0, 5.0, 1.0, 1.0))
    a2 = Shape("A", (0, 1), "rect", (17.0, 5.0, 1.0, 1.0))
    r.add(a1, pad=True); r.add(a2, pad=True)
    r.add(Shape("B", (0, 1), "rect", (10.0, 5.0, 1.0, 10.0)), pad=True)   # edge to edge, both layers
    r.join_tree("A", a1)
    assert not r.connect("A", a2, 0.25)
    assert not r.result.tracks


def test_rip_removes_a_net_completely():
    r, a1, a2, _ = board_with_wall()
    r.join_tree("A", a1)
    assert r.connect("A", a2, 0.25)
    r.rip("A")
    assert not r.result.tracks and not r.result.vias
    assert not any(s.routed for s in r.shapes)
    assert "A" not in r.tree


def _res(tracks, vias, pads=()):
    r = Result()
    r.tracks, r.vias, r.pads = list(tracks), list(vias), list(pads)
    return r


def test_prune_drops_an_unused_fanout_via_and_its_stub():
    # stub from a pad to a via, nothing on the back: both go
    r = _res([("A", 0, 1.0, 1.0, 2.5, 1.0, 0.25)], [("A", 2.5, 1.0)])
    assert prune(r) == 1
    assert r.vias == [] and r.tracks == []


def test_prune_keeps_a_via_a_front_track_runs_straight_through():
    # back track ends at the via; the front track passes over it mid-segment
    r = _res([("A", 1, 0.0, 0.0, 1.0, 1.0, 0.25), ("A", 0, 0.5, 1.5, 1.5, 0.5, 0.25)], [("A", 1.0, 1.0)])
    assert prune(r) == 0 and len(r.vias) == 1


def test_prune_keeps_a_via_dropped_inside_a_pad():
    # the route leaves a front pad straight down: the pad is the via's front connection
    pad = Shape("A", (0,), "rect", (1.0, 1.0, 1.0, 1.0))
    r = _res([("A", 1, 1.0, 1.0, 3.0, 1.0, 0.25)], [("A", 1.0, 1.0)], [pad])
    assert prune(r) == 0 and len(r.vias) == 1


def test_prune_never_touches_ground_vias():
    r = _res([], [("GND", 1.0, 1.0)])
    assert prune(r) == 0
