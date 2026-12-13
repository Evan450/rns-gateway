# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Tests for check_board.py: the judging logic on fake reports, and the whole
gate against a copy of a demo project that ships with KiCad (skipped when
KiCad isn't installed)."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_board as cb  # noqa: E402

DEMO = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/share/kicad/demos/stickhub"


def test_clean_reports_pass():
    res = cb.Result()
    cb.judge_erc({"ignored_checks": [], "sheets": [{"path": "/", "violations": []}]}, {}, res)
    cb.judge_drc({"ignored_checks": [], "violations": [], "unconnected_items": [],
                  "schematic_parity": []}, {}, res)
    cb.judge_stats({"board": {"has_outline": True, "width": "1", "height": "2"}}, res)
    assert res.ok, res.problems


def test_warning_fails_and_exclusion_is_only_noted():
    res = cb.Result()
    cb.judge_erc({"sheets": [{"path": "/", "violations": [
        {"severity": "warning", "type": "pin_not_driven", "description": "x", "items": []},
        {"severity": "error", "type": "y", "description": "z", "items": [], "excluded": True},
    ]}]}, {}, res)
    assert len(res.problems) == 1 and "pin_not_driven" in res.problems[0]
    assert any("excluded" in n for n in res.notes)


def test_unrouted_and_parity_fail():
    res = cb.Result()
    cb.judge_drc({"violations": [], "unconnected_items": [{"type": "unconnected_items"}],
                  "schematic_parity": [{"type": "missing_footprint"}]}, {}, res)
    assert len(res.problems) == 2


def test_switched_off_rule_fails_unless_allowed():
    ignored = [{"key": "courtyards_overlap", "description": "Courtyards overlap"}]
    res = cb.Result()
    cb.judge_drc({"ignored_checks": ignored}, {}, res)
    assert not res.ok
    res = cb.Result()
    cb.judge_drc({"ignored_checks": ignored}, {"courtyards_overlap": "test"}, res)
    assert res.ok


def test_missing_outline_fails():
    res = cb.Result()
    cb.judge_stats({"board": {"has_outline": False}}, res)
    assert not res.ok


# --- against real KiCad -------------------------------------------------------

def _cli():
    try:
        return cb.find_cli(None)
    except SystemExit:
        return None


needs_kicad = pytest.mark.skipif(_cli() is None or not DEMO.is_dir(), reason="KiCad 10 not installed")


def _demo_copy(tmp_path: Path) -> Path:
    dst = tmp_path / "stickhub"
    shutil.copytree(DEMO, dst)
    return dst / "StickHub.kicad_pro"


def _drop_first(text: str, head: str) -> str:
    """Remove the first balanced s-expression that starts with `head`."""
    start = text.index(head)
    depth = 0
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[:start] + text[i + 1:]
    raise ValueError("unbalanced")


def _demo_ignores(project: Path) -> dict[str, str]:
    import json
    import tempfile
    cli = _cli()
    with tempfile.TemporaryDirectory() as t:
        out = Path(t)
        cb.run_cli(cli, ["pcb", "drc", "--format", "json", "-o", str(out / "d.json"),
                         str(project.with_suffix(".kicad_pcb"))])
        cb.run_cli(cli, ["sch", "erc", "--format", "json", "-o", str(out / "e.json"),
                         str(project.with_suffix(".kicad_sch"))])
        keys = [c["key"] for f in ("d.json", "e.json")
                for c in json.loads((out / f).read_text(encoding="utf-8"))["ignored_checks"]]
    return {k: "demo's own setting" for k in keys}


@needs_kicad
def test_demo_passes_with_its_own_switched_off_rules(tmp_path):
    proj = _demo_copy(tmp_path)
    res = cb.check(proj, _cli(), _demo_ignores(proj))
    assert res.ok, res.problems
    assert any("area" in n for n in res.notes)


@needs_kicad
def test_demo_fails_under_default_policy(tmp_path):
    # The demo switches off courtyard-overlap checking, among others. Our policy
    # allows nothing switched off, so the same clean board must fail.
    res = cb.check(_demo_copy(tmp_path), _cli())
    assert not res.ok
    assert any("courtyards_overlap" in p for p in res.problems)


@needs_kicad
def test_removed_track_is_caught_as_unrouted(tmp_path):
    proj = _demo_copy(tmp_path)
    pcb = proj.with_suffix(".kicad_pcb")
    before = pcb.read_bytes()
    # Strip every track. (Dropping just one isn't enough: on this board the
    # ground pour reconnects most single gaps, which is correct behaviour.)
    text = pcb.read_text(encoding="utf-8")
    while "(segment" in text:
        text = _drop_first(text, "(segment")
    pcb.write_text(text, encoding="utf-8")
    res = cb.check(proj, _cli(), _demo_ignores(proj))
    assert not res.ok
    assert any(p.startswith("unrouted") for p in res.problems), res.problems
    assert pcb.read_bytes() != before  # sanity: the copy, not KiCad's demo, was edited
