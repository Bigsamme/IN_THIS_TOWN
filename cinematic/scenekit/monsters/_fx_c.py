"""Builder C's monster toolkit (Blender side; a leading underscore keeps the loader from treating it as a kind).

  skinning   metaball bodies meshed once in the rest pose, then linear-blend skinned with the rig's analytic
             bone transforms every frame (numpy, no armature): what pieces.anchor() says is what renders.
  fur        thousands of tapered ribbon cards rooted on the skin; each row of a card reads the pose a little
             EARLIER than the row before it (row k at t - lag_k, root motion included) and the card is then
             walked root -> tip at its rest segment lengths, so every move travels out along the fur and the
             tips trail, whip and settle. Pure function of t: any frame renders the same on its own.
  fx         breath / powder puffs, debris (snow chunks or water drops) and expanding rings, all analytic from
             event times; footprints that appear when a foot lands.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from .. import pieces
from ..centerpiece import (_attr, _bump, _lines, _link, _maprange, _math, _mix, _new_mat, _ramp, _set_co, _sum,
                           _tnoise, _tvor, _val, _vec, _xyz)
from ..common import rgba

# ------------------------------------------------------------------------------------------- pose helpers


def bone_arrays(bones, order):
    R = np.array([bones[n][0] for n in order], float)
    Jr = np.array([bones[n][1] for n in order], float)
    Jp = np.array([bones[n][2] for n in order], float)
    return R, Jr, Jp


def lbs(P, idx, w, R, Jr, Jp):
    """Linear blend skinning of rest points P (N,3) with top-K bone indices / weights."""
    out = np.zeros_like(P)
    for k in range(idx.shape[1]):
        b = idx[:, k]
        out += w[:, k, None] * (Jp[b] + np.einsum("nij,nj->ni", R[b], P - Jr[b]))
    return out


def blend_rot(idx, w, R):
    out = np.zeros((idx.shape[0], 3, 3))
    for k in range(idx.shape[1]):
        out += w[:, k, None, None] * R[idx[:, k]]
    return out


def seg_dist(P, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    u = np.clip(((P - a) @ ab) / max(1e-9, ab @ ab), 0.0, 1.0)
    return np.linalg.norm(P - (a + u[:, None] * ab), axis=1)


def skin_weights(P, segs, nb, k=3, power=4.0):
    """segs: [(bone index, a, b, radius)]. Influence (radius / distance)^power per bone (its nearest segment),
    top-k normalised. Thick torso bones reach further than thin limb bones, so flanks bend gently."""
    P = np.asarray(P, float)
    inf = np.zeros((len(P), nb))
    for bi, a, b, r in segs:
        d = np.maximum(seg_dist(P, a, b), 0.015)
        inf[:, bi] = np.maximum(inf[:, bi], (r / d) ** power)
    idx = np.argsort(-inf, axis=1)[:, :k]
    w = np.take_along_axis(inf, idx, axis=1)
    w /= np.maximum(w.sum(1, keepdims=True), 1e-12)
    return idx, w


def root_delta(P_now, P_then, s):
    """(A, c): a local point posed at an earlier time, re-expressed in the current root frame:
    p_now_local = A @ p_then_local + c (the root's travel and yaw make tips trail in world space)."""
    Rn, Rt = np.array(P_now["R"]), np.array(P_then["R"])
    A = Rn.T @ Rt
    c = Rn.T @ (np.array(P_then["loc"]) - np.array(P_now["loc"])) / s
    return A, c


def rigid_matrix(b, local=None):
    R, Jr, Jp = b
    M = Matrix([list(R[0]) + [0.0], list(R[1]) + [0.0], list(R[2]) + [0.0], [0.0, 0.0, 0.0, 1.0]])
    tr = Vector(Jp) - Matrix(R) @ Vector(Jr)
    M.translation = tr
    return M @ local if local is not None else M


# ------------------------------------------------------------------------------------------- metaballs


def metaball_mesh(name, elems, res=0.04, threshold=0.6):
    """elems: (type, centre, surface radius, (sx, sy, sz) or seg end, ...). Converted once to a Mesh.
    BALL: r. ELLIPSOID: r with axis scales. CAPSULE: ("CAPSULE", a, r, b) from a to b. Radii are SURFACE
    radii (an isolated element meets the threshold at r); neighbours blend into flesh."""
    mb = bpy.data.metaballs.new(name)
    mb.resolution = mb.render_resolution = res
    mb.threshold = threshold
    k = 1.0 / math.sqrt(1.0 - (threshold / 2.0) ** (1.0 / 3.0))          # stiffness 2 falloff
    for el in elems:
        typ = el[0]
        e = mb.elements.new()
        e.stiffness = 2.0
        if typ == "BALL":
            e.type, e.co, e.radius = "BALL", el[1], el[2] * k
        elif typ == "ELLIPSOID":
            r = el[2]
            sc = el[3]
            m = max(sc)
            e.type, e.co, e.radius = "ELLIPSOID", el[1], r * m * k
            e.size_x, e.size_y, e.size_z = sc[0] / m, sc[1] / m, sc[2] / m
        else:                                                             # CAPSULE a -> b
            a, r, b = Vector(el[1]), el[2], Vector(el[3])
            d = b - a
            e.type, e.co, e.radius = "CAPSULE", (a + b) / 2, r * k
            e.size_x = d.length / 2
            e.rotation = Vector((1.0, 0.0, 0.0)).rotation_difference(d.normalized())
    ob = bpy.data.objects.new(name + "_mb", mb)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob)
    bpy.data.metaballs.remove(mb)
    me.name = name
    return me


def mesh_obj(name, me, mats, col, parent, classify=None, smooth=True):
    for m in mats:
        me.materials.append(m)
    if classify is not None and len(mats) > 1:
        fc = np.zeros(len(me.polygons) * 3)
        me.polygons.foreach_get("center", fc)
        mi = np.asarray(classify(fc.reshape(-1, 3)), dtype=np.int32)
        me.polygons.foreach_set("material_index", mi)
    if smooth:
        me.shade_smooth()
    return _link(bpy.data.objects.new(name, me), col, parent)


def verts_of(me):
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def sample_surface(me, n, rng, keep=None):
    """n area-weighted random points on a mesh -> (points, normals); keep(points, normals) -> bool mask."""
    me.calc_loop_triangles()
    tri = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    V = verts_of(me)
    A, B, C = V[tri[:, 0]], V[tri[:, 1]], V[tri[:, 2]]
    cr = np.cross(B - A, C - A)
    area = np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(area[:, None], 1e-12)
    npr = np.random.default_rng(rng.randrange(1 << 30))
    pick = npr.choice(len(tri), size=int(n * 1.6), p=area / area.sum())
    u, v = npr.random(len(pick)), npr.random(len(pick))
    flip = u + v > 1.0
    u[flip], v[flip] = 1.0 - u[flip], 1.0 - v[flip]
    P = A[pick] + (B[pick] - A[pick]) * u[:, None] + (C[pick] - A[pick]) * v[:, None]
    N = nrm[pick]
    if keep is not None:
        m = keep(P, N)
        P, N = P[m], N[m]
    return P[:n], N[:n]


# ------------------------------------------------------------------------------------------- fur
class Fur:
    """Ribbon cards (rows x 2 verts) rooted at P with rest growth directions D and lengths L. Skinned with
    the root's bone weights; row k uses the pose at t - lags[k] (see the module docstring)."""

    def __init__(self, name, P, N, D, L, W, idx, w, mat, col, parent, rows=5, curl=0.35, seed=0, lags=None):
        rng = np.random.default_rng(seed)
        self.n, self.rows = len(P), rows
        self.idx, self.w = idx, w
        self.lags = np.asarray(lags if lags is not None else [0.0, 0.03, 0.065, 0.1, 0.14][:rows])
        q = np.linspace(0.0, 1.0, rows)
        side = np.cross(D, N)
        bad = np.linalg.norm(side, axis=1) < 1e-4
        side[bad] = np.cross(D[bad], (1.0, 0.0, 0.0))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        # rest polyline: grows along D, droops toward gravity / the comb direction more toward the tip
        down = np.array((0.0, 0.0, -1.0))
        pts = [P]
        d = D.copy()
        for k in range(1, rows):
            d = d + (down - d) * curl * (k / rows) + rng.normal(0.0, 0.06, D.shape)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            pts.append(pts[-1] + d * (L / (rows - 1))[:, None])
        self.rest = np.stack(pts, 1)                                  # (n, rows, 3)
        self.seg = np.linalg.norm(np.diff(self.rest, axis=1), axis=2)  # (n, rows-1)
        self.side = side
        self.width = W[:, None] * (1.0 - 0.88 * q[None, :] ** 1.3)    # tapering to a point
        self.phase = rng.uniform(0.0, 6.283, self.n)
        nv = self.n * rows * 2
        faces = []
        base = (np.arange(self.n) * rows * 2)[:, None]
        for k in range(rows - 1):
            a = base + 2 * k
            faces.append(np.concatenate([a, a + 1, a + 3, a + 2], axis=1))
        faces = np.concatenate(faces, 0)
        me = bpy.data.meshes.new(name)
        me.vertices.add(nv)
        me.loops.add(len(faces) * 4)
        me.polygons.add(len(faces))
        me.loops.foreach_set("vertex_index", faces.ravel().astype(np.int32))
        me.polygons.foreach_set("loop_start", np.arange(0, len(faces) * 4, 4, dtype=np.int32))
        me.polygons.foreach_set("loop_total", np.full(len(faces), 4, dtype=np.int32))
        tv = np.repeat(np.tile(q, self.n), 2)
        rs = np.repeat(rng.random(self.n), rows * 2)
        for nm, val in (("tv", tv), ("rs", rs)):
            at = me.attributes.new(nm, "FLOAT", "POINT")
            at.data.foreach_set("value", val.astype(np.float32))
        me.materials.append(mat)
        me.update(calc_edges=True)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.ob.visible_shadow = True

    def tips(self):
        return self.cur[:, -1, :] if hasattr(self, "cur") else self.rest[:, -1, :]

    def update(self, t, pose_fn, order, s, wind=0.02, floor=None, gravity=0.0):
        P_now = pose_fn(t)
        rows = []
        for k in range(self.rows):
            Pk = pose_fn(t - self.lags[k]) if self.lags[k] > 0 else P_now
            R, Jr, Jp = bone_arrays(Pk["bones"], order)
            x = lbs(self.rest[:, k, :], self.idx, self.w, R, Jr, Jp)
            if self.lags[k] > 0:
                A, c = root_delta(P_now, Pk, s)
                x = x @ A.T + c
            rows.append(x)
        R, Jr, Jp = bone_arrays(P_now["bones"], order)
        Rb = blend_rot(self.idx, self.w, R)
        q = [rows[0]]
        for k in range(1, self.rows):
            d = rows[k] - q[-1]
            fl = wind * (k / self.rows) ** 1.5
            d = d + fl * np.stack([np.sin(t * 2.3 + self.phase), np.cos(t * 1.9 + self.phase * 1.3),
                                   0.4 * np.sin(t * 3.1 + self.phase * 0.7)], 1)
            d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            if gravity:                                               # hair hangs: a raised arm's fur droops
                d[:, 2] -= gravity * (k / (self.rows - 1))
                d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            q.append(q[-1] + d * self.seg[:, k - 1, None])
        Q = np.stack(q, 1)                                            # (n, rows, 3)
        if floor is not None:                                         # fur lies on the ground, never through it
            Q[:, :, 2] = np.maximum(Q[:, :, 2], floor)
        self.cur = Q
        sd = np.einsum("nij,nj->ni", Rb, self.side)
        sd /= np.maximum(np.linalg.norm(sd, axis=1, keepdims=True), 1e-9)
        off = sd[:, None, :] * (0.5 * self.width)[:, :, None]
        V = np.stack([Q - off, Q + off], 2)                           # (n, rows, 2, 3)
        _set_co(self.ob, V.reshape(-1, 3))


# ------------------------------------------------------------------------------------------- fx
def _ico(sub=1):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    T = np.array([v.co[:] for v in bm.verts])
    F = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return T, F


class Blobs:
    """Many small shapes in ONE mesh, each a scaled template at a per-frame centre with a per-blob alpha
    (point attribute "a"): steam puffs, powder clouds, snow chunks, drops, frost beads, motes."""

    def __init__(self, name, n, mat, col, parent=None, sub=1, squash=(1.0, 1.0, 1.0), seed=0):
        T, F = _ico(sub)
        self.T = T * np.array(squash)
        self.n, self.nv = n, len(T)
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * (n * self.nv), [], [[i * self.nv + j for j in f] for i in range(n) for f in F])
        for nm in ("a", "rs"):
            at = me.attributes.new(nm, "FLOAT", "POINT")
            v = np.repeat(np.random.default_rng(seed).random(n), self.nv) if nm == "rs" else np.zeros(n * self.nv)
            at.data.foreach_set("value", v.astype(np.float32))
        me.materials.append(mat)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.ob.visible_shadow = False
        rng = np.random.default_rng(seed + 1)
        self.rot = [np.linalg.qr(rng.normal(size=(3, 3)))[0] for _ in range(min(n, 24))]

    def set(self, C, r, a, stretch=None):
        """C (n,3) centres, r (n,) or (n,3) radii, a (n,) alpha; stretch (n,3) elongates along a vector."""
        C = np.asarray(C, float)
        r = np.asarray(r, float)
        r3 = r[:, None, None] if r.ndim == 1 else r[:, None, :]
        T = np.stack([self.T @ self.rot[i % len(self.rot)].T for i in range(self.n)], 0)
        V = C[:, None, :] + T * r3
        if stretch is not None:
            st = np.asarray(stretch, float)
            ln = np.linalg.norm(st, axis=1, keepdims=True)
            u = st / np.maximum(ln, 1e-9)
            proj = (T * u[:, None, :]).sum(-1, keepdims=True)
            V = V + u[:, None, :] * proj * ln[:, None, :]
        _set_co(self.ob, V.reshape(-1, 3))
        al = np.repeat(np.clip(a, 0.0, 1.0), self.nv).astype(np.float32)
        self.ob.data.attributes["a"].data.foreach_set("value", al)
        self.ob.hide_render = not bool((np.asarray(a) > 0.003).any())


def puff_material(name, color="#e9f2ff", emit="#bfe6ff", emit_k=0.0, dens=0.9):
    """Soft steam / powder: blended, alpha = attribute a x a soft facing falloff x billowing noise."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    m.use_backface_culling = True
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Subsurface Weight"].default_value = 0.0
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    soft = _math(nt, "POWER", _math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"]), 1.6)
    n = _maprange(nt, _tnoise(nt, co, 1.6, 4.0, 0.6, w=_attr(nt, "rs")), 0.3, 0.75, 0.25, 1.0)
    a = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", soft, n), _math(nt, "MULTIPLY", _attr(nt, "a"), dens))
    nt.links.new(a, bsdf.inputs["Alpha"])
    if emit_k:
        bsdf.inputs["Emission Color"].default_value = rgba(emit)
        nt.links.new(_math(nt, "MULTIPLY", a, emit_k), bsdf.inputs["Emission Strength"])
    return m


def solid_fx_material(name, color, rough=0.6, sss=0.0, coat=0.0, emit=None, emit_k=0.0, sparkle=0.0):
    """Chunks / drops / beads: opaque but faded by alpha "a" (hashed, so a dying chunk dissolves)."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    var = _tnoise(nt, co, 3.0, 3.0)
    nt.links.new(_mix(nt, _math(nt, "MULTIPLY", var, 0.35), rgba(color), rgba("#9fb3c8")), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (0.6, 0.8, 1.0)
    bsdf.inputs["Coat Weight"].default_value = coat
    nt.links.new(_attr(nt, "a"), bsdf.inputs["Alpha"])
    nt.links.new(_bump(nt, var, 0.5, 0.01), bsdf.inputs["Normal"])
    if emit:
        bsdf.inputs["Emission Color"].default_value = rgba(emit)
        g = _math(nt, "MULTIPLY", _maprange(nt, _tvor(nt, co, 9.0), 0.0, 0.12, 1.0, 0.0), sparkle) if sparkle else None
        nt.links.new(_math(nt, "ADD", g, emit_k) if g is not None else _math(nt, "ADD", 0.0, emit_k),
                     bsdf.inputs["Emission Strength"])
    return m


class Ballistic:
    """Precomputed debris launched at event times: centre(t) = o + v tau + g tau^2 / 2 until it lands on
    z_floor, then it rests (snow) or vanishes in a ring (water)."""

    def __init__(self, specs, z_floor, rest=True, life=3.0):
        self.t0 = np.array([s[0] for s in specs])
        self.o = np.array([s[1] for s in specs], float)
        self.v = np.array([s[2] for s in specs], float)
        self.r = np.array([s[3] for s in specs], float)
        self.z, self.rest, self.life = z_floor, rest, life
        vz, h0 = self.v[:, 2], self.o[:, 2] - z_floor
        self.th = (vz + np.sqrt(np.maximum(vz * vz + 2 * 9.81 * np.maximum(h0, 0.0), 0.0))) / 9.81

    def at(self, t):
        tau = t - self.t0
        tc = np.clip(tau, 0.0, self.th)[:, None]
        p = self.o + self.v * tc + np.array((0.0, 0.0, -4.905)) * tc * tc
        flying = (tau > 0.0) & (tau < self.th)
        landed = tau >= self.th
        vel = self.v + np.array((0.0, 0.0, -9.81)) * tc
        if self.rest:
            a = np.where(tau > 0.0, np.clip(1.0 - (tau - self.th) / self.life, 0.0, 1.0), 0.0)
            a = np.where(landed, a, np.where(flying, 1.0, 0.0))
            r = self.r * np.where(landed, 0.75, 1.0)
        else:
            a = np.where(flying, 1.0, 0.0)
            r = self.r * (1.0 - 0.4 * np.clip(tau / np.maximum(self.th, 1e-3), 0, 1))
        p = np.where(a[:, None] > 0, p, self.o - np.array((0.0, 0.0, 50.0)))
        st = np.where(flying[:, None], vel * 0.03, 0.0)
        st = np.minimum(np.linalg.norm(st, axis=1, keepdims=True), 0.5) * st / np.maximum(
            np.linalg.norm(st, axis=1, keepdims=True), 1e-9)
        return p, r, a, st


def annulus(name, r_in, seg, nr, mat, col):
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
    return ob


def put_ring(ob, xy, z, R, a, yaw=0.0, sy=None):
    ob.location = (float(xy[0]), float(xy[1]), z)
    ob.rotation_euler = (0.0, 0.0, yaw)
    ob.scale = (R, R if sy is None else sy, 1.0)
    ob.color = (1.0, 1.0, 1.0, max(0.0, min(1.0, a)))
    ob.hide_render = bool(a < 0.01)


def powder_ring_mask(nt, co, bsdf):
    """A soft broken ring of kicked-up snow powder (annulus radius 0.55..1)."""
    X, Y, _ = _xyz(nt, co)
    rad = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Y, Y)))
    prof = _math(nt, "SINE", _math(nt, "MULTIPLY", _maprange(nt, rad, 0.55, 1.0), math.pi))
    brk = _maprange(nt, _tnoise(nt, co, 4.0, 4.0), 0.35, 0.65)
    return _math(nt, "MULTIPLY", prof, brk)


def footprint_obj(name, mat, col, length=0.62, width=0.36, depth=0.07, toes=3, claw=True):
    """A pressed print in snow: an oval dish with a raised, broken rim, toe pits and claw slots. Faces up."""
    bm = bmesh.new()
    nu, nv = 28, 9
    rows = []
    for j in range(nv):
        rr = j / (nv - 1) * 1.35
        row = []
        for i in range(nu):
            a = 2 * math.pi * i / nu
            x, y = math.cos(a) * width / 2 * rr, math.sin(a) * length / 2 * rr
            if rr <= 1.0:
                z = -depth * (1.0 - rr ** 4)
            else:
                z = 0.045 * math.sin((rr - 1.0) / 0.35 * math.pi) * (0.7 + 0.3 * math.sin(3 * a + 1.0))
            row.append(bm.verts.new((x, y, z)))
        rows.append(row)
    for j in range(nv - 1):
        for i in range(nu):
            bm.faces.new((rows[j][i], rows[j][(i + 1) % nu], rows[j + 1][(i + 1) % nu], rows[j + 1][i]))
    bm.faces.new(list(reversed(rows[0])))
    for k in range(toes):
        x = (k - (toes - 1) / 2) * width * 0.32
        c = (x, length * 0.62, 0.0)
        vs = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)["verts"]
        for v in vs:
            v.co = Vector((c[0] + v.co.x * width * 0.14, c[1] + v.co.y * width * 0.16, min(0.0, v.co.z) * depth * 0.9))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.shade_smooth()
    ob = _link(bpy.data.objects.new(name, me), col)
    return ob


# ------------------------------------------------------------------------------------------- materials
def fur_material(name, stops, frost=0.0, frost_col="#f4fbff", dirt="#8d8576", sheen=0.6, sss=0.25, rough=0.62,
                 glow=None):
    """Fur cards: a colour ramp root -> tip along "tv", per-strand variation from "rs" (some strands darker
    or dirtier), a fine strand-line texture across the card, frost crystals sparkling on the tips (clear coat
    + bright specks), subsurface so backlit fur edges glow. glow=(hex, VALUE_NODE, gain) lights the tips."""
    m, nt, bsdf = _new_mat(name)
    tv, rs = _attr(nt, "tv"), _attr(nt, "rs")
    uvw = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    c = _ramp(nt, tv, stops)
    c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, rs, 0.75, 1.0), 0.6), c, rgba(dirt))
    c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, rs, 0.0, 0.3, 0.35, 0.0), 1.0), c, rgba(stops[0][1]))
    clump = _tnoise(nt, uvw, 2.2, 3.0)
    c = _mix(nt, _math(nt, "MULTIPLY", clump, 0.25), c, rgba(stops[min(1, len(stops) - 1)][1]))
    strands = _lines(nt, _tnoise(nt, uvw, 60.0, 2.0), 0.08)
    fr = None
    if frost:
        fr = _math(nt, "MULTIPLY", _math(nt, "POWER", tv, 2.0),
                   _maprange(nt, _tnoise(nt, uvw, 5.0, 3.0, w=rs), 0.42, 0.62))
        fr = _math(nt, "MULTIPLY", fr, frost)
        c = _mix(nt, fr, c, rgba(frost_col))
    nt.links.new(c, bsdf.inputs["Base Color"])
    rgh = _sum(nt, (strands, 0.12), (fr, -0.4)) if fr is not None else _math(nt, "MULTIPLY", strands, 0.12)
    nt.links.new(_math(nt, "ADD", rgh, rough, clamp=True), bsdf.inputs["Roughness"])
    bsdf.inputs["Sheen Weight"].default_value = sheen
    bsdf.inputs["Sheen Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.9, 0.8)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    if fr is not None:
        nt.links.new(_math(nt, "MULTIPLY", fr, 0.9), bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.08
        spark = _math(nt, "MULTIPLY", _maprange(nt, _tvor(nt, uvw, 140.0), 0.0, 0.06, 1.0, 0.0), fr)
        bsdf.inputs["Emission Color"].default_value = rgba("#dff6ff")
        em = _math(nt, "MULTIPLY", spark, 1.8)
        if glow:
            gc, node, gain = glow
            em = _math(nt, "ADD", em, _math(nt, "MULTIPLY", _math(nt, "POWER", tv, 3.0), _math(nt, "MULTIPLY", _val(nt, node), gain)))
        nt.links.new(em, bsdf.inputs["Emission Strength"])
    elif glow:
        gc, node, gain = glow
        bsdf.inputs["Emission Color"].default_value = rgba(gc)
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", tv, 3.0), _math(nt, "MULTIPLY", _val(nt, node), gain)),
                     bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, strands, 0.35, 0.004), bsdf.inputs["Normal"])
    return m


def hide_skin_material(name, base="#2a313b", tint="#46525e", crack="#7fe9ff", crack_node="CRACK_GLOW",
                       sss_col=(0.5, 0.6, 1.0), coat=0.45, pores=38.0, frost=0.0, crack_k=1.0, crack_w=0.012):
    """Bare hide (face, palms, soles, under the fur): five noise layers in object space (blotches, mid
    variation, wrinkle folds, pores, fine grain), subsurface, a glazed clear coat, a hoar-frost crust on the
    upward faces if frost > 0, and glowing cracks (crack_node scales them) for the emissive accent."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    _, _, NZ = _xyz(nt, geo.outputs["Normal"])
    blot = _maprange(nt, _tnoise(nt, co, 1.2, 4.0), 0.4, 0.65)
    med = _tnoise(nt, co, 5.0, 6.0, 0.6)
    wm = nt.nodes.new("ShaderNodeMapping")
    wm.inputs["Scale"].default_value = (2.0, 2.0, 9.0)
    nt.links.new(co, wm.inputs["Vector"])
    folds = _maprange(nt, _tnoise(nt, wm.outputs["Vector"], 2.0, 3.0), 0.4, 0.7)
    pr = _maprange(nt, _tvor(nt, co, pores), 0.0, 0.18, 1.0, 0.0)
    cracks = _math(nt, "MULTIPLY", _lines(nt, _tnoise(nt, co, 3.2, 6.0, 0.65), crack_w),
                   _maprange(nt, _tnoise(nt, co, 1.1, 2.0), 0.56, 0.66))
    c = _mix(nt, blot, rgba(base), rgba(tint))
    c = _mix(nt, _math(nt, "MULTIPLY", med, 0.3), c, rgba("#1a1e25"))
    c = _mix(nt, _math(nt, "MULTIPLY", folds, 0.35), c, rgba("#14171c"))
    c = _mix(nt, _math(nt, "MULTIPLY", pr, 0.4), c, rgba("#101216"))
    fr = None
    if frost:
        fr = _math(nt, "MULTIPLY", _maprange(nt, NZ, 0.2, 0.8),
                   _maprange(nt, _tnoise(nt, co, 7.0, 5.0), 0.45, 0.6))
        fr = _math(nt, "MULTIPLY", fr, frost)
        c = _mix(nt, fr, c, rgba("#e8f4ff"))
    c = _mix(nt, _math(nt, "MULTIPLY", cracks, 0.8), c, rgba("#0b3c52"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    rough = _sum(nt, (med, 0.25), (pr, 0.15), (folds, 0.1))
    nt.links.new(_math(nt, "ADD", rough, 0.3, clamp=True), bsdf.inputs["Roughness"])
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.22
    bsdf.inputs["Subsurface Weight"].default_value = 0.25
    bsdf.inputs["Subsurface Radius"].default_value = sss_col
    bsdf.inputs["Subsurface Scale"].default_value = 0.04
    h = _sum(nt, (med, 0.4), (folds, 0.9), (pr, -0.4), (cracks, -0.5), (blot, 0.2))
    if fr is not None:
        h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", fr, 0.6))
    nt.links.new(_bump(nt, h, 0.4, 0.02), bsdf.inputs["Normal"])
    bsdf.inputs["Emission Color"].default_value = rgba(crack)
    nt.links.new(_math(nt, "MULTIPLY", cracks, _val(nt, crack_node, crack_k)), bsdf.inputs["Emission Strength"])
    return m


def keratin_material(name, stops, frost=0.0, rings=18.0, glow=None):
    """Horns, claws, teeth (tubes with "tv"): a ramp root -> tip, growth rings, fine scratches, subsurface,
    wet coat, and a frost crust on the upper side if frost > 0."""
    m, nt, bsdf = _new_mat(name)
    tv = _attr(nt, "tv")
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    _, _, NZ = _xyz(nt, geo.outputs["Normal"])
    ring = _math(nt, "POWER", _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", _math(nt, "MULTIPLY", tv, rings * 6.283)), 0.5), 0.5), 3.0)
    scratch = _lines(nt, _tnoise(nt, co, 25.0, 2.0), 0.02)
    c = _ramp(nt, tv, stops)
    c = _mix(nt, _math(nt, "MULTIPLY", ring, 0.35), c, rgba("#1d1a18"))
    c = _mix(nt, _math(nt, "MULTIPLY", scratch, 0.3), c, rgba("#d8d2c4"))
    fr = None
    if frost:
        fr = _math(nt, "MULTIPLY", _maprange(nt, NZ, -0.1, 0.6), _maprange(nt, _tnoise(nt, co, 9.0, 4.0), 0.4, 0.58))
        fr = _math(nt, "MULTIPLY", fr, frost)
        c = _mix(nt, fr, c, rgba("#eef8ff"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.38
    bsdf.inputs["Coat Weight"].default_value = 0.6
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    bsdf.inputs["Subsurface Weight"].default_value = 0.3
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.75, 0.5)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    h = _sum(nt, (ring, 0.6), (scratch, -0.3))
    if fr is not None:
        h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", fr, 0.8))
        spark = _math(nt, "MULTIPLY", _maprange(nt, _tvor(nt, co, 90.0), 0.0, 0.07, 1.0, 0.0), fr)
        bsdf.inputs["Emission Color"].default_value = rgba("#e8fbff")
        nt.links.new(_math(nt, "MULTIPLY", spark, 2.5), bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, h, 0.3, 0.01), bsdf.inputs["Normal"])
    if glow:
        gc, node, gain, pw = glow
        bsdf.inputs["Emission Color"].default_value = rgba(gc)
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", tv, pw), _math(nt, "MULTIPLY", _val(nt, node), gain)),
                     bsdf.inputs["Emission Strength"])
    return m


def ice_material(name, glow_node=None, gain=1.0):
    """Clear blue ice (icicles, frost beads): glassy coat, faint inner glow, sparkle."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    n = _tnoise(nt, co, 6.0, 4.0)
    nt.links.new(_mix(nt, n, rgba("#bfe6ff"), rgba("#f2fbff")), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Subsurface Weight"].default_value = 0.6
    bsdf.inputs["Subsurface Radius"].default_value = (0.4, 0.7, 1.0)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    bsdf.inputs["Emission Color"].default_value = rgba("#8fe4ff")
    em = _math(nt, "ADD", _math(nt, "MULTIPLY", n, 0.25), 0.1)
    if glow_node:
        em = _math(nt, "MULTIPLY", em, _math(nt, "ADD", _math(nt, "MULTIPLY", _val(nt, glow_node, 1.0), gain), 0.4))
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, n, 0.3, 0.01), bsdf.inputs["Normal"])
    return m


def knob(mats, name, value):
    for m in mats:
        n = m.node_tree.nodes.get(name)
        if n is not None:
            n.outputs[0].default_value = value
