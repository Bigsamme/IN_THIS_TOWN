"""Builder C's kit: reusable pieces for my sets (snow, pines, log cabins, terrain, smoke, signage, props).

Every function takes (kit, K, ...) where K is tools/build_environment.py, so all the shared kit functions
(K.bm_box, K.window, K.railing, K.plight ...) stay the single source. Frames: K.LF(origin, yaw) builds a prop
with its front facing -y at the origin, then turns it. Nothing here is a single plane: walls, slabs, signs and
snow layers all have thickness.
"""
from __future__ import annotations

import math

import bmesh
from mathutils import Matrix, Vector

from scenekit import materials as MT
from scenekit.common import rgba

D2R = math.pi / 180.0

# a snow cover through materials.pbr's up-facing "moss" layer: white on every upward face, broken by noise
SNOWCAP = dict(moss=1.0, moss_top=1.25, moss_z=-99.0, moss_band=0.1, moss_color="#e6eef6")


def _nodes(m):
    nt = m.node_tree
    return nt, nt.nodes["Principled BSDF"]


# ============================================================================================ materials
def snow_mat(kit, name="c_snow", tint="#eef3f8", shadow="#b9c8da", sparkle=1.4, drift=0.35):
    """Fresh snow: wind-sculpted drifts (two noise octaves stretched along the wind) shading the white
    toward cold blue in the hollows, sastrugi ripples, a soft subsurface glow, and ice-crystal sparkle that
    winks under the moon (tiny voronoi specks, emissive)."""
    if name in kit.mats:
        return kit.mats[name]
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, bsdf = _nodes(m)
    pos = MT._world_pos(nt)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.35, 1.0, 1.0)
    nt.links.new(pos, mp.inputs["Vector"])
    big = MT._noise(nt, mp.outputs["Vector"], 0.18, 3.0, 0.5)
    mid = MT._noise(nt, pos, 1.3, 4.0, 0.55)
    w = nt.nodes.new("ShaderNodeTexWave")
    w.wave_type, w.bands_direction = "BANDS", "Y"
    w.inputs["Scale"].default_value = 1.6
    w.inputs["Distortion"].default_value = 6.0
    nt.links.new(pos, w.inputs["Vector"])
    rip = w.outputs["Fac"]
    hollow = MT._maprange(nt, MT._math(nt, "ADD", MT._math(nt, "MULTIPLY", big, 0.7), MT._math(nt, "MULTIPLY", mid, 0.3)),
                          0.35, 0.65)
    col = MT._mix(nt, MT._math(nt, "MULTIPLY", MT._math(nt, "SUBTRACT", 1.0, hollow), drift), rgba(tint), rgba(shadow))
    nt.links.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (0.55, 0.75, 1.0)
    bsdf.inputs["Subsurface Scale"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = 0.45
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 160.0
    nt.links.new(pos, vor.inputs["Vector"])
    spk = MT._math(nt, "MULTIPLY", MT._maprange(nt, vor.outputs["Distance"], 0.0, 0.045, 1.0, 0.0),
                   MT._maprange(nt, MT._noise(nt, pos, 3.0, 2.0), 0.55, 0.7))
    bsdf.inputs["Emission Color"].default_value = rgba("#f4fbff")
    nt.links.new(MT._math(nt, "MULTIPLY", spk, sparkle), bsdf.inputs["Emission Strength"])
    h = MT._math(nt, "ADD", MT._math(nt, "MULTIPLY", rip, 0.12), MT._math(nt, "MULTIPLY", mid, 0.5))
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.35
    bn.inputs["Distance"].default_value = 0.05
    nt.links.new(h, bn.inputs["Height"])
    nt.links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    kit.mats[name] = m
    return m


def ice_mat(kit, name="c_ice"):
    """Creek ice: glassy blue-black where it is clear, milky where it froze in layers, white crack lines,
    trapped bubbles, wind-blown snow dusting in patches."""
    if name in kit.mats:
        return kit.mats[name]
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, bsdf = _nodes(m)
    pos = MT._world_pos(nt)
    milk = MT._maprange(nt, MT._noise(nt, pos, 0.6, 4.0, 0.55), 0.4, 0.7)
    crack_n = MT._noise(nt, pos, 1.1, 8.0, 0.7)
    crack = MT._maprange(nt, MT._math(nt, "ABSOLUTE", MT._math(nt, "SUBTRACT", crack_n, 0.5)), 0.0, 0.012, 1.0, 0.0)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 22.0
    nt.links.new(pos, vor.inputs["Vector"])
    bub = MT._math(nt, "MULTIPLY", MT._maprange(nt, vor.outputs["Distance"], 0.0, 0.07, 1.0, 0.0),
                   MT._maprange(nt, MT._noise(nt, pos, 0.9, 2.0), 0.5, 0.65))
    dust = MT._maprange(nt, MT._noise(nt, pos, 0.45, 5.0, 0.6), 0.55, 0.68)
    c = MT._mix(nt, milk, rgba("#0c1a26"), rgba("#6f8ba3"))
    c = MT._mix(nt, MT._math(nt, "MAXIMUM", crack, MT._math(nt, "MULTIPLY", bub, 0.7)), c, rgba("#d6e6f2"))
    c = MT._mix(nt, dust, c, rgba("#e4edf5"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    r = MT._math(nt, "ADD", MT._math(nt, "MULTIPLY", dust, 0.6), MT._math(nt, "MULTIPLY", crack, 0.3))
    nt.links.new(MT._math(nt, "ADD", r, 0.04, clamp=True), bsdf.inputs["Roughness"])
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Subsurface Weight"].default_value = 0.2
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.25
    bn.inputs["Distance"].default_value = 0.01
    nt.links.new(MT._math(nt, "SUBTRACT", dust, MT._math(nt, "MULTIPLY", crack, 0.6)), bn.inputs["Height"])
    nt.links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    kit.mats[name] = m
    return m


def smoke_mat(kit, name="c_smoke", color="#8d96a6", alpha=0.42, height=7.0):
    """Chimney smoke: soft blended billows, thinning with height (object z) and at the silhouette."""
    if name in kit.mats:
        return kit.mats[name]
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    nt, bsdf = _nodes(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    z = MT._sep(nt, tc.outputs["Object"])["Z"]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    soft = MT._math(nt, "POWER", MT._math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"]), 1.4)
    n = MT._maprange(nt, MT._noise(nt, tc.outputs["Object"], 0.9, 5.0, 0.6), 0.3, 0.75, 0.2, 1.0)
    fade = MT._maprange(nt, z, 0.0, height, 1.0, 0.0)
    a = MT._math(nt, "MULTIPLY", MT._math(nt, "MULTIPLY", soft, n), MT._math(nt, "MULTIPLY", fade, alpha))
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = 1.0
    nt.links.new(a, bsdf.inputs["Alpha"])
    kit.mats[name] = m
    return m


def pine_mat(kit, snow=True):
    """Pine needles: dark blue-green clumps; snow lies on every up-facing tier (via the pbr top layer)."""
    kw = dict(kind="fabric", tile=3.0, bump=0.6, rand_tint=0.4, palette=["#1b2a22", "#20321f", "#172620", "#243326"])
    if snow:
        kw.update(SNOWCAP)
    return kit.mat("c_pine_snow" if snow else "c_pine", "#1d2b22", 0.85, **kw)


def bark_mat(kit):
    return kit.mat("c_bark", "#3b2e26", 0.9, kind="wood", tile=0.9, bump=0.8, rand_tint=0.35, grime=0.5)


# ============================================================================================ geometry
def grid(kit, K, name, xs, ys, zf, mats, col="DRESSING", smooth=True, mi_f=None):
    """A heightfield (terrain, ice, ponds). mi_f(x, y, z) -> material index per face."""
    bm = K.new_bm()
    vs = [[bm.verts.new((x, y, zf(x, y))) for x in xs] for y in ys]
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            f = bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
            if mi_f:
                c = f.calc_center_median()
                f.material_index = mi_f(c.x, c.y, c.z)
    return kit.obj(name, bm, mats, col=col, smooth=smooth)


def pine(K, bm, x, y, z, h, r, rng, tiers=None, mi_needle=0, mi_trunk=1, lean=0.0, sparse=0.0):
    """A spruce: a tapering trunk and drooping star-shaped branch tiers with real thickness (top skin +
    underside), each tier jittered in radius, droop and rotation, so no two trees and no two tiers match."""
    tiers = tiers or max(5, int(h / 1.15))
    tr = r * 0.11
    K.bm_cyl(bm, (x, y, z - 0.3), tr, h * 0.92, 8, mi=mi_trunk, r2=tr * 0.2, rand=rng.random())
    z0 = z + h * rng.uniform(0.14, 0.24)
    lx, ly = math.cos(lean) * 0.0, 0.0
    for k in range(tiers):
        u = k / (tiers - 1)
        zt = z0 + (z + h - z0) * u
        R = r * (1.0 - u) ** 0.95 * rng.uniform(0.85, 1.12) + 0.15
        if sparse and rng.random() < sparse and 0 < k < tiers - 1:
            continue
        n = 13 if R > 1.0 else 9
        rot = rng.uniform(0, 6.283)
        droop = R * rng.uniform(0.45, 0.7)
        top = bm.verts.new((x, y, zt + 0.25 * R * 0.3))
        bot = bm.verts.new((x, y, zt - droop * 0.55))
        rim, rim2 = [], []
        rr = rng.random()
        for i in range(n * 2):
            a = rot + math.pi * i / n
            rad = R * (1.0 if i % 2 == 0 else rng.uniform(0.55, 0.7)) * rng.uniform(0.86, 1.1)
            zz = zt - droop * (rad / max(R, 1e-3)) * rng.uniform(0.85, 1.15)
            rim.append(bm.verts.new((x + rad * math.cos(a), y + rad * math.sin(a), zz)))
            rim2.append(bm.verts.new((x + rad * 0.92 * math.cos(a), y + rad * 0.92 * math.sin(a), zz - 0.12 - 0.04 * R)))
        lay = bm.faces.layers.float.get("rand")
        for i in range(n * 2):
            j = (i + 1) % (n * 2)
            for f in (bm.faces.new((top, rim[i], rim[j])), bm.faces.new((bot, rim2[j], rim2[i])),
                      bm.faces.new((rim[i], rim2[i], rim2[j], rim[j]))):
                f.material_index = mi_needle
                if lay is not None:
                    f[lay] = rr
    tip = K.bm_cyl(bm, (x, y, z + h - 0.2), 0.12, 0.9, 6, mi=mi_needle, r2=0.0, rand=rng.random())
    return tip


def far_cone(K, bm, x, y, z, h, r, rng, mi=0):
    K.bm_cyl(bm, (x, y, z - 0.5), r, h, 7, mi=mi, r2=0.05, rand=rng.random())


def rock(K, bm, c, size, rng, mi=0, flat=0.55):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)["verts"]
    ph = [rng.uniform(0, 6.283) for _ in range(6)]
    for v in vs:
        p = v.co.copy()
        d = 1.0 + 0.18 * math.sin(3.1 * p.x + ph[0]) * math.sin(2.7 * p.y + ph[1]) + 0.1 * math.sin(5.3 * p.z + ph[2])
        v.co = Vector((c[0] + p.x * size[0] * d, c[1] + p.y * size[1] * d, c[2] + max(p.z, -0.4) * size[2] * d * flat * 2))
    lay = bm.faces.layers.float.get("rand")
    r = rng.random()
    for f in {f for v in vs for f in v.link_faces}:
        f.material_index = mi
        if lay is not None:
            f[lay] = r
        f.smooth = True


def icicles(K, bm, a, b, rng, mi=0, density=7.0, lmax=0.45, rmax=0.035):
    """Icicles hanging along an eave from a to b: clusters, lengths drawn from a skewed distribution."""
    A, Bv = Vector(a), Vector(b)
    n = int((Bv - A).length * density)
    for i in range(n):
        if rng.random() < 0.3:
            continue
        p = A.lerp(Bv, (i + rng.random()) / max(1, n))
        L = lmax * rng.random() ** 2.2 + 0.04
        K.bm_rod(bm, tuple(p), tuple(p + Vector((rng.gauss(0, 0.01), rng.gauss(0, 0.01), -L))), rmax * (0.4 + 0.6 * L / lmax),
                 6, mi=mi, r2=0.002, rand=rng.random())


def smoke_column(kit, K, name, base, height=7.0, r0=0.25, r1=1.6, spin=0.12, lean=(0.6, 0.25), strands=3):
    """Chimney smoke that RISES on the stock "spin" tag: billows laid on interleaved helices; spinning the
    column about its vertical axis screws the pattern upward (barber-pole), so the smoke climbs, widens,
    leans downwind and thins out with height. A slow "drift" makes it wander."""
    rng = kit.rng
    bm = K.new_bm()
    n = int(height / 0.2)
    for s in range(strands):
        for i in range(n):
            u = i / (n - 1)
            a = 0.55 * i + s * 2 * math.pi / strands + rng.uniform(-0.25, 0.25)
            z = height * u
            rr = (r0 + (r1 - r0) * u ** 1.2) * 0.55
            c = (rr * math.cos(a) + lean[0] * u ** 1.6, rr * math.sin(a) + lean[1] * u ** 1.6, z)
            sz = (r0 + (r1 - r0) * u) * rng.uniform(0.6, 0.95)
            K.bm_ball(bm, c, sz, 10, 7, rand=rng.random(), scale=(1.0, 1.0, 0.8))
    ob = kit.obj(name, bm, [smoke_mat(kit, height=height)], col="DRESSING", smooth=True)
    ob.location = base
    ob.visible_shadow = False
    ob["spin"] = spin
    ob["drift"] = 0.25
    return ob


# ============================================================================================ windows
def window_lf(kit, K, B, f, bm, x, z, w=0.9, h=1.2, yf=0.0, style="warm", shutters=None, mi_trim=1,
              mi_glass=2, tag="", light=None, glass_key="c_win_warm"):
    """A framed window on a wall at local y = yf facing -y in frame f: proud casing, mullion and transom,
    sill and head, curtains or blinds inside a lit room, optional louvred shutters. style: warm / dark /
    flicker / tv / cold. light=(energy, colour) puts a point light inside the room behind it."""
    rng = kit.rng
    g = (x, yf + 0.02, z)
    if style == "dark":
        f.box(bm, g, (w, 0.03, h), mi=mi_glass)
    elif style == "flicker":
        fb = K.new_bm()
        f.box(fb, g, (w, 0.03, h), rand=rng.random())
        ob = K.glow_obj(kit, "c_win_flicker_%s" % tag, fb, kit.mat("c_flk_win_" + tag, "#ffcf8a", 0.3, emit=6.0,
                                                                  emit_color="#ffa851"), smooth=False)
        ob["emit_flicker"] = 0.9
    else:
        key = {"tv": "c_win_tv", "cold": "c_win_cold"}.get(style, glass_key)
        spec = {"c_win_warm": ("#ffcf8a", 6.0, "#ffa851"), "c_win_tv": ("#9db7ff", 3.0, "#7f9fff"),
                "c_win_cold": ("#d8f0ff", 5.0, "#bfe6ff"), "c_win_amber": ("#ffb860", 7.0, "#ff8a3a")}[key]
        gm = kit.mat(key, spec[0], 0.3, emit=spec[1], emit_color=spec[2], emit_rand=0.45)
        f.box(B.bm(key, [gm], col="PRACTICAL", shadow=False), g, (w, 0.03, h), rand=rng.random())
    if style in ("warm", "flicker"):
        cm = B.bm("c_curtains", [K.fgm(kit, "curtain")])
        r = K.slot(rng.randrange(4), 4, rng)
        for s in (-1, 1):
            cw = w * rng.uniform(0.15, 0.38)
            f.box(cm, (x + s * (w / 2 - cw / 2), yf + 0.06, z), (cw, 0.03, h * 0.98), rand=r)
    for dx in (-w / 2 - 0.04, w / 2 + 0.04):
        f.box(bm, (x + dx, yf - 0.03, z), (0.08, 0.1, h + 0.16), mi=mi_trim)
    for dz in (-h / 2 - 0.04, h / 2 + 0.04):
        f.box(bm, (x, yf - 0.03, z + dz), (w + 0.16, 0.1, 0.08), mi=mi_trim)
    f.box(bm, (x, yf - 0.02, z), (0.05, 0.06, h), mi=mi_trim)
    f.box(bm, (x, yf - 0.02, z + h * 0.12), (w, 0.06, 0.05), mi=mi_trim)
    f.box(bm, (x, yf - 0.1, z - h / 2 - 0.1), (w + 0.32, 0.2, 0.07), mi=mi_trim)
    f.box(bm, (x, yf - 0.07, z + h / 2 + 0.13), (w + 0.26, 0.14, 0.12), mi=mi_trim)
    if shutters:
        sm = B.bm("c_shutters", [kit.mat("c_shutter", "#5b3a2a", 0.7, kind="painted_wood", tile=0.8, wear=0.6,
                                         rand_tint=0.3, palette=["#5b3a2a", "#2f4a3a", "#7a2f26"])], bevel=0.004)
        r = K.slot(rng.randrange(3), 3, rng)
        for s in (-1, 1):
            sw = w / 2 + 0.04
            c = (x + s * (w / 2 + 0.12 + sw / 2), yf - 0.07, z)
            f.box(sm, c, (sw, 0.04, h + 0.1), rand=r)
            zz = z - h / 2 + 0.08
            while zz < z + h / 2:
                f.box(sm, (c[0], c[1] - 0.03, zz), (sw - 0.08, 0.025, 0.035), rand=r)
                zz += 0.11
    if light:
        en, colr = light
        K.plight(kit, "c_winlight_%s" % tag, "POINT", f.p((x, yf + 0.9, z - 0.1)), colr, en, radius=0.3, volume=0.4,
                 shadow=False)


# ============================================================================================ log cabin
def log_cabin(kit, K, B, name, origin, yaw, W=8.0, D=6.5, H=3.0, r=0.16, front_open=(), side_open=(),
              back_open=(), roof_pitch=0.75, chimney=True):
    """A log cabin in local frame (front wall at y = 0 facing -y, x in -W/2..W/2, back at y = D): round logs
    alternating course by course between front/back and side walls, notched corners with the log ends
    sticking out, pale chinking between courses, log gables, a two-slab roof with real thickness under a thick
    snow blanket that overhangs and rounds over the eaves. openings: (x0, x1, z0, z1) per wall (side walls
    measured along y). -> dict of handy points (eave height, ridge, roof edges)."""
    rng = kit.rng
    f = K.LF(origin, yaw)
    log = kit.mat("c_log", "#6b4a32", 0.8, kind="wood", tile=0.8, bump=0.7, rand_tint=0.4, grime=0.5,
                  streaks=0.4, streak_period=1.5, **SNOWCAP)
    chink = kit.mat("c_chink", "#b9ae98", 0.9, kind="stone", tile=4.0, bump=0.3, grime=0.4)
    bm = K.new_bm()
    ov = 0.32
    zc = r

    def cut(L0, L1, z, ops):
        segs = [(L0, L1)]
        for (a, b, z0, z1) in ops:
            if z0 - r * 0.6 < z < z1 + r * 0.6:
                nxt = []
                for (p, q) in segs:
                    if b <= p or a >= q:
                        nxt.append((p, q))
                        continue
                    if a > p:
                        nxt.append((p, a))
                    if b < q:
                        nxt.append((b, q))
                segs = nxt
        return [(p, q) for p, q in segs if q - p > 0.12]
    k = 0
    while zc < H:
        if k % 2 == 0:
            for yy, ops in ((0.0, front_open), (D, back_open)):
                for p, q in cut(-W / 2 - ov, W / 2 + ov, zc, ops):
                    f.rod(bm, (p, yy, zc), (q, yy, zc), r * kit.rng.uniform(0.92, 1.05), 10, rand=rng.random())
        else:
            for xx, ops in ((-W / 2, ()), (W / 2, side_open)):
                for p, q in cut(-ov, D + ov, zc, ops):
                    f.rod(bm, (xx, p, zc), (xx, q, zc), r * kit.rng.uniform(0.92, 1.05), 10, rand=rng.random())
        for yy in (0.0, D):
            f.box(bm, (0, yy, zc + r * 0.95), (W, r * 0.9, r * 0.35), mi=1)
        for xx in (-W / 2, W / 2):
            f.box(bm, (xx, D / 2, zc + r * 0.95), (r * 0.9, D, r * 0.35), mi=1)
        zc += r * 1.0
        k += 1
    eave = zc
    rise = (D / 2 + 0.6) * roof_pitch
    ridge = eave + D / 2 * roof_pitch
    # gables: shortening logs on both side walls
    zz = eave
    while zz < ridge - 0.15:
        half = (ridge - zz) / roof_pitch
        for xx in (-W / 2, W / 2):
            f.rod(bm, (xx, D / 2 - half + 0.05, zz), (xx, D / 2 + half - 0.05, zz), r * 0.95, 10, rand=rng.random())
        zz += 2 * r * 0.95
    walls = kit.obj(name, bm, [log, chink], col="SOLID", bevel=0.0)
    # roof: purlin ends, two thick slabs, a snow blanket with a rounded overhanging lip
    rb = K.new_bm()
    ex, ey = 0.55, 0.65
    for s in (0, 1):
        y_e = -ey if s == 0 else D + ey
        q = ((-W / 2 - ex, y_e, eave - ey * roof_pitch + 0.15), (W / 2 + ex, y_e, eave - ey * roof_pitch + 0.15),
             (W / 2 + ex, D / 2, ridge + 0.15), (-W / 2 - ex, D / 2, ridge + 0.15))
        if s == 1:
            q = (q[1], q[0], q[3], q[2])
        f.slab(rb, q, 0.12, mi=0)
    f.beam(rb, (-W / 2 - ex, D / 2, ridge), (W / 2 + ex, D / 2, ridge), 0.24, 0.24, mi=1)        # ridge beam
    for xx in (-W / 2 - ex + 0.1, W / 2 + ex - 0.1):
        for s in (-1, 1):
            f.beam(rb, (xx, D / 2, ridge + 0.05), (xx, D / 2 + s * (D / 2 + ey), eave - ey * roof_pitch + 0.1), 0.08, 0.22, mi=1)
    roof_m = kit.mat("c_roof_tin", "#5a5f62", 0.5, kind="corrugated", tile=1.0, bump=0.5, metallic=0.5, wear=0.6,
                     streaks=0.5, streak_period=2.0)
    kit.obj(name + "_roof", rb, [roof_m, log], col="DRESSING", bevel=0.01)
    sb = K.new_bm()
    for s in (0, 1):
        n = 10
        for i in range(n):
            u0, u1 = i / n, (i + 1) / n
            yy0 = (-ey - 0.08) + (D / 2 + ey + 0.08) * u0 if s == 0 else D + ey + 0.08 - (D / 2 + ey + 0.08) * u0
            yy1 = (-ey - 0.08) + (D / 2 + ey + 0.08) * u1 if s == 0 else D + ey + 0.08 - (D / 2 + ey + 0.08) * u1
            z0 = eave - ey * roof_pitch + 0.17 + (ridge - eave + ey * roof_pitch) * u0
            z1 = eave - ey * roof_pitch + 0.17 + (ridge - eave + ey * roof_pitch) * u1
            th = 0.22 + 0.05 * math.sin(i * 1.7 + s)
            q = ((-W / 2 - ex - 0.05, yy0, z0 + th), (W / 2 + ex + 0.05, yy0, z0 + th), (W / 2 + ex + 0.05, yy1, z1 + th),
                 (-W / 2 - ex - 0.05, yy1, z1 + th))
            if s == 1:
                q = (q[1], q[0], q[3], q[2])
            f.slab(sb, q, th)
        y_e = -ey - 0.1 if s == 0 else D + ey + 0.1
        f.rod(sb, (-W / 2 - ex - 0.05, y_e, eave - ey * roof_pitch + 0.33), (W / 2 + ex + 0.05, y_e, eave - ey * roof_pitch + 0.33),
              0.15, 10)
    kit.obj(name + "_roof_snow", sb, [snow_mat(kit)], col="DRESSING", smooth=False, bevel=0.03)
    ib = B.bm("c_icicles", [kit.mat("c_icicle", "#d8eeff", 0.05, alpha=1.0)], shadow=False, smooth=True)
    for s in (0, 1):
        y_e = -ey - 0.1 if s == 0 else D + ey + 0.1
        a = f.p((-W / 2 - ex, y_e, eave - ey * roof_pitch + 0.2))
        b = f.p((W / 2 + ex, y_e, eave - ey * roof_pitch + 0.2))
        icicles(K, ib, a, b, rng, density=6.0, lmax=0.6)
    out = {"f": f, "eave": eave, "ridge": ridge, "eave_front": eave - ey * roof_pitch + 0.15, "ey": ey, "ex": ex}
    if chimney:
        st = kit.mat("c_chimney_stone", "#6f6a64", 0.85, kind="stone", tile=1.6, bump=0.7, rand_tint=0.4, grime=0.6,
                     streaks=0.6, streak_period=2.5, **SNOWCAP)
        cb = K.new_bm()
        cx = W / 2 + 0.55
        f.box(cb, (cx, D * 0.5, 0.9), (1.1, 1.6, 1.8))
        f.box(cb, (cx - 0.1, D * 0.5, (ridge + 1.3) / 2 + 0.6), (0.85, 1.05, ridge + 0.1))
        f.box(cb, (cx - 0.1, D * 0.5, ridge + 1.35), (1.0, 1.2, 0.15))
        for k2 in range(int((ridge + 1.2) / 0.32)):                        # stone courses, stepping in and out
            zz = 0.2 + k2 * 0.32
            jx = kit.rng.uniform(-0.03, 0.03)
            f.box(cb, (cx - 0.1 + jx, D * 0.5, zz), (0.9 if zz > 1.8 else 1.15, 1.1 if zz > 1.8 else 1.65, 0.05), rand=kit.rng.random())
        kit.obj(name + "_chimney", cb, [st], col="SOLID", bevel=0.03)
        out["chimney_top"] = f.p((cx - 0.1, D * 0.5, ridge + 1.45))
    return out


def firewood(K, bm, f, x0, x1, y, z0, rows, depth=0.45, rng=None, mi=0, end_mi=None):
    """A stack of split logs (hexagonal billets, each its own tint, bark and end grain) along x."""
    zz = z0
    for k in range(rows):
        x = x0
        while x < x1 - 0.1:
            r = rng.uniform(0.07, 0.11)
            f.rod(bm, (x + r, y - depth / 2, zz + r), (x + r + rng.uniform(-0.03, 0.03), y + depth / 2, zz + r + rng.uniform(-0.02, 0.02)),
                  r, 5 + rng.randrange(3), mi=mi, rand=rng.random())
            x += 2 * r + rng.uniform(0.0, 0.02)
        zz += 0.19


def split_rail(kit, K, name, pts, h=1.1, col="SOLID"):
    """A zig-zag split-rail fence along a polyline: posts and three rough rails per bay, snow on top."""
    rng = kit.rng
    bm = K.new_bm()
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        K.bm_beam(bm, (ax, ay, -0.1), (ax, ay, h + 0.1), 0.14, 0.14, rand=rng.random())
        for zz in (0.35, 0.7, h - 0.05):
            K.bm_beam(bm, (ax, ay, zz + rng.uniform(-0.04, 0.04)), (bx, by, zz + rng.uniform(-0.04, 0.04)), 0.09, 0.13,
                      rand=rng.random())
    bx, by = pts[-1]
    K.bm_beam(bm, (bx, by, -0.1), (bx, by, h + 0.1), 0.14, 0.14, rand=rng.random())
    m = kit.mat("c_rail_wood", "#7b6a58", 0.85, kind="wood", tile=0.8, bump=0.7, rand_tint=0.45, grime=0.5, **SNOWCAP)
    return kit.obj(name, bm, [m], col=col, bevel=0.01)


def sled(kit, K, name, origin, yaw, col="DRESSING"):
    """A wooden toboggan sled: slatted deck on two steel runners that curl up at the front, a pull rope."""
    rng = kit.rng
    f = K.LF(origin, yaw)
    bm = K.new_bm()
    for s in (-1, 1):
        pts = [(s * 0.22, 0.55, 0.04), (s * 0.22, -0.4, 0.04), (s * 0.22, -0.55, 0.1), (s * 0.22, -0.62, 0.22), (s * 0.22, -0.55, 0.32)]
        for a, b in zip(pts[:-1], pts[1:]):
            f.rod(bm, a, b, 0.014, 6, mi=1)
        for yy in (-0.3, 0.0, 0.35):
            f.beam(bm, (s * 0.22, yy, 0.04), (s * 0.22, yy, 0.17), 0.03, 0.03, mi=1)
    for k in range(5):
        f.box(bm, (-0.22 + k * 0.11, 0.0, 0.2), (0.085, 1.1, 0.025), rand=rng.random())
    for yy in (-0.35, 0.3):
        f.box(bm, (0, yy, 0.175), (0.56, 0.06, 0.03), rand=rng.random())
    m = [kit.mat("c_sled_wood", "#a8743e", 0.55, kind="wood", tile=0.6, bump=0.3, rand_tint=0.35, palette=["#a8743e", "#b7472f"]),
         kit.mat("c_runner", "#3a3d42", 0.35, kind="rust", tile=0.6, metallic=0.7, wear=0.3)]
    ob = kit.obj(name, bm, m, col=col, bevel=0.004)
    kit.rope(name + "_rope", [f.p(p) for p in ((-0.2, -0.55, 0.3), (0.0, -0.9, 0.05), (0.3, -1.2, 0.02), (0.55, -1.0, 0.02))],
             0.012, kit.mat("c_rope", "#9a7a54", 0.9, kind="fabric", bump=0.5))
    return ob


def boot_prints(kit, K, B, pts, z=0.0, step=0.38, rng=None):
    """A trail of boot prints along a polyline: alternating left / right pressed ovals with a heel."""
    rng = rng or kit.rng
    bm = B.bm("c_bootprints", [kit.mat("c_print_snow", "#a9bad0", 0.75)], shadow=False)
    k = 0
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        L = math.hypot(bx - ax, by - ay)
        ang = math.atan2(by - ay, bx - ax)
        n = int(L / step)
        sx, sy = -math.sin(ang), math.cos(ang)
        for i in range(n):
            u = (i + 0.5) / n
            s = 1 if k % 2 else -1
            x, y = ax + (bx - ax) * u + sx * 0.12 * s, ay + (by - ay) * u + sy * 0.12 * s
            K.bm_ball(bm, (x, y, z + 0.004), 0.06, 8, 4, scale=(2.3, 1.0, 0.12), yaw=ang + rng.gauss(0, 0.08), rand=rng.random())
            hx, hy = x - math.cos(ang) * 0.17, y - math.sin(ang) * 0.17
            K.bm_ball(bm, (hx, hy, z + 0.004), 0.05, 8, 4, scale=(1.0, 1.0, 0.12), yaw=ang, rand=rng.random())
            k += 1


def ridge_line(kit, K, name, x0, x1, y, base, peaks, rng, mat, depth=40.0, step=6.0):
    """A far mountain ridge: a jagged profile extruded back into a solid band (silhouette layer)."""
    bm = K.new_bm()
    xs = []
    x = x0
    while x <= x1:
        xs.append(x)
        x += step
    def hz(x):
        h = 0.0
        for (px, ph, pw) in peaks:
            h = max(h, ph * max(0.0, 1.0 - abs(x - px) / pw) ** 1.3)
        return base + h + rng.uniform(-1.5, 1.5)
    top_f = [bm.verts.new((x, y, hz(x))) for x in xs]
    bot_f = [bm.verts.new((x, y, base - 30.0)) for x in xs]
    top_b = [bm.verts.new((v.co.x, y + depth, v.co.z * 0.92)) for v in top_f]
    for i in range(len(xs) - 1):
        bm.faces.new((bot_f[i], bot_f[i + 1], top_f[i + 1], top_f[i]))
        bm.faces.new((top_f[i], top_f[i + 1], top_b[i + 1], top_b[i]))
    return kit.obj(name, bm, [mat], col="DRESSING", smooth=True)


def rustic_rail(kit, K, name, pts, z=0.0, h=0.95, spacing=0.16, col="SOLID", snow=True):
    """A cabin porch railing per straight run: square posts, a chunky hand rail and bottom rail, INDIVIDUAL
    square wooden balusters (each its own tint, a few missing or knocked askew), snow along the top rail."""
    rng = kit.rng
    m = kit.mat("c_rail_wood", "#7b6a58", 0.85, kind="wood", tile=0.8, bump=0.7, rand_tint=0.45, grime=0.5, **SNOWCAP)
    obs = []
    for k, ((ax, ay), (bx, by)) in enumerate(zip(pts[:-1], pts[1:])):
        bm = K.new_bm()
        a, b = Vector((ax, ay, z)), Vector((bx, by, z))
        d = b - a
        L = d.length
        up = Vector((0.0, 0.0, 1.0))
        yaw = math.atan2(d.y, d.x)
        K.bm_beam(bm, a + up * (h - 0.05), b + up * (h - 0.05), 0.13, 0.09, rand=rng.random())
        K.bm_beam(bm, a + up * 0.12, b + up * 0.12, 0.09, 0.07, rand=rng.random())
        n = max(1, int(L / spacing))
        for i in range(1, n):
            if rng.random() < 0.04:
                continue
            p = a + d * (i / n)
            tilt = Vector((rng.gauss(0, 0.03), rng.gauss(0, 0.03), 0.0)) if rng.random() < 0.08 else Vector()
            K.bm_beam(bm, p + up * 0.15, p + tilt + up * (h - 0.09), 0.045, 0.045, rand=rng.random())
        for p in (a, b):
            K.bm_box(bm, p + up * (h + 0.06) / 2, (0.14, 0.14, h + 0.06), rot_z=yaw, rand=rng.random())
        obs.append(kit.obj("%s_%d" % (name, k), bm, [m], col=col, bevel=0.008))
    return obs


def night_sky(kit, K, E, az=20.0, el=18.0, dist=90.0, stars=1600, clouds=14, moon_r=3.2, moon_light=0.2,
              cloud_col="#121a29", rim="#9fb6e6"):
    """The motivated cool source and the sky behind everything: a moon sphere at azimuth az (0 = looking -y
    from E, + toward +x) and elevation el, a cool keep-colour sun lamp from it, a dome of stars (a few
    hundred bright, most faint, thinning toward the horizon) and long thin cloud streaks with silver edges
    that leave a break around the moon. -> moon position."""
    import bpy
    rng = kit.rng

    def at(a, e, d):
        a, e = a * D2R, e * D2R
        return Vector(E) + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * d
    mp = at(az, el, dist)
    if "c_moon" not in kit.mats:
        kit.mats["c_moon"] = MT.moon_material("c_moon", "#e9efff", 26.0)
        kit.emissive.append("c_moon")
        kit.mats["c_cloud"] = MT.cloud_material("c_cloud", cloud_col, rim, 1.0)
        kit.emissive.append("c_cloud")
        kit.mat("c_star", "#ffffff", 0.5, emit=45.0, emit_color="#eaf2ff", emit_rand=0.85,
                emit_palette=["#eaf2ff", "#fff4e0", "#dfe8ff", "#ffffff"])
    mb = K.new_bm()
    K.bm_ball(mb, tuple(mp), moon_r, 32, 18)
    K.glow_obj(kit, "sky_moon", mb, kit.mats["c_moon"], col="DRESSING")
    sb = K.new_bm()
    for k in range(stars):
        a = rng.uniform(0, 360)
        e = math.degrees(math.asin(rng.uniform(math.sin(6 * D2R), 1.0)))
        if abs(a - az) < 6 and abs(e - el) < 6:
            continue
        p = at(a, e, 260.0)
        K.bm_ball(sb, tuple(p), rng.uniform(0.25, 0.5) if rng.random() < 0.15 else rng.uniform(0.12, 0.25), 4, 3,
                  rand=rng.random() ** 2)
    so = K.glow_obj(kit, "sky_stars", sb, kit.mats["c_star"], col="DRESSING")
    so.visible_shadow = False
    cb = K.new_bm()
    for k in range(clouds):
        a = az + rng.uniform(-70, 70)
        e = rng.uniform(6.0, 30.0)
        if abs(a - az) < 9 and abs(e - el) < 7:
            e = el + rng.choice((-1, 1)) * rng.uniform(8, 12)
        d = dist * rng.uniform(1.3, 2.2)
        c = at(a, e, d)
        L = rng.uniform(25.0, 60.0)
        tang = Vector((math.cos(a * D2R), math.sin(a * D2R), 0.0))
        for j in range(rng.randint(4, 8)):
            vs = bmesh.ops.create_icosphere(cb, subdivisions=2, radius=1.0)["verts"]
            ph = rng.uniform(0, 6.0)
            for v in vs:
                q = v.co.copy()
                wob = 1.0 + 0.25 * math.sin(4 * q.x + ph) * math.sin(3 * q.z + ph)
                v.co = Vector((q.x * L * rng.uniform(0.25, 0.4) * wob, q.y * 2.0, q.z * rng.uniform(1.0, 2.2) * wob))
            M = Matrix.Translation(c + tang * rng.uniform(-0.45, 0.45) * L + Vector((0, 0, rng.uniform(-1.5, 1.5)))) \
                @ Matrix.Rotation(-a * D2R, 4, "Z")
            for v in vs:
                v.co = M @ v.co
    co = kit.obj("sky_clouds", cb, [kit.mats["c_cloud"]], col="DRESSING", smooth=True)
    co.visible_shadow = False
    d = (Vector(E) - mp).normalized()
    moon = K.plight(kit, "moonlight", "SUN", tuple(mp), "#b8ccff", moon_light, keep=True, volume=1.0,
                    rot=tuple(d.to_track_quat("-Z", "Y").to_euler()))
    moon.data.angle = 0.02
    return mp


# ============================================================================================ fire, lamps
def flame_mat(kit, name="c_flame", core="#fff1c2", outer="#ff6a1a", strength=14.0):
    """Flame tongues: emissive, white-yellow at the root fading to orange-red and thin at the tip (object z),
    flickering noise bands rising through them; blended so the tips are soft."""
    if name in kit.mats:
        return kit.mats[name]
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    nt, bsdf = _nodes(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    g = MT._sep(nt, tc.outputs["Generated"])
    z = g["Z"]
    n = MT._noise(nt, tc.outputs["Object"], 3.0, 4.0, 0.6)
    col = MT._mix(nt, MT._maprange(nt, MT._math(nt, "ADD", z, MT._math(nt, "MULTIPLY", n, 0.3)), 0.1, 0.85),
                  rgba(core), rgba(outer))
    bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(col, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.4
    a = MT._math(nt, "MULTIPLY", MT._maprange(nt, z, 0.55, 1.0, 1.0, 0.0),
                 MT._math(nt, "POWER", MT._math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"]), 0.8))
    nt.links.new(MT._math(nt, "MULTIPLY", a, MT._maprange(nt, n, 0.25, 0.6, 0.4, 1.0)), bsdf.inputs["Alpha"])
    kit.mats[name] = m
    kit.emissive.append(name)
    return m


def flames(kit, K, name, c, size=0.6, n=7, light=None):
    """A fire: n flame tongues (twisted teardrops), each its own object so "sway" and "emit_flicker" make
    them lick and stutter out of step; light=(energy, colour) adds a flickering point light above."""
    rng = kit.rng
    obs = []
    for k in range(n):
        bm = K.new_bm()
        h = size * rng.uniform(0.6, 1.25) * (1.25 if k == 0 else 1.0)
        r = size * rng.uniform(0.1, 0.17)
        vs = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=1.0)["verts"]
        tw = rng.uniform(-1.2, 1.2)
        for v in vs:
            zz = (v.co.z + 1.0) / 2.0
            rr = r * (1.0 - zz) ** 0.8 * (0.6 + 1.6 * min(zz, 0.25) / 0.25 * 0.4)
            a = math.atan2(v.co.y, v.co.x) + tw * zz
            rad = math.hypot(v.co.x, v.co.y)
            v.co = Vector((rad * rr * math.cos(a), rad * rr * math.sin(a), zz * h))
        ob = kit.obj("%s_%d" % (name, k), bm, [flame_mat(kit)], col="PRACTICAL", smooth=True)
        a = 2 * math.pi * k / n + rng.uniform(-0.3, 0.3)
        d = 0.0 if k == 0 else size * rng.uniform(0.12, 0.32)
        ob.location = (c[0] + d * math.cos(a), c[1] + d * math.sin(a), c[2])
        ob.rotation_euler = (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), rng.uniform(0, 6.28))
        ob.visible_shadow = False
        ob["sway"] = rng.uniform(6.0, 12.0)
        ob["emit_flicker"], ob["phase"] = 0.45, rng.uniform(0, 6)
        obs.append(ob)
    if light:
        lt = K.plight(kit, name + "_light", "POINT", (c[0], c[1], c[2] + size * 0.7), light[1], light[0],
                      radius=size * 0.4, volume=0.5, keep=True)
        lt["flicker"] = 0.35
        obs.append(lt)
    return obs


def pole_light(kit, K, B, name, x, y, z, h=4.0, energy=0.0, color="#ffd2a0", yaw=0.0, glow_key="c_pole_glow"):
    """A slope / trail light: a dark steel pole on a footing, an arm and a lamp head with a lit lens. Every
    one glows (shared emissive batch); energy > 0 adds a real downward spot under it."""
    rng = kit.rng
    pb = B.bm("c_poles", [kit.mat("c_pole_steel", "#2a2e33", 0.45, kind="rust", tile=0.8, metallic=0.6, wear=0.35,
                                  rand_tint=0.3, **SNOWCAP)], bevel=0.004)
    fx, fy = -math.sin(yaw * D2R), math.cos(yaw * D2R)
    K.bm_cyl(pb, (x, y, z - 0.3), 0.18, 0.4, 8, rand=rng.random())
    K.bm_cyl(pb, (x, y, z), 0.06, h, 8, r2=0.045, rand=rng.random())
    hx, hy = x + fx * 0.6, y + fy * 0.6
    K.bm_beam(pb, (x, y, z + h - 0.1), (hx, hy, z + h - 0.1), 0.05, 0.05, rand=rng.random())
    K.bm_box(pb, (hx, hy, z + h - 0.18), (0.36, 0.22, 0.12), rot_z=yaw * D2R, rand=rng.random())
    gm = kit.mat(glow_key, "#fff0d8", 0.3, emit=10.0, emit_color=color)
    K.bm_box(B.bm(glow_key, [gm], col="PRACTICAL", shadow=False), (hx, hy, z + h - 0.25), (0.3, 0.17, 0.03),
             rot_z=yaw * D2R)
    if energy:
        K.plight(kit, name + "_light", "SPOT", (hx, hy, z + h - 0.3), color, energy, radius=0.1, volume=0.6,
                 rot=(0.0, 0.0, 0.0), spot=(100.0, 0.6))
    return (hx, hy, z + h - 0.25)


def adirondack(kit, K, B, f, x, y, z, yaw_local=0.0, rng=None):
    """An Adirondack chair: slatted fan back, sloped seat slats, wide flat arms, painted (rand palette)."""
    rng = rng or kit.rng
    bm = B.bm("c_adirondack", [kit.mat("c_adk_paint", "#2f5d4a", 0.6, kind="painted_wood", tile=1.0, wear=0.5,
                                       palette=["#2f5d4a", "#b8402e", "#2f4f7a", "#d9c9a0"], **SNOWCAP)], bevel=0.005)
    g = K.LF(f.p((x, y, z)), f.yaw + yaw_local)
    r = rng.random()
    for k in range(6):
        g.box(bm, (-0.25 + k * 0.1, -0.1 - 0.02 * k * 0, 0.36 - 0.0), (0.08, 0.5, 0.025), rand=r)
    for k in range(5):
        a = (k - 2) * 0.09
        g.beam(bm, (a * 0.8, 0.18, 0.36), (a * 2.2, 0.55, 1.0 - abs(k - 2) * 0.04), 0.085, 0.025, rand=r)
    for s in (-1, 1):
        g.box(bm, (s * 0.36, -0.05, 0.62), (0.14, 0.75, 0.025), rand=r)
        g.beam(bm, (s * 0.33, -0.3, 0.0), (s * 0.33, -0.3, 0.62), 0.05, 0.05, rand=r)
        g.beam(bm, (s * 0.3, 0.3, 0.0), (s * 0.3, 0.1, 0.4), 0.05, 0.05, rand=r)


def ski_rack(kit, K, B, name, origin, yaw, n=8):
    """A ski rack: two steel rails on legs with slotted dividers, skis leaning in pairs (bright topsheets,
    bindings), poles hung on the end, snow on the rails. SOLID frame, skis as dressing."""
    rng = kit.rng
    f = K.LF(origin, yaw)
    W = n * 0.32 + 0.4
    bm = K.new_bm()
    for s in (-1, 1):
        f.beam(bm, (s * W / 2, 0.0, 0.0), (s * W / 2, 0.0, 1.25), 0.06, 0.06)
        f.beam(bm, (s * W / 2, -0.25, 0.0), (s * W / 2, 0.0, 0.6), 0.05, 0.05)
    for zz in (0.55, 1.2):
        f.beam(bm, (-W / 2, 0.0, zz), (W / 2, 0.0, zz), 0.05, 0.05)
    for k in range(n + 1):
        xx = -W / 2 + 0.2 + k * 0.32
        f.box(bm, (xx, 0.0, 1.23), (0.02, 0.1, 0.08))
    kit.obj(name, bm, [kit.mat("c_rack_steel", "#3d4248", 0.4, kind="rust", tile=0.8, metallic=0.6, wear=0.4,
                                **SNOWCAP)], col="SOLID", bevel=0.005)
    sk = B.bm("c_skis", [kit.mat("c_ski_top", "#c8342a", 0.35, palette=["#c8342a", "#1f6fb8", "#f2c230", "#2a2a2e",
                                                                        "#e8e4da", "#3f9a5a"]),
                         kit.mat("c_binding", "#1c1e22", 0.4, metallic=0.4)], bevel=0.003)
    for k in range(n):
        if rng.random() < 0.25:
            continue
        xx = -W / 2 + 0.36 + k * 0.32
        r = K.slot(rng.randrange(6), 6, rng)
        lean = rng.uniform(0.25, 0.4)
        for d in (-0.05, 0.05):
            a = (xx + d, -0.55 - lean * 0.2, 0.02)
            b = (xx + d + rng.uniform(-0.03, 0.03), 0.05, 1.75 + rng.uniform(-0.1, 0.1))
            f.beam(sk, a, b, 0.075, 0.018, rand=r)
            m = tuple(a[i] + (b[i] - a[i]) * 0.45 for i in range(3))
            f.box(sk, (m[0], m[1] - 0.03, m[2]), (0.08, 0.06, 0.12), mi=1)
    for k in range(3):
        xx = W / 2 + 0.06
        f.rod(sk, (xx, -0.1 + k * 0.05, 0.05), (xx + 0.02, 0.0 + k * 0.05, 1.3), 0.009, 5, mi=1)


def chairlift(kit, K, B, name, B0, T, R=1500.0, gap=1.7, spacing=12.0, speed=2.4, duration=13.0, towers=(),
              terrain=None):
    """A double chairlift whose chairs really travel, on the stock "wheel" + "hang" tags: both lines lie on
    one huge vertical circle (radius R, centre high above the chord B0 -> T, so the cable sags naturally).
    Each line is an empty at that centre turning about its local X (up-hill on one side, down-hill on the
    other); the chairs are its children hung level by "hang". The cable is drawn on the same circle, so
    chairs ride exactly on it. Towers (lattice-free tube pylons with crossarms and sheave trains) carry the
    cable at the given chord fractions. -> function s -> point on the up-line (for placing stations)."""
    import bpy
    rng = kit.rng
    B0, T = Vector(B0), Vector(T)
    ch = T - B0
    L = ch.length
    yaw = math.atan2(-ch.x, ch.y)                                          # lift runs along local +y
    Mz = Matrix.Rotation(yaw, 3, "Z")
    up_ = Vector((0.0, 0.0, 1.0))
    t_dir = ch.normalized()
    nrm = (up_ - t_dir * t_dir.dot(up_)).normalized()
    C = (B0 + T) / 2 + nrm * math.sqrt(R * R - (L / 2) ** 2)
    side = Mz @ Vector((1.0, 0.0, 0.0))
    phiB = math.atan2((Mz.transposed() @ (B0 - C)).y, -(Mz.transposed() @ (B0 - C)).z)
    phiT = math.atan2((Mz.transposed() @ (T - C)).y, -(Mz.transposed() @ (T - C)).z)

    def pt(phi, off=0.0):
        loc = Vector((0.0, R * math.sin(phi), -R * math.cos(phi)))
        return C + Mz @ loc + side * off
    steel = kit.mat("c_lift_steel", "#5d646b", 0.45, kind="rust", tile=0.8, metallic=0.65, wear=0.4, rand_tint=0.2)
    chair_m = [kit.mat("c_chair_seat", "#1f3f6a", 0.5, palette=["#1f3f6a", "#1f3f6a", "#b8302a"], **SNOWCAP),
               kit.mat("c_chair_frame", "#3a3f45", 0.4, metallic=0.6)]
    cable = kit.mat("c_cable", "#1a1c1f", 0.35, metallic=0.7)
    for off in (-gap / 2, gap / 2):
        kit.rope("%s_cable_%s" % (name, "up" if off < 0 else "dn"),
                 [tuple(pt(phiB + (phiT - phiB) * u, off)) for u in [k / 40 for k in range(41)]], 0.025, cable)
    dphi = spacing / R
    dirn = 1.0 if phiT > phiB else -1.0                                    # phi grows up-hill when +1
    om = speed / (2 * math.pi * R)
    travel = speed * duration / R
    lo_, hi_ = min(phiB, phiT), max(phiB, phiT)
    for off, up, lbl in ((-gap / 2, True, "up"), (gap / 2, False, "dn")):
        wh = bpy.data.objects.new("%s_line_%s" % (name, lbl), None)
        wh.location = C + side * off
        wh.rotation_euler = (0.0, 0.0, yaw)
        kit.cols["DRESSING"].objects.link(wh)
        sg = dirn if up else -dirn                                         # sign of phi motion
        wh["wheel"] = om * sg
        # chairs that will ride into view during the shot start just outside the terminal they enter from
        # a line heading for the base terminal keeps `travel` clear there, so no chair rides out past it
        lo, hi = lo_ + 0.0005, hi_ - 0.0005
        if not up:
            if phiB < phiT:
                lo += travel
            else:
                hi -= travel
        fy = 1.0 if up else -1.0                                           # passengers face up-hill (+y local)
        sx = 1.0 if off > 0 else -1.0                                      # seat hangs to the outside
        phi = lo
        k = 0
        while phi < hi:
            bm = K.new_bm()
            r = rng.random()
            g = K.LF((0, 0, 0), 0.0)

            def P(x, y, z):
                return (x * sx, y * fy, z)
            g.box(bm, (0, 0, 0.05), (0.18, 0.4, 0.22), mi=1)                         # grip
            g.rod(bm, P(0, 0, 0.0), P(0, 0.0, -1.85), 0.035, 6, mi=1)              # hanger
            g.rod(bm, P(0, 0, -1.85), P(0.5, 0.0, -1.85), 0.03, 6, mi=1)
            g.rod(bm, P(0.5, 0.0, -1.85), P(0.5, -0.05, -2.3), 0.03, 6, mi=1)
            g.box(bm, P(0.5, 0.2, -2.35), (1.3, 0.5, 0.07), rand=r)                   # seat
            g.box(bm, P(0.5, -0.06, -1.98), (1.3, 0.06, 0.6), rand=r)                 # back
            g.rod(bm, P(-0.15, 0.5, -1.75), P(1.15, 0.5, -1.75), 0.022, 6, mi=1)    # safety bar
            for xx in (-0.15, 1.15):
                g.rod(bm, P(xx, 0.5, -1.75), P(xx, 0.0, -1.75), 0.02, 6, mi=1)
            g.rod(bm, P(0.5, 0.5, -1.75), P(0.5, 0.65, -2.7), 0.02, 6, mi=1)
            g.rod(bm, P(0.1, 0.65, -2.7), P(0.9, 0.65, -2.7), 0.02, 6, mi=1)         # foot rest
            ob = kit.obj("%s_chair_%s%d" % (name, lbl, k), bm, chair_m, col="DRESSING", bevel=0.004)
            ob.parent = wh
            ob.location = (0.0, R * math.sin(phi), -R * math.cos(phi) - 0.05)
            ob["hang"] = rng.uniform(1.5, 3.0)
            phi += dphi * rng.uniform(0.97, 1.03)
            k += 1
    for u in towers:
        phi = phiB + (phiT - phiB) * u
        top = pt(phi)
        gz = terrain(top.x, top.y) if terrain else 0.0
        bm = K.new_bm()
        K.bm_cyl(bm, (top.x, top.y, gz - 0.5), 0.36, 0.9, 12, rand=rng.random())
        K.bm_cyl(bm, (top.x, top.y, gz), 0.26, top.z - gz + 1.2, 12, r2=0.2, rand=rng.random())
        a, b = top + side * (-gap / 2 - 0.7) + up_ * 1.0, top + side * (gap / 2 + 0.7) + up_ * 1.0
        K.bm_beam(bm, tuple(a), tuple(b), 0.22, 0.3, rand=rng.random())
        for off in (-gap / 2, gap / 2):
            p = top + side * off
            K.bm_beam(bm, tuple(p + up_ * 1.0), tuple(p + up_ * 0.25), 0.1, 0.1, rand=rng.random())
            for j in (-1.5, -0.5, 0.5, 1.5):                                    # sheave train
                q = p + (Mz @ Vector((0.0, j * 0.45, 0.0))) + up_ * 0.12
                K.bm_rod(bm, tuple(q - side * 0.06), tuple(q + side * 0.06), 0.16, 12, rand=rng.random())
            K.bm_beam(bm, tuple(p + (Mz @ Vector((0, -1.0, 0.25)))), tuple(p + (Mz @ Vector((0, 1.0, 0.25)))), 0.08, 0.12)
        K.bm_beam(bm, (top.x, top.y, top.z + 1.2), (top.x, top.y, top.z + 2.4), 0.06, 0.06)
        kit.obj("%s_tower_%d" % (name, int(u * 100)), bm, [steel], col="DRESSING", bevel=0.01)
    return lambda u, off=-gap / 2: pt(phiB + (phiT - phiB) * u, off)


# ============================================================================================ camp
def canoe(kit, K, name, pos, yaw, color="#b8402e", flip=False, bob=None, length=4.8, col="DRESSING"):
    """A canvas-and-cedar canoe: a double-ended hull (pointed, upswept ends), solidified, with gunwales,
    three thwarts and two seats; flip=True lays it upside down on the shore. bob tags it to ride the swell."""
    import bpy
    rng = kit.rng
    bm = K.new_bm()
    nu, nv = 28, 9
    rows = []
    for i in range(nu + 1):
        u = i / nu * 2.0 - 1.0                                   # -1 stern .. +1 bow
        w = 0.44 * (1.0 - abs(u) ** 2.2)
        sheer = 0.36 + 0.2 * abs(u) ** 3
        row = []
        for j in range(nv + 1):
            a = math.pi * j / nv
            x = -math.cos(a) * w
            z = sheer - math.sin(a) * (0.34 * (1.0 - abs(u) ** 3) + 0.02)
            row.append(bm.verts.new((x, u * length / 2, z)))
        rows.append(row)
    for i in range(nu):
        for j in range(nv):
            bm.faces.new((rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]))
    paint = kit.mat("c_canoe_" + color, color, 0.35, kind="painted_wood", tile=0.6, wear=0.35, rand_tint=0.2)
    wood = kit.mat("c_canoe_wood", "#9a6a3a", 0.5, kind="wood", tile=1.5, bump=0.3)
    ob = kit.obj(name, bm, [paint, wood], col=col, smooth=True)
    ob.modifiers.new("shell", "SOLIDIFY").thickness = 0.03
    tb = K.new_bm()
    for s in (-1, 1):
        pts = []
        for i in range(nu + 1):
            u = i / nu * 2.0 - 1.0
            pts.append((s * 0.44 * (1.0 - abs(u) ** 2.2), u * length / 2, 0.37 + 0.2 * abs(u) ** 3))
        for a, b in zip(pts[:-1], pts[1:]):
            K.bm_beam(tb, a, b, 0.04, 0.035, mi=1)
    for yy, zz, ww in ((-1.5, 0.32, 0.3), (-0.6, 0.36, 0.42), (0.0, 0.36, 0.44), (0.8, 0.34, 0.4), (1.6, 0.3, 0.28)):
        K.bm_box(tb, (0.0, yy, zz), (2 * ww, 0.07 if abs(yy) < 1 else 0.3, 0.03), mi=1)
    tr = kit.obj(name + "_trim", tb, [paint, wood], col=col, bevel=0.005)
    tr.parent = ob
    ob.location = pos
    ob.rotation_euler = (math.pi if flip else 0.0, rng.uniform(-0.05, 0.05), math.radians(yaw))
    if flip:
        ob.location = (pos[0], pos[1], pos[2] + 0.56)
    if bob:
        ob["bob"] = bob
    return ob


def dome_tent(kit, K, B, name, c, yaw, rx=1.7, ry=1.4, h=1.35, color="#d7742a", glow=1.0, flicker=False,
              light=40.0):
    """A dome tent glowing from a lantern inside: a solid fabric dome (seams, a darker zipped door panel and
    a vestibule fly), two crossing poles, guy lines to stakes. glow 0 = dark tent."""
    import bpy
    rng = kit.rng
    f = K.LF(c, yaw)
    bm = K.new_bm()
    res = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.01], context="VERTS")
    for v in bm.verts:
        p = Vector((v.co.x * rx, v.co.y * ry, max(0.0, v.co.z) * h))
        v.co = f.p(tuple(p))
    for fc in bm.faces:
        cc = fc.calc_center_median()
        lc = Matrix.Rotation(-yaw * D2R, 3, "Z") @ (cc - Vector(c))
        fc.material_index = 1 if (lc.y < -0.3 and abs(lc.x) < 0.55 and lc.z < h * 0.82) else 0
    if glow > 0:
        key = "c_tent_%s_%s" % (color, "flk_" + name if flicker else "lit")
        fab = kit.mat(key, color, 0.85, kind="fabric", tile=2.0, bump=0.2, emit=0.35 * glow, emit_color="#ffb15e",
                      rand_tint=0.2)
    else:
        fab = kit.mat("c_tent_%s_dark" % color, color, 0.85, kind="fabric", tile=2.0, bump=0.2, rand_tint=0.2)
    door = kit.mat("c_tent_door", "#3a3530", 0.85, kind="fabric", tile=2.0, emit=0.12 * glow if glow else 0.0,
                   emit_color="#ff9a40")
    ob = kit.obj(name, bm, [fab, door], col="SOLID", smooth=True)
    ob.modifiers.new("shell", "SOLIDIFY").thickness = 0.02
    if flicker:
        ob["emit_flicker"], ob["phase"] = 0.7, rng.uniform(0, 6)
    pb = B.bm("c_tent_poles", [kit.mat("c_tent_pole", "#2a2c30", 0.4, metallic=0.6)])
    for a in (0.6, -0.6):
        pts = []
        for k in range(17):
            u = math.pi * k / 16
            x, y = math.cos(u) * rx * 1.02, math.cos(u) * ry * 1.02
            pts.append(f.p((x * math.cos(a), y * math.sin(a) * (1 if a > 0 else 1), math.sin(u) * h * 1.02 + 0.01)))
        for p, q in zip(pts[:-1], pts[1:]):
            K.bm_rod(pb, p, q, 0.012, 5)
    fly = K.new_bm()
    K.bm_poly_slab(fly, [f.p((-0.8, -ry * 0.55, h * 0.75)), f.p((0.8, -ry * 0.55, h * 0.75)),
                         f.p((0.0, -ry - 0.6, 0.05))], 0.02)
    kit.obj(name + "_fly", fly, [fab], col="DRESSING")
    for a in (0.8, 2.4, 3.9, 5.5):
        top = f.p((math.cos(a) * rx * 0.72, math.sin(a) * ry * 0.72, h * 0.7))
        st = f.p((math.cos(a) * (rx + 1.1), math.sin(a) * (ry + 1.1), 0.0))
        kit.rope(name + "_guy_%d" % int(a * 10), [top, st], 0.004, K.fgm(kit, "wire"))
        K.bm_rod(pb, st, (st[0], st[1], st[2] + 0.12), 0.012, 4)
    lt = None
    if glow > 0 and light:
        lt = K.plight(kit, name + "_light", "POINT", f.p((0.0, 0.1, h * 0.55)), "#ffae5a", light * glow, radius=0.15,
                      volume=0.2, shadow=False)
        if flicker:
            lt["emit_flicker"], lt["phase"] = 0.7, ob["phase"]
    return ob


def a_tent(kit, K, B, name, c, yaw, L=2.4, W=1.7, H=1.3, color="#3f6b4a", glow=1.0, light=35.0):
    """A ridge tent: two fabric pitches on an A-frame pole at each end and a ridge, door flaps tied open at
    the front with the lit inside showing, guy lines out to stakes."""
    rng = kit.rng
    f = K.LF(c, yaw)
    key = "c_atent_%s_%s" % (color, "lit" if glow else "dark")
    fab = kit.mat(key, color, 0.85, kind="fabric", tile=2.0, bump=0.2, rand_tint=0.2,
                  **({"emit": 0.3 * glow, "emit_color": "#ffb15e"} if glow else {}))
    bm = K.new_bm()
    for s in (-1, 1):
        K.bm_poly_slab(bm, [f.p((s * W / 2, -L / 2, 0.0)), f.p((s * W / 2, L / 2, 0.0)), f.p((0.0, L / 2, H)),
                            f.p((0.0, -L / 2, H))], 0.02)
    K.bm_poly_slab(bm, [f.p((-W / 2, L / 2, 0.0)), f.p((W / 2, L / 2, 0.0)), f.p((0.0, L / 2, H))], 0.02)
    ob = kit.obj(name, bm, [fab], col="SOLID", bevel=0.005)
    ins = K.new_bm()                                                         # the lit inside, seen past the flaps
    K.bm_poly_slab(ins, [f.p((-W / 2 + 0.2, -L / 2 + 0.15, 0.02)), f.p((W / 2 - 0.2, -L / 2 + 0.15, 0.02)),
                         f.p((0.0, -L / 2 + 0.15, H - 0.12))], 0.01)
    K.glow_obj(kit, name + "_inside", ins, kit.mat("c_tent_inside", "#ffcf8a", 0.8, emit=1.2 * glow,
                                                       emit_color="#ffaa50"), smooth=False)
    fl = K.new_bm()
    for s in (-1, 1):
        K.bm_poly_slab(fl, [f.p((0.0, -L / 2 - 0.02, H)), f.p((s * W * 0.38, -L / 2 - 0.25, 0.05)),
                            f.p((s * W * 0.5, -L / 2 - 0.02, 0.0))], 0.02)
    kit.obj(name + "_flaps", fl, [fab], col="DRESSING")
    pb = B.bm("c_tent_poles", [kit.mat("c_tent_pole", "#2a2c30", 0.4, metallic=0.6)])
    for yy in (-L / 2 - 0.03, L / 2 + 0.03):
        K.bm_rod(pb, f.p((0.0, yy, 0.0)), f.p((0.0, yy, H + 0.15)), 0.015, 6)
        st = f.p((0.0, yy * 2.0, 0.0))
        kit.rope(name + "_guy_%d" % int(yy * 10), [f.p((0.0, yy, H + 0.1)), st], 0.004, K.fgm(kit, "wire"))
    if glow and light:
        K.plight(kit, name + "_light", "POINT", f.p((0.0, 0.0, H * 0.5)), "#ffae5a", light * glow, radius=0.15,
                 volume=0.2, shadow=False)
    return ob


def fireflies(kit, K, name, centers, n=24, spread=(3.0, 3.0, 0.8), z=(0.4, 2.0), color="#d8ff6a"):
    """Firefly swarms: each swarm is one object of tiny glowing beads with its own material, so the stock
    "blink" pulses it (period and phase per swarm) while "drift" wanders it slowly across the meadow."""
    rng = kit.rng
    obs = []
    for k, c in enumerate(centers):
        bm = K.new_bm()
        for i in range(n):
            p = (rng.gauss(0, spread[0] * 0.5), rng.gauss(0, spread[1] * 0.5), rng.uniform(*z))
            K.bm_ball(bm, p, rng.uniform(0.018, 0.032), 6, 4, rand=rng.random())
        m = kit.mat("%s_%d" % (name, k), color, 0.5, emit=60.0, emit_color=color, emit_rand=0.7)
        ob = K.glow_obj(kit, "%s_%d" % (name, k), bm, m)
        ob.location = c
        ob["blink"], ob["phase"] = rng.uniform(1.6, 3.4), rng.uniform(0.0, 3.0)
        ob["drift"] = rng.uniform(0.6, 1.4)
        obs.append(ob)
    return obs


def grass_tufts(kit, K, B, n, area, zf, avoid=lambda x, y: False, mat=None, h=(0.25, 0.6)):
    """Meadow grass in tufts of thin tapered blades (each a sliver with thickness), leaning and bent."""
    rng = kit.rng
    mat = mat or kit.mat("c_grass_blade", "#4b6a2e", 0.7, palette=["#4b6a2e", "#5b7a34", "#3e5a2a", "#6f7a3a",
                                                                     "#7f7444"], rand_tint=0.4)
    gb = B.bm("c_grass", [mat], shadow=True)
    placed = 0
    while placed < n:
        x, y = rng.uniform(area[0], area[1]), rng.uniform(area[2], area[3])
        if avoid(x, y):
            continue
        z0 = zf(x, y)
        r = K.slot(rng.randrange(5), 5, rng)
        for b in range(rng.randint(5, 9)):
            a = rng.uniform(0, 2 * math.pi)
            hh = rng.uniform(*h)
            lean = rng.uniform(0.1, 0.45) * hh
            bx, by = x + 0.04 * math.cos(a), y + 0.04 * math.sin(a)
            tx, ty = bx + lean * math.cos(a), by + lean * math.sin(a)
            w = rng.uniform(0.012, 0.02)
            px, py = -math.sin(a) * w, math.cos(a) * w
            K.bm_poly_slab(gb, [(bx - px, by - py, z0 - 0.02), (bx + px, by + py, z0 - 0.02),
                                (tx, ty, z0 + hh)], 0.004, rand=r)
        placed += 1
