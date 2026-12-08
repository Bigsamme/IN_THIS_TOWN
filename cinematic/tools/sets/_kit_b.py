"""Builder B's reusable set pieces (cliff_lighthouse, swamp_boardwalk, old_town_canal, subway_platform,
mine_entrance, trainyard). Everything goes through K (tools/build_environment.py) for the shared kit:
    sys.path.insert(0, os.path.dirname(__file__)); import _kit_b as KB
Conventions as in K: props are built in a local frame (K.LF) facing -y; "rand" on every repeated part.
"""
from __future__ import annotations

import math
import random

import bmesh
from mathutils import Matrix, Vector

D2R = math.pi / 180.0


# ------------------------------------------------------------------------------------------------ utilities
class Offset:
    """Build a group of K helpers (which assume z = 0 ground or -y walls) and then move everything it made
    by (dx, dy, dz) and turn it by yaw about (pivot): objects, lights, and the private Batch's meshes.
        with KB.Offset(kit, K, (0, 0, 14.0)) as B2:   ... K.window(kit, B2, ...) ...
    """

    def __init__(self, kit, K, d=(0.0, 0.0, 0.0), yaw=0.0, pivot=(0.0, 0.0)):
        self.kit, self.K, self.d, self.yaw, self.pivot = kit, K, Vector(d), yaw, pivot

    def __enter__(self):
        self.before = set(o.name for o in self.kit.root.all_objects)
        self.B = self.K.Batch(self.kit)
        return self.B

    def _M(self):
        px, py = self.pivot
        return (Matrix.Translation(self.d) @ Matrix.Translation((px, py, 0.0)) @ Matrix.Rotation(self.yaw * D2R, 4, "Z")
                @ Matrix.Translation((-px, -py, 0.0)))

    def __exit__(self, *a):
        import bpy
        M = self._M()
        self.B.flush()                                              # new objects: moved with the rest below
        bpy.context.view_layer.update()                             # matrix_world of objects placed by .location
        for o in self.kit.root.all_objects:
            if o.name in self.before or o.name.startswith(("spawn_", "cam_")):
                continue
            if o.parent is not None and o.parent.name not in self.before:
                continue                                            # children ride their parent
            o.matrix_world = M @ o.matrix_world
            for k in ("rest_loc",):
                if k in o:
                    del o[k]
        return False


def M_at(x, y, z, yaw=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw * D2R, 4, "Z")


def xform(bm, verts, M):
    for v in verts:
        v.co = M @ v.co


def fbm(x, y, seed=0.0, oct=4):
    """Cheap deterministic value noise sum (pure Python) for terrain."""
    s, a, f = 0.0, 1.0, 1.0
    for i in range(oct):
        s += a * (math.sin(x * 0.11 * f + seed * 1.3 + i * 2.1) * math.cos(y * 0.13 * f - seed * 0.7 + i * 1.3)
                  + 0.5 * math.sin((x + y) * 0.07 * f + i * 3.7 + seed))
        a *= 0.5
        f *= 2.03
    return s / 1.9


def grid(kit, K, name, nx, ny, fn, mats, col="DRESSING", smooth=True, mi_fn=None, rand_fn=None):
    """A quad grid where fn(i, j) -> (x, y, z): terrain, cliffs (non-uniform rows), water lanes."""
    bm = K.new_bm()
    vs = [[bm.verts.new(fn(i, j)) for i in range(nx)] for j in range(ny)]
    layer = bm.faces.layers.float.get("rand")
    for j in range(ny - 1):
        for i in range(nx - 1):
            f = bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
            if mi_fn:
                f.material_index = mi_fn(f.calc_center_median())
            if rand_fn and layer is not None:
                f[layer] = rand_fn(i, j)
    return kit.obj(name, bm, mats, col=col, smooth=smooth)


def rock(bm, c, r, rng, squash=(1.0, 1.0, 0.75), mi=0, sub=2, rand=None, yaw=None):
    """A lumpy boulder: displaced icosphere, flattened, randomly turned."""
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)["verts"]
    ph = [rng.uniform(0, 6.3) for _ in range(6)]
    for v in vs:
        x, y, z = v.co
        d = 1.0 + 0.16 * math.sin(3.1 * x + ph[0]) * math.sin(2.7 * y + ph[1]) + 0.1 * math.sin(5.3 * z + ph[2]) \
            + 0.05 * math.sin(9.0 * x + 7.0 * z + ph[3])
        if z < -0.35:
            d *= 0.85
        v.co = Vector((x * d * squash[0] * r, y * d * squash[1] * r, z * d * squash[2] * r))
    M = Matrix.Translation(c) @ Matrix.Rotation(yaw if yaw is not None else rng.uniform(0, 6.3), 4, "Z") \
        @ Matrix.Rotation(rng.uniform(-0.25, 0.25), 4, "X")
    xform(bm, vs, M)
    layer = bm.faces.layers.float.get("rand")
    for f in {f for v in vs for f in v.link_faces}:
        f.material_index = mi
        if layer is not None:
            f[layer] = rand if rand is not None else rng.random()
    return vs


def mat(kit, name, color, rough=0.6, **kw):
    return kit.mat("kb_" + name, color, rough, **kw)


def glow_mat(kit, name, color, emit, emit_color=None, **kw):
    return kit.mat("kb_" + name, color, 0.3, emit=emit, emit_color=emit_color or color, **kw)


# ------------------------------------------------------------------------------------------------ ropes / rails
def rope_rail(kit, K, name, pts, h=0.95, post_every=1.7, z_of=None, rope_mat=None, post_mat=None, two=True,
              col="DRESSING", sag=0.07):
    """Timber posts along a polyline of (x, y, z_ground) with one or two sagging hemp ropes threaded through
    eye bolts. One mesh for the posts (rand tint per post), one curve per rope span."""
    rng = kit.rng
    rope_mat = rope_mat or mat(kit, "hemp", "#9c8358", 0.85, kind="fabric", bump=0.6, rand_tint=0.3)
    post_mat = post_mat or mat(kit, "post_wood", "#6a5844", 0.8, kind="wood", tile=0.6, bump=0.5, rand_tint=0.45,
                               grime=0.6)
    bm = K.new_bm()
    tops = []
    for (a, b) in zip(pts[:-1], pts[1:]):
        A, Bv = Vector(a), Vector(b)
        n = max(1, int(round((Bv - A).length / post_every)))
        for i in range(n + (1 if (a, b) == (pts[-2], pts[-1]) else 0)):
            p = A.lerp(Bv, i / n)
            r = rng.random()
            lean = Vector((rng.gauss(0, 0.02), rng.gauss(0, 0.02), 0.0))
            K.bm_beam(bm, p - Vector((0, 0, 0.15)), p + Vector((0, 0, h + 0.08)) + lean, 0.1, 0.1, rand=r)
            K.bm_rod(bm, p + Vector((0, 0, h + 0.08)) + lean, p + Vector((0, 0, h + 0.14)) + lean, 0.065, 6, r2=0.02, rand=r)
            tops.append(p + lean)
    kit.obj(name + "_posts", bm, [post_mat], col=col, bevel=0.01)
    for zz in ((h, h * 0.55) if two else (h,)):
        for k, (p, q) in enumerate(zip(tops[:-1], tops[1:])):
            L = (q - p).length
            if L < 0.05 or L > post_every * 2.5:
                continue
            ps = [tuple(p.lerp(q, u) + Vector((0, 0, zz - sag * 4 * u * (1 - u) * (L / post_every)))) for u in (0, 0.25, 0.5, 0.75, 1.0)]
            kit.rope("%s_rope_%d_%d" % (name, int(zz * 100), k), ps, 0.022, rope_mat, col=col)
    return tops


def stair_flight(kit, K, name, a, b, width=1.2, rise=0.18, tread_mat=None, frame_mat=None, col="WALK",
                 supports_to=None):
    """A timber stair from a (top) to b (bottom), both (x, y, z) at the centre line: two stringers, open
    treads with nosings (rand tint each), and diagonal struts down to supports_to z (rock / water)."""
    rng = kit.rng
    A, Bv = Vector(a), Vector(b)
    d = Bv - A
    hz = Vector((d.x, d.y, 0.0))
    L = hz.length
    u = hz / L
    side = Vector((-u.y, u.x, 0.0))
    n = max(2, int(abs(d.z) / rise))
    tread_mat = tread_mat or mat(kit, "tread", "#7d6a55", 0.8, kind="wood", tile=0.6, bump=0.45, rand_tint=0.5,
                                 grime=0.55)
    frame_mat = frame_mat or mat(kit, "stair_frame", "#4f4236", 0.85, kind="wood", tile=0.7, bump=0.5,
                                 rand_tint=0.35, grime=0.7)
    bm = K.new_bm()
    for i in range(n):
        f = (i + 0.5) / n
        p = A + d * f
        z = A.z + d.z * (i + 1) / n
        c = Vector((p.x, p.y, z - 0.03))
        K.bm_box(bm, c, (L / n + 0.04, width, 0.05), rot_z=math.atan2(u.y, u.x), rand=rng.random())
    tb = K.new_bm()
    for s in (-1, 1):
        o = side * (width / 2 + 0.04) * s
        K.bm_beam(tb, A + o + Vector((0, 0, -0.05)), Bv + o + Vector((0, 0, -0.05)), 0.07, 0.28, rand=rng.random())
        if supports_to is not None:
            k = 1.0
            while k < L - 0.5:
                p = A + d * (k / L) + o
                foot = Vector((p.x, p.y, supports_to))
                if p.z - supports_to > 0.4:
                    K.bm_beam(tb, p + Vector((0, 0, -0.2)), foot, 0.11, 0.11, rand=rng.random())
                    K.bm_beam(tb, p + Vector((0, 0, -0.2)) - u * 1.2, foot + u * 0.1 + Vector((0, 0, 0.6)), 0.06, 0.06,
                              rand=rng.random())
                k += 2.2
    kit.obj(name + "_frame", tb, [frame_mat], col="DRESSING", bevel=0.01)
    return kit.obj(name, bm, [tread_mat], col=col, bevel=0.008)


def deck(kit, K, name, x0, x1, y0, y1, z, along="x", pitch=0.2, width=0.18, thick=0.07, matl=None, col="WALK",
         gaps=0.0, sag=0.0):
    """Planks with a top at z, running along x or y, staggered joints, rand tint, a hair of twist; `gaps`
    drops boards (a rotten boardwalk), `sag` bows the run downward in the middle."""
    rng = kit.rng
    matl = matl or mat(kit, "plank", "#776553", 0.78, kind="wood", tile=0.7, bump=0.4, rand_tint=0.55, macro=0.5,
                       grime=0.55)
    bm = K.new_bm()
    if along == "x":
        y = y1
        while y - width > y0 - 1e-6:
            if rng.random() >= gaps:
                cuts = sorted([x0] + [rng.uniform(x0 + 0.8, x1 - 0.8) for _ in range(max(0, int((x1 - x0) / 3.5)))] + [x1])
                for ca, cb in zip(cuts[:-1], cuts[1:]):
                    zz = z - thick / 2 - sag * math.sin(math.pi * ((y - y0) / max(1e-3, y1 - y0)))
                    K.bm_box(bm, ((ca + cb) / 2, y - width / 2, zz), (cb - ca - 0.012, width, thick),
                             rot_z=rng.uniform(-0.005, 0.005), rand=rng.random())
            y -= pitch
    else:
        x = x0
        while x + width < x1 + 1e-6:
            if rng.random() >= gaps:
                cuts = sorted([y0] + [rng.uniform(y0 + 0.8, y1 - 0.8) for _ in range(max(0, int((y1 - y0) / 3.5)))] + [y1])
                for ca, cb in zip(cuts[:-1], cuts[1:]):
                    zz = z - thick / 2 - sag * math.sin(math.pi * ((x - x0) / max(1e-3, x1 - x0)))
                    K.bm_box(bm, (x + width / 2, (ca + cb) / 2, zz), (width, cb - ca - 0.012, thick),
                             rot_z=rng.uniform(-0.005, 0.005), rand=rng.random())
            x += pitch
    return kit.obj(name, bm, [matl], col=col, bevel=0.007)


def piles(kit, K, name, pts, z_top, z_bot, r=0.16, matl=None, caps=True, bracing=True):
    """Timber piles (out of plumb), optional cap beam between consecutive ones and X bracing."""
    rng = kit.rng
    matl = matl or mat(kit, "pile_b", "#3e342a", 0.85, kind="wood", tile=0.7, bump=0.55, rand_tint=0.3, moss=1.0,
                       moss_z=z_bot + 0.6, moss_band=1.2, moss_color="#26331c")
    bm = K.new_bm()
    tops = []
    for (x, y) in pts:
        dx, dy = rng.gauss(0, 0.04), rng.gauss(0, 0.04)
        K.bm_cyl(bm, (x, y, z_bot), r * rng.uniform(0.9, 1.1), z_top - z_bot, 10, rand=rng.random())
        tops.append((x + dx, y + dy))
    kit.obj(name, bm, [matl], col="DRESSING", bevel=0.01)
    return tops


# ------------------------------------------------------------------------------------------------ props
def lantern_hang(kit, K, name, pos, energy=18.0, color="#ffb35c", sway=4.0, glass_key=None, chain=0.35):
    """A storm lantern hung from a hook: wire cage, glass chimney (lit), a real light; sways (pivot at hook)."""
    import bpy
    iron = mat(kit, "lantern_iron", "#202224", 0.45, kind="rust", tile=0.4, metallic=0.5, wear=0.5)
    piv = bpy.data.objects.new(name + "_pivot", None)
    piv.location = pos
    kit.cols["PRACTICAL"].objects.link(piv)
    bm = K.new_bm()
    K.bm_rod(bm, (0, 0, 0), (0, 0, -chain), 0.008, 4)
    z = -chain
    K.bm_cyl(bm, (0, 0, z - 0.06), 0.06, 0.05, 10, r2=0.02)
    K.bm_cyl(bm, (0, 0, z - 0.36), 0.085, 0.04, 12)
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        K.bm_rod(bm, (0.075 * math.cos(a), 0.075 * math.sin(a), z - 0.33), (0.06 * math.cos(a), 0.06 * math.sin(a), z - 0.08), 0.006, 4)
    ob = kit.obj(name, bm, [iron], col="DRESSING", bevel=0.002)
    ob.parent = piv
    gb = K.new_bm()
    K.bm_ball(gb, (0, 0, z - 0.2), 0.065, 12, 8, scale=(1.0, 1.0, 1.5))
    go = K.glow_obj(kit, name + "_glass", gb, glass_key or glow_mat(kit, "lantern_glow", "#ffe2b0", 9.0, "#ffae55"))
    go.parent = piv
    lt = K.plight(kit, name + "_light", "POINT", (0, 0, z - 0.2), color, energy, radius=0.05, volume=0.6)
    lt.parent = piv
    lt["base_energy"] = energy
    if sway:
        piv["sway"] = sway
    return piv, lt


def rope_coil(bm, K, c, r=0.28, turns=5, mi=0, rand=0.5):
    for k in range(turns):
        rr = r * (1.0 - 0.13 * k)
        n = 14
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            K.bm_rod(bm, (c[0] + rr * math.cos(a0), c[1] + rr * math.sin(a0), c[2] + 0.03 + 0.045 * k),
                     (c[0] + rr * math.cos(a1), c[1] + rr * math.sin(a1), c[2] + 0.03 + 0.045 * k), 0.025, 5, mi=mi, rand=rand)


def lobster_pot(bm, K, f, c, rng, mi_frame=0, mi_net=1):
    """A creel: half-cylinder hoops over a slatted base, netting panels (thin slabs)."""
    r = rng.random()
    L, W = 0.75, 0.5
    f.box(bm, (c[0], c[1], c[2] + 0.02), (L, W, 0.04), mi=mi_frame, rand=r)
    for k in range(4):
        x = c[0] - L / 2 + 0.05 + k * (L - 0.1) / 3
        pts = [(x, c[1] + W / 2 * math.cos(math.pi * i / 8), c[2] + 0.04 + 0.32 * math.sin(math.pi * i / 8)) for i in range(9)]
        for a, b in zip(pts[:-1], pts[1:]):
            f.rod(bm, a, b, 0.012, 5, mi=mi_frame, rand=r)
    for i in range(8):
        a0 = math.pi * i / 8
        a1 = math.pi * (i + 1) / 8
        p = [(c[0] - L / 2 + 0.05, c[1] + W / 2 * math.cos(a0), c[2] + 0.04 + 0.32 * math.sin(a0)),
             (c[0] + L / 2 - 0.05, c[1] + W / 2 * math.cos(a0), c[2] + 0.04 + 0.32 * math.sin(a0)),
             (c[0] + L / 2 - 0.05, c[1] + W / 2 * math.cos(a1), c[2] + 0.04 + 0.32 * math.sin(a1)),
             (c[0] - L / 2 + 0.05, c[1] + W / 2 * math.cos(a1), c[2] + 0.04 + 0.32 * math.sin(a1))]
        f.slab(bm, p, 0.004, mi=mi_net, rand=r)


def fishing_boat(kit, K, name, x, y, z, yaw=0.0, hull="#2f4f5f", cabin="#d8d2c2", length=6.0, lit=True):
    """A small wooden fishing boat: lofted hull with a sheer strake and rubbing strake, a wheelhouse with
    windows (one lit), mast with a crosstree, a stern lamp, nets and a fender row. Bobs on the swell."""
    import bpy
    rng = kit.rng
    m_hull = mat(kit, "hull_" + hull, hull, 0.6, kind="painted_wood", tile=0.6, bump=0.3, wear=0.7, world=False,
                 under_color="#4a3a2c")
    m_trim = mat(kit, "boat_trim", "#c9bfa6", 0.6, kind="painted_wood", tile=0.6, wear=0.6, world=False)
    m_cabin = mat(kit, "cabin_" + cabin, cabin, 0.6, kind="painted_wood", tile=0.6, wear=0.5, world=False)
    m_dark = mat(kit, "boat_dark", "#1e2226", 0.5, kind="rust", tile=0.5, wear=0.5, world=False)
    m_glass = kit.mat("kb_boatwin", "#ffcf8a", 0.3, emit=5.0, emit_color="#ffa851") if lit else mat(kit, "boat_glass", "#141a22", 0.1)
    bm = K.new_bm()
    L, W, D = length, length * 0.34, length * 0.17
    nu, nv = 18, 10
    rows = []
    for i in range(nu + 1):
        u = i / nu                                     # 0 stern -> 1 bow
        yy = -L / 2 + L * u
        w = W / 2 * (1.0 - (max(0.0, u - 0.55) / 0.45) ** 1.8) * (0.88 + 0.12 * math.sin(math.pi * min(1, u * 1.6)))
        sheer = D * (1.0 + 0.35 * max(0.0, u - 0.6) ** 1.5)
        ring = []
        for k in range(nv + 1):
            a = math.pi * k / nv                       # 0 = port gunwale, pi = starboard gunwale
            ring.append(bm.verts.new((-w * math.cos(a), yy, sheer - (D + sheer * 0.25) * math.sin(a) * (1 - 0.3 * u ** 3))))
        rows.append(ring)
    for i in range(nu):
        for k in range(nv):
            bm.faces.new((rows[i][k], rows[i + 1][k], rows[i + 1][k + 1], rows[i][k + 1]))
    bm.faces.new([rows[0][k] for k in range(nv + 1)])
    for f in bm.faces:
        f.material_index = 0
    for s in (-1, 1):                                   # rubbing strake + gunwale capping
        pts = [(s * W / 2 * (1.0 - (max(0.0, (i / 12) - 0.55) / 0.45) ** 1.8) * 1.02, -L / 2 + L * i / 12,
                D * (1.0 + 0.35 * max(0.0, i / 12 - 0.6) ** 1.5) - 0.02) for i in range(13)]
        for a, b in zip(pts[:-1], pts[1:]):
            K.bm_beam(bm, a, b, 0.07, 0.07, mi=1)
            K.bm_beam(bm, (a[0], a[1], a[2] - 0.35), (b[0], b[1], b[2] - 0.35), 0.05, 0.05, mi=1)
    K.bm_box(bm, (0, -L * 0.05, D - 0.05), (W * 0.82, L * 0.8, 0.05), mi=3)            # deck
    cy = -L * 0.12                                                                      # wheelhouse
    K.bm_box(bm, (0, cy, D + 0.75), (W * 0.55, 1.4, 1.5), mi=2)
    K.bm_box(bm, (0, cy - 0.05, D + 1.55), (W * 0.65, 1.65, 0.08), mi=1)
    for sx in (-1, 1):
        K.bm_box(bm, (sx * W * 0.276, cy + 0.15, D + 1.05), (0.03, 0.8, 0.45), mi=4)
    K.bm_box(bm, (0, cy + 0.705, D + 1.05), (W * 0.45, 0.03, 0.42), mi=4)
    K.bm_rod(bm, (0, cy + 0.2, D + 1.6), (0, cy + 0.2, D + 4.2), 0.05, 8, mi=3)        # mast
    K.bm_beam(bm, (-0.6, cy + 0.2, D + 3.5), (0.6, cy + 0.2, D + 3.5), 0.05, 0.05, mi=3)
    for s in (-1, 1):
        K.bm_beam(bm, (0, cy + 0.2, D + 4.1), (s * W * 0.42, cy + 0.2, D + 0.1), 0.015, 0.015, mi=3)
    for k in range(5):                                                                  # fenders
        K.bm_ball(bm, (-W / 2 - 0.05, -L * 0.3 + k * 0.6, D - 0.35), 0.11, 8, 6, mi=1, scale=(1, 1, 1.7))
    hull_ob = kit.obj(name, bm, [m_hull, m_trim, m_cabin, m_dark, m_glass], col="DRESSING", smooth=False, bevel=0.01)
    sm = hull_ob.modifiers.new("ws", "WEIGHTED_NORMAL")
    hull_ob.location = (x, y, z)
    hull_ob.rotation_euler = (0, 0, yaw * D2R)
    hull_ob["bob"] = 1.0
    if lit:
        lb = K.new_bm()
        K.bm_ball(lb, (0, cy + 0.2, D + 3.6), 0.07, 8, 6)
        lo = K.glow_obj(kit, name + "_masthead", lb, glow_mat(kit, "masthead", "#fff0d0", 10.0, "#ffe2b0"))
        lo.parent = hull_ob
        lt = K.plight(kit, name + "_light", "POINT", (0, cy + 0.2, D + 3.5), "#ffd8a0", 22.0, radius=0.05, volume=0.6)
        lt.parent = hull_ob
    return hull_ob


def flag(kit, K, name, pos, w=1.0, h=0.6, colors=("#b8322c", "#e8e0d0"), yaw=0.0):
    """A small two-colour pennant on its own pivot so "flap" flutters it."""
    bm = K.new_bm()
    K.bm_poly_slab(bm, [(0, 0, 0), (0, 0, -h), (w, 0, -h * 0.65), (w, 0, -h * 0.35)], 0.01, rand=0.2)
    K.bm_poly_slab(bm, [(0, -0.002, -h * 0.35), (0, -0.002, -h * 0.65), (w * 0.6, -0.002, -h * 0.55), (w * 0.6, -0.002, -h * 0.45)],
                   0.008, mi=1, rand=0.8)
    ob = kit.obj(name, bm, [mat(kit, "flag_a", colors[0], 0.8, kind="fabric", bump=0.2),
                            mat(kit, "flag_b", colors[1], 0.8, kind="fabric", bump=0.2)], col="DRESSING")
    ob.location = pos
    ob.rotation_euler = (math.pi / 2 * 0, 0.0, yaw * D2R)
    ob["flap"] = 18.0
    return ob


def far_lights(kit, K, B, pts, key_mat, r=0.25):
    bm = B.bm("kb_far_lights", [key_mat], col="PRACTICAL", shadow=False)
    for p in pts:
        K.bm_ball(bm, p, r, 6, 4, rand=kit.rng.random())


def poster_canvas(kit, K, name, pos, yaw, w, h, seed, palette, col="DRESSING"):
    """A procedural poster (no images): a paper slab whose face is built from coloured bands, a disc, a
    block of 'text' bars and a border, each a thin slab on top; torn corner. Returns the object."""
    rng = random.Random(seed)
    f = K.LF(pos, yaw)
    mats = [mat(kit, "poster_paper", "#e8dfc8", 0.85, kind="fabric", bump=0.15, rand_tint=0.25)]
    for k, c in enumerate(palette):
        mats.append(mat(kit, "poster_%s" % c.strip("#"), c, 0.7, rand_tint=0.2))
    bm = K.new_bm()
    f.slab(bm, [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2 - 0.12), (w / 2 - 0.12, 0, h / 2), (-w / 2, 0, h / 2)],
           0.004, mi=0, rand=rng.random())
    nb = rng.randint(2, 4)
    y = -0.003
    zt = h / 2 - 0.08
    big = rng.random() < 0.6
    for k in range(nb):
        hh = h * rng.uniform(0.08, 0.22)
        mi = 1 + rng.randrange(len(palette))
        f.box(bm, (0, y, zt - hh / 2), (w - 0.1, 0.004, hh), mi=mi, rand=rng.random())
        zt -= hh + 0.03
    if big:
        rr = min(w, h) * rng.uniform(0.18, 0.28)
        f.rod(bm, (rng.uniform(-0.1, 0.1) * w, y - 0.004, -h * 0.1), (rng.uniform(-0.1, 0.1) * w, y - 0.006, -h * 0.1), rr, 20,
              mi=1 + rng.randrange(len(palette)), rand=rng.random())
    for k in range(rng.randint(3, 6)):
        zz = -h / 2 + 0.08 + k * 0.06
        ww = (w - 0.2) * rng.uniform(0.4, 0.95)
        f.box(bm, (-w / 2 + 0.1 + ww / 2, y - 0.002, zz), (ww, 0.004, 0.025), mi=1, rand=0.95)
    return kit.obj(name, bm, mats, col=col)


def beam_material(kit, name, color="#fff0c8", strength=1.2):
    """A volumetric-looking light shaft without volumes: additive emission that fades along the cone (object
    -y = 0 at the lamp -> 1 at the far end, stored in the "tv" attribute) and toward the silhouette edges."""
    import bpy
    from scenekit.common import rgba
    key = "kb_" + name
    if key in kit.mats:
        return kit.mats[key]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = rgba(color)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_type, at.attribute_name = "GEOMETRY", "tv"
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5

    def mth(op, a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    fade = mth("POWER", mth("SUBTRACT", 1.0, at.outputs["Fac"]), 2.2)
    face = mth("POWER", lw.outputs["Facing"], 2.0)
    edge = mth("SUBTRACT", 1.0, face)
    s = mth("MULTIPLY", mth("MULTIPLY", fade, edge), strength)
    nt.links.new(s, em.inputs["Strength"])
    nt.links.new(em.outputs[0], add.inputs[0])
    nt.links.new(tr.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    kit.mats[key] = m
    return m


def light_beam(kit, K, name, origin, yaw, length=60.0, r0=0.35, r1=4.0, pitch=-2.0, color="#fff0c8", strength=1.0,
               spin=None):
    """A lighthouse / searchlight shaft: an open cone along local +y from the lamp; "spin" turns it."""
    import bpy
    import numpy as np
    seg, rings = 24, 16
    verts, faces, tv = [], [], []
    for j in range(rings + 1):
        u = j / rings
        r = r0 + (r1 - r0) * u
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((r * math.cos(a), length * u, r * math.sin(a)))
            tv.append(u)
    for j in range(rings):
        for i in range(seg):
            a, b = j * seg + i, j * seg + (i + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    at = me.attributes.new("tv", "FLOAT", "POINT")
    at.data.foreach_set("value", np.asarray(tv, dtype=np.float32))
    me.materials.append(beam_material(kit, "beam_" + color.strip("#"), color, strength))
    ob = bpy.data.objects.new(name, me)
    kit.cols["PRACTICAL"].objects.link(ob)
    ob.location = origin
    ob.rotation_euler = (pitch * D2R, 0.0, yaw * D2R)
    ob.visible_shadow = False
    if spin:
        ob["spin"] = spin
    return ob


# ------------------------------------------------------------------------------------------------ swamp kit
def deck_seg(kit, K, name, a, b, width, z, matl=None, col="WALK", gaps=0.0, pitch=0.21, board=0.19, thick=0.07):
    """Planks laid ACROSS an arbitrary straight run a -> b (x, y), top at z; two stringers below; rand tint;
    gaps = fraction of missing boards (a rotten walk)."""
    rng = kit.rng
    matl = matl or mat(kit, "plank", "#776553", 0.78, kind="wood", tile=0.7, bump=0.4, rand_tint=0.55, macro=0.5,
                       grime=0.55)
    A, Bv = Vector((a[0], a[1], 0.0)), Vector((b[0], b[1], 0.0))
    d = Bv - A
    L = d.length
    u = d / L
    yaw = math.atan2(u.y, u.x)
    bm = K.new_bm()
    s = pitch / 2
    while s < L:
        if rng.random() >= gaps:
            c = A + u * s
            K.bm_box(bm, (c.x, c.y, z - thick / 2 + rng.uniform(-0.008, 0.004)),
                     (board + rng.uniform(-0.015, 0.005), width + rng.uniform(-0.05, 0.05), thick),
                     rot_z=yaw + rng.uniform(-0.03, 0.03), rand=rng.random())
        s += pitch
    ob = kit.obj(name, bm, [matl], col=col, bevel=0.007)
    sb = K.new_bm()
    side = Vector((-u.y, u.x, 0.0))
    for sd in (-1, 1):
        p = side * (width / 2 - 0.15) * sd
        K.bm_beam(sb, A + p + Vector((0, 0, z - thick - 0.1)), Bv + p + Vector((0, 0, z - thick - 0.1)), 0.09, 0.2,
                  rand=rng.random())
    kit.obj(name + "_stringers", sb, [mat(kit, "pile_b", "#3e342a", 0.85)], col="DRESSING", bevel=0.01)
    return ob


def stick_rail(kit, K, name, pts, z, h=1.0, post=1.8, matl=None, col="SOLID", missing=0.06):
    """A rustic timber handrail along a polyline at deck height z: posts, a top rail and a mid rail (both a
    little crooked), and INDIVIDUAL stick balusters between posts (rand tint; some missing or leaning)."""
    rng = kit.rng
    matl = matl or mat(kit, "rail_wood", "#6b5a45", 0.82, kind="wood", tile=0.5, bump=0.5, rand_tint=0.5, grime=0.6,
                       moss=0.5, moss_top=0.6, moss_z=-9, moss_band=0.1, moss_color="#4a5a2a")
    obs = []
    for k, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
        bm = K.new_bm()
        A, Bv = Vector((a[0], a[1], z)), Vector((b[0], b[1], z))
        d = Bv - A
        L = d.length
        n = max(1, int(round(L / post)))
        up = Vector((0, 0, 1))
        for i in range(n + 1):
            p = A + d * (i / n)
            K.bm_beam(bm, p + up * -0.3, p + up * (h + 0.06) + Vector((rng.gauss(0, 0.015), rng.gauss(0, 0.015), 0)),
                      0.1, 0.1, rand=rng.random())
        for zz, w in ((h, 0.09), (h * 0.5, 0.06)):
            K.bm_beam(bm, A + up * zz + Vector((0, 0, rng.uniform(-0.02, 0.02))), Bv + up * zz, w, w * 0.8,
                      rand=rng.random())
        nb = int(L / 0.32)
        for i in range(1, nb):
            if rng.random() < missing:
                continue
            p = A + d * (i / nb)
            lean = Vector((rng.gauss(0, 0.03), rng.gauss(0, 0.03), 0)) if rng.random() < 0.15 else Vector((0, 0, 0))
            K.bm_rod(bm, p + up * 0.02, p + up * (h - 0.02) + lean, 0.022, 5, rand=rng.random())
        obs.append(kit.obj("%s_%d" % (name, k), bm, [matl], col=col, bevel=0.005))
    return obs


def cypress(kit, K, B, name, x, y, h, rng, water_z=0.0, foliage=None, moss=None, bark=None, knees=True):
    """A bald cypress standing in water: a flared, fluted buttress base, a tapering trunk (its own SOLID
    object), crooked branches with flattened foliage clumps, hanging Spanish moss strands and knees poking
    out of the water around it. Canopy, moss and knees go into the shared batch (DRESSING)."""
    bark = bark or mat(kit, "cypress_bark", "#5a4a3c", 0.9, kind="wood", tile=0.35, bump=0.7, rand_tint=0.4,
                       moss=1.0, moss_z=water_z + 0.2, moss_band=1.4, moss_color="#3a4a26", streaks=0.5,
                       streak_period=3.0, streak_color="#2a241c")
    bm = K.new_bm()
    r0 = 0.32 + 0.02 * h
    rr = rng.random()
    K.bm_cyl(bm, (x, y, water_z - 1.0), r0 * 2.6, 1.8, 12, r2=r0 * 1.15, rand=rr)          # flare
    for k in range(7):                                                                       # buttress flutes
        a = 2 * math.pi * k / 7 + rng.uniform(-0.2, 0.2)
        K.bm_beam(bm, (x + r0 * 3.2 * math.cos(a), y + r0 * 3.2 * math.sin(a), water_z - 0.2),
                  (x + r0 * 0.9 * math.cos(a), y + r0 * 0.9 * math.sin(a), water_z + 1.9), 0.22, 0.3, rand=rr)
    K.bm_cyl(bm, (x, y, water_z + 0.6), r0 * 1.15, h * 0.75, 12, r2=r0 * 0.45, rand=rr)
    tx, ty = x + rng.uniform(-0.4, 0.4), y + rng.uniform(-0.4, 0.4)
    K.bm_rod(bm, (x, y, water_z + 0.6 + h * 0.74), (tx, ty, water_z + h), r0 * 0.46, 10, r2=0.06, rand=rr)
    ends = []
    for k in range(rng.randint(5, 8)):
        zb = water_z + h * rng.uniform(0.45, 0.92)
        a = rng.uniform(0, 2 * math.pi)
        L = rng.uniform(1.6, 3.6) * (1.2 - (zb - water_z) / h * 0.5)
        mid = (x + 0.5 * L * math.cos(a), y + 0.5 * L * math.sin(a), zb + rng.uniform(0.1, 0.6))
        end = (x + L * math.cos(a + rng.uniform(-0.3, 0.3)), y + L * math.sin(a + rng.uniform(-0.3, 0.3)),
               zb + rng.uniform(0.3, 1.4))
        br = B.bm("kb_cypress_branches", [bark], smooth=True)
        K.bm_rod(br, (x, y, zb), mid, 0.11, 6, r2=0.08, rand=rr)
        K.bm_rod(br, mid, end, 0.08, 6, r2=0.035, rand=rr)
        ends += [mid, end]
    ob = kit.obj(name, bm, [bark], col="SOLID", smooth=True, bevel=0.0)
    fol = B.bm("kb_cypress_foliage", [foliage or mat(kit, "cypress_foliage", "#3f4f2a", 0.85, kind="fabric", tile=0.2,
                                                     bump=0.8, rand_tint=0.6,
                                                     palette=["#3f4f2a", "#56602e", "#4a3f22", "#33402a"])],
               smooth=True)
    for p in ends[1::2] + [(tx, ty, water_z + h - 0.3)]:
        for j in range(rng.randint(2, 4)):
            c = (p[0] + rng.uniform(-0.7, 0.7), p[1] + rng.uniform(-0.7, 0.7), p[2] + rng.uniform(-0.2, 0.5))
            K.bm_ball(fol, c, rng.uniform(0.7, 1.3), 9, 6, scale=(1.3, 1.1, 0.45), rand=rng.random())
    ms = B.bm("kb_spanish_moss", [moss or mat(kit, "spanish_moss", "#7d8466", 0.95, kind="fabric", tile=0.15, bump=0.6,
                                              rand_tint=0.5)], smooth=False)
    for p in ends:
        for j in range(rng.randint(5, 10)):
            top = Vector((p[0] + rng.uniform(-0.5, 0.5), p[1] + rng.uniform(-0.5, 0.5), p[2] - 0.05))
            L = rng.uniform(0.5, 2.2)
            w = rng.uniform(0.05, 0.14)
            a = rng.uniform(0, math.pi)
            dv = Vector((math.cos(a), math.sin(a), 0.0)) * w
            pts = [top - dv, top + dv, top + dv * 0.3 + Vector((0, 0, -L)) + Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), 0)),
                   top - dv * 0.3 + Vector((0, 0, -L * rng.uniform(0.8, 1.0)))]
            K.bm_poly_slab(ms, [tuple(q) for q in pts], 0.012, rand=rng.random())
    if knees:
        kb = B.bm("kb_cypress_knees", [bark], smooth=True)
        for k in range(rng.randint(4, 9)):
            a, d = rng.uniform(0, 2 * math.pi), rng.uniform(1.4, 3.2)
            hh = rng.uniform(0.25, 0.8)
            K.bm_cyl(kb, (x + d * math.cos(a), y + d * math.sin(a), water_z - 0.3), rng.uniform(0.1, 0.18), hh + 0.3, 7,
                     r2=0.03, rand=rng.random())
    return ob


def lily_pads(kit, K, B, centre, radius, n, rng, water_z=0.0, flowers=0.15):
    """Floating pads with a notch, slightly cupped, rand tint; a few with white-pink flowers."""
    pm = B.bm("kb_lily_pads", [mat(kit, "lily_pad", "#3d6a2e", 0.45, kind="fabric", tile=0.2, bump=0.3, rand_tint=0.6,
                                   palette=["#3d6a2e", "#55772f", "#6a6a2a", "#2f5a32"])], shadow=False)
    fm = B.bm("kb_lily_flowers", [mat(kit, "lily_flower", "#efe0ea", 0.5, rand_tint=0.4, palette=["#f2e8ee", "#f0b8d0"])])
    for k in range(n):
        a, d = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
        cx, cy = centre[0] + d * math.cos(a), centre[1] + d * math.sin(a)
        r = rng.uniform(0.15, 0.42)
        rot = rng.uniform(0, 2 * math.pi)
        notch = 0.5
        pts = [(cx, cy, water_z + 0.012)]
        for i in range(15):
            ang = rot + notch / 2 + (2 * math.pi - notch) * i / 14
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang), water_z + 0.02))
        K.bm_poly_slab(pm, pts, 0.008, rand=rng.random())
        if rng.random() < flowers:
            for i in range(7):
                ang = 2 * math.pi * i / 7
                K.bm_ball(fm, (cx + 0.06 * math.cos(ang), cy + 0.06 * math.sin(ang), water_z + 0.07), 0.05, 6, 4,
                          scale=(1.6, 0.7, 0.6), yaw=ang, rand=rng.random())


def fireflies(kit, K, name, centre, size, n, rng, color="#d8ff6a", period=2.2, drift=2.0, phase=0.0, emit=30.0):
    """A cloud of fireflies: one object with its OWN emissive material so envload "blink"s it, and "drift"
    so the swarm wanders; each fly is a tiny glowing bead."""
    bm = K.new_bm()
    for k in range(n):
        p = (centre[0] + rng.uniform(-1, 1) * size[0], centre[1] + rng.uniform(-1, 1) * size[1],
             centre[2] + rng.uniform(-1, 1) * size[2])
        K.bm_ball(bm, p, rng.uniform(0.025, 0.045), 6, 4, rand=rng.random())
    m = kit.mat("kb_firefly_%s" % name, "#f4ffb0", 0.3, emit=emit, emit_color=color)
    ob = K.glow_obj(kit, name, bm, m)
    ob["blink"], ob["phase"], ob["drift"] = period, phase, drift
    return ob


def corrugated_roof(bm, K, x0, x1, y0, y1, z_lo, z_hi, mi=0, pitch=0.076, rand=0.5):
    """A sloped tin roof (low edge at y0, high edge at y1) with real ridges: thin rounded ribs on a slab."""
    K.bm_slab(bm, ((x0, y0, z_lo), (x1, y0, z_lo), (x1, y1, z_hi), (x0, y1, z_hi)), 0.03, mi)
    x = x0 + pitch / 2
    while x < x1:
        K.bm_rod(bm, (x, y0, z_lo + 0.01), (x, y1, z_hi + 0.01), 0.014, 4, mi=mi, rand=rand)
        x += pitch * 2
