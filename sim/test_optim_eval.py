# test_optim_eval.py - keep optim_report.md's headline claims true as the learner changes.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""A cut-down run of optim_eval.study (21 days, 2 seeds, fresh traces) with the
firmware's default settings. The bounds are looser than the report's numbers,
because shorter traces are noisier, but they fail if the learner stops paying
its way or the guard stops containing it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "firmware" / "test" / "host"))
import corelib  # noqa: E402

import optim_eval as E  # noqa: E402


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    if not corelib.find_cc():
        pytest.skip("no C compiler")
    lib = corelib.build(tmp_path_factory.mktemp("core"))
    return E.study(days=21, seeds=(11, 12), lib=lib)


def saving(r):
    return E.pct(r["agg"]["learner"].cost, r["agg"]["preset"].cost)


def test_the_guard_keeps_the_learner_close_to_the_preset_everywhere(rows):
    worst = min(rows, key=saving)
    assert saving(worst) > -2.0, f"{worst['site'].name} miss={worst['miss']}: {saving(worst):.2f}%"


def test_the_learner_pays_when_the_preset_is_far_off(rows):
    for r in rows:
        if r["miss"] == 10.0:
            # 21-day traces: commuter, the slowest learner, gave 7.8% (2026-12-09;
            # it learns more slowly than over the report's 56 days)
            assert saving(r) > 5.0, f"{r['site'].name}: {saving(r):.2f}%"


def test_the_break_even_preset_beats_the_two_minute_guess_where_it_should(rows):
    for r in rows:
        if r["miss"] in (10.0, 200.0):
            assert E.pct(r["agg"]["preset"].cost, r["agg"]["guess"].cost) > 5.0


def test_nothing_beats_the_hindsight_ceiling(rows):
    for r in rows:
        a = r["agg"]
        assert a["bestctx"].cost <= a["learner"].cost * 1.0001
        assert a["bestctx"].cost <= a["preset"].cost * 1.0001
