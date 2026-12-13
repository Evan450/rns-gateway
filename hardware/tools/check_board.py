# check_board.py - the gate a board must pass before it is exported for ordering.
# Copyright (C) 2026 Discover! Interactive
#
# This program is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation, either version 3 of the License, or (at your option) any later
# version. See <https://www.gnu.org/licenses/>.
"""Run KiCad's ERC and DRC on a project and fail on anything at all.

Passing means: zero ERC violations, zero DRC violations, zero unrouted
connections, zero schematic/PCB mismatches, and no rule switched off unless it
is listed in ALLOWED_IGNORES with a reason. Warnings count as failures: a
warning that is genuinely fine gets excluded in KiCad, and exclusions are
reported here so they stay visible.

    py -3.13 hardware/tools/check_board.py hardware/carrier/carrier.kicad_pro

Exit code 0 only when everything is clean.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CLI = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/bin/kicad-cli.exe"

# Rules that may be switched off in a project, each with the reason. Anything
# switched off and not listed here fails the check. Keep this short.
ALLOWED_IGNORES: dict[str, str] = {}


@dataclass
class Result:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def find_cli(explicit: str | None) -> Path:
    for cand in (explicit, os.environ.get("KICAD_CLI"), str(DEFAULT_CLI)):
        if cand and Path(cand).is_file():
            return Path(cand)
    raise SystemExit("kicad-cli not found: pass --cli or set KICAD_CLI")


def run_cli(cli: Path, args: list[str]) -> None:
    proc = subprocess.run([str(cli), *args], capture_output=True, text=True)
    # Without --exit-code-violations, a non-zero exit means kicad-cli itself failed.
    if proc.returncode != 0:
        raise RuntimeError(f"kicad-cli {' '.join(args[:2])} failed ({proc.returncode}):\n"
                           f"{proc.stdout}{proc.stderr}")


def _violation_line(v: dict) -> str:
    where = "; ".join(i.get("description", "") for i in v.get("items", [])[:2])
    return f"{v.get('severity', '?')} {v.get('type', '?')}: {v.get('description', '')}" + (
        f" [{where}]" if where else "")


def judge_ignores(kind: str, ignored: list[dict], allowed: dict[str, str], res: Result) -> None:
    for chk in ignored:
        key = chk.get("key", "?")
        if key in allowed:
            res.notes.append(f"{kind} rule off by policy: {key} ({allowed[key]})")
        else:
            res.problems.append(f"{kind} rule switched off in the project: {key} "
                                f"({chk.get('description', '')})")


def judge_erc(report: dict, allowed: dict[str, str], res: Result) -> None:
    judge_ignores("ERC", report.get("ignored_checks", []), allowed, res)
    for sheet in report.get("sheets", []):
        for v in sheet.get("violations", []):
            line = f"ERC {sheet.get('path', '/')}: " + _violation_line(v)
            if v.get("excluded"):
                res.notes.append("excluded " + line)
            else:
                res.problems.append(line)


def judge_drc(report: dict, allowed: dict[str, str], res: Result) -> None:
    judge_ignores("DRC", report.get("ignored_checks", []), allowed, res)
    for group, label in (("violations", "DRC"), ("unconnected_items", "unrouted"),
                         ("schematic_parity", "schematic/PCB mismatch")):
        for v in report.get(group, []):
            line = f"{label}: " + _violation_line(v)
            if v.get("excluded"):
                res.notes.append("excluded " + line)
            else:
                res.problems.append(line)


def judge_stats(stats: dict, res: Result) -> None:
    board = stats.get("board", {})
    if not board.get("has_outline"):
        res.problems.append("board has no closed outline on Edge.Cuts")
        return
    res.notes.append(
        f"board {board.get('width')} x {board.get('height')}, area {board.get('area')}, "
        f"parts cover {board.get('front_footprint_density')}% front / "
        f"{board.get('back_footprint_density')}% back")


def check(project: Path, cli: Path, allowed: dict[str, str] | None = None) -> Result:
    allowed = ALLOWED_IGNORES if allowed is None else allowed
    project = project.resolve()
    sch = project.with_suffix(".kicad_sch")
    pcb = project.with_suffix(".kicad_pcb")
    res = Result()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if sch.is_file():
            run_cli(cli, ["sch", "erc", "--format", "json", "--severity-all",
                          "--severity-exclusions", "-o", str(tmp / "erc.json"), str(sch)])
            judge_erc(json.loads((tmp / "erc.json").read_text(encoding="utf-8")), allowed, res)
        else:
            res.problems.append(f"no schematic: {sch.name}")
        if pcb.is_file():
            # --refill-zones without --save-board: zones are refilled for the check
            # only, so a stale fill can't hide a clearance error. The file is untouched.
            run_cli(cli, ["pcb", "drc", "--format", "json", "--severity-all",
                          "--severity-exclusions", "--schematic-parity", "--refill-zones",
                          "-o", str(tmp / "drc.json"), str(pcb)])
            judge_drc(json.loads((tmp / "drc.json").read_text(encoding="utf-8")), allowed, res)
            run_cli(cli, ["pcb", "export", "stats", "--format", "json",
                          "-o", str(tmp / "stats.json"), str(pcb)])
            judge_stats(json.loads((tmp / "stats.json").read_text(encoding="utf-8")), res)
        else:
            res.notes.append(f"no PCB yet ({pcb.name}): ERC only")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project", type=Path, help=".kicad_pro (or .kicad_sch/.kicad_pcb) path")
    ap.add_argument("--cli", help="path to kicad-cli")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # KiCad reports areas in mm²
    res = check(args.project, find_cli(args.cli))
    for n in res.notes:
        print("  note:", n)
    for p in res.problems:
        print("  FAIL:", p)
    print(f"{'PASS' if res.ok else 'FAIL'}: {args.project.name} - {len(res.problems)} problem(s)")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
