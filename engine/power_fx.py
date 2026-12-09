"""Superpower effects for render_episode (runs inside Blender): plan["powers"] -> keyed FX objects.

Every effect is procedural (own geometry and materials, no downloaded assets) and keyed on the plan's word-locked
times, so the renderer only steps frames. Kinds (see engine/stage_powers.py for how they are staged):

    bolt   {t0, t1, from, to, color, width, branches}  jagged lightning re-shaped every 2 frames, light at its middle
    arcs   {t0, t1, center, radius, n, color}          short crackling bolts skittering over a puddle
    burst  {t, at, colors, n, size, spread, up}        an explosion of glowing chunks (tray, frost, sparks)
    glow   {t0, t1, at, color, energy, radius}         a glowing ball + point light (warm palm, charged hands)
    disc   {id, center, keys: [[t, r]], material, visible: [t0, t1]}   ice / water sheet growing over the floor
    box    {id, parts: [[dx, dy, dz, sx, sy, sz, rgb]], keys: [[t, x, y, z, yaw]], visible, parent}  benches,
           crates, trays: keyed through the air, or held in a grip (parent {who, hand})
    smoke  {t0, t1, at, every}                          dark puffs rising (singed hair)
    flash  {t, pos, color, energy, dur}                 a light pulse

"at" / "from" / "to" are a world point [x, y, z] or {"who": id, "part": hand|head|chest|feet, "dz": m} resolved
on the posed character at the effect's start.
"""
from __future__ import annotations

import math
import random

import bpy
from mathutils import Vector


def _where(E, spec, t):
    if isinstance(spec, (list, tuple)):
        return Vector(spec)
    who, part = spec["who"], spec.get("part", "chest")
    h = next(c.get("h", E.plan["char_h"]) for c in E.plan["characters"] if c["id"] == who)
    if part == "hand":
        p = E.hand(who, t)
    else:
        g = E.ground(who, t)
        p = g + Vector((0, 0, {"head": 0.92, "chest": 0.6, "feet": 0.05, "face": 0.86}.get(part, 0.6) * h))
    return p + Vector(spec.get("offset", (0, 0, 0))) + Vector((0, 0, spec.get("dz", 0.0)))


def _emit_mat(name, rgb, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Emission Color"].default_value = (*rgb, 1.0)
    b.inputs["Emission Strength"].default_value = strength
    return m


def _light(E, name, rgb, radius=0.3):
    ld = bpy.data.lights.new(name, "POINT")
    ld.color = rgb
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld)
    E.fx.objects.link(ob)
    return ob


def _key_energy(ob, fps, seq):
    for t, e in seq:
        ob.data.energy = e
        ob.data.keyframe_insert("energy", frame=max(0, t * fps))


def _jagged(a, b, r, segs=9, amp=0.22):
    d = b - a
    L = d.length or 1.0
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    up = side.cross(d).normalized()
    pts = [a.copy()]
    for k in range(1, segs):
        u = k / segs
        env = math.sin(math.pi * u)
        pts.append(a + d * u + side * r.uniform(-1, 1) * amp * L * 0.12 * env * 2.2
                   + up * r.uniform(-1, 1) * amp * L * 0.08 * env * 2.2)
    pts.append(b.copy())
    return pts


def _curve(E, name, pts, material, width):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = width
    cu.bevel_resolution = 1
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (q.x, q.y, q.z, 1.0)
    cu.materials.append(material)
    ob = bpy.data.objects.new(name, cu)
    E.fx.objects.link(ob)
    return ob


def bolt(E, R, k, fx):
    t0, t1 = fx["t0"], fx["t1"]
    a, b = _where(E, fx["from"], t0), _where(E, fx["to"], t0)
    rgb = tuple(fx.get("color", (0.55, 0.8, 1.0)))
    core = _emit_mat(f"bolt_{k}", (0.92, 0.97, 1.0), 40.0)
    halo = _emit_mat(f"bolt_halo_{k}", rgb, 14.0)
    r = random.Random(k * 31 + 7)
    step = 2.0 / E.fps
    n = max(2, int(math.ceil((t1 - t0) / step)))
    for i in range(n):
        ta = t0 + i * step
        pts = _jagged(a, b, r)
        obs = [_curve(E, f"bolt_{k}_{i}", pts, core, fx.get("width", 0.025)),
               _curve(E, f"bolt_{k}_{i}h", pts, halo, fx.get("width", 0.025) * 2.6)]
        for j in range(fx.get("branches", 2)):            # forks off the main channel
            s = r.randint(2, len(pts) - 3)
            tip = pts[s] + (b - a).normalized() * r.uniform(0.3, 0.8) + Vector((r.uniform(-.5, .5),
                                                                                r.uniform(-.5, .5), r.uniform(-.4, .2)))
            obs.append(_curve(E, f"bolt_{k}_{i}b{j}", _jagged(pts[s], tip, r, 5, 0.3), core,
                              fx.get("width", 0.025) * 0.6))
        R.key_visible(obs, E.fps, [(ta, min(t1, ta + step))])
    L = _light(E, f"bolt_light_{k}", rgb, 0.5)
    L.location = (a + b) / 2
    _key_energy(L, E.fps, [(t0 - 0.05, 0.0), (t0, 4000.0), (t1, 2500.0), (t1 + 0.12, 0.0)])


def arcs(E, R, k, fx):
    t0, t1, c, rad = fx["t0"], fx["t1"], Vector(fx["center"]), fx["radius"]
    core = _emit_mat(f"arc_{k}", (0.9, 0.97, 1.0), 30.0)
    r = random.Random(k * 13 + 1)
    step = 2.0 / E.fps
    t = t0
    i = 0
    while t < t1:
        obs = []
        for j in range(fx.get("n", 6)):
            ang, d = r.uniform(0, 2 * math.pi), rad * math.sqrt(r.uniform(0.05, 1.0))
            p = c + Vector((math.cos(ang) * d, math.sin(ang) * d, 0.03))
            q = p + Vector((r.uniform(-1, 1), r.uniform(-1, 1), 0)).normalized() * r.uniform(0.5, 1.4) + \
                Vector((0, 0, r.uniform(0.0, 0.5)))
            obs.append(_curve(E, f"arc_{k}_{i}_{j}", _jagged(p, q, r, 6, 0.35), core, 0.015))
        R.key_visible(obs, E.fps, [(t, min(t1, t + step))])
        t += step
        i += 1
    L = _light(E, f"arc_light_{k}", tuple(fx.get("color", (0.5, 0.8, 1.0))), 2.0)
    L.location = c + Vector((0, 0, 0.6))
    seq = [(t0 - 0.05, 0.0)]
    tt = t0
    while tt < t1:
        seq.append((tt, r.uniform(1500, 5000)))
        tt += 1.0 / E.fps
    seq.append((t1 + 0.1, 0.0))
    _key_energy(L, E.fps, seq)


def burst(E, R, k, fx):
    p = _where(E, fx["at"], fx["t"])
    for j, rgb in enumerate(fx.get("colors", [(1.0, 0.8, 0.4)])):
        E.puff(fx["t"], p, tuple(rgb), n=fx.get("n", 10), size=fx.get("size", 0.12), spread=fx.get("spread", 0.9),
               up=fx.get("up", 0.6), life=fx.get("life", 0.6), seed=k * 17 + j, emit=fx.get("emit", 1.5))
    if fx.get("light", True):
        L = _light(E, f"burst_light_{k}", tuple(fx.get("colors", [(1, .8, .4)])[0]), 0.4)
        L.location = p
        _key_energy(L, E.fps, [(fx["t"] - 0.03, 0.0), (fx["t"], fx.get("energy", 1500.0)), (fx["t"] + 0.35, 0.0)])


def glow(E, R, k, fx):
    t0, t1 = fx["t0"], fx["t1"]
    rgb = tuple(fx.get("color", (1.0, 0.55, 0.15)))
    m = _emit_mat(f"glow_{k}", rgb, fx.get("strength", 12.0))
    me = bpy.data.meshes.new(f"glow_{k}")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=fx.get("radius", 0.08))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    ob = bpy.data.objects.new(f"glow_{k}", me)
    E.fx.objects.link(ob)
    L = _light(E, f"glow_light_{k}", rgb, 0.1)
    seq = []
    t = t0
    while t <= t1 + 1e-6:                      # follows the hand frame by frame
        p = _where(E, fx["at"], t)
        u = min(1.0, (t - t0) / 0.25, (t1 - t) / 0.2 + 0.0) if t1 > t0 else 1.0
        u = max(0.0, u)
        seq.append((t, p, max(0.01, u * (1.0 + 0.15 * math.sin(t * 40))), None))
        L.location = p
        L.keyframe_insert("location", frame=t * E.fps)
        L.data.energy = fx.get("energy", 60.0) * u
        L.data.keyframe_insert("energy", frame=t * E.fps)
        t += 1.0 / E.fps
    R.key_seq(ob, E.fps, seq)
    R.key_visible([ob], E.fps, [(t0, t1)])
    _key_energy(L, E.fps, [(t0 - 0.05, 0.0), (t1 + 0.05, 0.0)])


def disc(E, R, k, fx):
    import bmesh
    me = bpy.data.meshes.new(f"disc_{fx['id']}")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=72, radius=1.0)
    r = random.Random(k)
    for v in bm.verts:                                     # an uneven, organic edge
        if v.co.length > 0.5:
            v.co *= 1.0 + 0.08 * math.sin(math.atan2(v.co.y, v.co.x) * 5 + r.uniform(0, 6)) + r.uniform(-.03, .03)
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.new(f"disc_{fx['id']}")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if fx.get("material") == "water":
        b.inputs["Base Color"].default_value = (0.05, 0.09, 0.13, 1.0)
        b.inputs["Roughness"].default_value = 0.03
        b.inputs["Specular IOR Level"].default_value = 1.0
    else:                                                  # ice: pale cyan, glossy, a faint inner glow
        b.inputs["Base Color"].default_value = (0.62, 0.86, 0.98, 1.0)
        b.inputs["Roughness"].default_value = 0.08
        b.inputs["Emission Color"].default_value = (0.5, 0.85, 1.0, 1.0)
        b.inputs["Emission Strength"].default_value = 0.25
    me.materials.append(m)
    ob = bpy.data.objects.new(f"disc_{fx['id']}", me)
    E.fx.objects.link(ob)
    c = Vector(fx["center"])
    seq = [(t, c + Vector((0, 0, fx.get("lift", 0.012))), (max(0.001, rr), max(0.001, rr), 1.0), None)
           for t, rr in fx["keys"]]
    R.key_seq(ob, E.fps, seq)
    R.key_visible([ob], E.fps, [tuple(fx["visible"])])


def _cylinder(name, material, col, verts=20):
    """Unit cylinder (diameter 1 in x and z, length 1 along y), scaled by the part's size like the cubes."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=0.5, radius2=0.5, depth=1.0)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(
        math.pi / 2, 3, "X"))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    for poly in me.polygons:
        poly.use_smooth = False
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def box(E, R, k, fx):
    root = bpy.data.objects.new(f"box_{fx['id']}", None)
    E.fx.objects.link(root)
    parts = []
    for j, part in enumerate(fx["parts"]):
        dx, dy, dz, sx, sy, sz, rgb = part[:7]
        opt = part[7] if len(part) > 7 else {}
        m = R.mat(f"boxmat_{fx['id']}_{j}", tuple(rgb), emit=opt.get("emit", 0.0), rough=opt.get("rough", 0.7))
        if opt.get("shape") == "cyl":                 # a wheel / light: a cylinder whose axis runs along local y
            ob = _cylinder(f"box_{fx['id']}_{j}", m, E.fx)
        else:
            ob = R.cube(f"box_{fx['id']}_{j}", 1.0, m, E.fx)
        ob.scale = (sx, sy, sz)
        ob.location = (dx, dy, dz)
        ob.parent = root
        parts.append(ob)
    if fx.get("parent"):
        who, hand = fx["parent"]["who"], fx["parent"].get("hand", "RightGripAttachment")
        ch = E.chars[who]
        grip = ch._map[ch.manifest["attachments"][hand]["object"]]
        root.parent = grip
        root.matrix_parent_inverse.identity()
        gs = grip.matrix_world.to_scale()[0] or 1.0
        root.scale = (1.0 / gs,) * 3
        root.location = tuple(v / gs for v in fx["parent"].get("offset", (0, 0, 0)))
        root.rotation_euler = tuple(math.radians(v) for v in fx["parent"].get("rot", (0, 0, 0)))
    else:
        R.key_seq(root, E.fps, [(t, (x, y, z), None, (fx.get("roll", {}).get(str(t), 0.0), 0.0, math.radians(yaw)))
                                for t, x, y, z, yaw in fx["keys"]])
    R.key_visible(parts, E.fps, [tuple(fx["visible"])])


def smoke(E, R, k, fx):
    t = fx["t0"]
    j = 0
    while t < fx["t1"]:
        p = _where(E, fx["at"], t)
        E.puff(t, p, (0.18, 0.17, 0.17), n=4, size=0.12, spread=0.18, up=1.1, life=1.1, seed=k * 100 + j, emit=0.0)
        t += fx.get("every", 0.32)
        j += 1


def flash(E, R, k, fx):
    L = _light(E, f"flash_{k}", tuple(fx.get("color", (0.6, 0.85, 1.0))), 3.0)
    L.location = Vector(fx["pos"])
    _key_energy(L, E.fps, [(fx["t"] - 0.03, 0.0), (fx["t"], fx.get("energy", 20000.0)),
                           (fx["t"] + fx.get("dur", 0.3), 0.0)])


def lamp(E, R, k, fx):
    """A steady soft fill (an AREA light aimed at a point) for staging away from the set's practicals."""
    import bpy
    d = bpy.data.lights.new(f"fx_lamp_{k}", "AREA")
    d.energy = fx.get("energy", 400.0)
    d.size = fx.get("size", 6.0)
    d.color = tuple(fx.get("color", (0.7, 0.8, 1.0)))
    ob = bpy.data.objects.new(f"fx_lamp_{k}", d)
    E.fx.objects.link(ob)
    ob.location = Vector(fx["pos"])
    ob.rotation_euler = (Vector(fx["aim"]) - ob.location).to_track_quat("-Z", "Y").to_euler()


KINDS = {"lamp": lamp, "bolt": bolt, "arcs": arcs, "burst": burst, "glow": glow, "disc": disc, "box": box, "smoke": smoke,
         "flash": flash}


def build(E, R):
    """R: the render_episode module (mat, cube, key_seq, key_visible)."""
    for k, fx in enumerate(E.plan.get("powers", [])):
        KINDS[fx["kind"]](E, R, k, fx)
    return len(E.plan.get("powers", []))
