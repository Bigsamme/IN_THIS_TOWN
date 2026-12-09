"""Character animation on R6 rigs: clip playback, word-locked face keys, motion audits. Runs inside Blender.

Clips are the baked actions stored in each character .blend (idle, walk, sprint, sit, emote-yes, ...).
Faces switch with CONSTANT keys on the head material's EyesMapping / MouthMapping nodes, so an
expression or mouth shape lands on exactly the frame of its spoken word.

Audits (logic adapted from the MIT-licensed dillydog580/animate-roblox-characters audit_action and
CocajolaOffical/town-story-engine lowest_point/shot checks; reimplemented, nothing imported):
  * contact drift  - a planted foot (bone tail) may not slide more than 0.02 studs inside a contact window
  * ground         - the lowest body point per frame stays within +-0.05 studs of the floor (no float/sink)
  * snap           - no bone rotates more than 35 degrees between two consecutive frames
  * loop seam      - first/last frame of a loop match (0.1 deg, 1e-4 location)
  * face keys      - every face key is CONSTANT; body keys are never CONSTANT

Hand-keyed polish (Moon Animator / C4D machinima feel; the curve and planning functions are pure Python, so
engine/acting.py and the tests use them without Blender):
  * snap_envelope  - every pose change: a 3-4 frame OPPOSITE wind-up, an ease-out snap into the pose, a 2-frame
                     overshoot that settles by ~6 frames (no linear / sine drifts into poses)
  * expression_layer - each face swap is sold by the body: smug lifts and tilts the chin, shocked snaps the head
                     back, angry leans in, scared slumps the shoulders, ...
  * follow_through - when the body stops or turns, the head and arms carry on and settle (damped spring)
  * plan_micro_beats - no frozen holds: every on-screen stretch longer than 1.2 s gets small physical beats
                     (head_tilt, double_take, weight_shift_hip, glance_to_threat, recoil_step) on phrase boundaries
  * foot locking   - walk / run cycles are phase-locked to the distance the root really travels each frame
                     (NLA strip time keyed per frame), so planted feet never slide and never run in place
"""
from __future__ import annotations

import math
from dataclasses import dataclass

try:                     # Blender side; the polish / planning functions below run without it
    import bpy
    from mathutils import Vector
except ImportError:      # pragma: no cover - plain Python (tests, director)
    bpy = None
    Vector = None

try:  # running next to scene_loader inside Blender
    from . import scene_loader as sl  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import scene_loader as sl  # type: ignore
    except ImportError:
        sl = None

MOUTH_SWAP_S = 0.12   # lip-sync cadence from the In-This-Town research (mouth shape every ~0.12 s)
REACT_DELAY_F = 7     # bystanders react 6-8 frames after an event, head first


@dataclass
class Clip:
    name: str
    start: int
    repeat: float = 1.0
    speed: float = 1.0
    blend_in: int = 3


def _action(name):
    a = bpy.data.actions.get(name)
    if a is None:
        a = next((x for x in bpy.data.actions if x.name.split(".")[0] == name), None)
    if a is None:
        raise KeyError(f"clip {name!r} not found")
    return a


def play(char: "sl.Character", clips: list[Clip], hold_last: bool = True):
    """Lay clips onto NLA strips (one track, back-to-back with short blends). Strips do not hold their last
    frame past their end (a held sprint frame on the upper track would freeze over every later idle below
    it): only the clip that ends the whole timeline holds (hold_last), and each strip blends out over the
    4-frame overlap so the clip on the other track takes over smoothly."""
    arm = char.armature
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = f"{char.name}_body"
    for c in clips:
        act = _action(c.name)
        st = track.strips.new(f"{c.name}@{c.start}", int(c.start), act)
        if hasattr(st, "action_slot") and getattr(act, "slots", None):
            st.action_slot = act.slots[0]
        st.repeat = c.repeat
        st.scale = 1.0 / max(c.speed, 1e-3)
        st.blend_in = c.blend_in
        last = c is clips[-1] and hold_last
        st.blend_out = 0 if last else min(4, max(0, (st.frame_end - st.frame_start) - c.blend_in - 1))
        st.extrapolation = strip_extrapolation(c is clips[0] and c.start == 0, last)
        st.use_auto_blend = False
    return track


def strip_extrapolation(first: bool, last: bool) -> str:
    """NLA extrapolation for a clip strip: only the timeline's final clip holds forward (the first, at frame 0,
    may hold both ways); every other strip plays only over its own frames."""
    if last:
        return "HOLD" if first else "HOLD_FORWARD"
    return "NOTHING"


def face_track(char: "sl.Character", events: list[dict]):
    """events: [{"frame": int, "expression": "shocked"} | {"frame": int, "mouth": "open_wide"}]"""
    for ev in sorted(events, key=lambda e: e["frame"]):
        if "expression" in ev:
            sl.set_expression(char, ev["expression"], frame=int(ev["frame"]))
        if "mouth" in ev:
            sl.set_mouth(char, ev["mouth"], frame=int(ev["frame"]))


def lipsync(char: "sl.Character", words: list[dict], fps: int, shapes=("open_small", "open_wide", "o_shape", "open_small")):
    """Cycle mouth shapes every MOUTH_SWAP_S while each word is spoken; close between words.

    words: [{"start": s, "end": s, "word": str}] from faster-whisper word timestamps.
    """
    step = max(1, round(MOUTH_SWAP_S * fps))
    k = 0
    last_close = None
    for w in words:
        f0, f1 = round(w["start"] * fps), max(round(w["end"] * fps), round(w["start"] * fps) + 1)
        f = f0
        while f < f1:
            sl.set_mouth(char, shapes[k % len(shapes)], frame=f)
            k += 1
            f += step
        last_close = f1
        sl.set_mouth(char, "closed", frame=f1)
    return last_close


# ---------------------------------------------------------------------------- audits

def _stud(char) -> float:
    return float((char.manifest.get("r6") or {}).get("stud", 1 / 3))


def _sample(char, f0, f1):
    sc = bpy.context.scene
    arm = char.armature
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        yield f, arm


def audit_motion(char: "sl.Character", f0: int, f1: int, contacts=None, snap_deg=35.0, ground_tol_studs=0.05,
                 drift_studs=0.02, check_ground=True):
    """contacts: [{"bone": "leg.L", "start": f, "end": f}] windows where that foot is planted."""
    stud = _stud(char)
    issues = []
    prev = {}
    mesh_objs = [o for o in char.objects if o.type == "MESH" and o.get("r6_part")]
    dg = bpy.context.evaluated_depsgraph_get()
    planted = {}
    for f, arm in _sample(char, f0, f1):
        # snap check: per-bone world rotation change between frames
        for pb in arm.pose.bones:
            q = (arm.matrix_world @ pb.matrix).to_quaternion()
            if pb.name in prev:
                ang = math.degrees(prev[pb.name].rotation_difference(q).angle)
                ang = min(ang, 360.0 - ang)  # q and -q are the same rotation
                if ang > snap_deg:
                    issues.append({"type": "snap", "frame": f, "bone": pb.name, "deg": round(ang, 1)})
            prev[pb.name] = q
        # ground check: lowest point of the body parts vs the floor (root Z of the instance)
        if check_ground and mesh_objs:
            floor = char.root.matrix_world.translation.z
            low = min((o.matrix_world @ Vector(c)).z for o in mesh_objs for c in o.bound_box)
            if abs(low - floor) > ground_tol_studs * stud and not _airborne(char, f):
                issues.append({"type": "float" if low > floor else "sink", "frame": f,
                               "studs": round((low - floor) / stud, 3)})
        # contact drift
        for c in contacts or []:
            if c["start"] <= f <= c["end"]:
                pb = arm.pose.bones[c["bone"]]
                p = arm.matrix_world @ pb.tail
                key = (c["bone"], c["start"])
                if key not in planted:
                    planted[key] = p.copy()
                d = (p - planted[key]).length / stud
                if d > drift_studs:
                    issues.append({"type": "contact_drift", "frame": f, "bone": c["bone"], "studs": round(d, 3)})
    return _dedupe(issues)


def _airborne(char, frame) -> bool:
    return bool(char.armature.get("airborne_frames")) and frame in char.armature["airborne_frames"]


def _dedupe(issues):
    """Collapse consecutive frames of the same issue into ranges."""
    out = []
    for i in issues:
        last = out[-1] if out else None
        if last and last["type"] == i["type"] and last.get("bone") == i.get("bone") and i["frame"] == last["to"] + 1:
            last["to"] = i["frame"]
            for k in ("deg", "studs"):
                if k in i:
                    last[k] = max(last[k], i[k], key=abs)
            continue
        out.append(dict(i, to=i["frame"]))
    return out


def audit_loop_seam(action_name, rot_deg=0.1, loc=1e-4):
    act = _action(action_name)
    f0, f1 = act.frame_range
    bad = []
    for fc in sl.iter_fcurves(act):
        a, b = fc.evaluate(f0), fc.evaluate(f1)
        tol = loc if fc.data_path.endswith("location") else math.radians(rot_deg) / 2
        if abs(a - b) > tol:
            bad.append({"path": fc.data_path, "index": fc.array_index, "diff": round(abs(a - b), 5)})
    return bad


def audit_face_keys(char: "sl.Character"):
    """Face keys must be CONSTANT (no cross-fade between atlas cells)."""
    mat = char.head_material
    bad = []
    ad = mat.node_tree.animation_data if mat else None
    if ad and ad.action:
        for fc in sl.iter_fcurves(ad.action):
            for k in fc.keyframe_points:
                if k.interpolation != "CONSTANT":
                    bad.append({"path": fc.data_path, "frame": k.co[0]})
    return bad


# ---------------------------------------------------------------------------- performances (engine/acting.py)
INTERP = {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}
EYE_SHIFT = 0.022          # atlas units of eye travel for an eye offset of 1.0 (about a fifth of the eye width)
CLIP_FOR = {"idle": "idle", "sprint": "sprint", "walk": "walk"}


def _bake(action, owner, path, index, values, interp="LINEAR", start=0):
    """Write one F-Curve from a dense list of per-frame values (fast: no keyframe_insert per key)."""
    ad = owner.animation_data or owner.animation_data_create()
    prev = ad.action
    if prev is not action:
        ad.action = action
        if hasattr(ad, "action_slot") and getattr(action, "slots", None) and len(action.slots):
            ad.action_slot = action.slots[0]
    fc = action.fcurve_ensure_for_datablock(owner, path, index=index) if hasattr(
        action, "fcurve_ensure_for_datablock") else action.fcurves.new(path, index=index)
    fc.keyframe_points.clear()
    pts = [(start + i, v) for i, v in enumerate(values)]
    _keys(fc, pts, interp)
    return fc


def _keys(fc, pts, interp):
    fc.keyframe_points.add(len(pts))
    flat = [c for p in pts for c in p]
    fc.keyframe_points.foreach_set("co", flat)
    fc.keyframe_points.foreach_set("interpolation", [INTERP[interp]] * len(pts))
    fc.update()


def _sparse(values, eps=1e-4):
    """(frame, value) pairs only where the value changes (for CONSTANT channels)."""
    out, last = [], None
    for i, v in enumerate(values):
        if last is None or abs(v - last) > eps:
            out.append((i, v))
            last = v
    return out


MIN_RUN = 6


def debounce_clips(clips: list[str], min_run: int = MIN_RUN) -> list[str]:
    out = list(clips)
    i = 0
    while i < len(out):
        j = i
        while j < len(out) and out[j] == out[i]:
            j += 1
        if j - i < min_run and i > 0:
            for k in range(i, j):
                out[k] = out[i - 1]
            i = 0 if i < min_run else i - min_run       # re-scan: merging may join two runs
            continue
        i = j
    return out


def clip_segments(clips: list[str], fps: int) -> list[Clip]:
    """Per-frame clip names -> back-to-back NLA clips, each repeated to fill its run. Runs shorter than
    MIN_RUN frames (a body easing to a stop) join the run before them, so strips never pile up."""
    clips = debounce_clips(clips)
    segs, start = [], 0
    for i in range(1, len(clips) + 1):
        if i == len(clips) or clips[i] != clips[start]:
            name = CLIP_FOR.get(clips[start], "idle")
            length = max(1.0, _action(name).frame_range[1] - _action(name).frame_range[0])
            segs.append(Clip(name, start, repeat=max(0.1, (i - start + 4) / length), blend_in=4 if start else 0))
            start = i
    return segs


def apply_performance(char: "sl.Character", perf: dict, fps: int, scale: float = 1.0, accessories_swing=None):
    """Bake an acting.perform() result onto a loaded R6 character:
       * root empty: location + yaw per frame (scaled R6);
       * NLA: clip track (idle / sprint segments) + a COMBINE track of per-bone quaternion offsets on top
         (postures, gestures with anticipation and overshoot, gaze, nods, breathing, weight shifts);
       * face: expression cell + eye darts on the EyesMapping node, CONSTANT keys on change only;
       * accessories (hats, hair): spring follow-through swung about the head-top attachment."""
    import math as _m
    from engine import acting as A  # pure module, importable inside Blender

    n = len(perf["root"])
    if not perf.get("polished"):            # expression attitudes + stop/turn follow-through (pure, above)
        polish(perf, fps)
    root = char.root
    root.scale = (scale, scale, scale)
    root.rotation_mode = "XYZ"
    ract = bpy.data.actions.new(f"{char.name}_root")
    for i in range(3):
        _bake(ract, root, "location", i, [r[i] for r in perf["root"]])
    _bake(ract, root, "rotation_euler", 2, [_m.radians(r[3]) for r in perf["root"]])
    arm = char.armature
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    segs = clip_segments(perf["clip"], fps)
    last_even = (len(segs) - 1) % 2 == 0      # which track carries the timeline's final clip (it alone holds)
    play(char, segs[0::2], hold_last=last_even)  # alternate two tracks so the 4-frame blends can overlap
    if len(segs) > 1:
        play(char, segs[1::2], hold_last=not last_even)
    lock_feet(char, perf["root"], scale)
    freeze_idle(char)
    pact = bpy.data.actions.new(f"{char.name}_acting")
    for bone, vals in perf["bones"].items():
        if bone not in arm.pose.bones:
            continue
        q = [A.euler_to_quat(v) for v in vals]
        for k in range(4):
            _bake(pact, arm, f'pose.bones["{bone}"].rotation_quaternion', k, [x[k] for x in q])
    ad = arm.animation_data
    ad.action = None
    tr = ad.nla_tracks.new()
    tr.name = f"{char.name}_acting"
    st = tr.strips.new("acting", 0, pact)
    if hasattr(st, "action_slot") and getattr(pact, "slots", None):
        st.action_slot = pact.slots[0]
    st.blend_type = "COMBINE"
    st.extrapolation = "HOLD"
    # face: expression cells + eye offsets
    if char.head_material is not None:
        spec = char.manifest["face"]["eyes"]
        cols, rows = spec["grid"]
        exprs = sl.faces_meta()["expressions"]
        default = char.manifest["face"].get("default_expression", "neutral")
        xs, ys = [], []
        blinks = perf.get("blink") or [False] * n
        for i in range(n):
            idx = exprs.get(perf["expression"][i] or default, 0)
            if blinks[i] and "blink" in exprs and (perf["expression"][i] or default) not in A.NO_BLINK:
                idx = exprs["blink"]
            ex, ey = perf["eyes"][i]
            xs.append(round(idx % cols / cols + ex * EYE_SHIFT, 4))
            ys.append(round((rows - 1 - idx // cols) / rows + ey * EYE_SHIFT, 4))
        nt = char.head_material.node_tree
        path = f'nodes["{spec["node"]}"].inputs["Location"].default_value'
        fact = (nt.animation_data and nt.animation_data.action) or bpy.data.actions.new(f"{char.name}_face")
        for k, vals in ((0, xs), (1, ys)):
            fc = _bake(fact, nt, path, k, [], "CONSTANT")
            _keys(fc, _sparse(vals), "CONSTANT")
        bake_mouth(char, perf, default, fact)
    # accessories: swing about the head top (bone-tail space origin = HatAttachment)
    if accessories_swing:
        from mathutils import Euler, Matrix
        for acc in char.manifest.get("accessories", []):
            ob = char._map.get(acc["object"])
            if ob is None:
                continue
            rest = ob.matrix_basis.copy()
            aact = bpy.data.actions.new(f"{ob.name}_swing")
            locs, rots = [[], [], []], [[], [], []]
            for i in range(n):
                sx, sy, sz = accessories_swing[i]
                m = Euler((_m.radians(sx), _m.radians(sy), _m.radians(sz))).to_matrix().to_4x4() @ rest
                lo, ro, _s = m.decompose()
                e = ro.to_euler("XYZ")
                for k in range(3):
                    locs[k].append(lo[k])
                    rots[k].append(e[k])
            ob.rotation_mode = "XYZ"
            for k in range(3):
                _bake(aact, ob, "location", k, locs[k])
                _bake(aact, ob, "rotation_euler", k, rots[k])
    if perf.get("words"):
        lipsync(char, perf["words"], fps)
    return n


def lock_feet(char: "sl.Character", root: list, scale: float = 1.0) -> int:
    """Phase-lock every walk / sprint strip to the root's real travel: strip time is keyed per frame from the
    distance covered (cycle_phase), so the cycle speeds up, slows down and stops exactly with the body."""
    ad = char.armature.animation_data
    keyed = 0
    for tr in (ad.nla_tracks if ad else []):
        for st in tr.strips:
            clip = st.action.name.split(".")[0] if st.action else ""
            if clip not in CYCLE_FOOT_SWEEP:
                continue
            a0, a1 = st.action.frame_range
            f0, f1 = int(st.frame_start), int(math.ceil(st.frame_end))
            if f1 - f0 < 2:
                continue
            phases = cycle_phase(root, f0, f1, a1 - a0, stride_per_cycle(clip, scale))
            st.use_animated_time = True
            fc = st.fcurves.find("strip_time")
            fc.keyframe_points.clear()
            _keys(fc, [(f0 + i, a0 + ph) for i, ph in enumerate(phases)], "LINEAR")
            keyed += 1
    return keyed


FREEZE_IDLE = True       # the baked idle clip swings the arms and rocks the head: hold one still frame


def freeze_idle(char: "sl.Character") -> int:
    """Hold every idle strip on the clip's most neutral frame (closest to the rest pose), so standing bodies
    are still: only the acting layer (gestures, glances, expressions) moves them."""
    if not FREEZE_IDLE:
        return 0
    ad = char.armature.animation_data
    n = 0
    for tr in (ad.nla_tracks if ad else []):
        for st in tr.strips:
            if not st.action or st.action.name.split(".")[0] != "idle":
                continue
            a0, a1 = st.action.frame_range
            best, best_d = a0, None
            for f in range(int(a0), int(a1) + 1):
                d = 0.0
                for fc in sl.iter_fcurves(st.action):
                    if fc.data_path.endswith("rotation_quaternion"):
                        d += abs(fc.evaluate(f) - (1.0 if fc.array_index == 0 else 0.0))
                if best_d is None or d < best_d:
                    best, best_d = f, d
            st.use_animated_time = True
            fc = st.fcurves.find("strip_time")
            fc.keyframe_points.clear()
            _keys(fc, [(int(st.frame_start), float(best)), (int(math.ceil(st.frame_end)), float(best))], "CONSTANT")
            n += 1
    return n


def mouth_for(expression: str | None, default: str = "neutral") -> str:
    """Resting mouth of an expression: scared -> fear grimace, shocked -> gasp, sad/angry -> frown."""
    em = sl.faces_meta().get("expression_mouth", {})
    return em.get(expression or default, em.get(default, "closed"))


def bake_mouth(char: "sl.Character", perf: dict, default: str, fact):
    """Mouth cell per frame from the expression track, CONSTANT keys (never the default smile on a scared face)."""
    grid = sl.bind_mouth_atlas(char)
    if grid is None:
        return
    cols, rows = grid
    mouths = sl.faces_meta()["mouths"]
    xs, ys = [], []
    for e in perf["expression"]:
        idx = mouths.get(mouth_for(e, default), 0)
        xs.append(round(idx % cols / cols, 4))
        ys.append(round((rows - 1 - idx // cols) / rows, 4))
    nt = char.head_material.node_tree
    path = 'nodes["MouthMapping"].inputs["Location"].default_value'
    for k, vals in ((0, xs), (1, ys)):
        fc = _bake(fact, nt, path, k, [], "CONSTANT")
        _keys(fc, _sparse(vals), "CONSTANT")


# ============================================================================ hand-keyed polish (pure Python)
FPS_REF = 30                     # frame counts below are authored at the pipeline's 30 fps
WINDUP_F = {"run_to": 4.0, "jump": 4.0, "throw": 4.0, "throw_bolt": 4.0, "fall_back": 4.0, "point": 3.5,
            "turn_to": 3.5, "react_shock": 3.0, "slam_ground": 4.0, "lift_overhead": 4.0}
WINDUP_F_DEFAULT = 3.0           # every other pose change still gets a short counter-move
OVERSHOOT_PEAK_F = 2.0           # the pose overshoots for ~2 frames ...
OVERSHOOT = 0.10                 # ... by ~10% of the move, then settles (gone by ~8 frames)


def ease_out_cubic(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return 1.0 - (1.0 - u) ** 3


def ease_in_out(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def settle(t_after: float, amp: float = OVERSHOOT, peak_f: float = OVERSHOOT_PEAK_F, fps: int = FPS_REF) -> float:
    """The overshoot after a pose lands: 0 -> +amp at peak_f frames -> decays (critically damped hump)."""
    if t_after <= 0:
        return 0.0
    x = t_after * fps / peak_f
    return amp * x * math.exp(1.0 - x)


def snap_envelope(t: float, start: float, dur: float, windup: float = 0.22, windup_f: float = WINDUP_F_DEFAULT,
                  overshoot: float = OVERSHOOT, fps: int = FPS_REF) -> float:
    """Moon-Animator-style weight 0 -> 1 of a pose that starts at `start` (s):
         wind-up   windup_f frames easing to -windup (the opposite direction: anticipation),
         snap      ease-out cubic over `dur` (fastest at the start: the pose pops, then slows into place),
         settle    a ~2-frame overshoot past the pose that damps out (weight)."""
    ws = max(1e-3, windup_f / fps)
    if t <= start - ws:
        return 0.0
    if t < start:
        return -windup * ease_in_out((t - (start - ws)) / ws) if windup else 0.0
    if t < start + dur:
        return -windup + (1.0 + windup) * ease_out_cubic((t - start) / max(1e-3, dur))
    return 1.0 + settle(t - start - dur, overshoot, fps=fps)


def release_envelope(t_after: float, dur: float = 0.2, overshoot: float = 0.06, fps: int = FPS_REF) -> float:
    """Weight 1 -> 0 when a held pose lets go: eased out, then a small settle past rest (follow-through)."""
    if t_after <= 0:
        return 1.0
    if t_after < dur:
        return 1.0 - ease_in_out(t_after / dur)
    return -settle(t_after - dur, overshoot, fps=fps)


def snap_dur(dur: float, mag_deg: float, windup: float = 0.22, max_step_deg: float = 30.0, fps: int = FPS_REF) -> float:
    """The shortest snap (>= dur) whose first frame moves no bone more than max_step_deg: big poses still pop,
    but never tear between two frames (the motion audit's 35 deg snap limit)."""
    n = max(2.0, dur * fps)
    while n < 30 and (1 - (1 - 1 / n) ** 3) * (1 + windup) * mag_deg > max_step_deg:
        n += 0.5
    return n / fps


def windup_frames(verb: str) -> float:
    return WINDUP_F.get(verb, WINDUP_F_DEFAULT)


# ---------------------------------------------------------------------------- face <-> body synergy
# Each expression has a body attitude (local Euler deg, R6 axes: head/spine +x = forward, +z = tilt to the
# character's right, +y = turn left; arms +x back, +z toward world -X). Applied whenever the decal swaps.
EXPRESSION_POSE = {
    "smug":     {"head": (-7, 0, 8), "spine": (-4, 0, 2)},                         # chin up, cocky tilt
    "shocked":  {"head": (-15, 0, 0), "spine": (-7, 0, 0), "arm.L": (-6, 0, -8), "arm.R": (-6, 0, 8)},
    "angry":    {"spine": (9, 0, 0), "head": (5, 0, 0), "arm.L": (-8, 0, 4), "arm.R": (-8, 0, -4)},
    "scared":   {"spine": (8, 0, 0), "head": (9, 0, 0), "arm.L": (-10, 0, 6), "arm.R": (-10, 0, -6)},
    "happy":    {"head": (-6, 0, -4), "spine": (-3, 0, 0)},
    "sad":      {"head": (13, 0, 0), "spine": (7, 0, 0)},
    "confused": {"head": (0, 0, 11), "spine": (0, 0, -2)},
    "bored":    {"head": (5, 0, -6), "spine": (5, 0, 0)},
    "suspicious": {"head": (4, 6, 6), "spine": (3, 0, 0)},
}
EXPRESSION_SNAP_S = {"shocked": 0.07, "scared": 0.1}   # a shock snaps in 2 frames; the rest in ~5
EXPRESSION_WINDUP = {"shocked": 0.18, "angry": 0.15}   # a tiny opposite move first (lean in, then snap back)


def expression_layer(expressions: list, fps: int) -> dict:
    """Per-frame bone offsets {bone: [(x, y, z)]} that pair every face swap with its posture, snapped in with
    snap_envelope from the previous expression's attitude to the new one."""
    n = len(expressions)
    bones = sorted({b for pose in EXPRESSION_POSE.values() for b in pose})
    out = {b: [(0.0, 0.0, 0.0)] * n for b in bones}
    prev_pose, cur_pose, t_sw, cur_name = {}, {}, -1e9, None
    for i in range(n):
        name = expressions[i]
        if name != cur_name:
            prev_pose = _blend_pose(prev_pose, cur_pose, _expr_w(cur_name, (i / fps) - t_sw, fps))
            cur_pose, cur_name, t_sw = EXPRESSION_POSE.get(name or "", {}), name, i / fps
        w = _expr_w(cur_name, i / fps - t_sw, fps)
        pose = _blend_pose(prev_pose, cur_pose, w)
        for b in bones:
            if b in pose:
                out[b][i] = pose[b]
    return out


def _expr_w(name, t_since, fps):
    return snap_envelope(t_since, 0.0, EXPRESSION_SNAP_S.get(name or "", 0.16),
                         windup=0.0, overshoot=0.12, fps=fps)


def _blend_pose(a: dict, b: dict, w: float) -> dict:
    out = {}
    for bone in set(a) | set(b):
        pa, pb = a.get(bone, (0.0, 0.0, 0.0)), b.get(bone, (0.0, 0.0, 0.0))
        out[bone] = tuple(pa[k] + (pb[k] - pa[k]) * w for k in range(3))
    return out


# ---------------------------------------------------------------------------- follow-through on stops / turns
FOLLOW_ARMS = False      # the user's call: arms do not swing on after a stop (head follow-through only)


def follow_through(root: list, fps: int, head_gain: float = 26.0, arm_gain: float = 34.0,
                   turn_gain: float = 0.35) -> dict:
    """Head and arms keep going when the body stops (and lag when it starts), then settle; the head also lags a
    sudden turn and overshoots its stop. root: [(x, y, z, yaw)] per frame. Returns {bone: [(x, y, z)]}."""
    from engine import acting as A
    fwd, d = [], 0.0
    for i, r in enumerate(root):
        if i:
            dx, dy = r[0] - root[i - 1][0], r[1] - root[i - 1][1]
            a = math.radians(r[3])
            d += dx * math.sin(a) - dy * math.cos(a)          # travel along the facing (sin yaw, -cos yaw)
        fwd.append(d)
    lag = A.spring_follow(fwd, fps, freq=2.6, zeta=0.38, gain=1.0)        # m; positive after a stop
    yaw_lag = A.spring_follow([math.radians(r[3]) for r in root], fps, freq=2.8, zeta=0.4, gain=1.0)
    head, arm_l, arm_r = [], [], []
    arm_gain = arm_gain if FOLLOW_ARMS else 0.0
    for i in range(len(root)):
        k = max(-1.0, min(1.0, lag[i]))
        y = math.degrees(yaw_lag[i]) * turn_gain
        head.append((head_gain * k, max(-12.0, min(12.0, y)), 0.0))
        arm_l.append((-arm_gain * k, 0.0, 0.0))                # arms swing on forward (-x) past the stop
        arm_r.append((-arm_gain * k, 0.0, 0.0))
    return {"head": head, "arm.L": arm_l, "arm.R": arm_r}


def polish(perf: dict, fps: int) -> dict:
    """Add the expression attitudes and the stop / turn follow-through to an acting.perform() result (in place)."""
    layers = [expression_layer(perf["expression"], fps), follow_through(perf["root"], fps)]
    for layer in layers:
        for bone, vals in layer.items():
            if bone not in perf["bones"]:
                continue
            cur = perf["bones"][bone]
            perf["bones"][bone] = [(c[0] + v[0], c[1] + v[1], c[2] + v[2]) for c, v in zip(cur, vals)]
    perf["polished"] = True
    return perf


# ---------------------------------------------------------------------------- sub-beat micro-acting
MICRO_MAX_HOLD_S = 1.2           # nobody holds still on screen longer than this
MICRO_VERBS = ("head_tilt", "double_take", "weight_shift_hip", "glance_to_threat", "recoil_step")
_MICRO_SPEAKING = ("head_tilt",)                       # no hip-sway beats (the user's call)
_MICRO_LISTENING = ("head_tilt", "glance_to_threat")
_MICRO_AFRAID = ("recoil_step", "glance_to_threat", "double_take")
AFRAID = {"shocked", "scared"}


def phrase_marks(words: list, gap_s: float = 0.12) -> list[float]:
    """Phrase boundaries in the voice track: the end of every word that closes a clause (punctuation) or is
    followed by a pause, plus every line start."""
    marks = []
    for k, w in enumerate(words):
        txt = w.get("text", "")
        nxt = words[k + 1] if k + 1 < len(words) else None
        if txt.endswith((".", ",", "?", "!", ";", ":", "…", '"', "”")) or (
                nxt is not None and nxt["start"] - w["end"] > gap_s):
            marks.append(round(w["end"], 3))
        if k == 0 or (nxt is not None and nxt.get("line") != w.get("line")):
            marks.append(round((nxt or w)["start"], 3))
    return sorted(set(marks))


def busy_windows(perf_actions: list, gap: float = 0.25) -> list[tuple[float, float]]:
    """Time spans where a character already does something big (its own beats keep the stage)."""
    from engine import acting as A
    out = []
    for a in perf_actions:
        spec = A.ACTIONS.get(a.verb)
        if a.verb in MICRO_VERBS or spec is None and a.verb not in ("warp_to", "carried"):
            continue
        if a.verb == "carried" and a.path:
            out.append((a.start - gap, float(a.path[-1][0]) + gap))
            continue
        if a.verb == "warp_to":
            continue
        if spec.get("state") == "knocked_down":        # on the ground from here on: no upright fidgets
            out.append((a.start - gap, 1e9))
            continue
        hold = a.hold if a.hold is not None else (spec.get("hold") or 1.0)
        end = a.release if a.release is not None else a.start + spec["dur"] + hold
        out.append((a.start - gap, end + gap))
    return out


def plan_micro_beats(perf, words: list, spans: list[tuple[float, float]], expr_at=None, threat=None,
                     speaking=None, max_hold: float = MICRO_MAX_HOLD_S) -> list[tuple]:
    """Small physical beats for one character (an acting.Performance) inside its on-screen spans, so a shot
    longer than max_hold never shows a frozen body. Beats land on phrase boundaries of the voice track when one
    falls in the window, else mid-window; the verb follows the moment (speaking / listening / afraid).
    Returns [(t, verb)] and appends the actions (glances also key a gaze there and back)."""
    from engine import acting as A
    marks = phrase_marks(words)
    busy = busy_windows(perf.actions)
    spoken = [(w["start"], w["end"]) for w in (speaking if speaking is not None else perf.words)]
    added, k = [], perf.seed % 3

    def free(t):
        return not any(a <= t <= b for a, b in busy) and not any(abs(t - x) < 0.7 for x, _v in added)

    for t0, t1 in spans:
        t = t0
        while t1 - t > max_hold:
            lo, hi = t + 0.45, t + max_hold
            cands = [m for m in marks if lo <= m <= hi and free(m)]
            at = min(cands, key=lambda m: abs(m - (t + 0.85))) if cands else next(
                (x for x in (t + 0.9, t + 0.7, t + 1.1) if free(x)), None)
            if at is None:                      # every slot is busy with its own acting: skip past it
                t += max_hold
                continue
            mood = expr_at(at) if expr_at else None
            if mood in AFRAID:
                pool = _MICRO_AFRAID
            elif any(a - 0.2 <= at <= b + 0.4 for a, b in spoken):
                pool = _MICRO_SPEAKING
            else:
                pool = _MICRO_LISTENING
            verb = pool[k % len(pool)]
            k += 1
            if verb == "glance_to_threat" and threat is None:
                verb = "head_tilt"
            if verb == "double_take" and mood not in AFRAID:
                verb = "head_tilt"
            if verb == "glance_to_threat":
                prev = None
                for gt, g in sorted(perf.gaze, key=lambda x: x[0]):
                    if gt <= at:
                        prev = g
                tp = threat(at) if callable(threat) else threat
                perf.gaze += [(round(at, 3), tuple(tp)), (round(at + 0.55, 3), prev)]
            perf.actions.append(A.Action(verb, round(at, 3)))
            added.append((round(at, 3), verb))
            t = at
    return added


# ---------------------------------------------------------------------------- foot locking (pure part)
CYCLE_FOOT_SWEEP = {"walk": 0.998, "sprint": 1.152}   # foot travel front -> back per stance (m, rig scale 1),
                                                       # measured on the R6 clips (leg.L tail over one cycle)


def stride_per_cycle(clip: str, scale: float = 1.0) -> float:
    """Ground covered by one full cycle (two stances) of a locomotion clip at a character scale."""
    return 2.0 * CYCLE_FOOT_SWEEP.get(clip, 1.0) * scale


def cycle_phase(root: list, f0: int, f1: int, cycle_frames: float, stride_m: float, phase0: float = 0.0) -> list[float]:
    """Action frame (0..cycle_frames) for every timeline frame f0..f1-1: the cycle advances exactly as far as
    the root moved that frame, so a planted foot stays planted (no slide, no treadmill on a slowing body)."""
    out, ph = [], phase0
    for f in range(f0, f1):
        if f > f0 and f < len(root):
            ph += math.dist(root[f][:2], root[f - 1][:2]) / max(1e-6, stride_m) * cycle_frames
        out.append(ph % cycle_frames)
    return out
