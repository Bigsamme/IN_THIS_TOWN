"""Builder A's reusable set pieces (not a set itself: the leading underscore keeps the loader off it).

    sys.path.insert(0, os.path.dirname(__file__)); import _kit_a as KA
    KA.init(K)                                   # K = tools/build_environment.py, passed to build(kit, K)

Everything builds through K's primitives (K.bm_box, K.bm_beam, K.LF ...) so geometry, "rand" tints and the
collection layout match the fairground. Frames: like K.LF, a prop is built facing -y at its origin and turned by
yaw (yaw 90 faces +x, 180 faces +y)."""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

K = None
D2R = math.pi / 180.0


def init(k):
    global K
    K = k


# ============================================================================================ materials
def ground_material(kit, name, c_lo, c_mid, c_hi, rough=0.85, scale=0.35, bump=0.35, speck=None, tufts=0.0):
    """Noise ground with no tiling at any distance: three colours by two layered noises (large patches, then
    mid variation), fine grit / speckles, optional grass-tuft bump; world-space so neighbouring objects agree."""
    from scenekit.common import rgba
    from scenekit.materials import _maprange, _math, _mix, _noise
    if name in kit.mats:
        return kit.mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    pos = nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    big = _maprange(nt, _noise(nt, pos, scale * 0.12, 5.0, 0.55), 0.35, 0.7)
    mid = _maprange(nt, _noise(nt, pos, scale * 0.8, 6.0, 0.6), 0.3, 0.75)
    fine = _noise(nt, pos, scale * 18.0, 3.0, 0.6)
    c = _mix(nt, big, rgba(c_lo), rgba(c_mid))
    c = _mix(nt, _math(nt, "MULTIPLY", mid, 0.6), c, rgba(c_hi))
    c = _mix(nt, _math(nt, "MULTIPLY", fine, 0.25), c, rgba(c_lo))
    if speck:
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = scale * 40.0
        nt.links.new(pos, vor.inputs["Vector"])
        sp = _maprange(nt, vor.outputs["Distance"], 0.0, 0.12, 1.0, 0.0)
        c = _mix(nt, _math(nt, "MULTIPLY", sp, 0.7), c, rgba(speck))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_maprange(nt, mid, 0.0, 1.0, rough - 0.1, min(1.0, rough + 0.1)), bsdf.inputs["Roughness"])
    h = _math(nt, "ADD", _math(nt, "MULTIPLY", fine, 0.6), _math(nt, "MULTIPLY", mid, 0.4))
    if tufts:
        t = _noise(nt, pos, scale * 60.0, 2.0, 0.5)
        h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", t, tufts))
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = bump
    b.inputs["Distance"].default_value = 0.02
    nt.links.new(h, b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    kit.mats[name] = m
    return m


def mat(kit, name, color, rough=0.6, **kw):
    return kit.mat("ka_" + name, color, rough, **kw)


def emit_mat(kit, name, color, strength, emit_color=None, **kw):
    return kit.mat("ka_" + name, color, 0.3, emit=strength, emit_color=emit_color or color, **kw)


def flick_mat(kit, name, color, strength, emit_color=None, **kw):
    """A private emissive copy so envload can stutter ONE object."""
    return kit.mat("ka_flk_" + name, color, 0.3, emit=strength, emit_color=emit_color or color, **kw)


# ============================================================================================ geometry helpers
def arch_pts(w, hs, n=7, z0=0.0, pointed=True):
    """Outline of an arched opening (counter-clockwise seen from -y), x across, z up: a pointed (equilateral)
    or round arch springing at hs above z0. Convex, so it can be a K.bm_poly_slab."""
    pts = [(w / 2, z0), (w / 2, z0 + hs)]
    if pointed:
        for k in range(1, n + 1):
            a = k / n * (math.pi / 3)
            pts.append((-w / 2 + w * math.cos(a), z0 + hs + w * math.sin(a)))
        pts = pts[:-1] + [(0.0, z0 + hs + w * math.sin(math.pi / 3))]
        for k in range(n - 1, -1, -1):
            a = k / n * (math.pi / 3)
            pts.append((w / 2 - w * math.cos(a), z0 + hs + w * math.sin(a)))
    else:
        for k in range(1, 2 * n):
            a = k / (2 * n) * math.pi
            pts.append((w / 2 * math.cos(a), z0 + hs + w / 2 * math.sin(a)))
        pts.append((-w / 2, z0 + hs))
    pts.append((-w / 2, z0))
    out = []
    for p in pts:
        if not out or (abs(out[-1][0] - p[0]) > 1e-6 or abs(out[-1][1] - p[1]) > 1e-6):
            out.append(p)
    return out


def arch_apex(w, hs, pointed=True):
    return hs + (w * math.sin(math.pi / 3) if pointed else w / 2)


def tilt(bm, verts, pivot, rx=0.0, ry=0.0, rz=0.0):
    M = Matrix.Rotation(rz, 3, "Z") @ Matrix.Rotation(ry, 3, "Y") @ Matrix.Rotation(rx, 3, "X")
    K._op_rotate(bm, cent=pivot, matrix=M, verts=verts)


def gutter_run(bm, a, b, mi=0, rand=None):
    """Half-round-ish box gutter from a to b (any horizontal direction) with brackets every 0.9 m."""
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    u = d / L
    s = Vector((-u.y, u.x, 0.0))
    K.bm_beam(bm, a, b, 0.14, 0.03, mi=mi, rand=rand)
    K.bm_beam(bm, a + s * 0.07 + Vector((0, 0, 0.05)), b + s * 0.07 + Vector((0, 0, 0.05)), 0.02, 0.1, mi=mi, rand=rand)
    K.bm_beam(bm, a - s * 0.07 + Vector((0, 0, 0.04)), b - s * 0.07 + Vector((0, 0, 0.04)), 0.02, 0.08, mi=mi, rand=rand)
    k = 0.4
    while k < L:
        p = a + u * k
        K.bm_beam(bm, p - s * 0.09 - Vector((0, 0, 0.02)), p + s * 0.09 - Vector((0, 0, 0.02)), 0.03, 0.03, mi=mi, rand=rand)
        k += 0.9


def downpipe_run(bm, top, bottom_z, out, mi=0, rand=None):
    """Vertical downpipe from a gutter outlet at `top`, standing off a wall whose outward normal is `out`, with
    wall brackets and a kicked shoe."""
    top, out = Vector(top), Vector(out).normalized()
    p1 = top - Vector((0, 0, 0.25))
    p2 = p1 - out * 0.12 - Vector((0, 0, 0.25))
    K.bm_rod(bm, top, p1, 0.042, 8, mi=mi, rand=rand)
    K.bm_rod(bm, p1, p2, 0.042, 8, mi=mi, rand=rand)
    base = Vector((p2.x, p2.y, bottom_z + 0.3))
    K.bm_rod(bm, p2, base, 0.045, 8, mi=mi, rand=rand)
    K.bm_rod(bm, base + Vector((0, 0, 0.04)), base + out * 0.22 - Vector((0, 0, 0.24)), 0.045, 8, mi=mi, rand=rand)
    z = bottom_z + 1.2
    while z < p2.z - 0.3:
        K.bm_box(bm, (p2.x + out.x * 0.06, p2.y + out.y * 0.06, z), (0.13, 0.13, 0.05), mi=mi, rand=rand)
        z += 1.5


def sag_pts(a, b, sag, n=14):
    A, B = Vector(a), Vector(b)
    return [tuple(A.lerp(B, k / n) - Vector((0.0, 0.0, sag * 4.0 * (k / n) * (1 - k / n)))) for k in range(n + 1)]


def wire(kit, name, a, b, sag=0.6, r=0.012, col="DRESSING"):
    return kit.rope(name, sag_pts(a, b, sag), r, K.fgm(kit, "wire"), col=col)


# ============================================================================================ trees
def conifer(kit, B, name, x, y, h=9.0, r=3.2, mat_key="yew", seed=0, trunk_r=0.35, layers=None, col="DRESSING"):
    """A dark yew / pine silhouette: a fluted trunk and a heap of lumpy noise-displaced foliage clumps whose
    radius tapers up the tree, each with its own rand tint (no two clumps the same green)."""
    rng = random.Random(seed)
    fol = K.Batch(kit)
    bm = K.new_bm()
    K.bm_cyl(bm, (x, y, -0.2), trunk_r, h * 0.55, 10, r2=trunk_r * 0.6, rand=rng.random())
    for k in range(4):                                                 # buttress roots
        a = k * math.pi / 2 + rng.uniform(-0.3, 0.3)
        K.bm_rod(bm, (x, y, 0.8), (x + math.cos(a) * trunk_r * 2.6, y + math.sin(a) * trunk_r * 2.6, -0.05),
                 trunk_r * 0.45, 6, r2=trunk_r * 0.15, rand=rng.random())
    kit.obj(name + "_trunk", bm, [mat(kit, "bark", "#2e2620", 0.9, kind="wood", tile=0.4, bump=0.7, rand_tint=0.3,
                                      moss=0.6, moss_z=0.3, moss_band=1.2)], col="SOLID" if col == "SOLID" else "DRESSING",
            bevel=0.0)
    fm = mat(kit, "foliage_" + mat_key, {"yew": "#17241a", "pine": "#18261e", "oak": "#202b17",
                                         "maple": "#2b2a16"}.get(mat_key, "#17241a"), 0.85, kind="stone", tile=0.25,
             bump=0.8, rand_tint=0.55, grime=0.6)
    fb = fol.bm(name + "_foliage", [fm], col="DRESSING", smooth=True)
    n = layers or int(h * 4.5)
    for k in range(n):
        u = rng.random() ** 0.8
        z = 1.6 + u * (h - 1.6)
        rr = r * (1.0 - u) ** 0.85 + 0.35
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0.0, rr * 0.85)
        c = (x + math.cos(a) * d, y + math.sin(a) * d, z)
        s = rng.uniform(0.6, 1.25) * (0.5 + 0.5 * rr / r) * r * 0.42
        vs = bmesh.ops.create_icosphere(fb, subdivisions=2, radius=1.0)["verts"]
        lay = fb.faces.layers.float.get("rand")
        rv = rng.random()
        for v in vs:
            nrm = v.co.normalized()
            v.co = nrm * (1.0 + 0.22 * math.sin(nrm.x * 5 + k) * math.sin(nrm.y * 4 + 2 * k) + rng.uniform(-0.08, 0.08))
            v.co = Vector((v.co.x * s, v.co.y * s, v.co.z * s * 0.8)) + Vector(c)
        for f in {f for v in vs for f in v.link_faces}:
            f[lay] = rv
    fol.flush()


def bare_tree(kit, B, name, x, y, h=7.0, seed=0, spread=1.0, col="DRESSING"):
    """A leafless branching tree (recursive tapered rods): a silhouette against the sky."""
    rng = random.Random(seed)
    bm = B.bm("ka_bare_trees", [mat(kit, "bark_grey", "#2a2622", 0.9, kind="wood", tile=0.4, bump=0.6, rand_tint=0.3)],
              col=col)

    def br(p, d, L, r, depth):
        q = p + d * L
        K.bm_rod(bm, p, q, r, 6, r2=r * 0.68, rand=rng.random())
        if depth == 0 or r < 0.015:
            return
        for _ in range(rng.choice((2, 2, 3))):
            nd = (d + Vector((rng.uniform(-0.9, 0.9) * spread, rng.uniform(-0.9, 0.9) * spread, rng.uniform(0.0, 0.7)))).normalized()
            br(q, nd, L * rng.uniform(0.6, 0.8), r * 0.66, depth - 1)
    br(Vector((x, y, -0.1)), Vector((rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), 1.0)).normalized(), h * 0.36,
       0.07 * h / 7.0 + 0.08, 5)


def treeline(kit, name, x0, x1, y, depth=8.0, h=(7.0, 13.0), seed=0, mat_key="pine", density=1.0):
    """A cheap continuous treeline silhouette: overlapping cones / blobs on a strip (DRESSING, one object)."""
    rng = random.Random(seed)
    bm = K.new_bm()
    fm = mat(kit, "treeline_" + mat_key, {"pine": "#0f1914", "oak": "#151c12"}.get(mat_key, "#0f1914"), 0.9,
             kind="stone", tile=0.6, bump=0.6, rand_tint=0.5, grime=0.3)
    x = x0
    while x < x1:
        hh = rng.uniform(*h)
        yy = y + rng.uniform(0.0, depth)
        r = rng.uniform(1.4, 2.6)
        if mat_key == "pine":
            K.bm_cyl(bm, (x, yy, -0.3), r, hh, 7, r2=0.1, rand=rng.random())
            K.bm_cyl(bm, (x, yy, hh * 0.35), r * 0.8, hh * 0.55, 7, r2=0.05, rand=rng.random())
        else:
            K.bm_ball(bm, (x, yy, hh * 0.6), r * 1.6, 8, 6, rand=rng.random(), scale=(1.0, 1.0, hh / (r * 3.0)))
        x += rng.uniform(1.2, 2.6) / density
    return kit.obj(name, bm, [fm], col="DRESSING")


# ============================================================================================ far layers
def far_hills(kit, name, x0, x1, y0, y1, zf, mat_key="#141b22", step=10.0):
    xs = [x0 + step * i for i in range(int((x1 - x0) / step) + 1)]
    ys = [y0 + step * j for j in range(int((y1 - y0) / step) + 1)]
    return K._grid(kit, name, xs, ys, zf, mat(kit, "hill_" + mat_key, mat_key, 0.97, kind="stone", tile=6.0,
                                                bump=0.2, grime=0.0))


def far_cottages(kit, B, name, n, xr, yr, zf, seed=0, lit=0.35, color="#1c2129"):
    """Silhouetted cottages on a hillside, a few windows still lit (emissive only), chimneys."""
    rng = random.Random(seed)
    bm = K.new_bm()
    win = B.bm("ka_far_windows", [mat(kit, "far_window", "#ffcf8a", 0.4, emit=5.0, emit_color="#ffb060",
                                      emit_rand=0.6)], col="PRACTICAL", shadow=False)
    for k in range(n):
        x, y = rng.uniform(*xr), rng.uniform(*yr)
        w, d, h = rng.uniform(4.0, 8.0), rng.uniform(4.5, 7.0), rng.uniform(3.5, 6.5)
        z0 = zf(x + w / 2, y + d / 2) - 0.5
        K.gable_block(bm, x, x + w, y, y + d, z0, h, rng.uniform(1.6, 3.0))
        K.bm_box(bm, (x + w * 0.25, y + d * 0.5, z0 + h + 1.6), (0.6, 0.6, 1.6))
        if rng.random() < lit:
            for j in range(rng.randint(1, 3)):
                K.bm_box(win, (x + rng.uniform(0.7, w - 0.7), y - 0.03, z0 + rng.choice((1.4, 3.8))),
                         (0.7, 0.05, 0.85), rand=rng.random())
    kit.obj(name, bm, [mat(kit, "far_town_" + color, color, 0.95)], col="DRESSING")


# ============================================================================================ lamps
def gas_lamp(kit, B, name, x, y, h=3.4, state="lit", energy=36.0, color="#ffc98a", keep=True, seed=0):
    """A churchyard gas lamp: square fluted post on a stepped base, ladder bar, a four-paned lantern head with
    a pyramid hood and finial. state lit / flicker / dead. -> the light (or None)."""
    rng = random.Random(seed)
    bm = K.new_bm()
    r = rng.random()
    K.bm_box(bm, (x, y, 0.12), (0.42, 0.42, 0.24), rand=r)
    K.bm_box(bm, (x, y, 0.33), (0.3, 0.3, 0.18), rand=r)
    K.bm_cyl(bm, (x, y, 0.42), 0.085, h - 0.9, 8, r2=0.06, rand=r)
    for k in range(8):
        a = k * math.pi / 4
        K.bm_rod(bm, (x + 0.085 * math.cos(a), y + 0.085 * math.sin(a), 0.5),
                 (x + 0.06 * math.cos(a), y + 0.06 * math.sin(a), h - 0.55), 0.012, 4, rand=r)
    K.bm_beam(bm, (x - 0.32, y, h - 0.62), (x + 0.32, y, h - 0.62), 0.04, 0.04, rand=r)     # ladder bar
    for sx in (-1, 1):
        K.bm_ball(bm, (x + sx * 0.33, y, h - 0.62), 0.03, 6, 4, rand=r)
    K.bm_cyl(bm, (x, y, h - 0.5), 0.13, 0.08, 8, rand=r)
    K.bm_box(bm, (x, y, h - 0.42), (0.36, 0.36, 0.03), rand=r)
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_box(bm, (x + sx * 0.16, y + sy * 0.16, h - 0.17), (0.025, 0.025, 0.48), rand=r)
    K.bm_cyl(bm, (x, y, h + 0.07), 0.3, 0.26, 4, r2=0.05, rand=r)
    K.bm_rod(bm, (x, y, h + 0.33), (x, y, h + 0.55), 0.02, 6, r2=0.004, rand=r)
    K.bm_ball(bm, (x, y, h + 0.42), 0.035, 6, 4, rand=r)
    ob = kit.obj(name, bm, [K.fgm(kit, "iron_dark")], bevel=0.004)
    ob.rotation_euler = (0, 0, 0)
    gb = K.new_bm()
    K.bm_box(gb, (x, y, h - 0.17), (0.29, 0.29, 0.44), rand=rng.random())
    if state == "dead":
        K.bm_box(B.bm("ka_lamp_dead", [K.fgm(kit, "globe_dead")]), (x, y, h - 0.17), (0.29, 0.29, 0.44))
        gb.free()
        return None
    m = K.flicker_mat(kit, name, "globe_warm") if state == "flicker" else K.fgm(kit, "globe_warm")
    go = K.glow_obj(kit, name + "_glass", gb, m, smooth=False)
    lt = K.plight(kit, name + "_light", "POINT", (x, y, h - 0.15), color, energy, radius=0.08, volume=0.8, keep=keep)
    if state == "flicker":
        ph = rng.uniform(0, 6)
        for o in (go, lt):
            o["emit_flicker"], o["phase"] = 0.9, ph
    return lt


def candle_lantern(kit, B, name, x, y, z, yaw=0.0, energy=6.0, flicker=True, seed=0):
    """A small grave lantern / memorial candle box: black metal, four glass sides lit by a candle."""
    rng = random.Random(seed)
    f = K.LF((x, y, z), yaw)
    bm = B.bm("ka_grave_lanterns", [K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.002)
    f.box(bm, (0, 0, 0.015), (0.16, 0.16, 0.03))
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.box(bm, (sx * 0.07, sy * 0.07, 0.13), (0.015, 0.015, 0.22))
    f.box(bm, (0, 0, 0.245), (0.17, 0.17, 0.02))
    f.rod(bm, (0, 0, 0.25), (0, 0, 0.33), 0.06, 4, r2=0.01)
    f.rod(bm, (0, 0, 0.33), (0, 0, 0.38), 0.008, 6)
    gb = K.new_bm()
    f.box(gb, (0, 0, 0.13), (0.13, 0.13, 0.2), rand=rng.random())
    m = flick_mat(kit, name, "#ffd9a0", 6.0, "#ff9a3c") if flicker else emit_mat(kit, "grave_candle", "#ffd9a0", 6.0, "#ff9a3c")
    go = K.glow_obj(kit, name + "_glass", gb, m, smooth=False)
    lt = K.plight(kit, name + "_light", "POINT", f.p((0, 0, 0.14)), "#ff9a4a", energy, radius=0.03, volume=0.3,
                  shadow=False, keep=True)
    if flicker:
        ph = rng.uniform(0, 6)
        for o in (go, lt):
            o["emit_flicker"], o["phase"] = 0.7, ph
    return lt


# ============================================================================================ street furniture
def car(kit, name, x, y, yaw=0.0, color="#3a4a5a", kind="sedan", col="SOLID", lights=False, seed=0):
    """A 1950s-60s car silhouette with real volume: body with wheel arches, cabin with glass, chrome bumpers and
    trim, wheels with hubcaps, tail fins (sedan) or a box (wagon / pickup). Front faces -y before yaw."""
    rng = random.Random(seed)
    f = K.LF((x, y, 0.0), yaw)
    bm = K.new_bm()
    L, W = (5.2, 1.95) if kind != "compact" else (4.2, 1.75)
    r = rng.random()
    f.box(bm, (0, 0, 0.62), (W, L, 0.5), mi=0, rand=r)                          # body
    f.box(bm, (0, -L / 2 + 0.25, 0.5), (W - 0.1, 0.5, 0.3), mi=0, rand=r)
    for sy in (-1, 1):                                                          # bumpers
        f.box(bm, (0, sy * (L / 2 + 0.06), 0.42), (W + 0.04, 0.12, 0.14), mi=2)
    f.box(bm, (W / 2 + 0.005, 0, 0.7), (0.02, L * 0.85, 0.04), mi=2)            # side trim
    f.box(bm, (-W / 2 - 0.005, 0, 0.7), (0.02, L * 0.85, 0.04), mi=2)
    if kind == "pickup":
        f.box(bm, (0, -0.45, 1.15), (W - 0.15, 1.4, 0.56), mi=0, rand=r)
        f.box(bm, (0, 1.4, 1.0), (W, 2.2, 0.26), mi=0, rand=r)
        gl = [((0, -1.16, 1.15), (W - 0.25, 0.02, 0.4)), ((W / 2 - 0.07, -0.45, 1.18), (0.02, 1.1, 0.36)),
              ((-W / 2 + 0.07, -0.45, 1.18), (0.02, 1.1, 0.36))]
    else:
        cl = 2.4 if kind != "wagon" else 3.3
        cy = 0.1 if kind != "wagon" else 0.5
        f.box(bm, (0, cy, 1.12), (W - 0.2, cl, 0.5), mi=0, rand=r)
        f.box(bm, (0, cy, 1.38), (W - 0.3, cl - 0.3, 0.04), mi=0, rand=r)
        gl = [((0, cy - cl / 2 - 0.01, 1.12), (W - 0.32, 0.02, 0.4)), ((0, cy + cl / 2 + 0.01, 1.12), (W - 0.32, 0.02, 0.4)),
              ((W / 2 - 0.09, cy, 1.13), (0.02, cl - 0.25, 0.38)), ((-W / 2 + 0.09, cy, 1.13), (0.02, cl - 0.25, 0.38))]
        if kind == "sedan":
            for sx in (-1, 1):                                                  # tail fins
                f.slab(bm, [(sx * (W / 2 - 0.05), L / 2 - 0.05, 0.85), (sx * (W / 2 - 0.05), L / 2 - 1.3, 0.87),
                            (sx * (W / 2 - 0.05), L / 2 - 0.1, 1.08)], 0.08, mi=0, rand=r)
    for c, s in gl:
        f.box(bm, c, s, mi=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = (sx * (W / 2 - 0.12), sy * (L / 2 - 0.95), 0.36)
            f.rod(bm, (c[0] - 0.12 * sx, c[1], c[2]), (c[0] + 0.05 * sx, c[1], c[2]), 0.34, 14, mi=3)
            f.rod(bm, (c[0] + 0.05 * sx, c[1], c[2]), (c[0] + 0.07 * sx, c[1], c[2]), 0.17, 12, mi=2)
    mats = [mat(kit, "car_" + color, color, 0.32, kind="rust", tile=1.5, bump=0.15, metallic=0.5, wear=0.2,
                world=False), K.fgm(kit, "glass_dark"), mat(kit, "chrome", "#d8dce0", 0.15, metallic=1.0),
            mat(kit, "tyre", "#141414", 0.8)]
    ob = kit.obj(name, bm, mats, col=col, bevel=0.03)
    if lights:
        lb = K.new_bm()
        for sx in (-1, 1):
            f.box(lb, (sx * (W / 2 - 0.25), L / 2 + 0.02, 0.62), (0.22, 0.04, 0.1))
        K.glow_obj(kit, name + "_tail", lb, emit_mat(kit, "taillight", "#ff3020", 6.0), smooth=False)
    return ob


def telegraph_pole(kit, B, name, x, y, h=8.5, yaw=0.0, arms=2, seed=0):
    """A creosoted pole with cross-arms, insulators and a transformer can on some; -> list of wire hook points."""
    rng = random.Random(seed)
    f = K.LF((x, y, 0.0), yaw)
    bm = B.bm("ka_poles", [mat(kit, "pole", "#3a2e24", 0.85, kind="wood", tile=0.5, bump=0.5, rand_tint=0.4),
                           mat(kit, "insulator", "#6f8f8a", 0.2)], col="DRESSING")
    r = rng.random()
    lean = rng.uniform(-0.03, 0.03)
    f.rod(bm, (0, 0, -0.2), (lean * h, 0, h), 0.15, 10, r2=0.11, rand=r)
    hooks = []
    for k in range(arms):
        z = h - 0.4 - 0.7 * k
        f.beam(bm, (lean * z - 1.1, 0, z), (lean * z + 1.1, 0, z), 0.1, 0.12, rand=r)
        for xx in (-0.95, -0.45, 0.45, 0.95):
            f.rod(bm, (lean * z + xx, 0, z + 0.06), (lean * z + xx, 0, z + 0.2), 0.035, 6, mi=1)
            hooks.append(f.p((lean * z + xx, 0, z + 0.2)))
    if rng.random() < 0.5:
        f.rod(bm, (lean * h * 0.7 + 0.3, 0, h - 2.4), (lean * h * 0.7 + 0.3, 0, h - 1.5), 0.22, 10, rand=r)
    for k in range(int(h / 0.5)):                                    # climbing steps
        if k > 4:
            s = 1 if k % 2 else -1
            f.rod(bm, (0, 0, 0.5 * k), (s * 0.25, 0, 0.5 * k), 0.012, 4)
    return hooks


# ============================================================================================ sky
def moon_sky(kit, E, az, el, dist=70.0, seed=0, moon_r=2.7, sun_energy=0.2, clouds=True):
    """K.moon_and_clouds with the cloud banks placed RELATIVE to the moon's azimuth (K's are fixed toward -y),
    so the moon can sit behind any set. az 0 = -y (like K), 180 = +y. -> moon position."""
    from scenekit import materials
    rng = random.Random(seed)

    def at(a, e, d):
        a, e = a * D2R, e * D2R
        return Vector(E) + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * d
    mp = at(az, el, dist)
    if "fg_moon" not in kit.mats:
        kit.mats["fg_moon"] = materials.moon_material("fg_moon", "#e9efff", 26.0)
        kit.emissive.append("fg_moon")
        kit.mats["fg_cloud"] = materials.cloud_material("fg_cloud", "#141b2a", "#a9bde8", 1.1)
        kit.emissive.append("fg_cloud")
    mb = K.new_bm()
    K.bm_ball(mb, mp, moon_r, 32, 18)
    K.glow_obj(kit, "sky_moon", mb, kit.mats["fg_moon"], col="DRESSING")
    if clouds:
        cb = bmesh.new()
        for (da, e, d, sx, sz, n) in ((-3.0, el - 6.5, dist * 1.1, 30.0, 3.2, 10), (14.0, el + 7.5, dist * 1.17, 34.0, 4.2, 10),
                                      (-26.0, el + 2.0, dist * 1.23, 22.0, 2.6, 7), (6.0, max(4.0, el - 14.0), dist * 1.5, 70.0, 4.5, 12),
                                      (-44.0, el - 9.0, dist * 1.4, 40.0, 4.0, 8), (40.0, el - 4.0, dist * 1.3, 36.0, 3.5, 8)):
            a = az + da
            c = at(a, e, d)
            tang = Vector((math.cos(a * D2R), math.sin(a * D2R), 0.0))
            for k in range(n):
                u = (k / max(1, n - 1) - 0.5) * sx
                p = c + tang * u + Vector((0.0, 0.0, rng.uniform(-0.3, 0.45) * sz * (1.0 - abs(u) / sx)))
                vs = bmesh.ops.create_icosphere(cb, subdivisions=2, radius=1.0)["verts"]
                K._op_scale(cb, vec=(rng.uniform(0.18, 0.32) * sx, rng.uniform(2.0, 4.0), sz * rng.uniform(0.45, 0.85)), verts=vs)
                for v in vs:
                    v.co.z = max(v.co.z, -sz * 0.18) + rng.uniform(-0.15, 0.15) * sz * 0.3
                K._op_rotate(cb, cent=(0, 0, 0), matrix=Matrix.Rotation(-a * D2R, 3, "Z"), verts=vs)
                K._op_translate(cb, vec=p, verts=vs)
        co = kit.obj("sky_clouds", cb, [kit.mats["fg_cloud"]], col="DRESSING", smooth=True)
        co.visible_shadow = False
    d = (Vector(E) - mp).normalized()
    moon = K.plight(kit, "moonlight", "SUN", tuple(mp), "#b8ccff", sun_energy, keep=True, volume=1.0,
                    rot=tuple(d.to_track_quat("-Z", "Y").to_euler()))
    moon.data.angle = 0.02
    return mp


# ============================================================================================ gothic pieces
def arch_frame(f, bm, w, hs, z0, depth=0.22, th=0.18, y=0.0, mi=0, rand=None, pointed=True, sill=True):
    """A dressed-stone surround round an arched opening in a wall plane (local y = wall face, -y outward):
    jamb blocks with alternating widths, voussoirs along the arch, a keystone, a projecting sill."""
    pts = arch_pts(w + th, hs, 6, z0, pointed)
    for sx in (-1, 1):                                                 # jambs, alternating block sizes
        z = z0
        k = 0
        while z < z0 + hs - 0.05:
            hh = min(0.32, z0 + hs - z)
            ww = th * (1.35 if k % 2 else 1.0)
            f.box(bm, (sx * (w / 2 + ww / 2 - 0.02), y - depth / 2, z + hh / 2), (ww, depth, hh - 0.015), mi=mi, rand=rand)
            z += hh
            k += 1
    arc = [p for p in pts if p[1] > z0 + hs - 1e-6]
    arc = sorted(arc, key=lambda p: -p[0])
    for (ax, az), (bx, bz) in zip(arc[:-1], arc[1:]):
        f.beam(bm, (ax, y - depth / 2, az), (bx, y - depth / 2, bz), depth, th, mi=mi, rand=rand)
    top = max(p[1] for p in pts)
    f.box(bm, (0, y - depth / 2 - 0.03, top - 0.02), (0.2, depth + 0.06, 0.3), mi=mi, rand=rand)
    if sill:
        f.box(bm, (0, y - depth / 2 - 0.05, z0 - 0.06), (w + 2 * th + 0.12, depth + 0.12, 0.12), mi=mi, rand=rand)


def leaded_glass(f, gbm, cbm, w, hs, z0, y=-0.03, cell=(0.22, 0.28), rng=None, pointed=True, diamond=False):
    """Glass of an arched light: rectangular cells (each its own rand -> palette colour) below the springing,
    one arched piece above; lead cames over every joint (+ a diamond lattice if asked)."""
    rng = rng or random.Random(0)
    nx = max(1, int(round(w / cell[0])))
    nz = max(1, int(round(hs / cell[1])))
    for i in range(nx):
        for j in range(nz):
            x0, x1 = -w / 2 + w * i / nx, -w / 2 + w * (i + 1) / nx
            zz0, zz1 = z0 + hs * j / nz, z0 + hs * (j + 1) / nz
            f.box(gbm, ((x0 + x1) / 2, y, (zz0 + zz1) / 2), (x1 - x0, 0.012, zz1 - zz0), rand=rng.random())
    top = [(x, z) for x, z in arch_pts(w, hs, 6, z0, pointed) if z >= z0 + hs - 1e-6]
    f.slab(gbm, [(x, y - 0.006, z) for x, z in top], 0.012, rand=rng.random())
    if cbm is None:
        return
    for i in range(1, nx):
        x = -w / 2 + w * i / nx
        f.box(cbm, (x, y - 0.012, z0 + hs / 2), (0.018, 0.012, hs))
    for j in range(0, nz + 1):
        f.box(cbm, (0, y - 0.012, z0 + hs * j / nz), (w, 0.012, 0.018))
    for (ax, az), (bx, bz) in zip(sorted(top, key=lambda p: p[0])[:-1], sorted(top, key=lambda p: p[0])[1:]):
        f.beam(cbm, (ax, y - 0.012, az), (bx, y - 0.012, bz), 0.012, 0.02)
    if diamond:
        for k in range(-nz, nx + nz):
            pass


def floodlight(kit, name, pos, target, color="#d6e2ff", energy=300.0, spread=40.0):
    """A ground floodlight: stake, yoke and a finned box housing with a glowing lens, aimed at `target`; a cold
    spot (keep_color) does the lighting. The motivated cool source for a floodlit church or a sign."""
    p, tg = Vector(pos), Vector(target)
    d = (tg - p).normalized()
    yaw = math.atan2(-d.x, d.y) / D2R + 180.0
    f = K.LF(tuple(p), yaw)
    bm = K.new_bm()
    f.box(bm, (0, 0, 0.05), (0.3, 0.3, 0.1))
    f.rod(bm, (0, 0, 0.1), (0, 0, 0.35), 0.03, 8)
    f.box(bm, (0, 0, 0.36), (0.42, 0.06, 0.04))
    pitch = math.asin(max(-1.0, min(1.0, d.z)))
    hv = []
    hv += f.box(bm, (0, 0, 0.5), (0.36, 0.22, 0.3))
    for k in range(5):
        hv += f.box(bm, (0, 0.13, 0.38 + k * 0.06), (0.34, 0.06, 0.012))
    tilt(bm, hv, f.p((0, 0, 0.5)), rz=0.0)
    ob = kit.obj(name, bm, [K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.004)
    lb = K.new_bm()
    f.box(lb, (0, -0.115, 0.5), (0.3, 0.012, 0.24))
    K.glow_obj(kit, name + "_lens", lb, emit_mat(kit, "flood_lens", "#eef4ff", 12.0, "#cfdcff"), smooth=False)
    lt = K.plight(kit, name + "_light", "SPOT", f.p((0, -0.2, 0.5)), color, energy, radius=0.15, volume=0.5,
                  keep=True, rot=tuple(d.to_track_quat("-Z", "Y").to_euler()), spot=(spread, 0.4))
    return lt


# ============================================================================================ turning K's -y props
def turned(kit, pivot, yaw, fn):
    """Run fn(B) — code that builds with K's -y-facing helpers (K.window, K.awning, K.wall_lantern ...) into a
    private Batch — then turn EVERYTHING it created by yaw degrees about the vertical through pivot, so the
    same props can face any direction. Mesh data is rewritten in place (identity transforms stay identity,
    blocker boxes stay tight); lights and tagged objects with their own transforms are moved as a whole."""
    before = set(bpy.data.objects.keys())
    Bp = K.Batch(kit)
    out = fn(Bp)
    Bp.flush()
    M = (Matrix.Translation(Vector(pivot)) @ Matrix.Rotation(yaw * D2R, 4, "Z") @ Matrix.Translation(-Vector(pivot)))
    for name in set(bpy.data.objects.keys()) - before:
        ob = bpy.data.objects[name]
        if ob.parent is not None:
            continue
        ident = ob.matrix_world == Matrix.Identity(4)
        if ob.type == "MESH" and ident and ob.data.users == 1:
            ob.data.transform(M)
        else:
            ob.matrix_world = M @ ob.matrix_world
    return out


def glass_mat(kit, name, color="#9fb8c8", alpha=0.22, rough=0.05):
    """See-through window glass (blended), so lit interiors read from outside."""
    key = "ka_glass_" + name
    if key not in kit.mats:
        m = kit.mat(key, color, rough, alpha=alpha, metallic=0.0)
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        m.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value = 1.0
    return kit.mats[key]


def neon_tube(kit, name, pts, mat, r=0.022, col="PRACTICAL"):
    """A bent neon tube along a polyline (a rope with an emissive material)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", r, 3
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (q[0], q[1], q[2], 1.0)
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    kit.cols[col].objects.link(ob)
    ob.visible_shadow = False
    return ob


# ============================================================================================ instancing
def scatter(kit, name, variants, pts, var, rot, scl, col="DRESSING"):
    """Real instancing: a point cloud (one vertex per plant) with a Geometry Nodes modifier that puts one of
    `variants` (objects, hidden from render, kept just under the ground) on every point with its own rotation
    and scale. Thousands of varied plants for the memory of a handful."""
    me = bpy.data.meshes.new(name + "_pts")
    me.from_pydata([tuple(p) for p in pts], [], [])
    for an, typ, vals in (("var", "INT", var), ("rot", "FLOAT_VECTOR", rot), ("scl", "FLOAT_VECTOR", scl)):
        a = me.attributes.new(an, typ, "POINT")
        if typ == "INT":
            a.data.foreach_set("value", [int(v) for v in vals])
        else:
            a.data.foreach_set("vector", [c for v in vals for c in v])
    ob = bpy.data.objects.new(name, me)
    kit.cols[col].objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_scatter", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    join = N.new("GeometryNodeJoinGeometry")
    for v in reversed(variants):
        oi = N.new("GeometryNodeObjectInfo")
        oi.transform_space = "ORIGINAL"
        oi.inputs["Object"].default_value = v
        oi.inputs["As Instance"].default_value = True
        L.new(oi.outputs["Geometry"], join.inputs["Geometry"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    L.new(gi.outputs["Geometry"], iop.inputs["Points"])
    L.new(join.outputs["Geometry"], iop.inputs["Instance"])

    def named(n, typ):
        a = N.new("GeometryNodeInputNamedAttribute")
        a.data_type = typ
        a.inputs["Name"].default_value = n
        return a.outputs["Attribute"]
    L.new(named("var", "INT"), iop.inputs["Instance Index"])
    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(named("rot", "FLOAT_VECTOR"), e2r.inputs["Euler"])
    L.new(e2r.outputs["Rotation"], iop.inputs["Rotation"])
    L.new(named("scl", "FLOAT_VECTOR"), iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs["Geometry"])
    mod = ob.modifiers.new("scatter", "NODES")
    mod.node_group = ng
    for v in variants:
        v.hide_render = True
    return ob


def plant_material(kit, name, green="#5d6b2c", dry="#a88e55", dead="#5e4b30", dry_amt=0.5):
    """Leaves of late-season corn: per INSTANCE colour (Object Info random: green, drying, dead), streaks
    along the blades (parallel veins), translucent (subsurface + a little sheen), slightly glossy."""
    from scenekit.common import rgba
    from scenekit.materials import _maprange, _math, _mix, _noise
    key = "ka_plant_" + name
    if key in kit.mats:
        return kit.mats[key]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    oi = nt.nodes.new("ShaderNodeObjectInfo").outputs["Random"]
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (40.0, 40.0, 3.0)
    nt.links.new(co, mp.inputs["Vector"])
    vein = _maprange(nt, _noise(nt, mp.outputs["Vector"], 3.0, 3.0, 0.5), 0.3, 0.7)
    blot = _maprange(nt, _noise(nt, co, 6.0, 4.0, 0.6), 0.4, 0.75)
    d = _math(nt, "ADD", _math(nt, "MULTIPLY", oi, 0.6), dry_amt * 0.6)
    c = _mix(nt, _maprange(nt, d, 0.2, 0.8), rgba(green), rgba(dry))
    c = _mix(nt, _math(nt, "MULTIPLY", blot, _maprange(nt, d, 0.4, 1.0)), c, rgba(dead))
    c = _mix(nt, _math(nt, "MULTIPLY", vein, 0.25), c, rgba("#2a2614"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Subsurface Weight"].default_value = 0.25
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    bsdf.inputs["Sheen Weight"].default_value = 0.3
    bsdf.inputs["Coat Weight"].default_value = 0.15
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.3
    b.inputs["Distance"].default_value = 0.002
    nt.links.new(vein, b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    kit.mats[key] = m
    return m


def _ribbon(bm, pts, widths, side_fn, fold=0.25, mi=0):
    """A leaf blade along pts with a raised midrib (V fold): 3 verts across."""
    prev = None
    for p, w in zip(pts, widths):
        s, up = side_fn(p)
        vs = (bm.verts.new(p - s * w), bm.verts.new(p + up * w * fold), bm.verts.new(p + s * w))
        if prev:
            for a, b in ((0, 1), (1, 2)):
                f = bm.faces.new((prev[a], prev[b], vs[b], vs[a]))
                f.material_index = mi
        prev = vs


def corn_plant(kit, name, rng, h=2.5, dry=0.5, leaf_mat=None, husk_mat=None, z=-3.0):
    """One late-season corn plant (stalk with nodes and brace roots, 9-12 arching, folding, twisting leaves,
    the lower ones dead and hanging, a branching tassel, one or two husked ears with silk). Built at the origin
    for instancing; the object is parked under the ground."""
    bm = K.new_bm()
    nn = 6
    for i in range(nn):                                               # stalk with node rings
        z0, z1 = h * 0.82 * i / nn, h * 0.82 * (i + 1) / nn
        r0, r1 = 0.016 * (1 - 0.5 * i / nn), 0.016 * (1 - 0.5 * (i + 1) / nn)
        lean0, lean1 = 0.02 * (z0 / h) ** 2, 0.02 * (z1 / h) ** 2
        K.bm_rod(bm, (lean0, 0, z0), (lean1, 0, z1), r0, 6, mi=1, r2=r1)
        K.bm_rod(bm, (lean1, 0, z1 - 0.01), (lean1, 0, z1 + 0.015), r1 * 1.25, 6, mi=1)
    for k in range(4):                                                # brace roots
        a = k * math.pi / 2 + rng.uniform(-0.3, 0.3)
        K.bm_rod(bm, (0, 0, 0.14), (0.07 * math.cos(a), 0.07 * math.sin(a), -0.02), 0.005, 4, mi=1)
    nl = rng.randint(9, 12)
    for k in range(nl):
        q0 = k / (nl - 1)
        zb = h * (0.12 + 0.62 * q0)
        az = (k % 2) * math.pi + rng.uniform(-0.5, 0.5) + 0.3 * k
        dead = q0 < 0.25 or rng.random() < dry * 0.25
        L = (0.95 - 0.35 * q0) * rng.uniform(0.85, 1.1) * (h / 2.5)
        up0 = math.radians(rng.uniform(25, 40))
        droop = math.radians(rng.uniform(95, 130) + (40 if dead else 0) + 20 * dry)
        n = 8
        pts, ws = [], []
        p = Vector((0.0, 0.0, zb))
        dirh = Vector((math.cos(az), math.sin(az), 0.0))
        for i in range(n + 1):
            q = i / n
            ang = up0 + (droop - up0) * q ** 1.6
            d = dirh * math.sin(ang) + Vector((0, 0, 1)) * math.cos(ang)
            pts.append(p.copy())
            ws.append((0.04 + 0.0 * q) * math.sin(math.pi * min(1.0, 0.12 + q * 0.95)) ** 0.6 * (0.6 if dead else 1.0) + 0.002)
            p = p + d * (L / n)
        tw = rng.uniform(-1.2, 1.2)

        def side_fn(pt, dirh=dirh, tw=tw, zb=zb, L=L):
            q = min(1.0, (pt - Vector((0, 0, zb))).length / max(1e-6, L))
            s = Vector((-dirh.y, dirh.x, 0.0))
            up = Vector((0, 0, 1)).cross(s) * -1.0
            a = tw * q
            return (s * math.cos(a) + Vector((0, 0, 1)) * math.sin(a)) * 1.0, Vector((0, 0, 1))
        _ribbon(bm, pts, ws, side_fn, 0.2, mi=2 if dead else 0)
    top = Vector((0.02, 0, h * 0.82))                                 # tassel
    K.bm_rod(bm, top, top + Vector((0.01, 0, h * 0.16)), 0.006, 4, mi=1, r2=0.002)
    for k in range(rng.randint(6, 9)):
        a = rng.uniform(0, 2 * math.pi)
        b0 = top + Vector((0, 0, h * rng.uniform(0.04, 0.1)))
        tip = b0 + Vector((math.cos(a) * 0.14, math.sin(a) * 0.14, -0.05 + rng.uniform(-0.04, 0.04)))
        mid = (b0 + tip) / 2 + Vector((0, 0, 0.04))
        K.bm_rod(bm, b0, mid, 0.003, 4, mi=1)
        K.bm_rod(bm, mid, tip, 0.003, 4, mi=1, r2=0.001)
    for e in range(rng.choice((1, 1, 2))):                            # husked ears with silk
        a = rng.uniform(0, 2 * math.pi)
        zb = h * (0.4 + 0.08 * e)
        d = Vector((math.cos(a) * 0.5, math.sin(a) * 0.5, 0.86)).normalized()
        b0 = Vector((math.cos(a) * 0.02, math.sin(a) * 0.02, zb))
        K.bm_rod(bm, b0, b0 + d * 0.06, 0.012, 6, mi=1)
        c = b0 + d * 0.17
        K.bm_ball(bm, tuple(c), 0.034, 8, 6, mi=1, scale=(1.0, 1.0, 3.4))
        tip = c + d * 0.13
        for s in range(5):
            K.bm_rod(bm, tuple(tip), tuple(tip + Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), 0.06))),
                     0.002, 3, mi=1)
    ob = kit.obj(name, bm, [leaf_mat, husk_mat, leaf_mat if dry < 0 else husk_mat], col="DRESSING")
    ob.location = (0.0, 0.0, z)
    return ob
