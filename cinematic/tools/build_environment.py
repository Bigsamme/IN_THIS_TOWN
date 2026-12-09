"""Kit-bash a reusable, high-detail .blend environment and register it in the manifest. Run once per set:

    blender -b --factory-startup -P tools/build_environment.py -- harbor_pier

Saved to assets/environments/<id>/<id>.blend with this collection layout:
  ENV_<id>
    SOLID_<id>      anything a character or the camera cannot pass through (-> manifest "blockers")
    WALK_<id>       floors: decks, quays, sidewalks (usually wet shaders)
    DRESSING_<id>   detail that never blocks: ropes, wires, far hills, boats
    PRACTICAL_<id>  warm practical lights and their emissive glass / bulbs
    WATER_<id>      reflective water planes
    ANCHORS_<id>    empties: spawn_<name> (characters) and cam_<name> (camera waypoints)
The manifest entry is what the camera solver and checker read, so they never need Blender.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scenekit import lighting, materials  # noqa: E402
from scenekit.common import hex_rgb  # noqa: E402

D2R = math.pi / 180.0
ENV_ROOT = os.path.join(ROOT, "assets", "environments")
MANIFEST = os.path.join(ENV_ROOT, "environments_manifest.json")


# ============================================================================================== kit
class Kit:
    def __init__(self, env_id: str, seed: int = 7):
        self.id = env_id
        self.root = bpy.data.collections.new("ENV_" + env_id)
        bpy.context.scene.collection.children.link(self.root)
        self.cols = {}
        for k in ("SOLID", "WALK", "DRESSING", "PRACTICAL", "WATER", "ANCHORS"):
            c = bpy.data.collections.new("%s_%s" % (k, env_id))
            self.root.children.link(c)
            self.cols[k] = c
        self.mats, self.spawns, self.waypoints = {}, {}, {}
        self.emissive, self.wet_names, self.water = [], [], []
        self.water_z = 0.0
        self.rng = random.Random(seed)

    def mat(self, name, color, rough=0.6, **kw):
        """Cached layered PBR material (see scenekit/materials.pbr for kw: kind, tile, bump, emit, ...)."""
        if name not in self.mats:
            self.mats[name] = materials.pbr(name, color, rough, **kw)
            if kw.get("emit"):
                self.emissive.append(name)
        return self.mats[name]

    def wet(self, m, wetness=0.6, puddles=0.45, scale=0.35):
        lighting.make_wet(m, wetness, puddles, scale)
        if m.name not in self.wet_names:
            self.wet_names.append(m.name)
        return m

    def obj(self, name, bm, mats, col="SOLID", smooth=False, bevel=0.0):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            me.materials.append(m)
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        self.cols[col].objects.link(ob)
        if bevel:                                   # catch-light edges: nothing real has razor corners
            mod = ob.modifiers.new("bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = bevel, 2, "ANGLE"
        return ob

    def light(self, name, kind, pos, color, energy, radius=0.05, col="PRACTICAL", rot=None, spot=None):
        d = bpy.data.lights.new(name, kind)
        d.energy = energy
        d.color = hex_rgb(color)
        d.shadow_soft_size = radius
        if kind == "SPOT" and spot:
            d.spot_size, d.spot_blend = spot[0] * D2R, spot[1]
        ob = bpy.data.objects.new(name, d)
        ob.location = pos
        if rot:
            ob.rotation_euler = rot
        ob["base_energy"] = energy                  # tune_practicals scales from this per preset
        self.cols[col].objects.link(ob)
        return ob

    def empty(self, name, pos, yaw=0.0, size=0.4):
        ob = bpy.data.objects.new(name, None)
        ob.empty_display_type, ob.empty_display_size = "SINGLE_ARROW", size
        ob.location = pos
        ob.rotation_euler = (0.0, 0.0, yaw * D2R)
        self.cols["ANCHORS"].objects.link(ob)
        return ob

    def spawn(self, name, pos, yaw):
        self.spawns[name] = {"pos": [round(v, 3) for v in pos], "yaw": yaw}
        self.empty("spawn_" + name, pos, yaw)

    def waypoint(self, name, pos, target, lens):
        self.waypoints[name] = {"pos": [round(v, 3) for v in pos], "target": [round(v, 3) for v in target],
                                "lens": lens}
        e = self.empty("cam_" + name, pos, 0.0, 0.8)
        e.empty_display_type = "CONE"
        e.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()

    def rope(self, name, pts, radius=0.018, mat=None, col="DRESSING"):
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", radius, 3
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for bp, p in zip(sp.bezier_points, pts):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        if mat:
            cu.materials.append(mat)
        ob = bpy.data.objects.new(name, cu)
        self.cols[col].objects.link(ob)
        return ob


# ============================================================================================== bmesh pieces
# Speed: every bmesh.ops call allocates operator flags for the WHOLE mesh, so stamping the 10,000th box into a
# set's shared bmesh cost ~1 ms and a ball 14 ms (26 of the fairground's 30 s build). Primitives are therefore
# built once in a tiny scratch bmesh, cached as (coords, faces), and copied in; transforms touch only the
# verts they are given. Same vertex/face order as the bmesh.ops output, so the geometry is unchanged.
_PRIM = {}


def _prim(bm, key, make):
    t = _PRIM.get(key)
    if t is None:
        tmp = bmesh.new()
        make(tmp)
        tmp.verts.index_update()
        t = ([v.co.copy() for v in tmp.verts], [tuple(v.index for v in f.verts) for f in tmp.faces])
        tmp.free()
        _PRIM[key] = t
    vs = [bm.verts.new(co) for co in t[0]]
    for f in t[1]:
        bm.faces.new([vs[i] for i in f])
    return vs


def _op_translate(bm, vec=(0.0, 0.0, 0.0), verts=(), space=None):
    d = Vector(vec)
    for v in verts:
        v.co += d


def _op_scale(bm, vec=(1.0, 1.0, 1.0), verts=(), space=None):
    sx, sy, sz = vec
    for v in verts:
        v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))


def _op_rotate(bm, cent=(0.0, 0.0, 0.0), matrix=None, verts=(), space=None):
    c = Vector(cent)
    m = matrix.to_3x3()
    for v in verts:
        v.co = m @ (v.co - c) + c


def _op_transform(bm, matrix=None, verts=(), space=None):
    for v in verts:
        v.co = matrix @ v.co
def _faces(verts):
    return list({f for v in verts for f in v.link_faces})


def _tag(bm, verts, mi, rand):
    layer = bm.faces.layers.float.get("rand")
    if rand is not None and layer is None:      # adding a layer invalidates face refs: do it first
        layer = bm.faces.layers.float.new("rand")
    for f in _faces(verts):
        f.material_index = mi
        if rand is not None:
            f[layer] = rand


def bm_box(bm, center, size, rot_z=0.0, mi=0, rand=None):
    if rand is not None and bm.faces.layers.float.get("rand") is None:
        bm.faces.layers.float.new("rand")
    verts = _prim(bm, ("cube",), lambda t: bmesh.ops.create_cube(t, size=1.0))
    _op_scale(bm, vec=size, verts=verts)
    if rot_z:
        _op_rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rot_z, 3, "Z"), verts=verts)
    _op_translate(bm, vec=center, verts=verts)
    _tag(bm, verts, mi, rand)
    return verts


def bm_cyl(bm, base, r, h, segs=14, mi=0, r2=None, rand=None):
    r2 = r if r2 is None else r2
    verts = _prim(bm, ("cone", segs, r, r2, h), lambda t: bmesh.ops.create_cone(
        t, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r2, depth=h))
    _op_translate(bm, vec=(base[0], base[1], base[2] + h / 2), verts=verts)
    _tag(bm, verts, mi, rand)
    return verts


def bm_slab(bm, quad, thick, mi=0):
    """A thick quad (roof panel): 4 corners counter-clockwise seen from outside."""
    a, b, c, d = (Vector(p) for p in quad)
    n = (b - a).cross(d - a).normalized()
    top = [bm.verts.new(p) for p in (a, b, c, d)]
    bot = [bm.verts.new(p - n * thick) for p in (a, b, c, d)]
    faces = [bm.faces.new(top), bm.faces.new(list(reversed(bot)))]
    for i in range(4):
        j = (i + 1) % 4
        faces.append(bm.faces.new((top[j], top[i], bot[i], bot[j])))
    for f in faces:
        f.material_index = mi


def bm_prism(bm, pts, mi=0):
    f = bm.faces.new([bm.verts.new(p) for p in pts])
    f.material_index = mi


# ============================================================================================== kit pieces
WALL_COLORS = ("#3f6f73", "#55708f", "#d8c9a8", "#7a3a33", "#6b7a5a", "#c9b38f", "#4a5d7a", "#8c5a45")


def house(kit, name, x0, yf, w, d, h, roof_h, wall, lit=0.6, floors=2, kind="siding", door=True, chimney=True,
          col="SOLID"):
    """A house facing -y: walls, gable roof with overhang and fascia, corner boards, framed windows (warm
    glow or dark glass) with sills and mullions, a door with a glowing transom, a brick chimney."""
    rng = kit.rng
    mats = [kit.mat("wall_%s_%s" % (wall, kind), wall, 0.78, kind=kind, tile=1.0, bump=0.35),
            kit.mat("roof_slate", "#30353f", 0.62, kind="stone", tile=0.5, bump=0.5),
            kit.mat("trim_cream", "#e9e0cc", 0.55),
            kit.mat("window_warm", "#ffcf8a", 0.25, emit=9.0, emit_color="#ffa851"),
            kit.mat("window_dark", "#1b2333", 0.08, metallic=0.1),
            kit.mat("door_%s" % wall, wall, 0.5),
            kit.mat("chimney_brick", "#7b4a3c", 0.85, kind="brick", tile=1.0, bump=0.4)]
    bm = bmesh.new()
    x1, yb = x0 + w, yf + d
    bm_box(bm, (x0 + w / 2, yf + d / 2, h / 2), (w, d, h))
    ov, t, ym, rz = 0.35, 0.14, yf + d / 2, h + roof_h
    bm_slab(bm, ((x0 - ov, yf - ov, h - 0.1), (x1 + ov, yf - ov, h - 0.1), (x1 + ov, ym, rz), (x0 - ov, ym, rz)), t, 1)
    bm_slab(bm, ((x1 + ov, yb + ov, h - 0.1), (x0 - ov, yb + ov, h - 0.1), (x0 - ov, ym, rz), (x1 + ov, ym, rz)), t, 1)
    for xx in (x0, x1):                                                    # gable end walls
        pts = [(xx, yf, h), (xx, yb, h), (xx, ym, rz - 0.05)]
        bm_prism(bm, pts if xx == x1 else list(reversed(pts)), 0)
    bm_box(bm, ((x0 + x1) / 2, yf - ov - 0.02, h - 0.14), (w + 2 * ov, 0.05, 0.16), mi=2)     # fascia
    for xx in (x0 + 0.06, x1 - 0.06):
        bm_box(bm, (xx, yf - 0.03, h / 2), (0.14, 0.08, h), mi=2)                         # corner boards
    fh, nwin = h / floors, max(1, int(w / 1.7))
    for fl in range(floors):
        zc = fh * fl + fh * 0.58
        for k in range(nwin):
            xc = x0 + w * (k + 0.5) / nwin
            if fl == 0 and door and k == nwin // 2:
                continue
            ww, wh = 0.78, 1.05
            bm_box(bm, (xc, yf - 0.012, zc), (ww, 0.03, wh), mi=3 if rng.random() < lit else 4)
            for dx in (-ww / 2, ww / 2):
                bm_box(bm, (xc + dx, yf - 0.05, zc), (0.09, 0.09, wh + 0.12), mi=2)
            for dz in (-wh / 2, wh / 2):
                bm_box(bm, (xc, yf - 0.05, zc + dz), (ww + 0.12, 0.09, 0.09), mi=2)
            bm_box(bm, (xc, yf - 0.05, zc), (0.05, 0.06, wh), mi=2)                       # mullion
            bm_box(bm, (xc, yf - 0.1, zc - wh / 2 - 0.07), (ww + 0.24, 0.16, 0.06), mi=2)  # sill
    if door:
        xc = x0 + w * (nwin // 2 + 0.5) / nwin
        bm_box(bm, (xc, yf - 0.03, 1.05), (0.95, 0.06, 2.1), mi=5)
        bm_box(bm, (xc, yf - 0.04, 2.3), (0.95, 0.04, 0.32), mi=3)                        # glowing transom
        bm_box(bm, (xc, yf - 0.35, 0.08), (1.4, 0.6, 0.16), mi=2)                         # step
    if chimney:
        cx = x0 + w * (0.25 if rng.random() < 0.5 else 0.75)
        bm_box(bm, (cx, ym + d * 0.18, rz + 0.35), (0.55, 0.55, 1.5), mi=6)
    return kit.obj(name, bm, mats, col=col, bevel=0.012)


def lantern_post(kit, name, x, y, z=0.0, height=2.3, energy=55.0):
    m_iron = kit.mat("iron_black", "#15171b", 0.45, kind="metal", metallic=0.75)
    m_glass = kit.mat("lantern_glass", "#ffd79c", 0.2, emit=12.0, emit_color="#ffad55")
    bm = bmesh.new()
    bm_cyl(bm, (x, y, z), 0.055, height, 10)
    bm_cyl(bm, (x, y, z), 0.12, 0.22, 10)
    bm_box(bm, (x, y, z + height + 0.02), (0.26, 0.26, 0.04))
    for dx, dy in ((-0.11, -0.11), (0.11, -0.11), (0.11, 0.11), (-0.11, 0.11)):
        bm_box(bm, (x + dx, y + dy, z + height + 0.21), (0.025, 0.025, 0.36))
    bm_cyl(bm, (x, y, z + height + 0.39), 0.2, 0.16, 4, r2=0.02)                 # pyramid cap
    kit.obj(name, bm, [m_iron], bevel=0.004)
    bm = bmesh.new()
    bm_box(bm, (x, y, z + height + 0.21), (0.2, 0.2, 0.34))
    kit.obj(name + "_glass", bm, [m_glass], col="PRACTICAL")
    return kit.light(name + "_light", "POINT", (x, y, z + height + 0.21), lighting.WARM_LIGHT, energy, radius=0.06)


def street_lamp(kit, name, x, y, yaw=0.0, height=3.7, energy=420.0):
    m_iron = kit.mat("iron_black", "#15171b", 0.45, kind="metal", metallic=0.75)
    m_glass = kit.mat("lamp_glass", "#ffe0a8", 0.2, emit=14.0, emit_color="#ffb060")
    fx, fy = -math.sin(yaw * D2R), math.cos(yaw * D2R)
    hx, hy = x + fx * 0.55, y + fy * 0.55
    bm = bmesh.new()
    bm_cyl(bm, (x, y, 0.0), 0.07, height, 12)
    bm_cyl(bm, (x, y, 0.0), 0.15, 0.5, 12, r2=0.09)
    bm_box(bm, ((x + hx) / 2, (y + hy) / 2, height - 0.05), (0.06 + abs(fx) * 0.55, 0.06 + abs(fy) * 0.55, 0.06))
    bm_cyl(bm, (hx, hy, height - 0.32), 0.2, 0.18, 12, r2=0.05)
    kit.obj(name, bm, [m_iron], bevel=0.004)
    bm = bmesh.new()
    bm_cyl(bm, (hx, hy, height - 0.5), 0.12, 0.2, 12, r2=0.17)
    kit.obj(name + "_glass", bm, [m_glass], col="PRACTICAL")
    kit.light(name + "_light", "SPOT", (hx, hy, height - 0.45), lighting.WARM_LIGHT, energy, radius=0.12,
              spot=(125.0, 0.75))


def bollard(kit, name, x, y, z=0.0):
    m = kit.mat("iron_bollard", "#22252b", 0.4, kind="metal", metallic=0.8)
    bm = bmesh.new()
    bm_cyl(bm, (x, y, z), 0.15, 0.42, 16)
    bm_cyl(bm, (x, y, z + 0.42), 0.2, 0.07, 16)
    kit.obj(name, bm, [m], smooth=True, bevel=0.01)


def crate(kit, name, x, y, z=0.0, s=0.7, yaw=0.0):
    m = kit.mat("crate_wood", "#8a6a45", 0.75, kind="wood", tile=0.5, bump=0.6)
    bm = bmesh.new()
    bm_box(bm, (x, y, z + s / 2), (s, s, s), rot_z=yaw * D2R)
    kit.obj(name, bm, [m], bevel=0.02)


def boat(kit, name, x, y, z, yaw=0.0, color="#d9d2c3", length=3.4):
    """A small moored rowboat: a squashed half-sphere hull with a pointed bow, solidified and smoothed."""
    m_hull = kit.mat("boat_" + color, color, 0.5, kind="wood", tile=0.8, bump=0.25, world=False)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.02], context="VERTS")
    for v in bm.verts:
        v.co.x *= 0.62
        v.co.y *= length / 2
        v.co.z *= 0.42
        if v.co.y > length * 0.3:
            v.co.x *= 1.0 - (v.co.y - length * 0.3) / (length * 0.2) * 0.55
    _op_translate(bm, vec=(0, 0, 0.42), verts=bm.verts)
    hull = kit.obj(name, bm, [m_hull], col="DRESSING", smooth=True)
    hull.modifiers.new("shell", "SOLIDIFY").thickness = 0.05
    hull.modifiers.new("smooth", "SUBSURF").render_levels = 1
    hull.location = (x, y, z)
    hull.rotation_euler = (0, 0, yaw * D2R)
    hull["bob"] = 1.0                                 # envload.animate bobs and rolls it on the swell
    return hull


# ============================================================================================== example set
def build_harbor_pier(kit: Kit):
    """REFERENCE ONLY (the set to beat): a plank pier on pilings out to a lantern-lit end platform, a stone
    quay with wet cobbles and streetlamps, a row of houses with glowing windows, boats, far hills, and a
    lighthouse with a turning beam."""
    rng = kit.rng
    water_z = kit.water_z = -1.1
    m_water = lighting.water_material("harbor_water")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=110.0)
    _op_translate(bm, vec=(0, -40.0, water_z), verts=bm.verts)
    kit.obj("harbor_water", bm, [m_water], col="WATER")
    kit.water.append("harbor_water")
    # quay: wet cobbles on top, stone wall down to the water
    m_cobble = kit.wet(kit.mat("quay_cobble", "#8d8a86", 0.72, kind="cobble", bump=0.5), 0.7, 0.5, 0.28)
    m_stone = kit.mat("quay_stone", "#6f6c69", 0.8, kind="stone", bump=0.5)
    bm = bmesh.new()
    bm_box(bm, (0, 22.0, -0.05), (110.0, 36.0, 0.1))
    kit.obj("quay_top", bm, [m_cobble], col="WALK")
    bm = bmesh.new()
    bm_box(bm, (0, 4.35, -0.8), (110.0, 0.7, 1.5))
    kit.obj("quay_wall", bm, [m_stone], col="DRESSING")
    # pier deck: individual planks with per-plank tint, low bump because it is wet
    m_deck = kit.wet(kit.mat("pier_planks", "#8f7356", 0.6, kind="wood", tile=1.3, bump=0.14, rand_tint=0.35),
                     0.55, 0.35, 0.5)
    m_pile = kit.wet(kit.mat("pile_wood", "#4a3a2c", 0.8, kind="wood", tile=0.8, bump=0.6), 0.8, 0.2)
    bm = bmesh.new()
    y = 4.0
    while y > -16.0:
        bm_box(bm, (rng.uniform(-0.02, 0.02), y - 0.1, -0.04), (3.6 + rng.uniform(-0.04, 0.06), 0.2, 0.08),
               rot_z=rng.uniform(-0.008, 0.008), rand=rng.random())
        y -= 0.225
    while y > -23.0:
        bm_box(bm, (0, y - 0.1, -0.04), (7.2, 0.2, 0.08), rot_z=rng.uniform(-0.006, 0.006), rand=rng.random())
        y -= 0.225
    kit.obj("pier_deck", bm, [m_deck], col="WALK", bevel=0.008)
    bm = bmesh.new()
    piles = [(x, yy) for yy in (2.0, -0.5, -3.0, -5.5, -8.0, -10.5, -13.0, -15.5) for x in (-1.85, 1.85)]
    piles += [(x, yy) for yy in (-17.5, -20.0, -22.6) for x in (-3.55, 3.55)]
    for (x, yy) in piles:
        bm_cyl(bm, (x, yy, water_z - 1.5), 0.15, 0.55 - (water_z - 1.5), 12)
    kit.obj("pier_piles", bm, [m_pile], col="DRESSING", smooth=True)
    m_rope = kit.mat("rope_hemp", "#a88a5e", 0.85, kind="fabric", bump=0.6)
    for x in (-1.85, 1.85):                                            # sagging rope railings
        for y0, y1 in ((-0.5, -8.0), (-8.0, -15.5)):
            pts = [(x, y0 + (y1 - y0) * k / 6, 0.5 - 0.22 * math.sin(math.pi * k / 6)) for k in range(7)]
            kit.rope("rail_%d_%d" % (int(x * 10), int(y0)), pts, 0.022, m_rope)
    for k, (x, yy) in enumerate([(-1.75, -2.0), (1.75, -7.5), (-1.75, -13.0), (-3.4, -22.8), (3.4, -22.8)]):
        lt = lantern_post(kit, "lantern_%d" % k, x, yy, energy=60.0)
        if k == 2:
            lt["flicker"] = 0.6                                         # one failing lantern
    house(kit, "fishing_shack", -3.6, -21.7, 2.5, 2.1, 2.35, 1.0, "#5d7486", lit=1.0, floors=1, door=False,
          chimney=False)
    bollard(kit, "bollard_end", -3.1, -22.4)
    crate(kit, "crate_0", -3.0, -18.0, s=0.62, yaw=12)
    crate(kit, "crate_1", -2.95, -18.05, z=0.62, s=0.45, yaw=-8)
    boat(kit, "boat_0", -3.4, -6.0, water_z - 0.18, yaw=8)
    boat(kit, "boat_1", 3.6, -11.5, water_z - 0.18, yaw=-14, color="#9c3b32", length=3.0)
    x, k = -34.0, 0                                                    # the town along the quay
    while x < 34.0:
        w = rng.uniform(4.2, 6.4)
        if -3.2 < x + w / 2 < 3.2:
            x += 2.0
            continue
        h = rng.uniform(4.8, 7.6)
        house(kit, "house_%d" % k, x, 9.0, w, rng.uniform(5.0, 6.5), h, rng.uniform(1.8, 2.8),
              WALL_COLORS[k % len(WALL_COLORS)], floors=2 if h < 6.4 else 3, kind="siding" if k % 3 else "brick")
        x += w + rng.uniform(0.25, 0.9)
        k += 1
    for k2, x in enumerate((-12.0, -4.2, 4.2, 12.0)):
        street_lamp(kit, "streetlamp_%d" % k2, x, 5.2, yaw=180.0)
    m_hill = kit.mat("far_hills", "#1d2733", 0.95)                     # far shore silhouette
    bm = bmesh.new()
    xs = [(-140 + 7 * i) for i in range(41)]
    tops = [6 + 5 * math.sin(i * 0.37) + 3 * math.sin(i * 1.13 + 1.0) for i in range(41)]
    front = [bm.verts.new((xx, -95.0, water_z)) for xx in xs]
    upper = [bm.verts.new((xx, -98.0, water_z + tt)) for xx, tt in zip(xs, tops)]
    for i in range(40):
        bm.faces.new((front[i], front[i + 1], upper[i + 1], upper[i]))
    kit.obj("far_hills", bm, [m_hill], col="DRESSING", smooth=True)
    m_white = kit.mat("lighthouse_white", "#e6e1d6", 0.6, kind="stucco")
    m_lamp = kit.mat("lighthouse_lamp", "#fff1c4", 0.2, emit=30.0, emit_color="#ffc070")
    bm = bmesh.new()
    bm_cyl(bm, (-46, -84, water_z), 1.5, 11.5, 20, r2=1.05)
    kit.obj("lighthouse", bm, [m_white], col="DRESSING", smooth=True)
    bm = bmesh.new()
    bm_cyl(bm, (-46, -84, water_z + 11.6), 0.95, 1.55, 16)
    kit.obj("lighthouse_lamp", bm, [m_lamp], col="PRACTICAL")
    beam = kit.light("lighthouse_beam", "SPOT", (-46, -84, water_z + 12.4), "#ffd08a", 9000.0, radius=0.4,
                     rot=(90 * D2R, 0, 40 * D2R), spot=(9.0, 0.3))
    beam["spin"], beam["keep_color"] = 0.25, 1
    kit.spawn("pier_end", (0.0, -20.4, 0.0), 0.0)
    kit.spawn("pier_mid", (0.0, -8.0, 0.0), 180.0)
    kit.spawn("quay", (6.0, 6.6, 0.0), 180.0)
    kit.waypoint("crane_harbor", (13.0, -37.0, 11.5), (0.0, -14.0, 0.6), 26)
    kit.waypoint("quay_wide", (-8.5, 7.6, 1.8), (0.0, -14.0, 1.2), 30)
    kit.waypoint("water_low", (4.8, -31.0, -0.55), (0.0, -21.0, 1.6), 28)
    return {"name": "Harbor pier at dusk", "recommended_lighting": "twilight_dusk"}


# ============================================================================================== fairground kit
# Reusable pieces for dense, lived-in sets, first used by fairground_pier. Nothing above this line calls them,
# so the reference set (harbor_pier) builds exactly as before.
STALL_PAINT = ["#b8362e", "#d9a640", "#2f6f8a", "#2f7d5b", "#7b3f7a", "#d8cfb8"]
BULB_COLS = ["#ffd9a0", "#ffc070", "#ffb060", "#ff8a5a", "#ffe2b0", "#8fd0ff", "#ffcf80", "#b0ff9a", "#ffd090",
             "#ff9fd0"]
FG = {   # material library: key -> (colour, roughness, pbr kwargs). Repeated parts tint per instance by "rand".
    "deck": ("#8a6d52", 0.62, dict(kind="wood", tile=1.3, bump=0.1, rand_tint=0.45, macro=0.6, grime=0.45)),
    "joist": ("#4a3a2c", 0.8, dict(kind="wood", tile=0.8, bump=0.45, rand_tint=0.35, moss=0.9, moss_z=-1.45,
                                   moss_band=0.9)),
    "pile": ("#3d3127", 0.82, dict(kind="wood", tile=0.7, bump=0.55, rand_tint=0.3, moss=1.0, moss_z=-1.3,
                                   moss_band=1.3, moss_color="#22301a")),
    "paving": ("#8b847d", 0.68, dict(kind="tiles", tile=1.0, bump=0.3, macro=0.6, grime=0.5)),
    "seawall": ("#5d5852", 0.82, dict(kind="stone", tile=1.0, bump=0.5, moss=1.0, moss_z=-1.35, moss_band=1.5,
                                      streaks=0.6, streak_period=4.0)),
    "stone": ("#8d877c", 0.78, dict(kind="stone", tile=0.8, bump=0.45, rand_tint=0.3, streaks=0.5,
                                    streak_period=1.2)),
    "concrete": ("#6d6a64", 0.85, dict(kind="stone", tile=1.5, bump=0.3, moss=0.7, moss_top=0.6, moss_z=-2.0,
                                       moss_band=0.1)),
    "iron": ("#2d5953", 0.5, dict(kind="rust", tile=0.6, bump=0.3, metallic=0.35, wear=0.45, rand_tint=0.35)),
    "iron_dark": ("#1c2524", 0.45, dict(kind="rust", tile=0.6, bump=0.3, metallic=0.45, wear=0.35, rand_tint=0.25)),
    "steel_white": ("#d6d2c4", 0.5, dict(kind="rust", tile=0.9, bump=0.3, metallic=0.25, wear=0.5, rand_tint=0.2)),
    "corrugated": ("#7d8586", 0.55, dict(kind="corrugated", tile=1.0, bump=0.5, metallic=0.45, wear=0.55,
                                         streaks=0.5, streak_period=2.6)),
    "wire": ("#101214", 0.5, dict()),
    "socket": ("#1d1d1f", 0.4, dict(metallic=0.5)),
    "handrail": ("#d8cfb8", 0.55, dict(kind="painted_wood", tile=0.8, bump=0.25, wear=0.6, rand_tint=0.3)),
    "trim": ("#e4dbc6", 0.55, dict(kind="painted_wood", tile=0.8, bump=0.22, wear=0.45, rand_tint=0.2)),
    "picket": ("#e9e5da", 0.6, dict(kind="painted_wood", tile=0.6, bump=0.25, wear=0.55, rand_tint=0.4)),
    "boards": ("#8a6e50", 0.75, dict(kind="wood", tile=0.6, bump=0.4, rand_tint=0.5)),
    "stall": ("#b8362e", 0.62, dict(kind="painted_wood", tile=0.9, bump=0.3, wear=0.6, rand_tint=0.25,
                                    palette=STALL_PAINT, streaks=0.45, streak_period=2.6, streak_offset=0.1)),
    "shutter": ("#2f5f6a", 0.6, dict(kind="painted_wood", tile=0.5, bump=0.25, wear=0.55, rand_tint=0.3,
                                     palette=["#2f5f6a", "#4f6f3f", "#6e3530", "#3d4f72"])),
    "slat": ("#3f6b4a", 0.6, dict(kind="painted_wood", tile=0.6, bump=0.25, wear=0.6, rand_tint=0.45)),
    "door": ("#2a2420", 0.55, dict(kind="painted_wood", tile=0.7, bump=0.25, wear=0.3, rand_tint=0.2)),
    "sign_dark": ("#1d2636", 0.6, dict(kind="painted_wood", tile=0.8, bump=0.2, wear=0.35)),
    "sign_cream": ("#e6dcc0", 0.6, dict(kind="painted_wood", tile=0.8, bump=0.2, wear=0.5)),
    "letters_gold": ("#e8c46a", 0.4, dict(metallic=0.6)),
    "letters_white": ("#ece6d6", 0.55, dict()),
    "letters_red": ("#b52a22", 0.5, dict()),
    "hotel_wall": ("#a7bcb6", 0.78, dict(kind="stucco", tile=1.0, bump=0.3, streaks=0.85, streak_period=2.8,
                                         streak_offset=0.95, macro=0.4)),
    "arcade_wall": ("#d8c7a0", 0.78, dict(kind="stucco", tile=1.0, bump=0.3, streaks=0.9, streak_period=2.6,
                                          streak_offset=0.2, macro=0.35)),
    "kiosk": ("#6e8c8a", 0.65, dict(kind="painted_wood", tile=0.7, bump=0.3, wear=0.65, rand_tint=0.35,
                                    palette=["#6e8c8a", "#b58a3c", "#8a4a3a", "#5a4a6e"], streaks=0.5,
                                    streak_period=2.5)),
    "brick": ("#7b4a3c", 0.85, dict(kind="brick", tile=1.0, bump=0.4, streaks=0.5, streak_period=3.0)),
    "canvas": ("#b3302a", 0.88, dict(kind="fabric", tile=0.5, bump=0.15, palette=["#a72d27", "#e6dcc4"],
                                     rand_tint=0.35, world=False)),
    "curtain": ("#7a2f2a", 0.9, dict(kind="fabric", tile=0.3, bump=0.1, rand_tint=0.3,
                                     palette=["#7a2f2a", "#a07a3a", "#3f5a4a", "#5a3a5a"])),
    "gondola": ("#a33a2f", 0.5, dict(kind="rust", tile=0.5, bump=0.25, metallic=0.2, wear=0.4, rand_tint=0.2,
                                     world=False, palette=["#a33a2f", "#2d6e7e", "#d1a33c", "#e3dccb",
                                                           "#3f5a8a", "#5d7d3c"])),
    "hood": ("#d9d0bb", 0.7, dict(kind="fabric", tile=0.5, bump=0.1, world=False, rand_tint=0.3,
                                  palette=["#c33a33", "#e8dcc2", "#2f6f8a", "#d9a640"])),
    "helter": ("#b8322c", 0.6, dict(kind="painted_wood", tile=0.8, bump=0.25, wear=0.5, rand_tint=0.2,
                                    palette=["#b8322c", "#ece3cc"], streaks=0.5, streak_period=3.0)),
    "slide": ("#b98a4a", 0.45, dict(kind="wood", tile=0.9, bump=0.15, rand_tint=0.35)),
    "plush": ("#9a6a44", 0.95, dict(kind="fabric", tile=0.2, bump=0.3, rand_tint=0.3,
                                    palette=["#9a6a44", "#d88aa0", "#6f8fc0", "#e8e0d0", "#c9a050"])),
    "prize": ("#c03b30", 0.5, dict(palette=["#c03b30", "#2f7fbf", "#e8c040", "#3f9f5f", "#d06fb0", "#efe7d6"])),
    "duck": ("#f0c419", 0.4, dict(palette=["#f0c419", "#f0c419", "#ef8f1f", "#e8e2d0"])),
    "hull": ("#3a4a52", 0.7, dict(kind="painted_wood", tile=0.6, bump=0.35, wear=0.75, world=False,
                                  under_color="#4a3a2c")),
    "town": ("#1f262f", 0.95, dict()),
    "hill": ("#161d24", 0.97, dict(kind="stone", tile=6.0, bump=0.2, grime=0.0)),
    "glass_dark": ("#1b2333", 0.08, dict(metallic=0.1)),
    "rope": ("#a88a5e", 0.85, dict(kind="fabric", bump=0.6)),
    "lifering": ("#d8452e", 0.6, dict(palette=["#d8452e", "#ece6d6"])),
    "bulb_lit": ("#fff1d6", 0.3, dict(emit=8.0, emit_color="#ffcf8c", emit_rand=0.55, emit_palette=BULB_COLS,
                                      palette=BULB_COLS)),
    "bulb_dead": ("#2b2a27", 0.12, dict(palette=["#2b2a27", "#3a2a22", "#22302a", "#2a2f3a"])),
    "globe_warm": ("#ffe6c4", 0.25, dict(emit=9.0, emit_color="#ffbe78")),
    "globe_white": ("#fff3e0", 0.25, dict(emit=9.0, emit_color="#ffe2b8")),
    "globe_dead": ("#3a3c3f", 0.1, dict()),
    "win_warm": ("#ffcf8a", 0.3, dict(emit=6.0, emit_color="#ffa851", emit_rand=0.45)),
    "win_tv": ("#9db7ff", 0.3, dict(emit=3.0, emit_color="#7f9fff", emit_rand=0.3)),
    "screen": ("#80c0ff", 0.3, dict(emit=5.0, emit_rand=0.4,
                                    emit_palette=["#ff5fa2", "#5fd8ff", "#ffd35f", "#7fff8a", "#b07bff"])),
    "neon_cyan": ("#bff8ff", 0.3, dict(emit=14.0, emit_color="#38e8ff")),
    "neon_pink": ("#ffd0ec", 0.3, dict(emit=12.0, emit_color="#ff3fb8")),
    "neon_red": ("#ffd0d0", 0.3, dict(emit=12.0, emit_color="#ff3a4a")),
    "neon_dead": ("#3a4048", 0.2, dict()),
    "far_window": ("#ffcf8a", 0.4, dict(emit=5.0, emit_color="#ffb060", emit_rand=0.6)),
    "crystal": ("#9ffff0", 0.05, dict(emit=4.0, emit_color="#5fffe0")),
    "red_lamp": ("#ff6050", 0.2, dict(emit=10.0, emit_color="#ff2a1a")),
    "tube": ("#effff6", 0.2, dict(emit=10.0, emit_color="#d8ffe8")),
}


def fgm(kit, key):
    col, rough, kw = FG[key]
    return kit.mat("fg_" + key, col, rough, **kw)


def flicker_mat(kit, name, key):
    """A private copy of an emissive material, so envload can stutter ONE bulb / letter / window."""
    col, rough, kw = FG[key]
    return kit.mat("fg_flk_" + name, col, rough, **kw)


def slot(k, n, rng):
    """A "rand" value that lands in palette slot k of n but still varies the tint inside it."""
    return (k + rng.uniform(0.08, 0.92)) / n


def new_bm():
    """A bmesh that already carries the "rand" face layer (adding it later would invalidate face refs)."""
    bm = bmesh.new()
    bm.faces.layers.float.new("rand")
    return bm


def _frame(a, b):
    """Matrix taking a local +Z segment centred on the origin to the segment a -> b, with local +Y kept as close
    to world up as it can be (so a beam's section height stays vertical), plus the segment length."""
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    z = d / L if L > 1e-9 else Vector((0.0, 0.0, 1.0))
    ref = Vector((0.0, 0.0, 1.0)) if abs(z.z) < 0.95 else Vector((0.0, 1.0, 0.0))
    x = ref.cross(z).normalized()
    y = z.cross(x)
    M = Matrix((x, y, z)).transposed().to_4x4()
    M.translation = (a + b) / 2
    return M, L


def bm_beam(bm, a, b, w, h=None, mi=0, rand=None):
    """A box of section w (sideways) x h (up) from point a to point b: braces, rafters, spokes, legs."""
    M, L = _frame(a, b)
    if L < 1e-6:
        return []
    verts = bm_box(bm, (0.0, 0.0, 0.0), (w, h or w, L), mi=mi, rand=rand)
    _op_transform(bm, matrix=M, verts=verts)
    return verts


def bm_rod(bm, a, b, r, segs=8, mi=0, rand=None, r2=None):
    """A (tapered) cylinder from a to b: pipes, poles, axles, hangers."""
    M, L = _frame(a, b)
    if L < 1e-6:
        return []
    r2 = r if r2 is None else r2
    verts = _prim(bm, ("cone", segs, r, r2, L), lambda t: bmesh.ops.create_cone(
        t, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r2, depth=L))
    _op_transform(bm, matrix=M, verts=verts)
    _tag(bm, verts, mi, rand)
    return verts


def bm_ball(bm, c, r, segs=10, rings=7, mi=0, rand=None, scale=(1.0, 1.0, 1.0), yaw=0.0):
    verts = _prim(bm, ("uvs", segs, rings, r), lambda t: bmesh.ops.create_uvsphere(
        t, u_segments=segs, v_segments=rings, radius=r))
    if tuple(scale) != (1.0, 1.0, 1.0):
        _op_scale(bm, vec=scale, verts=verts)
    if yaw:
        _op_rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(yaw, 3, "Z"), verts=verts)
    _op_translate(bm, vec=c, verts=verts)
    _tag(bm, verts, mi, rand)
    return verts


def bm_poly_slab(bm, pts, thick, mi=0, rand=None):
    """Any convex flat outline (counter-clockwise seen from its front) with real thickness behind it: gables,
    pickets, scallops, signs. Nothing in this set is a single plane."""
    P = [Vector(p) for p in pts]
    n = Vector((0.0, 0.0, 0.0))
    for i in range(len(P)):                                       # Newell normal: robust for any polygon
        a, b = P[i], P[(i + 1) % len(P)]
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    n.normalize()
    top = [bm.verts.new(p) for p in P]
    bot = [bm.verts.new(p - n * thick) for p in P]
    faces = [bm.faces.new(top), bm.faces.new(list(reversed(bot)))]
    for i in range(len(P)):
        j = (i + 1) % len(P)
        faces.append(bm.faces.new((top[j], top[i], bot[i], bot[j])))
    layer = bm.faces.layers.float.get("rand")
    for f in faces:
        f.material_index = mi
        if rand is not None and layer is not None:
            f[layer] = rand
    return top + bot


class LF:
    """A local frame: build a prop with its front facing -y at the origin, then turn it to face anywhere."""

    def __init__(self, origin, yaw=0.0):
        self.yaw = yaw
        self.M = Matrix.Translation(Vector(origin)) @ Matrix.Rotation(yaw * D2R, 4, "Z")

    def p(self, v):
        return tuple(self.M @ Vector(v))

    def box(self, bm, c, s, mi=0, rand=None, rz=0.0):
        return bm_box(bm, self.p(c), s, rot_z=self.yaw * D2R + rz, mi=mi, rand=rand)

    def beam(self, bm, a, b, w, h=None, mi=0, rand=None):
        return bm_beam(bm, self.p(a), self.p(b), w, h, mi=mi, rand=rand)

    def rod(self, bm, a, b, r, segs=8, mi=0, rand=None, r2=None):
        return bm_rod(bm, self.p(a), self.p(b), r, segs, mi=mi, rand=rand, r2=r2)

    def ball(self, bm, c, r, segs=10, rings=7, mi=0, rand=None, scale=(1.0, 1.0, 1.0)):
        return bm_ball(bm, self.p(c), r, segs, rings, mi=mi, rand=rand, scale=scale, yaw=self.yaw * D2R)

    def slab(self, bm, pts, thick, mi=0, rand=None):
        return bm_poly_slab(bm, [self.p(q) for q in pts], thick, mi=mi, rand=rand)


class Batch:
    """Named shared bmeshes: hundreds of small repeated parts (bulbs, prizes, boards ...) become a handful of
    objects (cheap for EEVEE) while every part keeps its own "rand". Only for DRESSING / PRACTICAL parts:
    SOLID pieces stay separate objects so their blocker boxes stay tight."""

    def __init__(self, kit):
        self.kit, self.items = kit, {}

    def bm(self, name, mats, col="DRESSING", bevel=0.0, shadow=True, smooth=False):
        if name not in self.items:
            self.items[name] = [new_bm(), mats, col, bevel, shadow, smooth]
        return self.items[name][0]

    def flush(self):
        for name, (bm, mats, col, bevel, shadow, smooth) in self.items.items():
            if len(bm.verts) == 0:
                bm.free()
                continue
            ob = self.kit.obj(name, bm, mats, col=col, smooth=smooth, bevel=bevel)
            if not shadow:
                ob.visible_shadow = False
        self.items = {}


def glow_obj(kit, name, bm, mat, col="PRACTICAL", smooth=True):
    """An emitter mesh (globe, bulb, tube). It casts no shadow, so the real light inside it can get out."""
    ob = kit.obj(name, bm, [mat], col=col, smooth=smooth)
    ob.visible_shadow = False
    return ob


def plight(kit, name, kind, pos, color, energy, radius=0.05, volume=1.0, shadow=True, keep=False,
           col="PRACTICAL", rot=None, spot=None, size=None):
    """Kit.light plus the knobs a dense night set needs: volume_factor (0 for fill cheats, or they bloom as
    discs in the mist), shadows off for festoon fill lights, keep_color for neon / moon / buoy colours."""
    ob = kit.light(name, kind, pos, color, energy, radius=radius, col=col, rot=rot, spot=spot)
    ob.data.volume_factor = volume
    ob.data.use_shadow = shadow
    if size is not None:
        ob.data.size = size
    if keep:
        ob["keep_color"] = 1
    return ob


def text_bm(body, size=0.5, extrude=0.015, outline=0.0, char_mi=None):
    """Letters from Blender's built-in font as a bmesh standing in local XZ, facing -y, centred on the origin.
    outline > 0 gives neon: round tubes along the glyph outlines with no fill. char_mi {index: material index}
    tags single characters (a flickering neon letter). -> (bm, width)."""
    cu = bpy.data.curves.new("fg_txt", "FONT")
    cu.body = body
    cu.size = size
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    if outline:
        cu.fill_mode = "NONE"
        cu.bevel_depth, cu.bevel_resolution = outline, 2
    else:
        cu.extrude = extrude
    if char_mi:
        for _ in range(1 + max(char_mi.values())):
            cu.materials.append(None)
        for i, mi in char_mi.items():
            cu.body_format[i].material_index = mi
    ob = bpy.data.objects.new("fg_txt", cu)
    bpy.context.scene.collection.objects.link(ob)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    _op_rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
    xs = [v.co.x for v in bm.verts] or [0.0]
    return bm, max(xs) - min(xs)


def _only_mi(bm, keep):
    """Copy of bm with only the faces of material index `keep` (to split one flickering letter off a word)."""
    c = bm.copy()
    bmesh.ops.delete(c, geom=[f for f in c.faces if f.material_index != keep], context="FACES")
    bmesh.ops.delete(c, geom=[v for v in c.verts if not v.link_faces], context="VERTS")
    for f in c.faces:
        f.material_index = 0
    return c


def sign_text(kit, name, body, pos, yaw, size, mat, col="DRESSING", extrude=0.015, outline=0.0, fit=None,
              flicker_char=None, flicker_mat=None, flicker=0.8):
    """Letters centred at pos, facing -y turned by yaw, shrunk to `fit` metres wide if needed. With
    flicker_char the letter at that index becomes its own object + material tagged emit_flicker."""
    bm, w = text_bm(body, size, extrude, outline, {flicker_char: 1} if flicker_char is not None else None)
    s = fit / w if fit and w > fit else 1.0
    M = Matrix.Translation(Vector(pos)) @ Matrix.Rotation(yaw * D2R, 4, "Z") @ Matrix.Scale(s, 4)
    _op_transform(bm, matrix=M, verts=bm.verts)
    out = []
    if flicker_char is not None:
        fb = _only_mi(bm, 1)
        main = _only_mi(bm, 0)
        bm.free()
        fo = kit.obj(name + "_flicker", fb, [flicker_mat], col=col)
        fo["emit_flicker"] = flicker
        fo.visible_shadow = False
        out.append(fo)
        bm = main
    ob = kit.obj(name, bm, [mat], col=col)
    if mat.name in kit.emissive:
        ob.visible_shadow = False
    return [ob] + out


# ---------------------------------------------------------------------------------------------- structure
def railing(kit, name, pts, h=1.05, spacing=0.14, post=2.6, z=0.0, col="SOLID", missing=0.03, iron="iron",
            finials=True):
    """Victorian seafront railing along a polyline, ONE object per straight run (tight blocker boxes):
    painted wooden handrail, iron under-rail and bottom rail, INDIVIDUAL square balusters with a cast collar
    (each tinted by rand; a few missing or bent), newel posts with ball finials every `post` metres."""
    rng = kit.rng
    mats = [fgm(kit, iron), fgm(kit, "handrail")]
    obs = []
    up = Vector((0.0, 0.0, 1.0))
    for k, ((ax, ay), (bx, by)) in enumerate(zip(pts[:-1], pts[1:])):
        bm = new_bm()
        a, b = Vector((ax, ay, z)), Vector((bx, by, z))
        d = b - a
        L = d.length
        u = d / L
        side = Vector((-u.y, u.x, 0.0))
        yaw = math.atan2(u.y, u.x)
        bm_beam(bm, a + up * (h - 0.035), b + up * (h - 0.035), 0.1, 0.065, mi=1, rand=rng.random())
        bm_beam(bm, a + up * (h - 0.11), b + up * (h - 0.11), 0.045, 0.03, rand=rng.random())
        bm_beam(bm, a + up * 0.12, b + up * 0.12, 0.05, 0.035, rand=rng.random())
        n = max(1, int(L / spacing))
        for i in range(1, n):
            if rng.random() < missing:
                continue
            p = a + d * (i / n)
            lean = side * rng.gauss(0.0, 0.035) if rng.random() < 0.06 else Vector((0.0, 0.0, 0.0))
            r = rng.random()
            bm_beam(bm, p + up * 0.12, p + lean + up * (h - 0.11), 0.022, rand=r)
            bm_box(bm, p + lean * 0.45 + up * (h * 0.47), (0.042, 0.042, 0.07), rot_z=yaw, rand=r)
        npost = max(1, int(round(L / post)))
        for i in range(npost + 1):
            p = a + d * (i / npost)
            r = rng.random()
            top = h + (0.06 if finials else -0.005)
            bm_box(bm, p + up * (top / 2), (0.085, 0.085, top), rot_z=yaw, rand=r)
            bm_box(bm, p + up * 0.04, (0.15, 0.15, 0.08), rot_z=yaw, rand=r)
            if finials:
                bm_ball(bm, p + up * (h + 0.12), 0.055, 8, 6, rand=r)
        obs.append(kit.obj("%s_%d" % (name, k), bm, mats, col=col, bevel=0.005))
    return obs


def picket_fence(kit, name, a, b, h=0.95, spacing=0.13, col="SOLID", missing=0.05):
    """White picket fence: posts, two rails, INDIVIDUAL pointed pickets with chipped paint (rand tint; a few
    missing, a few leaning)."""
    rng = kit.rng
    bm = new_bm()
    a, b = Vector((a[0], a[1], 0.0)), Vector((b[0], b[1], 0.0))
    d = b - a
    L = d.length
    u = d / L
    side = Vector((-u.y, u.x, 0.0))
    up = Vector((0.0, 0.0, 1.0))
    yaw = math.atan2(u.y, u.x)
    npost = max(1, int(round(L / 2.0)))
    for i in range(npost + 1):
        p = a + d * (i / npost) + side * 0.05
        bm_box(bm, p + up * ((h + 0.05) / 2), (0.09, 0.09, h + 0.05), rot_z=yaw, rand=rng.random())
        bm_ball(bm, p + up * (h + 0.1), 0.05, 8, 5, rand=rng.random())
    for zz in (0.25, h - 0.28):
        bm_beam(bm, a + side * 0.035 + up * zz, b + side * 0.035 + up * zz, 0.03, 0.09, rand=rng.random())
    n = int(L / spacing)
    for i in range(n):
        if rng.random() < missing:
            continue
        p = a + d * ((i + 0.5) / n) + up * 0.04
        hp = h * rng.uniform(0.93, 1.0)
        lean = rng.gauss(0.0, 0.08) if rng.random() < 0.1 else 0.0
        w = 0.085

        def q(s, t):
            return p + u * s + up * t + side * (lean * t)
        bm_poly_slab(bm, [q(-w / 2, 0), q(w / 2, 0), q(w / 2, hp - 0.07), q(0, hp), q(-w / 2, hp - 0.07)], 0.022,
                     rand=rng.random())
    return kit.obj(name, bm, [fgm(kit, "picket")], col=col, bevel=0.004)


def plank_deck(kit, name, x0, x1, y0, y1, pitch=0.225, width=0.2, thick=0.08, joints=1, col="WALK"):
    """Deck planks running along x, laid from y1 down to y0, each row split into `joints`+1 boards with
    staggered butt joints; every board its own rand tint and a hair of twist."""
    rng = kit.rng
    bm = new_bm()
    y = y1
    while y - width > y0 - 1e-6:
        cuts = sorted([x0] + [rng.uniform(x0 + 1.2, x1 - 1.2) for _ in range(joints)] + [x1])
        for ca, cb in zip(cuts[:-1], cuts[1:]):
            bm_box(bm, ((ca + cb) / 2 + rng.uniform(-0.01, 0.01), y - width / 2, -thick / 2),
                   (cb - ca - 0.012, width + rng.uniform(-0.01, 0.005), thick),
                   rot_z=rng.uniform(-0.004, 0.004), rand=rng.random())
        y -= pitch
    return kit.obj(name, bm, [fgm(kit, "deck")], col=col, bevel=0.008)


def substructure(kit, name, x0, x1, y0, y1, nx=4, row=3.0, water_z=-1.6):
    """What holds a pier up, all visible from a low lens: stringers under the planks, cap beams on each row of
    pilings, the pilings themselves (slightly out of plumb) and X cross-bracing between them, mossy at the
    water line."""
    rng = kit.rng
    bm = new_bm()
    xs = [x0 + 0.3 + (x1 - x0 - 0.6) * i / (nx - 1) for i in range(nx)]
    n_str = max(2, int((x1 - x0) / 0.95))
    for i in range(n_str + 1):
        x = x0 + 0.15 + (x1 - x0 - 0.3) * i / n_str
        bm_box(bm, (x, (y0 + y1) / 2, -0.21), (0.1, y1 - y0, 0.25), rand=rng.random())
    y = y1 - 0.4
    while y > y0 + 0.2:
        bm_box(bm, ((x0 + x1) / 2, y, -0.48), (x1 - x0 + 0.3, 0.26, 0.3), rand=rng.random())
        tops = []
        for x in xs:
            dx, dy = rng.gauss(0, 0.05), rng.gauss(0, 0.05)
            r = rng.random()
            bm_cyl(bm, (x + dx, y + dy, water_z - 2.5), 0.17 + rng.uniform(-0.02, 0.02), 2.5 - water_z - 0.6, 12,
                   rand=r)
            tops.append((x + dx, y + dy))
        for (xa, ya), (xb, yb) in zip(tops[:-1], tops[1:]):
            bm_beam(bm, (xa, ya + 0.2, -0.6), (xb, yb + 0.2, water_z - 0.35), 0.08, 0.2, rand=rng.random())
            bm_beam(bm, (xb, yb - 0.2, -0.6), (xa, ya - 0.2, water_z - 0.35), 0.08, 0.2, rand=rng.random())
        y -= row
    ob = kit.obj(name, bm, [fgm(kit, "pile")], col="DRESSING", bevel=0.01)
    return ob


def gutter(bm, x0, x1, y, z, mi):
    """Box eaves gutter along x (bottom, two lips, end caps, brackets); z = its rim."""
    xc, L = (x0 + x1) / 2, x1 - x0
    bm_box(bm, (xc, y, z - 0.11), (L, 0.14, 0.02), mi=mi)
    bm_box(bm, (xc, y - 0.07, z - 0.055), (L, 0.02, 0.11), mi=mi)
    bm_box(bm, (xc, y + 0.07, z - 0.065), (L, 0.02, 0.09), mi=mi)
    for xx in (x0, x1):
        bm_box(bm, (xx, y, z - 0.055), (0.02, 0.16, 0.11), mi=mi)
    k = 0.4
    while k < L:
        bm_box(bm, (x0 + k, y, z - 0.125), (0.03, 0.17, 0.03), mi=mi)
        k += 0.9


def downpipe(bm, x, y_gutter, yf, z_top, mi):
    """Swan-necked downpipe from a gutter outlet down a -y facing wall at yf: wall brackets and a kicked shoe."""
    yw = yf - 0.07
    p0, p1, p2 = (x, y_gutter, z_top - 0.1), (x, y_gutter, z_top - 0.3), (x, yw, z_top - 0.6)
    bm_rod(bm, p0, p1, 0.042, 8, mi=mi)
    bm_rod(bm, p1, p2, 0.042, 8, mi=mi)
    bm_rod(bm, p2, (x, yw, 0.32), 0.045, 8, mi=mi)
    bm_rod(bm, (x, yw, 0.36), (x, yw - 0.2, 0.08), 0.045, 8, mi=mi)
    zz = 1.3
    while zz < z_top - 0.8:
        bm_box(bm, (x, yf - 0.035, zz), (0.13, 0.07, 0.05), mi=mi)
        zz += 1.5


def window(kit, B, bm, x, yf, zc, w=1.0, h=1.4, style="dark", shutters=None, mi_trim=1, mi_glass=3, tag=""):
    """A framed sash window on a -y facing wall at y = yf: proud frame, mullion + transom, sill and head with a
    keystone. style: dark (black glass) / warm (curtains half drawn over a lit room) / blinds (light through
    slats) / tv (a cold glow) / flicker (its own material, stutters) / boarded (planks nailed over).
    shutters: None / "open" / "closed" / "hanging" (one torn off its top hinge)."""
    rng = kit.rng
    pane = (x, yf - 0.02, zc)
    if style in ("dark", "boarded"):
        bm_box(bm, pane, (w, 0.03, h), mi=mi_glass)
    elif style == "flicker":
        fb = new_bm()
        bm_box(fb, pane, (w, 0.03, h), rand=rng.random())
        ob = glow_obj(kit, "win_flicker_%s" % tag, fb, flicker_mat(kit, tag, "win_warm"), smooth=False)
        ob["emit_flicker"] = 0.9
    else:
        key = "win_tv" if style == "tv" else "win_warm"
        bm_box(B.bm("fg_" + key, [fgm(kit, key)], col="PRACTICAL", shadow=False), pane, (w, 0.03, h),
               rand=rng.random())
    if style == "warm":                                             # curtains half drawn, never symmetric
        cm = B.bm("fg_curtains", [fgm(kit, "curtain")])
        r = slot(rng.randrange(4), 4, rng)
        for s in (-1, 1):
            cw = w * rng.uniform(0.16, 0.42)
            bm_box(cm, (x + s * (w / 2 - cw / 2), yf - 0.05, zc), (cw, 0.03, h * 0.98), rand=r)
    if style == "blinds":                                           # some slats missing: light leaks through
        zz = zc - h / 2 + 0.06
        while zz < zc + h / 2:
            if rng.random() > 0.12:
                bm_box(bm, (x, yf - 0.045, zz), (w * 0.98, 0.02, 0.05), mi=mi_trim)
            zz += 0.085
    for dx in (-w / 2 - 0.04, w / 2 + 0.04):
        bm_box(bm, (x + dx, yf - 0.05, zc), (0.08, 0.1, h + 0.16), mi=mi_trim)
    for dz in (-h / 2 - 0.04, h / 2 + 0.04):
        bm_box(bm, (x, yf - 0.05, zc + dz), (w + 0.16, 0.1, 0.08), mi=mi_trim)
    bm_box(bm, (x, yf - 0.06, zc), (0.05, 0.06, h), mi=mi_trim)                          # mullion
    bm_box(bm, (x, yf - 0.06, zc + h * 0.16), (w, 0.06, 0.05), mi=mi_trim)              # transom
    bm_box(bm, (x, yf - 0.11, zc - h / 2 - 0.1), (w + 0.32, 0.2, 0.07), mi=mi_trim)     # sill
    bm_box(bm, (x, yf - 0.08, zc + h / 2 + 0.14), (w + 0.26, 0.14, 0.14), mi=mi_trim)   # head
    bm_box(bm, (x, yf - 0.12, zc + h / 2 + 0.16), (0.16, 0.1, 0.22), mi=mi_trim)        # keystone
    if style == "boarded":
        bb = B.bm("fg_boards", [fgm(kit, "boards")], bevel=0.006)
        for k in range(rng.randint(3, 4)):
            zz = zc - h / 2 + (k + 0.5) * h / 3.6
            vs = bm_box(bb, (x + rng.uniform(-0.05, 0.05), yf - 0.13, zz), (w + 0.3, 0.035, 0.17),
                        rand=rng.random())
            _op_rotate(bb, cent=(x, yf - 0.13, zz), matrix=Matrix.Rotation(rng.uniform(-0.18, 0.18), 3, "Y"),
                             verts=vs)
    if shutters:
        sm = B.bm("fg_shutters", [fgm(kit, "shutter")], bevel=0.004)
        r = slot(rng.randrange(4), 4, rng)
        for s in (-1, 1):
            sw = w / 2 + 0.04
            if shutters == "closed":
                c = Vector((x + s * sw / 2, yf - 0.14, zc))
            else:
                c = Vector((x + s * (w / 2 + 0.1 + sw / 2), yf - 0.07, zc))
            vs = bm_box(sm, c, (sw, 0.04, h + 0.1), rand=r)
            zz = zc - h / 2 + 0.08
            while zz < zc + h / 2:                                  # louvres
                vs += bm_box(sm, (c.x, c.y - 0.03, zz), (sw - 0.08, 0.025, 0.035), rand=r)
                zz += 0.11
            if shutters == "hanging" and s == 1:                    # torn off its top hinge
                _op_rotate(sm, cent=(c.x - s * sw / 2, c.y, zc - h / 2), verts=vs,
                                 matrix=Matrix.Rotation(-0.35, 3, "Y"))


# ---------------------------------------------------------------------------------------------- lights
def globe_lamp(kit, B, name, x, y, h=4.0, state="lit", energy=40.0, color=None, keep=False, hook_dir=(0.0, 0.0),
               globe="globe_warm"):
    """A Victorian lamp standard: stepped octagonal plinth, tapering fluted column with cast collars, a cup
    and an opal globe with a crown. state: lit / dead (dark broken globe, no light) / flicker (globe and light
    stutter together). Returns the hook point for string lights (an eye on a short arm toward hook_dir)."""
    rng = kit.rng
    bm = new_bm()
    r = rng.random()
    bm_cyl(bm, (x, y, 0.0), 0.25, 0.12, 8, rand=r)
    bm_cyl(bm, (x, y, 0.12), 0.2, 0.42, 8, r2=0.13, rand=r)
    bm_cyl(bm, (x, y, 0.54), 0.12, 0.08, 12, rand=r)
    bm_cyl(bm, (x, y, 0.62), 0.075, h - 1.02, 12, r2=0.058, rand=r)
    for k in range(8):                                               # flutes catch the light
        a = k * math.pi / 4
        bm_rod(bm, (x + 0.074 * math.cos(a), y + 0.074 * math.sin(a), 0.65),
               (x + 0.056 * math.cos(a), y + 0.056 * math.sin(a), h - 0.45), 0.013, 4, rand=r)
    for zz in (1.55, h - 0.45):
        bm_cyl(bm, (x, y, zz), 0.105, 0.07, 12, rand=r)
    bm_cyl(bm, (x, y, h - 0.38), 0.06, 0.18, 12, r2=0.15, rand=r)    # cup under the globe
    bm_cyl(bm, (x, y, h + 0.36), 0.1, 0.05, 12, r2=0.06, rand=r)     # crown
    bm_rod(bm, (x, y, h + 0.4), (x, y, h + 0.62), 0.022, 6, r2=0.003, rand=r)
    hk = None
    if hook_dir != (0.0, 0.0):
        hx, hy = x + hook_dir[0] * 0.34, y + hook_dir[1] * 0.34
        bm_beam(bm, (x, y, h - 0.7), (hx, hy, h - 0.7), 0.03, 0.05, rand=r)
        bm_rod(bm, (hx, hy, h - 0.66), (hx, hy, h - 0.78), 0.03, 6, rand=r)
        hk = (hx, hy, h - 0.8)
    kit.obj(name, bm, [fgm(kit, "iron_dark")], bevel=0.004)
    g = (x, y, h + 0.1)
    gb = new_bm()
    bm_ball(gb, g, 0.19, 16, 10, rand=rng.random(), scale=(1.0, 1.0, 1.1))
    if state == "dead":
        bm_ball(B.bm("fg_globes_dead", [fgm(kit, "globe_dead")], smooth=True), g, 0.19, 16, 10,
                scale=(1.0, 1.0, 1.1))
        gb.free()
        return hk, None
    mat = flicker_mat(kit, name, globe) if state == "flicker" else fgm(kit, globe)
    go = glow_obj(kit, name + "_globe", gb, mat)
    lt = plight(kit, name + "_light", "POINT", g, color or lighting.WARM_LIGHT, energy, radius=0.1, volume=0.85,
                keep=keep)
    if state == "flicker":
        ph = rng.uniform(0.0, 6.0)
        for ob in (go, lt):
            ob["emit_flicker"], ob["phase"] = 0.85, ph
    return hk, lt


def string_lights(kit, B, name, a, b, sag=0.5, spacing=0.48, dead=0.1, flick=(), lights=(), energy=9.0):
    """A festoon on a sagging wire between two hooks. Lit bulbs share one emissive batch (colour + brightness
    per bulb from rand), dead ones a dark-glass batch; a flickering bulb gets its own material and a real
    light at the same spot that stutters in step (same "phase"). `lights` = bulb indices that also carry a
    real shadowless point light: a handful light the deck for hundreds of bulbs (EEVEE stays fast)."""
    rng = kit.rng
    A, Bv = Vector(a), Vector(b)

    def at(t):
        return A.lerp(Bv, t) - Vector((0.0, 0.0, sag * 4.0 * t * (1.0 - t)))
    kit.rope(name + "_wire", [tuple(at(k / 12)) for k in range(13)], 0.006, fgm(kit, "wire"))
    n = max(2, int((Bv - A).length / spacing))
    sock = B.bm("fg_bulb_sockets", [fgm(kit, "socket")])
    for k in range(1, n):
        p = at(k / n)
        r = rng.random()
        bm_rod(sock, p, p - Vector((0, 0, 0.06)), 0.014, 6, rand=r)
        c = p - Vector((0.0, 0.0, 0.1))
        if k in flick:
            fb = new_bm()
            bm_ball(fb, c, 0.036, 8, 6, rand=r, scale=(1, 1, 1.3))
            ob = glow_obj(kit, "%s_flk%d" % (name, k), fb, flicker_mat(kit, "%s_%d" % (name, k), "bulb_lit"))
            lt = plight(kit, "%s_flk%d_light" % (name, k), "POINT", c, "#ffc88a", energy * 0.8, radius=0.04,
                        volume=0.5, shadow=False, keep=True)
            ph = rng.uniform(0.0, 6.0)
            for o in (ob, lt):
                o["emit_flicker"], o["phase"] = 0.95, ph
            continue
        if rng.random() < dead:
            bm_ball(B.bm("fg_bulbs_dead", [fgm(kit, "bulb_dead")], smooth=True), c, 0.036, 8, 6, rand=r,
                    scale=(1, 1, 1.3))
            continue
        bm_ball(B.bm("fg_bulbs_lit", [fgm(kit, "bulb_lit")], col="PRACTICAL", shadow=False, smooth=True), c, 0.036,
                8, 6, rand=r, scale=(1, 1, 1.3))
        if k in lights:
            plight(kit, "%s_l%d" % (name, k), "POINT", c, "#ffd2a0", energy, radius=0.04, volume=0.5, shadow=False)


# ---------------------------------------------------------------------------------------------- stalls
def game_stall(kit, B, name, origin, yaw, W=3.0, D=2.0, H=2.5, label="DARTS", game="darts", state="dark",
               paint=0, torn=False):
    """A seaside game stall built in a local frame (counter at y = 0 facing -y, width W along x, depth D):
    walls of INDIVIDUAL vertical boards with chipped paint over a backing, counter, corner posts, a fascia
    with painted letters and a row of festoon bulbs, a roofing-felt roof, a striped scalloped canvas awning
    that flaps (its own object, hinged under the fascia), and the game's dressing.
    state: lit (bulbs + a warm bare bulb inside) / dark / flicker (a failing tube inside) / boarded."""
    rng = kit.rng
    f = LF(origin, yaw)
    bm = new_bm()                                    # SOLID: mi 0 boards, 1 trim, 2 roof
    hw = W / 2
    f.box(bm, (0, D / 2, H / 2), (W - 0.12, D - 0.1, H), mi=0, rand=slot(paint, 6, rng))          # backing core
    f.box(bm, (0, D / 2, 0.03), (W, D, 0.06), mi=1)
    for sx in (-1, 1):                                                                      # side walls
        nb = int(D / 0.17)
        for k in range(nb):
            f.box(bm, (sx * (hw - 0.03), (k + 0.5) * D / nb, H / 2), (0.04, D / nb + 0.004, H), mi=0,
                  rand=slot(paint, 6, rng))
    nb = int(W / 0.17)
    for k in range(nb):                                                                     # back wall
        f.box(bm, (-hw + (k + 0.5) * W / nb, D + 0.01, H / 2), (W / nb + 0.004, 0.04, H), mi=0,
              rand=slot(paint, 6, rng))
    nb = int((W - 0.2) / 0.15)
    for k in range(nb):                                                                     # counter front
        f.box(bm, (-hw + 0.1 + (k + 0.5) * (W - 0.2) / nb, 0.1, 0.5), ((W - 0.2) / nb + 0.004, 0.04, 1.0),
              mi=0, rand=slot(paint, 6, rng))
    f.box(bm, (0, 0.33, 0.5), (W - 0.2, 0.42, 1.0), mi=0, rand=slot(paint, 6, rng))
    f.box(bm, (0, 0.22, 1.03), (W + 0.06, 0.56, 0.06), mi=1, rand=rng.random())                # counter top
    for sx in (-1, 1):
        f.box(bm, (sx * hw, 0.06, (H + 0.35) / 2), (0.13, 0.13, H + 0.35), mi=1, rand=rng.random())
        f.box(bm, (sx * hw, D - 0.06, (H + 0.1) / 2), (0.13, 0.13, H + 0.1), mi=1, rand=rng.random())
    f.box(bm, (0, -0.04, H + 0.12), (W + 0.24, 0.08, 0.5), mi=0, rand=slot((paint + 2) % 6, 6, rng))  # fascia
    f.box(bm, (0, -0.06, H + 0.39), (W + 0.3, 0.12, 0.06), mi=1)
    f.box(bm, (0, -0.06, H - 0.15), (W + 0.3, 0.12, 0.05), mi=1)
    f.slab(bm, [(-hw - 0.16, -0.12, H + 0.36), (hw + 0.16, -0.12, H + 0.36), (hw + 0.16, D + 0.16, H + 0.14),
                (-hw - 0.16, D + 0.16, H + 0.14)], 0.07, mi=2)
    kit.obj(name, bm, [fgm(kit, "stall"), fgm(kit, "trim"), fgm(kit, "corrugated")], bevel=0.006)
    sign_text(kit, name + "_sign", label, f.p((0, -0.095, H + 0.12)), yaw, 0.3, fgm(kit, "letters_gold"),
              fit=W - 0.3)
    # festoon bulbs under the fascia
    nbul = int(W / 0.27)
    lit_p = {"lit": 0.85, "dark": 0.0, "flicker": 0.08, "boarded": 0.0}[state]
    for k in range(nbul):
        c = f.p((-hw + 0.15 + k * (W - 0.3) / max(1, nbul - 1), -0.1, H - 0.27))
        r = rng.random()
        bm_rod(B.bm("fg_bulb_sockets", [fgm(kit, "socket")]), (c[0], c[1], c[2] + 0.1), (c[0], c[1], c[2] + 0.04),
               0.014, 6, rand=r)
        if rng.random() < lit_p:
            bm_ball(B.bm("fg_bulbs_lit", [fgm(kit, "bulb_lit")], col="PRACTICAL", shadow=False, smooth=True), c,
                    0.036, 8, 6, rand=r, scale=(1, 1, 1.3))
        else:
            bm_ball(B.bm("fg_bulbs_dead", [fgm(kit, "bulb_dead")], smooth=True), c, 0.036, 8, 6, rand=r,
                    scale=(1, 1, 1.3))
    # awning: its own object hinged under the fascia so "flap" turns it about its hinge line
    aw = new_bm()
    ns = max(4, int(W / 0.34))
    depth, drop = 0.62, 0.34
    for k in range(ns):
        if torn and k in (1, ns - 2):
            continue
        xa, xb = -hw - 0.1 + k * (W + 0.2) / ns, -hw - 0.1 + (k + 1) * (W + 0.2) / ns
        r = slot(k % 2, 2, rng)
        dk = depth * (rng.uniform(0.55, 0.8) if torn and rng.random() < 0.4 else 1.0)
        bm_poly_slab(aw, [(xa, 0, 0), (xa, -dk, -drop * dk / depth), (xb, -dk, -drop * dk / depth), (xb, 0, 0)],
                     0.012, rand=r)
        xm = (xa + xb) / 2                                           # scallop hanging off the front edge
        pts = [(xa, -dk, -drop * dk / depth)]
        for j in range(1, 6):
            th = math.pi * j / 6
            pts.append((xm - (xb - xa) / 2 * math.cos(th), -dk - 0.004, -drop * dk / depth - 0.17 * math.sin(th)))
        pts.append((xb, -dk, -drop * dk / depth))
        bm_poly_slab(aw, list(reversed(pts)), 0.01, rand=r)
    ao = kit.obj(name + "_awning", aw, [fgm(kit, "canvas")], col="DRESSING")
    ao.location = f.p((0, -0.1, H - 0.2))
    ao.rotation_euler = (0.0, 0.0, yaw * D2R)
    ao["flap"] = 7.0 if torn else 2.5
    _stall_game(kit, B, f, W, D, H, game, state, rng)
    if state == "boarded":
        bb = B.bm("fg_boards", [fgm(kit, "boards")], bevel=0.006)
        for k in range(6):
            zz = 1.15 + k * 0.23
            vs = f.box(bb, (rng.uniform(-0.05, 0.05), -0.04, zz), (W + 0.1, 0.035, 0.2), rand=rng.random())
            _op_rotate(bb, cent=f.p((0, -0.04, zz)), verts=vs,
                             matrix=Matrix.Rotation(rng.uniform(-0.06, 0.06), 3, f.M.to_3x3() @ Vector((0, 1, 0))))
        sign_text(kit, name + "_closed", "CLOSED", f.p((0.1, -0.075, 1.75)), yaw, 0.32, fgm(kit, "letters_white"),
                  fit=W - 0.6)
    if state == "lit":
        c = f.p((0.2, 0.9, H - 0.35))
        bm_rod(B.bm("fg_bulb_sockets", [fgm(kit, "socket")]), (c[0], c[1], H + 0.1), (c[0], c[1], c[2] + 0.06),
               0.006, 4)
        gb = new_bm()
        bm_ball(gb, c, 0.05, 10, 7, scale=(1, 1, 1.3))
        glow_obj(kit, name + "_barebulb", gb, fgm(kit, "globe_white"))
        plight(kit, name + "_light", "POINT", c, "#ffcf98", 22.0, radius=0.05, volume=0.4, keep=True)
    if state == "flicker":
        a, b = f.p((-W / 2 + 0.35, 0.5, H - 0.1)), f.p((W / 2 - 0.35, 0.5, H - 0.1))
        tb = new_bm()
        bm_rod(tb, a, b, 0.022, 8)
        to = glow_obj(kit, name + "_tube", tb, flicker_mat(kit, name + "_tube", "tube"))
        lt = plight(kit, name + "_tubelight", "AREA", f.p((0, 0.5, H - 0.16)), "#d4ffe6", 30.0, volume=0.3,
                    keep=True, rot=(math.pi, 0.0, 0.0), size=1.2)
        ph = rng.uniform(0, 6)
        for o in (to, lt):
            o["emit_flicker"], o["phase"] = 0.95, ph


def _stall_game(kit, B, f, W, D, H, game, state, rng):
    hw = W / 2
    pr = B.bm("fg_prizes", [fgm(kit, "prize")], bevel=0.004)
    plush = B.bm("fg_plush", [fgm(kit, "plush")], smooth=True)
    for k in range(3):                                                   # stepped prize shelves at the back
        f.box(pr, (0, D - 0.25 - k * 0.25, 1.2 + k * 0.35), (W - 0.35, 0.3, 0.05), rand=0.95)
        for j in range(int((W - 0.5) / 0.24)):
            if rng.random() < 0.3:
                continue
            s = rng.uniform(0.09, 0.17)
            f.box(pr, (-hw + 0.35 + j * 0.24, D - 0.25 - k * 0.25, 1.23 + k * 0.35 + s / 2), (s, s * 0.8, s),
                  rand=rng.random(), rz=rng.uniform(-0.3, 0.3))
    n_ted = rng.randint(4, 7)                                            # hanging plush prizes: creepy, lovely
    f.rod(pr, (-hw + 0.15, 0.35, H - 0.08), (hw - 0.15, 0.35, H - 0.08), 0.012, 6, rand=0.95)
    for j in range(n_ted):
        x = -hw + 0.35 + j * (W - 0.7) / max(1, n_ted - 1)
        drop = rng.uniform(0.25, 0.55)
        f.rod(pr, (x, 0.35, H - 0.08), (x, 0.35, H - 0.1 - drop), 0.004, 4, rand=0.95)
        r = rng.random()
        z = H - 0.1 - drop - 0.13
        f.ball(plush, (x, 0.35, z), 0.1, 10, 7, rand=r, scale=(1.0, 0.8, 1.15))
        f.ball(plush, (x, 0.33, z + 0.15), 0.075, 10, 7, rand=r)
        for sx in (-1, 1):
            f.ball(plush, (x + sx * 0.055, 0.34, z + 0.21), 0.03, 6, 4, rand=r)
            f.ball(plush, (x + sx * 0.09, 0.32, z - 0.02), 0.035, 6, 4, rand=r, scale=(1, 1, 1.6))
    if game == "duck":
        f.box(pr, (0, 0.75, 1.1), (W - 0.5, 0.6, 0.18), rand=0.35)
        dk = B.bm("fg_ducks", [fgm(kit, "duck")], smooth=True)
        for j in range(9):
            x, y = rng.uniform(-hw + 0.4, hw - 0.4), rng.uniform(0.55, 0.95)
            r = rng.random()
            f.ball(dk, (x, y, 1.22), 0.06, 8, 6, rand=r, scale=(1.3, 1.0, 0.8))
            f.ball(dk, (x + 0.05, y, 1.29), 0.035, 8, 6, rand=r)
    elif game == "darts":
        f.box(pr, (0, D - 0.06, 1.95), (W - 0.4, 0.03, 0.9), rand=0.62)
        for i in range(7):
            for j in range(4):
                if rng.random() < 0.15:
                    continue
                f.box(pr, (-hw + 0.45 + i * (W - 0.9) / 6, D - 0.085, 1.62 + j * 0.22), (0.12, 0.012, 0.17),
                      rand=rng.choice((0.97, 0.05)), rz=rng.uniform(-0.15, 0.15))
    elif game == "coconut":
        for j in range(5):
            x = -hw + 0.5 + j * (W - 1.0) / 4
            f.rod(pr, (x, D - 0.55, 1.06), (x, D - 0.55, 1.55), 0.02, 6, rand=0.95)
            f.box(pr, (x, D - 0.55, 1.58), (0.1, 0.1, 0.05), rand=0.95)
            if rng.random() < 0.75:
                f.ball(plush, (x, D - 0.55, 1.68), 0.075, 10, 7, rand=0.02)
        f.ball(plush, (0.3, 0.6, 0.11), 0.075, 10, 7, rand=0.02)
    elif game == "shooting":
        f.box(pr, (0, D - 0.1, 1.7), (W - 0.4, 0.04, 1.0), rand=0.2)
        for j in range(6):
            x = -hw + 0.45 + j * (W - 0.9) / 5
            f.rod(pr, (x, D - 0.13, 2.0), (x, D - 0.16, 2.0), 0.09, 16, rand=rng.choice((0.05, 0.97)))
            f.box(pr, (x, D - 0.3, 1.38), (0.12, 0.012, 0.1), rand=0.35)


# ---------------------------------------------------------------------------------------------- entrance
def pier_arch(kit, B, y=3.6, half=5.0):
    """The pier's gateway: two rusticated stone piers rising out of the sea with cornices and lit globes,
    an iron lattice arch, a dark sign board with CYAN NEON outline letters (one stutters) inside a magenta
    neon border, a sunburst crest, tattered flags and the old gates swung open."""
    rng = kit.rng
    for s in (-1, 1):
        x = s * half
        bm = new_bm()
        bm_box(bm, (x, y, -2.0), (1.15, 1.15, 4.0), rand=rng.random())                    # pier footing
        bm_box(bm, (x, y, 0.3), (1.1, 1.1, 0.6), rand=rng.random())                        # plinth
        bm_box(bm, (x, y, 2.3), (0.9, 0.9, 3.6), rand=rng.random())                        # shaft
        zz = 0.85
        while zz < 3.9:                                                                    # rustication bands
            bm_box(bm, (x, y, zz), (0.96, 0.96, 0.1), rand=rng.random())
            zz += 0.55
        bm_box(bm, (x, y, 4.17), (1.12, 1.12, 0.14), rand=rng.random())                    # cornice
        bm_box(bm, (x, y, 4.3), (1.0, 1.0, 0.12), rand=rng.random())
        bm_cyl(bm, (x, y, 4.36), 0.16, 0.18, 12, r2=0.1, rand=rng.random())
        kit.obj("arch_pier_%s" % ("L" if s < 0 else "R"), bm, [fgm(kit, "stone")], bevel=0.015)
        gb = new_bm()
        bm_ball(gb, (x, y, 4.78), 0.25, 16, 10)
        glow_obj(kit, "arch_globe_%d" % s, gb, fgm(kit, "globe_warm"))
        plight(kit, "arch_globe_light_%d" % s, "POINT", (x, y, 4.78), lighting.WARM_LIGHT, 38.0, radius=0.12,
               volume=0.8)
        fm = new_bm()                                                   # flag pole + tattered flag
        bm_rod(fm, (x + s * 0.38, y + 0.38, 4.36), (x + s * 0.38, y + 0.38, 7.4), 0.025, 6)
        kit.obj("arch_flagpole_%d" % s, fm, [fgm(kit, "iron_dark")], col="DRESSING")
        fl = new_bm()                         # built with the pole along local X: "flap" turns it about the pole
        pts = [(0, 0, 0), (-0.05, 0, -0.9), (-0.28, 0, -0.75), (-0.5, 0, -0.95), (-0.55, 0, 0)]
        bm_poly_slab(fl, pts, 0.01, rand=slot(0 if s < 0 else 1, 2, rng))
        fo = kit.obj("arch_flag_%d" % s, fl, [fgm(kit, "canvas")], col="DRESSING")
        fo.location = (x + s * 0.38, y + 0.38, 7.35)
        fo.rotation_euler = (0.0, -math.pi / 2, 0.0 if s < 0 else math.pi)
        fo["flap"] = 14.0
    # iron lattice arch (above head height: DRESSING, so a crane can sweep past it)
    am = new_bm()
    A = half - 0.45
    arcs = {}
    for yo in (-0.14, 0.14):
        for which, (z0, rise) in (("o", (4.35, 1.3)), ("i", (4.0, 1.05))):
            pts = [(-A * math.cos(math.pi * k / 24), y + yo, z0 + rise * math.sin(math.pi * k / 24)) for k in range(25)]
            arcs[(yo, which)] = pts
            for p0, p1 in zip(pts[:-1], pts[1:]):
                bm_beam(am, p0, p1, 0.1, 0.12, rand=rng.random())
        for k in range(24):                                              # zig-zag lattice between the arcs
            o, i = arcs[(yo, "o")], arcs[(yo, "i")]
            bm_beam(am, o[k], i[k + 1] if k % 2 == 0 else i[k], 0.035, 0.035, rand=rng.random())
            bm_beam(am, i[k], o[k + 1], 0.035, 0.035, rand=rng.random())
    for k in range(0, 25, 3):
        bm_beam(am, arcs[(-0.14, "o")][k], arcs[(0.14, "o")][k], 0.05, 0.05, rand=rng.random())
    for k in range(9):                                                   # sunburst crest above the board
        th = math.pi * (k + 0.5) / 9
        bm_beam(am, (0, y, 6.85), (-1.5 * math.cos(th), y, 6.85 + 1.0 * math.sin(th)), 0.04, 0.04, rand=rng.random())
    bm_poly_slab(am, [(-1.6 * math.cos(math.pi * k / 12), y + 0.03, 6.85 + 1.05 * math.sin(math.pi * k / 12))
                      for k in range(13)][::-1], 0.03)
    kit.obj("arch_iron", am, [fgm(kit, "iron")], col="DRESSING", bevel=0.004)
    bd = new_bm()                                                        # sign board with a trim frame
    bm_box(bd, (0, y, 6.3), (7.6, 0.14, 1.06), rand=0.3)
    for dz in (-0.55, 0.55):
        bm_box(bd, (0, y - 0.03, 6.3 + dz), (7.8, 0.18, 0.08), mi=1)
    for dx in (-3.86, 3.86):
        bm_box(bd, (dx, y - 0.03, 6.3), (0.08, 0.18, 1.18), mi=1)
    kit.obj("arch_board", bd, [fgm(kit, "sign_dark"), fgm(kit, "trim")], col="DRESSING", bevel=0.01)
    sign_text(kit, "arch_neon", "PLEASURE PIER", (0, y - 0.11, 6.36), 0, 0.66, fgm(kit, "neon_cyan"),
              col="PRACTICAL", outline=0.022, fit=6.5, flicker_char=9, flicker_mat=flicker_mat(kit, "arch_P", "neon_cyan"))
    sign_text(kit, "arch_est", "EST. 1898", (0, y - 0.09, 5.93), 0, 0.17, fgm(kit, "letters_gold"))
    loop = [(-3.6, y - 0.12, 5.85), (3.6, y - 0.12, 5.85), (3.6, y - 0.12, 6.76), (-3.6, y - 0.12, 6.76)]
    nb = kit.rope("arch_neon_border", loop, 0.018, fgm(kit, "neon_pink"), col="PRACTICAL")
    nb.data.splines[0].use_cyclic_u = True
    nb.visible_shadow = False
    for k, x in enumerate((-2.0, 2.0)):
        plight(kit, "arch_neon_cyan_%d" % k, "POINT", (x, y - 0.6, 6.3), "#46e6ff", 26.0, radius=0.15, volume=0.55,
               keep=True)
    plight(kit, "arch_neon_magenta", "POINT", (0, y - 0.5, 5.65), "#ff3fbf", 12.0, radius=0.12, volume=0.45,
           keep=True)
    for s in (-1, 1):                                                    # the old gates, swung open
        gm = new_bm()
        x = s * 4.3
        y0, y1 = y - 0.55, y - 2.35
        tilt = 0.06 if s > 0 else 0.0
        for zz in (0.15, 1.0, 1.95):
            bm_beam(gm, (x, y0, zz), (x, y1, zz - tilt * (y0 - y1)), 0.05, 0.06, rand=rng.random())
        k = 0
        while k < 15:
            yy = y0 + (y1 - y0) * (k + 0.5) / 15
            zt = 2.15 - tilt * (y0 - yy) + (0.12 if k % 2 == 0 else 0.0)
            bm_beam(gm, (x, yy, 0.12), (x, yy, zt), 0.022, 0.022, rand=rng.random())
            bm_rod(gm, (x, yy, zt), (x, yy, zt + 0.1), 0.03, 4, r2=0.002, rand=rng.random())
            k += 1
        kit.obj("arch_gate_%d" % s, gm, [fgm(kit, "iron_dark")], bevel=0.003)


def ticket_booth(kit, B, name, origin, yaw):
    """A little ticket booth: plank walls (real thickness), a framed window whose warm interior light spills
    out of the opening, a hipped roof with a finial, a TICKETS sign and a price board."""
    rng = kit.rng
    f = LF(origin, yaw)
    W, D, H = 1.9, 1.8, 2.35
    bm = new_bm()
    t = 0.12
    f.box(bm, (0, D - t / 2, H / 2), (W, t, H), rand=slot(0, 4, rng))                     # back
    for sx in (-1, 1):
        f.box(bm, (sx * (W / 2 - t / 2), D / 2, H / 2), (t, D, H), rand=slot(0, 4, rng))
    f.box(bm, (0, t / 2, 0.5), (W, t, 1.0), rand=slot(0, 4, rng))                          # front below window
    f.box(bm, (0, t / 2, H - 0.25), (W, t, 0.5), rand=slot(0, 4, rng))                     # above window
    for sx in (-1, 1):
        f.box(bm, (sx * 0.8, t / 2, 1.42), (0.3, t, 0.85), rand=slot(0, 4, rng))
    f.box(bm, (0, D / 2, 0.03), (W, D, 0.06), mi=1)
    f.box(bm, (0, -0.12, 1.02), (1.5, 0.3, 0.05), mi=1)                                    # counter shelf
    for dz in (1.0, 1.85):
        f.box(bm, (0, -0.02, dz), (1.36, 0.08, 0.07), mi=1)
    for dx in (-0.65, 0.0, 0.65):
        f.box(bm, (dx, -0.02, 1.42), (0.06, 0.08, 0.85), mi=1)
    for sx in (-1, 1):
        for sy in (0, 1):
            f.box(bm, (sx * W / 2, sy * D, H / 2), (0.12, 0.12, H), mi=1)
    ov = 0.25
    x0, x1, y0, y1, z0 = -W / 2 - ov, W / 2 + ov, -ov, D + ov, H
    zr = H + 0.9
    xm, ym = 0.0, D / 2
    for quad in (((x0, y0, z0), (x1, y0, z0), (xm, ym, zr)), ((x1, y0, z0), (x1, y1, z0), (xm, ym, zr)),
                 ((x1, y1, z0), (x0, y1, z0), (xm, ym, zr)), ((x0, y1, z0), (x0, y0, z0), (xm, ym, zr))):
        f.slab(bm, quad, 0.08, mi=2)
    f.rod(bm, (0, D / 2, zr - 0.05), (0, D / 2, zr + 0.45), 0.04, 8, mi=3, r2=0.005)
    f.ball(bm, (0, D / 2, zr + 0.12), 0.08, 8, 6, mi=3)
    kit.obj(name, bm, [fgm(kit, "kiosk"), fgm(kit, "trim"), kit.mat("roof_slate", "#30353f", 0.62, kind="stone",
                                                                    tile=0.5, bump=0.5), fgm(kit, "iron_dark")],
            bevel=0.008)
    sign_text(kit, name + "_sign", "TICKETS", f.p((0, -0.03, H - 0.25)), yaw, 0.26, fgm(kit, "letters_gold"))
    pb = new_bm()
    f.box(pb, (-W / 2 - 0.02, 0.5, 1.5), (0.03, 0.7, 0.55), rand=0.5)
    kit.obj(name + "_prices", pb, [fgm(kit, "sign_cream")], col="DRESSING")
    sign_text(kit, name + "_p1", "ADULTS 2d", f.p((-W / 2 - 0.04, 0.5, 1.6)), yaw - 90, 0.08,
              fgm(kit, "letters_red"))
    sign_text(kit, name + "_p2", "CHILDREN 1d", f.p((-W / 2 - 0.04, 0.5, 1.45)), yaw - 90, 0.07,
              fgm(kit, "letters_red"))
    c = f.p((0.3, D * 0.55, 1.9))
    gb = new_bm()
    bm_ball(gb, c, 0.06, 10, 7)
    glow_obj(kit, name + "_bulb", gb, fgm(kit, "globe_white"))
    plight(kit, name + "_light", "POINT", c, "#ffd6a0", 30.0, radius=0.05, volume=0.3, keep=True)


def barrier(kit, B, name, x, y, yaw, text="PIER CLOSED"):
    """A pushed-aside A-frame barrier: two splayed frames and a striped board with a warning."""
    f = LF((x, y, 0.0), yaw)
    bm = new_bm()
    for sx in (-0.7, 0.7):
        f.beam(bm, (sx, -0.3, 0.0), (sx, 0.0, 1.05), 0.05, 0.04, mi=1)
        f.beam(bm, (sx, 0.3, 0.0), (sx, 0.0, 1.05), 0.05, 0.04, mi=1)
    f.box(bm, (0, -0.16, 0.78), (1.6, 0.03, 0.3), rand=0.2)
    kit.obj(name, bm, [fgm(kit, "sign_cream"), fgm(kit, "iron_dark")], bevel=0.004)
    sign_text(kit, name + "_txt", text, f.p((0, -0.185, 0.8)), yaw, 0.16, fgm(kit, "letters_red"), fit=1.45)


# ---------------------------------------------------------------------------------------------- buildings
def _hip_roof(bm, ex0, ex1, ey0, ey1, zr, pitch, thick, mi):
    """Hipped roof with real thickness over the eaves rectangle; -> (ridge z, ridge y, ridge x0, ridge x1)."""
    run = (ey1 - ey0) / 2
    rz, ym = zr + run * pitch, (ey0 + ey1) / 2
    rx0, rx1 = ex0 + run, ex1 - run
    if rx1 < rx0:
        rx0 = rx1 = (ex0 + ex1) / 2
    for pts in (((ex0, ey0, zr), (ex1, ey0, zr), (rx1, ym, rz), (rx0, ym, rz)),
                ((ex1, ey1, zr), (ex0, ey1, zr), (rx0, ym, rz), (rx1, ym, rz)),
                ((ex0, ey1, zr), (ex0, ey0, zr), (rx0, ym, rz)),
                ((ex1, ey0, zr), (ex1, ey1, zr), (rx1, ym, rz))):
        if len(pts) == 4 and abs(pts[2][0] - pts[3][0]) < 1e-6:
            pts = pts[:3]
        bm_poly_slab(bm, pts, thick, mi=mi)
    return rz, ym, rx0, rx1


def wall_lantern(kit, name, x, yf, z, energy=16.0):
    """A bracket lantern on a -y wall: iron cage with a lit glass box; the light sits in the glass."""
    bm = new_bm()
    bm_beam(bm, (x, yf, z + 0.3), (x, yf - 0.32, z + 0.3), 0.04, 0.05)
    bm_box(bm, (x, yf - 0.32, z + 0.22), (0.2, 0.2, 0.03))
    bm_box(bm, (x, yf - 0.32, z - 0.14), (0.18, 0.18, 0.03))
    for dx, dy in ((-0.09, -0.09), (0.09, -0.09), (0.09, 0.09), (-0.09, 0.09)):
        bm_box(bm, (x + dx, yf - 0.32 + dy, z + 0.04), (0.02, 0.02, 0.36))
    bm_cyl(bm, (x, yf - 0.32, z + 0.235), 0.15, 0.12, 4, r2=0.01)
    kit.obj(name, bm, [fgm(kit, "iron_dark")], col="DRESSING", bevel=0.003)
    gb = new_bm()
    bm_box(gb, (x, yf - 0.32, z + 0.04), (0.16, 0.16, 0.3))
    glow_obj(kit, name + "_glass", gb, fgm(kit, "globe_warm"), smooth=False)
    return plight(kit, name + "_light", "POINT", (x, yf - 0.32, z + 0.04), lighting.WARM_LIGHT, energy, radius=0.06,
                  volume=0.7)


def awning(kit, name, x, yf, z, w, depth=0.75, drop=0.45, flap=3.0):
    """A striped scalloped shop awning on a -y wall, hinged at its top edge so "flap" lifts it in gusts."""
    rng = kit.rng
    aw = new_bm()
    ns = max(4, int(w / 0.3))
    for k in range(ns):
        xa, xb = -w / 2 + k * w / ns, -w / 2 + (k + 1) * w / ns
        r = slot(k % 2, 2, rng)
        bm_poly_slab(aw, [(xa, 0, 0), (xa, -depth, -drop), (xb, -depth, -drop), (xb, 0, 0)], 0.012, rand=r)
        xm = (xa + xb) / 2
        pts = [(xa, -depth, -drop)] + [(xm - (xb - xa) / 2 * math.cos(math.pi * j / 6), -depth - 0.004,
                                        -drop - 0.15 * math.sin(math.pi * j / 6)) for j in range(1, 6)]
        bm_poly_slab(aw, list(reversed(pts + [(xb, -depth, -drop)])), 0.01, rand=r)
    for sx in (-w / 2, w / 2):                                      # folding arms
        bm_beam(aw, (sx, 0, -drop * 0.9), (sx, -depth * 0.95, -drop * 0.95), 0.02, 0.02, rand=0.99)
    ob = kit.obj(name, aw, [fgm(kit, "canvas")], col="DRESSING")
    ob.location = (x, yf - 0.06, z)
    ob["flap"] = flap
    return ob


def hotel(kit, B, name, x0, x1, yf, depth=8.5, label="HOTEL MIRAMAR"):
    """Two-storey seafront hotel facing -y: stucco (rain streaks under every sill line), quoins, string course,
    frieze and cornice, a hipped slate roof with REAL thickness, dormers and chimney stacks with pots; a
    pillared porch with gilt letters and two wall lanterns; a first-floor balcony with INDIVIDUAL balusters;
    sash windows of every kind (lit behind curtains / blinds, a TV glow, one flickering, dark, boarded) with
    shutters (one hanging off); gutters, swan-necked downpipes, striped awnings, rooftop letters."""
    rng = kit.rng
    w, xc, yb = x1 - x0, (x0 + x1) / 2, yf + depth
    g0, g1 = 3.6, 3.2
    h = g0 + g1
    WALL, TRIM, ROOF, GLASS, DOOR, BRICK, IRON = range(7)
    mats = [fgm(kit, "hotel_wall"), fgm(kit, "trim"),
            kit.mat("roof_slate", "#30353f", 0.62, kind="stone", tile=0.5, bump=0.5), fgm(kit, "glass_dark"),
            fgm(kit, "door"), kit.mat("chimney_brick", "#7b4a3c", 0.85, kind="brick", tile=1.0, bump=0.4),
            fgm(kit, "iron_dark")]
    bm = new_bm()
    bm_box(bm, (xc, yf + depth / 2, h / 2), (w, depth, h), mi=WALL)
    bm_box(bm, (xc, yf - 0.04, 0.3), (w + 0.1, 0.12, 0.6), mi=TRIM)
    bm_box(bm, (xc, yf - 0.06, g0 - 0.06), (w + 0.08, 0.14, 0.2), mi=TRIM)
    bm_box(bm, (xc, yf - 0.06, h - 0.36), (w + 0.12, 0.12, 0.1), mi=TRIM)
    bm_box(bm, (xc, yf - 0.16, h - 0.1), (w + 0.4, 0.34, 0.24), mi=TRIM)
    for xx, sgn in ((x0, 1), (x1, -1)):                                   # quoins
        z, k = 0.62, 0
        while z < h - 0.45:
            qw = 0.46 if k % 2 == 0 else 0.3
            bm_box(bm, (xx + sgn * (qw / 2 - 0.06), yf - 0.04, z + 0.14), (qw, 0.09, 0.26), mi=TRIM,
                   rand=rng.random())
            z, k = z + 0.31, k + 1
    ov = 0.45
    ex0, ex1, ey0, ey1, zr = x0 - ov, x1 + ov, yf - ov, yb + ov, h - 0.02
    rz, ym, rx0, rx1 = _hip_roof(bm, ex0, ex1, ey0, ey1, zr, 0.55, 0.16, ROOF)
    bm_beam(bm, (rx0, ym, rz + 0.03), (rx1, ym, rz + 0.03), 0.18, 0.1, mi=TRIM)
    for cx in (x0 + w * 0.2, x1 - w * 0.2):                               # chimney stacks with pots
        top = rz + 1.1
        bm_box(bm, (cx, ym + 1.0, (h + top) / 2), (1.1, 0.62, top - h), mi=BRICK)
        bm_box(bm, (cx, ym + 1.0, top + 0.06), (1.24, 0.74, 0.12), mi=TRIM)
        for dx in (-0.3, 0.0, 0.3):
            bm_cyl(bm, (cx + dx, ym + 1.0, top + 0.12), 0.1, rng.uniform(0.3, 0.5), 10, mi=BRICK, r2=0.08)
    slope = (rz - zr) / ((ey1 - ey0) / 2)
    for k, xd in enumerate((xc - w * 0.3, xc, xc + w * 0.3)):              # dormers on the front slope
        yd = ey0 + 1.3
        zb = zr + (yd - ey0) * slope - 0.15
        zt = zb + 1.45
        bm_box(bm, (xd, yd + 0.9, (zb + zt) / 2), (1.5, 1.8, zt - zb), mi=WALL)
        bm_poly_slab(bm, [(xd - 0.75, yd, zt), (xd + 0.75, yd, zt), (xd, yd, zt + 0.6)], 0.1, mi=WALL)
        for s in (-1, 1):
            q = [(xd + s * 0.92, yd - 0.2, zt - 0.08), (xd, yd - 0.2, zt + 0.66), (xd, yd + 2.0, zt + 0.66),
                 (xd + s * 0.92, yd + 2.0, zt - 0.08)]
            bm_poly_slab(bm, q if s > 0 else list(reversed(q)), 0.08, mi=ROOF)
        window(kit, B, bm, xd, yd, zb + 0.75, 0.75, 0.85, ("dark", "warm", "dark")[k], mi_trim=TRIM,
               mi_glass=GLASS, tag="%s_dorm%d" % (name, k))
    bm_box(bm, (xc, yf - 0.05, 1.42), (1.8, 0.12, 2.84), mi=DOOR)                  # double door + fanlight
    for dx in (-0.42, 0.42):
        bm_box(B.bm("fg_win_warm", [fgm(kit, "win_warm")], col="PRACTICAL", shadow=False), (xc + dx, yf - 0.12, 2.05),
               (0.5, 0.03, 0.9), rand=rng.random())
        bm_box(bm, (xc + dx, yf - 0.12, 0.85), (0.6, 0.04, 0.9), mi=DOOR)
    bm_box(B.bm("fg_win_warm", [fgm(kit, "win_warm")]), (xc, yf - 0.08, 3.06), (1.6, 0.03, 0.34), rand=rng.random())
    for dz in (2.86, 3.27):
        bm_box(bm, (xc, yf - 0.1, dz), (1.9, 0.1, 0.07), mi=TRIM)
    for s in (-1, 1):                                                     # porch: columns + canopy
        px = xc + s * 1.35
        bm_box(bm, (px, yf - 1.75, 0.15), (0.42, 0.42, 0.3), mi=TRIM)
        bm_cyl(bm, (px, yf - 1.75, 0.3), 0.15, 2.9, 14, mi=TRIM, r2=0.13)
        bm_box(bm, (px, yf - 1.75, 3.27), (0.38, 0.38, 0.14), mi=TRIM)
    bm_box(bm, (xc, yf - 1.0, 3.45), (3.5, 2.1, 0.24), mi=TRIM)
    bm_box(bm, (xc, yf - 1.0, 3.6), (3.6, 2.2, 0.07), mi=IRON)
    sign_text(kit, name + "_porch", label, (xc, yf - 2.07, 3.45), 0, 0.17, fgm(kit, "letters_gold"), fit=3.2)
    for s in (-1, 1):
        wall_lantern(kit, "%s_lantern_%d" % (name, s), xc + s * 1.08, yf - 0.03, 2.25, energy=14.0)
    ground = ["boarded", "dark", "blinds", "dark", "boarded", "warm"]
    first = ["dark", "warm", "dark", "flicker", "tv", "dark"]
    shut = ["open", "open", "closed", "open", "hanging", "open"]
    for k, off in enumerate((-6.6, -4.6, -2.6, 2.6, 4.6, 6.6)):
        window(kit, B, bm, xc + off * w / 17.0, yf, 1.95, 1.15, 1.7, ground[k], mi_trim=TRIM, mi_glass=GLASS,
               tag="%s_g%d" % (name, k))
    for k, off in enumerate((-6.2, -3.8, -1.4, 1.4, 3.8, 6.2)):
        window(kit, B, bm, xc + off * w / 17.0, yf, g0 + 1.25, 1.0, 2.0, first[k], shutters=shut[k],
               mi_trim=TRIM, mi_glass=GLASS, tag="%s_f%d" % (name, k))
    gutter(bm, ex0, ex1, ey0 + 0.08, zr + 0.02, IRON)
    for xx in (x0 + 0.3, xc - 2.6 * w / 17.0 + 1.0, x1 - 0.3):
        downpipe(bm, xx, ey0 + 0.08, yf, zr, IRON)
    kit.obj(name, bm, mats, bevel=0.012)
    bal = new_bm()                                                        # first-floor balcony (DRESSING)
    bm_box(bal, (xc, yf - 0.62, g0 + 0.06), (w - 0.6, 1.25, 0.14), mi=1)
    xx = x0 + 0.6
    while xx < x1 - 0.4:
        bm_beam(bal, (xx, yf, g0 - 0.6), (xx, yf - 1.05, g0 - 0.02), 0.08, 0.1, rand=rng.random())
        xx += 2.3
    kit.obj(name + "_balcony", bal, [fgm(kit, "iron_dark"), fgm(kit, "trim")], col="DRESSING", bevel=0.008)
    railing(kit, name + "_balrail", [(x0 + 0.35, yf - 0.02), (x0 + 0.35, yf - 1.2), (x1 - 0.35, yf - 1.2),
                                      (x1 - 0.35, yf - 0.02)], h=1.0, spacing=0.12, post=2.4, z=g0 + 0.13,
            col="DRESSING", iron="iron_dark")
    sign_text(kit, name + "_roofsign", label, (xc, yf - 0.3, h + 0.62), 0, 0.72, fgm(kit, "letters_white"),
              extrude=0.05, fit=w * 0.62)
    lb = new_bm()                                                          # the rail the letters stand on
    bm_box(lb, (xc, yf - 0.28, h + 0.12), (w * 0.64, 0.08, 0.08))
    for dx in (-0.45, -0.15, 0.15, 0.45):
        bm_beam(lb, (xc + dx * w * 0.62, yf - 0.28, h + 0.1), (xc + dx * w * 0.62, yf + 0.6, h + 0.55), 0.05, 0.05)
    kit.obj(name + "_signrail", lb, [fgm(kit, "iron_dark")], col="DRESSING")
    for k, off in enumerate((-6.6, -4.6)):
        awning(kit, "%s_awning_%d" % (name, k), xc + off * w / 17.0, yf, 3.05, 1.6, flap=2.0 + 3.0 * k)


def arcade(kit, B, name, x0, x1, yf, depth=10.0, label="AMUSEMENTS"):
    """An amusement arcade facing -y: thick rendered walls, a stepped false front with coping, pilasters,
    torn posters and a NEON "AMUSEMENTS" sign (one letter dead, one stuttering) edged with marquee bulbs;
    a corrugated barrel roof with real thickness; three openings with roller shutters (down / half up /
    a gap at the bottom) so the pink-lit interior of glowing cabinets spills onto the wet promenade."""
    rng = kit.rng
    w, xc, yb = x1 - x0, (x0 + x1) / 2, yf + depth
    H, rise, t = 5.2, 2.2, 0.3
    WALL, TRIM, CORR, GLASS, IRON = range(5)
    mats = [fgm(kit, "arcade_wall"), fgm(kit, "trim"), fgm(kit, "corrugated"), fgm(kit, "glass_dark"),
            fgm(kit, "iron_dark")]
    bm = new_bm()
    for xx in (x0 + t / 2, x1 - t / 2):
        bm_box(bm, (xx, yf + depth / 2, H / 2), (t, depth, H), mi=WALL)
        arc = [(xx, yf + depth * k / 16, H + rise * math.sin(math.pi * k / 16)) for k in range(17)]
        bm_poly_slab(bm, arc if xx > xc else list(reversed(arc)), t, mi=WALL)
    bm_box(bm, (xc, yb - t / 2, H / 2), (w, t, H), mi=WALL)
    ox = (x0 + w * 0.2, xc, x1 - w * 0.2)
    ow, oh = 3.0, 3.1
    edges = [x0] + [v for o in ox for v in (o - ow / 2, o + ow / 2)] + [x1]
    for a, b in zip(edges[0::2], edges[1::2]):                            # piers between the openings
        bm_box(bm, ((a + b) / 2, yf + t / 2, H / 2), (b - a, t, H), mi=WALL)
    for o in ox:
        bm_box(bm, (o, yf + t / 2, (oh + H) / 2), (ow, t, H - oh), mi=WALL)
        bm_box(bm, (o, yf - 0.05, oh + 0.08), (ow + 0.3, 0.12, 0.16), mi=TRIM)
    steps = ((0.0, 2.2, 0.9), (2.2, 4.6, 2.0), (4.6, w / 2, 3.2))           # stepped false front
    for a, b, top in steps:
        for s in (-1, 1):
            xa, xb = (x0 + a, x0 + b) if s < 0 else (x1 - b, x1 - a)
            bm_box(bm, ((xa + xb) / 2, yf + 0.18, H + top / 2), (xb - xa, 0.36, top), mi=WALL)
            bm_box(bm, ((xa + xb) / 2, yf + 0.16, H + top + 0.06), (xb - xa + 0.08, 0.52, 0.12), mi=TRIM)
    for px in (x0 + 0.2, x1 - 0.2, ox[0] + ow / 2 + 0.25, ox[1] - ow / 2 - 0.25, ox[1] + ow / 2 + 0.25,
               ox[2] - ow / 2 - 0.25):                                    # pilasters
        bm_box(bm, (px, yf - 0.06, (H + 0.9) / 2), (0.42, 0.14, H + 0.9), mi=TRIM)
    bm_box(bm, (xc, yf - 0.08, H - 0.15), (w + 0.1, 0.18, 0.22), mi=TRIM)   # cornice line
    N = 16
    for k in range(N):                                                    # corrugated barrel roof
        ya, yb2 = yf + 0.15 + (depth + 0.15) * k / N, yf + 0.15 + (depth + 0.15) * (k + 1) / N
        za = H + rise * math.sin(math.pi * k / N) + 0.04
        zb = H + rise * math.sin(math.pi * (k + 1) / N) + 0.04
        bm_poly_slab(bm, [(x0 - 0.3, ya, za), (x1 + 0.3, ya, za), (x1 + 0.3, yb2, zb), (x0 - 0.3, yb2, zb)], 0.08,
                     mi=CORR)
    gutter(bm, x0 - 0.3, x1 + 0.3, yb + 0.2, H + 0.02, IRON)
    for xx in (x0 + 0.55, x1 - 0.55):                                    # downpipes from parapet hoppers
        bm_box(bm, (xx, yf - 0.16, H + 0.55), (0.26, 0.2, 0.3), mi=IRON)
        downpipe(bm, xx, yf - 0.16, yf, H + 0.45, IRON)
    # roller shutters: down / half up / gap at the bottom
    for k, (o, open_h) in enumerate(zip(ox, (0.0, 1.55, 0.42))):
        z0 = open_h
        bm_box(bm, (o, yf + 0.14, (z0 + oh) / 2), (ow, 0.05, oh - z0), mi=CORR)
        zz = z0 + 0.05
        while zz < oh:
            bm_box(bm, (o, yf + 0.1, zz), (ow - 0.02, 0.03, 0.035), mi=CORR, rand=rng.random())
            zz += 0.1
        bm_box(bm, (o, yf + 0.1, z0 + 0.03), (ow, 0.08, 0.06), mi=IRON)
        bm_rod(bm, (o - ow / 2, yf + 0.1, oh + 0.25), (o + ow / 2, yf + 0.1, oh + 0.25), 0.2, 12, mi=IRON)
    kit.obj(name, bm, mats, bevel=0.012)
    sign_text(kit, name + "_graffiti", "KEEP OUT", (ox[0], yf + 0.08, 1.4), 0, 0.42, fgm(kit, "letters_white"),
              fit=2.4)
    # neon sign + marquee bulbs on the parapet steps
    nb, nw = text_bm(label, 1.0, outline=0.03, char_mi={2: 1, 7: 2})
    s = min(1.0, (w - 4.6) / nw)
    _op_transform(nb, matrix=Matrix.Translation((xc, yf - 0.14, H + 1.2)) @ Matrix.Scale(s, 4), verts=nb.verts)
    for k, (key, suffix) in enumerate((("neon_red", ""), ("neon_red", "_flicker"), ("neon_dead", "_dead"))):
        part = _only_mi(nb, k)
        mat = flicker_mat(kit, name + "_U", "neon_red") if k == 1 else fgm(kit, key)
        ob = kit.obj(name + "_neon" + suffix, part, [mat], col="PRACTICAL")
        ob.visible_shadow = False
        if k == 1:
            ob["emit_flicker"] = 0.95
    nb.free()
    for k, x in enumerate((xc - 2.8, xc + 2.8)):
        plight(kit, "%s_neon_light_%d" % (name, k), "POINT", (x, yf - 0.8, H + 1.2), "#ff3a5a", 14.0, radius=0.15,
               volume=0.5, keep=True)
    for a, b, top in steps:
        for sgn in (-1, 1):
            xa, xb = (x0 + a, x0 + b) if sgn < 0 else (x1 - b, x1 - a)
            n = int((xb - xa) / 0.32)
            for j in range(n + 1):
                c = (xa + (xb - xa) * j / max(1, n), yf - 0.13, H + top + 0.0)
                key = "fg_bulbs_lit" if rng.random() < 0.55 else "fg_bulbs_dead"
                bmb = (B.bm(key, [fgm(kit, "bulb_lit")], col="PRACTICAL", shadow=False, smooth=True)
                       if key == "fg_bulbs_lit" else B.bm(key, [fgm(kit, "bulb_dead")], smooth=True))
                bm_ball(bmb, c, 0.045, 8, 6, rand=rng.random())
    pb = B.bm("fg_posters", [fgm(kit, "prize")], bevel=0.003)             # torn posters on the piers
    for px in (ox[0] + ow / 2 + 0.25, ox[1] + ow / 2 + 0.25):
        for j in range(2):
            vs = bm_box(pb, (px + rng.uniform(-0.05, 0.05), yf - 0.14, 1.3 + j * 1.25), (0.34, 0.01, 0.95),
                        rand=rng.random())
            _op_rotate(pb, cent=(px, yf - 0.14, 1.3 + j * 1.25), verts=vs,
                             matrix=Matrix.Rotation(rng.uniform(-0.06, 0.06), 3, "Y"))
    # interior: glowing cabinets, a claw machine, pink and amber light
    cab = new_bm()
    sc = B.bm("fg_screens", [fgm(kit, "screen")], col="PRACTICAL", shadow=False)
    for row, yy in enumerate((yf + 2.4, yf + 5.0, yf + 7.6)):
        xx = x0 + 1.2
        while xx < x1 - 1.0:
            r = rng.random()
            bm_box(cab, (xx, yy, 0.9), (0.72, 0.75, 1.8), rand=r)
            bm_box(cab, (xx, yy - 0.42, 1.95), (0.72, 0.12, 0.28), rand=r)
            bm_box(sc, (xx, yy - 0.39, 1.35), (0.55, 0.03, 0.42), rand=rng.random())
            bm_box(sc, (xx, yy - 0.49, 1.95), (0.6, 0.03, 0.2), rand=rng.random())
            xx += rng.uniform(1.0, 1.4)
    kit.obj(name + "_cabinets", cab, [fgm(kit, "prize")], col="DRESSING", bevel=0.01)
    plight(kit, name + "_inside_pink", "POINT", (ox[1] - 1.0, yf + 3.0, 3.4), "#ff5fa2", 120.0, radius=0.3,
           volume=0.4, keep=True)
    plight(kit, name + "_inside_warm", "POINT", (ox[2], yf + 3.5, 3.6), "#ffb070", 90.0, radius=0.3, volume=0.4)


def kiosk(kit, B, name, x0, yf, w=2.7, d=2.4, h=2.7, label="ROCK", paint=0):
    """A boarded-up seafront kiosk: INDIVIDUAL vertical planks with chipped paint over a core, corner posts, a
    hatch nailed shut with diagonal boards, a fascia sign and a pyramid roof with real thickness and a finial."""
    rng = kit.rng
    xc = x0 + w / 2
    bm = new_bm()
    bm_box(bm, (xc, yf + d / 2, h / 2), (w - 0.1, d - 0.1, h), rand=slot(paint, 4, rng))
    n = int(w / 0.15)
    for k in range(n):
        bm_box(bm, (x0 + (k + 0.5) * w / n, yf + 0.03, h / 2), (w / n + 0.004, 0.04, h), rand=slot(paint, 4, rng))
    for sx in (x0 + 0.03, x0 + w - 0.03):
        n = int(d / 0.15)
        for k in range(n):
            bm_box(bm, (sx, yf + (k + 0.5) * d / n, h / 2), (0.04, d / n + 0.004, h), rand=slot(paint, 4, rng))
    for sx in (x0, x0 + w):
        for sy in (yf, yf + d):
            bm_box(bm, (sx, sy, h / 2), (0.12, 0.12, h), mi=1)
    bm_box(bm, (xc, yf - 0.03, 1.0), (w - 0.5, 0.1, 0.07), mi=1)
    bm_box(bm, (xc, yf - 0.03, 2.0), (w - 0.5, 0.1, 0.07), mi=1)
    bm_box(bm, (xc, yf - 0.05, h - 0.2), (w + 0.1, 0.08, 0.38), mi=1)
    _hip_roof(bm, x0 - 0.3, x0 + w + 0.3, yf - 0.3, yf + d + 0.3, h + 0.02, 0.8, 0.08, 2)
    bm_rod(bm, (xc, yf + d / 2, h + 1.0), (xc, yf + d / 2, h + 1.55), 0.035, 8, mi=3, r2=0.004)
    bm_ball(bm, (xc, yf + d / 2, h + 1.12), 0.08, 8, 6, mi=3)
    kit.obj(name, bm, [fgm(kit, "kiosk"), fgm(kit, "trim"), kit.mat("roof_slate", "#30353f", 0.62, kind="stone",
                                                                    tile=0.5, bump=0.5), fgm(kit, "iron_dark")],
            bevel=0.008)
    bb = B.bm("fg_boards", [fgm(kit, "boards")], bevel=0.006)
    for k in range(4):
        zz = 1.15 + k * 0.24
        vs = bm_box(bb, (xc, yf - 0.06, zz), (w - 0.4, 0.035, 0.18), rand=rng.random())
        _op_rotate(bb, cent=(xc, yf - 0.06, zz), verts=vs,
                         matrix=Matrix.Rotation(rng.uniform(-0.2, 0.2), 3, "Y"))
    sign_text(kit, name + "_sign", label, (xc, yf - 0.1, h - 0.2), 0, 0.26, fgm(kit, "letters_white"), fit=w - 0.3)


def bench(kit, name, x, y, yaw=0.0, L=1.9, col="SOLID"):
    """Seafront bench: cast-iron ends and INDIVIDUAL slats (rand tint each). Front faces -y turned by yaw."""
    rng = kit.rng
    f = LF((x, y, 0.0), yaw)
    bm = new_bm()
    for sx in (-L / 2 + 0.12, L / 2 - 0.12):
        f.beam(bm, (sx, -0.25, 0.0), (sx, -0.22, 0.45), 0.05, 0.06)
        f.beam(bm, (sx, 0.22, 0.0), (sx, 0.18, 0.45), 0.05, 0.06)
        f.beam(bm, (sx, 0.18, 0.45), (sx, 0.32, 0.9), 0.05, 0.06)
        f.beam(bm, (sx, -0.3, 0.66), (sx, 0.22, 0.68), 0.05, 0.05)
        f.beam(bm, (sx, -0.25, 0.45), (sx, 0.22, 0.45), 0.05, 0.05)
        f.beam(bm, (sx, -0.27, 0.45), (sx, -0.3, 0.66), 0.04, 0.04)
    for k in range(5):
        f.box(bm, (0, -0.2 + k * 0.1, 0.48), (L, 0.075, 0.035), mi=1, rand=rng.random())
    for k in range(3):
        yy, zz = 0.215 + k * 0.035, 0.58 + k * 0.11
        f.box(bm, (0, yy, zz), (L, 0.03, 0.085), mi=1, rand=rng.random())
    return kit.obj(name, bm, [fgm(kit, "iron_dark"), fgm(kit, "slat")], col=col, bevel=0.006)


def litter_bin(kit, name, x, y):
    bm = new_bm()
    r = kit.rng.random()
    bm_cyl(bm, (x, y, 0.0), 0.26, 0.85, 16, rand=r)
    for zz in (0.1, 0.45, 0.8):
        bm_cyl(bm, (x, y, zz), 0.28, 0.06, 16, rand=r)
    bm_cyl(bm, (x, y, 0.85), 0.29, 0.06, 16, r2=0.2, rand=r)
    return kit.obj(name, bm, [fgm(kit, "iron")], bevel=0.005)


def shelter(kit, B, name, xc, yf, w=6.4, d=3.0):
    """A Victorian promenade shelter: stone plinth, glazed back screen in iron frames, fluted iron columns,
    a hipped roof with real thickness and a scalloped valance, and a slatted bench inside."""
    rng = kit.rng
    yb = yf + d
    bm = new_bm()                                       # 0 stone, 1 iron, 2 glass, 3 roof, 4 trim
    bm_box(bm, (xc, yf + d / 2, 0.15), (w + 0.4, d + 0.4, 0.3))
    bm_box(bm, (xc, yb - 0.12, 0.65), (w, 0.24, 0.7))
    bm_box(bm, (xc, yb - 0.12, 2.05), (w, 0.05, 2.1), mi=2)
    k = 0
    while k <= 8:
        xx = xc - w / 2 + w * k / 8
        bm_box(bm, (xx, yb - 0.12, 2.05), (0.06, 0.1, 2.1), mi=1)
        k += 1
    for zz in (1.0, 2.05, 3.1):
        bm_box(bm, (xc, yb - 0.12, zz), (w, 0.1, 0.06), mi=1)
    for s in (-1, 1):
        bm_box(bm, (xc + s * (w / 2 - 0.05), yf + d / 2 + 0.3, 1.7), (0.05, d - 0.6, 2.8), mi=2)
        bm_box(bm, (xc + s * (w / 2 - 0.05), yf + d / 2 + 0.3, 3.1), (0.1, d - 0.6, 0.08), mi=1)
    for px in (xc - w / 2 + 0.2, xc - w / 6, xc + w / 6, xc + w / 2 - 0.2):
        bm_box(bm, (px, yf + 0.2, 0.42), (0.3, 0.3, 0.24), mi=1)
        bm_cyl(bm, (px, yf + 0.2, 0.54), 0.08, 2.5, 12, mi=1, r2=0.065)
        for j in range(6):
            a = j * math.pi / 3
            bm_rod(bm, (px + 0.078 * math.cos(a), yf + 0.2 + 0.078 * math.sin(a), 0.6),
                   (px + 0.064 * math.cos(a), yf + 0.2 + 0.064 * math.sin(a), 2.95), 0.012, 4, mi=1)
        bm_cyl(bm, (px, yf + 0.2, 3.0), 0.1, 0.16, 12, mi=1, r2=0.17)
    bm_box(bm, (xc, yf + 0.2, 3.2), (w + 0.2, 0.22, 0.2), mi=1)
    _hip_roof(bm, xc - w / 2 - 0.45, xc + w / 2 + 0.45, yf - 0.45, yb + 0.45, 3.3, 0.6, 0.1, 3)
    n = int((w + 0.9) / 0.22)                                         # scalloped valance
    for j in range(n):
        xa = xc - w / 2 - 0.45 + j * (w + 0.9) / n
        xb = xa + (w + 0.9) / n
        xm = (xa + xb) / 2
        pts = [(xa, yf - 0.47, 3.3)] + [(xm - (xb - xa) / 2 * math.cos(math.pi * i / 5), yf - 0.47,
                                         3.3 - 0.2 - 0.08 * math.sin(math.pi * i / 5)) for i in range(1, 5)] \
            + [(xb, yf - 0.47, 3.3)]
        bm_poly_slab(bm, pts, 0.03, mi=4, rand=rng.random())
    kit.obj(name, bm, [fgm(kit, "stone"), fgm(kit, "iron"), fgm(kit, "glass_dark"),
                       kit.mat("roof_slate", "#30353f", 0.62, kind="stone", tile=0.5, bump=0.5), fgm(kit, "trim")],
            bevel=0.01)
    bench(kit, name + "_bench", xc, yb - 0.6, 180.0, L=w - 1.2, col="DRESSING")
    lb = new_bm()
    bm_rod(lb, (xc, yf + d / 2, 3.3), (xc, yf + d / 2, 2.75), 0.012, 4)
    bm_box(lb, (xc, yf + d / 2, 2.6), (0.24, 0.24, 0.3))
    kit.obj(name + "_lantern", lb, [fgm(kit, "globe_dead")], col="DRESSING")


# ---------------------------------------------------------------------------------------------- rides
def ferris_wheel(kit, B, name, c=(11.0, -26.0, 8.5), R=7.2, n=16, half=0.95, speed=0.012, lit=0.3):
    """A big wheel whose disc faces +-x: two trussed rims (outer + inner ring with zig-zag lacing), spokes to a
    hub, cross-bars carrying n gondolas that hang level and sway ("hang", parented to the wheel), festoon
    bulbs on the spokes (a few still lit), turning very slowly ("wheel"). The static A-frames are SOLID, one
    object per side so each blocker box stays a thin slab; the axle and the moving parts are DRESSING."""
    rng = kit.rng
    cx, cy, cz = c
    for s in (-1, 1):
        x = cx + s * (half + 0.55)
        bm = new_bm()
        foot = 5.2

        def leg_y(z, sy):
            u = z / (cz - 0.1)
            return cy + sy * (foot * (1 - u) + 0.25 * u)
        for sy in (-1, 1):
            bm_beam(bm, (x, leg_y(0, sy), 0.0), (x, leg_y(cz - 0.1, sy), cz - 0.1), 0.26, 0.26, rand=rng.random())
            bm_box(bm, (x, leg_y(0, sy), 0.12), (0.75, 0.75, 0.24), mi=1)
        for z0, z1 in ((0.4, 2.8), (2.8, 5.5), (5.5, 7.6)):
            bm_beam(bm, (x, leg_y(z0, -1), z0), (x, leg_y(z1, 1), z1), 0.1, 0.1, rand=rng.random())
            bm_beam(bm, (x, leg_y(z0, 1), z0), (x, leg_y(z1, -1), z1), 0.1, 0.1, rand=rng.random())
            bm_beam(bm, (x, leg_y(z1, -1), z1), (x, leg_y(z1, 1), z1), 0.12, 0.12, rand=rng.random())
        bm_box(bm, (x, cy, cz), (0.5, 0.75, 0.75), rand=rng.random())
        kit.obj("%s_frame_%d" % (name, s), bm, [fgm(kit, "steel_white"), fgm(kit, "concrete")], bevel=0.01)
    ab = new_bm()
    bm_rod(ab, (cx - half - 0.85, cy, cz), (cx + half + 0.85, cy, cz), 0.17, 16)
    kit.obj(name + "_axle", ab, [fgm(kit, "iron_dark")], col="DRESSING", smooth=True)
    bm = new_bm()                                      # the turning wheel, in its own frame (origin = axle)
    N = 48
    for sx in (-half, half):
        out = [(sx, R * math.cos(2 * math.pi * k / N), R * math.sin(2 * math.pi * k / N)) for k in range(N)]
        inn = [(sx, (R - 0.62) * math.cos(2 * math.pi * k / N), (R - 0.62) * math.sin(2 * math.pi * k / N))
               for k in range(N)]
        for k in range(N):
            j = (k + 1) % N
            bm_beam(bm, out[k], out[j], 0.13, 0.13, rand=rng.random())
            bm_beam(bm, inn[k], inn[j], 0.09, 0.09, rand=rng.random())
            bm_beam(bm, out[k] if k % 2 == 0 else inn[k], inn[j] if k % 2 == 0 else out[j], 0.045, 0.045,
                    rand=rng.random())
            if k % 3 == 0:
                bm_beam(bm, out[k], inn[k], 0.05, 0.05, rand=rng.random())
        for k in range(n * 2):
            a = 2 * math.pi * k / (n * 2)
            hub = (sx * 0.7, 0.55 * math.cos(a), 0.55 * math.sin(a))
            tip = (sx, (R - 0.62) * math.cos(a), (R - 0.62) * math.sin(a))
            bm_rod(bm, hub, tip, 0.04 if k % 2 == 0 else 0.025, 6, rand=rng.random())
            if k % 2 == 0:
                for b in range(1, 8):                                   # festoon bulbs along the spoke
                    p = Vector(hub).lerp(Vector(tip), b / 8.0) + Vector((0.0, 0.0, -0.06))
                    bm_ball(bm, p, 0.055, 6, 4, mi=1 if rng.random() < lit else 2, rand=rng.random())
    bm_rod(bm, (-half - 0.25, 0, 0), (half + 0.25, 0, 0), 0.5, 16)
    for sx in (-half * 0.8, half * 0.8):
        bm_rod(bm, (sx - 0.05, 0, 0), (sx + 0.05, 0, 0), 0.85, 20)
    for j in range(n):
        a = 2 * math.pi * (j + 0.5) / n
        p = (R * math.cos(a), R * math.sin(a))
        bm_rod(bm, (-half, p[0], p[1]), (half, p[0], p[1]), 0.05, 8, rand=rng.random())
    wo = kit.obj(name + "_wheel", bm, [fgm(kit, "steel_white"), fgm(kit, "bulb_lit"), fgm(kit, "bulb_dead")],
                 col="DRESSING")
    wo.location = c
    wo["wheel"] = speed
    for j in range(n):                                    # gondolas: pivot at the cross-bar, car hangs below
        a = 2 * math.pi * (j + 0.5) / n
        gb = new_bm()
        r = slot(j % 6, 6, rng)
        bm_rod(gb, (-0.6, 0, 0), (0.6, 0, 0), 0.055, 8, rand=r)
        for sx in (-0.52, 0.52):
            bm_rod(gb, (sx, 0, 0), (sx, 0, -0.38), 0.025, 6, rand=r)
        bm_box(gb, (0, 0, -0.38), (1.3, 1.15, 0.05), mi=1, rand=r)
        bm_box(gb, (0, 0, -0.33), (0.5, 0.5, 0.08), mi=1, rand=r)
        for sx in (-0.56, 0.56):
            for sy in (-0.48, 0.48):
                bm_rod(gb, (sx, sy, -0.4), (sx, sy * 0.9, -0.76), 0.015, 4, rand=r)
        bm_box(gb, (0, 0, -0.98), (1.24, 0.94, 0.45), rand=r)
        bm_box(gb, (0, 0, -0.75), (1.3, 1.0, 0.05), rand=r)
        for sy in (-0.3, 0.3):
            bm_box(gb, (0, sy, -0.8), (1.1, 0.26, 0.1), mi=1, rand=r)
        bm_rod(gb, (-0.55, 0.0, -0.62), (0.55, 0.0, -0.62), 0.015, 6, rand=r)
        go = kit.obj("%s_gondola_%02d" % (name, j), gb, [fgm(kit, "gondola"), fgm(kit, "hood")], col="DRESSING",
                     bevel=0.01)
        go.parent = wo
        go.location = (0.0, R * math.cos(a), R * math.sin(a))
        go["hang"] = rng.uniform(2.0, 4.5)
    return wo


def helter_skelter(kit, B, name, cx, cy, h=10.5, r0=2.1, r1=1.35, turns=2.5, exit_deg=0.0):
    """A striped helter-skelter: a tapering 16-sided tower (stripes = per-face palette slots), trim bands, a
    railed gallery, a striped cone roof with a pennant, and a spiral slide swept as a real U-section (floor +
    lips + underside) on brackets, ending in a run-out ramp and a stack of coir mats."""
    rng = kit.rng
    N = 16

    def rad(z):
        return r0 + (r1 - r0) * z / h
    bm = new_bm()                                             # 0 stripes, 1 slide, 2 trim, 3 iron
    layer = bm.faces.layers.float.get("rand")
    bot = [bm.verts.new((cx + r0 * math.cos(2 * math.pi * k / N), cy + r0 * math.sin(2 * math.pi * k / N), 0.0))
           for k in range(N)]
    top = [bm.verts.new((cx + r1 * math.cos(2 * math.pi * k / N), cy + r1 * math.sin(2 * math.pi * k / N), h))
           for k in range(N)]
    for k in range(N):
        j = (k + 1) % N
        f = bm.faces.new((bot[k], bot[j], top[j], top[k]))
        f[layer] = slot(k % 2, 2, rng)
    bm.faces.new(top)
    bm.faces.new(list(reversed(bot)))
    for zz in (0.05, 3.5, 7.0):
        bm_cyl(bm, (cx, cy, zz), rad(zz) + 0.05, 0.12, N, mi=2)
    bm_cyl(bm, (cx, cy, h), r1 + 0.7, 0.14, N, mi=2)
    a0 = exit_deg * D2R + turns * 2 * math.pi
    M = int(turns * 40)
    prev = None
    for i in range(M + 1):
        t = i / M
        z = (h - 0.35) * (1 - t) + 0.42 * t
        a = a0 - t * turns * 2 * math.pi
        ca, sa = math.cos(a), math.sin(a)
        rin = rad(z) + 0.12
        rout = rin + 0.95
        prof = [(rin, z + 0.14), (rin + 0.04, z), (rout - 0.04, z - 0.04), (rout, z + 0.3), (rout + 0.05, z + 0.3),
                (rout + 0.05, z - 0.14), (rin, z - 0.1)]
        ring = [bm.verts.new((cx + rr * ca, cy + rr * sa, zz)) for rr, zz in prof]
        if prev is not None:
            rr = slot(0, 1, rng)
            for k in range(len(ring)):
                j = (k + 1) % len(ring)
                f = bm.faces.new((prev[k], prev[j], ring[j], ring[k]))
                f.material_index = 1
                f[layer] = rr
        else:
            bm.faces.new(ring).material_index = 1
        if i % 16 == 8:                                               # brackets back to the tower
            bm_beam(bm, (cx + rad(z) * ca, cy + rad(z) * sa, z - 0.6),
                    (cx + (rout + 0.02) * ca, cy + (rout + 0.02) * sa, z - 0.15), 0.06, 0.08, mi=3)
            bm_beam(bm, (cx + rad(z) * ca, cy + rad(z) * sa, z - 0.12),
                    (cx + (rout + 0.02) * ca, cy + (rout + 0.02) * sa, z - 0.15), 0.06, 0.06, mi=3)
        prev = ring
    bm.faces.new(list(reversed(prev))).material_index = 1
    ae = exit_deg * D2R
    dx, dy = math.sin(ae), -math.cos(ae)                              # clockwise descent: the run-out heads here
    rm = rad(0.4) + 0.12 + 0.47
    ex, ey = cx + rm * math.cos(ae), cy + rm * math.sin(ae)
    bm_beam(bm, (ex, ey, 0.32), (ex + dx * 1.7, ey + dy * 1.7, 0.16), 0.95, 0.12, mi=1, rand=rng.random())
    for k in range(4):
        bm_box(bm, (ex + dx * 2.2, ey + dy * 2.2, 0.05 + k * 0.07), (0.8, 0.5, 0.06), mi=2, rand=rng.random())
    kit.obj(name, bm, [fgm(kit, "helter"), fgm(kit, "slide"), fgm(kit, "trim"), fgm(kit, "iron_dark")],
            bevel=0.008)
    tb = new_bm()                                                     # gallery posts + cone roof (DRESSING)
    for k in range(6):
        a = 2 * math.pi * k / 6
        bm_rod(tb, (cx + (r1 + 0.55) * math.cos(a), cy + (r1 + 0.55) * math.sin(a), h + 0.14),
               (cx + (r1 + 0.55) * math.cos(a), cy + (r1 + 0.55) * math.sin(a), h + 1.95), 0.05, 6, mi=2)
    ring = [tb.verts.new((cx + (r1 + 0.85) * math.cos(2 * math.pi * k / N),
                          cy + (r1 + 0.85) * math.sin(2 * math.pi * k / N), h + 1.9)) for k in range(N)]
    apex = tb.verts.new((cx, cy, h + 3.7))
    lay = tb.faces.layers.float.get("rand")
    for k in range(N):
        f = tb.faces.new((ring[k], ring[(k + 1) % N], apex))
        f[lay] = slot(k % 2, 2, rng)
    tb.faces.new(list(reversed(ring)))
    bm_rod(tb, (cx, cy, h + 3.6), (cx, cy, h + 5.0), 0.03, 6, mi=2)
    kit.obj(name + "_roof", tb, [fgm(kit, "helter"), fgm(kit, "slide"), fgm(kit, "iron_dark")], col="DRESSING",
            bevel=0.006)
    railing(kit, name + "_gallery", [(cx + (r1 + 0.62) * math.cos(2 * math.pi * k / 10),
                                      cy + (r1 + 0.62) * math.sin(2 * math.pi * k / 10)) for k in range(11)],
            h=0.95, spacing=0.13, post=1.0, z=h + 0.14, col="DRESSING", finials=False)
    pn = new_bm()
    bm_poly_slab(pn, [(0, 0, 0), (-0.08, 0, -0.95), (-0.42, 0, 0)], 0.01, rand=0.1)
    po = kit.obj(name + "_pennant", pn, [fgm(kit, "canvas")], col="DRESSING")
    po.location = (cx, cy, h + 4.95)
    po.rotation_euler = (0.0, -math.pi / 2, 0.6)
    po["flap"] = 16.0
    sign_text(kit, name + "_sign", "HELTER SKELTER", (cx + (r0 + 0.04) * math.cos(ae + 1.2),
                                                       cy + (r0 + 0.04) * math.sin(ae + 1.2), 2.6),
              (ae + 1.2) / D2R + 90.0, 0.26, fgm(kit, "letters_gold"), fit=2.4)
    gb = new_bm()                                                     # someone left the top light on
    bm_box(gb, (cx + (r1 + 0.02) * math.cos(ae + 2.2), cy + (r1 + 0.02) * math.sin(ae + 2.2), h - 0.9),
           (0.45, 0.45, 0.7))
    glow_obj(kit, name + "_window", gb, fgm(kit, "win_warm"), smooth=False)


# ---------------------------------------------------------------------------------------------- end platform
def fortune_kiosk(kit, B, name, origin, yaw):
    """Madame Zora's booth: purple boards with gold stars, an open window with drawn curtains, a crystal ball
    glowing on a table inside (violet light + a tiny cyan one), an onion dome and a swinging hanging sign."""
    rng = kit.rng
    f = LF(origin, yaw)
    W, D, H = 2.6, 2.3, 2.5
    bm = new_bm()
    pr = slot(4, 6, rng)
    t = 0.12
    f.box(bm, (0, D - t / 2, H / 2), (W, t, H), rand=pr)
    for sx in (-1, 1):
        f.box(bm, (sx * (W / 2 - t / 2), D / 2, H / 2), (t, D, H), rand=pr)
        f.box(bm, (sx * 0.88, t / 2, 1.5), (W / 2 - 0.5 - 0.06, t, 1.0), rand=pr)
    f.box(bm, (0, t / 2, 0.5), (W, t, 1.0), rand=pr)
    f.box(bm, (0, t / 2, 2.25), (W, t, 0.5), rand=pr)
    nb = int(W / 0.16)
    for k in range(nb):                                                  # boards on the front
        if abs(-W / 2 + (k + 0.5) * W / nb) < 0.55:
            continue
        f.box(bm, (-W / 2 + (k + 0.5) * W / nb, -0.015, H / 2), (W / nb + 0.004, 0.03, H), rand=slot(4, 6, rng))
    for sx in (-1, 1):
        for sy in (0.0, D):
            f.box(bm, (sx * W / 2, sy, H / 2), (0.14, 0.14, H), mi=1)
            f.ball(bm, (sx * W / 2, sy, H + 0.12), 0.08, 8, 6, mi=1)
    f.box(bm, (0, D / 2, H + 0.08), (W + 0.3, D + 0.3, 0.16), mi=1)
    f.box(bm, (0, -0.1, 1.02), (1.2, 0.25, 0.05), mi=1)
    for zz in (1.0, 2.0):
        f.box(bm, (0, -0.03, zz), (1.2, 0.08, 0.07), mi=1)
    prof = [(1.25, 0.0), (1.35, 0.15), (1.22, 0.45), (0.92, 0.8), (0.55, 1.1), (0.22, 1.35), (0.05, 1.6)]
    for (ra, za), (rb, zb) in zip(prof[:-1], prof[1:]):                 # onion dome
        cc = f.p((0, D / 2, H + 0.16 + za))
        bm_cyl(bm, cc, ra, zb - za, 16, mi=2, r2=rb, rand=pr)
    f.rod(bm, (0, D / 2, H + 1.7), (0, D / 2, H + 2.15), 0.03, 6, mi=1, r2=0.004)
    f.ball(bm, (0, D / 2, H + 1.82), 0.07, 8, 6, mi=1)
    kit.obj(name, bm, [fgm(kit, "stall"), fgm(kit, "letters_gold"), fgm(kit, "stall")], bevel=0.008)
    sign_text(kit, name + "_sign", "FORTUNES", f.p((0, -0.06, 2.25)), yaw, 0.28, fgm(kit, "letters_gold"),
              fit=W - 0.4)
    st = B.bm("fg_stars", [fgm(kit, "letters_gold")])
    for sx in (-1, 1):
        for zz in (0.6, 1.5):
            c = Vector(f.p((sx * (W / 2 + 0.005), D / 2 + rng.uniform(-0.4, 0.4), zz)))
            pts = []
            for k in range(10):
                a = math.pi / 2 + k * math.pi / 5
                rr = 0.15 if k % 2 == 0 else 0.06
                d = Vector(f.M.to_3x3() @ Vector((0.0, 1.0, 0.0))) * (rr * math.cos(a))
                pts.append(c + d + Vector((0, 0, rr * math.sin(a))) + Vector(f.M.to_3x3() @ Vector((sx * 0.01, 0, 0))))
            bm_poly_slab(st, pts if sx > 0 else list(reversed(pts)), 0.01)
    cm = B.bm("fg_curtains", [fgm(kit, "curtain")])
    for sx in (-1, 1):
        f.box(cm, (sx * 0.42, 0.2, 1.5), (0.32, 0.04, 1.0), rand=slot(3, 4, rng))
    tb = new_bm()
    f.box(tb, (0, 0.85, 0.45), (0.9, 0.6, 0.9), rand=0.6)
    kit.obj(name + "_table", tb, [fgm(kit, "curtain")], col="DRESSING")
    c = f.p((0, 0.8, 1.04))
    gb = new_bm()
    bm_ball(gb, c, 0.13, 16, 10)
    glow_obj(kit, name + "_crystal", gb, fgm(kit, "crystal"))
    plight(kit, name + "_crystal_light", "POINT", (c[0], c[1], c[2] + 0.05), "#5fffe0", 5.0, radius=0.12,
           volume=0.3, keep=True)
    plight(kit, name + "_violet", "POINT", f.p((0.3, 1.5, 2.1)), "#b07bff", 22.0, radius=0.08, volume=0.35,
           keep=True)
    hb = new_bm()                                                       # hanging sign on a bracket: sways
    for sx in (-0.28, 0.28):
        bm_rod(hb, (sx, 0, 0), (sx, 0, -0.3), 0.006, 4)
    bm_box(hb, (0, 0, -0.52), (0.75, 0.04, 0.42), rand=slot(4, 6, rng))
    ho = kit.obj(name + "_hangsign", hb, [fgm(kit, "stall")], col="DRESSING")
    ho.location = f.p((-W / 2 - 0.55, -0.35, 2.3))
    ho.rotation_euler = (0.0, 0.0, yaw * D2R)
    ho["sway"] = 6.0
    bk = new_bm()
    f.beam(bk, (-W / 2, -0.35, 2.32), (-W / 2 - 0.9, -0.35, 2.32), 0.04, 0.05)
    kit.obj(name + "_bracket", bk, [fgm(kit, "iron_dark")], col="DRESSING")
    txt = sign_text(kit, name + "_zora", "MADAME ZORA", (0, -0.025, -0.52), 0, 0.09, fgm(kit, "letters_gold"),
                    fit=0.68)
    for o in txt:
        o.parent = ho


def bait_shed(kit, B, name, origin, yaw):
    """A corrugated-iron bait shed: thick walls round a real window opening, plank door, mono-pitch roof, a
    failing fluorescent tube inside that stutters with its light, a sign, rods and a crab pot."""
    rng = kit.rng
    f = LF(origin, yaw)
    W, D, H = 2.4, 2.6, 2.4
    t = 0.1
    bm = new_bm()
    f.box(bm, (0, D - t / 2, H / 2), (W, t, H))
    for sx in (-1, 1):
        f.box(bm, (sx * (W / 2 - t / 2), D / 2, H / 2), (t, D, H))
    f.box(bm, (-0.45, t / 2, 0.5), (1.5, t, 1.0))
    f.box(bm, (-0.45, t / 2, 2.15), (1.5, t, 0.5))
    f.box(bm, (-1.1, t / 2, 1.45), (0.2, t, 0.9))
    f.box(bm, (0.2, t / 2, 1.45), (0.2, t, 0.9))
    f.box(bm, (0.75, t / 2, 2.25), (0.9, t, 0.3))
    for k in range(5):                                                   # plank door
        f.box(bm, (0.38 + k * 0.165, t / 2, 1.05), (0.17, t, 2.1), mi=2, rand=rng.random())
    f.slab(bm, [(-W / 2 - 0.2, -0.3, H + 0.15), (W / 2 + 0.2, -0.3, H + 0.15), (W / 2 + 0.2, D + 0.2, H - 0.15),
                (-W / 2 - 0.2, D + 0.2, H - 0.15)], 0.07)
    for dz in (1.0, 1.9):
        f.box(bm, (-0.45, -0.02, dz), (1.1, 0.06, 0.06), mi=1)
    for dx in (-1.0, -0.45, 0.1):
        f.box(bm, (dx, -0.02, 1.45), (0.06, 0.06, 0.9), mi=1)
    kit.obj(name, bm, [fgm(kit, "corrugated"), fgm(kit, "trim"), fgm(kit, "boards")], bevel=0.006)
    sign_text(kit, name + "_sign", "BAIT & TACKLE", f.p((0, -0.05, 2.15 + 0.0)), yaw, 0.2, fgm(kit, "letters_white"),
              fit=W - 0.3)
    a, b = f.p((-0.95, 0.5, H - 0.25)), f.p((0.05, 0.5, H - 0.25))
    tb = new_bm()
    bm_rod(tb, a, b, 0.02, 8)
    to = glow_obj(kit, name + "_tube", tb, flicker_mat(kit, name + "_tube", "tube"))
    lt = plight(kit, name + "_tubelight", "AREA", f.p((-0.45, 0.5, H - 0.3)), "#cfffe6", 28.0, volume=0.25, keep=True,
                rot=(math.pi, 0.0, 0.0), size=0.9)
    ph = rng.uniform(0, 6)
    for o in (to, lt):
        o["emit_flicker"], o["phase"] = 0.7, ph
    rb = B.bm("fg_props_iron", [fgm(kit, "iron_dark")])
    for k in range(3):
        f.rod(rb, (W / 2 + 0.1 + k * 0.08, -0.15, 0.0), (W / 2 - 0.05 + k * 0.1, -0.05, 2.3), 0.01, 4)
    cp = f.p((-W / 2 - 0.5, -0.4, 0.0))
    for k in range(8):
        a = 2 * math.pi * k / 8
        bm_rod(rb, (cp[0] + 0.3 * math.cos(a), cp[1] + 0.3 * math.sin(a), 0.0),
               (cp[0] + 0.24 * math.cos(a), cp[1] + 0.24 * math.sin(a), 0.4), 0.008, 4)
    bm_cyl(rb, (cp[0], cp[1], 0.0), 0.31, 0.03, 12)
    bm_cyl(rb, (cp[0], cp[1], 0.38), 0.25, 0.03, 12)


def wheel_booth(kit, B, name, origin, yaw):
    """The big wheel's operator booth: dark window, a red warning lamp still lit, BIG WHEEL sign, and rope
    stanchions sagging across the queue."""
    rng = kit.rng
    f = LF(origin, yaw)
    bm = new_bm()
    f.box(bm, (0, 0.8, 1.1), (1.5, 1.5, 2.2), rand=slot(2, 6, rng))
    f.box(bm, (0, 0.8, 2.3), (1.8, 1.8, 0.16), mi=1)
    f.box(bm, (0, 0.03, 1.45), (1.0, 0.04, 0.7), mi=2)
    for dz in (1.08, 1.82):
        f.box(bm, (0, -0.0, dz), (1.1, 0.08, 0.07), mi=1)
    kit.obj(name, bm, [fgm(kit, "stall"), fgm(kit, "trim"), fgm(kit, "glass_dark")], bevel=0.008)
    sign_text(kit, name + "_sign", "BIG WHEEL", f.p((0, -0.05, 2.0)), yaw, 0.17, fgm(kit, "letters_gold"), fit=1.2)
    c = f.p((0.6, 0.05, 2.5))
    lb = new_bm()
    bm_ball(lb, c, 0.07, 10, 7)
    glow_obj(kit, name + "_lamp", lb, fgm(kit, "red_lamp"))
    plight(kit, name + "_lamp_light", "POINT", c, "#ff2a1a", 3.0, radius=0.05, volume=0.6, keep=True)
    rb = B.bm("fg_props_iron", [fgm(kit, "iron_dark")])
    posts = [f.p((-0.3 - k * 1.2, -0.9, 0.0)) for k in range(4)]
    for p in posts:
        bm_cyl(rb, p, 0.03, 0.95, 8)
        bm_cyl(rb, p, 0.15, 0.04, 12)
        bm_ball(rb, (p[0], p[1], 0.98), 0.045, 8, 6)
    for p, q in zip(posts[:-1], posts[1:]):
        kit.rope(name + "_rope_%d" % int(p[0] * 10 + p[1]), [(p[0], p[1], 0.9),
                                                             ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 0.62),
                                                             (q[0], q[1], 0.9)], 0.02, fgm(kit, "rope"))


def coin_telescope(kit, name, x, y, yaw):
    """A seafront coin telescope on a pedestal, tilted out to sea (painted iron, brass eyepiece)."""
    f = LF((x, y, 0.0), yaw)
    bm = new_bm()
    r = kit.rng.random()
    bm_cyl(bm, (x, y, 0.0), 0.26, 0.08, 16, rand=r)
    bm_cyl(bm, (x, y, 0.08), 0.13, 0.95, 16, r2=0.09, rand=r)
    f.box(bm, (0, 0, 1.12), (0.26, 0.2, 0.24), rand=r)
    f.box(bm, (0, 0, 1.28), (0.32, 0.08, 0.08), rand=r)
    f.rod(bm, (0, 0.25, 1.3), (0, -0.55, 1.42), 0.08, 16, rand=r, r2=0.1)
    f.rod(bm, (0, 0.25, 1.3), (0, 0.38, 1.28), 0.04, 12, mi=1)
    f.rod(bm, (0, -0.55, 1.42), (0, -0.6, 1.43), 0.11, 16, mi=1)
    return kit.obj(name, bm, [fgm(kit, "iron"), fgm(kit, "letters_gold")], bevel=0.006)


def life_ring(kit, name, x, y, yaw):
    """A life ring in its post-mounted holder: a real torus in four alternating painted quarters."""
    f = LF((x, y, 0.0), yaw)
    bm = new_bm()
    f.box(bm, (0, 0.1, 0.75), (0.12, 0.12, 1.5), mi=1)
    f.box(bm, (0, 0.06, 1.45), (0.85, 0.06, 0.1), mi=1)
    kit.obj(name + "_post", bm, [fgm(kit, "iron_dark"), fgm(kit, "boards")], bevel=0.008)
    rb = new_bm()
    lay = rb.faces.layers.float.get("rand")
    R, r, U, V = 0.32, 0.075, 32, 10
    c = Vector(f.p((0, -0.02, 1.0)))
    ax = Vector(f.M.to_3x3() @ Vector((1.0, 0.0, 0.0)))
    nrm = Vector(f.M.to_3x3() @ Vector((0.0, -1.0, 0.0)))
    up = Vector((0.0, 0.0, 1.0))
    rings = []
    for i in range(U):
        a = 2 * math.pi * i / U
        d = ax * math.cos(a) + up * math.sin(a)
        rings.append([rb.verts.new(c + d * (R + r * math.cos(2 * math.pi * j / V)) +
                                   nrm * (r * math.sin(2 * math.pi * j / V))) for j in range(V)])
    for i in range(U):
        for j in range(V):
            fc = rb.faces.new((rings[i][j], rings[(i + 1) % U][j], rings[(i + 1) % U][(j + 1) % V],
                               rings[i][(j + 1) % V]))
            fc[lay] = slot((i * 4 // U) % 2, 2, kit.rng)
    kit.obj(name, rb, [fgm(kit, "lifering")], col="DRESSING", smooth=True)


# ---------------------------------------------------------------------------------------------- sea
def buoy(kit, name, x, y, water_z, color="#b8322c", blink=None, light_color="#ff2a1a", phase=0.0):
    """A channel buoy that bobs: hull, cage tower, top mark and (optionally) a lamp that blinks with a real
    light; lamp and light are parented to the hull so they ride the swell with it."""
    rng = kit.rng
    bm = new_bm()
    r = rng.random()
    bm_cyl(bm, (0, 0, -0.7), 0.6, 1.1, 20, rand=r)
    bm_cyl(bm, (0, 0, 0.4), 0.6, 0.25, 20, r2=0.3, rand=r)
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        bm_beam(bm, (0.42 * math.cos(a), 0.42 * math.sin(a), 0.6), (0.12 * math.cos(a), 0.12 * math.sin(a), 2.0),
                0.05, 0.05, mi=1)
    bm_cyl(bm, (0, 0, 2.0), 0.2, 0.06, 12, mi=1)
    bm_cyl(bm, (0, 0, 2.35), 0.14, 0.05, 12, mi=1)
    col = kit.mat("fg_buoy_" + color, color, 0.5, kind="rust", tile=0.5, wear=0.5, world=False, moss=0.0)
    ob = kit.obj(name, bm, [col, fgm(kit, "iron_dark")], col="DRESSING", bevel=0.01)
    ob.location = (x, y, water_z)
    ob["bob"] = 1.4
    if blink:
        lb = new_bm()
        bm_cyl(lb, (0, 0, 2.06), 0.11, 0.28, 12)
        lo = glow_obj(kit, name + "_lamp", lb, flicker_mat(kit, name + "_lamp", "red_lamp"))
        lo.parent = ob
        lt = plight(kit, name + "_light", "POINT", (0, 0, 2.22), light_color, 40.0, radius=0.08, volume=1.0,
                    keep=True)
        lt.parent = ob
        for o in (lo, lt):
            o["blink"], o["phase"] = blink, phase
    return ob


def wreck(kit, name, x, y, z, yaw, roll, pitch, length=7.0):
    """A half-sunk fishing boat: a planked shell with a stove-in side showing its ribs, a tilted wheelhouse and
    a snapped mast with a trailing stay. It rolls very slowly on the swell (a small "bob")."""
    rng = kit.rng
    bm = new_bm()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=1.0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.02], context="VERTS")
    for v in bm.verts:
        v.co.x *= 1.25
        v.co.y *= length / 2
        v.co.z *= 1.1
        if v.co.y > length * 0.28:
            v.co.x *= 1.0 - (v.co.y - length * 0.28) / (length * 0.22) * 0.6
    hole = [f for f in bm.faces if f.calc_center_median().x > 0.5 and -1.6 < f.calc_center_median().y < 0.8
            and f.calc_center_median().z > -0.8]
    bmesh.ops.delete(bm, geom=hole, context="FACES")
    _op_translate(bm, vec=(0, 0, 1.1), verts=bm.verts)
    lay = bm.faces.layers.float.get("rand")
    for f in bm.faces:
        f[lay] = rng.random()
    for k in range(9):                                                 # ribs, visible through the hole
        yy = -length / 2 + 0.7 + k * (length - 1.4) / 8
        pts = []
        for j in range(9):
            a = math.pi * j / 8
            w = 1.2 * (1.0 if yy < length * 0.28 else 0.7)
            pts.append((w * math.cos(a) * 0.97, yy, 1.1 - 1.05 * math.sin(a) * 0.97))
        for p0, p1 in zip(pts[:-1], pts[1:]):
            bm_beam(bm, p0, p1, 0.07, 0.09, mi=1, rand=rng.random())
    bm_box(bm, (0.0, -0.9, 1.7), (1.4, 1.6, 1.3), mi=0, rand=rng.random())
    bm_box(bm, (0.0, -0.9, 2.4), (1.6, 1.8, 0.1), mi=1)
    bm_rod(bm, (0.0, 0.9, 1.0), (0.25, 1.1, 4.4), 0.07, 8, mi=1)
    ob = kit.obj(name, bm, [fgm(kit, "hull"), fgm(kit, "boards")], col="DRESSING", bevel=0.0)
    ob.modifiers.new("shell", "SOLIDIFY").thickness = 0.06
    ob.location = (x, y, z)
    ob.rotation_euler = (pitch * D2R, roll * D2R, yaw * D2R)
    ob["bob"] = 0.25
    kit.rope(name + "_stay", [(x + 0.1, y + 0.6, z + 3.8), (x + 0.6, y - 1.0, z + 2.2), (x + 1.1, y - 2.6, z + 0.2)],
             0.012, fgm(kit, "rope"))
    return ob


def mooring_dolphin(kit, name, x, y, water_z):
    """Three tarred piles lashed together: a mooring dolphin standing out of the water."""
    rng = kit.rng
    bm = new_bm()
    for k in range(3):
        a = k * 2 * math.pi / 3
        bm_cyl(bm, (x + 0.24 * math.cos(a), y + 0.24 * math.sin(a), water_z - 2.0), 0.18,
               2.0 + rng.uniform(1.2, 1.8) - water_z * 0.0, 12, rand=rng.random())
    kit.obj(name, bm, [fgm(kit, "pile")], col="DRESSING", bevel=0.01)
    for zz in (water_z + 0.9, water_z + 1.6):
        kit.rope(name + "_lash_%d" % int(zz * 10), [(x + 0.45 * math.cos(a), y + 0.45 * math.sin(a), zz)
                                                    for a in [k * math.pi / 3 for k in range(7)]], 0.03,
                 fgm(kit, "rope"))


def fog_bank(kit, name, center, size, density=0.06, drift=3.0):
    """A low mist bank: a volume box whose density fades to zero at every face (materials.mist_material), so it
    never shows an edge in the global fog; "drift" walks it slowly across the water."""
    if "fg_mist" not in kit.mats:
        kit.mats["fg_mist"] = materials.mist_material("fg_mist", "#8a97b8", 1.0)
    m = kit.mats["fg_mist"]
    bm = new_bm()
    bm_box(bm, (0, 0, 0), size)
    ob = kit.obj(name, bm, [m], col="DRESSING")
    ob.location = center
    ob.visible_shadow = False
    ob["drift"] = drift
    ob.color = (density, density, density, 1.0)         # per-bank density, read by the shared mist material
    return ob


# ---------------------------------------------------------------------------------------------- far layers
def _hill_z(x, y):
    """The hillside the town climbs behind the promenade (y > 26), rising to a ridge near y = 140."""
    u = max(0.0, (y - 26.0) / 110.0)
    return -0.4 + 40.0 * u ** 1.25 + (5.0 * math.sin(x * 0.021 + 1.0) + 3.0 * math.sin(x * 0.057 + 2.0)) * u


def _headland_z(x, y):
    d = math.hypot((x + 190.0) / 1.2, y + 150.0)
    u = max(0.0, min(1.0, (100.0 - d) / 28.0))
    return -4.0 + (38.0 + 4.0 * math.sin(x * 0.07) + 3.0 * math.cos(y * 0.05)) * u ** 0.6


def _grid(kit, name, xs, ys, zf, mat):
    bm = new_bm()
    vs = [[bm.verts.new((x, y, zf(x, y))) for x in xs] for y in ys]
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
    return kit.obj(name, bm, [mat], col="DRESSING", smooth=True)


def gable_block(bm, x0, x1, y0, y1, z0, h, roof, mi=0):
    """A cheap far-town house: a box and a gable prism with real volume."""
    bm_box(bm, ((x0 + x1) / 2, (y0 + y1) / 2, z0 + h / 2), (x1 - x0, y1 - y0, h), mi=mi)
    bm_poly_slab(bm, [(x1, y0 - 0.2, z0 + h), (x1, y1 + 0.2, z0 + h), (x1, (y0 + y1) / 2, z0 + h + roof)],
                 x1 - x0, mi=mi)


def far_town(kit, B):
    """Background, 40-140 m behind the promenade: a hillside of houses (a few windows still lit), a church whose
    spire is the far landmark (pale clock face, red warning light on the tip), street lamps on the hill road."""
    rng = kit.rng
    _grid(kit, "far_hill", [-260 + 13 * i for i in range(41)], [24 + 9 * j for j in range(15)], _hill_z,
          fgm(kit, "hill"))
    bm = new_bm()
    win = B.bm("fg_far_windows", [fgm(kit, "far_window")], col="PRACTICAL", shadow=False)
    for k in range(150):
        x, y = rng.uniform(-190, 190), rng.uniform(27, 125)
        if abs(x) < 60 and y < 30:
            continue
        w, d, h = rng.uniform(4.5, 9.0), rng.uniform(5.0, 8.0), rng.uniform(4.0, 9.5)
        z0 = _hill_z(x, y + d / 2) - 0.6
        gable_block(bm, x, x + w, y, y + d, z0, h, rng.uniform(1.6, 3.2))
        if rng.random() < 0.3:
            for j in range(rng.randint(1, 3)):
                bm_box(win, (x + rng.uniform(0.8, w - 0.8), y - 0.03, z0 + rng.choice((1.6, 4.3)) + rng.uniform(0, 0.3)),
                       (0.7, 0.05, 0.9), rand=rng.random())
    for k in range(14):                                                 # hill road lamps (sodium dots)
        x = -120 + k * 18 + rng.uniform(-3, 3)
        y = 40 + 18 * (0.5 + 0.5 * math.sin(k * 0.9))
        bm_ball(win, (x, y, _hill_z(x, y) + 4.5), 0.22, 6, 4, rand=0.9)
    cx, cy = -26.0, 96.0                                                 # the church
    z0 = _hill_z(cx, cy) - 0.8
    gable_block(bm, cx - 4.5, cx + 4.5, cy, cy + 18, z0, 10.0, 4.5)
    bm_box(bm, (cx, cy - 2.5, z0 + 9.5), (5.0, 5.0, 19.0))
    for dx in (-2.5, 2.5):
        for dy in (-5.0, 0.0):
            bm_box(bm, (cx + dx, cy - 2.5 + dy / 2 + 1.25, z0 + 19.5), (0.6, 0.6, 1.2))
    sp = bm_cyl(bm, (cx, cy - 2.5, z0 + 19.0), 3.4, 17.0, 4, r2=0.05)
    _op_rotate(bm, cent=(cx, cy - 2.5, 0), matrix=Matrix.Rotation(math.pi / 4, 3, "Z"), verts=sp)
    kit.obj("far_town", bm, [fgm(kit, "town")], col="DRESSING")
    cb = new_bm()
    bm_rod(cb, (cx, cy - 5.05, z0 + 15.0), (cx, cy - 5.12, z0 + 15.0), 1.1, 24)
    glow_obj(kit, "far_church_clock", cb, kit.mat("fg_clockface", "#e8e2c8", 0.5, emit=1.6, emit_color="#f0e2b8"))
    rb = new_bm()
    bm_ball(rb, (cx, cy - 2.5, z0 + 36.2), 0.35, 8, 6)
    glow_obj(kit, "far_church_redlight", rb, fgm(kit, "red_lamp"))


def headland_lighthouse(kit, B):
    """A dark headland across the bay (left, out to sea) with a lighthouse whose beam sweeps the mist."""
    _grid(kit, "far_headland", [-320 + 10 * i for i in range(25)], [-270 + 10 * j for j in range(25)], _headland_z,
          fgm(kit, "hill"))
    x, y = -128.0, -128.0
    z = _headland_z(x, y) - 0.5
    bm = new_bm()
    bm_cyl(bm, (x, y, z), 1.8, 14.0, 20, r2=1.25)
    bm_cyl(bm, (x, y, z + 6.0), 1.62, 1.6, 20, mi=1, r2=1.52)
    bm_cyl(bm, (x, y, z + 14.0), 1.7, 0.2, 20, mi=1)
    bm_cyl(bm, (x, y, z + 15.7), 1.05, 0.6, 16, mi=1, r2=0.2)
    kit.obj("far_lighthouse", bm, [kit.mat("fg_lighthouse_white", "#e6e1d6", 0.6, kind="stucco"),
                                   fgm(kit, "letters_red")], col="DRESSING", smooth=True)
    lb = new_bm()
    bm_cyl(lb, (x, y, z + 14.2), 0.95, 1.5, 16)
    glow_obj(kit, "far_lighthouse_lamp", lb, kit.mat("fg_lighthouse_lamp", "#fff1c4", 0.2, emit=24.0,
                                                     emit_color="#ffd890"))
    beam = plight(kit, "far_lighthouse_beam", "SPOT", (x, y, z + 15.0), "#ffe6b0", 7000.0, radius=0.4, volume=1.0,
                  keep=True, rot=(90 * D2R, 0, 20 * D2R), spot=(8.0, 0.3))
    beam["spin"] = 0.09


def moon_and_clouds(kit, E=(0.0, -33.0, 1.6), az=12.0, el=21.0, dist=60.0):
    """The motivated cool source: a moon (a sphere, so it stays round from every waypoint) low in the sky
    behind the creature, seen from the end platform at azimuth `az` right of straight out to sea and `el`
    degrees up, inside a break in dark cloud banks whose edges catch its light; plus the cool moonlight itself
    (a sun lamp, keep_color, scattering softly in the mist around the moon)."""
    rng = kit.rng

    def at(a, e, d):
        a, e = a * D2R, e * D2R
        return Vector(E) + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * d
    mp = at(az, el, dist)
    if "fg_moon" not in kit.mats:
        kit.mats["fg_moon"] = materials.moon_material("fg_moon", "#e9efff", 26.0)
        kit.emissive.append("fg_moon")
        kit.mats["fg_cloud"] = materials.cloud_material("fg_cloud", "#141b2a", "#a9bde8", 1.1)
        kit.emissive.append("fg_cloud")
    mb = new_bm()
    bm_ball(mb, mp, 2.7, 32, 18)
    glow_obj(kit, "sky_moon", mb, kit.mats["fg_moon"], col="DRESSING")
    cb = new_bm()
    for (a, e, d, sx, sz, n) in ((9.0, 14.5, 66.0, 30.0, 3.2, 10), (-14.0, 28.5, 70.0, 34.0, 4.2, 10),
                                 (34.0, 23.0, 74.0, 22.0, 2.6, 7), (-2.0, 7.5, 95.0, 70.0, 4.5, 12),
                                 (52.0, 12.0, 85.0, 40.0, 4.0, 8)):
        c = at(a, e, d)
        tang = Vector((math.cos(a * D2R), math.sin(a * D2R), 0.0))
        for k in range(n):
            u = (k / max(1, n - 1) - 0.5) * sx
            p = c + tang * u + Vector((0.0, 0.0, rng.uniform(-0.3, 0.45) * sz * (1.0 - abs(u) / sx)))
            vs = bmesh.ops.create_icosphere(cb, subdivisions=2, radius=1.0)["verts"]
            sxx = rng.uniform(0.18, 0.32) * sx
            _op_scale(cb, vec=(sxx, rng.uniform(2.0, 4.0), sz * rng.uniform(0.45, 0.85)), verts=vs)
            for v in vs:                                                  # lumpy, flat-bottomed
                v.co.z = max(v.co.z, -sz * 0.18) + rng.uniform(-0.15, 0.15) * sz * 0.3
            _op_rotate(cb, cent=(0, 0, 0), matrix=Matrix.Rotation(-a * D2R, 3, "Z"), verts=vs)
            _op_translate(cb, vec=p, verts=vs)
    co = kit.obj("sky_clouds", cb, [kit.mats["fg_cloud"]], col="DRESSING", smooth=True)
    co.visible_shadow = False
    d = (Vector(E) - mp).normalized()
    moon = plight(kit, "moonlight", "SUN", tuple(mp), "#b8ccff", 0.2, keep=True, volume=1.0,
                  rot=tuple(d.to_track_quat("-Z", "Y").to_euler()))
    moon.data.angle = 0.02
    return mp


# ---------------------------------------------------------------------------------------------- audit
def _boxes(col):
    return [(ob.name,) + tuple(world_bounds(ob)) for ob in col.all_objects if ob.type == "MESH"]


def _inside(p, mn, mx, pad=0.0):
    return all(mn[i] - pad <= p[i] <= mx[i] + pad for i in range(3))


def audit(kit, rules, sights=()):
    """Build-time checks the pure-Python checker cannot do (it has no WALK data): every spawn stands on a WALK
    mesh, inside no SOLID box over its full 2 m height; every waypoint's lens is outside SOLID boxes and its
    sightline is clear; plus set rules: boxes that must stay free of SOLID (or of ANY set geometry)."""
    bpy.context.view_layer.update()
    solid, walk = _boxes(kit.cols["SOLID"]), _boxes(kit.cols["WALK"])
    allm = [b for c in ("SOLID", "WALK", "DRESSING", "PRACTICAL") for b in _boxes(kit.cols[c])]
    errs = []
    for n, sp in kit.spawns.items():
        x, y, z = sp["pos"]
        if not any(mn[0] <= x <= mx[0] and mn[1] <= y <= mx[1] and abs(mx[2] - z) < 0.25 for _, mn, mx in walk):
            errs.append("spawn %s is not on a WALK surface" % n)
        for bid, mn, mx in solid:
            if any(_inside((x + dx, y + dy, z + dz), mn, mx) for dx in (-0.25, 0.25) for dy in (-0.25, 0.25)
                   for dz in (0.2, 1.0, 1.9)):
                errs.append("spawn %s collides with %s" % (n, bid))
    for n, wp in kit.waypoints.items():
        p, t = Vector(wp["pos"]), Vector(wp["target"])
        for bid, mn, mx in solid:
            if _inside(p, mn, mx, 0.05):
                errs.append("waypoint %s lens inside %s" % (n, bid))
            if any(_inside(p.lerp(t, k / 60.0), mn, mx) for k in range(1, 60)):
                errs.append("waypoint %s sightline blocked by %s" % (n, bid))
    for label, a, b in sights:                                             # e.g. lens -> creature's rise point
        for bid, mn, mx in solid:
            if any(_inside(Vector(a).lerp(Vector(b), k / 80.0), mn, mx) for k in range(1, 80)):
                errs.append("sight %s blocked by %s" % (label, bid))
    for label, mn, mx, scope in rules:
        for bid, a, b in (solid if scope == "SOLID" else allm):
            if all(a[i] < mx[i] and b[i] > mn[i] for i in range(3)):
                errs.append("%s: %s intrudes" % (label, bid))
    for e in errs:
        print("AUDIT FAIL", e)
    print("AUDIT %s (%d SOLID, %d WALK, %d spawns, %d waypoints)" % ("OK" if not errs else "%d problems" % len(errs),
                                                                     len(solid), len(walk), len(kit.spawns),
                                                                     len(kit.waypoints)))
    return errs


# ============================================================================================== the set
def build_fairground_pier(kit: Kit):
    """Abandoned seaside fairground pier, moonlit night (DESIGN_fairground.md). Deck top z = 0, water z = -1.6,
    shore +y, the pier runs out to sea along -y. Near to far: a wet tiled promenade with an arcade, a hotel,
    kiosks and a shelter; the gateway arch with its neon sign; a plank walkway lined with game stalls,
    railings, lamp standards and zig-zag festoons; a side platform with a slowly turning Ferris wheel; a
    left platform with a helter-skelter; the end platform; buoys, wrecks and mist on the sea; a hillside town
    with a church spire, a headland lighthouse, and a moon in a cloud break behind where the creature rises."""
    rng = kit.rng
    wz = kit.water_z = -1.6
    B = Batch(kit)
    # --- sea and shore
    bm = new_bm()
    vs = [bm.verts.new(p) for p in ((-260, -300, wz), (260, -300, wz), (260, 6, wz), (-260, 6, wz))]
    bm.faces.new(vs)
    kit.obj("fg_water", bm, [lighting.water_material("fg_water")], col="WATER")
    kit.water.append("fg_water")
    bm = new_bm()
    bm_box(bm, (0, 4.6, -2.2), (300, 0.8, 3.8))
    kit.obj("sea_wall", bm, [kit.wet(fgm(kit, "seawall"), 0.7, 0.3, 0.4)], col="DRESSING", bevel=0.02)
    bm = new_bm()
    bm_box(bm, (0, 4.32, -0.15), (300, 0.36, 0.34), rand=0.5)
    kit.obj("sea_wall_coping", bm, [fgm(kit, "stone")], col="DRESSING", bevel=0.02)
    bm = new_bm()
    bm_box(bm, (0, 17.35, -0.15), (300, 25.7, 0.3))
    kit.obj("promenade", bm, [kit.wet(fgm(kit, "paving"), 0.7, 0.5, 0.3)], col="WALK")
    # --- pier decks (WALK, one object per platform so the walk boxes stay tight) and what holds them up
    kit.wet(fgm(kit, "deck"), 0.55, 0.35, 0.5)
    kit.wet(fgm(kit, "pile"), 0.8, 0.2)
    plank_deck(kit, "deck_walkway", -4.5, 4.5, -30.0, 4.2)
    plank_deck(kit, "deck_end", -7.0, 7.0, -36.0, -30.0, joints=2)
    plank_deck(kit, "deck_side_n", 4.5, 16.0, -30.0, -18.0)
    plank_deck(kit, "deck_side_s", 7.0, 16.0, -34.0, -30.0)
    plank_deck(kit, "deck_left", -16.0, -4.5, -30.0, -20.0)
    substructure(kit, "sub_walkway", -4.5, 4.5, -30.0, 4.0)
    substructure(kit, "sub_end", -7.0, 7.0, -36.0, -30.0, nx=5, row=2.8)
    substructure(kit, "sub_side", 4.5, 16.0, -34.0, -18.0)
    substructure(kit, "sub_left", -16.0, -4.5, -30.0, -20.0)
    # --- railings: one SOLID object per straight run; the sea edge stays under 1.1 m (no finials)
    railing(kit, "rail_prom_w", [(-150.0, 4.32), (-5.5, 4.32)], spacing=0.16, post=3.0)
    railing(kit, "rail_prom_e", [(5.5, 4.32), (150.0, 4.32)], spacing=0.16, post=3.0)
    railing(kit, "rail_walk_l", [(-4.5, 3.0), (-4.5, -20.0)])
    railing(kit, "rail_walk_r", [(4.5, 3.0), (4.5, -18.0)])
    railing(kit, "rail_left", [(-4.5, -20.0), (-16.0, -20.0), (-16.0, -30.0), (-7.0, -30.0), (-7.0, -36.0)])
    railing(kit, "rail_sea", [(-7.0, -36.0), (7.0, -36.0)], finials=False)
    railing(kit, "rail_side", [(7.0, -36.0), (7.0, -34.0), (16.0, -34.0), (16.0, -18.0), (4.5, -18.0)])
    # --- the entrance
    pier_arch(kit, B, y=3.6, half=5.0)
    ticket_booth(kit, B, "ticket_booth", (-6.0, 5.9, 0.0), 90.0)
    barrier(kit, B, "barrier_closed", -2.9, 1.6, 25.0)
    # --- the promenade frontage (all facing -y, fronts on y = 12..13)
    hotel(kit, B, "hotel", -26.0, -9.0, 13.0)
    kiosk(kit, B, "kiosk_rock", -7.6, 12.0, label="ROCK", paint=0)
    shelter(kit, B, "shelter", 0.0, 12.0)
    kiosk(kit, B, "kiosk_teas", 4.6, 12.0, w=2.6, label="TEAS", paint=1)
    arcade(kit, B, "arcade", 8.0, 22.0, 12.0)
    x = 23.6
    for k in range(4):
        w = rng.uniform(4.6, 6.0)
        house(kit, "terrace_e%d" % k, x, 12.5, w, rng.uniform(6.0, 7.5), rng.uniform(5.2, 7.2), rng.uniform(1.8, 2.6),
              WALL_COLORS[(k * 3 + 1) % len(WALL_COLORS)], lit=0.22, floors=2, kind="siding" if k % 2 else "brick")
        x += w + rng.uniform(0.3, 0.8)
    x = -28.0
    for k in range(4):
        w = rng.uniform(4.6, 6.0)
        house(kit, "terrace_w%d" % k, x - w, 12.5, w, rng.uniform(6.0, 7.5), rng.uniform(5.2, 7.2),
              rng.uniform(1.8, 2.6), WALL_COLORS[(k * 3 + 4) % len(WALL_COLORS)], lit=0.22, floors=2,
              kind="brick" if k % 2 else "siding")
        x -= w + rng.uniform(0.3, 0.8)
    fb = new_bm()                                                      # cheap frontage out to the fog
    win = B.bm("fg_far_windows", [fgm(kit, "far_window")], col="PRACTICAL", shadow=False)
    for s in (-1, 1):
        x = 52.0
        while x < 140.0:
            w, h = rng.uniform(5.0, 9.0), rng.uniform(6.0, 11.0)
            x0 = s * x if s > 0 else -x - w
            gable_block(fb, x0, x0 + w, 12.5, 20.0, 0.0, h, rng.uniform(1.8, 3.0))
            if rng.random() < 0.35:
                bm_box(win, (x0 + w / 2, 12.47, rng.choice((1.8, 4.6))), (0.9, 0.05, 1.1), rand=rng.random())
            x += w + rng.uniform(0.2, 1.0)
    kit.obj("promenade_far", fb, [fgm(kit, "town")], col="DRESSING")
    picket_fence(kit, "fence_hotel_w", (-26.0, 10.3), (-19.2, 10.3))
    picket_fence(kit, "fence_hotel_e", (-15.8, 10.3), (-9.0, 10.3))
    picket_fence(kit, "fence_kiosk", (-7.8, 10.9), (-4.4, 10.9))
    for k, (x, st, col, keep) in enumerate(((-9.0, "lit", None, False), (9.0, "lit", None, False),
                                            (-21.0, "lit", "#ffd9a8", True), (21.0, "dead", None, False),
                                            (-33.0, "dead", None, False), (33.0, "lit", "#ff9440", True))):
        globe_lamp(kit, B, "prom_lamp_%d" % k, x, 5.0, h=4.4, state=st, energy=45.0, color=col, keep=keep)
    for k, x in enumerate((-13.5, 13.5, -27.0, 27.0)):
        bench(kit, "prom_bench_%d" % k, x, 5.1, 0.0)
    for k, x in enumerate((-15.6, 15.6, -29.4)):
        litter_bin(kit, "prom_bin_%d" % k, x, 5.0)
    # --- pier lamps (paired) and zig-zag festoons between them
    lamp_ys = (0.8, -3.6, -11.1, -19.0, -27.0)
    plan = {(-1, 0): ("lit", 40.0, None, False), (1, 0): ("lit", 40.0, None, False),
            (-1, 1): ("lit", 34.0, "#ffd9a8", True), (1, 1): ("dead", 0, None, False),
            (-1, 2): ("flicker", 40.0, None, False), (1, 2): ("lit", 30.0, None, False),
            (-1, 3): ("lit", 36.0, None, False), (1, 3): ("lit", 46.0, "#ff8a3c", True),
            (-1, 4): ("dead", 0, None, False), (1, 4): ("lit", 40.0, None, False)}
    hooks = {}
    for (s, i), (st, en, col, keep) in plan.items():
        hooks[(s, i)], _ = globe_lamp(kit, B, "pier_lamp_%s%d" % ("L" if s < 0 else "R", i), s * 4.05, lamp_ys[i],
                                      state=st, energy=en, color=col, keep=keep, hook_dir=(-s, 0.0))
    for i in range(4):
        string_lights(kit, B, "festoon_a%d" % i, hooks[(-1, i)], hooks[(1, i + 1)], lights=(9,),
                      flick=(4,) if i == 1 else ())
        string_lights(kit, B, "festoon_b%d" % i, hooks[(1, i)], hooks[(-1, i + 1)], dead=0.18,
                      flick=(13,) if i == 2 else ())
    string_lights(kit, B, "festoon_gate", hooks[(-1, 0)], hooks[(1, 0)], sag=0.35, lights=(8,))
    # --- game stalls between y -4.4 and -17.8, both sides (fronts at x = +-2.3)
    for yc, label, game, state, paint, torn in ((-5.9, "HOOK-A-DUCK", "duck", "lit", 0, False),
                                                (-9.1, "DARTS", "darts", "dark", 2, True),
                                                (-13.1, "HOOPLA", "hoopla", "boarded", 1, False),
                                                (-16.3, "SHOOTING", "shooting", "flicker", 3, False)):
        game_stall(kit, B, "stall_R%d" % int(-yc), (2.3, yc, 0.0), -90.0, label=label, game=game, state=state,
                   paint=paint, torn=torn)
    for yc, label, game, state, paint, torn in ((-5.9, "COCONUT SHY", "coconut", "dark", 5, False),
                                                (-9.1, "PRIZES", "prizes", "lit", 4, False),
                                                (-13.1, "TOMBOLA", "hoopla", "boarded", 2, True),
                                                (-16.3, "TIN CAN ALLEY", "coconut", "dark", 0, True)):
        game_stall(kit, B, "stall_L%d" % int(-yc), (-2.3, yc, 0.0), 90.0, label=label, game=game, state=state,
                   paint=paint, torn=torn)
    # --- side platform: the big wheel, its booth, the bait shed
    ferris_wheel(kit, B, "big_wheel", (11.0, -26.0, 8.5))
    wheel_booth(kit, B, "wheel_booth", (6.6, -22.2, 0.0), -90.0)
    bait_shed(kit, B, "bait_shed", (13.0, -32.6, 0.0), -90.0)
    # --- left platform: the helter-skelter
    helter_skelter(kit, B, "helter_skelter", -10.2, -24.2, exit_deg=0.0)
    bench(kit, "left_bench", -15.2, -24.5, -90.0)
    # --- end platform: fortune teller, lanterns, benches, life ring, telescope, crates (all low at the sea edge)
    fortune_kiosk(kit, B, "fortune", (-4.4, -32.2, 0.0), 90.0)
    for k, x in enumerate((-6.35, 6.35)):
        globe_lamp(kit, B, "end_lamp_%d" % k, x, -35.4, h=3.6, energy=44.0,
                   color="#ffe0b0" if k else None, keep=bool(k))
    bench(kit, "end_bench_0", 2.7, -34.9, 0.0, L=1.7)
    bench(kit, "end_bench_1", -2.6, -34.9, 0.0, L=1.7)
    life_ring(kit, "life_ring", -4.9, -35.55, 180.0)
    coin_telescope(kit, "telescope", 5.0, -35.2, 0.0)
    crate(kit, "end_crate_0", 6.1, -31.0, s=0.7, yaw=10)
    crate(kit, "end_crate_1", 6.05, -31.05, z=0.7, s=0.5, yaw=-12)
    crate(kit, "end_crate_2", 6.3, -31.9, s=0.6, yaw=30)
    bollard(kit, "end_bollard_0", -6.5, -35.3)
    # --- the sea: buoys, wrecks, dolphins, moored boats, mist banks (x -8..8, y -56..-38 stays empty)
    buoy(kit, "buoy_red", 11.5, -47.5, wz, "#b8322c", blink=2.6)
    buoy(kit, "buoy_green", -13.0, -51.0, wz, "#2f6b45")
    buoy(kit, "buoy_yellow", 22.0, -68.0, wz, "#d1a33c")
    wreck(kit, "wreck_0", -18.0, -60.0, wz - 0.95, 35.0, 18.0, -8.0)
    wreck(kit, "wreck_1", 24.0, -45.0, wz - 1.05, -60.0, -24.0, 6.0, length=6.0)
    for k, (x, y) in enumerate(((-10.5, -38.0), (10.2, -38.6), (-7.6, -12.0), (7.8, -5.0))):
        mooring_dolphin(kit, "dolphin_%d" % k, x, y, wz)
    boat(kit, "rowboat_0", -7.0, -8.0, wz - 0.18, yaw=8, color="#3a5a6a")
    boat(kit, "rowboat_1", 6.9, -2.4, wz - 0.18, yaw=-12, color="#9c3b32", length=3.0)
    for k, (c, s, dens) in enumerate((((-22.5, -47.0, wz + 0.9), (27.0, 16.0, 2.8), 0.07),
                                      ((22.5, -53.0, wz + 0.8), (25.0, 18.0, 2.6), 0.06),
                                      ((0.0, -82.0, wz + 1.2), (46.0, 22.0, 3.4), 0.05),
                                      ((0.0, -12.0, wz + 0.45), (13.0, 36.0, 1.1), 0.08),
                                      ((-32.0, -4.0, wz + 0.7), (40.0, 12.0, 2.2), 0.05),
                                      ((34.0, -10.0, wz + 0.7), (40.0, 14.0, 2.2), 0.05))):
        fog_bank(kit, "mist_%d" % k, c, s, density=dens, drift=2.5 + k * 0.4)
    # --- far layers: hillside town + church spire, headland lighthouse, moon in a cloud break
    far_town(kit, B)
    headland_lighthouse(kit, B)
    moon_and_clouds(kit)
    B.flush()
    # --- anchors. Spawn yaw is the facing camera "az" measures from: yaw 180 = facing out to sea (-y),
    # yaw 0 = facing the shore. pier_end uses 0 so az 0 frames the face with the sea, moon and creature behind.
    kit.spawn("promenade", (-1.8, 7.8, 0.0), 180.0)
    kit.spawn("pier_gate", (0.0, 0.2, 0.0), 180.0)
    kit.spawn("stalls", (0.0, -11.1, 0.0), 180.0)
    kit.spawn("pier_end", (0.0, -33.0, 0.0), 0.0)
    kit.spawn("wheel_deck", (7.6, -27.4, 0.0), 270.0)
    kit.spawn("helter", (-7.4, -28.2, 0.0), 90.0)
    kit.waypoint("crane_establish", (-5.0, 10.4, 13.5), (2.5, -22.0, 3.0), 24)
    kit.waypoint("gate_low", (1.1, 9.4, 0.5), (0.0, -8.0, 3.4), 20)
    kit.waypoint("ots_end", (0.55, -31.4, 1.9), (0.0, -47.0, 4.6), 32)
    kit.waypoint("reveal_wheel", (-15.2, -29.2, 3.6), (8.0, -42.5, 6.4), 16)
    kit.waypoint("walkway_glide", (0.5, -1.0, 1.65), (0.0, -30.0, 2.3), 28)
    kit.waypoint("water_low", (-9.2, -43.0, -0.9), (0.0, -33.0, 3.4), 24)
    kit.waypoint("wheel_low", (6.0, -17.0, 0.4), (11.0, -20.5, 13.0), 18)
    kit.waypoint("promenade_wide", (-15.0, 7.2, 1.9), (0.0, -6.0, 3.0), 24)
    audit(kit, [("clear walkway x -1.6..1.6", (-1.6, -30.0, 0.05), (1.6, 3.0, 2.5), "SOLID"),
                ("sea edge over 1.1 m", (-4.0, -36.6, 1.1), (4.0, -35.4, 9.0), "SOLID"),
                ("creature zone", (-8.0, -56.0, wz + 0.02), (8.0, -38.0, 30.0), "ALL")],
          sights=[("ots_end -> creature", kit.waypoints["ots_end"]["pos"], (0.0, -47.0, 5.0)),
                  ("reveal_wheel -> creature", kit.waypoints["reveal_wheel"]["pos"], (0.0, -47.0, 5.0))])
    return {"name": "Abandoned fairground pier at night", "recommended_lighting": "moonlit_night"}


BUILDERS = {"harbor_pier": build_harbor_pier, "fairground_pier": build_fairground_pier}


def _load_sets():
    """tools/sets/<id>.py defines build(kit, K) -> entry extras (like build_fairground_pier); K is this module,
    so a set reuses every kit function here (K.bm_box, K.awning, K.plight, ...) without editing this file."""
    import importlib.util
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sets")
    if not os.path.isdir(d):
        return
    me = sys.modules[__name__]
    for f in sorted(os.listdir(d)):
        if f.endswith(".py") and not f.startswith("_"):
            spec = importlib.util.spec_from_file_location("set_" + f[:-3], os.path.join(d, f))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            BUILDERS[f[:-3]] = (lambda mod: lambda kit: mod.build(kit, me))(m)


_load_sets()


# ============================================================================================== save
def world_bounds(ob):
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def save(kit, info) -> dict:
    out_dir = os.path.join(ENV_ROOT, kit.id)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s.blend" % kit.id)
    bpy.context.view_layer.update()
    bounds = [world_bounds(ob) for ob in kit.root.all_objects if ob.type == "MESH"]
    blockers = sorted(({"id": ob.name, "min": [round(v, 3) for v in world_bounds(ob)[0]],
                        "max": [round(v, 3) for v in world_bounds(ob)[1]]}
                       for ob in kit.cols["SOLID"].all_objects if ob.type == "MESH"), key=lambda b: b["id"])
    # added key (existing keys unchanged): world boxes of the WALK meshes, so tools can test "is this on a floor"
    walk = sorted(({"id": ob.name, "min": [round(v, 3) for v in world_bounds(ob)[0]],
                    "max": [round(v, 3) for v in world_bounds(ob)[1]]}
                   for ob in kit.cols["WALK"].all_objects if ob.type == "MESH"), key=lambda b: b["id"])
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    with open(path, "rb") as f:
        sha1 = hashlib.sha1(f.read()).hexdigest()
    entry = {
        "name": info["name"],
        "blend": "%s/%s.blend" % (kit.id, kit.id),
        "collection": kit.root.name,
        "sha1": sha1,
        "bounds": {"min": [round(min(b[0][i] for b in bounds), 2) for i in range(3)],
                   "max": [round(max(b[1][i] for b in bounds), 2) for i in range(3)]},
        "spawns": kit.spawns,
        "camera_waypoints": kit.waypoints,
        "practical_lights": [kit.cols["PRACTICAL"].name],
        "emissive_materials": sorted(set(kit.emissive)),
        "water": {"z": kit.water_z, "objects": list(kit.water)},
        "wet_surfaces": sorted(set(kit.wet_names)),
        "blockers": blockers,
        "walk": walk,
        "recommended_lighting": info["recommended_lighting"],
        "built_by": "tools/build_environment.py %s" % kit.id,
    }
    entry.update(info.get("extra", {}))        # optional set keys: setting_type, room, markers, marker_check
    # several sets may build at once: lock, read-modify-write, then swap the file in atomically
    import fcntl
    with open(MANIFEST + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        manifest = {}
        if os.path.exists(MANIFEST):
            with open(MANIFEST, encoding="utf-8") as f:
                manifest = json.load(f)
        manifest["schema"] = "environments_manifest/1"
        manifest.setdefault("environments", {})[kit.id] = entry
        tmp = MANIFEST + ".tmp%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1)
        os.replace(tmp, MANIFEST)
    print("SAVED %s (%d blockers, %d spawns, %d waypoints)" % (path, len(blockers), len(kit.spawns),
                                                                len(kit.waypoints)))
    return entry


def main(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    for env_id in args or list(BUILDERS):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        kit = Kit(env_id)
        save(kit, BUILDERS[env_id](kit))


if __name__ == "__main__":
    main(sys.argv)
