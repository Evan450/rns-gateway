# gen_pcb.py - build a board's .kicad_pcb from its schematic's netlist.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Place, route and pour a board, then save it for check_board.py.

Run with KiCad's own Python, which has pcbnew:

    %LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe gen_pcb.py

The netlist comes from the board's schematic through kicad-cli, so every footprint
is tied to its schematic symbol and DRC's schematic-parity check means
something. Placement is the board's layout.py PLACE table: hand-made, because where the
switching loop and the cell's thermistor sit is a design decision, not a
packing problem. Routing is route.py. The ground pours go on last.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pcbnew

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from route import Router, Shape, prune  # noqa: E402
from sexpr import parse, find, find_all  # noqa: E402

# The board to build is a folder holding design.py (its parts) and layout.py
# (where they go): gen_pcb.py ../carrier
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not _args:
    raise SystemExit("usage: gen_pcb.py BOARD_DIR [--place-only] [--no-pours]")
BOARD = Path(_args[0]).resolve()
PROJECT = BOARD.name
sys.path.insert(0, str(BOARD))
import layout as L  # noqa: E402

KICAD = Path(os.environ["LOCALAPPDATA"]) / "Programs/KiCad/10.0"
CLI = KICAD / "bin/kicad-cli.exe"
FPDIR = KICAD / "share/kicad/footprints"
PCB = BOARD / f"{PROJECT}.kicad_pcb"

OX, OY = 100.0, 100.0           # board origin on the KiCad page
W, H, CORNER = L.W, L.H, L.CORNER
PLACE, HOLES = L.PLACE, L.HOLES
FANOUT = getattr(L, "FANOUT", {})
POWER_NETS = set(L.POWER_NETS)
SILK = getattr(L, "SILK", [])   # (text, x, y, size)
POWER_W, SIGNAL_W = 0.8, 0.25
FINE_PAD = 0.9                  # a pad narrower than this can't take a full power track
NECK_W = 0.4                    # power track width into a small pad (SOT-23: 0.6 mm pads, 0.35 mm gaps)


# --- netlist -------------------------------------------------------------------

def read_netlist():
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / f"{PROJECT}.net"
        subprocess.run([str(CLI), "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(BOARD / f"{PROJECT}.kicad_sch")],
                       check=True, capture_output=True)
        tree = parse(out.read_text(encoding="utf-8"))
    comps = []
    for c in find(tree, "components")[1:]:
        if not (isinstance(c, list) and c[0] == "comp"):
            continue
        sp = find(c, "sheetpath")
        fields = {}
        for f in find_all(find(c, "fields") or [], "field"):
            name = str(find(f, "name")[1])
            if name not in ("Footprint", "Datasheet", "Description") and len(f) > 2:
                fields[name] = str(f[2])
        comps.append(dict(ref=str(find(c, "ref")[1]), value=str(find(c, "value")[1]),
                          footprint=str(find(c, "footprint")[1]), fields=fields,
                          path=str(find(sp, "tstamps")[1]) + str(find(c, "tstamps")[1])))
    nets = {}
    for n in find(tree, "nets")[1:]:
        if not (isinstance(n, list) and n[0] == "net"):
            continue
        name = str(find(n, "name")[1])
        nets[name] = [(str(find(nd, "ref")[1]), str(find(nd, "pin")[1])) for nd in find_all(n, "node")]
    return comps, nets


def short(net):
    return net[1:] if net.startswith("/") else net


# --- board ---------------------------------------------------------------------

def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def outline(board):
    r = CORNER
    def line(x1, y1, x2, y2):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1)); s.SetEnd(pt(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); board.Add(s)
    def arc(cx, cy, a0):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        s.SetCenter(pt(cx, cy))
        s.SetStart(pt(cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); board.Add(s)
    line(r, 0, W - r, 0); line(W, r, W, H - r); line(W - r, H, r, H); line(0, H - r, 0, r)
    arc(W - r, r, 270); arc(W - r, H - r, 0); arc(r, H - r, 90); arc(r, r, 180)


def load_fp(spec):
    lib, name = spec.split(":")
    fp = pcbnew.FootprintLoad(str(FPDIR / f"{lib}.pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint not found: {spec}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def hole_footprint(d):
    """The plain (no-copper) mounting-hole footprint for a drill size, e.g. 2.2 -> MountingHole_2.2mm_M2."""
    stem = f"MountingHole_{d:.1f}mm"
    names = sorted((f.stem for f in (FPDIR / "MountingHole.pretty").glob(stem + "*.kicad_mod")
                    if f.stem == stem or (f.stem.startswith(stem + "_M") and f.stem.count("_") == 2)),
                   key=len)
    if not names:
        raise SystemExit(f"no plain mounting-hole footprint for a {d} mm hole")
    return names[0]


def place(board, comps, nets):
    netinfo = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {(r, p): n for n, nodes in nets.items() for (r, p) in nodes}
    missing = [c["ref"] for c in comps if c["ref"] not in PLACE]
    extra = [r for r in PLACE if r not in {c["ref"] for c in comps}]
    if missing or extra:
        raise SystemExit(f"PLACE out of step with the schematic: missing {missing}, unknown {extra}")
    fps = {}
    for c in comps:
        fp = load_fp(c["footprint"])
        fp.SetReference(c["ref"]); fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        x, y, rot = PLACE[c["ref"]]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        # references go on the fab drawing, not the silkscreen: the board is
        # assembled by machine from the placement file, and silk crowded
        # between 0603 parts would only collide.
        fp.Reference().SetLayer(pcbnew.F_Fab)
        fp.Value().SetLayer(pcbnew.F_Fab)
        fp.Value().SetVisible(False)
        # some library footprints carry a placeholder "REF**" as free text on the
        # silkscreen (the 1TS009 switch does); it would be printed on the board as is
        for item in list(fp.GraphicalItems()):
            if isinstance(item, pcbnew.PCB_TEXT) and item.GetText() in ("REF**", "${REFERENCE}")                     and item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                fp.Remove(item)
        for k, v in c["fields"].items():
            fp.SetField(k, v)
            f = fp.GetField(k)
            f.SetLayer(pcbnew.F_Fab)
            f.SetVisible(False)
        for pad in fp.Pads():
            n = pin_net.get((c["ref"], pad.GetNumber()))
            if n is not None:
                pad.SetNet(netinfo[n])
        board.Add(fp)
        fps[c["ref"]] = fp
    for i, (x, y, d) in enumerate(HOLES, 1):
        hole = load_fp(f"MountingHole:{hole_footprint(d)}")
        hole.SetReference(f"H{i}")
        hole.SetBoardOnly(True)
        hole.SetExcludedFromBOM(True); hole.SetExcludedFromPosFiles(True)
        hole.Reference().SetLayer(pcbnew.F_Fab)
        hole.SetPosition(pt(x, y))
        board.Add(hole)
    return fps, netinfo


def courtyard_overlaps(fps):
    boxes = {r: fp.GetCourtyard(pcbnew.F_CrtYd).BBox() for r, fp in fps.items()}
    bad = []
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if boxes[a].Intersects(boxes[b]):
                ia = boxes[a].Intersect(boxes[b])
                if ia.GetWidth() > 0 and ia.GetHeight() > 0:
                    bad.append((a, b))
    return bad


# --- routing -------------------------------------------------------------------

def pad_shape(pad, net):
    """The pad as a router shape, in board-local mm."""
    c = pad.GetPosition()
    cx, cy = pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY
    bb = pad.GetBoundingBox()
    w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    layers = tuple(l for l, kl in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)) if pad.IsOnLayer(kl))
    if pad.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
        return Shape(net, layers, "circle", (cx, cy, w / 2))
    return Shape(net, layers, "rect", (cx, cy, w, h))


def route(board, fps, first=()):
    r = Router(0, 0, W, H, back_penalty=2.0)
    pads_by_net: dict[str, list] = {}
    for ref, fp in fps.items():
        for pad in fp.Pads():
            net = short(pad.GetNetname()) if pad.GetNetCode() > 0 else None
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                d = pcbnew.ToMM(pad.GetDrillSize().x)
                c = pad.GetPosition()
                cx, cy = pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY
                r.add(Shape(None, (0, 1), "circle", (cx, cy, d / 2), clearance=r.hclr))
                r.holes.append((cx, cy, d / 2))
                continue
            s = pad_shape(pad, net or f"~{ref}.{pad.GetNumber()}")
            r.add(s, pad=True)
            if pad.GetDrillSize().x > 0:
                c = pad.GetPosition()
                r.holes.append((pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY, pcbnew.ToMM(pad.GetDrillSize().x) / 2))
            if net and not net.startswith("unconnected"):
                pads_by_net.setdefault(net, []).append((ref, pad.GetNumber(), s, pad))
    for (x, y, d) in HOLES:
        # hole clearance, not track clearance: rev B found a track 0.225 mm from H2
        r.add(Shape(None, (0, 1), "circle", (x, y, d / 2), clearance=r.hclr), pad=True)
        r.holes.append((x, y, d / 2))

    def merge_same_pad(items):
        # footprints repeat a pad number for one physical pad (thermal vias, WAGO's two
        # pins per pole): one entry per distinct shape is enough to connect.
        out = []
        for it in items:
            if not any(o[0] == it[0] and o[1] == it[1] and o[2].p == it[2].p for o in out):
                out.append(it)
        return out

    def route_net(net):
        """Route every pad of one net; return the pads that could not be reached."""
        items = merge_same_pad(pads_by_net[net])
        failed = []
        if net == "GND":
            for (ref, num, s, pad) in items:
                if len(s.layers) == 2:
                    continue        # through-hole or via-in-pad: already on both pours
                # an exposed pad: same number as thermal vias that reach the back pour
                vias_of = {(it[0], it[1]) for it in items if len(it[2].layers) == 2}
                if (ref, num) in vias_of:
                    continue
                # a ground pin beside its own chip's exposed pad: join them directly
                eps = [it for it in items if it[0] == ref and (ref, it[1]) in vias_of
                       and it[2].kind == "rect" and len(it[2].layers) == 1]
                if eps and r.connect(net, s, SIGNAL_W, to_pad=max(eps, key=lambda it: it[2].p[2])[2]):
                    continue
                w = SIGNAL_W if min(s.p[2], s.p[3]) < FINE_PAD else 0.5
                if not (r.drop_via(net, s, w) or (w > SIGNAL_W and r.drop_via(net, s, SIGNAL_W))):
                    failed.append((ref, num, s))
            return failed
        if len(items) < 2:
            return failed
        big = [it for it in items if it[2].kind == "circle" or min(it[2].p[2], it[2].p[3]) >= FINE_PAD]
        fine = [it for it in items if it not in big]
        first_pad = (big or fine)[0]
        for it in items:
            off = FANOUT.get((it[0], it[1]))
            if off and r.fanout(net, it[2], it[2].p[0] + off[0], it[2].p[1] + off[1], SIGNAL_W):
                first_pad = it
                break
        rest = [it for it in items if it is not first_pad]
        if r.tree.get(net) is None:      # no fanout laid it already
            r.join_tree(net, first_pad[2])
        joined = [first_pad]
        while rest:
            def dist(it):
                x, y = it[2].p[0], it[2].p[1]
                return min(math.hypot(x - j[2].p[0], y - j[2].p[1]) for j in joined)
            group = [it for it in rest if it not in fine] or rest   # big pads first, nearest next
            it = min(group, key=dist)
            rest.remove(it)
            if net not in POWER_NETS:
                w = SIGNAL_W
            elif it in fine:
                w = NECK_W if min(it[2].p[2], it[2].p[3]) >= 0.5 else SIGNAL_W
            else:
                w = POWER_W
            if not (r.connect(net, it[2], w)
                    or (w > 0.5 and r.connect(net, it[2], 0.5))
                    or (w > SIGNAL_W and r.connect(net, it[2], SIGNAL_W))):
                failed.append(it[:3])
                continue
            joined.append(it)
        return failed

    def span(n):   # half-perimeter of the net's pads: long nets route first, before short ones wall them in
        xs = [it[2].p[0] for it in pads_by_net[n]]
        ys = [it[2].p[1] for it in pads_by_net[n]]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))
    order = sorted(pads_by_net, key=lambda n: (n not in POWER_NETS, -span(n)))
    fan = [short(n) for n in pads_by_net if any((it[0], it[1]) in FANOUT for it in pads_by_net[n])]
    first = list(dict.fromkeys(fan + list(first)))
    order = ([n for n in first if n in pads_by_net and n != "GND"]
             + [n for n in order if n != "GND" and n not in first] + ["GND"])
    # Rip-up and reroute: a net that can't reach a pad tears up the nets crowding
    # that pad, routes again ahead of them, and they go back in the queue.
    queue, rips, failures = list(order), {}, {}
    while queue:
        net = queue.pop(0)
        failed = route_net(net)
        failures[net] = failed
        if failed:
            print(f"  {net}: {len(failed)} pad(s) blocked, rip {rips.get(net, 0)}", flush=True)
        if failed and rips.get(net, 0) < 6:
            crowd = []
            for (_, _, s) in failed:
                crowd += [n for n in r.crowding(s) if n not in crowd]
            if crowd:
                rips[net] = rips.get(net, 0) + 1
                r.rip(net)
                for n in crowd:
                    r.rip(n)
                    failures.pop(n, None)
                queue = [net] + crowd + [n for n in queue if n != net and n not in crowd]
                continue
    r.result.failed = [(n, f"{ref}.{num}") for n, fl in failures.items() for (ref, num, _) in fl]
    stitch(r)
    r.result.pads = [s for s in r.shapes if not s.routed and s.net]
    return r.result


def stitch(r, pitch=5.0, room=0.6):
    """Ground vias wherever there is room, so the two pours are one ground."""
    vb = r.via_blocked("GND")
    roomy = r.blocked("GND", r.via_r + room, 0) | r.blocked("GND", r.via_r + room, 1)
    placed = [(x, y) for (n, x, y) in r.result.vias if n == "GND"]
    steps = int(pitch / r.res)
    for iy in range(0, r.ny, steps):
        for ix in range(0, r.nx, steps):
            if vb[iy, ix] or roomy[iy, ix]:
                continue
            x, y = r.x0 + ix * r.res, r.y0 + iy * r.res
            if any((x - px) ** 2 + (y - py) ** 2 < (pitch * 0.8) ** 2 for (px, py) in placed):
                continue
            r.result.vias.append(("GND", x, y))
            r.add(Shape("GND", (0, 1), "circle", (x, y, r.via_r)))
            r.holes.append((x, y, r.via_drill / 2))
            placed.append((x, y))
            vb = r.via_blocked("GND")


def add_copper(board, result, netinfo):
    by_short = {short(n): ni for n, ni in netinfo.items()}
    for (net, l, x1, y1, x2, y2, w) in result.tracks:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1)); t.SetEnd(pt(x2, y2))
        t.SetWidth(mm(w)); t.SetLayer(pcbnew.F_Cu if l == 0 else pcbnew.B_Cu)
        t.SetNet(by_short[net]); board.Add(t)
    for (net, x, y) in result.vias:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pt(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3))
        v.SetNet(by_short[net]); board.Add(v)


def pours(board, netinfo):
    gnd = netinfo["/GND"]
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer); z.SetNet(gnd)
        z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25))
        # solid to SMD pads (reflowed, so no heat-sinking problem), reliefs on the
        # through-hole terminal so it can still be soldered
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        ol = z.Outline(); ol.NewOutline()
        for (x, y) in ((0, 0), (W, 0), (W, H), (0, H)):
            ol.Append(mm(OX + x), mm(OY + y))
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def silk(board):
    def text(s, x, y, size=1.0, layer=pcbnew.F_SilkS):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s); t.SetPosition(pt(x, y)); t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(size * 0.15))
        board.Add(t)
    for (s, x, y, size) in SILK:
        text(s, x, y, size)


def main():
    comps, nets = read_netlist()
    board = pcbnew.BOARD()
    outline(board)
    fps, netinfo = place(board, comps, nets)
    bad = courtyard_overlaps(fps)
    if bad:
        print("courtyards overlap:", ", ".join(f"{a}/{b}" for a, b in bad))
    if "--place-only" not in sys.argv:
        first: list[str] = []
        best = None
        for attempt in range(4):
            result = route(board, fps, first)
            failed = list(dict.fromkeys(n for n, _ in result.failed))
            print(f"pass {attempt + 1}: {len(result.failed)} pad(s) unrouted {failed}")
            if best is None or len(result.failed) < len(best.failed):
                best = result
            if not result.failed:
                break
            first = failed + [n for n in first if n not in failed]
        result = best
        n = prune(result)
        if n:
            print(f"pruned {n} unused via(s)")
        add_copper(board, result, netinfo)
        print(f"routed: {len(result.tracks)} track segments, {len(result.vias)} vias")
        for net, what in result.failed:
            print(f"  FAILED {net}: {what}")
        if "--no-pours" not in sys.argv:
            pours(board, netinfo)
    silk(board)
    tmp = PCB.with_suffix(".kicad_pcb.tmp")
    pcbnew.PCB_IO_MGR.Save(pcbnew.PCB_IO_MGR.KICAD_SEXP, str(tmp), board)
    if tmp.stat().st_size < 1000:
        raise SystemExit("refusing to replace the board with a near-empty file")
    tmp.replace(PCB)
    print(f"wrote {PCB.name}")


if __name__ == "__main__":
    main()
