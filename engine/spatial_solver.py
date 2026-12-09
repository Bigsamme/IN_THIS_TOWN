"""Spatial and prop constraints, solved in world space before any keyframe is baked (pure Python, no bpy).

The visual script says things like "hides behind the cart", "it leans down to his eye level", "the box goes on
the belt", "he holds the cereal box". The stager turns those into tags; this module turns each tag into exact
positions that cannot interpenetrate, and records what it did so the planner and the QA report can print it.

    behind_prop(prop_pos, threat, env, ...)       cover: prop on the char->threat line, hard standoff, crouch
    eye_level_approach(entry, target_head, ...)   creature lean: its eyes at the target's eye Z, faces >= standoff
                                                  apart, hood / lantern / hat clearances kept
    on_surface(prop, surface, env)                a prop's bottom exactly on a counter / belt / shelf top, its
                                                  footprint inside the surface (no floating, no sinking)
    in_hand(prop, char, hand)                     parent to the R / L grip, offset so the grip point is in the fist
    enforce_separation(plan)                      after routing: no two cast bodies closer than SEPARATION while
                                                  either moves (re-route, then a short wait), else flagged

Every solve appends a record to a Log: {"kind", "subject", "target", "t", "status": solved|adjusted|failed,
"metrics": {...}, "note"}. plan["spatial"] carries them; qa_validator re-checks the same metrics on the plan.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from engine import pathing as PA

BODY_R = PA.BODY_R                 # a character's footprint radius (m)
CART_R = PA.CART_R                 # a cover cart's footprint radius
SEPARATION = PA.SEPARATION         # target root-to-root distance between two cast members while moving
HARD_MIN_SEP = 0.8                 # never closer than this (QA error threshold)
COVER_STANDOFF = 1.0               # hero root to cover centre (>= BODY_R + CART_R + a hand's width)
COVER_MAX_ANGLE = 35.0             # deg between hero->prop and hero->threat: the prop is "between" them
COVER_TOP = 1.05                   # a cart's handle height (m): the crouched head must be under the sight line
EYE_FRAC = 0.86                    # eye height / body height (R6 scaled)
CROUCH_HEAD_FRAC = 0.58            # head top / body height in the crouch posture
EYE_STANDOFF = 1.25                # default face-to-face gap for an eye-level lean (1.1 - 1.4 reads)
HOOD_R = 0.42                      # lantern ghost hood radius around its eyes at scale 1
LANTERN_REACH = 0.75               # lantern held this far to the side / front of its eyes at scale 1
HEAD_R = 0.30                      # character head + hat / cap / afro radius at scale 1.2 R6
MIN_CLEAR = 0.15                   # nothing gets closer than this between two solids
SURFACE_EPS = 0.005                # m: "on" a surface means within 5 mm of its top


@dataclass
class Record:
    kind: str
    subject: str
    target: str
    t: float
    status: str                     # solved (first try) | adjusted (moved / waited to satisfy) | failed
    metrics: dict = field(default_factory=dict)
    note: str = ""


class Log:
    def __init__(self):
        self.records: list[Record] = []

    def add(self, *a, **kw) -> Record:
        r = Record(*a, **kw)
        self.records.append(r)
        return r

    def to_json(self):
        return [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in asdict(r).items()}
                for r in self.records]

    def summary(self) -> dict:
        out: dict = {}
        for r in self.records:
            d = out.setdefault(r.kind, {"solved": 0, "adjusted": 0, "failed": 0})
            d[r.status] += 1
        return out


def _unit(dx, dy):
    L = math.hypot(dx, dy) or 1.0
    return dx / L, dy / L


def _rot(v, deg):
    a = math.radians(deg)
    return v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a)


def _ang(u, v) -> float:
    d = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
    return math.degrees(math.acos(d))


# ----------------------------------------------------------------------------- cover
def cover_metrics(spot, prop_pos, threat, char_h=2.0, threat_eye_z=3.0) -> dict:
    """How well `prop_pos` hides a crouched body at `spot` from `threat` (a point, z = its eye height or 0)."""
    to_prop = _unit(prop_pos[0] - spot[0], prop_pos[1] - spot[1])
    to_thr = _unit(threat[0] - spot[0], threat[1] - spot[1])
    gap = math.dist(spot[:2], prop_pos[:2])
    # the sight line from the threat's eyes to the crouched head, at the prop's distance along it
    d_thr = math.dist(spot[:2], threat[:2])
    tz = threat[2] if len(threat) > 2 and threat[2] > 0.5 else threat_eye_z
    head = char_h * CROUCH_HEAD_FRAC
    s = max(0.0, min(1.0, gap / max(1e-6, d_thr)))
    line_z = head + (tz - head) * s
    return {"standoff": gap, "min_standoff": BODY_R + CART_R, "cover_angle": _ang(to_prop, to_thr),
            "sight_z_at_prop": line_z, "prop_top": COVER_TOP,
            "occluded": _ang(to_prop, to_thr) <= COVER_MAX_ANGLE and line_z <= COVER_TOP + 0.6}


def behind_prop(prop_pos, threat, env, *, char_h=2.0, standoff=COVER_STANDOFF, accept=None, log: Log | None = None,
                subject="hero", prop_id="cover", t=0.0) -> dict:
    """Place a body behind a cover prop: the prop on the line from the body to where the threat will come from
    (its walking route, not the straight line through shelves), at `standoff` (never under BODY_R + CART_R).
    Slides along the prop's far side when the straight-behind spot is blocked; `accept(spot, back, lat)` may
    veto a spot (room for a partner, room for the creature to come in). Returns
    {"pos", "faces", "back", "lat", "crouch", "metrics"}."""
    standoff = max(standoff, BODY_R + CART_R + 0.05)
    obs = PA.Obstacles.from_env(env, BODY_R)
    free = PA.Obstacles(obs.rects, [q for q in obs.discs if math.dist(q[:2], prop_pos[:2]) > 0.1], obs.bounds)
    route = PA.find_path(prop_pos, threat, PA.Obstacles(obs.rects, [], obs.bounds))
    via = next((q for q in route[1:] if math.dist(q[:2], prop_pos[:2]) > 1.5), route[-1])
    back = _unit(prop_pos[0] - via[0], prop_pos[1] - via[1])
    base = (prop_pos[0] + back[0] * standoff, prop_pos[1] + back[1] * standoff, 0.0)
    out = None
    for shift in (0.0, 0.2, 0.35, 0.5, 0.65, 0.8):
        for sgn in (1, -1):
            lat = (-back[1] * sgn, back[0] * sgn)
            spot = (base[0] + lat[0] * shift, base[1] + lat[1] * shift, 0.0)
            if not free.free(spot) or math.dist(spot[:2], prop_pos[:2]) < BODY_R + CART_R:
                continue
            if accept is not None and not accept(spot, back, lat):
                continue
            out = {"pos": spot, "back": back, "lat": lat, "shift": shift}
            break
        if out:
            break
    status = "solved" if out and out["shift"] == 0.0 else "adjusted"
    if out is None:
        spot = PA.nearest_free(base, free)
        if math.dist(spot[:2], prop_pos[:2]) < BODY_R + CART_R:     # hard standoff: push straight out
            u = _unit(spot[0] - prop_pos[0], spot[1] - prop_pos[1])
            spot = (prop_pos[0] + u[0] * standoff, prop_pos[1] + u[1] * standoff, 0.0)
        out = {"pos": spot, "back": back, "lat": (-back[1], back[0]), "shift": None}
        status = "adjusted"
    m = cover_metrics(out["pos"], prop_pos, via, char_h)
    if m["standoff"] < m["min_standoff"] - 1e-6 or m["cover_angle"] > COVER_MAX_ANGLE:
        status = "failed"
    out.update({"faces": tuple(prop_pos), "crouch": True, "metrics": m, "via": via})
    if log is not None:
        log.add("behind_prop", subject, prop_id, t, status,
                {k: m[k] for k in ("standoff", "cover_angle", "sight_z_at_prop")} | {"shift": out["shift"]},
                "" if status != "failed" else "prop is not between the body and the threat's approach")
    return out


# ----------------------------------------------------------------------------- creature eye-level approach
def creature_clearance(entry, eye, target_face, char_h=2.0) -> dict:
    """Gaps between the creature's hood / lantern and the target's head (hat included) at a lean."""
    s = float(entry.get("scale", 1.0))
    gap = math.dist(eye[:2], target_face[:2])
    hood = gap - HOOD_R * s - HEAD_R * (char_h / 2.0)
    lantern = gap + 0.25 * s - LANTERN_REACH * s - HEAD_R * (char_h / 2.0)   # lantern hangs beside, a bit ahead
    return {"face_gap": gap, "hood_clear": hood, "lantern_clear": lantern, "dz": eye[2] - target_face[2]}


def eye_level_approach(entry, target_root, *, char_h=2.0, standoff=EYE_STANDOFF, dirs=(), env=None,
                       others=(), pitch=None, log: Log | None = None, target_id="hero", t=0.0) -> dict:
    """Where the creature's base must stand, and how far it tips (pitch) and sinks (drop), so its eyes end at the
    target's eye height `standoff` metres from the target's face, with its hood and lantern clear of the target's
    head and hat. `dirs` are the directions (unit xy from the target) it may come from, best first; the first
    one with floor for its robe and a clear line to the target (same aisle) wins. Returns
    {"body", "u", "pitch", "drop", "eye_h", "face", "metrics", "status"}."""
    from engine import creature_verbs as CV
    s = float(entry.get("scale", 1.0))
    eye_h = char_h * EYE_FRAC
    need = HOOD_R * s + HEAD_R * (char_h / 2.0) + MIN_CLEAR
    standoff = max(standoff, need, LANTERN_REACH * s - 0.25 * s + HEAD_R * (char_h / 2.0) + MIN_CLEAR)
    pitches = [pitch] if pitch is not None else [CV.LEAN_PITCH, 28.0, 40.0, 22.0]
    gr = 0.85 * s
    obs = robe = walls = None
    if env is not None:
        robe = PA.Obstacles.from_env(env, gr)
        obs = robe.with_people(list(others), gr + BODY_R)
        walls = PA.Obstacles.from_env(env, 0.15)
    best = None
    for p in pitches:
        fwd, drop = CV.lean_for(entry, eye_h, p)
        reach = standoff + fwd
        for k, u in enumerate(dirs or [(0.0, 1.0)]):
            body = (target_root[0] + u[0] * reach, target_root[1] + u[1] * reach, target_root[2])
            if obs is not None and not (obs.free(body) and walls.segment_free(body, target_root)):
                continue
            best = {"body": body, "u": u, "pitch": p, "drop": drop, "fwd": fwd, "dir_rank": k}
            break
        if best:
            break
    status = "solved"
    if best is None:
        u = (dirs or [(0.0, 1.0)])[0]
        fwd, drop = CV.lean_for(entry, eye_h, pitches[0])
        body = (target_root[0] + u[0] * (standoff + fwd), target_root[1] + u[1] * (standoff + fwd), target_root[2])
        if obs is not None:
            body = PA.nearest_free(body, obs)
        best = {"body": body, "u": _unit(body[0] - target_root[0], body[1] - target_root[1]), "pitch": pitches[0],
                "drop": drop, "fwd": fwd, "dir_rank": None}
        status = "adjusted"
    elif best["dir_rank"] or best["pitch"] != pitches[0]:
        status = "adjusted"
    u = best["u"]
    face = (target_root[0] + u[0] * standoff, target_root[1] + u[1] * standoff, target_root[2] + eye_h)
    tgt_face = (target_root[0], target_root[1], target_root[2] + eye_h)
    # verify on the real pose function: a probe entry leaning at the solved spot
    probe = dict(entry, pos=list(best["body"]), verbs=[
        {"verb": "face", "at": 0.0, "dur": 0.01, "target": list(target_root)},
        {"verb": "lean_down_to_eye_level", "at": 0.0, "dur": 0.01, "eye_h": eye_h, "pitch": best["pitch"],
         "drop": best["drop"]}])
    probe["yaw"] = CV.yaw_to(best["body"], target_root)
    eye = CV.eye_point(probe, 5.0)
    m = creature_clearance(entry, eye, tgt_face, char_h)
    if abs(m["dz"]) > 0.08 or m["hood_clear"] < MIN_CLEAR - 1e-6 or m["lantern_clear"] < 0.0 \
            or not 1.05 <= m["face_gap"] <= 1.45:
        status = "failed"
    if log is not None:
        log.add("eye_level_approach", entry.get("id", "creature"), target_id, t, status,
                {"face_gap": m["face_gap"], "eye_dz": m["dz"], "hood_clear": m["hood_clear"],
                 "lantern_clear": m["lantern_clear"], "pitch": best["pitch"], "drop": best["drop"]})
    return {**best, "eye_h": eye_h, "face": face, "eye": eye, "metrics": m, "status": status}


# ----------------------------------------------------------------------------- props: surfaces and hands
def surface_top(env, xy, below_z=None, markers=True):
    """(z, footprint, source) of the surface under xy: an authored SURF marker within 0.6 m (its z), else the
    highest blocker top that contains xy (below `below_z` + 0.3 if given). None if nothing is there."""
    best = None
    for b in env.get("blockers", []):
        if b["min"][0] <= xy[0] <= b["max"][0] and b["min"][1] <= xy[1] <= b["max"][1] and b["max"][2] < 3.0:
            z = b["max"][2]
            if below_z is not None and z > below_z + 0.3:
                continue
            if best is None or z > best[0]:
                best = (z, (b["min"][0], b["min"][1], b["max"][0], b["max"][1]), b.get("id", "blocker"))
    if markers:
        for name, m in (env.get("markers") or {}).items():
            if m.get("kind") == "SURF" and math.dist(m["pos"][:2], xy[:2]) < 0.6:
                fp = best[1] if best else (m["pos"][0] - 0.3, m["pos"][1] - 0.3, m["pos"][0] + 0.3, m["pos"][1] + 0.3)
                return (m["pos"][2], fp, name)
    return best


def surface_named(env, name):
    """(z, footprint, name) of a SURF marker (its z, the footprint of the blocker under it) or a blocker id."""
    markers = env.get("markers") or {}
    if name in markers:
        m = markers[name]["pos"]
        top = surface_top(env, m[:2], None, markers=False)       # the counter it sits on (any height)
        fp = top[1] if top else (m[0] - 0.3, m[1] - 0.3, m[0] + 0.3, m[1] + 0.3)
        return (m[2], fp, name)
    b = next((b for b in env.get("blockers", []) if b.get("id") == name), None)
    return (b["max"][2], (b["min"][0], b["min"][1], b["max"][0], b["max"][1]), name) if b else None


def on_surface(prop: dict, surface, env, *, at=None, log: Log | None = None, t=0.0, prop_id="prop") -> dict:
    """Snap a prop (manifest dict: dimensions [x, y, z], origin bottom_center) onto a surface: a SURF marker
    name, a blocker id, or a world point (the surface under it). `at` is where on a named surface (a slide
    along the belt stays on the belt, never hops onto the register beside it). Its bottom goes to the surface
    top (z exact) and its footprint is pulled inside the surface's. Returns {"pos", "surface", "metrics"}."""
    dims = prop.get("dimensions") or (0.2, 0.2, 0.2)
    origin = prop.get("origin", "bottom_center")
    if isinstance(surface, str):
        top = surface_named(env, surface)
        if top is not None:
            fp = top[1]
            want = tuple(at) if at is not None else ((fp[0] + fp[2]) / 2, (fp[1] + fp[3]) / 2, top[0])
            mk = (env.get("markers") or {}).get(surface)
            if at is None and mk:
                want = tuple(mk["pos"])
        else:
            want = tuple(at or (0.0, 0.0, 0.0))
    else:
        want = tuple(surface)
        top = surface_top(env, want[:2], want[2] if len(want) > 2 else None)
    if top is None:
        if log is not None:
            log.add("on_surface", prop_id, str(surface), t, "failed", {"float": None}, "no surface under it")
        return {"pos": tuple(want), "surface": None, "metrics": {}}
    if isinstance(surface, str) and len(want) < 3:
        want = (want[0], want[1], top[0])
    z, fp, src = top
    hx, hy = dims[0] / 2, dims[1] / 2
    x = min(max(want[0], fp[0] + hx), fp[2] - hx) if fp[2] - fp[0] > 2 * hx else (fp[0] + fp[2]) / 2
    y = min(max(want[1], fp[1] + hy), fp[3] - hy) if fp[3] - fp[1] > 2 * hy else (fp[1] + fp[3]) / 2
    bottom = z if origin == "bottom_center" else z + dims[2] / 2
    pos = (x, y, bottom)
    err = (want[2] - bottom) if len(want) > 2 else 0.0
    moved = math.dist(want[:2], pos[:2])
    status = "solved" if abs(err) <= SURFACE_EPS and moved < 0.01 else "adjusted"
    if log is not None:
        log.add("on_surface", prop_id, src, t, status, {"z": z, "float_before": err, "xy_moved": moved})
    return {"pos": pos, "surface": src, "metrics": {"z": z, "float_before": err, "xy_moved": moved}}


GRIP = {"R": "RightGripAttachment", "L": "LeftGripAttachment"}


def in_hand(prop: dict, char_manifest: dict | None, char_id: str, hand: str = "R", *, log: Log | None = None,
            t=0.0, prop_id="prop") -> dict:
    """Parent a prop to a hand: the attachment name and the local offset that puts the prop's grip point
    (manifest "grip": center | bottom | top) in the fist. Falls back to the other hand if a rig lacks one."""
    hand = (hand or "R").upper()[:1]
    att = GRIP.get(hand, GRIP["R"])
    have = (char_manifest or {}).get("attachments") or {}
    status = "solved"
    if have and att not in have:
        other = GRIP["L" if hand == "R" else "R"]
        att, status = (other, "adjusted") if other in have else (att, "failed")
    dims = prop.get("dimensions") or (0.2, 0.2, 0.2)
    grip = prop.get("grip", "center")
    origin = prop.get("origin", "bottom_center")
    gz = {"center": dims[2] / 2, "bottom": 0.02, "top": dims[2] - 0.02}.get(grip, dims[2] / 2)
    if origin != "bottom_center":
        gz -= dims[2] / 2
    out = {"hand": att, "offset": (0.0, 0.0, -round(gz, 4))}
    if log is not None:
        log.add("in_hand", prop_id, f"{char_id}.{att}", t, status, {"grip_offset_z": -gz})
    return out


# ----------------------------------------------------------------------------- separation
def _min_gap(pa, pb, t0, t1, step=0.05, segs=None):
    from engine import acting as A
    best = (1e9, t0)
    t = t0
    while t <= t1 + 1e-9:
        a = A.root_at(pa, t, segs and segs[0])
        b = A.root_at(pb, t, segs and segs[1])
        d = math.dist(a[:2], b[:2])
        if d < best[0]:
            best = (d, t)
        t += step
    return best


def separation_violations(perfs: dict, cast, duration, step=0.1, sep=HARD_MIN_SEP):
    """[(a, b, t, d)] the first moment each pair of cast bodies is closer than sep (both visible)."""
    from engine import acting as A
    segs = {c: A._trajectory(perfs[c]) for c in cast}
    out, seen = [], set()
    n = int(duration / step)
    for k in range(n + 1):
        t = k * step
        pos = {c: A.root_at(perfs[c], t, segs[c]) for c in cast}
        vis = {c: (not perfs[c].visible) or any(a <= t < b for a, b in perfs[c].visible) for c in cast}
        for i, a in enumerate(cast):
            for b in cast[i + 1:]:
                if (a, b) in seen or not (vis[a] and vis[b]):
                    continue
                d = math.dist(pos[a][:2], pos[b][:2])
                if d < sep:
                    seen.add((a, b))
                    out.append((a, b, t, d))
    return out


def enforce_separation(plan, log: Log | None = None, max_wait=0.9) -> int:
    """After routing: for every pair of cast bodies that comes closer than SEPARATION while one of them moves,
    re-route that mover around the other's actual positions over the move; if still too close, the mover waits
    (its move starts up to `max_wait` s later, in 0.15 s steps). Pairs it cannot fix are logged as failed.
    Returns the number of moves changed."""
    from engine import acting as A
    perfs = plan.perfs
    cast = [c for c in perfs if plan.roles.get(c) != "extra"]
    static = PA.Obstacles.from_env(plan.env, BODY_R)
    changed = 0
    for a, b, t, d in separation_violations(perfs, cast, plan.duration, sep=SEPARATION):
        mover = None
        for c in (a, b):
            act = next((x for x in perfs[c].actions if x.verb in ("run_to", "walk_to", "back_to") and x.target
                        and x.start - 0.1 <= t <= _move_end(perfs[c], x) + 0.1), None)
            if act is not None:
                mover = (c, act)
                break
        other = b if mover and mover[0] == a else a
        if mover is None:                             # two bodies placed too close, standing: nothing moves
            if d < HARD_MIN_SEP and log is not None:
                log.add("separation", a, b, t, "failed", {"gap": d}, "placed closer than the hard minimum")
            elif log is not None:
                log.add("separation", a, b, t, "solved", {"gap": d}, "standing pair, above the hard minimum")
            continue
        c, act = mover
        t0, t1 = act.start, _move_end(perfs[c], act)
        before = _min_gap(perfs[c], perfs[other], t0, t1)[0]
        people = [A.root_at(perfs[other], t0 + 0.2 * k) for k in range(int((t1 - t0) / 0.2) + 2)]
        start = A.root_at(perfs[c], t0)
        old = (act.path, act.target, act.start)
        if len(act.path or []) <= 2:                  # a routed walk: route it again around the other body
            path = PA.find_path(start, act.target, static, people, sep=SEPARATION)
            act.path = [tuple(round(v, 3) for v in q) for q in path[1:-1]]
        # (a choreographed path - a circle, a dance - keeps its shape: only its timing may change)
        gap = _min_gap(perfs[c], perfs[other], t0, _move_end(perfs[c], act))[0]
        wait = 0.0
        while gap < SEPARATION - 0.05 and wait < max_wait:
            wait = round(wait + 0.15, 3)
            act.start = round(old[2] + wait, 3)
            gap = _min_gap(perfs[c], perfs[other], act.start, _move_end(perfs[c], act))[0]
        if gap < HARD_MIN_SEP:                        # neither helped: keep the authored move, flag it
            act.path, act.target, act.start = old
            gap = before
            status = "failed"
        else:
            status = "adjusted"
            changed += 1
        if log is not None:
            log.add("separation", c, other, t, status, {"gap_before": before, "gap_after": gap, "wait": wait,
                                                        "rerouted": status == "adjusted"})
    if log is not None and not any(r.kind == "separation" for r in log.records):
        log.add("separation", "cast", "cast", 0.0, "solved", {"pairs": len(cast) * (len(cast) - 1) // 2,
                                                             "min_gap": SEPARATION})
    return changed


def _move_end(perf, act):
    from engine import acting as A
    pts = [A.root_at(perf, act.start)] + list(act.path or []) + [act.target]
    L = sum(math.dist(pts[k][:2], pts[k + 1][:2]) for k in range(len(pts) - 1))
    speed = A.RUN_SPEED if act.verb == "run_to" else A.WALK_SPEED * (0.7 if act.verb == "back_to" else 1.0)
    return act.start + max(0.3, L / speed)


# ----------------------------------------------------------------------------- whole-plan checks (QA)
def audit_plan(plan_json: dict, env: dict, step=0.1) -> list[dict]:
    """Geometric constraint checks on a finished plan.json: [{code, level, msg, t, ...}]. Used by qa_validator
    and by the planner's pre-render summary (same numbers either way)."""
    from engine import acting as A
    from engine import creature_verbs as CV
    from engine.director import perf_from_json
    items = []
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan_json["characters"]}
    roles = {c["id"]: c["role"] for c in plan_json["characters"]}
    heights = {c["id"]: c.get("h", 2.0) for c in plan_json["characters"]}
    cast = [c for c in perfs if roles[c] != "extra"]
    for a, b, t, d in separation_violations(perfs, cast, plan_json["duration"], step):
        items.append({"code": "GEO_OVERLAP", "level": "error", "t": t,
                      "msg": f"{a} and {b} bodies overlap: {d:.2f} m apart at {t:.1f}s (min {HARD_MIN_SEP})"})
    # scripted cover: the hider is behind its prop for the whole crouch
    for r in plan_json.get("spatial", []):
        if r["kind"] == "behind_prop":
            m = env.get("markers", {}).get(r["target"])
            p = perfs.get(r["subject"])
            if not m or p is None:
                continue
            down = next((a.start for a in sorted(p.actions, key=lambda a: a.start)
                         if a.verb == "crouch" and a.start >= r["t"] - 0.3), None)
            if down is None:
                continue
            for t in (down + 0.3, down + 1.0):
                q = A.root_at(p, t)
                d = math.dist(q[:2], m["pos"][:2])
                if d < BODY_R + CART_R - 0.02:
                    items.append({"code": "GEO_COVER", "level": "error", "t": t,
                                  "msg": f"{r['subject']} inside {r['target']} ({d:.2f} m from its centre)"})
                elif d > 1.8:
                    items.append({"code": "GEO_COVER", "level": "warn", "t": t,
                                  "msg": f"{r['subject']} {d:.2f} m from {r['target']}: not behind it"})
        if r["status"] == "failed":
            items.append({"code": f"SOLVE_{r['kind'].upper()}", "level": "error", "t": r["t"],
                          "msg": f"{r['kind']} {r['subject']} -> {r['target']} unsolved: {r.get('note') or r['metrics']}"})
    # held / placed props: in a hand while held, on a surface top once placed
    for pr in plan_json.get("props", []):
        for e in pr["events"]:
            if e["do"] in ("place", "slide"):
                pos = e.get("pos") or e.get("to")
                top = surface_named(env, e["surface"]) if e.get("surface") else surface_top(env, pos[:2], pos[2])
                if top is None or abs(pos[2] - top[0]) > SURFACE_EPS:
                    items.append({"code": "GEO_PROP_FLOAT", "level": "error", "t": e["t"],
                                  "msg": f"{pr['id']} {e['do']} at z {pos[2]:.3f}, surface "
                                         f"{'none' if top is None else f'{top[0]:.3f}'}"})
            if e["do"] == "attach" and e.get("who") in perfs:
                hand = e.get("hand", "RightGripAttachment")
                if hand not in GRIP.values():
                    items.append({"code": "GEO_PROP_HAND", "level": "error", "t": e["t"],
                                  "msg": f"{pr['id']} attached to unknown hand {hand}"})
    # creature: eye-level leans keep the faces apart and the hood / lantern out of the target's head
    hero = next((c["id"] for c in plan_json["characters"] if c["role"] == "narrator"), None)
    for e in plan_json.get("centerpieces", []):
        for v in e.get("verbs", []):
            if v["verb"] != "lean_down_to_eye_level" or v.get("pitch", 24) < 20 or hero is None:
                continue
            t = v["at"] + v.get("dur", 0.8) + 0.3
            r = A.root_at(perfs[hero], t)
            face = (r[0], r[1], r[2] + heights[hero] * EYE_FRAC)
            m = creature_clearance(e, CV.eye_point(e, t), face, heights[hero])
            if m["hood_clear"] < MIN_CLEAR - 0.02 or m["lantern_clear"] < -0.02:
                items.append({"code": "GEO_CREATURE_CLEAR", "level": "error", "t": t,
                              "msg": f"{e['id']} hood {m['hood_clear']:.2f} m / lantern {m['lantern_clear']:.2f} m "
                                     f"from {hero}'s head"})
            if abs(m["dz"]) > 0.15:
                items.append({"code": "GEO_EYE_LEVEL", "level": "warn", "t": t,
                              "msg": f"{e['id']} eyes {m['dz']:+.2f} m off {hero}'s eye height"})
    return items
