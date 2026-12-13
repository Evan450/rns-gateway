# route.py - a small two-layer grid router for the carrier board.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""A* maze router on a fine grid, two copper layers, with exact clearances.

KiCad ships no autorouter. This one is small enough to read: copper is kept as
shapes (rectangles, circles, line segments), and before each connection the
cells a track centre may not enter are worked out from the real distance to
every piece of foreign copper, so the result should pass KiCad's DRC rather
than merely look routed. DRC still has the last word: gen_pcb.py runs it.

Nets are routed as trees: the first connection joins two pads, and every later
pad of the net routes to the nearest copper the net already has. Ground pads
route to the nearest spot a via fits, and the ground pours do the rest.

Layer 0 is F.Cu, layer 1 is B.Cu. Units are millimetres.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import numpy as np

SQRT2 = math.sqrt(2.0)
MOVES = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
         (1, 1, SQRT2), (1, -1, SQRT2), (-1, 1, SQRT2), (-1, -1, SQRT2)]


@dataclass
class Shape:
    net: str | None          # None: belongs to no net (a hole), foreign to everyone
    layers: tuple[int, ...]
    kind: str                # "rect" | "circle" | "seg"
    p: tuple                 # rect: cx, cy, w, h; circle: cx, cy, r; seg: x1, y1, x2, y2, w
    clearance: float | None = None   # override (holes use hole clearance)
    routed: bool = False             # a track or via the router laid, so it can be ripped up

    def bbox(self):
        if self.kind == "rect":
            cx, cy, w, h = self.p
            return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        if self.kind == "circle":
            cx, cy, r = self.p
            return cx - r, cy - r, cx + r, cy + r
        x1, y1, x2, y2, w = self.p
        return min(x1, x2) - w / 2, min(y1, y2) - w / 2, max(x1, x2) + w / 2, max(y1, y2) + w / 2

    def dist(self, X, Y):
        """Distance from points to this copper's edge (negative inside)."""
        if self.kind == "rect":
            cx, cy, w, h = self.p
            dx = np.abs(X - cx) - w / 2
            dy = np.abs(Y - cy) - h / 2
            out = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0))
            return out + np.minimum(np.maximum(dx, dy), 0)
        if self.kind == "circle":
            cx, cy, r = self.p
            return np.hypot(X - cx, Y - cy) - r
        x1, y1, x2, y2, w = self.p
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy
        if L2 == 0:
            t = np.zeros_like(X)
        else:
            t = np.clip(((X - x1) * vx + (Y - y1) * vy) / L2, 0, 1)
        return np.hypot(X - (x1 + t * vx), Y - (y1 + t * vy)) - w / 2


@dataclass
class Result:
    tracks: list = field(default_factory=list)   # (net, layer, x1, y1, x2, y2, width)
    vias: list = field(default_factory=list)     # (net, x, y)
    failed: list = field(default_factory=list)   # (net, description)


class Router:
    def __init__(self, x0, y0, x1, y1, res=0.125, clearance=0.2, edge_clearance=0.5,
                 hole_clearance=0.25, via_d=0.6, via_drill=0.3, via_cost=2.0,
                 back_penalty=3.0, eps=0.015, max_expand=250000):
        self.x0, self.y0, self.res = x0, y0, res
        self.nx = int(round((x1 - x0) / res)) + 1
        self.ny = int(round((y1 - y0) / res)) + 1
        self.N = self.nx * self.ny
        self.X, self.Y = np.meshgrid(x0 + np.arange(self.nx) * res, y0 + np.arange(self.ny) * res)
        self.clr, self.edge, self.hclr, self.eps = clearance, edge_clearance, hole_clearance, eps
        self.via_r, self.via_drill = via_d / 2, via_drill
        self.via_cost, self.back_penalty = via_cost, back_penalty
        self.max_expand = max_expand
        self.bounds = (x0, y0, x1, y1)
        self.shapes: list[Shape] = []
        self.pad_area = np.zeros((self.ny, self.nx), bool)    # no vias inside any pad
        self.tree = {}         # net -> bool array (2, ny, nx): copper already joined into the net's tree
        self.holes: list[tuple[float, float, float]] = []   # every drill: x, y, radius
        self._mask_cache = {}  # (net, hw, layer) -> (n_shapes_done, mask)
        self.result = Result()

    # --- copper --------------------------------------------------------------
    def _cells(self, shape: Shape, grow: float):
        bx0, by0, bx1, by1 = shape.bbox()
        ix0 = max(int(math.floor((bx0 - grow - self.x0) / self.res)), 0)
        iy0 = max(int(math.floor((by0 - grow - self.y0) / self.res)), 0)
        ix1 = min(int(math.ceil((bx1 + grow - self.x0) / self.res)) + 1, self.nx)
        iy1 = min(int(math.ceil((by1 + grow - self.y0) / self.res)) + 1, self.ny)
        return iy0, iy1, ix0, ix1

    def add(self, shape: Shape, pad=False):
        self.shapes.append(shape)
        if pad:
            iy0, iy1, ix0, ix1 = self._cells(shape, self.via_r)
            self.pad_area[iy0:iy1, ix0:ix1] |= shape.dist(
                self.X[iy0:iy1, ix0:ix1], self.Y[iy0:iy1, ix0:ix1]) < self.via_r + self.clr

    def blocked(self, net, hw, layer):
        """Cells where a track centre of half-width hw on `layer` would break a clearance."""
        key = (net, round(hw, 4), layer)
        done, mask = self._mask_cache.get(key, (0, None))
        if mask is None:
            mask = np.zeros((self.ny, self.nx), bool)
            x0, y0, x1, y1 = self.bounds
            e = self.edge + hw
            mask |= (self.X < x0 + e) | (self.X > x1 - e) | (self.Y < y0 + e) | (self.Y > y1 - e)
        for s in self.shapes[done:]:
            if layer not in s.layers or (s.net is not None and s.net == net):
                continue
            c = (s.clearance if s.clearance is not None else self.clr) + hw + self.eps
            iy0, iy1, ix0, ix1 = self._cells(s, c)
            mask[iy0:iy1, ix0:ix1] |= s.dist(self.X[iy0:iy1, ix0:ix1], self.Y[iy0:iy1, ix0:ix1]) < c
        self._mask_cache[key] = (len(self.shapes), mask)
        return mask

    def rip(self, net):
        """Remove everything the router laid for `net`, so it can be routed again."""
        vias = {(x, y) for (n, x, y) in self.result.vias if n == net}
        self.shapes = [s for s in self.shapes if not (s.routed and s.net == net)]
        self.result.tracks = [t for t in self.result.tracks if t[0] != net]
        self.result.vias = [v for v in self.result.vias if v[0] != net]
        self.holes = [h for h in self.holes if (h[0], h[1]) not in vias]
        self.tree.pop(net, None)
        self._mask_cache.clear()

    def fanout(self, net, pad: Shape, x, y, w):
        """Lay a straight stub from a pad to (x, y) and drop a via there, if it fits.

        Used to escape fine-pitch pins before general routing, the way a person
        fans out a QFN. Returns False, and lays nothing, if anything is in the way.
        """
        px, py = pad.p[0], pad.p[1]
        hw = w / 2
        b0 = self.blocked(net, hw, 0)
        vb = self.via_blocked(net)
        n = max(int(math.hypot(x - px, y - py) / (self.res / 2)), 1)
        for k in range(n + 1):
            sx, sy = px + (x - px) * k / n, py + (y - py) * k / n
            ix, iy = int(round((sx - self.x0) / self.res)), int(round((sy - self.y0) / self.res))
            if b0[iy, ix] and pad.dist(np.array(sx), np.array(sy)) > -0.01:
                return False
        ix, iy = int(round((x - self.x0) / self.res)), int(round((y - self.y0) / self.res))
        if vb[iy, ix]:
            return False
        x, y = self.x0 + ix * self.res, self.y0 + iy * self.res
        s = Shape(net, (0,), "seg", (px, py, x, y, w), routed=True)
        self.add(s)
        self.result.tracks.append((net, 0, px, py, x, y, w))
        self.join_tree(net, s, centreline=True)
        self.result.vias.append((net, x, y))
        self.add(Shape(net, (0, 1), "circle", (x, y, self.via_r), routed=True))
        self.join_tree(net, Shape(net, (0, 1), "circle", (x, y, self.res)))
        self.holes.append((x, y, self.via_drill / 2))
        self.join_tree(net, pad)
        return True

    def crowding(self, pad: Shape, reach=1.5):
        """Nets whose routed copper passes within `reach` of a pad."""
        px0, py0, px1, py1 = pad.bbox()
        out = []
        for s in self.shapes:
            if not s.routed or s.net == pad.net or s.net in out:
                continue
            x0, y0, x1, y1 = s.bbox()
            if x0 < px1 + reach and x1 > px0 - reach and y0 < py1 + reach and y1 > py0 - reach:
                out.append(s.net)
        return out

    def join_tree(self, net, shape: Shape, centreline=False):
        """Mark copper as part of the net's connected tree, so later pads can route to it."""
        tree = self.tree.setdefault(net, np.zeros((2, self.ny, self.nx), bool))
        iy0, iy1, ix0, ix1 = self._cells(shape, self.res)
        X, Y = self.X[iy0:iy1, ix0:ix1], self.Y[iy0:iy1, ix0:ix1]
        if centreline:   # a track: only its centreline is a safe place to land
            x1, y1, x2, y2, _ = shape.p
            inside = Shape(None, (), "seg", (x1, y1, x2, y2, 0.0)).dist(X, Y) <= self.res * 0.51
        else:
            inside = shape.dist(X, Y) <= -0.01
        for l in shape.layers:
            tree[l, iy0:iy1, ix0:ix1] |= inside

    def via_blocked(self, net):
        vb = self.blocked(net, self.via_r, 0) | self.blocked(net, self.via_r, 1) | self.pad_area
        r = self.via_drill / 2 + self.hclr + self.eps   # drill to drill, whatever the net
        for (hx, hy, hr) in self.holes:
            s = Shape(None, (), "circle", (hx, hy, hr))
            iy0, iy1, ix0, ix1 = self._cells(s, r)
            vb[iy0:iy1, ix0:ix1] |= s.dist(self.X[iy0:iy1, ix0:ix1], self.Y[iy0:iy1, ix0:ix1]) < r
        return vb

    # --- search --------------------------------------------------------------
    def _astar(self, starts, goal, bl, vb, layers_ok, goal_via=False):
        nx, N = self.nx, self.N
        blk = [bl[0].ravel(), bl[1].ravel()]
        vbr = vb.ravel()
        goal_r = goal.reshape(2, -1)
        gi = np.flatnonzero(goal_r[0] | goal_r[1])
        if not len(gi):
            return None
        gx, gy = gi % nx, gi // nx
        hx0, hx1, hy0, hy1 = gx.min(), gx.max(), gy.min(), gy.max()
        goal0, goal1 = goal_r[0], goal_r[1]

        def h(i):
            x, y = i % nx, i // nx
            dx = max(hx0 - x, 0, x - hx1)
            dy = max(hy0 - y, 0, y - hy1)
            return (max(dx, dy) + (SQRT2 - 1) * min(dx, dy))

        best = {}
        came = {}
        heap = []
        for (l, i) in starts:
            best[(l, i)] = 0.0
            came[(l, i)] = None
            heapq.heappush(heap, (h(i), 0.0, l, i))
        pen = (1.0, self.back_penalty)
        ny = self.ny
        budget = self.max_expand
        while heap:
            budget -= 1
            if budget < 0:
                return None     # a search this long is lost; give up and let rip-up help
            f, g, l, i = heapq.heappop(heap)
            if g > best.get((l, i), 1e18):
                continue
            if (goal0[i] if l == 0 else goal1[i]) and (l, i) not in starts:
                return self._path(came, (l, i))
            x, y = i % nx, i // nx
            b = blk[l]
            for dx, dy, c in MOVES:
                xx, yy = x + dx, y + dy
                if xx < 0 or yy < 0 or xx >= nx or yy >= ny:
                    continue
                j = yy * nx + xx
                if b[j] and not (goal0[j] if l == 0 else goal1[j]):
                    continue
                if dx and dy and (b[y * nx + xx] or b[yy * nx + x]):
                    continue   # no corner cutting past a blocked cell
                ng = g + c * pen[l]
                if ng < best.get((l, j), 1e18):
                    best[(l, j)] = ng
                    came[(l, j)] = (l, i)
                    heapq.heappush(heap, (ng + h(j), ng, l, j))
            if not vbr[i] and len(layers_ok) == 2:
                o = 1 - l
                if not blk[o][i] or (goal1[i] if o else goal0[i]):
                    ng = g + self.via_cost / self.res
                    if ng < best.get((o, i), 1e18):
                        best[(o, i)] = ng
                        came[(o, i)] = (l, i)
                        heapq.heappush(heap, (ng + h(i), ng, o, i))
        return None

    @staticmethod
    def _path(came, node):
        out = []
        while node is not None:
            out.append(node)
            node = came[node]
        return out[::-1]

    def _xy(self, i):
        return self.x0 + (i % self.nx) * self.res, self.y0 + (i // self.nx) * self.res

    def _commit(self, net, path, w):
        """Turn a cell path into straight segments and vias, and add them as copper."""
        segs, vias = [], []
        run = [path[0]]
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:
                self._flush(run, segs)
                vias.append(self._xy(a[1]))
                run = [b]
                continue
            if len(run) >= 2:
                (l0, i0), (l1, i1) = run[-2], run[-1]
                d_prev = (i1 % self.nx - i0 % self.nx, i1 // self.nx - i0 // self.nx)
                d_new = (b[1] % self.nx - i1 % self.nx, b[1] // self.nx - i1 // self.nx)
                if d_prev != d_new:
                    self._flush(run, segs)
                    run = [run[-1]]
            run.append(b)
        self._flush(run, segs)
        for (l, x1, y1, x2, y2) in segs:
            self.result.tracks.append((net, l, x1, y1, x2, y2, w))
            s = Shape(net, (l,), "seg", (x1, y1, x2, y2, w), routed=True)
            self.add(s)
            self.join_tree(net, s, centreline=True)
        for (x, y) in vias:
            self.result.vias.append((net, x, y))
            self.add(Shape(net, (0, 1), "circle", (x, y, self.via_r), routed=True))
            self.join_tree(net, Shape(net, (0, 1), "circle", (x, y, self.res)))
            self.holes.append((x, y, self.via_drill / 2))
        return segs, vias

    def _flush(self, run, segs):
        if len(run) < 2:
            return
        l = run[0][0]
        x1, y1 = self._xy(run[0][1])
        x2, y2 = self._xy(run[-1][1])
        segs.append((l, x1, y1, x2, y2))

    def _pad_cells(self, shape: Shape, bl):
        iy0, iy1, ix0, ix1 = self._cells(shape, 0)
        inside = shape.dist(self.X[iy0:iy1, ix0:ix1], self.Y[iy0:iy1, ix0:ix1]) <= -0.01
        ys, xs = np.nonzero(inside)
        out = []
        for l in shape.layers:
            for y, x in zip(ys + iy0, xs + ix0):
                i = y * self.nx + x
                if not bl[l].ravel()[i]:
                    out.append((l, i))
        return out

    def connect(self, net, pad: Shape, w, to_pad: Shape | None = None):
        """Route `pad` to `to_pad`, or to the net's existing copper if to_pad is None."""
        hw = w / 2
        bl = [self.blocked(net, hw, 0), self.blocked(net, hw, 1)]
        vb = self.via_blocked(net)
        starts = self._pad_cells(pad, bl)
        if not starts:
            return False
        goal = np.zeros((2, self.ny, self.nx), bool)
        if to_pad is not None:
            for (l, i) in self._pad_cells(to_pad, bl):
                goal.reshape(2, -1)[l, i] = True
        else:
            goal |= self.tree[net]
            goal[0] &= ~bl[0]
            goal[1] &= ~bl[1]
        path = self._astar(set(starts), goal, bl, vb, (0, 1))
        if path is None:
            return False
        self._commit(net, path, w)
        self.join_tree(net, pad)
        if to_pad is not None:
            self.join_tree(net, to_pad)
        return True

    def drop_via(self, net, pad: Shape, w):
        """Route a pad to the nearest place a via fits, and put a via there (ground)."""
        hw = w / 2
        bl = [self.blocked(net, hw, 0), self.blocked(net, hw, 1)]
        vb = self.via_blocked(net)
        starts = self._pad_cells(pad, bl)
        if not starts:
            return False
        goal = np.zeros((2, self.ny, self.nx), bool)
        goal[0] = ~vb & ~bl[0]
        # keep the via just off the pad, not under it
        path = self._astar(set(starts), goal, [bl[0], np.ones_like(bl[1])], vb, (0,))
        if path is None:
            return False
        l, i = path[-1]
        path = path + [(1, i)]
        self._commit(net, path, w)
        self.join_tree(net, pad)
        return True


def prune(result, tol=0.01):
    """Drop signal vias that only one layer uses, and the fanout stubs that led to them.

    A fanout escape is laid before routing; if the router then reaches that pad
    another way, the via and its stub are left dangling, which DRC flags. A via
    with tracks on both layers is in use. A stub is only removed when nothing
    else of its net joins it, so a T-junction onto it keeps it.
    """
    def near(x, y, px, py):
        return abs(x - px) < tol and abs(y - py) < tol

    def on_seg(x, y, s):
        (x1, y1, x2, y2) = s[2:6]
        dx, dy = x2 - x1, y2 - y1
        k = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
        return math.hypot(x - x1 - k * dx, y - y1 - k * dy) < tol

    removed, changed = 0, True
    while changed:
        changed = False
        for v in list(result.vias):
            net, x, y = v
            if net == "GND":
                continue        # ground vias join the two pours
            # a track can run straight through a via, not just end at it
            touching = [s for s in result.tracks if s[0] == net and on_seg(x, y, s)]
            # a route can drop straight from inside a pad: that pad is the via's connection on its layer
            in_pads = {l for s in getattr(result, "pads", []) if s.net == net
                       and float(s.dist(np.array(x), np.array(y))) <= tol for l in s.layers}
            if len({s[1] for s in touching} | in_pads) >= 2:
                continue
            result.vias.remove(v)
            removed += 1
            changed = True
            if len(touching) == 1 and (near(touching[0][2], touching[0][3], x, y) or near(touching[0][4], touching[0][5], x, y)):
                s = touching[0]
                joined = [u for u in result.tracks if u is not s and u[0] == net and u[1] == s[1]
                          and (on_seg(u[2], u[3], s) or on_seg(u[4], u[5], s))]
                if not joined:
                    result.tracks.remove(s)
    return removed
