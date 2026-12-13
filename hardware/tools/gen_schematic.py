# gen_schematic.py - write a board's .kicad_sch from its design.py.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Generate the carrier board schematic from design.py.

Every symbol comes from KiCad's own libraries, embedded the way eeschema saves
them. Each connected pin gets a short wire and a net label; each unused pin gets
a no-connect flag; every net that feeds a power input gets a PWR_FLAG. The
result opens in KiCad like a hand-drawn sheet, and ERC checks it the same way.

    py -3.13 hardware/tools/gen_schematic.py hardware/carrier
"""
from __future__ import annotations

import math
import os
import sys
import uuid
from collections import defaultdict
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
# The board is a folder holding design.py: gen_schematic.py ../carrier
if len(sys.argv) < 2:
    raise SystemExit("usage: gen_schematic.py BOARD_DIR")
HERE = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(HERE))
import design  # noqa: E402
from design import PARTS, Part  # noqa: E402
from sexpr import Q, dump, find, find_all, parse  # noqa: E402

KICAD = Path(os.environ.get("KICAD_SHARE",
                            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/share/kicad"))
PROJECT = HERE.name
OUT = HERE / f"{PROJECT}.kicad_sch"
GRID = 2.54
STUB = 2.54

# Fixed namespace so regenerating an unchanged design gives an identical file.
NS = uuid.UUID("6b1d5e0a-3c2f-4b8e-9a51-2f0c7d4e8a11")


def uid(*parts) -> Q:
    return Q(str(uuid.uuid5(NS, "/".join(str(p) for p in parts))))


# --- library access -----------------------------------------------------------

_libs: dict[str, list] = {}


def lib_symbol(lib_id: str) -> list:
    """The symbol flattened (no 'extends') and renamed 'Lib:Name', as eeschema embeds it."""
    lib, name = lib_id.split(":")
    if lib not in _libs:
        _libs[lib] = parse((KICAD / "symbols" / f"{lib}.kicad_sym").read_text(encoding="utf-8"))
    syms = {s[1]: s for s in find_all(_libs[lib], "symbol")}
    if name not in syms:
        raise SystemExit(f"symbol {lib_id} not in KiCad's libraries")
    sym = syms[name]
    ext = find(sym, "extends")
    if ext:
        base = lib_symbol(f"{lib}:{ext[1]}")
        own_props = {p[1]: p for p in find_all(sym, "property")}
        out = [base[0], Q(lib_id)]
        for x in base[2:]:
            if isinstance(x, list) and x[0] == "property" and x[1] in own_props:
                out.append(own_props.pop(x[1]))
            elif isinstance(x, list) and x[0] == "symbol":
                out.append(["symbol", Q(x[1].replace(ext[1] + "_", name + "_", 1)), *x[2:]])
            else:
                out.append(x)
        out[2:2] = []  # keep order
        for p in own_props.values():
            out.append(p)
        return out
    out = [sym[0], Q(lib_id)]
    out += [x for x in sym[2:]]
    return out


def symbol_pins(sym: list) -> list[dict]:
    """Pins of unit 1 / all units: number, name, type, connection point, angle."""
    pins = []
    for unit in find_all(sym, "symbol"):
        unit_no = int(unit[1].rsplit("_", 2)[-2])  # "Name_U_B": U = unit, 0 = shared by all
        for p in find_all(unit, "pin"):
            at = find(p, "at")
            pins.append({
                "type": p[1], "unit": max(unit_no, 1),
                "x": float(at[1]), "y": float(at[2]), "angle": float(at[3]),
                "name": find(p, "name")[1],
                "number": find(p, "number")[1],
            })
    return pins


# --- layout -------------------------------------------------------------------

def snap(v: float) -> float:
    return round(round(v / 1.27) * 1.27, 4)


def place_positions(parts: list[Part]) -> dict[str, tuple[float, float]]:
    """A plain grid, in design order, wide enough for labels on both sides."""
    pos = {}
    col_w, row_h, cols = 60.96, 45.72, 6
    x0, y0 = 30.48, 40.64
    for i, p in enumerate(parts):
        big = p.lib.endswith(("BQ24650", "INA228", "DW01A")) or "Conn_01x08" in p.lib
        pos[p.ref] = (x0 + (i % cols) * col_w, y0 + (i // cols) * row_h + (5.08 if big else 0))
    return pos


def text_effects(justify=None, hide=False):
    eff = ["effects", ["font", ["size", "1.27", "1.27"]]]
    if justify:
        eff.append(["justify", *justify])
    out = []
    if hide:
        out.append(["hide", "yes"])
    out.append(eff)
    return out


def prop(name, value, x, y, hide=False, justify=None):
    return ["property", Q(name), Q(value), ["at", f"{x:g}", f"{y:g}", "0"],
            *text_effects(justify, hide)]


# --- build --------------------------------------------------------------------

def build() -> str:
    root = uid("root")
    lib_cache: dict[str, list] = {}
    items: list[list] = []
    nets: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    positions = place_positions(PARTS)
    problems = []

    def add_symbol(lib_id, ref, value, footprint, x, y, extra_props=()):
        """Place every unit of the symbol (side by side); return all pins with their offsets."""
        if lib_id not in lib_cache:
            lib_cache[lib_id] = lib_symbol(lib_id)
        pins = symbol_pins(lib_cache[lib_id])
        out = []
        for u in sorted({p["unit"] for p in pins}):
            ux = x + (u - 1) * 15.24
            unit_pins = [p for p in pins if p["unit"] == u]
            place_unit(lib_id, ref, value, footprint, ux, y, u, unit_pins, extra_props)
            out += [dict(p, ox=ux, oy=y) for p in unit_pins]
        return out

    def place_unit(lib_id, ref, value, footprint, x, y, unit, pins, extra_props):
        props = [
            prop("Reference", ref, x + 2.54, y - 7.62, justify=["left"]),
            prop("Value", value, x + 2.54, y - 5.08, justify=["left"]),
            prop("Footprint", footprint, x, y, hide=True),
            prop("Datasheet", "", x, y, hide=True),
            prop("Description", "", x, y, hide=True),
        ]
        for k, v in extra_props:
            if v:
                props.append(prop(k, v, x, y, hide=True))
        inst = ["symbol", ["lib_id", Q(lib_id)], ["at", f"{x:g}", f"{y:g}", "0"], ["unit", str(unit)],
                ["body_style", "1"], ["exclude_from_sim", "no"], ["in_bom", "yes"],
                ["on_board", "yes"], ["dnp", "no"], ["uuid", uid("sym", ref, unit)], *props]
        seen = set()
        for p in pins:
            if p["number"] in seen:
                continue
            seen.add(p["number"])
            inst.append(["pin", Q(p["number"]), ["uuid", uid("pin", ref, p["number"])]])
        inst.append(["instances", ["project", Q(PROJECT),
                                   ["path", Q(f"/{root}"), ["reference", Q(ref)], ["unit", str(unit)]]]])
        items.append(inst)

    def pin_point(_x, _y, p):
        return snap(p["ox"] + p["x"]), snap(p["oy"] - p["y"])

    def attach(ref, x, y, p, net):
        px, py = pin_point(x, y, p)
        a = math.radians(p["angle"])
        dx, dy = -math.cos(a), math.sin(a)  # outward, in sheet coordinates (y down)
        ex, ey = snap(px + dx * STUB), snap(py + dy * STUB)
        items.append(["wire", ["pts", ["xy", f"{px:g}", f"{py:g}"], ["xy", f"{ex:g}", f"{ey:g}"]],
                      ["stroke", ["width", "0"], ["type", "default"]], ["uuid", uid("w", ref, p["number"])]])
        if abs(dx) > abs(dy):
            angle, just = ("0", ["left", "bottom"]) if dx > 0 else ("180", ["right", "bottom"])
        else:
            angle, just = ("270", ["right", "bottom"]) if dy > 0 else ("90", ["left", "bottom"])
        items.append(["label", Q(net), ["at", f"{ex:g}", f"{ey:g}", angle],
                      *text_effects(just), ["uuid", uid("l", ref, p["number"])]])

    for part in PARTS:
        x, y = positions[part.ref]
        pins = add_symbol(part.lib, part.ref, part.value, part.footprint, x, y,
                          [("MPN", part.mpn), ("Note", part.note), ("Verify", part.verify)])
        by_number = {}
        for p in pins:
            by_number.setdefault(p["number"], []).append(p)
        by_name = defaultdict(list)
        for p in pins:
            by_name[p["name"]].append(p)
        used = set()
        for key, net in part.pins:
            cands = by_number.get(key) or by_name.get(key)
            if not cands:
                problems.append(f"{part.ref}: no pin {key!r} on {part.lib}")
                continue
            if key in by_name and len({c['number'] for c in by_name[key]}) > 1 and key not in by_number:
                problems.append(f"{part.ref}: pin name {key!r} is ambiguous, use the number")
                continue
            p = cands[0]
            if p["number"] in used:
                problems.append(f"{part.ref}: pin {p['number']} assigned twice")
            used.add(p["number"])
            attach(part.ref, x, y, p, net)
            nets[net].append((part.ref, p))
        for p in pins:
            if p["number"] not in used and p["type"] != "no_connect":
                px, py = pin_point(x, y, p)
                items.append(["no_connect", ["at", f"{px:g}", f"{py:g}"], ["uuid", uid("nc", part.ref, p["number"])]])
                used.add(p["number"])

    # Nets that feed a power input but have no power output get a PWR_FLAG.
    flags = 0
    fx, fy = 30.48, 40.64 + (len(PARTS) // 6 + 1) * 45.72 + 10.16
    for net, members in sorted(nets.items()):
        types = {p["type"] for _, p in members}
        if "power_in" in types and "power_out" not in types:
            ref = f"#FLG{flags + 1:02d}"
            x, y = fx + (flags % 8) * 30.48, fy + (flags // 8) * 20.32
            pins = add_symbol("power:PWR_FLAG", ref, "PWR_FLAG", "", x, y)
            attach(ref, x, y, pins[0], net)
            flags += 1

    singles = [n for n, m in nets.items() if len(m) < 2]
    if singles:
        problems.append(f"nets with only one pin: {singles}")
    if problems:
        raise SystemExit("design problems:\n  " + "\n  ".join(problems))

    sheet = ["kicad_sch", ["version", "20250901"], ["generator", Q("gen_schematic.py")],
             ["generator_version", Q("10.0")], ["uuid", root], ["paper", Q("A2")],
             ["title_block", ["title", Q(getattr(design, "TITLE", f"rns-gateway {PROJECT} board"))], ["rev", Q("A")],
              ["company", Q("Discover! Interactive")],
              ["comment", "1", Q("Generated from design.py by gen_schematic.py - edit design.py, not this file")]],
             ["lib_symbols", *lib_cache.values()], *items,
             ["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
    return dump(sheet) + "\n"


def write_lib_tables() -> None:
    """Project library tables naming exactly the KiCad libraries the design uses, so
    the project opens and checks the same on a machine where KiCad was never set up."""
    sym_libs = sorted({p.lib.split(":")[0] for p in PARTS} | {"power"})
    fp_libs = sorted({p.footprint.split(":")[0] for p in PARTS} | {"MountingHole"})
    sym = ["sym_lib_table", ["version", "7"]] + [
        ["lib", ["name", Q(n)], ["type", Q("KiCad")],
         ["uri", Q(f"${{KICAD10_SYMBOL_DIR}}/{n}.kicad_sym")], ["options", Q("")], ["descr", Q("")]]
        for n in sym_libs]
    fp = ["fp_lib_table", ["version", "7"]] + [
        ["lib", ["name", Q(n)], ["type", Q("KiCad")],
         ["uri", Q(f"${{KICAD10_FOOTPRINT_DIR}}/{n}.pretty")], ["options", Q("")], ["descr", Q("")]]
        for n in fp_libs]
    for p in fp_libs:
        if not (KICAD / "footprints" / f"{p}.pretty").is_dir():
            raise SystemExit(f"footprint library {p} not found")
    for part in PARTS:
        lib, name = part.footprint.split(":")
        if not (KICAD / "footprints" / f"{lib}.pretty" / f"{name}.kicad_mod").is_file():
            raise SystemExit(f"{part.ref}: footprint {part.footprint} not found")
    (HERE / "sym-lib-table").write_text(dump(sym) + "\n", encoding="utf-8")
    (HERE / "fp-lib-table").write_text(dump(fp) + "\n", encoding="utf-8")


def main() -> int:
    write_lib_tables()
    text = build()
    tmp = OUT.with_suffix(".kicad_sch.tmp")
    tmp.write_text(text, encoding="utf-8")
    if tmp.stat().st_size == 0:
        raise SystemExit("empty output, not replacing the schematic")
    tmp.replace(OUT)
    print(f"wrote {OUT.name}: {len(PARTS)} parts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
