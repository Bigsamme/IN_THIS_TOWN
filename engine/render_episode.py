"""Render an episode plan (plan.json from engine/director.py) to numbered PNG frames. Runs inside Blender:

    blender -b --factory-startup -P engine/render_episode.py -- episodes/<slug> [--out DIR]
            [--times 1.0,4.5] [--from S --to S] [--every N] [--pick beat=i ...] [--res 1080] [--samples 16]

Builds the set (cinematic kit: environment, lighting preset with the night light floor, compositor), loads the
R6 cast at the sets' scale, bakes every performance (clips + COMBINE acting layer + face + accessory springs),
places held props and their drops, rule events (poof + rule props popping out), impact dust or splashes,
monster teasers (shadow / frame edge / eye catchlight) and the reveal, then renders frame by frame with the
motivated camera from engine/camera_rig.py. Writes render_log.json (per frame: shot, camera, visible subjects).
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "cinematic"))

import render_shot as RS  # noqa: E402  (cinematic/render_shot.py: scene + compositor setup)
from scenekit import centerpiece, envload, lighting  # noqa: E402

from engine import acting as A  # noqa: E402
from engine import animator as AN  # noqa: E402
from engine import camera_rig as C  # noqa: E402
from engine import creature_verbs as CV  # noqa: E402
from engine import scene_loader as sl  # noqa: E402
from engine.director import apply_picks, perf_from_json, world_from_plan  # noqa: E402

FSTOP = {"establish": 8.0, "wide": 6.0, "medium": 4.0, "two_shot": 4.0, "medium_close": 2.8, "close": 2.2,
         "extreme_close": 1.8, "low_hero": 4.0, "ots": 2.8, "insert": 2.0}
CARRY_FWD_M = 0.21     # a carried prop sits this far in front of the R15 hand block (half hand + half box)
PROP_SIZE = {"mouse": 0.30, "soda_can": 0.15, "coffee_cup": 0.14, "donut": 0.14, "books": 0.28, "cereal_box": 0.30}
G = 9.81


# ----------------------------------------------------------------------------- small helpers
def mat(name, rgb, emit=0.0, rough=0.6):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*rgb, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    return m


def cube(name, size, material, col):
    me = bpy.data.meshes.new(name)
    h = size / 2
    vs = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(vs, [], fs)
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def key_seq(ob, fps, seq):
    """seq: [(t, loc|None, scale|None, rot|None)] keyed LINEAR-ish (Bezier default)."""
    for t, loc, scl, rot in seq:
        f = t * fps
        if loc is not None:
            ob.location = loc
            ob.keyframe_insert("location", frame=f)
        if scl is not None:
            ob.scale = (scl, scl, scl) if isinstance(scl, (int, float)) else scl
            ob.keyframe_insert("scale", frame=f)
        if rot is not None:
            ob.rotation_euler = rot
            ob.keyframe_insert("rotation_euler", frame=f)


def key_visible(obs, fps, spans):
    """Visible only inside [(t0, t1)] (hide_render keyed CONSTANT)."""
    for ob in obs:
        ob.hide_render = True
        ob.keyframe_insert("hide_render", frame=0)
        for t0, t1 in spans:
            ob.hide_render = False
            ob.keyframe_insert("hide_render", frame=max(0, round(t0 * fps)))
            ob.hide_render = True
            ob.keyframe_insert("hide_render", frame=round(t1 * fps))
        sl._constant(ob)


def world_bbox(objs):
    bpy.context.view_layer.update()
    pts = [ob.matrix_world @ Vector(c) for ob in objs if ob.type == "MESH" for c in ob.bound_box]
    if not pts:
        return Vector((0, 0, 0)), Vector((0.3, 0.3, 0.3))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def prop_instance(manifest, name, size):
    a = sl.load_prop(os.path.join(ROOT, manifest), instance_name=name)
    lo, hi = world_bbox(a.objects)
    dim = max(hi - lo) or 1.0
    a.root.scale = (size / dim,) * 3
    a.unit = size / dim
    return a


# ----------------------------------------------------------------------------- builders
class Episode:
    def __init__(self, ep_dir, plan, res, samples):
        self.ep, self.plan = ep_dir, plan
        self.fps, self.n = plan["fps"], plan["frames"]
        self.sc, self.cam = RS.setup_scene(res, samples)
        self.sc.render.fps = self.fps
        self.sc.frame_start, self.sc.frame_end = 0, self.n - 1
        self.env_entry = envload.manifest()["environments"][plan["set"]]
        self.look = plan["lighting"]
        lighting.setup_render(self.sc, self.look)
        lighting.apply_world(self.look)
        self.rig = bpy.data.collections.new("RIG")
        self.sc.collection.children.link(self.rig)
        self.fx = bpy.data.collections.new("FX")
        self.sc.collection.children.link(self.fx)
        self.env = envload.load_environment(plan["set"], look=self.look)
        for nm in lighting.preset(self.look).get("hide", ()):          # night-only set dressing in a day look
            for ob in bpy.data.objects:
                if ob.name == nm or ob.name.startswith(nm + ".") or (nm.endswith("_") and ob.name.startswith(nm)):
                    ob.hide_render = True
                    if ob.type == "LIGHT":
                        ob.data.energy = 0.0
        b = self.env_entry["bounds"]
        center = [(b["min"][i] + b["max"][i]) / 2 for i in range(3)]
        lighting.add_lights(self.look, self.rig, center)
        lighting.add_fog_volume(self.rig, self.look, [b["min"][0] - 20, b["min"][1] - 20, b["min"][2] - 2],
                                [b["max"][0] + 20, b["max"][1] + 20, b["max"][2] + 15])
        self.probe = None
        if self.env_entry["water"]["objects"]:
            self.probe = lighting.add_reflection_probe(self.rig, self.env["water_z"], 80.0, center)
        RS.setup_compositor(self.sc, self.look)
        self.world = world_from_plan(plan)
        self.perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
        self.chars, self.performed, self.rims = {}, {}, {}
        self.practical_base = {ob.name: ob.data.energy for ob in self.env["practicals"]}
        # lights that a "gone out" event kills: the set's own practicals (not signs with their own colour) and
        # the emissive tubes / bulbs; freezers, neon and night windows stay on
        self.light_events = plan.get("light_events") or []
        self.dim_emit = []
        if self.light_events:
            keep = ("fridge", "freezer", "sign", "neon", "night", "moon", "lane", "glass", "window")
            for m in self.env["emissive"]:
                if m and m.use_nodes and not any(k in m.name.lower() for k in keep):
                    for nd in m.node_tree.nodes:
                        if nd.type == "BSDF_PRINCIPLED" and nd.inputs["Emission Strength"].default_value > 0:
                            self.dim_emit.append((nd, nd.inputs["Emission Strength"].default_value))
        self.fill = bpy.data.objects.get("cine_fill")
        self.fill_base = self.fill.data.energy if self.fill else 0.0
        self.wet = bool(self.env_entry.get("wet_surfaces")) and lighting.preset(self.look)["wet"]["wetness"] > 0.2

    # -- cast ---------------------------------------------------------------------------------------------
    def cast(self):
        for c in self.plan["characters"]:
            p = self.perfs[c["id"]]
            ch = sl.load_character(os.path.join(ROOT, c["manifest"]), p.pos, p.yaw, instance_name=c["id"])
            out = A.perform(p, self.fps, self.n)
            out["words"] = p.words
            swing = A.accessory_swing(out, self.fps)
            AN.apply_performance(ch, out, self.fps, scale=self.plan["char_scale"], accessories_swing=swing)
            self.chars[c["id"]], self.performed[c["id"]] = ch, out
            self.rims[c["id"]] = self.rim_light(c["id"], ch)
            if p.visible:                         # on screen only inside its spans (a disguise, extras who left)
                key_visible([o for o in ch.objects if o.type == "MESH"], self.fps, [tuple(v) for v in p.visible])

    RIM_W = 60.0           # area-light watts at ~1.6 m: a clean edge, not a second key
    RIM_RGB = (0.80, 0.88, 1.0)

    def rim_light(self, cid, ch):
        """A soft kicker that lights only this character (light linking): it separates the body from the set
        from behind, whichever way the camera looks. Repositioned every frame in update_rims()."""
        coll = bpy.data.collections.new(f"rim_{cid}")
        for o in ch.objects:
            if o.type == "MESH":
                coll.objects.link(o)
        ld = bpy.data.lights.new(f"rim_{cid}", "AREA")
        ld.energy, ld.size, ld.color = self.RIM_W, 0.7, self.RIM_RGB
        ob = bpy.data.objects.new(f"rim_{cid}", ld)
        self.rig.objects.link(ob)
        ll = getattr(ob, "light_linking", None)
        if ll is not None:
            ll.receiver_collection = coll
        else:
            ld.energy *= 0.4                 # no light linking: a dimmer rim so the set does not glow
        return ob

    def update_rims(self, cam_pos):
        from mathutils import Vector as _V
        for cid, ob in self.rims.items():
            ch = self.chars[cid]
            head = sl.attachment_world(ch, "FaceCenterAttachment").translation
            p = C.rim_light_pos(tuple(head), tuple(cam_pos))
            ob.location = p
            ob.rotation_euler = (_V(tuple(head)) - _V(p)).to_track_quat("-Z", "Y").to_euler()

    def hand(self, cid, t):
        self.sc.frame_set(round(t * self.fps))
        return sl.attachment_world(self.chars[cid], "RightGripAttachment").translation.copy()

    def ground(self, cid, t):
        r = A.root_at(self.perfs[cid], t)
        return Vector((r[0], r[1], r[2]))

    # -- props ----------------------------------------------------------------------------------------------
    def props(self):
        for pr in self.plan["props"]:
            kind = os.path.splitext(os.path.basename(pr["manifest"]))[0]
            size = PROP_SIZE.get(kind, 0.28)
            evs = sorted(pr["events"], key=lambda e: e["t"])
            att = next((e for e in evs if e["do"] == "attach"), None)
            drop = next((e for e in evs if e["do"] == "drop"), None)
            place = next((e for e in evs if e["do"] == "place"), None)
            if place:                                             # set down on a surface (the checkout belt)
                self.place(pr, size, place, [e for e in evs if e["do"] == "slide" and e["t"] >= place["t"]])
                if drop is None or place["t"] < drop["t"]:
                    drop = None
            if not att:
                continue
            who = att["who"]
            held = prop_instance(pr["manifest"], pr["id"] + "_held", size)
            atts = self.chars[who].manifest["attachments"]
            hand = att.get("hand") if att.get("hand") in atts else "RightGripAttachment"    # spatial_solver.in_hand
            grip = self.chars[who]._map[atts[hand]["object"]]
            held.root.parent = grip
            held.root.matrix_parent_inverse.identity()
            gs = grip.matrix_world.to_scale()[0] or 1.0
            held.root.scale = (held.unit / gs,) * 3
            carry = any(a.verb == "hold_item" for a in self.perfs[who].actions)
            if carry:                         # R15 carry: upright in the hand with the elbow bent, gripped mid-height
                hp = A.ACTIONS["hold_item"]["pose"]
                tilt = -(hp["arm.R"][0] + hp["forearm.R"][0])
                h, fwd = size / gs, CARRY_FWD_M / gs
                th = math.radians(tilt)
                held.root.rotation_euler = (th, 0, 0)
                # world offset (0, -fwd, -0.4 h): in front of the hand block, gripped a little below its middle;
                # the grip frame is turned by -tilt about X, so the offset is turned back by +tilt
                wy, wz = -fwd, -0.4 * h
                held.root.location = (0, wy * math.cos(th) - wz * math.sin(th), wy * math.sin(th) + wz * math.cos(th))
            else:
                held.root.location = (0, 0, 0)
                held.root.rotation_euler = (math.radians(-90), 0, 0)    # can upright in the fist (grip along the arm)
            t_end = drop["t"] if drop else (place["t"] if place else self.plan["duration"] + 1)
            key_visible([o for o in held.objects if o.type == "MESH"], self.fps, [(att["t"], t_end)])
            for a in self.perfs[who].actions:                         # fumble: the prop bobbles in the hand
                if a.verb == "fumble" and a.start < t_end:
                    seq = [(a.start, (0, 0, 0), None, None)]
                    for k, (dz, dt) in enumerate(((0.10, 0.12), (0.0, 0.22), (0.06, 0.34), (0.0, 0.44))):
                        seq.append((a.start + dt, (0.02 * (-1) ** k, dz / gs, 0), None, None))
                    key_seq(held.root, self.fps, seq)
            if drop:
                self.drop(pr, kind, size, who, drop["t"])

    def place(self, pr, size, ev, slides):
        """The prop standing on a surface from ev["t"] (origin bottom centre), sliding along it on each slide."""
        placed = prop_instance(pr["manifest"], pr["id"] + "_placed", size)
        p0 = Vector(ev["pos"])
        rot = (0, 0, math.radians(ev.get("yaw", 0.0)))
        seq = [(ev["t"], p0, None, rot)]
        cur = p0
        for sl_ in slides:
            to = Vector(sl_["to"])
            seq += [(sl_["t"], cur, None, rot), (sl_["t"] + sl_.get("dur", 0.5), to, None, rot)]
            cur = to
        key_seq(placed.root, self.fps, seq)
        key_visible([o for o in placed.objects if o.type == "MESH"], self.fps, [(ev["t"], self.plan["duration"] + 1)])

    def drop(self, pr, kind, size, who, t):
        p0 = self.hand(who, t)
        gz = self.ground(who, t).z
        fallen = prop_instance(pr["manifest"], pr["id"] + "_dropped", size)
        r = random.Random(pr["id"])
        side = Vector((r.uniform(-0.4, 0.4), r.uniform(-0.4, 0.4), 0))
        fall_t = math.sqrt(max(0.05, 2 * (p0.z - gz) / G))
        seq = [(t, p0, None, (0, 0, 0))]
        for k in range(1, 7):                                    # gravity arc
            u = k / 6
            tt = t + fall_t * u
            z = p0.z - 0.5 * G * (fall_t * u) ** 2
            seq.append((tt, p0 + side * u + Vector((0, 0, z - p0.z)), None, (u * 2.2, 0, u * 1.1)))
        land = p0 + side + Vector((0, 0, gz - p0.z))
        seq += [(t + fall_t + 0.12, land + side * 0.18 + Vector((0, 0, 0.12)), None, (2.6, 0, 1.4)),   # bounce
                (t + fall_t + 0.24, land + side * 0.3, None, (math.pi / 2, 0, 1.6)),                    # rolls over
                (t + fall_t + 0.7, land + side * 0.42, None, (math.pi / 2, 0, 2.3))]
        key_seq(fallen.root, self.fps, seq)
        key_visible([o for o in fallen.objects if o.type == "MESH"], self.fps, [(t, self.plan["duration"] + 1)])
        self.impact(t + fall_t, land, heavy=False)

    # -- effects --------------------------------------------------------------------------------------------
    def puff(self, t, pos, rgb, n=8, size=0.22, spread=0.7, up=0.5, life=0.55, seed=0, emit=0.4):
        m = mat("puff_%02x%02x%02x" % tuple(int(c * 255) for c in rgb), rgb, emit=emit, rough=0.9)
        r = random.Random(seed)
        obs = []
        for i in range(n):
            ob = cube("puff", size, m, self.fx)
            a = 2 * math.pi * i / n + r.uniform(-0.3, 0.3)
            d = Vector((math.cos(a), math.sin(a), 0)) * spread * r.uniform(0.6, 1.0) + Vector((0, 0, up * r.uniform(0.4, 1)))
            rot = (r.uniform(0, 3), r.uniform(0, 3), r.uniform(0, 3))
            key_seq(ob, self.fps, [(t - 0.02, pos, 0.0, rot), (t + 0.08, pos + d * 0.45, 1.0, None),
                                   (t + life * 0.6, pos + d * 0.85, 0.8, None),
                                   (t + life, pos + d, 0.0, (rot[0] + 1.5, rot[1] + 1, rot[2]))])
            obs.append(ob)
        key_visible(obs, self.fps, [(t - 0.02, t + life + 0.04)])

    def impact(self, t, pos, heavy=False):
        if self.wet:
            self.puff(t, pos + Vector((0, 0, 0.05)), (0.55, 0.7, 0.85), n=7, size=0.07, spread=0.45, up=0.9,
                      life=0.45, seed=int(t * 100), emit=0.2)
        self.puff(t, pos + Vector((0, 0, 0.06)), (0.55, 0.5, 0.45), n=10 if heavy else 6, size=0.16 if heavy else 0.1,
                  spread=0.9 if heavy else 0.5, up=0.25, life=0.7, seed=int(t * 100) + 1, emit=0.05)

    def rule_events(self):
        rp = self.plan.get("rule_prop")
        manifest = f"assets/props/{rp}.json" if rp else None
        for k, ev in enumerate(self.plan["rule_events"]):
            t, who = ev["t"], ev["at"]
            base = self.ground(who, t)
            hc = next(c.get("h", self.plan["char_h"]) for c in self.plan["characters"] if c["id"] == who)
            head = base + Vector((0, 0, hc * 0.9))
            self.puff(t, head, (1.0, 1.0, 1.0), n=12, size=0.11 * ev.get("scale", 1), spread=0.75, up=0.45,
                      seed=k * 7, emit=0.6)
            if not manifest:
                continue
            r = random.Random(k)
            yaw_c = math.radians(A.root_at(self.perfs[who], t)[3])
            side = Vector((math.cos(yaw_c), math.sin(yaw_c), 0))        # the character's right/left axis
            perches = [Vector((0, 0, hc * 1.0)), side * hc * 0.3 + Vector((0, 0, hc * 0.64)),
                       -side * hc * 0.3 + Vector((0, 0, hc * 0.64))]
            for j in range(ev.get("count", 1)):
                inst = prop_instance(manifest, f"rule_{k}_{j}", PROP_SIZE.get(rp, 0.3) * ev.get("scale", 1.0))
                a = r.uniform(0, 2 * math.pi)
                out = Vector((math.cos(a), math.sin(a), 0))
                # the first ones land ON the character (head, shoulders: in frame for any size), the rest around
                p_land = base + perches[j] if j < len(perches) else base + out * r.uniform(0.5, 1.0)
                p_floor = base + out * r.uniform(0.5, 0.9)
                p_far = base + out * r.uniform(3.5, 5.0)
                u = inst.root.scale[0]
                yaw = math.atan2(out.y, out.x) + math.pi / 2
                t0 = t + 0.05 + 0.07 * j
                sit = 1.3 if j < len(perches) else 0.4
                key_seq(inst.root, self.fps, [
                    (t0, head, 0.0, (0, 0, yaw)),
                    (t0 + 0.18, (head + p_land) / 2 + Vector((0, 0, 0.3)), u * 1.25, None),   # pops out, overshoots
                    (t0 + 0.32, p_land, u * 0.9, None), (t0 + 0.42, p_land, u, None),         # lands, settles
                    (t0 + 0.42 + sit, p_land, u, (0, 0, yaw + r.uniform(-0.7, 0.7))),         # looks around
                    (t0 + 0.62 + sit, p_floor + Vector((0, 0, 0.0)), u, None),                # hops down
                    (t0 + 2.6 + sit, p_far, u, None)])                                        # scurries off
                key_visible([o for o in inst.objects if o.type == "MESH"], self.fps, [(t0, t0 + 2.6 + sit)])
        for c in self.plan["characters"]:                        # heavy body hits
            for a in self.perfs[c["id"]].actions:
                if a.verb == "fall_back":
                    self.impact(a.start + 0.45, self.ground(c["id"], a.start + 0.45), heavy=True)

    # -- monster ----------------------------------------------------------------------------------------------
    def monsters(self):
        self.pieces = []
        for e in self.plan.get("centerpieces", []):
            p = centerpiece.build(dict(e), self.rig, None)
            p.entry = e
            p.objs = [p.root] + list(p.root.children_recursive)
            self.pieces.append(p)
        self.reveal_t = min((s["t0"] for s in self.plan["shots"]
                             if any(isinstance(x, str) and x.startswith("monster") for x in s["subjects"])), default=1e9)
        vis = [e["visible_from"] for e in self.plan.get("centerpieces", []) if "visible_from" in e]
        if vis:                                  # visual script: on screen from the beat it is in, not from a reveal
            self.reveal_t = min(vis)
        self.catch = None
        if any(t["kind"] == "eyes" for t in self.plan.get("teasers", [])):
            ld = bpy.data.lights.new("catchlight", "POINT")
            ld.energy, ld.color, ld.shadow_soft_size = 0.0, (1.0, 0.62, 0.25), 0.05
            self.catch = bpy.data.objects.new("catchlight", ld)
            self.rig.objects.link(self.catch)

    def monster_mode(self, t):
        for tz in self.plan.get("teasers", []):
            if tz["t0"] <= t < tz["t1"]:
                return tz["kind"]
        return "full" if t >= self.reveal_t else "hidden"

    def update_monsters(self, t, cam_pos, cam_mat, shot):
        mode = self.monster_mode(t)
        nar = next(c["id"] for c in self.plan["characters"] if c["role"] == "narrator")
        npos = self.ground(nar, t)
        for p in self.pieces:
            p.update(t, cam_pos)
            if "verbs" in p.entry:                              # story verbs: move / turn / lean the whole piece
                q = CV.pose(p.entry, t)
                e = p.entry
                p.root.location = (p.root.location.x + q["pos"][0] - e["pos"][0],
                                   p.root.location.y + q["pos"][1] - e["pos"][1],
                                   p.root.location.z + q["pos"][2] - e["pos"][2] - q["drop"])
                if p.root.rotation_mode != "QUATERNION":
                    p.root.rotation_euler.z += math.radians(q["yaw"] - float(e.get("yaw", 0.0)))
                    p.root.rotation_euler.x -= math.radians(q["pitch"])
            if mode == "edge":                                  # half the body past the frame's right edge
                fwd = -(cam_mat.to_3x3() @ Vector((0, 0, 1)))
                right = cam_mat.to_3x3() @ Vector((1, 0, 0))
                d = 6.0
                half_w = d * math.tan(C.vfov(shot.get("lens", self.cam.data.lens)) * C.ASPECT / 2)
                spot = Vector(cam_pos) + fwd * d + right * (half_w * 1.08)
                p.root.location = (spot.x, spot.y, npos.z)
            elif mode == "shadow":                              # out of sight behind the narrator
                away = (npos - Vector(cam_pos))
                away.z = 0
                spot = npos + away.normalized() * 3.0
                p.root.location = (spot.x, spot.y, npos.z)
            for ob in p.objs:
                ob.hide_render = mode in ("hidden", "eyes")
                if hasattr(ob, "visible_camera"):
                    ob.visible_camera = mode != "shadow"
        if self.catch is not None:
            on = mode == "eyes"
            face = npos + Vector((0, 0, self.plan["char_h"] * 0.9))
            to_cam = (Vector(cam_pos) - face)
            to_cam.z = 0
            self.catch.location = face + to_cam.normalized() * 0.7 + Vector((0.25, 0, 0.15))
            self.catch.data.energy = 25.0 if on else 0.0

    def tense(self, t):
        return any(s["t0"] <= t < s["t1"] and s.get("beat") in ("mystery", "twist", "reveal")
                   for s in self.plan["shots"])

    def flicker(self, t):
        f = 1.0
        if self.tense(t):
            k = int(t * 12)
            r = random.Random(k)
            f = 0.15 if r.random() < 0.18 else (0.6 + 0.4 * r.random())
        lv = CV.light_level(self.light_events, t) if self.light_events else 1.0
        for ob in self.env["practicals"]:
            if "flicker" not in ob:
                ob.data.energy = self.practical_base[ob.name] * f * (1.0 if ob.get("keep_color") else lv)
        if self.light_events:
            for nd, base in self.dim_emit:
                nd.inputs["Emission Strength"].default_value = base * max(0.02, lv)
            if self.fill is not None:                           # never pitch black: the fill keeps a floor
                self.fill.data.energy = self.fill_base * (0.5 + 0.5 * lv)


# ----------------------------------------------------------------------------- real-geometry line of sight
def _owner(E, ob):
    for cid, ch in E.chars.items():
        if ob in ch.objects or (ob.parent and ob.parent in ch.objects):
            return cid
    return None


def _solid_cast(E, dg, o, d, dist):
    """ray_cast that looks through volume-only meshes (fog banks carry a "drift" property, cine_fog boxes)."""
    start, left = o.copy(), dist
    while left > 0:
        hit, loc, n, i, ob, m = E.sc.ray_cast(dg, start, d, distance=left)
        if not hit:
            return False, None
        src = ob.original if hasattr(ob, "original") else ob
        if "drift" not in src and not src.name.startswith("cine_fog"):
            return True, ob
        step = (loc - start).length + 0.01
        start, left = loc + d * 0.01, left - step
    return False, None


def place_camera(E, cam, shot):
    """Lens, aim, roll and depth of field from the camera grammar (f/2.8 on close-ups / reactions, focused on
    the subject's face; deep focus on action lenses)."""
    RS.aim(E.cam, cam["pos"], cam["target"], cam["lens"], cam.get("fstop", FSTOP.get(shot.get("framing"), 4.0)))
    if cam.get("focus"):
        E.cam.data.dof.focus_distance = max(0.1, cam["focus"])
    if cam.get("roll"):
        E.cam.rotation_euler.rotate_axis("Z", math.radians(cam["roll"]))


def motion_blur(E, shot, si, t, cam):
    """Whip pans and crash zooms blur: the camera is keyed one frame either side (its own solved path), so the
    engine's motion blur smears the move; every other frame renders crisp, with no camera keys at all."""
    sc, ob = E.sc, E.cam
    if not cam.get("blur"):
        if ob.animation_data:
            ob.animation_data_clear()
            ob.data.animation_data_clear()
        sc.render.use_motion_blur = False
        return
    f = sc.frame_current
    poses = []
    for df in (-1, 0, 1):
        c = C.solve(shot, t + df / E.fps, E.world, seed=si)
        place_camera(E, c, shot)
        poses.append((f + df, ob.location.copy(), ob.rotation_euler.copy(), ob.data.lens))
    ob.animation_data_clear()
    ob.data.animation_data_clear()
    for fr, loc, rot, lens in poses:
        ob.location, ob.rotation_euler, ob.data.lens = loc, rot, lens
        ob.keyframe_insert("location", frame=fr)
        ob.keyframe_insert("rotation_euler", frame=fr)
        ob.data.keyframe_insert("lens", frame=fr)
    sc.render.use_motion_blur = True
    if hasattr(sc.render, "motion_blur_shutter"):
        sc.render.motion_blur_shutter = 0.8


def sight_problems(E, shot, k, t):
    """Ray casts on the actual set + cast: the lens is not inside / pressed against geometry, and every subject's
    face is visible (the first thing hit on the way to it is that subject)."""
    cam = C.solve(shot, t, E.world, seed=k)
    dg = bpy.context.evaluated_depsgraph_get()
    o = Vector(cam["pos"])
    fwd = (Vector(cam["target"]) - o).normalized()
    probs = []
    hit, ob = _solid_cast(E, dg, o, fwd, 0.7)
    if hit:
        probs.append(("LENS", ob.name))
    for sid in shot["subjects"]:
        if not isinstance(sid, str) or sid not in E.chars:      # an insert's point
            continue
        fp = Vector(C.face_point(E.world["subjects"][sid](t)))
        d = fp - o
        hit, ob = _solid_cast(E, dg, o, d.normalized(), d.length - 0.25)
        if hit and _owner(E, ob.original if hasattr(ob, "original") else ob) != sid:
            probs.append(("OCCLUDED", ob.name))
    return probs


def geometry_fix(E, shots, cfg_cam):
    """Re-aim every shot whose camera the real geometry blocks (the plan only knows blocker boxes)."""
    report = []
    sweep = [0, 30, -30, 45, -45, 70, -70, 100, -100]
    for k, s in enumerate(shots):
        if s["framing"] == "establish":
            continue
        times = [s["t0"] + (s["t1"] - s["t0"]) * u for u in (0.05, 0.35, 0.65, 0.95)]

        def bad():
            out = []
            for t in times:
                E.sc.frame_set(round(t * E.fps))
                out += sight_problems(E, s, k, t)
            return out
        before = bad()
        if not before:
            continue
        base = dict(s.get("fix") or {})
        ok = False
        for dist in (1.0, 0.8, 1.2, 0.65):
            for az in sweep:
                s["fix"] = dict(base, az=base.get("az", 0.0) + az, dist=dist)
                if C.check_shot(s, E.world, cfg_cam, seed=k) or bad():
                    continue
                ok = True
                break
            if ok:
                break
        if not ok:
            s["fix"] = base
        report.append({"shot": k, "found": before[:3], "fixed": ok, "fix": s.get("fix")})
        print("GEOMETRY shot %d %s -> %s" % (k, before[:2], "fixed" if ok else "UNRESOLVED"))
    return report


# ----------------------------------------------------------------------------- render
def main(argv):
    args = argv[argv.index("--") + 1:]
    ep = os.path.abspath(args[0])
    opt = {"--out": None, "--times": None, "--from": None, "--to": None, "--every": "1", "--res": "1080",
           "--samples": "16", "--plan": None}
    picks = {}
    i = 1
    while i < len(args):
        if args[i] == "--pick":
            k, v = args[i + 1].split("=")
            picks[k] = int(v)
            i += 2
        elif args[i] in opt:
            opt[args[i]] = args[i + 1]
            i += 2
        else:
            i += 1
    plan = json.load(open(opt["--plan"] or os.path.join(ep, "plan.json"), encoding="utf-8"))
    if picks:
        plan["shots"] = apply_picks(plan["shots"], plan["variants"], picks)
    out_dir = os.path.abspath(opt["--out"] or os.path.join(ep, "frames"))
    os.makedirs(out_dir, exist_ok=True)
    t_start = time.time()
    E = Episode(ep, plan, int(opt["--res"]), int(opt["--samples"]))
    E.cast()
    E.props()
    E.rule_events()
    E.monsters()
    if plan.get("powers"):                                     # superpower effects (engine/power_fx.py)
        from engine import power_fx
        print(f"POWERS {power_fx.build(E, sys.modules[__name__])} effects")
    RS.fast_shadows()
    cfg_cam = {"back_angle_max_deg": 75, "min_subject_height_frac": 0.18}
    geo = geometry_fix(E, plan["shots"], cfg_cam)
    fps = E.fps
    if opt["--times"]:
        frames = [min(E.n - 1, int(round(float(x) * fps))) for x in opt["--times"].split(",")]
    else:
        f0 = int(float(opt["--from"]) * fps) if opt["--from"] else 0
        f1 = min(E.n, int(math.ceil(float(opt["--to"]) * fps))) if opt["--to"] else E.n
        frames = list(range(f0, f1, int(opt["--every"])))
    print(f"SETUP {time.time() - t_start:.1f}s; rendering {len(frames)} frames")
    log, prev = [], None
    for f in frames:
        t = f / fps
        E.sc.frame_set(f)
        if prev is None or f != prev + 1:                       # warm the monster springs before a jump
            for wf in range(max(0, f - fps * 2), f):
                for p in E.pieces:
                    p.update(wf / fps)
        envload.animate(E.env, t)
        E.flicker(t)
        si, shot = next(((k, s) for k, s in enumerate(plan["shots"]) if s["t0"] <= t < s["t1"]),
                        (len(plan["shots"]) - 1, plan["shots"][-1]))
        cam = C.solve(shot, t, E.world, seed=si)
        lens = cam["lens"]
        place_camera(E, cam, shot)
        motion_blur(E, shot, si, t, cam)
        bpy.context.view_layer.update()
        E.update_monsters(t, cam["pos"], E.cam.matrix_world, dict(shot, lens=lens))
        E.update_rims(cam["pos"])
        if E.probe is not None:
            E.probe.hide_render = not RS.water_on_screen(E.sc, E.cam, E.env.get("water_objects"))
        E.sc.render.filepath = os.path.join(out_dir, "f_%05d.png" % f)
        bpy.ops.render.render(write_still=True)
        log.append({"frame": f, "t": round(t, 3), "shot": si, "beat": shot.get("beat"), "framing": shot["framing"],
                    "cam": [round(v, 3) for v in cam["pos"]], "target": [round(v, 3) for v in cam["target"]],
                    "lens": round(lens, 2), "monster": E.monster_mode(t) if E.pieces else None})
        prev = f
    with open(os.path.join(out_dir, "render_log.json"), "w", encoding="utf-8") as fh:
        json.dump({"frames": log, "picks": picks, "geometry_fixes": geo, "shots": plan["shots"]}, fh)
    print(f"RENDERED {len(frames)} frames -> {out_dir} in {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    main(sys.argv)
