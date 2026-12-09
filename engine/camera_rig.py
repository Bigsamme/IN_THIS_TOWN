"""9:16 camera director and line-of-sight solver, pure Python (no bpy).

A shot names a framing, subjects and a motivated MOVE STYLE; solve() turns it into a camera per frame
("az" is degrees added to the framing's default 3/4 azimuth, measured from where the subject's FACE points):

    {"t0": 3.2, "t1": 5.0, "framing": "medium", "subjects": ["red"], "az": 25, "style": "static"}

Framings (vertical span of the subject kept in frame, as fractions of its height, and the lens height):
    establish   an authored crane waypoint from the set (no subject needed)
    wide        whole body plus ground and context          medium      waist up
    medium_close chest up                                   close       head and shoulders
    extreme_close the eyes                                  low_hero    lens near the ground, looking up
    two_shot    two subjects side by side                   ots         over the first subject's shoulder onto the second
    insert      a prop or point, filling the frame

Camera grammar (every shot names a story-motivated move; no generic zoom-in on every cut):
    locked_deadpan    zero motion, crisp tripod framing: comedic timing, rule reveals, deadpan reactions
    handheld_tension  low-frequency handheld sway (0.3-0.9 Hz): sneaking, hiding, suspense
    whip_pan          a 4-6 frame rotational pan with motion blur from what a character looked at (whip_from)
                      onto what they just saw
    crash_zoom        a 5-6 frame focal-length + dolly punch-in, ONLY on a shock / twist realisation (motive),
                      fired at zoom_at (default: the cut)
    low_angle_tower   lens near the ground on a 24-28 mm, looking up: monster scale, power shifts
    ots_dialogue      over the listener's shoulder onto the speaker, kept on one side of the 180-degree line
                      between them (line_side), the speaker's face in the upper-middle third
    drift / drift_in  authored travel along a set waypoint: establishing shots and the loop return only
    (legacy names map onto the grammar: static -> locked_deadpan, handheld -> handheld_tension,
     push_in -> crash_zoom; "hits" adds a damped impact shake on top of any style)
Lenses: action / scale beats 24-28 mm deep focus; close-ups and reactions 50-85 mm at f/2.8 so the background
separates (solve() returns "fstop" and "focus", the distance to the subject's face).

Checks per shot (sampled through the shot): INSIDE (lens inside a blocker), BLOCK (a blocker between lens and a
subject's face), NEAR (another character looming in front of the lens), BACK (subject seen from behind
beyond back_angle_max), EDGE (face outside the frame or the
subject smaller than min_subject_height_frac). fix_shot() sweeps the azimuth, then the distance, until all pass.
"""
from __future__ import annotations

import math
import random

SENSOR_H = 36.0                       # vertical sensor, sensor_fit VERTICAL (as render_shot.py)
ASPECT = 9.0 / 16.0                   # width / height
FRAMINGS = {
    #               span lo, span hi (x subject height), lens mm, lens height (x h), default azimuth
    # default azimuths are 3/4 views on the character's LEFT, so a pointing/reaching right arm aims past the lens
    "wide":          (-0.35, 1.75, 24.0, 1.15, 20.0),
    "medium":        (0.12, 1.12, 30.0, 0.80, 24.0),      # knees up (R6 torsos are tall: this reads as a medium)
    "medium_close":  (0.36, 1.10, 45.0, 0.84, 32.0),      # waist up (f/2.8: the background separates)
    "close":         (0.52, 1.08, 65.0, 0.86, 30.0),      # chest up: the whole blocky head with shoulders
    "extreme_close": (0.68, 1.02, 80.0, 0.86, 22.0),       # the face fills the frame (long lens: no distortion,
                                                          # gesturing hands stay out of the lens)
    "low_hero":      (0.0, 1.25, 26.0, 0.14, 25.0),
    "tower":         (-0.05, 1.55, 26.0, 0.30, 8.0),       # low_angle_tower: looks up, but the face stays
                                                          # above the chest line (and what is held overhead fits)
    "insert":        (0.0, 0.0, 60.0, 0.0, 0.0),
}
SHAKE_S = 0.45

GRAMMAR = ("locked_deadpan", "handheld_tension", "whip_pan", "crash_zoom", "low_angle_tower", "ots_dialogue")
LOCKED = ("locked_deadpan", "low_angle_tower", "ots_dialogue", "crash_zoom", "whip_pan")   # tripod set-ups
TRAVEL = ("drift", "drift_in")            # authored waypoint travel: establishing / loop shots only
LEGACY = {"static": "locked_deadpan", "handheld": "handheld_tension", "push_in": "crash_zoom"}
SHOCK_MOTIVES = ("shock", "twist", "realization", "reveal")
WHIP_F = 5                                # whip pan length (frames at 30 fps): 4-6
CRASH_F = 6                               # crash zoom punch (frames): 5-6
CRASH_ZOOM = 1.9                          # focal length multiplier of a crash zoom ...
CRASH_ZOOM_BY = {"wide": 1.6, "medium": 1.6, "low_hero": 1.6, "medium_close": 1.45, "close": 1.3,
                 "extreme_close": 1.15}       # ... by framing: it lands on a close-up, never past the face
FPS = 30
ACTION_LENS = (24.0, 28.0)                # action / scale beats
CLOSE_LENS = (50.0, 85.0)                 # close-ups, reactions
CLOSE_FSTOP = 2.8
CLOSE_FRAMINGS = ("medium_close", "close", "extreme_close")
FSTOP = {"establish": 8.0, "wide": 6.0, "medium": 4.0, "two_shot": 4.0, "low_hero": 5.6, "insert": 2.8,
         "ots": 2.8, "two_ots": 4.0, "fg_two": 4.0}
UI_BOTTOM = 0.80                          # 9:16 mobile UI: caption / username band below this (y down, 0..1)
UI_RIGHT = 0.86                           # like / comment / share rail right of this ...
UI_RIGHT_FROM = 0.42                      # ... from this height down
HAT_MARGIN = 0.07                         # head box grows by this (x height) above the face: caps, hair, horns


def grammar(style) -> str:
    """The camera-grammar name of a (possibly legacy) style."""
    return LEGACY.get(style or "static", style or "static")


def ots_shoulder(listener: str, speaker: str, line_side: int = 1) -> str:
    """Which shoulder an OTS looks over so every shot of a pair stays on ONE side of the line between them
    (180-degree rule): the line runs from the alphabetically first character to the other."""
    a, b = sorted((listener, speaker))
    sgn = line_side if listener == a else -line_side
    return "right" if sgn > 0 else "left"


def validate_grammar(shots) -> list[str]:
    """Problems with the plan's camera language: unknown / unmotivated moves, crash zooms without a shock,
    back-to-back zooms, whip pans with nothing to whip from, travel outside establishing / loop shots."""
    out = []
    prev = None
    for k, s in enumerate(shots):
        st = s.get("style", "static")
        g = grammar(st)
        if st in TRAVEL:
            if s["framing"] != "establish" and s.get("beat") not in ("loop", "hook", "mystery") and not s.get("loop"):
                out.append(f"shot {k}: {st} travel on a {s['framing']} (travel is for establishing / loop shots)")
        elif g not in GRAMMAR:
            out.append(f"shot {k}: style {st!r} is not camera grammar")
        if g == "crash_zoom" and s.get("motive") not in SHOCK_MOTIVES:
            out.append(f"shot {k}: crash_zoom without a shock / twist motive")
        if g == "crash_zoom" and prev == "crash_zoom":
            out.append(f"shot {k}: two crash zooms in a row")
        if g == "whip_pan" and s.get("whip_from") is None and k == 0:
            out.append(f"shot {k}: whip_pan with nothing to whip from")
        prev = g
    return out


def lens_for(shot, lens) -> float:
    """Clamp the lens to the beat's range: action / scale 24-28 mm, close-ups / reactions 50-85 mm."""
    g = grammar(shot.get("style"))
    if shot.get("lens") is not None:
        return lens                                    # an authored lens wins
    if g == "low_angle_tower" or shot["framing"] in ("wide", "low_hero"):
        return max(ACTION_LENS[0], min(ACTION_LENS[1], lens))
    if shot["framing"] in ("close", "extreme_close") or g == "ots_dialogue":
        return max(CLOSE_LENS[0], min(CLOSE_LENS[1], lens))
    return lens


def fstop_for(shot) -> float:
    if shot["framing"] in CLOSE_FRAMINGS or grammar(shot.get("style")) == "ots_dialogue":
        return CLOSE_FSTOP
    if grammar(shot.get("style")) == "low_angle_tower":
        return FSTOP["low_hero"]
    return FSTOP.get(shot["framing"], 4.0)


# ----------------------------------------------------------------------------- vector helpers
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def lerp(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def vfov(lens):
    return 2 * math.atan(SENSOR_H / 2 / lens)


def facing_vec(yaw_deg):
    a = math.radians(yaw_deg)
    return (math.sin(a), -math.cos(a), 0.0)          # yaw 0 faces -Y


# ----------------------------------------------------------------------------- subjects
def subject_pose(sid, t, world):
    """world["subjects"][sid](t) -> {"pos": (x, y, z), "yaw": deg, "h": height}; points pass through."""
    if isinstance(sid, (list, tuple)):
        return {"pos": tuple(sid), "yaw": 0.0, "h": 0.4}
    return world["subjects"][sid](t)


def face_point(s):
    if s.get("face"):                     # a creature's real eye position (leaning, sunk, turned)
        return tuple(s["face"])
    return (s["pos"][0], s["pos"][1], s["pos"][2] + s["h"] * 0.9)


# ----------------------------------------------------------------------------- solving
def _base_camera(shot, t, world, az_extra=0.0, dist_scale=1.0):
    fr = shot["framing"]
    if fr == "establish":
        wp = world["waypoints"][shot["waypoint"]]
        wp2 = world["waypoints"].get(shot.get("to_waypoint", shot["waypoint"]), wp)
        u = smooth((t - shot["t0"]) / max(1e-3, shot["t1"] - shot["t0"]))
        return lerp(wp["pos"], wp2["pos"], u), lerp(wp["target"], wp2["target"], u), lerp((wp["lens"],), (wp2["lens"],), u)[0]
    subs = [subject_pose(s, t, world) for s in shot["subjects"]]
    a = subs[0]
    g = grammar(shot.get("style"))
    if g == "low_angle_tower" and fr not in ("insert", "ots", "two_ots", "fg_two", "two_shot"):
        fr = "tower"                                       # a low, near-frontal set-up on an action lens
    if g == "ots_dialogue" and len(subs) > 1:
        return _ots_dialogue(shot, a, subs[1], dist_scale, az_extra)
    if fr == "ots" and len(subs) > 1:
        b = subs[1]
        d = norm(sub(b["pos"], a["pos"]))
        side = norm(cross(d, (0, 0, 1)))
        sgn = 1 if shot.get("shoulder", "right") == "right" else -1
        pos = add(add(a["pos"], d, -0.75 * dist_scale * shot.get("ots_back", 1.0)), side, 0.42 * sgn)
        pos = (pos[0], pos[1], a["pos"][2] + a["h"] * 0.97)
        return pos, face_point(b), shot.get("lens", 35.0)
    if fr == "fg_two" and len(subs) > 1:
        # foreground two-shot: the lens in front of the first subject's face (3/4), slid toward the second, so
        # the first face is big in the foreground and the second subject sits in mid-shot behind / beside it
        b = subs[1]
        fa, fb = face_point(a), face_point(b)
        f = facing_vec(shot.get("fg_yaw", a["yaw"]))          # his body's facing (his head may be turned)
        side = norm(cross(f, (0, 0, 1)))
        if dot(side, sub(fb, fa)) < 0:
            side = (-side[0], -side[1], 0.0)
        D = shot.get("fg_dist", 1.9) * dist_scale * shot.get("ots_back", 1.0)
        if az_extra:                                              # fixes swing it around the first face
            ca, sa = math.cos(math.radians(az_extra * 0.5)), math.sin(math.radians(az_extra * 0.5))
            f = (f[0] * ca - f[1] * sa, f[0] * sa + f[1] * ca, 0.0)
        lens = shot.get("lens", 26.0)
        half = math.atan(SENSOR_H * ASPECT / 2 / lens) * 0.78       # both faces inside 78% of the half width
        for _ in range(8):                                           # step back until both faces fit
            pos = add(add(fa, f, D), side, shot.get("fg_lat", 0.4))
            pos = (pos[0], pos[1], fa[2] + shot.get("fg_dz", 0.0))
            ua, ub = norm(sub(fa, pos)), norm(sub(fb, pos))
            if math.acos(max(-1.0, min(1.0, dot((ua[0], ua[1], 0), (ub[0], ub[1], 0)) /
                                     (math.hypot(ua[0], ua[1]) * math.hypot(ub[0], ub[1]) or 1)))) < 2 * half:
                break
            D *= 1.18
        w = shot.get("fg_aim", 0.5)                                  # aim between the two faces (by angle)
        aim = norm(add(ua, ub, w / max(1e-3, 1 - w)))
        return pos, add(pos, aim, 3.0), lens
    if fr == "two_ots" and len(subs) > 1:
        # pulled-back over-the-shoulder two-shot across something (a counter, a belt): the lens beside and behind
        # the first subject, well off the line, both faces in frame
        b = subs[1]
        fa, fb = face_point(a), face_point(b)
        d = norm((fb[0] - fa[0], fb[1] - fa[1], 0.0))
        side = norm(cross(d, (0, 0, 1)))
        sgn = 1 if shot.get("shoulder", "right") == "right" else -1
        back = shot.get("back", 1.3) * dist_scale * shot.get("ots_back", 1.0)
        pos = add(add(fa, d, -back), side, shot.get("lat", 1.0) * sgn)
        pos = (pos[0], pos[1], fa[2] + shot.get("dz", 0.15))
        return pos, lerp(fa, fb, 0.55), shot.get("lens", 24.0)
    lo, hi, lens, lh, az0 = FRAMINGS["medium" if fr == "two_shot" else fr]
    lens = shot.get("lens", lens)
    az = a["yaw"] + az0 + shot.get("az", 0.0) + az_extra + shot.get("orbit", 0.0) * smooth(
        (t - shot["t0"]) / max(1e-3, shot["t1"] - shot["t0"]))
    toward = facing_vec(az)
    if fr == "insert":
        tgt = a["pos"]
        d = max(0.25, shot.get("fill", 0.5) * lens / (SENSOR_H * ASPECT)) * dist_scale
        return add(tgt, (toward[0] * d, toward[1] * d, 0.18 * d)), tgt, lens
    h = a["h"]
    if fr == "two_shot":
        b = subs[1]
        mid = lerp(a["pos"], b["pos"], 0.5)
        sep = math.dist(a["pos"][:2], b["pos"][:2])
        perp = norm(cross(norm(sub(b["pos"], a["pos"])), (0, 0, 1)))
        if dot(perp, toward) < 0:
            perp = (-perp[0], -perp[1], 0)
        if az_extra:                                             # swing around the pair's midpoint
            ca, sa = math.cos(math.radians(az_extra)), math.sin(math.radians(az_extra))
            perp = (perp[0] * ca - perp[1] * sa, perp[0] * sa + perp[1] * ca, 0.0)
        span_w = (sep + 1.2) / 0.8                               # both bodies inside 80% of the width
        d = span_w / (2 * math.tan(vfov(lens) * ASPECT / 2)) * dist_scale
        cz = mid[2] + h * 0.85
        return (mid[0] + perp[0] * d, mid[1] + perp[1] * d, cz), (mid[0], mid[1], mid[2] + h * 0.75), lens
    span = (hi - lo) * h
    d = span / (2 * math.tan(vfov(lens) / 2)) * dist_scale
    tgt = (a["pos"][0], a["pos"][1], a["pos"][2] + (lo + hi) / 2 * h)
    pos = (tgt[0] + toward[0] * d, tgt[1] + toward[1] * d, a["pos"][2] + lh * h)
    if fr == "low_hero":
        tgt = (tgt[0], tgt[1], a["pos"][2] + 0.75 * h)
    if fr == "tower":
        tgt = (tgt[0], tgt[1], a["pos"][2] + 0.95 * h)
    return pos, tgt, lens


OTS_HEAD_R = 0.38            # listener's head with hat / hair, as seen past (m)
OTS_FACE_R = 0.22            # speaker's face that must stay clear (m)


def _ots_dialogue(shot, a, b, dist_scale=1.0, az_extra=0.0):
    """Over the LISTENER a's shoulder onto the SPEAKER b: the lens just behind and beside a's head on the
    shoulder side (the side the director keeps for the whole exchange), aimed so b's face sits in the upper-middle
    third, a little toward the open side of the frame; a's shoulder and the back of its head frame the edge."""
    fa, fb = face_point(a), face_point(b)
    d = norm((fb[0] - fa[0], fb[1] - fa[1], 0.0))
    side = norm(cross(d, (0, 0, 1)))
    sgn = 1 if shot.get("shoulder", "right") == "right" else -1
    back = shot.get("ots_back", 0.85) * dist_scale
    lat = shot.get("ots_lat", 0.5) + 0.004 * az_extra
    for _ in range(12):                    # slide out until the listener's head (hat, hair) clears the face
        pos = add(add(fa, d, -back), side, lat * sgn)
        pos = (pos[0], pos[1], fa[2] + shot.get("ots_dz", 0.08))
        ua, ub = norm(sub(fa, pos)), norm(sub(fb, pos))
        sep = math.acos(max(-1.0, min(1.0, dot(ua, ub))))
        need = OTS_HEAD_R / max(0.2, math.dist(pos, fa)) + OTS_FACE_R / max(0.2, math.dist(pos, fb))
        if sep >= need:
            break
        lat += 0.08
    lens = shot.get("lens", 50.0)
    dist = math.dist(pos, fb)
    th = math.tan(vfov(lens) / 2)
    up_third, toward = shot.get("face_y", 0.33), shot.get("face_x", 0.22)
    tgt = add(fb, (0, 0, -1), up_third * th * dist)                      # face lands above the frame centre
    tgt = add(tgt, side, -sgn * toward * th * ASPECT * dist)             # and away from the shoulder edge
    return pos, tgt, lens


def _whip_curve(u: float) -> float:
    """Whip pan: accelerates hard, decelerates hard (ease-in-out cubic), lands with a tiny settle."""
    if u <= 0:
        return 0.0
    if u < 1:
        return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2
    x = (u - 1) * WHIP_F / 2.0
    return 1.0 + 0.025 * x * math.exp(1 - x)


def _slerp_dir(a, b, w):
    a, b = norm(a), norm(b)
    c = max(-1.0, min(1.0, dot(a, b)))
    om = math.acos(c)
    if om < 1e-4:
        return b
    sa = math.sin((1 - w) * om) / math.sin(om)
    sb = math.sin(w * om) / math.sin(om)
    return norm((a[0] * sa + b[0] * sb, a[1] * sa + b[1] * sb, a[2] * sa + b[2] * sb))


def _style(shot, t, pos, tgt, lens, world, seed):
    st = shot.get("style", "static")
    g = grammar(st)
    u = (t - shot["t0"]) / max(1e-3, shot["t1"] - shot["t0"])
    roll, blur = 0.0, False
    if st == "push_in" and not shot.get("motive"):   # legacy slow push (old plans only; the director never
        k = 1.0 - 0.25 * smooth(u)                    # writes it any more)
        pos = add(tgt, sub(pos, tgt), k)
    elif g == "crash_zoom":                          # 5-6 frame punch: focal length x1.9 and a short dolly in
        z = (t - shot.get("zoom_at", shot["t0"])) * FPS / CRASH_F
        if z > 0:
            from engine.animator import ease_out_cubic, settle
            k = ease_out_cubic(z) + (settle((z - 1) * CRASH_F / FPS, 0.06) if z > 1 else 0.0)
            lens0 = lens
            lens = lens * (1 + (shot.get("zoom", CRASH_ZOOM_BY.get(shot["framing"], CRASH_ZOOM)) - 1) * k)
            if shot.get("subjects") and shot["framing"] != "establish":   # the punch lands ON the eyes,
                face = face_point(subject_pose(shot["subjects"][0], t, world))   # in the upper third
                lift = 0.3 * math.tan(vfov(lens) / 2) * math.dist(pos, face)
                tgt = lerp(tgt, (face[0], face[1], face[2] - lift), min(1.0, k))
            del lens0
            pos = add(tgt, sub(pos, tgt), 1.0 - 0.12 * k)
            blur = z < 1.15
    elif st in TRAVEL:                               # drift leaves the authored spot; drift_in arrives on it
        side = norm(cross(norm(sub(tgt, pos)), (0, 0, 1)))
        pos = add(pos, side, (smooth(u) - (1.0 if st == "drift_in" else 0.0)) * 0.6)
    elif g == "whip_pan" and shot.get("whip_from") is not None:
        z = (t - shot["t0"]) * FPS / shot.get("whip_frames", WHIP_F)
        w = _whip_curve(z)
        dist = math.dist(pos, tgt)
        tgt = add(pos, _slerp_dir(sub(shot["whip_from"], pos), sub(tgt, pos), w), dist)
        blur = 0.0 <= z < 1.1
    if g == "handheld_tension" or (shot.get("handheld") and g != "locked_deadpan"):
        r = random.Random(seed)                      # low-frequency sway: breathing operator, never jitter
        ph = [r.uniform(0, 6.28) for _ in range(7)]
        amp = shot.get("sway", 0.03)
        pos = add(pos, (amp * math.sin(t * 2.6 + ph[0]) + amp * 0.4 * math.sin(t * 5.3 + ph[1]),
                        amp * 0.7 * math.sin(t * 2.0 + ph[2]), amp * 0.5 * math.sin(t * 3.4 + ph[3])))
        aim = 0.6 * amp
        tgt = add(tgt, (aim * math.sin(t * 1.9 + ph[5]), aim * math.sin(t * 2.3 + ph[6]), aim * math.sin(t * 1.5 + ph[4])))
        roll = 0.45 * math.sin(t * 1.7 + ph[4])
    for hit in shot.get("hits", []):                 # damped impact shake, only on heavy hits / slams
        dt_ = t - hit
        if 0 <= dt_ < SHAKE_S:
            k = math.exp(-dt_ * 9.0) * 0.06
            pos = add(pos, (k * math.sin(dt_ * 71), k * 0.6 * math.cos(dt_ * 53), k * math.sin(dt_ * 89)))
            roll += 1.5 * math.exp(-dt_ * 9.0) * math.sin(dt_ * 61)
    return pos, tgt, lens, roll, blur


_TRAVEL_CACHE: dict = {}
TRAVEL_M = 1.0              # a subject that moves further than this inside a shot gets a follow camera


def _travels(shot, world) -> bool:
    """Does the shot's first subject travel (walk, run, get thrown) during the shot? Then the camera follows it
    like an operator instead of sitting on a tripod."""
    s0 = shot["subjects"][0]
    if not isinstance(s0, str):
        return False
    key = (id(world), s0, shot["t0"], shot["t1"])
    if key not in _TRAVEL_CACHE:
        if len(_TRAVEL_CACHE) > 20000:
            _TRAVEL_CACHE.clear()
        ps = [subject_pose(s0, shot["t0"] + (shot["t1"] - shot["t0"]) * u, world)["pos"] for u in (0, .25, .5, .75, 1)]
        _TRAVEL_CACHE[key] = max(math.dist(a, b) for a in ps for b in ps) > TRAVEL_M
    return _TRAVEL_CACHE[key]


def face_turn(shot, world, n=9) -> tuple[float, float]:
    """(largest face-yaw change inside the shot in degrees, the time the turn passes its midpoint)."""
    s0 = shot["subjects"][0]
    ts = [shot["t0"] + (shot["t1"] - shot["t0"]) * k / (n - 1) for k in range(n)]
    ys = [subject_pose(s0, t, world)["yaw"] for t in ts]
    ys = [ys[0] + ((y - ys[0] + 180) % 360 - 180) for y in ys]
    lo, hi = min(ys), max(ys)
    mid = (lo + hi) / 2
    cross = next((t for t, a, b in zip(ts[1:], ys, ys[1:]) if (a - mid) * (b - mid) <= 0), ts[n // 2])
    return hi - lo, cross


def solve(shot, t, world, seed=0):
    """-> {"pos", "target", "lens", "roll", "fstop", "focus", "blur"} for time t inside the shot (uses the shot's
    chosen fix). focus is the distance to the first subject's face (the target for subjectless shots)."""
    fix = shot.get("fix", {})
    if grammar(shot.get("style")) in LOCKED and shot["framing"] not in ("establish",) and shot.get("subjects") \
            and not _travels(shot, world):
        # tripod: the camera is set up once for the shot (at lock_t) and never orbits with a head turn or a
        # glance; it only pans to follow a subject that physically travels (or drops into a crouch)
        tl = shot.get("lock_t", shot["t0"] + fix.get("lock_u", 0.4) * (shot["t1"] - shot["t0"]))
        pos, tgt, lens = _base_camera(shot, tl, world, fix.get("az", 0.0), fix.get("dist", 1.0))
        s0 = shot["subjects"][0]
        if isinstance(s0, str):
            a, b = subject_pose(s0, tl, world)["pos"], subject_pose(s0, t, world)["pos"]
            tgt = add(tgt, sub(b, a))
    else:
        pos, tgt, lens = _base_camera(shot, t, world, fix.get("az", 0.0), fix.get("dist", 1.0))
    lens = lens_for(shot, lens) if shot["framing"] != "establish" else lens
    pos, tgt, lens, roll, blur = _style(shot, t, pos, tgt, lens, world, seed)
    focus = math.dist(pos, tgt)
    if shot["framing"] not in ("establish", "insert") and shot.get("subjects"):
        fi = 1 if grammar(shot.get("style")) == "ots_dialogue" and len(shot["subjects"]) > 1 else 0
        focus = math.dist(pos, face_point(subject_pose(shot["subjects"][fi], t, world)))
    return {"pos": pos, "target": tgt, "lens": lens, "roll": roll, "fstop": fstop_for(shot), "focus": focus,
            "blur": blur}


# ----------------------------------------------------------------------------- checks
def _seg_box(p0, p1, bmin, bmax):
    """Segment p0->p1 hits the axis-aligned box? (slab test)"""
    t0, t1 = 0.0, 1.0
    d = sub(p1, p0)
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if p0[i] < bmin[i] or p0[i] > bmax[i]:
                return False
        else:
            a, b = (bmin[i] - p0[i]) / d[i], (bmax[i] - p0[i]) / d[i]
            a, b = min(a, b), max(a, b)
            t0, t1 = max(t0, a), min(t1, b)
            if t0 > t1:
                return False
    return True


def _inside(p, bmin, bmax, pad=0.15):
    return all(bmin[i] - pad <= p[i] <= bmax[i] + pad for i in range(3))


def project(cam, p):
    """World point -> (x, y) in frame units (-1..1 both ways; y up) and depth, for camera dict."""
    f = norm(sub(cam["target"], cam["pos"]))
    r = norm(cross(f, (0, 0, 1)))
    u = cross(r, f)
    v = sub(p, cam["pos"])
    z = dot(v, f)
    if z <= 1e-3:
        return None
    th = math.tan(vfov(cam["lens"]) / 2)
    return (dot(v, r) / z / (th * ASPECT), dot(v, u) / z / th, z)


def subject_box(s, half=0.42):
    x, y, z = s["pos"]
    return (x - half, y - half, z), (x + half, y + half, z + s["h"])


def check_frame(shot, cam, t, world, cfg):
    """Problems for one camera sample: list of (code, detail)."""
    probs = []
    blockers = world.get("blockers", [])
    for b in blockers:
        if _inside(cam["pos"], b["min"], b["max"]):
            probs.append(("INSIDE", b["id"]))
            break
    if shot["framing"] in ("establish", "insert"):
        return probs
    if grammar(shot.get("style")) == "whip_pan" and shot.get("whip_from") is not None and \
            t < shot["t0"] + 1.15 * shot.get("whip_frames", WHIP_F) / FPS:
        return probs                                  # mid-whip: a blur on its way to the subject
    subs = [subject_pose(s, t, world) for s in shot["subjects"]]
    others = [subject_pose(o, t, world) for o in world["subjects"] if o not in shot["subjects"]]
    others = [o for o in others if not o.get("hidden")]         # not on screen yet / any more
    for o in others:                                  # nobody looms in front of the lens
        bmin, bmax = subject_box(o, 0.35)
        pts = [project(cam, (x, y, z)) for x in (bmin[0], bmax[0]) for y in (bmin[1], bmax[1])
               for z in (bmin[2], bmax[2])]
        pts = [q for q in pts if q is not None]
        if pts and min(q[2] for q in pts) < 1.6:
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            if min(xs) < 1.0 and max(xs) > -1.0 and min(ys) < 1.0 and max(ys) > -1.0:
                probs.append(("NEAR", "character in front of the lens"))
    for i, s in enumerate(subs):
        fp = face_point(s)
        ots = shot["framing"] in ("ots", "two_ots") or grammar(shot.get("style")) == "ots_dialogue"
        if not (ots and i == 0):                                     # the OTS shoulder is meant to be in front
            for b in blockers:
                if _seg_box(cam["pos"], fp, b["min"], b["max"]) and not _inside(fp, b["min"], b["max"], 0.0):
                    probs.append(("BLOCK", b["id"]))
                    break
            for o in others:
                bmin, bmax = subject_box(o, 0.3)
                if _seg_box(cam["pos"], fp, bmin, bmax):
                    probs.append(("BLOCK", "character"))
                    break
        if ots and i == 0:
            continue
        to_cam = norm(sub(cam["pos"], s["pos"]))
        ang = math.degrees(math.acos(max(-1, min(1, dot(norm(facing_vec(s["yaw"])), norm((to_cam[0], to_cam[1], 0)))))))
        if ang > cfg.get("back_angle_max_deg", 75) and not shot.get("allow_back"):
            probs.append(("BACK", f"{ang:.0f}deg"))
        pr = project(cam, fp)
        if pr is None or abs(pr[0]) > 0.9 or pr[1] > 0.95 or pr[1] < -0.95:
            probs.append(("EDGE", "face out of frame"))
            continue
        probs += head_clearance(cam, s, cfg)
        foot = project(cam, s["pos"])
        if foot is not None and shot["framing"] in ("wide", "medium", "two_shot", "low_hero"):
            frac = (pr[1] - foot[1]) / 2 / 0.9
            if frac < cfg.get("min_subject_height_frac", 0.18):
                probs.append(("EDGE", f"subject only {frac:.0%} of frame height"))
    return probs


def head_clearance(cam, s, cfg=None):
    """The face (eyes to chin, cheek to cheek; on framings wider than a close-up the whole head with its hat
    margin) is inside the frame and clear of the mobile UI zones: CROP when any of it leaves the frame, UI when
    the face sits in the caption band or under the right rail."""
    cfg = cfg or {}
    fp = face_point(s)
    h = s.get("h", 2.0)
    hh, hw = (0.3, 0.3) if s.get("face") else (0.1 * h, 0.1 * h)
    top = hh + (HAT_MARGIN * h if cam.get("lens", 30.0) <= 28.0 and not s.get("face") else 0.0)
    if cam.get("lens", 30.0) >= 70.0:               # an extreme close-up is about the eyes: brow and chin may go
        top = hh = 0.6 * hh
    pts = []
    for dz in (-hh, top):
        for dx in (-hw, hw):
            for dy in (-hw, hw):
                pr = project(cam, (fp[0] + dx, fp[1] + dy, fp[2] + dz))
                if pr is None:
                    return [("CROP", "head behind the lens")]
                pts.append(((pr[0] + 1) / 2, (1 - pr[1]) / 2))
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    out = []
    # a face wider / taller than the frame is an intentional fill (extreme close-up), not a crop
    if ((x0 < 0.0 or x1 > 1.0) and x1 - x0 < 0.95) or ((y0 < 0.0 or y1 > 1.0) and y1 - y0 < 0.95):
        out.append(("CROP", "face cut by the frame edge"))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if cy > cfg.get("ui_bottom", UI_BOTTOM) or (cx > cfg.get("ui_right", UI_RIGHT)
                                                 and cy > cfg.get("ui_right_from", UI_RIGHT_FROM)):
        out.append(("UI", "face under the mobile UI"))
    return out


def check_shot(shot, world, cfg, samples=None, seed=0):
    """Problems sampled across the WHOLE shot (about every 0.25 s, 4-16 samples), not just its first frame."""
    out = []
    if samples is None:
        samples = max(4, min(16, int(math.ceil((shot["t1"] - shot["t0"]) / 0.25))))
    for k in range(samples):
        t = shot["t0"] + (shot["t1"] - shot["t0"]) * (k + 0.5) / samples
        cam = solve(shot, t, world, seed)
        out += [(code, d, round(t, 2)) for code, d in check_frame(shot, cam, t, world, cfg)]
    return out


TIGHTER = {"two_shot": "medium", "wide": "medium", "medium": "medium_close", "medium_close": "close",
           "low_hero": "medium", "ots": "medium_close"}


def fix_shot(shot, world, cfg, seed=0):
    """Find a camera that clears every check; records shot["fix"] and returns (ok, problems_before).

    1. the authored angle swung by 15 deg, then by sweep_degrees, at distances 1.0/0.8/0.65/1.2;
    2. a full ring (every 30 deg) at those distances;
    3. a tighter framing (a two-shot becomes a single on its first subject), then 1 and 2 again.
    """
    before = check_shot(shot, world, cfg, seed=seed)
    if not before or shot["framing"] == "establish":
        return (not before), before
    sweep = [0, 15, -15] + [a for a in cfg.get("sweep_degrees", [30, -30, 45, -45, 90, -90]) if a not in (15, -15)]
    ring = [a for a in range(0, 360, 30) if a not in sweep and a - 360 not in sweep]
    fine = [5, -5, 10, -10, 20, -20, 25, -25, 35, -35]          # last resort: small nudges between the steps
    orig = (shot["framing"], list(shot["subjects"]))
    framing = shot["framing"]
    best = (_badness(before), shot["framing"], list(shot["subjects"]), {}, shot.get("style"))
    locked = grammar(shot.get("style")) in LOCKED
    sets = [None, 0.12, 0.85] if locked and "lock_t" not in shot else [None]   # tripod: also set up early / late
    for attempt in range(4):
        for azs, lk, dist, az in ((azs, lk, dist, az) for azs in (sweep, ring, fine) for lk in sets
                                  for dist in (1.0, 0.8, 0.65, 1.2) for az in azs):
            shot["fix"] = {"az": float(az), "dist": dist}
            if lk is not None:
                shot["fix"]["lock_u"] = lk
            if framing != orig[0]:
                shot["fix"]["framing_from"] = orig[0]
            probs = check_shot(shot, world, cfg, seed=seed)
            if not probs:
                return True, before
            if _badness(probs) < best[0]:
                best = (_badness(probs), shot["framing"], list(shot["subjects"]), dict(shot["fix"]), shot.get("style"))
        framing = TIGHTER.get(framing)
        if not framing:
            break
        ots = shot["framing"] in ("ots", "two_ots") or grammar(shot.get("style")) == "ots_dialogue"
        if ots and len(shot["subjects"]) > 1:            # an over-the-shoulder tightens onto the SPEAKER
            shot["subjects"] = shot["subjects"][1:2]
            if grammar(shot.get("style")) == "ots_dialogue":
                shot["style"] = "locked_deadpan"
        elif shot["framing"] == "two_shot" or framing != "two_shot":
            shot["subjects"] = shot["subjects"][:1] if framing != "two_shot" else shot["subjects"]
        shot["framing"] = framing
    # nothing is clean everywhere (a walker crosses the lens for a moment...): keep the least-bad camera found
    _b, shot["framing"], shot["subjects"], shot["fix"], shot["style"] = best
    return False, before


SEVERITY = {"INSIDE": 100, "BLOCK": 20, "EDGE": 20, "CROP": 12, "BACK": 10, "NEAR": 6, "UI": 3}


def _badness(probs) -> int:
    return sum(SEVERITY.get(p[0], 5) for p in probs)


# ----------------------------------------------------------------------------- screen layout (captions, faces)
CAPTION_H = 0.085          # caption box height, fraction of frame height (2 lines of LuckiestGuy at 74 px)
CAPTION_W = 0.78           # width fraction, left aligned at 0.07
CAPTION_X0 = 0.07
MIN_FACE_H = 0.035         # faces smaller than this (fraction of frame height) are unreadable: captions may cross


def shot_at(shots, t):
    for k, s in enumerate(shots):
        if s["t0"] <= t < s["t1"]:
            return k, s
    return len(shots) - 1, shots[-1]


# ----------------------------------------------------------------------------- faces on screen
def face_rects(plan, world, t, shots=None):
    """Screen rectangles (x0, y0, x1, y1 in 0..1, y down) of every visible face at time t."""
    shots = shots or plan["shots"]
    k, shot = shot_at(shots, t)
    cam = solve(shot, t, world, seed=k)
    out = []
    for cid, fn in world["subjects"].items():
        if shot["framing"] in ("ots", "two_ots") and shot["subjects"] and cid == shot["subjects"][0]:
            continue                                  # the shoulder we look over: the back of its head
        s = fn(t)
        if s.get("hidden"):
            continue
        fp = face_point(s)
        hh, hw = (0.42, 0.34) if s.get("face") else (0.16 * s["h"], 0.14 * s["h"])   # a creature's hood, not 1/6 of it
        pts = []
        for dz in (-hh, hh):
            for dx in (-hw, hw):
                for dy in (-hw, hw):
                    pr = project(cam, (fp[0] + dx, fp[1] + dy, fp[2] + dz))
                    if pr:
                        pts.append(pr)
        if len(pts) < 8:
            continue
        xs = [(p[0] + 1) / 2 for p in pts]
        ys = [(1 - p[1]) / 2 for p in pts]
        r = (max(0, min(xs)), max(0, min(ys)), min(1, max(xs)), min(1, max(ys)))
        if r[0] < r[2] and r[1] < r[3] and r[3] - r[1] >= MIN_FACE_H:
            out.append({"id": cid, "rect": r})
    return out


def caption_layout(plan, world, cfg):
    """Vertical position (top, fraction of height) for each caption chunk: just below the lowest face on screen
    during the chunk, kept above the bottom safe zone; falls back to the upper third if faces fill the frame."""
    cc = cfg.get("captions", {})
    floor = 1.0 - cc.get("safe_bottom_frac", 0.20) - CAPTION_H
    out = []
    for ch in plan["captions"]:
        ts = [ch["t0"] + (ch["t1"] - ch["t0"]) * u for u in (0.0, 0.5, 0.99)]
        faces = [f for t in ts for f in face_rects(plan, world, t)]
        band = [f["rect"] for f in faces if f["rect"][0] < CAPTION_X0 + CAPTION_W and f["rect"][2] > CAPTION_X0]
        y = 0.60
        if band:
            # prefer just below the faces; else the free slot nearest the lower-middle; else the safe floor
            low = max(r[3] for r in band) + 0.02
            cands = ([low] if low <= floor else []) + sorted(
                (0.08 + 0.02 * i for i in range(int((floor - 0.08) / 0.02) + 1)), key=lambda v: abs(v - 0.62))
            y = next((c for c in cands if not any(
                overlap((CAPTION_X0, c, CAPTION_X0 + CAPTION_W, c + CAPTION_H), r) for r in band)), floor)
        out.append(round(min(y, floor), 3))
    return out



def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def line_side(a, b, world, k):
    """>0 when both cameras sit on the same side of the line between the two characters at the cut."""
    t = b["t0"]
    pa = world["subjects"][a["subjects"][0]](t)["pos"]
    pb = world["subjects"][b["subjects"][0]](t)["pos"]
    ca = solve(a, t - 1e-3, world, k)["pos"]
    cb = solve(b, t, world, k + 1)["pos"]
    d = (pb[0] - pa[0], pb[1] - pa[1])
    if math.hypot(*d) < 0.5:
        return None
    sa = d[0] * (ca[1] - pa[1]) - d[1] * (ca[0] - pa[0])
    sb = d[0] * (cb[1] - pa[1]) - d[1] * (cb[0] - pa[0])
    return sa * sb




def rim_light_pos(head, cam, back: float = 1.5, side_deg: float = 38.0, up: float = 0.75):
    """Where a character's rim (kicker) light goes: behind the head as seen from the camera, swung `side_deg`
    to one side and a little above, so it draws a bright edge on the shoulder and cap against a dark set."""
    dx, dy = head[0] - cam[0], head[1] - cam[1]
    L = math.hypot(dx, dy) or 1.0
    dx, dy = dx / L, dy / L
    a = math.radians(side_deg)
    rx, ry = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
    return (head[0] + rx * back, head[1] + ry * back, head[2] + up)
