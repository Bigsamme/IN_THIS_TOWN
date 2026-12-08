"""Organic hero centerpieces (Blender side): smooth, non-blocky monsters that contrast with a blocky cast.

    piece = build(entry, col, water_z=-1.1)     # entry: one "centerpieces" item (see pieces.py)
    piece.update(t, cam_pos)                    # every frame, BEFORE rendering

lurker: a giant creature surfacing from water. A subdivided, displaced wet-skin body with bioluminescent
speckles; one huge eye (procedural slit-pupil iris that glows, wet coat, lids that open on cue, a pupil that
tightens and tracks the lens); seven Bezier tendrils with tapered radius that sway on travelling sine waves
and whip on a spring as it rises; foam rings at the waterline; a cool rim light that only blooms once the
body is half out of the water (a backlight with no creature in it reads as a searchlight from nowhere).
All motion is driven by time t, so freezing time freezes the monster.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import pieces
from .common import Spring1D, hex_rgb, rgba, wave
from .materials import _maprange, _math, _mix

D2R = math.pi / 180.0


def _new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return m, nt, bsdf


def skin_material(name, base="#121e26", tint="#2b4c52", spots="#46e0c8", spot_strength=2.4):
    """Wet glossy creature skin: mottled teal-black, clear coat that catches the warm practicals, a little
    subsurface, and bioluminescent speckles that only appear in some patches."""
    m, nt, bsdf = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(_mix(nt, noise.outputs["Fac"], rgba(base), rgba(tint)), bsdf.inputs["Base Color"])
    nt.links.new(_maprange(nt, noise.outputs["Fac"], 0.3, 0.7, 0.18, 0.42), bsdf.inputs["Roughness"])
    bsdf.inputs["Coat Weight"].default_value = 0.65
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    bsdf.inputs["Subsurface Weight"].default_value = 0.06
    bsdf.inputs["Subsurface Radius"].default_value = (0.4, 0.12, 0.08)
    bsdf.inputs["Specular IOR Level"].default_value = 0.6
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    dots = _maprange(nt, vor.outputs["Distance"], 0.02, 0.09, 1.0, 0.0)
    gate = _maprange(nt, noise.outputs["Fac"], 0.52, 0.62)
    nt.links.new(_mix(nt, _math(nt, "MULTIPLY", dots, gate), (0, 0, 0, 1), rgba(spots)), bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = spot_strength
    return m


def iris_material(name, iris_in="#ffcf5a", iris_mid="#f58a12", iris_out="#a3290a", glow=2.4):
    """Slit-pupil eye on a unit sphere looking along +Y: glowing radial iris with fibrous streaks and a dark
    limbal ring, vertical slit pupil (value node PUPIL_W), pale veined sclera darkening into the socket, wet
    coat. Value node IRIS_GLOW scales the emission."""
    m, nt, bsdf = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    x, y, z = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(x, comb.inputs["X"])
    nt.links.new(z, comb.inputs["Z"])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(comb.outputs[0], ln.inputs[0])
    r = ln.outputs["Value"]
    front = _math(nt, "GREATER_THAN", y, 0.0)
    theta = _math(nt, "ARCTAN2", z, x)
    pc = nt.nodes.new("ShaderNodeCombineXYZ")             # fibrous streaks: noise in polar coordinates
    nt.links.new(_math(nt, "MULTIPLY", theta, 3.2), pc.inputs["X"])
    nt.links.new(_math(nt, "MULTIPLY", r, 9.0), pc.inputs["Y"])
    streak = nt.nodes.new("ShaderNodeTexNoise")
    streak.inputs["Scale"].default_value = 2.4
    streak.inputs["Detail"].default_value = 8.0
    nt.links.new(pc.outputs[0], streak.inputs["Vector"])
    rr = _math(nt, "ADD", _math(nt, "DIVIDE", r, 0.56), _math(nt, "MULTIPLY", streak.outputs["Fac"], 0.6))
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.15, rgba(iris_in)
    cr.elements[1].position, cr.elements[1].color = 1.0, rgba("#1e0502")
    cr.elements.new(0.55).color = rgba(iris_mid)
    cr.elements.new(0.92).color = rgba(iris_out)
    nt.links.new(_math(nt, "MULTIPLY", rr, 0.8), ramp.inputs["Fac"])
    iris_col = ramp.outputs["Color"]
    iris = _math(nt, "MULTIPLY", _maprange(nt, r, 0.5, 0.57, 1.0, 0.0), front)
    pw = nt.nodes.new("ShaderNodeValue")                  # slit pupil: (x / w)^2 + (z / 0.42)^2 < 1
    pw.name = "PUPIL_W"
    pw.outputs[0].default_value = 0.12
    px = _math(nt, "DIVIDE", x, pw.outputs[0])
    pz = _math(nt, "DIVIDE", z, 0.42)
    pd = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", px, px), _math(nt, "MULTIPLY", pz, pz)))
    pupil = _math(nt, "MULTIPLY", _maprange(nt, pd, 0.82, 1.0, 1.0, 0.0), front)
    vein = nt.nodes.new("ShaderNodeTexNoise")
    vein.inputs["Scale"].default_value = 6.0
    vein.inputs["Detail"].default_value = 10.0
    nt.links.new(tc.outputs["Object"], vein.inputs["Vector"])
    veins = _maprange(nt, vein.outputs["Fac"], 0.55, 0.62)
    sclera = _mix(nt, _math(nt, "MULTIPLY", veins, 0.6), rgba("#c4bd96"), rgba("#7a2a20"))
    sclera = _mix(nt, _maprange(nt, y, 0.15, 0.75, 1.0, 0.0), sclera, rgba("#1a1512"))
    col = _mix(nt, pupil, _mix(nt, iris, sclera, iris_col), rgba("#020101"))
    nt.links.new(col, bsdf.inputs["Base Color"])
    gv = nt.nodes.new("ShaderNodeValue")
    gv.name = "IRIS_GLOW"
    gv.outputs[0].default_value = glow
    em = _math(nt, "MULTIPLY", iris, _math(nt, "SUBTRACT", 1.0, pupil))
    nt.links.new(iris_col, bsdf.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", em, gv.outputs[0]), bsdf.inputs["Emission Strength"])
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    return m


def _link(ob, col, parent=None):
    col.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _mesh_obj(name, bm, mat, col, parent=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return _link(bpy.data.objects.new(name, me), col, parent)


def _sphere_bm(u=32, v=16):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    return bm


def tendril_curve(name, n, radius, mat, col, parent):
    """A Bezier tube with n points whose radius tapers from 1 to 0.06 (bevel follows per-point radius)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.resolution_u = 10
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(n - 1)
    for k, bp in enumerate(sp.bezier_points):
        bp.radius = max(0.06, (1.0 - k / (n - 1)) ** 1.25)
        bp.handle_left_type = bp.handle_right_type = "FREE"
    cu.materials.append(mat)
    return _link(bpy.data.objects.new(name, cu), col, parent)


def set_curve_points(ob, pts):
    """Place the spline through pts with Catmull-Rom tangents (explicit handles: deterministic)."""
    bps = ob.data.splines[0].bezier_points
    n = len(pts)
    for k in range(n):
        p, a, b = Vector(pts[k]), Vector(pts[max(0, k - 1)]), Vector(pts[min(n - 1, k + 1)])
        tan = (b - a) / (2.0 if 0 < k < n - 1 else 1.0)
        bps[k].co = p
        bps[k].handle_left = p - tan / 3.0
        bps[k].handle_right = p + tan / 3.0


class HeroPiece:
    """Base: a root empty placed from pieces.state every frame, with breathing and rise overshoot."""

    def __init__(self, entry, col, water_z=None):
        self.e, self.col, self.water_z = entry, col, water_z
        self.root = _link(bpy.data.objects.new("piece_%s" % entry.get("id", "x"), None), col)
        self.last_t = None
        self.rise_spring = Spring1D(stiffness=60.0, damping=7.0)

    def place(self, t):
        st = pieces.state(self.e, t)
        dt = (t - self.last_t) if self.last_t is not None else 0.0
        self.last_t = t
        over = self.rise_spring.step(st["rise"], dt) - st["rise"]       # a few cm of overshoot as it surfaces
        lift = -float((self.e.get("rise") or {}).get("from", 0.0)) * over * 0.04
        breathe = wave(t, 0.22, 1.3)
        self.root.location = (st["pos"][0], st["pos"][1], st["pos"][2] + lift + 0.04 * breathe)
        self.root.rotation_euler = (0.025 * wave(t, 0.17, 0.4), 0.02 * wave(t, 0.13, 2.2), st["yaw"] * D2R)
        s = st["scale"]
        self.root.scale = (s * (1 + 0.012 * breathe), s * (1 + 0.012 * breathe), s * (1 - 0.01 * breathe))
        return st

    def update(self, t, cam_pos=None):
        return self.place(t)


class Lurker(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = entry.get("id", "lurker")
        rng = random.Random(entry.get("seed", 11))
        self.skin = skin_material("%s_skin" % pid)
        # ---- body: an ellipsoid with a heavy brow, hunched back, flared base and an eye socket
        bm = _sphere_bm(48, 24)
        ex, ey, ez = pieces.KINDS["lurker"]["anchors"]["eye"]
        for v in bm.verts:
            x, y, z = v.co
            nx, ny, nz = x * 1.3, y * 1.12, z * 1.7
            brow = max(0.0, y) * max(0.0, 1.0 - abs(z - 0.62) / 0.25)
            ny += 0.2 * brow
            nz += 0.06 * brow
            if y < 0:
                nz += 0.18 * (-y) * max(0.0, z)
            if z < -0.3:
                f = 1 + 0.28 * (-0.3 - z)
                nx, ny = nx * f, ny * f
            wz = nz + 1.5
            d = math.hypot(nx - ex, wz - ez)
            if ny > 0 and d < 0.62:
                ny -= 0.16 * (1.0 - d / 0.62) ** 2
            v.co = (nx, ny, wz)
        self.body = _mesh_obj("%s_body" % pid, bm, self.skin, col, self.root)
        tex = bpy.data.textures.new("%s_lumps" % pid, "CLOUDS")
        tex.noise_scale = 0.42
        disp = self.body.modifiers.new("lumps", "DISPLACE")
        disp.texture = tex
        disp.texture_coords = "LOCAL"
        disp.strength = 0.11
        sub = self.body.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 2
        # ---- the eye: eyeball (turns toward the lens) + upper / lower lid shells
        er = 0.45
        self.eye_pivot = _link(bpy.data.objects.new("%s_eye" % pid, None), col, self.root)
        self.eye_pivot.location = (ex, ey - er + 0.01, ez)
        self.iris = iris_material("%s_iris" % pid)
        self.eyeball = _mesh_obj("%s_eyeball" % pid, _sphere_bm(48, 24), self.iris, col, self.eye_pivot)
        self.eyeball.scale = (er, er, er)
        self.lids = []
        for k, sign in enumerate((1.0, -1.0)):
            bm = _sphere_bm(40, 20)
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z * sign < -0.02], context="VERTS")
            lid = _mesh_obj("%s_lid%d" % (pid, k), bm, self.skin, col, self.eye_pivot)
            lid.scale = (er * 1.1,) * 3
            sol = lid.modifiers.new("thick", "SOLIDIFY")
            sol.thickness, sol.offset = 0.05, 1.0
            lid.modifiers.new("smooth", "SUBSURF").render_levels = 1
            self.lids.append(lid)
        gl = bpy.data.lights.new("%s_eye_glow" % pid, "POINT")
        gl.color = hex_rgb("#ffa53a")
        gl.shadow_soft_size = 0.25
        self.glow = _link(bpy.data.objects.new("%s_eye_glow" % pid, gl), col, self.eye_pivot)
        self.glow.location = (0.0, er + 0.35, 0.0)
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")          # cool rim from behind and above
        rl.shape, rl.size, rl.energy = "DISK", 3.0, 0.0
        rl.color = hex_rgb("#9cc0ff")
        rl.volume_factor = 0.0          # an edge-light cheat: in the mist it would hang in the sky as a disc
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.0, -2.6, 4.6)
        self.rim.rotation_euler = (62.0 * D2R, 0.0, 0.0)
        # ---- tendrils around the base
        self.tendrils = []
        for i in range(7):
            ang = (i / 7.0) * 2 * math.pi + rng.uniform(-0.25, 0.25)
            if math.sin(ang) > 0.85:                               # keep the front (the eye) clear
                ang += 0.6
            ob = tendril_curve("%s_tendril%d" % (pid, i), 9, rng.uniform(0.22, 0.3), self.skin, col, self.root)
            self.tendrils.append({"ob": ob, "ang": ang, "len": rng.uniform(2.4, 3.6), "h": rng.uniform(1.4, 2.6),
                                  "ph": rng.uniform(0, 6.28), "f": rng.uniform(0.16, 0.26),
                                  "z0": rng.uniform(0.2, 0.9), "curl": rng.uniform(0.6, 1.2) * rng.choice((-1, 1)),
                                  "spring": Spring1D(stiffness=30.0, damping=4.5)})
        # ---- foam rings where it breaks the surface (world space: they stay on the water)
        self.foam = []
        if water_z is not None:
            fm, _, fb = _new_mat("%s_foam" % pid)
            fb.inputs["Base Color"].default_value = rgba("#8796a3")
            fb.inputs["Roughness"].default_value = 0.4
            fb.inputs["Alpha"].default_value = 0.2
            for k in range(2):
                bm = bmesh.new()
                bmesh.ops.create_circle(bm, cap_ends=False, segments=64, radius=1.0)
                me = bpy.data.meshes.new("%s_foam%d" % (pid, k))
                bm.to_mesh(me)
                bm.free()
                ob = _link(bpy.data.objects.new(me.name, me), col)
                me.materials.append(fm)
                sk = ob.modifiers.new("tube", "SKIN")                 # thin ring tube from an edge loop
                for v in me.skin_vertices[0].data:
                    v.radius = (0.03, 0.03)
                self.foam.append(ob)

    def update(self, t, cam_pos=None):
        st = self.place(t)
        s = st["scale"]
        twitch = 0.04 * max(0.0, wave(t, 0.9, 0.3)) ** 6
        u = max(0.0, min(1.0, st["open"] - twitch))
        squint = 0.06 * (1.0 + wave(t, 0.11, 1.0))
        self.lids[0].rotation_euler = ((-4.0 + (26.0 - 10.0 * squint) * u) * D2R, 0.0, 0.0)   # heavy, hooded
        self.lids[1].rotation_euler = ((-4.0 - (26.0 - 6.0 * squint) * u) * D2R, 0.0, 0.0)
        nodes = self.iris.node_tree.nodes
        nodes["PUPIL_W"].outputs[0].default_value = 0.2 - 0.13 * u + 0.012 * wave(t, 0.7, 0.1)
        nodes["IRIS_GLOW"].outputs[0].default_value = (3.2 + 1.3 * (0.5 + 0.5 * wave(t, 0.45, 0.8))) * (0.35 + 0.65 * u)
        self.glow.data.energy = 55.0 * u * s
        k = max(0.0, min(1.0, (st["rise"] - 0.45) / 0.55))
        self.rim.data.energy = 800.0 * s * s * k * k * (3.0 - 2.0 * k)
        if cam_pos is not None:                                    # the iris finds the viewer (clamped)
            bpy.context.view_layer.update()
            local = self.eye_pivot.matrix_world.inverted() @ Vector(cam_pos)
            yaw = math.atan2(-local.x, max(1e-3, local.y))
            pitch = math.atan2(local.z, max(1e-3, math.hypot(local.x, local.y)))
            lim = 22 * D2R
            self.eyeball.rotation_euler = (max(-lim, min(lim, pitch)), 0.0, max(-lim, min(lim, yaw)))
        dt = 1.0 / 24.0
        for td in self.tendrils:                                   # travelling waves root -> tip, spring whip
            whip = td["spring"].step(st["rise"], dt) - st["rise"]
            out = Vector((-math.sin(td["ang"]), math.cos(td["ang"]), 0.0))
            side = Vector((out.y, -out.x, 0.0))
            pts = []
            for i in range(9):
                q = i / 8
                base = Vector((out.x * 1.05, out.y * 0.95, td["z0"]))
                reach = out * (td["len"] * q) + Vector((0, 0, td["h"] * math.sin(q * math.pi * 0.62)))
                curl = side * (td["curl"] * q ** 2.2) + Vector((0, 0, -0.5 * q ** 3))
                wv = wave(t - q * 1.1, td["f"], td["ph"])
                sway = side * (0.55 * q ** 1.6 * wv) + out * (0.25 * q ** 2 * wave(t, td["f"] * 0.8, td["ph"] + 1.3))
                lift = Vector((0, 0, 0.9 * q ** 1.5 * (whip * 3.0 + 0.15 * wv)))
                pts.append(tuple(base + reach + curl + sway + lift))
            set_curve_points(td["ob"], pts)
        if self.foam:
            x, y, _ = st["pos"]
            for k, ob in enumerate(self.foam):
                grow = 1.55 * s + 0.6 * k + 1.2 * (1.0 - st["rise"]) * (0.4 + 0.6 * k)
                ob.location = (x, y, self.water_z + 0.02)
                ob.scale = (grow * (1 + 0.03 * wave(t, 0.5, k)), grow * 1.08, 0.25)
                ob.hide_render = st["rise"] <= 0.01 or (k == 1 and st["rise"] >= 0.999)
        return st


# ==========================================================================================================
# angler: a pale deep-sea leviathan with a lure (anglerfish x eel). The pose is pieces.pose(): analytic in t,
# so the camera, the checker and these meshes agree on every frame. On top of it, Spring1D follow-through
# drives what nothing aims at (dorsal / pectoral / hump fins, chin barbels, the stalk's middle, the esca's
# filaments, the eyes), stepped by the real dt between update() calls.
# ==========================================================================================================
def _ell(P, c, r):
    """Approximate signed distance to an axis-aligned ellipsoid, k0 (k0 - 1) / k1: exact zero set, smooth."""
    q = (P - c) / r
    k0 = np.sqrt((q * q).sum(-1))
    q = q / r
    return k0 * (k0 - 1.0) / np.maximum(np.sqrt((q * q).sum(-1)), 1e-9)


def _smin(a, b, k):
    """Polynomial smooth minimum: two solids merge with a fillet ~k wide (flesh, not CSG seams)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


class _Solid:
    """An organic solid as ONE signed-distance function: smooth-blended ellipsoids ("u" add, "s" carve) plus
    seeded low-frequency swells and fine wrinkles, so the skin is never a clean primitive. Meshed by marching
    rays out from an inside point (the shapes are star-shaped from there), which keeps clean quad topology."""

    def __init__(self, prims, seed=0, lumps=0.0):
        self.prims = [(op, np.array(c, float), np.array(r, float), k) for op, c, r, k in prims]
        rng = random.Random(seed)
        self.waves = []
        for i in range(14 if lumps else 0):
            d = np.array([rng.gauss(0.0, 1.0) for _ in range(3)])
            big = i < 8
            k = rng.uniform(1.6, 3.2) if big else rng.uniform(6.0, 11.0)
            self.waves.append((d / np.linalg.norm(d) * k, rng.uniform(0.0, 6.283),
                               lumps * rng.uniform(0.5, 1.0) * (1.0 if big else 0.22)))

    def __call__(self, P, union_only=False):
        d = None
        for op, c, r, k in self.prims:
            if union_only and op != "u":
                continue
            e = _ell(P, c, r)
            if d is None:
                d = e
            elif op == "u":
                d = _smin(d, e, k)
            else:
                d = -_smin(-d, e, k)                       # smooth max(d, -e): a carved, filleted pit
        for kv, ph, a in self.waves:
            d = d + a * np.sin(P @ kv + ph)
        return d

    def normal(self, P, h=0.004, union_only=False):
        P = np.atleast_2d(np.asarray(P, float))
        g = np.stack([self(P + e, union_only) - self(P - e, union_only) for e in np.eye(3) * h], -1)
        return g / np.maximum(np.linalg.norm(g, axis=-1, keepdims=True), 1e-9)

    def surface(self, center, dirs, rmax=7.0, steps=200, union_only=False):
        """First crossing of each ray center + r * dir (r in 0..rmax): coarse march, then bisection."""
        c = np.asarray(center, float)
        dirs = np.atleast_2d(np.asarray(dirs, float))
        dirs = dirs / np.linalg.norm(dirs, axis=1, keepdims=True)
        rs = np.linspace(0.02, rmax, steps)
        d = self((c + dirs[:, None, :] * rs[None, :, None]).reshape(-1, 3), union_only).reshape(len(dirs), steps)
        out = d > 0.0
        first = np.maximum(np.where(out.any(axis=1), out.argmax(axis=1), steps - 1), 1)
        lo, hi = rs[first - 1], rs[first]
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            inside = self(c + dirs * mid[:, None], union_only) < 0.0
            lo, hi = np.where(inside, mid, lo), np.where(inside, hi, mid)
        return c + dirs * (0.5 * (lo + hi))[:, None]


def _cube_sphere(cuts):
    """All-quad sphere (equi-angular cube map): no poles, so subdivision never pinches a crown or a chin."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    for v in bm.verts:
        v.co = Vector([math.tan(c * math.pi / 4.0) for c in v.co]).normalized()
    return bm


def _solid_obj(name, solid, center, cuts, mats, classify, col, parent, offset=(0.0, 0.0, 0.0)):
    """Mesh a _Solid: march the cube-sphere's directions onto it, give each face a material slot from
    classify(face centres) (mouth flesh, gills ...), then shift by -offset (e.g. to sit on a hinge)."""
    bm = _cube_sphere(cuts)
    pts = solid.surface(center, [v.co[:] for v in bm.verts])
    off = Vector(offset)
    for v, p in zip(bm.verts, pts):
        v.co = Vector(p) - off
    bm.faces.ensure_lookup_table()
    fc = np.array([f.calc_center_median()[:] for f in bm.faces]) + np.array(offset)
    for f, mi in zip(bm.faces, classify(fc)):
        f.material_index = int(mi)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    me.shade_smooth()
    return _link(bpy.data.objects.new(name, me), col, parent)


def _rodrigues(v, axis, ang):
    """Rotate vectors v (..., 3) about unit axis by ang (scalar or matching array), right-handed."""
    v = np.asarray(v, float)
    a = np.asarray(axis, float)
    c, s = np.cos(ang), np.sin(ang)
    c, s = np.asarray(c)[..., None], np.asarray(s)[..., None]
    return v * c + np.cross(a, v) * s + a * (v @ a)[..., None] * (1.0 - c)


def _frames(P, ref):
    """Tangent / normal / binormal along a polyline by projection transport from a fixed reference, so rings
    do not twist from frame to frame."""
    T = np.gradient(P, axis=0)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    n = np.cross(T[0], ref)
    if np.linalg.norm(n) < 1e-4:
        n = np.cross(T[0], (1.0, 0.0, 0.0))
    N = np.empty_like(P)
    for i in range(len(P)):
        n = n - T[i] * float(n @ T[i])
        n = n / max(float(np.linalg.norm(n)), 1e-9)
        N[i] = n
    return T, N, np.cross(T, N)


def _set_co(ob, co):
    me = ob.data
    me.vertices.foreach_set("co", np.asarray(co, dtype=np.float32).ravel())
    me.update()


class _Tubes:
    """Tapered tubes sharing ONE mesh with fixed topology, positions rewritten each frame: spines, the stalk,
    teeth, barbels, filaments. A tube of n points = n-1 rings of `sides` verts + a needle tip vertex; roots stay
    open (always buried in flesh). Point attribute "tv" runs 0 at the root -> 1 at the tip for the shaders."""

    def __init__(self, name, radii, sides, mats, col, parent=None, refs=None):
        self.radii = [np.asarray(r, float) for r in radii]
        self.sides = sides
        self.refs = refs or [(0.0, 0.0, 1.0)] * len(radii)
        faces, tv, base = [], [], 0
        for r in self.radii:
            nr = len(r)
            for i in range(nr - 1):
                for k in range(sides):
                    a, b = base + i * sides + k, base + i * sides + (k + 1) % sides
                    faces.append((a, b, b + sides, a + sides))
            tip = base + nr * sides
            for k in range(sides):
                faces.append((base + (nr - 1) * sides + k, base + (nr - 1) * sides + (k + 1) % sides, tip))
            tv += [i / nr for i in range(nr) for _ in range(sides)] + [1.0]
            base = tip + 1
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * base, [], faces)
        at = me.attributes.new("tv", "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(tv, dtype=np.float32))
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            me.materials.append(m)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.ang = np.linspace(0.0, 2.0 * math.pi, sides, endpoint=False)

    def coords(self, pts_list):
        out = []
        ca, sa = np.cos(self.ang)[None, :, None], np.sin(self.ang)[None, :, None]
        for P, r, ref in zip(pts_list, self.radii, self.refs):
            P = np.asarray(P, float)
            T, N, Bn = _frames(P, np.asarray(ref, float))
            ring = P[:-1, None, :] + r[:, None, None] * (ca * N[:-1, None, :] + sa * Bn[:-1, None, :])
            out += [ring.reshape(-1, 3), P[-1:]]
        return np.concatenate(out)

    def set(self, pts_list):
        _set_co(self.ob, self.coords(pts_list))


def _resample(P, n):
    """Catmull-Rom resample of a polyline to n points (a smooth stalk from the rig's 13 points)."""
    P = np.asarray(P, float)
    m = len(P) - 1
    u = np.linspace(0.0, m, n)
    i = np.minimum(np.floor(u).astype(int), m - 1)
    f = (u - i)[:, None]
    p0, p1 = P[np.maximum(i - 1, 0)], P[i]
    p2, p3 = P[i + 1], P[np.minimum(i + 2, m)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * f * f * f)


class _Membrane:
    """Fin membrane panels stretched between consecutive spines (one mesh, fixed topology). UV u = panel +
    across (spines sit on whole numbers), v = 0 at the body -> 1 at the free edge, for the vein / torn-edge
    shader. The free edge sags between spine tips (scalloped) and each panel billows a little."""

    def __init__(self, name, panels, rows, cols, mat, col, parent):
        self.p, self.r, self.c = panels, rows, cols
        idx = lambda p, r, c: (p * rows + r) * cols + c                     # noqa: E731
        faces, uvs = [], []
        for p in range(panels):
            for r in range(rows - 1):
                for c in range(cols - 1):
                    f = (idx(p, r, c), idx(p, r, c + 1), idx(p, r + 1, c + 1), idx(p, r + 1, c))
                    faces.append(f)
                    uvs += [(p + cc / (cols - 1), rr / (rows - 1))
                            for rr, cc in ((r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c))]
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * (panels * rows * cols), [], faces)
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.asarray(uvs, dtype=np.float32).ravel())
        me.materials.append(mat)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.f = np.linspace(0.0, 1.0, cols)
        self.s = np.linspace(0.0, 1.0, rows)

    @staticmethod
    def _along(P, s):
        """Points at fractions s (array) of a polyline's index range."""
        u = np.clip(s, 0.0, 1.0) * (len(P) - 1)
        i = np.minimum(np.floor(u).astype(int), len(P) - 2)
        f = (u - i)[..., None]
        return P[i] * (1.0 - f) + P[i + 1] * f

    def set(self, spines, sag=0.22, billow=0.05, phase=0.0):
        out = []
        sf = np.sin(math.pi * self.f)
        for p in range(self.p):
            A, B = np.asarray(spines[p], float), np.asarray(spines[p + 1], float)
            reach = 1.0 - sag * sf                                     # (cols,) scalloped free edge
            S = self.s[:, None] * reach[None, :]                       # (rows, cols)
            pa, pb = self._along(A, S), self._along(B, S)
            P = pa + (pb - pa) * self.f[None, :, None]
            nrm = np.cross(pb - pa, self._along(A, np.minimum(S + 0.05, 1.0)) - pa)
            nrm /= np.maximum(np.linalg.norm(nrm, axis=-1, keepdims=True), 1e-9)
            bil = billow * (sf[None, :] * np.sin(math.pi * 0.85 * self.s)[:, None]) * math.sin(phase + p * 1.3)
            out.append((P + nrm * bil[..., None]).reshape(-1, 3))
        _set_co(self.ob, np.concatenate(out))


def _follow(sp, target, dt):
    """Spring1D step for follow-through. dt comes from the real gap between update() calls: a first call, a
    jump back in time or a gap > 0.25 s starts the spring at rest on its target (render_shot then warms it up
    over the 3 s before a jump), and the same frame updated twice (dt == 0) HOLDS rather than snapping."""
    if sp.last_target is None or dt is None or dt < 0.0 or dt > 0.25:
        sp.reset(target)
        return sp.pos
    if dt == 0.0:
        return sp.pos
    return sp.step(target, dt)


# ------------------------------------------------------------------------------------------ angler shaders
def _val(nt, name, v=0.0):
    n = nt.nodes.new("ShaderNodeValue")
    n.name = name
    n.outputs[0].default_value = v
    return n.outputs[0]


def _xyz(nt, vec):
    n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(vec, n.inputs[0])
    return n.outputs["X"], n.outputs["Y"], n.outputs["Z"]


def _vec(nt, x, y, z):
    n = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _tnoise(nt, vec, scale, detail=4.0, rough=0.55, w=None):
    n = nt.nodes.new("ShaderNodeTexNoise")
    if w is not None:
        n.noise_dimensions = "4D"
        nt.links.new(w, n.inputs["W"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def _tvor(nt, vec, scale, feature="F1", w=None):
    n = nt.nodes.new("ShaderNodeTexVoronoi")
    n.feature = feature
    if w is not None:
        n.voronoi_dimensions = "4D"
        nt.links.new(w, n.inputs["W"])
    n.inputs["Scale"].default_value = scale
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Distance"]


def _lines(nt, fac, width):
    """Thin organic lines: where a 0..1 noise crosses 0.5 (veins, scars, rivulets)."""
    return _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", fac, 0.5)), 0.0, width, 1.0, 0.0)


def _attr(nt, name):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "GEOMETRY"
    a.attribute_name = name
    return a.outputs["Fac"]


def _ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB")
    cr = r.color_ramp
    while len(cr.elements) < len(stops):
        cr.elements.new(0.5)
    for el, (pos, col) in zip(cr.elements, stops):
        el.position, el.color = pos, rgba(col)
    nt.links.new(fac, r.inputs["Fac"])
    return r.outputs["Color"]


def _bump(nt, height, strength, dist):
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    nt.links.new(height, b.inputs["Height"])
    return b.outputs["Normal"]


def _sum(nt, *terms):
    """sum of (socket, weight) pairs."""
    acc = None
    for sock, w in terms:
        t = _math(nt, "MULTIPLY", sock, w)
        acc = t if acc is None else _math(nt, "ADD", acc, t)
    return acc


def angler_skin_material(name, pale="#c3c8c4", dark="#5d6870", vein="#34ffd0"):
    """Pale wet leviathan hide, five layers in object space (patterns ride the body): large mottled blotches,
    mid-scale variation, fine pores, pale raised scar streaks (+ three parallel propeller slashes on the left
    flank), a darker slimy tide band at the waterline, and a vein network that shows blue-violet under the skin
    and glows cyan-green in travelling pulses (VEIN_GLOW strength, VEIN_T time). Subsurface for fleshy
    thickness, a clear coat for the wet film; RUN / RUN_T add rivulets sheeting downward after it breaches."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    vt, vg = _val(nt, "VEIN_T"), _val(nt, "VEIN_GLOW")
    run, run_t = _val(nt, "RUN"), _val(nt, "RUN_T")
    mott = _maprange(nt, _tnoise(nt, co, 0.55, 4.0, 0.55), 0.47, 0.64)
    med = _tnoise(nt, co, 2.6, 6.0, 0.6)
    wm = nt.nodes.new("ShaderNodeMapping")                       # sagging horizontal skin folds
    wm.inputs["Scale"].default_value = (1.1, 1.1, 7.5)
    nt.links.new(co, wm.inputs["Vector"])
    folds = _tnoise(nt, wm.outputs["Vector"], 1.3, 3.0, 0.5)
    pores = _maprange(nt, _tvor(nt, co, 46.0), 0.0, 0.2, 1.0, 0.0)
    mp = nt.nodes.new("ShaderNodeMapping")                       # scars: streaks stretched along one slant
    mp.inputs["Rotation"].default_value = (0.35, 0.8, 0.5)
    mp.inputs["Scale"].default_value = (2.2, 0.5, 2.2)
    nt.links.new(co, mp.inputs["Vector"])
    scars = _math(nt, "MULTIPLY", _lines(nt, _tnoise(nt, mp.outputs["Vector"], 1.4, 2.0), 0.025),
                  _maprange(nt, _tnoise(nt, co, 0.9, 2.0), 0.52, 0.6))
    cy, cz, ca, sa = -0.1, 2.35, math.cos(0.7), math.sin(0.7)      # propeller slashes, left flank
    dy, dz = _math(nt, "SUBTRACT", Y, cy), _math(nt, "SUBTRACT", Z, cz)
    along = _math(nt, "ADD", _math(nt, "MULTIPLY", dy, ca), _math(nt, "MULTIPLY", dz, sa))
    across = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", dz, ca), _math(nt, "MULTIPLY", dy, sa))
    stripe = _lines(nt, _math(nt, "FRACT", _math(nt, "ADD", _math(nt, "MULTIPLY", across, 3.3), 0.5)), 0.09)
    slash = _math(nt, "MULTIPLY", stripe, _maprange(nt, _math(nt, "ABSOLUTE", across), 0.42, 0.5, 1.0, 0.0))
    slash = _math(nt, "MULTIPLY", slash, _maprange(nt, _math(nt, "ABSOLUTE", along), 0.55, 1.0, 1.0, 0.0))
    slash = _math(nt, "MULTIPLY", slash, _maprange(nt, X, -0.6, -1.0))
    scar_all = _math(nt, "MAXIMUM", scars, slash)
    vn = _tnoise(nt, co, 1.5, 7.0, 0.62)
    veins = _math(nt, "MULTIPLY", _lines(nt, vn, 0.014), _maprange(nt, _tnoise(nt, co, 0.75, 3.0), 0.55, 0.66))
    tide = _maprange(nt, Z, 0.75, 0.05)
    tide = _math(nt, "SUBTRACT", 1.0, tide)
    rc = nt.nodes.new("ShaderNodeMapping")                       # rivulets: scroll the sample point up
    rc.inputs["Scale"].default_value = (7.0, 7.0, 0.9)
    nt.links.new(co, rc.inputs["Vector"])
    nt.links.new(_vec(nt, 0.0, 0.0, _math(nt, "MULTIPLY", run_t, 0.9)), rc.inputs["Location"])
    streak = _math(nt, "MULTIPLY", _lines(nt, _tnoise(nt, rc.outputs["Vector"], 1.0, 3.0), 0.05), run)
    c = _mix(nt, mott, rgba(pale), rgba(dark))
    c = _mix(nt, _math(nt, "MULTIPLY", med, 0.3), c, rgba("#6c767c"))
    c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, folds, 0.35, 0.65), 0.25), c, rgba("#4a5258"))
    c = _mix(nt, _math(nt, "MULTIPLY", tide, 0.8), c, rgba("#233128"))
    c = _mix(nt, _math(nt, "MULTIPLY", pores, 0.5), c, rgba("#1b2024"))
    c = _mix(nt, _math(nt, "MULTIPLY", veins, 0.45), c, rgba("#4a5682"))
    c = _mix(nt, _math(nt, "MULTIPLY", streak, 0.4), c, rgba("#20282c"))
    c = _mix(nt, scar_all, c, rgba("#d6c8bf"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    rough = _sum(nt, (scar_all, 0.3), (tide, 0.25), (pores, 0.12), (streak, -0.3), (med, 0.15))
    nt.links.new(_math(nt, "ADD", rough, 0.36, clamp=True), bsdf.inputs["Roughness"])
    coat = _sum(nt, (scar_all, -0.5), (tide, -0.2), (streak, 0.4))
    nt.links.new(_math(nt, "ADD", coat, 0.55, clamp=True), bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.12
    bsdf.inputs["Subsurface Weight"].default_value = 0.2
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.42, 0.3)
    bsdf.inputs["Subsurface Scale"].default_value = 0.06
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    h = _sum(nt, (med, 0.5), (mott, 0.3), (folds, 0.8), (pores, -0.35), (scar_all, 0.7), (veins, 0.25), (streak, 0.25))
    nt.links.new(_bump(nt, h, 0.38, 0.03), bsdf.inputs["Normal"])
    ph = _sum(nt, (Z, 3.2), (vt, -2.4), (vn, 5.0))
    pulse = _math(nt, "POWER", _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", ph), 0.5), 0.5), 3.0)
    head = _maprange(nt, Z, 1.6, 2.4)                             # the network lights up on the head only
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", veins, head), vg),
               _math(nt, "ADD", _math(nt, "MULTIPLY", pulse, 0.8), 0.2))
    bsdf.inputs["Emission Color"].default_value = rgba(vein)
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    return m


def angler_mouth_material(name):
    """Inside the maw (and the gill slits): wet wine-dark flesh with palate ridges, and a bioluminescent
    gullet: photophore dots plus a glow that deepens toward the throat. MAW_GLOW drives it."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    mg = _val(nt, "MAW_GLOW")
    w = nt.nodes.new("ShaderNodeTexWave")
    w.wave_type = "BANDS"
    w.bands_direction = "Y"
    w.inputs["Scale"].default_value = 2.4
    w.inputs["Distortion"].default_value = 5.0
    nt.links.new(co, w.inputs["Vector"])
    ridge = w.outputs["Fac"]
    n = _tnoise(nt, co, 3.0, 5.0)
    c = _mix(nt, n, rgba("#1f060b"), rgba("#4d1624"))
    c = _mix(nt, _math(nt, "MULTIPLY", ridge, 0.6), c, rgba("#0d0204"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.2
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    bsdf.inputs["Subsurface Weight"].default_value = 0.3
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.12)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    nt.links.new(_bump(nt, _sum(nt, (ridge, 0.6), (n, 0.4)), 0.4, 0.03), bsdf.inputs["Normal"])
    dots = _maprange(nt, _tvor(nt, co, 11.0), 0.02, 0.07, 1.0, 0.0)
    deep = _math(nt, "POWER", _maprange(nt, Y, 1.0, 0.0), 2.0)
    em = _math(nt, "MULTIPLY", mg, _sum(nt, (dots, 0.9), (deep, 0.5)))
    bsdf.inputs["Emission Color"].default_value = rgba("#3cffa8")
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    return m


def angler_bone_material(name, stops, rough=0.28, sss=0.3, coat=0.6, glow=None):
    """Teeth, spines, filaments: a colour ramp along the tube's "tv" (gum -> ivory -> translucent / dark tip),
    subsurface so thin tips glow in backlight, a wet coat. glow=(hex, VALUE_NODE, gain, power) lights the tips."""
    m, nt, bsdf = _new_mat(name)
    tv = _attr(nt, "tv")
    nt.links.new(_ramp(nt, tv, stops), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.8, 0.5)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    nt.links.new(_bump(nt, _tnoise(nt, co, 30.0, 3.0), 0.15, 0.01), bsdf.inputs["Normal"])
    if glow:
        col, node, gain, pw = glow
        g = _val(nt, node)
        bsdf.inputs["Emission Color"].default_value = rgba(col)
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", tv, pw), _math(nt, "MULTIPLY", g, gain)),
                     bsdf.inputs["Emission Strength"])
    return m


def angler_stalk_material(name):
    """The illicium: pale translucent flesh ringed like a fishing rod, with the esca's light bleeding back up
    the last part of the stalk (LURE_GLOW x tv^7)."""
    m, nt, bsdf = _new_mat(name)
    tv = _attr(nt, "tv")
    rings = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", _math(nt, "MULTIPLY", tv, 2 * math.pi * 16)), 0.5), 0.5)
    rings = _math(nt, "POWER", rings, 4.0)
    c = _mix(nt, tv, rgba("#5d6669"), rgba("#a6aeab"))
    c = _mix(nt, _math(nt, "MULTIPLY", rings, 0.5), c, rgba("#2d3436"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.3
    bsdf.inputs["Coat Weight"].default_value = 0.8
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    bsdf.inputs["Subsurface Weight"].default_value = 0.45
    bsdf.inputs["Subsurface Radius"].default_value = (0.6, 1.0, 0.9)
    bsdf.inputs["Subsurface Scale"].default_value = 0.03
    nt.links.new(_bump(nt, rings, 0.3, 0.01), bsdf.inputs["Normal"])
    g = _val(nt, "LURE_GLOW")
    bsdf.inputs["Emission Color"].default_value = rgba("#3cffd2")
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", tv, 7.0), _math(nt, "MULTIPLY", g, 0.22)),
                 bsdf.inputs["Emission Strength"])
    return m


def angler_bulb_material(name):
    """The esca: a wet glassy bulb lit from inside: white-cyan where it faces you, green at the rim, crossed by
    dark veins and dimmer blotches. LURE_GLOW scales it (the ignition flicker and the pulse come from there)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    core = _math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"])
    veins = _lines(nt, _tnoise(nt, co, 3.5, 6.0, 0.6), 0.04)
    blot = _maprange(nt, _tnoise(nt, co, 2.0, 3.0), 0.35, 0.7, 0.55, 1.0)
    g = _val(nt, "LURE_GLOW")
    nt.links.new(_mix(nt, core, rgba("#14b88e"), rgba("#d4fff6")), bsdf.inputs["Emission Color"])
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", g, blot), _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", veins, 0.8)))
    nt.links.new(_math(nt, "MULTIPLY", em, _math(nt, "ADD", _math(nt, "MULTIPLY", core, 0.7), 0.3)),
                 bsdf.inputs["Emission Strength"])
    nt.links.new(_mix(nt, veins, rgba("#16302b"), rgba("#050a09")), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Subsurface Weight"].default_value = 0.5
    bsdf.inputs["Subsurface Scale"].default_value = 0.03
    return m


def angler_eye_material(name):
    """Small milky dead-fish eye on a unit sphere looking along +Y: cataract-white with a ghost of a grey pupil
    underneath, subsurface, a mirror-wet coat that catches the lure, and a faint glow so it reads at night."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    r = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Z, Z)))
    front = _math(nt, "GREATER_THAN", Y, 0.0)
    pupil = _math(nt, "MULTIPLY", _maprange(nt, r, 0.05, 0.38, 1.0, 0.0), front)
    cloud = _tnoise(nt, co, 5.0, 5.0)
    c = _mix(nt, _math(nt, "MULTIPLY", cloud, 0.35), rgba("#dfe6e6"), rgba("#aab8bf"))
    c = _mix(nt, _math(nt, "MULTIPLY", pupil, 0.4), c, rgba("#7a8792"))
    c = _mix(nt, _maprange(nt, Y, -0.45, -0.8), c, rgba("#3a2a2c"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.2
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.01
    bsdf.inputs["Subsurface Weight"].default_value = 0.6
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    bsdf.inputs["Emission Color"].default_value = rgba("#cfeeff")
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, pupil), 0.12), bsdf.inputs["Emission Strength"])
    return m


def angler_membrane_material(name):
    """Translucent fin membrane: Principled (subsurface, wet coat) mixed with a Translucent BSDF so the cold
    rim light behind glows THROUGH it; branching veins, ray-thickening near the spines, a torn, ragged free
    edge and a few holes (alpha), and a row of photophores along the edge (MEMB_GLOW)."""
    m, nt, bsdf = _new_mat(name)
    uv = nt.nodes.new("ShaderNodeTexCoord").outputs["UV"]
    U, V, _ = _xyz(nt, uv)
    fu = _math(nt, "FRACT", U)
    near = _maprange(nt, _math(nt, "MINIMUM", fu, _math(nt, "SUBTRACT", 1.0, fu)), 0.0, 0.1, 1.0, 0.0)
    vv = _vec(nt, _math(nt, "MULTIPLY", U, 3.5), _math(nt, "MULTIPLY", V, 1.4), _math(nt, "MULTIPLY", U, 0.3))
    veins = _lines(nt, _tnoise(nt, vv, 2.5, 6.0, 0.6), 0.03)
    edge = _math(nt, "SUBTRACT", 0.93, _math(nt, "MULTIPLY", _tnoise(nt, _vec(nt, _math(nt, "MULTIPLY", U, 6.0), 0.0, 0.0), 3.0, 4.0), 0.22))
    alpha = _maprange(nt, _math(nt, "SUBTRACT", V, edge), -0.03, 0.0, 1.0, 0.0)
    hv = _vec(nt, _math(nt, "MULTIPLY", U, 5.0), _math(nt, "MULTIPLY", V, 3.0), 0.0)
    hole = _math(nt, "MULTIPLY", _maprange(nt, _tvor(nt, hv, 1.0), 0.1, 0.16, 1.0, 0.0),
                 _maprange(nt, _tnoise(nt, hv, 0.9, 2.0), 0.6, 0.64))
    alpha = _math(nt, "MULTIPLY", alpha, _math(nt, "SUBTRACT", 1.0, hole))
    c = _mix(nt, _math(nt, "MULTIPLY", veins, 0.7), rgba("#9a8e95"), rgba("#55343f"))
    c = _mix(nt, near, c, rgba("#b9ada1"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Coat Weight"].default_value = 0.5
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    g = _val(nt, "MEMB_GLOW")
    band = _math(nt, "MULTIPLY", _maprange(nt, _math(nt, "SUBTRACT", V, edge), -0.16, -0.08),
                 _maprange(nt, _math(nt, "SUBTRACT", V, edge), -0.05, -0.03, 1.0, 0.0))
    dots = _lines(nt, _math(nt, "FRACT", _math(nt, "MULTIPLY", U, 6.0)), 0.14)
    bsdf.inputs["Emission Color"].default_value = rgba("#3dffd5")
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", band, dots), g), bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, _sum(nt, (veins, 0.6), (near, 0.5)), 0.3, 0.01), bsdf.inputs["Normal"])
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(_mix(nt, _math(nt, "MULTIPLY", veins, 0.6), rgba("#d9a2ad"), rgba("#6a2a38")), tr.inputs["Color"])
    out = nt.nodes["Material Output"] if "Material Output" in nt.nodes else [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.45
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    cut = nt.nodes.new("ShaderNodeMixShader")
    tp = nt.nodes.new("ShaderNodeBsdfTransparent")
    nt.links.new(alpha, cut.inputs[0])
    nt.links.new(tp.outputs[0], cut.inputs[1])
    nt.links.new(mix.outputs[0], cut.inputs[2])
    nt.links.new(cut.outputs[0], out.inputs["Surface"])
    return m


def angler_plate_material(name):
    """Bony scutes: pitted pale bone, rough, barely wet."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    pits = _maprange(nt, _tvor(nt, co, 16.0), 0.0, 0.25, 1.0, 0.0)
    n = _tnoise(nt, co, 6.0, 6.0)
    c = _mix(nt, n, rgba("#b3ab9a"), rgba("#6f6a60"))
    c = _mix(nt, _math(nt, "MULTIPLY", pits, 0.8), c, rgba("#2a2724"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.58
    bsdf.inputs["Coat Weight"].default_value = 0.3
    bsdf.inputs["Coat Roughness"].default_value = 0.1
    nt.links.new(_bump(nt, _sum(nt, (pits, -0.6), (n, 0.4)), 0.5, 0.02), bsdf.inputs["Normal"])
    return m


def angler_barnacle_material(name):
    """Chalky ridged barnacle shell."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    w = nt.nodes.new("ShaderNodeTexWave")
    w.wave_type = "RINGS"
    w.inputs["Scale"].default_value = 14.0
    w.inputs["Distortion"].default_value = 3.0
    nt.links.new(co, w.inputs["Vector"])
    n = _tnoise(nt, co, 9.0, 5.0)
    c = _mix(nt, _math(nt, "MULTIPLY", w.outputs["Fac"], 0.5), rgba("#c9c4b6"), rgba("#7b776c"))
    c = _mix(nt, _math(nt, "MULTIPLY", n, 0.4), c, rgba("#4d5a4a"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.7
    nt.links.new(_bump(nt, _sum(nt, (w.outputs["Fac"], 0.5), (n, 0.5)), 0.5, 0.01), bsdf.inputs["Normal"])
    return m


def _fx_material(name, color, rough, alpha_fn, blended=True):
    """Water effects: alpha = Object Info alpha (set per object per frame) x a procedural mask."""
    m, nt, bsdf = _new_mat(name)
    if blended and hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"                     # soft see-through, no dither noise
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = rough
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    nt.links.new(_math(nt, "MULTIPLY", oi.outputs["Alpha"], alpha_fn(nt, co, bsdf)), bsdf.inputs["Alpha"])
    return m


def _foam_mask(nt, co, bsdf):
    """Foam lace in an annulus (object space, radius 0.5..1): churning cells + streaks, fading out."""
    X, Y, _ = _xyz(nt, co)
    rad = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Y, Y)))
    ft = _val(nt, "FOAM_T")
    lace = _maprange(nt, _tvor(nt, _math_vec_scale(nt, co, 6.0), 1.0, "DISTANCE_TO_EDGE", w=_math(nt, "MULTIPLY", ft, 0.5)), 0.0, 0.07, 1.0, 0.0)
    churn = _maprange(nt, _tnoise(nt, co, 3.5, 4.0, 0.6, w=_math(nt, "MULTIPLY", ft, 0.7)), 0.42, 0.68)
    ring = _math(nt, "MULTIPLY", _maprange(nt, rad, 0.5, 0.66), _maprange(nt, rad, 0.72, 1.0, 1.0, 0.0))
    return _math(nt, "MULTIPLY", ring, _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", lace, 0.9), _math(nt, "MULTIPLY", churn, 0.55)))


def _ripple_mask(nt, co, bsdf):
    """A soft crest ring (annulus radius 0.9..1) that also bends the normal like a swell."""
    X, Y, _ = _xyz(nt, co)
    rad = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Y, Y)))
    prof = _math(nt, "SINE", _math(nt, "MULTIPLY", _maprange(nt, rad, 0.9, 1.0), math.pi))
    nt.links.new(_bump(nt, prof, 0.8, 0.05), bsdf.inputs["Normal"])
    brk = _maprange(nt, _tnoise(nt, co, 5.0, 3.0), 0.42, 0.62)                 # broken crests, not a hoop
    return _math(nt, "MULTIPLY", prof, brk)


def _drop_mask(nt, co, bsdf):
    return _math(nt, "ADD", 0.0, 0.85)


def _math_vec_scale(nt, vec, s):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "SCALE"
    nt.links.new(vec, n.inputs[0])
    n.inputs["Scale"].default_value = s
    return n.outputs["Vector"]


# ---------------------------------------------------------------------------------------- angler anatomy
# Scale-1 local metres, origin at the waterline centre, +y = the face. (op, centre, radii, blend k)
ANGLER_EYE = pieces.KINDS["angler"]["anchors"]["eye"]
ANGLER_MOUTH = ((0.0, 1.45, 1.65), (1.42, 1.15, 0.72))         # the carved maw: almost the whole face wide
ANGLER_TROUGH = ((0.0, 0.9, 1.95), (1.42, 1.3, 0.42))          # the lower jaw's scooped floor
ANGLER_BODY = [
    ("u", (0.0, 0.1, 2.35), (1.65, 1.55, 1.65), 0.0),          # head
    ("u", (0.0, 0.35, 3.05), (1.35, 1.2, 0.95), 0.45),         # cranium, sloping forehead
    ("u", (0.0, -0.5, 0.35), (2.3, 1.9, 1.4), 0.6),            # shoulders, flaring into the water
    ("u", (0.0, -1.1, 1.7), (1.35, 1.5, 1.9), 0.5),            # nape and back
    ("u", (0.0, -0.8, -1.35), (2.15, 2.3, 1.4), 0.6),          # the trunk under water
    ("u", (1.32, 0.35, 2.0), (0.6, 0.85, 0.75), 0.35),         # cheeks
    ("u", (-1.32, 0.35, 2.0), (0.6, 0.85, 0.75), 0.35),
    ("u", (0.85, 0.95, 3.18), (0.55, 0.42, 0.2), 0.22),        # brow ridges over the eyes
    ("u", (-0.85, 0.95, 3.18), (0.55, 0.42, 0.2), 0.22),
    ("u", (0.0, 0.85, 3.55), (0.25, 0.55, 0.3), 0.2),          # the ridge the lure grows from
    ("u", (0.0, 0.9, 2.35), (1.55, 1.05, 0.38), 0.3),          # snout / overhanging upper jaw
    ("u", (0.0, -0.85, 2.85), (0.28, 1.35, 1.35), 0.25),       # dorsal keel the spines root in
    ("s", ANGLER_MOUTH[0], ANGLER_MOUTH[1], 0.12),
    ("s", ANGLER_EYE, (0.15, 0.15, 0.15), 0.05),               # eye sockets
    ("s", (-ANGLER_EYE[0], ANGLER_EYE[1], ANGLER_EYE[2]), (0.15, 0.15, 0.15), 0.05),
]
ANGLER_JAW = [
    ("u", (0.0, 0.75, 1.32), (1.68, 1.55, 0.44), 0.0),         # the mandible slab, wider than the head
    ("u", (0.0, 1.9, 1.35), (0.95, 0.5, 0.45), 0.3),           # jutting chin: the underbite
    ("u", (1.3, 0.1, 1.25), (0.55, 0.95, 0.5), 0.3),           # jowls
    ("u", (-1.3, 0.1, 1.25), (0.55, 0.95, 0.5), 0.3),
] + [("u", (1.5 * math.sin(a), 0.78 + 1.42 * math.cos(a), 1.66), (0.22, 0.2, 0.13), 0.1)     # bony knobs
       for a in np.radians(np.linspace(-84.0, 84.0, 11))] + [
    ("s", ANGLER_TROUGH[0], ANGLER_TROUGH[1], 0.1),
]
BODY_C = (0.0, -0.25, 1.5)          # ray origin for meshing the body (it is star-shaped from here)
JAW_C = (0.0, 0.6, 1.15)


def _frame(n, hint):
    """Orthonormal (side, along, normal) with `normal` exact and `along` as close to hint as possible."""
    n = np.asarray(n, float) / np.linalg.norm(n)
    a = np.asarray(hint, float) - n * float(np.dot(hint, n))
    if np.linalg.norm(a) < 1e-6:
        a = np.cross(n, (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    return np.cross(a, n), a, n


def _mat4(p, side, along, n, scale):
    from mathutils import Matrix
    m = Matrix((tuple(side), tuple(along), tuple(n))).transposed().to_4x4()
    return Matrix.Translation(Vector(p)) @ m @ Matrix.Diagonal((*scale, 1.0))


def _barnacle(bm, M, seg, rng):
    """A barnacle volcano into bm: buried base ring, ridged cone, rim lip, then a dark crater (slot 1)."""
    rings = [(1.0, -0.3, 0), (0.82, 0.55, 0), (0.55, 1.0, 0), (0.42, 0.92, 1), (0.2, 0.35, 1)]
    vs = []
    for rr, zz, _ in rings:
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            j = 1.0 + 0.12 * math.sin(a * 3 + rng.uniform(0, 6.3)) if zz > 0 else 1.0
            ring.append(bm.verts.new(M @ Vector((rr * j * math.cos(a), rr * j * math.sin(a), zz))))
        vs.append(ring)
    centre = bm.verts.new(M @ Vector((0.0, 0.0, 0.3)))
    for i in range(len(rings) - 1):
        for k in range(seg):
            f = bm.faces.new((vs[i][k], vs[i][(k + 1) % seg], vs[i + 1][(k + 1) % seg], vs[i + 1][k]))
            f.material_index = rings[i + 1][2] if i >= 2 else 0
    for k in range(seg):
        bm.faces.new((vs[-1][k], vs[-1][(k + 1) % seg], centre)).material_index = 1


class Angler(HeroPiece):
    """A pale deep-sea leviathan with a lure (see pieces.py for the entry keys and the analytic rig).
    Body and jaw are signed-distance solids (smooth-blended ellipsoids + seeded swells) meshed onto all-quad
    spheres and subdivided; needle teeth (two upper rows, one lower), a veined translucent dorsal fin between
    raked spines, pectoral fans at the waterline, a finned eel hump behind, bony scutes, barnacle clusters,
    chin barbels, small milky eyes that drift toward the lens, and the illicium: a ringed stalk from the
    forehead carrying a glowing esca with trailing filaments. Lights: a cold rim that appears only once the
    body is out, a point light in the esca, a green glow in the gullet. Foam, ripple rings and splash stay on
    the water in world space and react to the rise and the lunge."""

    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = entry.get("id", "angler")
        rng = random.Random(entry.get("seed", 23))
        self.pid, self.parts, self.fx = pid, [], []
        self.skin = angler_skin_material("%s_skin" % pid)
        self.mouth = angler_mouth_material("%s_mouth" % pid)
        self.membrane = angler_membrane_material("%s_membrane" % pid)
        self.tooth = angler_bone_material("%s_tooth" % pid, ((0.0, "#3b1d22"), (0.2, "#c9bd9c"), (0.75, "#e6dfca"),
                                                              (1.0, "#f4f6ee")), rough=0.22, sss=0.45)
        self.spine = angler_bone_material("%s_spine" % pid, ((0.0, "#7d776d"), (0.55, "#b8b09d"), (0.85, "#5a4f4a"),
                                                              (1.0, "#14100f")), rough=0.35, sss=0.3)
        self.plate = angler_plate_material("%s_plate" % pid)
        self.shell = angler_barnacle_material("%s_barnacle" % pid)
        self.stalk_mat = angler_stalk_material("%s_stalk" % pid)
        self.bulb_mat = angler_bulb_material("%s_esca" % pid)
        self.fil_mat = angler_bone_material("%s_filament" % pid, ((0.0, "#8b9493"), (1.0, "#d8fff4")), rough=0.3,
                                            sss=0.5, glow=("#3cffd2", "LURE_GLOW", 0.5, 3.0))
        self.barbel_mat = angler_bone_material("%s_barbel" % pid, ((0.0, "#5b6567"), (0.7, "#8f9a99"), (1.0, "#c9fff0")),
                                               rough=0.3, sss=0.4, coat=0.8, glow=("#3cffd2", "VEIN_GLOW", 1.4, 6.0))
        self.eye_mat = angler_eye_material("%s_eye" % pid)
        # ---- body: gill slits are carved where the union's flank actually is
        union = _Solid([p for p in ANGLER_BODY if p[0] == "u"])
        prims = list(ANGLER_BODY)
        self.gills = []
        for side in (1.0, -1.0):
            for k in range(3):
                y, z = -0.32 - 0.27 * k, 1.42 - 0.05 * k
                x = union.surface((0.0, y, z), [(side, 0.0, 0.0)])[0][0]
                prims.append(("s", (x + 0.03 * side, y, z), (0.11, 0.045, 0.36 - 0.04 * k), 0.03))
                self.gills.append((x, y, z))
        self.solid = _Solid(prims, seed=entry.get("seed", 23), lumps=0.016)

        def body_slots(fc):
            m = (_ell(fc, np.array(ANGLER_MOUTH[0]), np.array(ANGLER_MOUTH[1])) < 0.07)
            for _, c, r, _k in prims[len(ANGLER_BODY):]:
                m |= _ell(fc, np.array(c), np.array(r)) < 0.03
            return m.astype(int)

        self.body = _solid_obj("%s_body" % pid, self.solid, BODY_C, 34, [self.skin, self.mouth], body_slots, col, self.root)
        self._subsurf(self.body, 1, 2)
        # ---- lower jaw on its hinge
        hinge = pieces.ANGLER["hinge"]
        self.jaw = _link(bpy.data.objects.new("%s_jaw_pivot" % pid, None), col, self.root)
        self.jaw.location = hinge
        self.jaw_solid = _Solid(ANGLER_JAW, seed=entry.get("seed", 23) + 1, lumps=0.012)
        trough = (np.array(ANGLER_TROUGH[0]), np.array(ANGLER_TROUGH[1]))
        self.jaw_ob = _solid_obj("%s_jaw" % pid, self.jaw_solid, JAW_C, 24, [self.skin, self.mouth],
                                 lambda fc: (_ell(fc, *trough) < 0.06).astype(int), col, self.jaw, offset=hinge)
        self._subsurf(self.jaw_ob, 1, 2)
        self._build_teeth(pid, rng, col)
        self._build_eyes(pid, col)
        self._build_dorsal(pid, rng, col)
        self._build_pectorals(pid, rng, col)
        self._build_hump(pid, rng, col)
        self._build_plates(pid, rng, col)
        self._build_barnacles(pid, rng, col)
        self._build_lure(pid, rng, col)
        self._build_barbels(pid, rng, col)
        self._build_lights(pid, col)
        self._build_water(pid, rng, col)
        for ob in self.parts:
            ob["angler_part"] = True

    # ------------------------------------------------------------------------------------------ helpers
    def _subsurf(self, ob, view, render):
        sub = ob.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = view, render
        if ob not in self.parts:
            self.parts.append(ob)
        return ob

    def _add(self, ob):
        self.parts.append(ob)
        return ob

    def _surf(self, dirs, union_only=False):
        """Points + normals where rays from BODY_C meet the body (attachments sit on the real skin)."""
        p = self.solid.surface(BODY_C, dirs, union_only=union_only)
        return p, self.solid.normal(p, union_only=union_only)

    # ------------------------------------------------------------------------------------------- teeth
    def _rim(self, solid, ell, a_list, e_from, e_to):
        """Where the carving ellipsoid's surface leaves the solid: the lip edge, scanned per azimuth."""
        c, r = np.array(ell[0]), np.array(ell[1])
        out = []
        for a in a_list:
            es = np.radians(np.linspace(e_from, e_to, 90))
            P = c + r * np.stack([np.sin(a) * np.cos(es), np.cos(a) * np.cos(es), np.sin(es)], -1)
            ins = solid(P, union_only=True) < 0.0
            k = np.argmax(~ins) if ins[0] and (~ins).any() else -1
            out.append(P[k] if k > 0 else None)
        return out

    def _build_teeth(self, pid, rng, col):
        """Needle teeth, ~80: an upper outer row hanging from the lip edge (two pairs of long fangs), a short
        inner palate row raking back, and the underbite's lower rows splaying up and out in front of the snout,
        their tips hooked back toward the throat. Roots sit just inside the gum line."""
        def fang(deg, at, w):
            return math.exp(-((abs(deg) - at) / w) ** 2)

        up, low = [], []                                    # (root, direction, length, base radius, hook)
        az = np.radians(np.linspace(-80, 80, 31))
        for a, p in zip(az, self._rim(self.solid, ANGLER_MOUTH, az, 80.0, -25.0)):
            if p is None:
                continue
            dg, front = math.degrees(a), math.cos(a) ** 4
            ln = (0.28 + 0.42 * front) * rng.uniform(0.75, 1.15) + 0.3 * fang(dg, 13.0, 4.0) + 0.18 * fang(dg, 38.0, 4.0)
            inward = np.array((-math.sin(a), -math.cos(a), 0.0))
            up.append((p + np.array((0.0, 0.0, 0.07)) + inward * 0.04, np.array((math.sin(a) * 0.12, math.cos(a) * 0.1, -1.0)),
                       ln, 0.04 + 0.035 * front, inward * rng.uniform(0.08, 0.2)))
        az = np.radians(np.linspace(-56, 56, 14))
        for a, p in zip(az, self._rim(self.solid, ANGLER_MOUTH, az, 80.0, -25.0)):
            if p is None:
                continue
            inward = np.array((-math.sin(a), -math.cos(a), 0.0))
            up.append((p + inward * 0.24 + np.array((0.0, 0.0, 0.1)), np.array((-math.sin(a) * 0.1, -0.5, -1.0)),
                       rng.uniform(0.22, 0.4), 0.032, inward * 0.1))
        h = np.array(pieces.ANGLER["hinge"])
        az = np.radians(np.linspace(-76, 76, 27))
        for a, p in zip(az, self._rim(self.jaw_solid, ANGLER_TROUGH, az, -80.0, 30.0)):
            if p is None:
                continue
            dg, front = math.degrees(a), math.cos(a) ** 4
            ln = (0.34 + 0.55 * front) * rng.uniform(0.75, 1.15) + 0.32 * fang(dg, 17.0, 5.0)
            inward = np.array((-math.sin(a), -math.cos(a), 0.0))
            low.append((p - h - inward * 0.03 - np.array((0.0, 0.0, 0.07)), np.array((math.sin(a) * 0.35, math.cos(a) * 0.42, 1.0)),
                        ln, 0.048 + 0.04 * front, inward * rng.uniform(0.18, 0.32)))
        az = np.radians(np.linspace(-46, 46, 10))
        for a, p in zip(az, self._rim(self.jaw_solid, ANGLER_TROUGH, az, -80.0, 30.0)):
            if p is None:
                continue
            inward = np.array((-math.sin(a), -math.cos(a), 0.0))
            low.append((p - h + inward * 0.22 - np.array((0.0, 0.0, 0.05)), np.array((-math.sin(a) * 0.1, -0.35, 1.0)),
                        rng.uniform(0.22, 0.38), 0.034, inward * 0.1))
        self.upper_teeth = self._teeth_tubes("%s_teeth_up" % pid, up, rng, col, self.root)
        self.lower_teeth = self._teeth_tubes("%s_teeth_low" % pid, low, rng, col, self.jaw)

    def _teeth_tubes(self, name, specs, rng, col, parent):
        n = 8
        radii, pts = [], []
        q = np.linspace(0.0, 1.0, n)
        for root, d, ln, rb, hook in specs:
            d = d / np.linalg.norm(d)
            side = np.cross(d, (0.0, 0.0, 1.0))
            side = side / max(1e-6, np.linalg.norm(side))
            wob = side * rng.uniform(-0.12, 0.12)                    # every needle leans its own way
            P = root - d * 0.07 + np.outer(q, d) * (ln + 0.07) + np.outer(q * q, hook + wob) * ln
            pts.append(P)
            radii.append(rb * (1.0 - np.linspace(0.0, 1.0, n - 1) ** 0.7 * 0.92))
        tubes = _Tubes(name, radii, 7, self.tooth, col, parent)
        tubes.set(pts)
        return self._add(tubes.ob)

    # -------------------------------------------------------------------------------------------- eyes
    def _build_eyes(self, pid, col):
        self.eyes = []
        for k, sx in enumerate((1.0, -1.0)):
            pv = _link(bpy.data.objects.new("%s_eye%d" % (pid, k), None), col, self.root)
            pv.location = (ANGLER_EYE[0] * sx, ANGLER_EYE[1], ANGLER_EYE[2])
            pv.rotation_euler = (0.0, 0.0, -0.5 * sx)           # looks forward-out, like a fish
            ball = _mesh_obj("%s_eyeball%d" % (pid, k), _sphere_bm(28, 16), self.eye_mat, col, pv)
            ball.scale = (0.12, 0.12, 0.12)
            self.eyes.append({"pivot": pv, "ball": self._add(ball), "side": sx,
                              "yaw": Spring1D(18.0, 6.0), "pitch": Spring1D(18.0, 6.0)})

    # ------------------------------------------------------------------------------------------ dorsal
    def _build_dorsal(self, pid, rng, col):
        """A tall crest from the crown down the nape: near-vertical needles so it stands clear of the dome
        from the front (backlit by the rim it is the silhouette's crown), raking back more toward the tail."""
        n = 10
        psi = np.radians(np.linspace(-6.0, 84.0, n))
        roots, nrm = self._surf(np.stack([np.zeros(n), -np.sin(psi), np.cos(psi)], -1))
        lens = np.array([1.5, 1.95, 2.1, 2.0, 1.8, 1.55, 1.3, 1.05, 0.8, 0.55]) * np.array([rng.uniform(0.93, 1.07) for _ in range(n)])
        self.dorsal = []
        for j in range(n):
            up = nrm[j] + np.array((0.0, 0.0, 1.6))
            self.dorsal.append({"root": roots[j] - nrm[j] * 0.06, "dir": up / np.linalg.norm(up), "len": lens[j],
                                "rake": math.radians(6.0 + 4.0 * j), "bend": math.radians(rng.uniform(8, 18)),
                                "sp": Spring1D(34.0 + 4.0 * j, 4.6), "ph": rng.uniform(0, 6.28)})
        self.dorsal_tubes = _Tubes("%s_dorsal_spines" % pid, [0.06 * l ** 0.5 * (1 - np.linspace(0, 1, 8) ** 0.9 * 0.92)
                                                              for l in lens], 7, self.spine, col, self.root,
                                   refs=[(1.0, 0.0, 0.0)] * n)
        self._add(self.dorsal_tubes.ob)
        self.dorsal_mem = _Membrane("%s_dorsal_fin" % pid, n - 1, 9, 6, self.membrane, col, self.root)
        self._add(self.dorsal_mem.ob)

    def _spine_pts(self, root, d, axis, length, lean, bend, n=9):
        q = np.linspace(0.0, 1.0, n)
        dirs = _rodrigues(np.tile(d, (n - 1, 1)), axis, lean + bend * ((q[1:] + q[:-1]) * 0.5))
        return np.vstack([root, root + np.cumsum(dirs * (length / (n - 1)), axis=0)])

    # --------------------------------------------------------------------------------------- pectorals
    def _build_pectorals(self, pid, rng, col):
        """Two spiny fans at the shoulders, opened toward the front (so the pier sees the membrane, not its
        edge), lowest rays trailing on the water. They lift (about the body axis) and sweep (about the
        vertical): folded back while it rises, dragged back by the lunge, flared forward when the maw opens."""
        self.pecs = []
        for sx in (1.0, -1.0):
            p, n = self._surf([(sx * 1.0, 0.15, -0.25)])
            p, n = p[0], n[0]
            out = np.array((n[0], n[1], 0.0))
            out /= np.linalg.norm(out)
            up, back = np.array((0.0, 0.0, 1.0)), np.array((0.0, -1.0, 0.0))
            lift_axis = np.cross(out, up)
            lift_axis /= np.linalg.norm(lift_axis)
            rays = []
            lens = (1.55, 1.95, 2.15, 2.1, 1.95, 1.75, 1.5)
            for k in range(7):
                phi = math.radians(-30.0 + 17.0 * k)
                d = out * math.cos(phi) + up * math.sin(phi) + back * 0.35
                rays.append({"root": p - n * 0.1 + up * (0.07 * k - 0.21), "dir": d / np.linalg.norm(d),
                             "len": lens[k] * rng.uniform(0.94, 1.06), "bend": math.radians(rng.uniform(18, 28)),
                             "sp": Spring1D(26.0 + 3.0 * k, 3.8)})
            tubes = _Tubes("%s_pectoral_rays%d" % (pid, len(self.pecs)), [0.06 * (1 - np.linspace(0, 1, 8) ** 0.9 * 0.9)] * 7,
                           6, self.spine, col, self.root, refs=[tuple(back)] * 7)
            mem = _Membrane("%s_pectoral_fin%d" % (pid, len(self.pecs)), 6, 9, 5, self.membrane, col, self.root)
            self._add(tubes.ob)
            self._add(mem.ob)
            # a positive angle about cross(out, up) lifts a ray on either side; about (0, 0, -side) sweeps it back
            self.pecs.append({"side": sx, "rays": rays, "axis": lift_axis, "sweep": np.array((0.0, 0.0, -sx)),
                              "tubes": tubes, "mem": mem, "ph": rng.uniform(0, 6.28)})

    # -------------------------------------------------------------------------------------------- hump
    def _hump_path(self, u):
        u = np.asarray(u, float)
        return np.stack([0.7 + 0.3 * np.sin(np.pi * u), -2.9 - 3.5 * u, -2.0 + 2.8 * np.sin(np.pi * u)], -1)

    def _build_hump(self, pid, rng, col):
        """The eel's back breaking the surface behind the head: the rest of it is down there."""
        u = np.linspace(0.0, 1.0, 26)
        P = self._hump_path(u)
        r = 0.78 - 0.2 * u + 0.05 * np.sin(u * 9.0)
        tubes = _Tubes("%s_hump" % pid, [r[:-1]], 28, self.skin, col, self.root, refs=[(0.0, 0.0, 1.0)])
        P[-1] = P[-2] + (P[-2] - P[-3]) * 0.3                    # blunt end (it is under the water anyway)
        tubes.set([P])
        self._subsurf(tubes.ob, 1, 1)
        self.hump_fins = []
        for k, uu in enumerate(np.linspace(0.32, 0.68, 5)):
            c = self._hump_path(uu)
            rr = 0.78 - 0.2 * uu
            self.hump_fins.append({"root": c + np.array((0.0, 0.0, rr - 0.08)), "len": 0.42 + 0.3 * math.sin(math.pi * (k + 0.5) / 5),
                                   "sp": Spring1D(30.0 + 5 * k, 4.2)})
        self.hump_tubes = _Tubes("%s_hump_spines" % pid, [0.045 * (1 - np.linspace(0, 1, 6) ** 0.9 * 0.9)] * 5, 6,
                                 self.spine, col, self.root, refs=[(1.0, 0.0, 0.0)] * 5)
        self.hump_mem = _Membrane("%s_hump_fin" % pid, 4, 7, 5, self.membrane, col, self.root)
        self._add(self.hump_tubes.ob)
        self._add(self.hump_mem.ob)

    # ------------------------------------------------------------------------------------ plates, shells
    def _build_plates(self, pid, rng, col):
        bm = bmesh.new()
        psi = np.radians(np.linspace(22.0, 128.0, 13))
        for gam in (math.radians(17.0), -math.radians(17.0)):          # two rows flanking the crest
            g = gam + np.radians([rng.uniform(-5.0, 5.0) for _ in psi])    # irregular: grown, not stamped
            dirs = np.stack([np.sin(g), -np.sin(psi) * np.cos(g), np.cos(psi) * np.cos(g)], -1)
            P, N = self._surf(dirs)
            for p, n, ps in zip(P, N, psi):
                if rng.random() < 0.2:
                    continue
                tw = rng.uniform(-0.3, 0.3)
                side, along, nn = _frame(n, (math.sin(tw), -math.cos(ps), -math.sin(ps)))
                w = rng.uniform(0.11, 0.21)
                M = _mat4(p - nn * 0.03, side, along, nn, (w, w * rng.uniform(1.3, 1.6), 0.06))
                bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0, matrix=M)
                M = _mat4(p + nn * 0.015, side, along, nn, (w * 0.25, w * 1.2, 0.05))     # the keel ridge
                bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=1.0, matrix=M)
        dirs = []
        while len(dirs) < 14:                                        # scattered shoulder plates
            d = np.array((rng.uniform(-1, 1), rng.uniform(-1, -0.1), rng.uniform(0.0, 0.7)))
            if abs(d[0]) > 0.35:
                dirs.append(d)
        P, N = self._surf(np.array(dirs))
        for p, n in zip(P, N):
            side, along, nn = _frame(n, (0.0, -0.3, -1.0))
            w = rng.uniform(0.12, 0.22)
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0,
                                      matrix=_mat4(p - nn * 0.03, side, along, nn, (w, w * rng.uniform(1.0, 1.5), 0.055)))
        for k, uu in enumerate(np.linspace(0.12, 0.88, 9)):          # along the hump
            if 0.3 < uu < 0.7:
                continue
            c = self._hump_path(uu)
            rr = 0.78 - 0.2 * uu
            for sx in (-1.0, 1.0):
                nn = np.array((0.45 * sx, 0.0, 0.9))
                nn /= np.linalg.norm(nn)
                side, along, nn = _frame(nn, (0.0, -1.0, 0.0))
                bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0,
                                          matrix=_mat4(c + nn * (rr - 0.03), side, along, nn, (0.15, 0.22, 0.055)))
        self.plates = self._add(_mesh_obj("%s_scutes" % pid, bm, self.plate, col, self.root))

    def _build_barnacles(self, pid, rng, col):
        crater, _, cb = _new_mat("%s_crater" % pid)
        cb.inputs["Base Color"].default_value = rgba("#0d0b0a")
        cb.inputs["Roughness"].default_value = 0.35
        bm = bmesh.new()
        clusters = [(1.0, 0.55, 0.25, 14), (-0.6, 0.55, 0.78, 11), (-0.95, 0.05, -0.45, 16), (0.62, -0.75, 0.12, 13),
                    (-0.35, -0.6, 0.72, 9), (1.0, -0.15, -0.5, 10)]
        for cx, cy, cz, n in clusters:
            c, cn = self._surf([(cx, cy, cz)])
            side, along, nn = _frame(cn[0], (0.0, 0.0, 1.0))
            pts = [c[0] + (side * rng.gauss(0, 0.17) + along * rng.gauss(0, 0.17)) for _ in range(n)]
            P, N = self._surf(np.array(pts) - np.array(BODY_C))
            for p, n_ in zip(P, N):
                s_, a_, n2 = _frame(n_, (0.0, 0.0, 1.0))
                r = rng.uniform(0.035, 0.1)
                self._barnacle_into(bm, p - n2 * 0.01, s_, a_, n2, r, r * rng.uniform(0.9, 1.5), rng)
        # a cluster under the chin, in jaw space so it opens with the jaw
        jb = bmesh.new()
        h = np.array(pieces.ANGLER["hinge"])
        P = self.jaw_solid.surface(JAW_C, [(0.25 + rng.gauss(0, 0.15), 0.8, -0.45 + rng.gauss(0, 0.1)) for _ in range(12)])
        N = self.jaw_solid.normal(P)
        for p, n_ in zip(P, N):
            s_, a_, n2 = _frame(n_, (0.0, 1.0, 0.0))
            r = rng.uniform(0.03, 0.08)
            self._barnacle_into(jb, p - h - n2 * 0.01, s_, a_, n2, r, r * rng.uniform(0.9, 1.4), rng)
        for k in range(10):                                            # and on the hump's flank
            uu = rng.uniform(0.25, 0.45)
            c = self._hump_path(uu)
            ang = rng.uniform(-1.2, -0.3)
            nn = np.array((math.cos(ang), 0.0, math.sin(ang) + 0.9))
            nn /= np.linalg.norm(nn)
            s_, a_, n2 = _frame(nn, (0.0, 1.0, 0.0))
            r = rng.uniform(0.04, 0.09)
            self._barnacle_into(bm, c + nn * (0.74 - 0.2 * uu) + a_ * rng.gauss(0, 0.2), s_, a_, n2, r, r * 1.2, rng)
        self.barnacles = self._add(self._shells_obj("%s_barnacles" % pid, bm, crater, col, self.root))
        self.jaw_barnacles = self._add(self._shells_obj("%s_jaw_barnacles" % pid, jb, crater, col, self.jaw))

    def _barnacle_into(self, bm, p, side, along, n, r, h, rng):
        _barnacle(bm, _mat4(p, side, along, n, (r, r, h)), 9, rng)

    def _shells_obj(self, name, bm, crater, col, parent):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(self.shell)
        me.materials.append(crater)
        me.shade_smooth()
        return _link(bpy.data.objects.new(name, me), col, parent)

    # -------------------------------------------------------------------------------------------- lure
    def _build_lure(self, pid, rng, col):
        n = 40
        q = np.linspace(0.0, 1.0, n)
        r = (0.07 - 0.045 * q) * (1.0 + 0.16 * np.maximum(0.0, np.sin(q * math.pi * 11.0)) ** 6)
        self.stalk = _Tubes("%s_stalk" % pid, [r], 14, self.stalk_mat, col, self.root, refs=[(1.0, 0.0, 0.0)])
        self._subsurf(self.stalk.ob, 0, 1)
        bm = _sphere_bm(32, 20)
        br = pieces.ANGLER["bulb_r"]
        for v in bm.verts:                                    # pear-shaped, drawn up into the stalk
            x, y, z = v.co
            k = 1.0 - 0.35 * max(0.0, z) ** 2
            v.co = (x * br * k, y * br * k, z * br * (1.25 if z > 0 else 1.0))
        self.bulb = self._add(_mesh_obj("%s_esca" % pid, bm, self.bulb_mat, col, self.root))
        self.bulb.visible_shadow = False                      # the esca's own light sits inside it
        self.fils = [{"ang": 2 * math.pi * k / 4 + rng.uniform(-0.4, 0.4), "len": rng.uniform(0.26, 0.46),
                      "ph": rng.uniform(0, 6.3)} for k in range(4)]
        self.fil_tubes = _Tubes("%s_esca_filaments" % pid, [0.014 * (1 - np.linspace(0, 1, 6) * 0.8)] * 4, 5,
                                self.fil_mat, col, self.root)
        self._add(self.fil_tubes.ob)
        self.stalk_sp = Spring1D(22.0, 3.2)
        self.fil_sp = (Spring1D(16.0, 2.6), Spring1D(16.0, 2.6), Spring1D(16.0, 2.6))

    def _build_barbels(self, pid, rng, col):
        h = np.array(pieces.ANGLER["hinge"])
        P = self.jaw_solid.surface(JAW_C, [(0.0, 0.9, -0.55), (0.42, 0.75, -0.6), (-0.42, 0.75, -0.6)])
        N = self.jaw_solid.normal(P)
        self.barbels = [{"root": p - h - n * 0.05, "len": ln, "sp": Spring1D(14.0 + 3 * k, 2.4), "ph": rng.uniform(0, 6.3)}
                        for k, (p, n, ln) in enumerate(zip(P, N, (0.85, 0.6, 0.66)))]
        self.barbel_tubes = _Tubes("%s_barbels" % pid, [0.05 * (1 - np.linspace(0, 1, 9) ** 0.8 * 0.85)] * 3, 7,
                                   self.barbel_mat, col, self.jaw)
        self._add(self.barbel_tubes.ob)

    # ------------------------------------------------------------------------------------------ lights
    def _build_lights(self, pid, col):
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")       # cold rim from behind and above
        rl.shape, rl.size, rl.energy = "DISK", 4.0, 0.0
        rl.color = hex_rgb("#a6e6ff")
        rl.volume_factor = 0.0          # an edge-light cheat: in the mist it would hang in the sky as a disc
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.0, -3.6, 6.6)
        aim = Vector((0.0, 0.4, 2.6)) - Vector(self.rim.location)
        self.rim.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
        ll = bpy.data.lights.new("%s_esca_light" % pid, "POINT")
        ll.color = hex_rgb("#5effd6")
        ll.energy = 0.0
        ll.shadow_soft_size = 0.06 * float(self.e.get("scale", 1.0))
        # a little scattering gives the esca a halo in the mist; at 1.0 a light this close to the lens
        # paints a bright fog ball over half the frame
        ll.volume_factor = 0.35
        self.lure_light = _link(bpy.data.objects.new("%s_esca_light" % pid, ll), col, self.root)
        ml = bpy.data.lights.new("%s_maw_light" % pid, "POINT")
        ml.color = hex_rgb("#3dff9c")
        ml.energy = 0.0
        ml.shadow_soft_size = 0.25
        ml.volume_factor = 0.0          # it lives inside the mouth: no glow blob hanging in front of it
        self.maw_light = _link(bpy.data.objects.new("%s_maw_light" % pid, ml), col, self.root)
        self.maw_light.location = (0.0, 0.95, 1.5)

    # ------------------------------------------------------------------------------------------- water
    def _annulus(self, name, r_in, seg, nr, mat, col):
        rad = np.linspace(r_in, 1.0, nr)
        a = np.linspace(0.0, 2 * math.pi, seg, endpoint=False)
        verts = [(r * math.cos(x), r * math.sin(x), 0.0) for r in rad for x in a]
        faces = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k)
                 for i in range(nr - 1) for k in range(seg)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.materials.append(mat)
        ob = _link(bpy.data.objects.new(name, me), col)
        ob.visible_shadow = False
        ob.hide_render = True
        self.fx.append(ob)
        return ob

    def _event_times(self):
        """When the crown breaks the surface (rise) and when the lunge hits the water: pure functions of the
        entry, so splashes and ripple bursts land on the same frame however the shot is rendered."""
        e, wz = self.e, (self.water_z if self.water_z is not None else 0.0)
        tb = None
        rk = e.get("rise")
        if rk:
            at, dur = float(rk.get("at", 0.0)), max(1e-3, float(rk.get("dur", 0.6)))
            for i in range(400):
                tt = at + 2.0 * dur * i / 400.0
                if pieces.to_world(pieces.pose(e, tt), (0.0, 0.2, 4.2))[2] > wz:
                    tb = tt
                    break
        lk = e.get("lunge")
        tl = float(lk.get("at", 0.0)) + 0.12 * float(lk.get("dur", 1.6)) if lk else None
        return tb, tl

    def _build_water(self, pid, rng, col):
        self.t_breach, self.t_lunge = self._event_times()
        self.foam, self.rings, self.drops = [], [], None
        if self.water_z is None:
            return
        foam_m = _fx_material("%s_foam" % pid, "#d5e0e6", 0.4, _foam_mask)
        ring_m = _fx_material("%s_ripple" % pid, "#5b7187", 0.03, _ripple_mask)
        drop_m = _fx_material("%s_spray" % pid, "#d9ecf5", 0.06, _drop_mask)
        self.fx_mats = (foam_m, ring_m, drop_m)
        self.foam = [self._annulus("%s_foam%d" % (pid, k), 0.45, 96, 6, foam_m, col) for k in range(3)]
        self.rings = [self._annulus("%s_ripple%d" % (pid, k), 0.955, 160, 3, ring_m, col) for k in range(7)]
        s, wz, g = float(self.e.get("scale", 1.0)), self.water_z, 9.81
        specs = []
        for ev, n, fwd in ((self.t_breach, 150, False), (self.t_lunge, 110, True)):
            if ev is None:
                continue
            P = pieces.pose(self.e, ev)
            for _ in range(n):
                a = (math.pi / 2 + rng.gauss(0.0, 0.55)) if fwd else rng.uniform(0.0, 2 * math.pi)
                k = rng.uniform(0.8, 1.04)
                o = pieces.to_world(P, (2.1 * k * math.cos(a), -0.45 + 1.85 * k * math.sin(a), 0.0))
                out = np.array(pieces.to_world(P, (math.cos(a), math.sin(a), 0.0))) - np.array(pieces.to_world(P, (0.0, 0.0, 0.0)))
                out[2] = 0.0
                out /= max(1e-6, np.linalg.norm(out))
                h0 = rng.uniform(0.0, 0.35) * s
                vh = rng.uniform(0.8, 3.4) * math.sqrt(s)
                vz = (rng.uniform(1.8, 4.6) if fwd else rng.uniform(2.6, 6.8)) * math.sqrt(s)
                v = out * vh + np.array((0.0, 0.0, vz))
                if fwd:
                    v = v + np.array(pieces.to_world(P, (0.0, 1.0, 0.0))) - np.array(pieces.to_world(P, (0.0, 0.0, 0.0)))
                t_hit = (vz + math.sqrt(vz * vz + 2 * g * h0)) / g
                specs.append((ev + rng.uniform(0.0, 0.5), (o[0], o[1], wz + h0), tuple(v), rng.uniform(0.018, 0.055) * s, t_hit))
        if specs:
            ico = bmesh.new()
            bmesh.ops.create_icosphere(ico, subdivisions=1, radius=1.0)
            tmpl = np.array([v.co[:] for v in ico.verts])
            tri = [[v.index for v in f.verts] for f in ico.faces]
            ico.free()
            nv = len(tmpl)
            me = bpy.data.meshes.new("%s_spray" % pid)
            me.from_pydata([(0.0, 0.0, 0.0)] * (nv * len(specs)), [],
                           [[i * nv + j for j in f] for i in range(len(specs)) for f in tri])
            me.materials.append(drop_m)
            me.shade_smooth()
            ob = _link(bpy.data.objects.new(me.name, me), col)
            ob.visible_shadow = False
            ob.color = (1.0, 1.0, 1.0, 1.0)
            self.fx.append(ob)
            self.drops = {"ob": ob, "tmpl": tmpl, "t0": np.array([x[0] for x in specs]), "o": np.array([x[1] for x in specs]),
                          "v": np.array([x[2] for x in specs]), "r": np.array([x[3] for x in specs]),
                          "th": np.array([x[4] for x in specs])}

    # ------------------------------------------------------------------------------------------ update
    def _knob(self, name, value):
        for m in self.knob_mats:
            n = m.node_tree.nodes.get(name)
            if n is not None:
                n.outputs[0].default_value = value

    def place(self, t):
        """The root comes straight from pieces.pose(): no extra wobble here, so anchors stay exact."""
        P = pieces.pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        dt = None if self.last_t is None else t - self.last_t
        self.last_t = t
        if not hasattr(self, "knob_mats"):
            self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(self.pid + "_") and m.use_nodes]
        P = self.place(t)
        st = pieces.state(self.e, t)
        self.jaw.rotation_euler = (-math.radians(P["jaw"]), 0.0, 0.0)
        self._update_lure(t, dt, P, st)
        self._update_fins(t, dt, P, st)
        self._update_barbels(t, dt, P)
        self._update_eyes(dt, P, cam_pos)
        self._update_glow(t, P, st)
        self._update_water(t, P, st)
        return st

    def _update_lure(self, t, dt, P, st):
        pts, bulb = np.array(P["lure_pts"]), np.array(P["bulb"])
        drive = pieces._lure_swing(self.e.get("lure"), t)
        lag = math.radians(_follow(self.stalk_sp, drive, dt) - drive)          # the middle trails the swing
        S = _resample(pts, 40)
        q = np.linspace(0.0, 1.0, 40)
        bow = np.sin(math.pi * q)                                                # zero at both ends: tip exact
        S[:, 0] += 1.1 * lag * bow
        S[:, 1] += 0.025 * wave(t, 0.31, 0.4) * bow
        self.stalk.set([np.vstack([S, bulb])])
        d = Vector(pts[-1] - pts[-2]).normalized()
        q_b = (-d).to_track_quat("Z", "Y")
        throb = 1.0 + 0.05 * st["lure"] * max(0.0, math.sin(2 * math.pi * 0.9 * t)) ** 4
        self.bulb.location = tuple(bulb)
        self.bulb.rotation_euler = q_b.to_euler()
        self.bulb.scale = (throb, throb, throb)
        self.lure_light.location = tuple(bulb)
        Rb = np.array(q_b.to_matrix())
        lagv = np.array([_follow(sp, float(bulb[i]), dt) - bulb[i] for i, sp in enumerate(self.fil_sp)])
        n = np.linalg.norm(lagv)
        if n > 0.22:
            lagv *= 0.22 / n
        br = pieces.ANGLER["bulb_r"]
        fp = []
        for f in self.fils:
            rd = Rb @ np.array((0.55 * math.cos(f["ang"]), 0.55 * math.sin(f["ang"]), -0.85))
            rd /= np.linalg.norm(rd)
            root = bulb + rd * br * 0.8
            out = np.array((rd[0], rd[1], 0.0)) * 0.1
            p = [root]
            for i in range(1, 7):
                qq = i / 6.0
                sway = np.array((0.03 * wave(t - qq * 0.5, 0.6, f["ph"]), 0.03 * wave(t - qq * 0.5, 0.5, f["ph"] + 1), 0.0))
                p.append(root + np.array((0.0, 0.0, -f["len"] * qq)) + out * qq + lagv * 1.5 * qq ** 1.5 + sway * qq)
            fp.append(np.array(p))
        self.fil_tubes.set(fp)

    def _update_fins(self, t, dt, P, st):
        u, L, rs, maw = P["rise"], P["lunge"], P["rise_spring"], st["maw"]
        drive = L + 0.5 * rs
        xa = np.array((1.0, 0.0, 0.0))
        spines = []
        for j, d in enumerate(self.dorsal):
            lag = drive - _follow(d["sp"], drive, dt)                  # > 0 while the body accelerates
            lean = (d["rake"] + math.radians(34.0) * lag * (0.7 + 0.07 * j) + math.radians(30.0) * (1.0 - u)
                    + math.radians(5.0) * wave(t - 0.3 * j, 0.19, d["ph"]) - math.radians(9.0) * maw)
            spines.append(self._spine_pts(d["root"], d["dir"], xa, d["len"], lean, d["bend"]))
        self.dorsal_tubes.set(spines)
        self.dorsal_mem.set(spines, sag=0.2, billow=0.05, phase=t * 1.3)
        for f in self.pecs:
            rays = []
            for k, r in enumerate(f["rays"]):
                lag = drive - _follow(r["sp"], drive, dt)
                flap = (math.radians(8.0) * wave(t - 0.12 * k, 0.2, f["ph"]) + math.radians(8.0) * maw
                        - math.radians(10.0) * lag)
                sweep = (math.radians(55.0) * (1.0 - u) + math.radians(34.0) * lag - math.radians(14.0) * maw
                         + math.radians(6.0) * wave(t - 0.1 * k, 0.16, f["ph"] + 1.0))
                dd = _rodrigues(_rodrigues(r["dir"], f["axis"], flap), f["sweep"], sweep)
                rays.append(self._spine_pts(r["root"], dd, f["sweep"], r["len"], 0.0, r["bend"]))
            f["tubes"].set(rays)
            f["mem"].set(rays, sag=0.12, billow=0.04, phase=t * 1.1 + f["ph"])
        hs = []
        for k, h in enumerate(self.hump_fins):
            lag = drive - _follow(h["sp"], drive, dt)
            lean = (math.radians(35.0) + math.radians(28.0) * lag + math.radians(30.0) * (1.0 - u)
                    + math.radians(6.0) * wave(t - 0.25 * k, 0.23, k))
            hs.append(self._spine_pts(h["root"], np.array((0.0, 0.0, 1.0)), xa, h["len"], lean, math.radians(12.0), n=7))
        self.hump_tubes.set(hs)
        self.hump_mem.set(hs, sag=0.18, billow=0.03, phase=t)

    def _update_barbels(self, t, dt, P):
        jaw = math.radians(P["jaw"])
        down = np.array((0.0, math.sin(jaw), -math.cos(jaw)))           # the root's down, seen from the jaw
        drive = jaw + 0.6 * P["lunge"]
        pts = []
        for b in self.barbels:
            lag = drive - _follow(b["sp"], drive, dt)
            p = [b["root"]]
            for i in range(1, 10):
                q = i / 9.0
                sway = np.array((0.07 * wave(t - q * 0.7, 0.33, b["ph"]), 0.05 * wave(t - q * 0.7, 0.27, b["ph"] + 2), 0.0))
                p.append(b["root"] + down * b["len"] * q + np.array((0.0, 0.08, 0.0)) * q
                         + np.array((0.0, -0.55 * lag, 0.0)) * q ** 1.5 + sway * q ** 1.3)
            pts.append(np.array(p))
        self.barbel_tubes.set(pts)

    def _update_eyes(self, dt, P, cam_pos):
        R = np.array(P["R"])
        for ey in self.eyes:
            if cam_pos is not None:
                pv = ey["pivot"]
                w = np.array(pieces.to_world(P, tuple(pv.location)))
                loc = R.T @ (np.array(cam_pos) - w)
                loc = _rodrigues(loc, (0.0, 0.0, 1.0), -pv.rotation_euler[2])
                lim = math.radians(22.0)
                ey["tgt"] = (max(-lim, min(lim, math.atan2(-loc[0], max(1e-3, loc[1])))),
                             max(-lim, min(lim, math.atan2(loc[2], max(1e-3, math.hypot(loc[0], loc[1]))))))
            yt, pt = ey.get("tgt", (0.0, 0.0))
            ey["ball"].rotation_euler = (_follow(ey["pitch"], pt, dt), 0.0, _follow(ey["yaw"], yt, dt))

    def _vis(self, P, local, soft):
        """0 under the water -> 1 once that local point is `soft` metres (world) clear of it."""
        if self.water_z is None:
            return 1.0
        z = pieces.to_world(P, local)[2]
        return max(0.0, min(1.0, (z - self.water_z) / max(1e-3, soft)))

    def _update_glow(self, t, P, st):
        s = st["scale"]
        ign = st["lure"]
        g = ign
        if 0.0 < ign < 0.7:                                              # ignition sputters like a bad bulb
            g = ign * (0.15 + 0.85 * (math.sin(t * 91.0) * math.sin(t * 57.3) > -0.3))
        glow = g * (0.8 + 0.2 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.9 * t)) ** 2)
        out = self._vis(P, (0.0, 0.2, 4.2), 0.8 * s)
        bulb_out = self._vis(P, P["bulb"], 0.3 * s)
        self._knob("LURE_GLOW", 16.0 * glow)
        self.lure_light.data.energy = 70.0 * s * s * glow * bulb_out
        self.lure_light.hide_render = bool(glow * bulb_out <= 1e-4)
        maw = st["maw"]
        self._knob("MAW_GLOW", 3.0 * maw * (0.85 + 0.15 * math.sin(t * 2.3)))
        self.maw_light.data.energy = 45.0 * s * s * maw * out
        self.maw_light.hide_render = bool(maw * out <= 1e-4)
        self.maw_light.location = (0.0, 0.55, 1.75 - 0.25 * min(1.0, P["maw"]))
        self._knob("VEIN_T", t)
        self._knob("VEIN_GLOW", out * (0.15 + 0.9 * ign) * (1.0 + 0.5 * maw))
        self._knob("MEMB_GLOW", out * (0.4 + 2.0 * ign))
        run = 0.0
        if self.t_breach is not None and t > self.t_breach:
            run += math.exp(-(t - self.t_breach) / 2.6)
        if self.t_lunge is not None and t > self.t_lunge:
            run += 0.7 * math.exp(-(t - self.t_lunge) / 1.6)
        self._knob("RUN", min(1.0, run))
        self._knob("RUN_T", t)
        self._knob("FOAM_T", t)
        k = self._vis(P, (0.0, 0.0, 3.0), 2.5 * s)                      # rim only once the body is out
        self.rim.data.energy = 1600.0 * s * s * k * k * (3.0 - 2.0 * k)

    def _update_water(self, t, P, st):
        if not self.foam:
            return
        wz, s = self.water_z, st["scale"]
        vis = self._vis(P, (0.0, 0.2, 4.2), 0.6 * s)
        L = P["lunge"]
        yaw = P["rot"][2]
        fwd = np.array((-math.sin(yaw), math.cos(yaw)))
        c = np.array(pieces.to_world(P, (0.0, -0.45, 0.0))[:2])
        ch = 0.3
        if self.t_breach is not None and t > self.t_breach:
            ch += 0.7 * math.exp(-(t - self.t_breach) / 1.8)
        if self.t_lunge is not None and t > self.t_lunge:
            ch += 0.6 * math.exp(-(t - self.t_lunge) / 1.4)
        ch = min(1.0, ch)
        bow = max(0.0, L)

        def put(ob, xy, sx, sy, a, z=0.015):
            ob.location = (float(xy[0]), float(xy[1]), wz + z)
            ob.rotation_euler = (0.0, 0.0, yaw)
            ob.scale = (sx, sy, 1.0)
            ob.color = (1.0, 1.0, 1.0, max(0.0, min(1.0, a)))
            ob.hide_render = bool(a < 0.01)

        put(self.foam[0], c + fwd * 0.45 * bow * s, 2.55 * s * (1 + 0.08 * ch), 2.3 * s * (1 + 0.22 * bow),
            vis * (0.45 + 0.55 * ch))
        for k, uu in enumerate((0.253, 0.747)):
            hw = pieces.to_world(P, tuple(self._hump_path(uu)))
            hv = self._vis(P, tuple(self._hump_path(0.5) + np.array((0.0, 0.0, 0.7))), 0.5 * s)
            put(self.foam[1 + k], hw[:2], 1.1 * s, 1.1 * s, hv * (0.35 + 0.4 * ch), 0.012)
        for k in range(3):                                               # slow idle rings
            ph = (t * 0.16 + k / 3.0) % 1.0
            put(self.rings[k], c, (2.6 + 7.5 * ph) * s, (2.5 + 7.5 * ph) * s,
                vis * 0.3 * (1.0 - ph) ** 1.6 * min(1.0, ph * 8.0), 0.008)
        for k, (ev, lag) in enumerate(((self.t_breach, 0.0), (self.t_breach, 0.7), (self.t_lunge, 0.0), (self.t_lunge, 0.6))):
            tau = -1.0 if ev is None else t - ev - lag
            ok = 0.0 < tau < 4.5
            R = (2.3 + 5.5 * max(0.0, tau) ** 0.8) * s
            put(self.rings[3 + k], c + (fwd * 0.6 * s if k >= 2 else 0.0), R, R * 0.97,
                (1.0 - tau / 4.5) ** 2 * 0.65 if ok else 0.0, 0.01)
        dr = self.drops
        if dr is not None:
            tau = t - dr["t0"]
            on = (tau > 0.0) & (tau < dr["th"])
            tc = np.clip(tau, 0.0, None)[:, None]
            p = dr["o"] + dr["v"] * tc + np.array((0.0, 0.0, -4.905)) * tc * tc
            r = np.where(on, dr["r"] * (1.0 - 0.45 * np.clip(tau / dr["th"], 0, 1)), 0.0)
            p = np.where(on[:, None], p, dr["o"] - np.array((0.0, 0.0, 3.0)))
            vel = dr["v"] + np.array((0.0, 0.0, -9.81)) * tc              # stretch each drop along its flight:
            spd = np.linalg.norm(vel, axis=1, keepdims=True)              # a frozen frame reads as spray, not
            vh = vel / np.maximum(spd, 1e-6)                              # as floating beads
            el = np.where(on[:, None], np.minimum(spd * 0.035, 0.45), 0.0)
            T = dr["tmpl"][None, :, :]
            proj = (T * vh[:, None, :]).sum(-1, keepdims=True)
            _set_co(dr["ob"], (p[:, None, :] + r[:, None, None] * T + vh[:, None, :] * proj * el[:, :, None]).reshape(-1, 3))
            dr["ob"].hide_render = not bool(on.any())


BUILDERS = {"lurker": Lurker, "angler": Angler}


def _load_monsters():
    """scenekit/monsters/<kind>.py defines BUILDER = a HeroPiece subclass; its rig lives in kinds/<kind>.py."""
    import importlib
    import os
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monsters")
    if not os.path.isdir(d):
        return
    for f in sorted(os.listdir(d)):
        if f.endswith(".py") and not f.startswith("_"):
            BUILDERS[f[:-3]] = importlib.import_module("%s.monsters.%s" % (__package__, f[:-3])).BUILDER


_load_monsters()


def build(entry, col, water_z=None) -> HeroPiece:
    return BUILDERS.get(entry.get("kind", "lurker"), Lurker)(entry, col, water_z)
