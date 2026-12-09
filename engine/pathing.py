"""Walkable paths on a set's floor plan (pure Python, no bpy).

Characters and the creature never pass through shelves, counters, carts or each other: every move the
director stages is routed here first. The floor is a grid over the set's room (or bounds); blocker boxes that
reach into body height are inflated by the mover's radius, other people are discs of the separation radius
(0.9 m between characters). A* finds the cells, string-pulling turns them into a few straight legs.

    obs = Obstacles.from_env(env, radius=0.45)              # shelves / counters / carts, inflated
    path = find_path(a, b, obs, people=[(x, y), ...])        # [(x, y, z), ...] a ... b, or [a, b] if direct
"""
from __future__ import annotations

import heapq
import math

SEPARATION = 0.9            # m between two characters' roots (never closer while moving)
BODY_R = 0.45               # a character's footprint radius
CART_R = 0.5                # a shopping cart (COVER_* markers) as a disc (0.55 x 0.85 m basket)
STEP = 0.2                  # grid cell (m)


class Obstacles:
    """Axis-aligned rects [(x0, y0, x1, y1)] already inflated, discs [(x, y, r)] and the walkable bounds."""

    def __init__(self, rects, discs, bounds):
        self.rects, self.discs, self.bounds = list(rects), list(discs), bounds

    @classmethod
    def from_env(cls, env: dict, radius: float = BODY_R, zmin: float = 0.1, zmax: float = 2.0):
        rects = []
        for b in env.get("blockers", []):
            if b["max"][2] <= zmin or b["min"][2] >= zmax:
                continue                                  # ceilings, signs overhead, floor decals
            rects.append((b["min"][0] - radius, b["min"][1] - radius, b["max"][0] + radius, b["max"][1] + radius))
        discs = [(m["pos"][0], m["pos"][1], CART_R + radius) for m in (env.get("markers") or {}).values()
                 if m.get("kind") == "COVER"]
        room = env.get("room") or {}
        lo = room.get("min") or (env.get("bounds") or {}).get("min") or (-50.0, -50.0)
        hi = room.get("max") or (env.get("bounds") or {}).get("max") or (50.0, 50.0)
        bounds = (lo[0] + radius, lo[1] + radius, hi[0] - radius, hi[1] - radius)
        return cls(rects, discs, bounds)

    def with_people(self, people, sep: float = SEPARATION):
        return Obstacles(self.rects, self.discs + [(p[0], p[1], sep) for p in people], self.bounds)

    def free(self, p, ignore_discs=()) -> bool:
        x, y = p[0], p[1]
        x0, y0, x1, y1 = self.bounds
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        if any(r[0] < x < r[2] and r[1] < y < r[3] for r in self.rects):
            return False
        return all(math.hypot(x - d[0], y - d[1]) >= d[2] for k, d in enumerate(self.discs) if k not in ignore_discs)

    def segment_free(self, a, b, ignore_discs=(), step: float = 0.08) -> bool:
        n = max(1, int(math.dist(a[:2], b[:2]) / step))
        return all(self.free((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n), ignore_discs)
                   for k in range(n + 1))


def nearest_free(p, obs: Obstacles, max_r: float = 3.0, ignore_discs=()):
    """p itself if free, else the closest free point on rings around it (or p if none within max_r)."""
    if obs.free(p, ignore_discs):
        return tuple(p)
    r = STEP
    while r <= max_r:
        best = None
        for k in range(24):
            a = 2 * math.pi * k / 24
            q = (p[0] + r * math.cos(a), p[1] + r * math.sin(a)) + tuple(p[2:3])
            if obs.free(q, ignore_discs):
                best = q
                break
        if best:
            return best
        r += STEP
    return tuple(p)


def find_path(a, b, obs: Obstacles, people=(), sep: float = SEPARATION, step: float = STEP):
    """Shortest walk from a to b around obstacles and other people. Returns the corner points a .. b (z kept
    from a). People whose disc already contains a or b (someone standing beside the goal) shrink to clear it.
    If b is not reachable, the walk ends at the reachable cell closest to b."""
    z = a[2] if len(a) > 2 else 0.0
    discs = []
    for p in people:
        r = min(sep, math.dist(p[:2], a[:2]) - 0.05, math.dist(p[:2], b[:2]) - 0.12)
        if r > 0.2:
            discs.append((p[0], p[1], r))
    # a goal tucked in beside a body or a cart (hiding together): leave a lane into it
    statics = [(d[0], d[1], min(d[2], max(0.2, math.hypot(b[0] - d[0], b[1] - d[1]) - 0.25)))
               for d in obs.discs]
    o = Obstacles(obs.rects, statics + discs, obs.bounds)
    # the start / goal may sit inside an inflated box (standing at a counter): those boxes don't count
    skip = {k for k, d in enumerate(o.discs) if math.hypot(a[0] - d[0], a[1] - d[1]) < d[2]
            or math.hypot(b[0] - d[0], b[1] - d[1]) < d[2]}
    rects = [r for r in o.rects if not (r[0] < a[0] < r[2] and r[1] < a[1] < r[3])
             and not (r[0] < b[0] < r[2] and r[1] < b[1] < r[3])]
    o = Obstacles(rects, o.discs, o.bounds)
    if o.segment_free(a, b, skip):
        return [(a[0], a[1], z), (b[0], b[1], z)]
    x0, y0, x1, y1 = o.bounds
    nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1

    def cell(p):
        return (min(nx - 1, max(0, round((p[0] - x0) / step))), min(ny - 1, max(0, round((p[1] - y0) / step))))

    def pt(c):
        return (x0 + c[0] * step, y0 + c[1] * step)

    free_cache: dict = {}

    def ok(c):
        if c not in free_cache:
            free_cache[c] = o.free(pt(c), skip)
        return free_cache[c]

    s, g = cell(a), cell(b)
    free_cache[s] = free_cache[g] = True
    openq = [(0.0, s)]
    came, cost = {s: None}, {s: 0.0}
    best, best_h = s, math.dist(pt(s), pt(g))
    moves = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    while openq:
        _, c = heapq.heappop(openq)
        if c == g:
            best = g
            break
        for dx, dy in moves:
            n = (c[0] + dx, c[1] + dy)
            if not (0 <= n[0] < nx and 0 <= n[1] < ny) or not ok(n):
                continue
            if dx and dy and not (ok((c[0] + dx, c[1])) and ok((c[0], c[1] + dy))):
                continue                                  # no corner cutting
            nc = cost[c] + (1.4142 if dx and dy else 1.0)
            if nc < cost.get(n, 1e18):
                cost[n], came[n] = nc, c
                h = math.dist(pt(n), pt(g)) / step
                heapq.heappush(openq, (nc + h, n))
                if h * step < best_h:
                    best, best_h = n, h * step
    cells = []
    c = best
    while c is not None:
        cells.append(c)
        c = came[c]
    cells.reverse()
    pts = [tuple(a[:2])] + [pt(c) for c in cells[1:-1]] + [tuple(b[:2]) if best == g else pt(best)]
    # string-pull: keep a corner only where the straight leg would hit something
    out = [pts[0]]
    i = 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not o.segment_free(pts[i], pts[j], skip):
            j -= 1
        out.append(pts[j])
        i = j
    return [(p[0], p[1], z) for p in out]


def path_length(path) -> float:
    return sum(math.dist(path[k][:2], path[k + 1][:2]) for k in range(len(path) - 1))


def point_along(path, s: float):
    """The point at arc length s along a polyline (clamped)."""
    if s <= 0:
        return tuple(path[0])
    for k in range(len(path) - 1):
        L = math.dist(path[k][:2], path[k + 1][:2])
        if s <= L and L > 1e-9:
            u = s / L
            return tuple(path[k][i] + (path[k + 1][i] - path[k][i]) * u for i in range(len(path[k])))
        s -= L
    return tuple(path[-1])
