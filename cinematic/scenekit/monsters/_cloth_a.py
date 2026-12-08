"""Builder A's shared monster helpers (Blender side; the leading underscore keeps the loader off it):
deformable cloth grids with stable UVs, tube grids around a moving centreline, static prop meshes, hero cloth /
glow / flame / mist shaders, and ground-or-water effect discs. Everything is driven per frame from the rigs'
analytic poses, so freezing t freezes the monster."""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np

from .. import materials
from ..centerpiece import (_attr, _bump, _frames, _fx_material, _link, _lines, _new_mat, _set_co, _sum,
                           _tnoise, _tvor, _val, _xyz)
from ..common import rgba
from ..materials import _maprange, _math, _mix, _mix_f


# ------------------------------------------------------------------------------------------- deformable meshes
class Grid:
    """rows x cols quads with fixed topology; positions rewritten each frame. UV u = col / (cols-1), v = row /
    (rows-1) never change, so every shader pattern stays glued to the cloth however it moves. Point attribute
    "glow" (0..1, set once) says where the shader's emissive accent may appear (a hem, a brim, a seam)."""

    def __init__(self, name, rows, cols, mat, col, parent=None, glow=None):
        self.rows, self.cols = rows, cols
        faces, uvs = [], []
        for r in range(rows - 1):
            for c in range(cols - 1):
                a, b = r * cols + c, r * cols + c + 1
                faces.append((a, b, b + cols, a + cols))
                uvs += [(c / (cols - 1), r / (rows - 1)), ((c + 1) / (cols - 1), r / (rows - 1)),
                        ((c + 1) / (cols - 1), (r + 1) / (rows - 1)), (c / (cols - 1), (r + 1) / (rows - 1))]
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * (rows * cols), [], faces)
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.asarray(uvs, dtype=np.float32).ravel())
        g = me.attributes.new("glow", "FLOAT", "POINT")
        gv = np.zeros(rows * cols) if glow is None else np.asarray(glow, float).ravel()
        g.data.foreach_set("value", gv.astype(np.float32))
        for m in (mat if isinstance(mat, (list, tuple)) else [mat]):
            me.materials.append(m)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.v = np.linspace(0.0, 1.0, rows)
        self.u = np.linspace(0.0, 1.0, cols)

    def set(self, P):
        _set_co(self.ob, np.asarray(P, float).reshape(-1, 3))


def tube_points(C, radii, sides, ref=(0.0, 0.0, 1.0), extra=None):
    """Rings around centreline C (n,3) with per-ring radius (n,) or per-vertex radius (n, sides+1); the last
    column repeats the first (UV seam). extra(n, sides+1, 3) is added after (drape, tatters). -> (n, sides+1, 3)"""
    C = np.asarray(C, float)
    T, N, B = _frames(C, np.asarray(ref, float))
    th = np.linspace(0.0, 2 * math.pi, sides + 1)
    r = np.asarray(radii, float)
    if r.ndim == 1:
        r = r[:, None]
    P = C[:, None, :] + r[..., None] * (np.cos(th)[None, :, None] * N[:, None, :]
                                        + np.sin(th)[None, :, None] * B[:, None, :])
    if extra is not None:
        P = P + extra
    return P, (T, N, B, th)


def resample(P, n):
    """Polyline -> n points evenly spaced by arc length."""
    P = np.asarray(P, float)
    d = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    s = np.linspace(0.0, d[-1], n)
    return np.stack([np.interp(s, d, P[:, i]) for i in range(3)], -1)


def static_obj(name, bm, mats, col, parent=None, smooth=True, shadow=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    if smooth:
        me.shade_smooth()
    ob = _link(bpy.data.objects.new(name, me), col, parent)
    ob.visible_shadow = shadow
    return ob


def bm_add(bm, make, M=None, mi=0):
    """Run a bmesh.ops create_* into a scratch bmesh, transform it by the 4x4 M, and copy it into bm."""
    tmp = bmesh.new()
    make(tmp)
    if M is not None:
        bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    off = len(bm.verts)
    vs = [bm.verts.new(v.co) for v in tmp.verts]
    tmp.verts.index_update()
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vs[v.index] for v in f.verts])
            nf.material_index = mi
        except ValueError:
            pass
    tmp.free()
    return off


def ball(bm, c, r, scale=(1.0, 1.0, 1.0), segs=16, rings=10, mi=0):
    from mathutils import Matrix
    M = Matrix.Translation(c) @ Matrix.Diagonal((r * scale[0], r * scale[1], r * scale[2], 1.0))
    return bm_add(bm, lambda t: bmesh.ops.create_uvsphere(t, u_segments=segs, v_segments=rings, radius=1.0), M, mi)


def cyl(bm, a, b, r, segs=12, r2=None, mi=0):
    """Capped (tapered) cylinder from point a to point b."""
    from mathutils import Matrix, Vector
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    if L < 1e-7:
        return
    q = d.normalized().to_track_quat("Z", "Y")
    M = Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4()
    r2 = r if r2 is None else r2
    bm_add(bm, lambda t: bmesh.ops.create_cone(t, cap_ends=True, cap_tris=False, segments=segs, radius1=r,
                                               radius2=r2, depth=L), M, mi)


def box(bm, c, s, mi=0, rz=0.0):
    from mathutils import Matrix
    M = Matrix.Translation(c) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((s[0], s[1], s[2], 1.0))
    bm_add(bm, lambda t: bmesh.ops.create_cube(t, size=1.0), M, mi)


def torus(bm, c, R, r, axis="Y", seg=16, sides=6, mi=0):
    """A ring (chain link, bail eye, rivet ring) as a quad torus around `axis` through c."""
    from mathutils import Matrix, Vector
    verts = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ring = []
        for k in range(sides):
            b = 2 * math.pi * k / sides
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            ring.append(p)
        verts.append(ring)
    rot = {"Z": Matrix.Identity(3), "Y": Matrix.Rotation(math.pi / 2, 3, "X"), "X": Matrix.Rotation(math.pi / 2, 3, "Y")}[axis]
    vs = [[bm.verts.new(rot @ p + Vector(c)) for p in ring] for ring in verts]
    for i in range(seg):
        for k in range(sides):
            f = bm.faces.new((vs[i][k], vs[(i + 1) % seg][k], vs[(i + 1) % seg][(k + 1) % sides], vs[i][(k + 1) % sides]))
            f.material_index = mi


# ------------------------------------------------------------------------------------------------- shaders
def _uv(nt):
    return nt.nodes.new("ShaderNodeTexCoord").outputs["UV"]


def _scale_vec(nt, vec, sx, sy, sz=1.0):
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (sx, sy, sz)
    nt.links.new(vec, mp.inputs["Vector"])
    return mp.outputs["Vector"]


def cloth_material(name, pale="#c2ccd2", dark="#56616b", stain="#3f4b3c", hem="#262c31", glow="#9fe8ff",
                   knob="CLOTH_GLOW", sss=0.45, aspect=(6.0, 3.0), coat=0.2, sheen="#cfe6ff"):
    """Hero cloth for shrouds, sleeves, coats: layered noise on the cloth's own UVs (big mottling, mid
    variation, a fine weave that drives the bump), mildew stains that gather toward the hem (uv v -> 1), a
    darker grimy hem band, frayed thread lines, and an emissive accent that lives only where the "glow"
    attribute allows (hems, brims) and breathes with `knob`. Subsurface for thin translucent fabric, sheen for
    the fibres catching moonlight, a light clear coat for damp."""
    m, nt, bsdf = _new_mat(name)
    uv = _uv(nt)
    U, V, _ = _xyz(nt, uv)
    co = _scale_vec(nt, uv, aspect[0], aspect[1])
    gk = _val(nt, knob)
    big = _maprange(nt, _tnoise(nt, co, 0.9, 3.0, 0.5), 0.35, 0.68)
    mid = _tnoise(nt, co, 4.0, 5.0, 0.6)
    fine = _tnoise(nt, co, 22.0, 2.0, 0.5)
    weave = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 3.0, 3.0), 30.0, 2.0, 0.4), 0.3, 0.7)
    hemw = _maprange(nt, V, 0.55, 1.0)
    st = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 1.6, 1.0), 2.2, 6.0, 0.62), 0.5, 0.66)
    st = _math(nt, "MULTIPLY", st, _math(nt, "ADD", _math(nt, "MULTIPLY", hemw, 1.2), 0.25), clamp=True)
    fray = _math(nt, "MULTIPLY", _lines(nt, _tnoise(nt, _scale_vec(nt, co, 4.0, 0.25), 3.0, 3.0), 0.025),
                 _math(nt, "POWER", hemw, 3.0))
    c = _mix(nt, big, rgba(dark), rgba(pale))
    c = _mix(nt, _math(nt, "MULTIPLY", mid, 0.35), c, rgba(dark))
    c = _mix(nt, st, c, rgba(stain))
    c = _mix(nt, _math(nt, "MULTIPLY", _math(nt, "POWER", hemw, 1.6), 0.75), c, rgba(hem))
    c = _mix(nt, _math(nt, "MULTIPLY", fray, 0.6), c, rgba(hem))
    nt.links.new(c, bsdf.inputs["Base Color"])
    rough = _sum(nt, (st, 0.12), (fine, 0.1), (hemw, 0.08))
    nt.links.new(_math(nt, "ADD", rough, 0.62, clamp=True), bsdf.inputs["Roughness"])
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.9, 0.8)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    bsdf.inputs["Sheen Weight"].default_value = 0.7
    bsdf.inputs["Sheen Roughness"].default_value = 0.45
    bsdf.inputs["Sheen Tint"].default_value = rgba(sheen)
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.3
    h = _sum(nt, (weave, 0.12), (mid, 0.5), (fine, 0.3), (st, -0.2), (fray, 0.4))
    nt.links.new(_bump(nt, h, 0.3, 0.02), bsdf.inputs["Normal"])
    gl = _attr(nt, "glow")
    wisp = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 1.0, 1.0), 3.0, 4.0, 0.6,
                                 w=_val(nt, knob + "_T")), 0.45, 0.75)
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", gl, gk), _math(nt, "ADD", _math(nt, "MULTIPLY", wisp, 0.85), 0.15))
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    return m


def glow_material(name, inner="#ffffff", outer="#7fd8ff", knob="EYE_GLOW", blend=0.35, base="#0a0d10"):
    """A self-lit bulb: white-hot where it faces you, coloured at the rim, slight noise; strength = knob."""
    m, nt, bsdf = _new_mat(name)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = blend
    core = _math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"])
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    n = _maprange(nt, _tnoise(nt, co, 6.0, 3.0), 0.3, 0.7, 0.7, 1.0)
    nt.links.new(_mix(nt, core, rgba(outer), rgba(inner)), bsdf.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _val(nt, knob), n),
                       _math(nt, "ADD", _math(nt, "MULTIPLY", core, 0.6), 0.4)), bsdf.inputs["Emission Strength"])
    bsdf.inputs["Base Color"].default_value = rgba(base)
    bsdf.inputs["Roughness"].default_value = 0.15
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    return m


def void_material(name, haze="#3b6b8a", knob="EYE_GLOW"):
    """The darkness inside a hood: near-black velvet with a faint cold haze that rises with the eyes."""
    m, nt, bsdf = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = rgba("#020304")
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    n = _maprange(nt, _tnoise(nt, co, 4.0, 4.0, 0.6, w=_val(nt, knob + "_T")), 0.4, 0.8)
    bsdf.inputs["Emission Color"].default_value = rgba(haze)
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", n, lw.outputs["Facing"]),
                       _math(nt, "MULTIPLY", _val(nt, knob), 0.05)), bsdf.inputs["Emission Strength"])
    return m


def flame_material(name, core="#fff6d8", edge="#ff9a2e", knob="FLAME_GLOW"):
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    _, _, Z = _xyz(nt, co)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.4
    f = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"]), _maprange(nt, Z, 1.0, 0.2))
    nt.links.new(_mix(nt, f, rgba(edge), rgba(core)), bsdf.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", _val(nt, knob), _math(nt, "ADD", f, 0.5)), bsdf.inputs["Emission Strength"])
    bsdf.inputs["Base Color"].default_value = rgba("#000000")
    return m


def lantern_glass_material(name, glow="#ffbf5e", knob="LANTERN_GLOW"):
    """Old lantern glass, see-through (blended) so the candle shows: the flame's light catches in smeared
    grime, drip runs and cracks (they glow, clean glass stays clear), soot blackens the top, glossy coat."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    grime = _maprange(nt, _tnoise(nt, co, 9.0, 5.0, 0.62), 0.42, 0.78)
    runs = _lines(nt, _tnoise(nt, _scale_vec(nt, co, 18.0, 18.0, 1.5), 1.0, 2.0), 0.06)
    soot = _maprange(nt, Z, -0.42, -0.31)
    crack = _lines(nt, _tnoise(nt, co, 5.0, 8.0, 0.7), 0.012)
    band = _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "ADD", Z, 0.53)), 0.0, 0.25, 1.0, 0.35)
    scat = _sum(nt, (grime, 0.7), (runs, 0.5), (crack, 1.0), (soot, -0.6))
    k = _val(nt, knob)
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", k, band), _math(nt, "ADD", _math(nt, "MAXIMUM", scat, 0.0), 0.08))
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    c = _mix(nt, grime, rgba("#3a3020"), rgba("#6b5a3a"))
    c = _mix(nt, soot, c, rgba("#0b0907"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", grime, 0.5), 0.05), bsdf.inputs["Roughness"])
    nt.links.new(_math(nt, "ADD", _sum(nt, (grime, 0.45), (soot, 0.6), (runs, 0.2), (crack, 0.4)), 0.12, clamp=True),
                 bsdf.inputs["Alpha"])
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    nt.links.new(_bump(nt, _sum(nt, (runs, 0.5), (crack, 0.6)), 0.2, 0.005), bsdf.inputs["Normal"])
    return m


def wax_material(name, color="#e9dcc0", knob="FLAME_GLOW"):
    """Candle wax: strong subsurface, warmer and self-lit toward the top where the flame sits."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    _, _, Z = _xyz(nt, co)
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = 0.9
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.6, 0.3)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    bsdf.inputs["Emission Color"].default_value = rgba("#ff9a40")
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", Z, 4.0), _math(nt, "MULTIPLY", _val(nt, knob), 0.08)),
                 bsdf.inputs["Emission Strength"])
    return m


def iron_material(name, color="#2a2622"):
    """Blackened, pitted, rust-bloomed iron for props carried by monsters (object space: rides along)."""
    return materials.pbr(name, color, 0.5, kind="rust", tile=2.5, bump=0.5, metallic=0.6, wear=0.55, world=False)


def mist_disc_material(name, color="#b8c6dc", knob="MIST_T", glow=None):
    """A soft ground-mist card: radial falloff x two drifting noise layers; alpha = Object Info alpha."""
    def mask(nt, co, bsdf):
        X, Y, _ = _xyz(nt, co)
        rad = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Y, Y)))
        mt = _val(nt, knob)
        a = _maprange(nt, _tnoise(nt, co, 1.6, 4.0, 0.6, w=_math(nt, "MULTIPLY", mt, 0.12)), 0.35, 0.72)
        b = _maprange(nt, _tnoise(nt, co, 4.5, 3.0, 0.5, w=_math(nt, "MULTIPLY", mt, 0.3)), 0.3, 0.8)
        fall = _math(nt, "POWER", _maprange(nt, rad, 1.0, 0.1), 1.6)
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
        if glow:
            bsdf.inputs["Emission Color"].default_value = rgba(glow[0])
            nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", a, fall), _val(nt, glow[1])),
                         bsdf.inputs["Emission Strength"])
        return _math(nt, "MULTIPLY", fall, _math(nt, "MULTIPLY", a, _math(nt, "ADD", _math(nt, "MULTIPLY", b, 0.5), 0.5)))
    return _fx_material(name, color, 1.0, mask)


def disc(name, mat, col, seg=48, nr=6, r_in=0.0):
    rad = np.linspace(max(r_in, 0.02), 1.0, nr)
    a = np.linspace(0.0, 2 * math.pi, seg, endpoint=False)
    verts = [(0.0, 0.0, 0.0)] + [(r * math.cos(x), r * math.sin(x), 0.0) for r in rad for x in a]
    faces = [(0, 1 + k, 1 + (k + 1) % seg) for k in range(seg)]
    faces += [(1 + i * seg + k, 1 + i * seg + (k + 1) % seg, 1 + (i + 1) * seg + (k + 1) % seg, 1 + (i + 1) * seg + k)
              for i in range(nr - 1) for k in range(seg)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    ob = _link(bpy.data.objects.new(name, me), col)
    ob.visible_shadow = False
    ob.hide_render = True
    return ob


def knob(mats, name, value):
    for m in mats:
        n = m.node_tree.nodes.get(name)
        if n is not None:
            n.outputs[0].default_value = value


# --------------------------------------------------------------------------------- scarecrow / farm shaders
def burlap_material(name, light="#a88c5c", dark="#5f4a2e", rot="#30261a", soot="#140d08", glow="#ff8a2a",
                    knob="SACK_GLOW", threads=(170.0, 95.0)):
    """Hero burlap for a sack head: a real over-under weave on the sack's UVs (threads in u and v, each thread
    a rounded ridge whose colour and height wobble with slub noise), big damp mottling, rot stains that creep
    up from the gathered neck, soot scorched round the eyes and mouth (the "glow" attribute marks them) and the
    ember light leaking out THROUGH the gaps of the weave there (emission = glow x knob x the open gaps).
    Subsurface lets light glow inside thin fibres, sheen for loose fuzz, a light coat for dew."""
    m, nt, bsdf = _new_mat(name)
    uv = _uv(nt)
    U, V, _ = _xyz(nt, uv)
    tu = _math(nt, "MULTIPLY", U, threads[0])
    tv = _math(nt, "MULTIPLY", V, threads[1])
    slub = _tnoise(nt, _scale_vec(nt, uv, 6.0, 40.0), 3.0, 2.0, 0.5)
    slub2 = _tnoise(nt, _scale_vec(nt, uv, 40.0, 6.0), 3.0, 2.0, 0.5)
    wu = _math(nt, "ABSOLUTE", _math(nt, "SINE", _math(nt, "ADD", _math(nt, "MULTIPLY", tu, math.pi),
                                                            _math(nt, "MULTIPLY", slub, 1.5))))
    wv = _math(nt, "ABSOLUTE", _math(nt, "SINE", _math(nt, "ADD", _math(nt, "MULTIPLY", tv, math.pi),
                                                            _math(nt, "MULTIPLY", slub2, 1.5))))
    # over-under: which thread is on top alternates every crossing
    chk = _math(nt, "MULTIPLY", _math(nt, "SINE", _math(nt, "MULTIPLY", tu, math.pi * 0.5)),
                _math(nt, "SINE", _math(nt, "MULTIPLY", tv, math.pi * 0.5)))
    top = _maprange(nt, chk, -0.15, 0.15)
    weave = _mix_f(nt, top, _math(nt, "POWER", wu, 0.6), _math(nt, "POWER", wv, 0.6))
    gap = _math(nt, "MULTIPLY", _maprange(nt, wu, 0.0, 0.35, 1.0, 0.0), _maprange(nt, wv, 0.0, 0.35, 1.0, 0.0))
    co = _scale_vec(nt, uv, 4.0, 2.4)
    big = _maprange(nt, _tnoise(nt, co, 1.2, 3.0, 0.55), 0.35, 0.68)
    mid = _tnoise(nt, co, 6.0, 4.0, 0.6)
    rotm = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 1.0, 1.6), 2.5, 5.0, 0.62), 0.48, 0.66)
    rotm = _math(nt, "MULTIPLY", rotm, _maprange(nt, V, 0.35, 0.9, 0.3, 1.2), clamp=True)
    gl = _attr(nt, "glow")
    sootm = _math(nt, "MULTIPLY", _maprange(nt, gl, 0.05, 0.6), _maprange(nt, mid, 0.3, 0.7, 0.6, 1.0), clamp=True)
    c = _mix(nt, big, rgba(dark), rgba(light))
    c = _mix(nt, _math(nt, "MULTIPLY", slub, 0.5), c, rgba(dark))
    c = _mix(nt, _maprange(nt, weave, 0.0, 1.0, 0.55, 0.0), c, rgba("#2a2015"))
    c = _mix(nt, rotm, c, rgba(rot))
    c = _mix(nt, sootm, c, rgba(soot))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _sum(nt, (rotm, -0.15), (weave, -0.12), (mid, 0.1)), 0.8, clamp=True),
                 bsdf.inputs["Roughness"])
    bsdf.inputs["Subsurface Weight"].default_value = 0.25
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.7, 0.4)
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    bsdf.inputs["Sheen Weight"].default_value = 0.8
    bsdf.inputs["Sheen Roughness"].default_value = 0.5
    bsdf.inputs["Sheen Tint"].default_value = rgba("#e8d6b0")
    bsdf.inputs["Coat Weight"].default_value = 0.12
    bsdf.inputs["Coat Roughness"].default_value = 0.35
    h = _sum(nt, (weave, 0.6), (mid, 0.35), (big, 0.2), (rotm, -0.15))
    nt.links.new(_bump(nt, h, 0.45, 0.004), bsdf.inputs["Normal"])
    gk = _val(nt, knob)
    flick = _maprange(nt, _tnoise(nt, co, 5.0, 2.0, 0.5, w=_val(nt, knob + "_T")), 0.3, 0.7, 0.4, 1.0)
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "POWER", gl, 1.5), gk),
               _math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "MULTIPLY", gap, 0.85), 0.15), flick))
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    return m


def patch_material(name, color="#7a2a22", thread="#d9cca8", stripe=None, aspect=(1.0, 1.0)):
    """A sewn-on cloth patch: mottled faded fabric (optional woven stripes for plaid / ticking), frayed edge,
    and a dashed running stitch inset from the UV border, raised in the bump."""
    m, nt, bsdf = _new_mat(name)
    uv = _uv(nt)
    U, V, _ = _xyz(nt, uv)
    co = _scale_vec(nt, uv, aspect[0] * 3.0, aspect[1] * 3.0)
    mott = _maprange(nt, _tnoise(nt, co, 2.0, 4.0, 0.6), 0.3, 0.7)
    base = rgba(color)
    c = _mix(nt, mott, tuple(x * 0.6 for x in base[:3]) + (1.0,), base)
    if stripe:
        su = _maprange(nt, _math(nt, "SINE", _math(nt, "MULTIPLY", U, stripe[1] * aspect[0])), 0.6, 0.8)
        sv = _maprange(nt, _math(nt, "SINE", _math(nt, "MULTIPLY", V, stripe[1] * aspect[1])), 0.6, 0.8)
        c = _mix(nt, _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", su, sv), 0.7), c, rgba(stripe[0]))
    du = _math(nt, "MINIMUM", U, _math(nt, "SUBTRACT", 1.0, U))
    dv = _math(nt, "MINIMUM", V, _math(nt, "SUBTRACT", 1.0, V))
    edge = _math(nt, "MINIMUM", _math(nt, "MULTIPLY", du, aspect[0]), _math(nt, "MULTIPLY", dv, aspect[1]))
    ring = _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", edge, 0.09)), 0.0, 0.025, 1.0, 0.0)
    along = _math(nt, "ADD", _math(nt, "MULTIPLY", U, aspect[0]), _math(nt, "MULTIPLY", V, aspect[1]))
    dash = _maprange(nt, _math(nt, "SINE", _math(nt, "MULTIPLY", along, 70.0)), 0.0, 0.3)
    st = _math(nt, "MULTIPLY", ring, dash)
    fray = _maprange(nt, edge, 0.0, 0.04, 1.0, 0.0)
    c = _mix(nt, _math(nt, "MULTIPLY", fray, 0.6), c, rgba("#1a140e"))
    c = _mix(nt, st, c, rgba(thread))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Sheen Weight"].default_value = 0.6
    bsdf.inputs["Subsurface Weight"].default_value = 0.1
    nt.links.new(_bump(nt, _sum(nt, (st, 0.8), (mott, 0.2), (fray, -0.3)), 0.4, 0.004), bsdf.inputs["Normal"])
    return m


def thread_material(name, color="#1d1611"):
    """Waxed twine for stitches and lashings: dark, faintly glossy, twisted (a spiral along the tube's tv)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    n = _maprange(nt, _tnoise(nt, co, 90.0, 2.0, 0.5), 0.3, 0.7)
    base = rgba(color)
    nt.links.new(_mix(nt, n, tuple(x * 0.6 for x in base[:3]) + (1.0,), tuple(min(1, x * 1.6) for x in base[:3]) + (1.0,)),
                 bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Sheen Weight"].default_value = 0.5
    bsdf.inputs["Coat Weight"].default_value = 0.2
    nt.links.new(_bump(nt, n, 0.4, 0.002), bsdf.inputs["Normal"])
    return m


def straw_material(name, fresh="#d8b25a", old="#8c7340", grey="#5e5442"):
    """Straw stalks: per-stalk colour from the "sv" attribute (fresh gold, old tan, grey-rotted), lighter
    papery tips along "tv", thin dark nodes and streaks along each stalk, translucent (subsurface) and glossy
    (coat) like real dried grass."""
    m, nt, bsdf = _new_mat(name)
    sv = _attr(nt, "sv")
    tv = _attr(nt, "tv")
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    c = _mix(nt, _maprange(nt, sv, 0.0, 0.6), rgba(fresh), rgba(old))
    c = _mix(nt, _maprange(nt, sv, 0.75, 1.0), c, rgba(grey))
    streak = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 60.0, 60.0, 4.0), 4.0, 3.0, 0.5), 0.35, 0.7)
    c = _mix(nt, _math(nt, "MULTIPLY", streak, 0.35), c, rgba("#4a3a20"))
    c = _mix(nt, _math(nt, "MULTIPLY", _math(nt, "POWER", tv, 3.0), 0.5), c, rgba("#efe0b0"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.8, 0.4)
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.25
    bsdf.inputs["Sheen Weight"].default_value = 0.3
    nt.links.new(_bump(nt, streak, 0.3, 0.002), bsdf.inputs["Normal"])
    return m


def feather_material(name, base="#0a0b0f", sheen="#5f78c8"):
    """Crow plumage: near-black barbs (stretched noise along the feather), oil-slick iridescence from a thin
    film where available plus a blue-violet sheen, a glossy coat."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    barb = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 220.0, 20.0, 220.0), 2.0, 2.0, 0.5), 0.3, 0.7)
    mott = _maprange(nt, _tnoise(nt, co, 25.0, 3.0, 0.5), 0.3, 0.7)
    b = rgba(base)
    nt.links.new(_mix(nt, _math(nt, "MULTIPLY", barb, mott), b, (0.05, 0.055, 0.07, 1.0)), bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", barb, 0.25), 0.3), bsdf.inputs["Roughness"])
    bsdf.inputs["Coat Weight"].default_value = 0.7
    bsdf.inputs["Coat Roughness"].default_value = 0.18
    bsdf.inputs["Sheen Weight"].default_value = 0.6
    bsdf.inputs["Sheen Tint"].default_value = rgba(sheen)
    if "Thin Film Thickness" in bsdf.inputs:
        bsdf.inputs["Thin Film Thickness"].default_value = 420.0
        bsdf.inputs["Thin Film IOR"].default_value = 1.5
    nt.links.new(_bump(nt, barb, 0.35, 0.002), bsdf.inputs["Normal"])
    return m


# --------------------------------------------------------------------------------------- stilt walker shaders
def mask_material(name, glow="#b8ff7a", edge="#3aff5a", knob="SLIT_GLOW", eyes=((0.33, 0.4, 1.0), (0.67, 0.4, -1.0))):
    """Old porcelain mask on the mask grid's UVs (u across, v down): ivory glaze yellowed by layered noise,
    a crackle network (voronoi edges) darkened with grime, chips, black tear streaks running down from two
    slanted eye slits and a thin mouth slit; the slits are crisp analytic shapes in UV space that burn with
    light (emission = knob) inside a soot-dark rim. Subsurface for the thin porcelain, a glassy clear coat."""
    m, nt, bsdf = _new_mat(name)
    uv = _uv(nt)
    U, V, _ = _xyz(nt, uv)
    co = _scale_vec(nt, uv, 1.0, 1.6)

    def slit(ue, ve, su, half_u, half_v, slant):
        du = _math(nt, "DIVIDE", _math(nt, "SUBTRACT", U, ue), half_u)
        bend = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", du, du), 0.012)
        dv = _math(nt, "DIVIDE", _math(nt, "SUBTRACT", _math(nt, "SUBTRACT", V, ve),
                                       _math(nt, "ADD", _math(nt, "MULTIPLY", du, slant * su), bend)), half_v)
        r2 = _math(nt, "ADD", _math(nt, "MULTIPLY", du, du), _math(nt, "MULTIPLY", dv, dv))
        core = _maprange(nt, r2, 1.0, 0.75)
        rim = _maprange(nt, r2, 3.2, 1.0)
        streak = _math(nt, "MULTIPLY", _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", U, ue + 0.03 * su)),
                                                 0.012, 0.0),
                       _math(nt, "MULTIPLY", _maprange(nt, V, ve, ve + 0.02), _maprange(nt, V, ve + 0.02, ve + 0.42, 1.0, 0.0)))
        return core, rim, streak
    cores, rims, streaks = [], [], []
    for ue, ve, su in eyes:
        c_, r_, s_ = slit(ue, ve, su, 0.13, 0.022, 0.045)
        cores.append(c_)
        rims.append(r_)
        streaks.append(s_)
    mc, mr, _ = slit(0.5, 0.72, 1.0, 0.09, 0.008, 0.0)
    core = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", cores[0], cores[1]), _math(nt, "MULTIPLY", mc, 0.6))
    rim = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", rims[0], rims[1]), mr)
    wob = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 1.0, 6.0), 8.0, 2.0, 0.5), 0.3, 0.7, 0.4, 1.0)
    streak = _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", streaks[0], streaks[1]), wob)
    yel = _maprange(nt, _tnoise(nt, co, 2.0, 4.0, 0.6), 0.4, 0.75)
    mott = _tnoise(nt, co, 9.0, 4.0, 0.6)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 9.0
    nt.links.new(_scale_vec(nt, co, 1.0, 1.0), vor.inputs["Vector"])
    crack = _maprange(nt, vor.outputs["Distance"], 0.0, 0.012, 1.0, 0.0)
    crack = _math(nt, "MULTIPLY", crack, _maprange(nt, _tnoise(nt, co, 3.0, 2.0, 0.5), 0.45, 0.6))
    chip = _maprange(nt, _tnoise(nt, co, 14.0, 3.0, 0.6), 0.7, 0.74)
    c = _mix(nt, yel, rgba("#ece7dc"), rgba("#cdbb94"))
    c = _mix(nt, _math(nt, "MULTIPLY", mott, 0.2), c, rgba("#a8a090"))
    c = _mix(nt, _math(nt, "MULTIPLY", crack, 0.8), c, rgba("#3a3026"))
    c = _mix(nt, chip, c, rgba("#8a7a64"))
    c = _mix(nt, _math(nt, "MULTIPLY", streak, 0.92), c, rgba("#0a0806"))
    c = _mix(nt, rim, c, rgba("#0c0a08"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _sum(nt, (crack, 0.4), (chip, 0.5), (rim, 0.4), (yel, 0.08)), 0.16), bsdf.inputs["Roughness"])
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.85, 0.7)
    bsdf.inputs["Subsurface Scale"].default_value = 0.008
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.07
    nt.links.new(_bump(nt, _sum(nt, (crack, -0.6), (chip, -0.8), (rim, -0.5), (mott, 0.1)), 0.35, 0.003),
                 bsdf.inputs["Normal"])
    k = _val(nt, knob)
    fl = _maprange(nt, _tnoise(nt, co, 6.0, 2.0, 0.5, w=_val(nt, knob + "_T")), 0.3, 0.7, 0.6, 1.0)
    nt.links.new(_mix(nt, _maprange(nt, core, 0.3, 1.0), rgba(edge), rgba(glow)), bsdf.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", core, k), fl), bsdf.inputs["Emission Strength"])
    return m


def stilt_material(name, wood="#2a221c", rag="#5a5246", iron="#3a3632"):
    """Long stilt legs on _Tubes' "tv" (0 hip -> 1 tip): charred, lacquered wood with grain noise, rag
    bindings wound round at the joints (bands in tv with a spiral), an iron ferrule at the tip."""
    m, nt, bsdf = _new_mat(name)
    tv = _attr(nt, "tv")
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    grain = _maprange(nt, _tnoise(nt, _scale_vec(nt, co, 3.0, 3.0, 30.0), 4.0, 4.0, 0.6), 0.3, 0.7)
    big = _maprange(nt, _tnoise(nt, co, 1.5, 3.0, 0.5), 0.3, 0.7)
    band = 0.0
    for c0, w in ((0.08, 0.06), (0.43, 0.07), (0.47, 0.03), (0.86, 0.05)):
        b = _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", tv, c0)), w, w * 0.6)
        band = b if band == 0.0 else _math(nt, "MAXIMUM", band, b)
    wrap = _maprange(nt, _math(nt, "SINE", _math(nt, "ADD", _math(nt, "MULTIPLY", tv, 260.0),
                                                 _math(nt, "MULTIPLY", grain, 2.0))), -0.2, 0.6)
    ferr = _maprange(nt, tv, 0.94, 0.95)
    c = _mix(nt, big, rgba(wood), rgba("#4a3c30"))
    c = _mix(nt, _math(nt, "MULTIPLY", grain, 0.4), c, rgba("#120e0b"))
    c = _mix(nt, band, c, _mix(nt, wrap, rgba("#2e2a24"), rgba(rag)))
    c = _mix(nt, ferr, c, rgba(iron))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _sum(nt, (band, 0.45), (grain, 0.1), (ferr, -0.1)), 0.35), bsdf.inputs["Roughness"])
    nt.links.new(ferr, bsdf.inputs["Metallic"])
    bsdf.inputs["Coat Weight"].default_value = 0.5
    bsdf.inputs["Coat Roughness"].default_value = 0.2
    bsdf.inputs["Subsurface Weight"].default_value = 0.05
    nt.links.new(_bump(nt, _sum(nt, (grain, 0.3), (_math(nt, "MULTIPLY", band, wrap), 0.8)), 0.5, 0.01),
                 bsdf.inputs["Normal"])
    return m
