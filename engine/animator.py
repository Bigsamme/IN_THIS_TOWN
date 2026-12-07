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
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import bpy
from mathutils import Vector

try:  # running next to scene_loader inside Blender
    from . import scene_loader as sl  # type: ignore
except ImportError:  # pragma: no cover
    import scene_loader as sl  # type: ignore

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


def play(char: "sl.Character", clips: list[Clip]):
    """Lay clips onto NLA strips (one track, back-to-back with short blends)."""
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
        st.extrapolation = "HOLD_FORWARD"
        st.use_auto_blend = False
    return track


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
