"""moth_titan, the Blender half (rig and entry keys: scenekit/kinds/moth_titan.py).

A giant moth. Body: metaball thorax, head and five-segment abdomen meshed once and skinned with the rig's
bones, buried in ~15,000 layered fur cards (a thick cream-and-rust collar, banded abdomen) that trail the
motion. Four wings are live membranes rebuilt every frame from the rig's span stations, so each wingbeat
bends out along the span and the tips lag the roots; the wing shader paints dusty scales, veins, wavy
cross-lines, a pale submarginal band, a scalloped torn edge, and on the hindwings big ringed eye-spots whose
teal ring and golden iris glow (SPOT_GLOW). A fur fringe rims every trailing edge and streams behind the
stroke. Feathery bipectinate antennae (a shaft plus ~180 barb cards per side) perk and fan on the spread.
Faceted compound eyes with an orange eyeshine, a coiled proboscis, six jointed chitin legs that grip the perch or trail in
flight. FX: scale dust shed from the wings drifts and sparkles behind it; downdraft rings, dust puffs and grit
on land, ripples and spray on water, at touchdown, at take-off and under every low downstroke. Lights: a cold
rim that comes up once it is in view, an orange eyeshine, a teal light over each eye-spot.
"""
from __future__ import annotations

import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import (HeroPiece, _Tubes, _attr, _bump, _lines, _link, _maprange, _math, _mix, _new_mat,
                           _ramp, _sum, _tnoise, _tvor, _val, _xyz)
from ..common import hex_rgb, rgba, smooth
from ..kinds import moth_titan as RIG
from . import _fx_c as FX

ORDER = RIG.BONES
BI = {n: i for i, n in enumerate(ORDER)}
J = RIG.J
NUM, NVM = 31, 12                         # wing mesh resolution (span x chord)


# ------------------------------------------------------------------------------------------- shapes
def body_elems():
    Z = RIG.Z
    E = [("ELLIPSOID", Z((0.0, 0.3, 2.05)), 1.0, (0.6, 0.78, 0.58)),           # thorax
         ("ELLIPSOID", Z((0.0, 0.85, 2.12)), 1.0, (0.46, 0.32, 0.44)),         # collar
         ("ELLIPSOID", Z((0.0, 1.22, 2.02)), 1.0, (0.4, 0.34, 0.38)),          # head
         ("ELLIPSOID", Z((0.0, 1.5, 1.9)), 1.0, (0.2, 0.16, 0.2))]             # face plate
    segs = [(-0.55, 1.98, 0.54, 0.46), (-1.05, 1.9, 0.5, 0.42), (-1.55, 1.8, 0.44, 0.38), (-2.05, 1.7, 0.36, 0.31),
            (-2.5, 1.6, 0.26, 0.23), (-2.85, 1.52, 0.15, 0.14)]
    for y, z, rx_, rz_ in segs:                                                  # abdomen rings
        E.append(("ELLIPSOID", Z((0.0, y, z)), 1.0, (rx_, 0.36, rz_)))
    return E


def skin_segs():
    Z = RIG.Z
    return [(BI["thorax"], Z((0.0, -0.1, 2.05)), Z((0.0, 0.9, 2.1)), 0.65),
            (BI["head"], Z((0.0, 1.0, 2.05)), Z((0.0, 1.6, 1.95)), 0.42),
            (BI["abd1"], Z((0.0, -0.35, 2.0)), Z((0.0, -1.2, 1.88)), 0.5),
            (BI["abd2"], Z((0.0, -1.3, 1.85)), Z((0.0, -2.1, 1.7)), 0.42),
            (BI["abd3"], Z((0.0, -2.15, 1.67)), Z((0.0, -3.0, 1.5)), 0.3)]


def _plane(which, U, V):
    """Wing-plane grid (len U, len V, 2) and chord lengths (len U) for span fractions U x chord fractions V."""
    W = RIG.WINGS[which]
    le = np.array([W["le"](u) for u in U])
    te = np.array([W["te"](u) for u in U])
    XY = le[:, None, :] + (te - le)[:, None, :] * V[None, :, None]
    return XY, np.linalg.norm(te - le, axis=1)


def wing_grid(ws, which, XY, chord, V, side, thorax):
    """numpy twin of RIG.bend over wing-plane points XY (..., 2) with chord fractions V."""
    hinge, sweep, S, th = ws
    S, th = np.asarray(S), np.asarray(th)
    L = RIG.WINGS[which]["L"]
    x, y = XY[..., 0], XY[..., 1]
    xc = np.clip(x, 0.0, L)
    q = xc / L * (RIG.NU - 1)
    i = np.minimum(RIG.NU - 2, np.floor(q).astype(int))
    f = q - i
    px = S[i, 0] * (1.0 - f) + S[i + 1, 0] * f
    pz = S[i, 2] * (1.0 - f) + S[i + 1, 2] * f
    a = th[i] + (th[i + 1] - th[i]) * f
    ex = x - xc
    cam = 0.07 * chord[..., None] * np.sin(np.pi * np.clip(V, 0.0, 1.0)) if chord.ndim < x.ndim else 0.0
    lx = px + ex * np.cos(a) - np.sin(a) * cam
    lz = pz + ex * np.sin(a) + np.cos(a) * cam
    c, s = math.cos(sweep), math.sin(sweep)
    Q = np.stack([(hinge[0] + c * lx - s * y) * side, hinge[1] + s * lx + c * y, hinge[2] + lz], -1)
    R, Jr, Jp = thorax
    return np.asarray(Jp) + (Q - np.asarray(Jr)) @ np.asarray(R).T


# ------------------------------------------------------------------------------------------- shaders
def wing_material(name, base_a, base_b, band, margin, spot_R, spot_c, big_spot, glow="#38f0d0"):
    """Dusty moth wing on the wing's metric UV (x: metres out along the span, y: minus metres behind the leading
    edge) plus point attribute wv (0 leading -> 1 trailing edge): mottled scales, radial veins, wavy ante- and
    postmedial lines, a pale submarginal band, dark margin, scalloped torn edge (dithered alpha), and a ringed
    eye-spot at spot_c (radius spot_R) whose teal ring and iris glow with value node SPOT_GLOW."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    m.use_backface_culling = False
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    X, Y, _ = _xyz(nt, uv.outputs["UV"])
    wv = _attr(nt, "wv")
    L = 1.0
    co = uv.outputs["UV"]
    mott = _tnoise(nt, co, 1.4, 5.0, 0.6)
    fine = _tnoise(nt, co, 9.0, 6.0, 0.65)
    scales = _tnoise(nt, co, 160.0, 2.0, 0.5)
    c = _mix(nt, _maprange(nt, mott, 0.35, 0.65), rgba(base_a), rgba(base_b))
    c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, fine, 0.4, 0.7), 0.35), c, rgba(band))
    # basal darkening and fuzz
    c = _mix(nt, _maprange(nt, X, 0.9, 0.0, 0.0, 0.6), c, rgba("#2a1d14"))
    # radial veins
    ang = _math(nt, "ARCTAN2", Y, _math(nt, "ADD", X, 0.4))
    vein = _lines(nt, _math(nt, "FRACT", _math(nt, "MULTIPLY", ang, 3.2)), 0.025)
    c = _mix(nt, _math(nt, "MULTIPLY", vein, 0.45), c, rgba("#1f150e"))
    # wavy cross-lines (antemedial, postmedial): dark line with a pale echo outside
    wig = _math(nt, "MULTIPLY", _math(nt, "SINE", _math(nt, "MULTIPLY", Y, 4.5)), 0.12)
    for x0, k in ((spot_c[0] - spot_R * 2.4, 0.7), (spot_c[0] + spot_R * 2.2, 1.0)):
        d = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "ADD", X, wig), x0))
        c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, d, 0.05, 0.0), k), c, rgba("#24170f"))
        d2 = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "ADD", X, wig), x0 + 0.1))
        c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, d2, 0.04, 0.0), 0.6 * k), c, rgba("#e8d2a6"))
    # submarginal pale band and dark margin along the trailing edge
    c = _mix(nt, _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _maprange(nt, wv, 0.74, 0.8),
                                             _maprange(nt, wv, 0.86, 0.8)), 0.8), c, rgba("#d9b48a"))
    c = _mix(nt, _maprange(nt, wv, 0.86, 0.95), c, rgba(margin))
    # eye-spot rings
    dx = _math(nt, "SUBTRACT", X, spot_c[0])
    dy = _math(nt, "SUBTRACT", Y, spot_c[1])
    r = _math(nt, "DIVIDE", _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", dx, dx), _math(nt, "MULTIPLY", dy, dy))),
              spot_R)
    r = _math(nt, "ADD", r, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", fine, 0.5), 0.08))
    ring = lambda a, b: _math(nt, "MULTIPLY", _maprange(nt, r, a - 0.03, a + 0.03), _maprange(nt, r, b + 0.03, b - 0.03))  # noqa: E731
    halo = ring(0.8, 1.0)
    teal = ring(0.62, 0.8)
    black = ring(0.5, 0.62)
    iris = ring(0.18, 0.5)
    pupil = _maprange(nt, r, 0.2, 0.15)
    hx = _math(nt, "SUBTRACT", dx, -0.12 * spot_R)
    hy = _math(nt, "SUBTRACT", dy, 0.1 * spot_R)
    hl = _math(nt, "MULTIPLY", _maprange(nt, _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", hx, hx),
                                                                     _math(nt, "MULTIPLY", hy, hy))),
                                         0.13 * spot_R, 0.08 * spot_R), _maprange(nt, r, 0.32, 0.25))
    if big_spot:
        c = _mix(nt, _math(nt, "MULTIPLY", halo, 0.85), c, rgba("#e6c896"))
        c = _mix(nt, teal, c, rgba("#1f8f8a"))
        c = _mix(nt, black, c, rgba("#0b0a0c"))
        irc = _mix(nt, _maprange(nt, r, 0.18, 0.5), rgba("#ffd24a"), rgba("#d86a1a"))
        c = _mix(nt, iris, c, irc)
        c = _mix(nt, pupil, c, rgba("#0a1022"))
        c = _mix(nt, hl, c, rgba("#f4f2ea"))
        em = _sum(nt, (teal, 1.0), (iris, 0.55), (hl, 0.6))
    else:                                                       # forewing: a small clear window ringed dark
        c = _mix(nt, _math(nt, "ADD", black, teal), c, rgba("#1a120c"))
        c = _mix(nt, _maprange(nt, r, 0.55, 0.45), c, rgba("#efe2bf"))
        em = _math(nt, "MULTIPLY", _maprange(nt, r, 0.55, 0.45), 0.35)
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(_math(nt, "MULTIPLY", em, _val(nt, "SPOT_GLOW", 1.0)), bsdf.inputs["Emission Strength"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", scales, 0.2), 0.58), bsdf.inputs["Roughness"])
    bsdf.inputs["Sheen Weight"].default_value = 0.12
    bsdf.inputs["Sheen Roughness"].default_value = 0.4
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.7, 0.45)
    bsdf.inputs["Subsurface Scale"].default_value = 0.03
    bsdf.inputs["Coat Weight"].default_value = 0.1
    bsdf.inputs["Coat Roughness"].default_value = 0.3
    nt.links.new(_bump(nt, _sum(nt, (scales, 0.5), (vein, 0.6), (fine, 0.3)), 0.3, 0.004), bsdf.inputs["Normal"])
    # scalloped, torn trailing edge
    sc = _math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "SINE", _math(nt, "MULTIPLY", _math(nt, "ADD", X, Y), 9.0)), 1.0), 0.01)
    tear = _math(nt, "MULTIPLY", _maprange(nt, _tnoise(nt, co, 3.0, 3.0), 0.62, 0.72), 0.07)
    edge = _math(nt, "SUBTRACT", 0.985, _math(nt, "ADD", sc, tear))
    nt.links.new(_math(nt, "LESS_THAN", wv, edge), bsdf.inputs["Alpha"])
    return m


def compound_eye_material(name, glow="#ff7a2a"):
    """Faceted compound eye on a unit sphere: hex-ish facets (Voronoi cells) each with its own lens glint,
    a deep iridescent base, wet clear coat, subsurface, and a teal inner glow (EYE_GLOW)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    cells = nt.nodes.new("ShaderNodeTexVoronoi")
    cells.inputs["Scale"].default_value = 26.0
    nt.links.new(co, cells.inputs["Vector"])
    edge = _tvor(nt, co, 26.0, "DISTANCE_TO_EDGE")
    facet = _maprange(nt, edge, 0.0, 0.05)
    var = _xyz(nt, cells.outputs["Color"])[0]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    fres = lw.outputs["Facing"]
    c = _mix(nt, _math(nt, "MULTIPLY", var, 0.6), rgba("#0a0806"), rgba("#3a2a1a"))
    c = _mix(nt, _math(nt, "MULTIPLY", fres, 0.6), c, rgba("#3a2a4a"))
    c = _mix(nt, _math(nt, "SUBTRACT", 1.0, facet), c, rgba("#030405"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    bsdf.inputs["Subsurface Weight"].default_value = 0.3
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.5, 0.3)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", facet, _math(nt, "ADD", _math(nt, "MULTIPLY", var, 0.8), 0.4)),
               _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", fres, 0.7)))
    nt.links.new(_math(nt, "MULTIPLY", em, _val(nt, "EYE_GLOW", 2.0)), bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, facet, 0.6, 0.01), bsdf.inputs["Normal"])
    return m


def card_mesh(name, n, rows, mat, col, parent, seed=0):
    """n ribbon cards of `rows` x 2 verts (point attributes tv along the card, rs per card) for fur_material."""
    faces = []
    base = (np.arange(n) * rows * 2)[:, None]
    for k in range(rows - 1):
        a = base + 2 * k
        faces.append(np.concatenate([a, a + 1, a + 3, a + 2], axis=1))
    faces = np.concatenate(faces, 0)
    me = bpy.data.meshes.new(name)
    me.vertices.add(n * rows * 2)
    me.loops.add(len(faces) * 4)
    me.polygons.add(len(faces))
    me.loops.foreach_set("vertex_index", faces.ravel().astype(np.int32))
    me.polygons.foreach_set("loop_start", np.arange(0, len(faces) * 4, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, dtype=np.int32))
    q = np.linspace(0.0, 1.0, rows)
    rng = np.random.default_rng(seed)
    for nm, val in (("tv", np.repeat(np.tile(q, n), 2)), ("rs", np.repeat(rng.random(n), rows * 2))):
        at = me.attributes.new(nm, "FLOAT", "POINT")
        at.data.foreach_set("value", val.astype(np.float32))
    me.materials.append(mat)
    me.update(calc_edges=True)
    me.shade_smooth()
    return _link(bpy.data.objects.new(name, me), col, parent)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class MothTitan(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = entry.get("id", "moth_titan")
        rng = random.Random(int(entry.get("seed", 41)))
        self.pid, self.s = pid, float(entry.get("scale", 1.0))
        pos = entry.get("pos") or [0, 0, 0]
        self.ground = float(pos[2])
        self.on_water = water_z is not None and self.ground < water_z + 0.05
        self.floor = water_z if self.on_water else self.ground
        # ---- materials
        self.m_skin = FX.hide_skin_material("%s_skin" % pid, base="#5a4632", tint="#7a6248", crack="#3cf0c8",
                                            crack_node="MOTH_VEIN", coat=0.35, crack_k=0.0, pores=50.0)
        self.m_fur = FX.fur_material("%s_fur" % pid, ((0.0, "#3a281c"), (0.35, "#7a5a3c"), (0.75, "#c09a6c"),
                                                       (1.0, "#e6d2a8")), dirt="#5a3a24", sheen=0.6, sss=0.35, rough=0.62)
        self.m_collar = FX.fur_material("%s_collar" % pid, ((0.0, "#3a2016"), (0.4, "#7a3a20"), (0.8, "#b8642e"),
                                                             (1.0, "#e0a060")), dirt="#4a2a1a", sheen=0.9, sss=0.35)
        self.m_fringe = FX.fur_material("%s_fringe" % pid, ((0.0, "#2a1e16"), (0.5, "#6a5240"), (1.0, "#a08a6c")),
                                        dirt="#3a2a1e", sheen=0.5, sss=0.2, rough=0.6)
        self.m_barb = FX.fur_material("%s_barb" % pid, ((0.0, "#5a3a22"), (0.5, "#9a7044"), (1.0, "#d8b07a")),
                                      dirt="#3a2a1a", sheen=0.7, sss=0.4, rough=0.55,
                                      glow=("#3cf0c8", "ANT_GLOW", 0.25))
        self.m_chitin = FX.keratin_material("%s_chitin" % pid, ((0.0, "#2a1c14"), (0.5, "#4a3424"), (1.0, "#1a120c")),
                                            rings=4.0)
        sf, sh = RIG.SPOT["fore"], RIG.SPOT["hind"]
        self.m_fore = wing_material("%s_forewing" % pid, "#4e3420", "#7a5434", "#2a1a10", "#24180f", sf[2],
                                    (sf[0], sf[1]), False)
        self.m_hind = wing_material("%s_hindwing" % pid, "#8a4a2e", "#b07040", "#4a2418", "#2a1814", sh[2],
                                    (sh[0], sh[1]), True)
        self.m_eye = compound_eye_material("%s_eye" % pid)
        # ---- body
        me = FX.metaball_mesh("%s_body" % pid, body_elems(), res=0.035)
        self.rest = FX.verts_of(me)
        self.idx, self.w = FX.skin_weights(self.rest, skin_segs(), len(ORDER))
        self.body = FX.mesh_obj("%s_body" % pid, me, [self.m_skin], col, self.root)
        sub = self.body.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 0, 1
        self._build_fur(pid, rng, col, me)
        self._build_wings(pid, rng, col)
        self._build_head(pid, rng, col)
        self._build_legs(pid, col)
        self._build_lights(pid, col)
        self._build_fx(pid, rng, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    # ------------------------------------------------------------------------------------------- build
    def _build_fur(self, pid, rng, col, me):
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        P, N = FX.sample_surface(me, 22000, rng, lambda P, N: P[:, 1] < 1.45)
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        n = len(P)
        L = np.full(n, 0.16)
        thor = (y > -0.45) & (y < 1.0)
        L = np.where(thor, 0.34, L)
        collar = (y > 0.6) & (y < 1.05) & (z > 1.85)
        L = np.where(collar, 0.42, L)
        L = np.where((y > 1.0), 0.14, L)
        ab = y < -0.45
        band = (np.sin((y + 0.55) / 0.5 * math.pi) > 0.3)
        L = np.where(ab, np.where(band, 0.2, 0.13), L)
        L = np.where(ab & (y < -2.6), 0.24, L)                                  # anal tuft
        L = L * nprng.uniform(0.75, 1.25, n) * (0.9 + 0.2 * np.sin(x * 9.0) * np.sin(y * 7.0 + 1.0))
        comb = np.tile((0.0, -0.7, 0.0), (n, 1))
        comb[collar] = (0.0, -0.4, 0.3)
        D = _unit(N * 0.75 + comb + nprng.normal(0.0, 0.18, (n, 3)))
        W = nprng.uniform(0.035, 0.05, n)
        idx, w = FX.skin_weights(P, skin_segs(), len(ORDER))
        lags = [0.0, 0.02, 0.04, 0.06, 0.08]
        sel = collar | (ab & band)
        self.fur = FX.Fur("%s_fur" % pid, P[~sel], N[~sel], D[~sel], L[~sel], W[~sel], idx[~sel], w[~sel], self.m_fur,
                          col, self.root, rows=4, curl=0.25, lags=lags[:4], seed=rng.randrange(1 << 30))
        self.collar = FX.Fur("%s_collar" % pid, P[sel], N[sel], D[sel], L[sel], W[sel] * 1.15, idx[sel], w[sel],
                             self.m_collar, col, self.root, rows=5, curl=0.3, lags=lags, seed=rng.randrange(1 << 30))

    def _build_wings(self, pid, rng, col):
        self.wing_obs = []
        self.U = np.linspace(0.0, 1.0, NUM)
        self.V = np.linspace(0.0, 1.0, NVM)
        self.XY = {}
        for which, mat in (("fore", self.m_fore), ("hind", self.m_hind)):
            XY, ch = _plane(which, self.U, self.V)
            self.XY[which] = (XY, ch)
            for side in (1.0, -1.0):
                verts = [(0.0, 0.0, 0.0)] * (NUM * NVM)
                faces = []
                for i in range(NUM - 1):
                    for j in range(NVM - 1):
                        a = i * NVM + j
                        f = (a, a + NVM, a + NVM + 1, a + 1) if side > 0 else (a, a + 1, a + NVM + 1, a + NVM)
                        faces.append(f)
                me = bpy.data.meshes.new("%s_wing_%s_%s" % (pid, which, "l" if side > 0 else "r"))
                me.from_pydata(verts, [], faces)
                uvl = me.uv_layers.new(name="UVMap")
                uvs = []
                for poly in me.polygons:
                    for li in poly.loop_indices:
                        vi = me.loops[li].vertex_index
                        i, j = divmod(vi, NVM)
                        uvs.append((XY[i, j, 0], XY[i, j, 1]))
                uvl.data.foreach_set("uv", np.asarray(uvs, dtype=np.float32).ravel())
                at = me.attributes.new("wv", "FLOAT", "POINT")
                at.data.foreach_set("value", np.tile(self.V, NUM).astype(np.float32))
                me.materials.append(mat)
                me.shade_smooth()
                ob = _link(bpy.data.objects.new(me.name, me), col, self.root)
                self.wing_obs.append((ob, which, side))
        # fur fringe along every trailing edge and round the tip
        self.fr_u = {}
        n_tot = 0
        for which in ("fore", "hind"):
            u = np.linspace(0.02, 1.0, 230 if which == "fore" else 190)
            self.fr_u[which] = u
            n_tot += 2 * len(u)
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        self.fr_len = nprng.uniform(0.07, 0.15, n_tot) * (1.0 + 0.4 * nprng.random(n_tot) ** 6)
        self.fringe = card_mesh("%s_fringe" % pid, n_tot, 3, self.m_fringe, col, self.root, seed=rng.randrange(1 << 30))

    def _build_head(self, pid, rng, col):
        self.eyes = []
        bm_sphere = bpy.data.meshes.new("%s_eye_mesh" % pid)
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=1.0)
        bm.to_mesh(bm_sphere)
        bm.free()
        bm_sphere.materials.append(self.m_eye)
        bm_sphere.shade_smooth()
        for sg in (1.0, -1.0):
            ob = _link(bpy.data.objects.new("%s_eye_%s" % (pid, "l" if sg > 0 else "r"), bm_sphere), col, self.root)
            c = (sg * RIG.EYE[0], RIG.EYE[1], RIG.EYE[2])
            L = Matrix.Translation(c) @ Matrix.Diagonal((0.25, 0.27, 0.29, 1.0))
            self.eyes.append((ob, L))
        # antennae: shafts + barb cards
        self.ant = _Tubes("%s_antenna" % pid, [np.linspace(0.035, 0.012, 9)] * 2, 8, self.m_chitin, col, self.root)
        self.n_st = 36
        self.barbs = card_mesh("%s_barbs" % pid, 2 * self.n_st * 2, 3, self.m_barb, col, self.root,
                               seed=rng.randrange(1 << 30))
        q = np.linspace(0.0, 1.0, self.n_st)
        self.barb_len = 0.05 + 0.4 * np.sin(np.pi * np.minimum(1.0, q * 1.25)) ** 0.8 * (1.0 - 0.75 * q)
        # proboscis: a tight coil under the face
        pts = []
        for k in range(40):
            a = k / 39 * 2.6 * 2 * math.pi
            r = 0.14 * (1.0 - 0.8 * k / 39)
            pts.append(RIG.Z((0.0, 1.58 + r * math.sin(a), 1.63 + r * math.cos(a))))
        self.prob_pts = np.array(pts)
        self.prob = _Tubes("%s_proboscis" % pid, [np.linspace(0.03, 0.012, 39)], 8, self.m_chitin, col, self.root)
        # palps: two furry stubs either side of the coil
        self.palps = []

    def _build_legs(self, pid, col):
        radii = [np.concatenate([np.linspace(0.12, 0.095, 3), np.linspace(0.085, 0.06, 3), np.linspace(0.045, 0.025, 3)])] * 6
        self.legs = _Tubes("%s_legs" % pid, radii, 8, self.m_chitin, col, self.root)
        # leg hair: a few spiky cards on each femur / tibia
        self.leg_hair = card_mesh("%s_leg_hair" % pid, 6 * 24, 2, self.m_fur, col, self.root)

    def _build_lights(self, pid, col):
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 6.0, 0.0
        rl.color = hex_rgb("#bcd4ff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (1.5, -7.5, 7.5)
        self.rim.rotation_euler = (Vector((0.0, 0.0, 2.2)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        el = bpy.data.lights.new("%s_eye_light" % pid, "POINT")
        el.color, el.energy, el.shadow_soft_size, el.volume_factor = hex_rgb("#ff8a3a"), 0.0, 0.1, 0.25
        self.eye_light = _link(bpy.data.objects.new("%s_eye_light" % pid, el), col, self.root)
        self.spot_lights = []
        for sg in (1.0, -1.0):
            sl = bpy.data.lights.new("%s_spot_light_%d" % (pid, int(sg)), "POINT")
            sl.color, sl.energy, sl.shadow_soft_size, sl.volume_factor = hex_rgb("#38f0d0"), 0.0, 0.4, 0.3
            self.spot_lights.append(_link(bpy.data.objects.new(sl.name, sl), col, self.root))

    def _build_fx(self, pid, rng, col):
        e, s = self.e, self.s
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        from ..centerpiece import _fx_material, _ripple_mask
        # ---- scale dust shed from the wings
        motes = []
        for t0 in np.arange(-1.0, 14.0, 0.02):
            b = RIG.beats(e, t0)
            do = abs(RIG.open_env(e, t0 + 0.05) - RIG.open_env(e, t0)) / 0.05
            act = 0.08 + 0.7 * b["fly"] + 0.25 * min(2.0, do)
            if nprng.random() > act:
                continue
            P = RIG.pose(e, t0)
            P1 = RIG.pose(e, t0 - 0.04)
            which = "fore" if nprng.random() < 0.6 else "hind"
            sd = 1.0 if nprng.random() < 0.5 else -1.0
            u = nprng.uniform(0.25, 1.0)
            dv = nprng.uniform(0.0, 1.0)
            p0 = pieces.to_world(P, RIG.wing_point(P["wings"][which], which, u, dv, sd, P["bones"]))
            p1 = pieces.to_world(P1, RIG.wing_point(P1["wings"][which], which, u, dv, sd, P1["bones"]))
            v = (np.array(p0) - np.array(p1)) / 0.04 * 0.22 + nprng.normal(0.0, 0.18, 3) * s
            motes.append((t0, np.array(p0), v, nprng.uniform(0.008, 0.022) * s, nprng.uniform(3.0, 5.0),
                          nprng.uniform(0, 6.283)))
            if len(motes) >= 700:
                break
        self.motes = motes
        self.m_dust = FX.solid_fx_material("%s_dust" % pid, "#e8d6a8", rough=0.5, emit="#ffe2a8", emit_k=1.2,
                                           sparkle=2.0)
        self.dust = FX.Blobs("%s_motes" % pid, max(1, len(motes)), self.m_dust, col, None, sub=1,
                             seed=rng.randrange(1 << 30))
        # ---- downdraft on the perch / water: at touchdown, launch and every low downstroke
        wz = self.floor
        if self.on_water:
            self.m_deb = FX.solid_fx_material("%s_spray" % pid, "#dcecf6", rough=0.05, coat=1.0)
            ring_m = _fx_material("%s_ripple" % pid, "#6d8296", 0.03, _ripple_mask)
            self.m_cloud = FX.puff_material("%s_mist" % pid, "#dfeaf2", dens=0.4)
        else:
            self.m_deb = FX.solid_fx_material("%s_grit" % pid, "#5a5048", rough=0.9)
            ring_m = _fx_material("%s_dustring" % pid, "#8a7d6c", 0.9, FX.powder_ring_mask)
            self.m_cloud = FX.puff_material("%s_dust_puff" % pid, "#a09484", dens=0.5)
        ev = []
        td, ln = RIG.touchdown(e), RIG.launch(e)
        if td is not None:
            ev.append((td, 1.0))
        if ln is not None:
            ev.append((ln, 1.3))
        for k in range(int(14.0 * RIG.FLAP_HZ) + 2):
            tdn = (k + 0.5) / RIG.FLAP_HZ
            if RIG.fly_env(e, tdn) < 0.6:
                continue
            P = RIG.pose(e, tdn)
            h = P["loc"][2] - wz
            if 0.0 < h < 7.0 * s:
                ev.append((tdn, 0.55 * (1.0 - h / (7.0 * s)) + 0.2))
        ev.sort()
        self.ring_events, clouds, specs = [], [], []
        rmax = float(e.get("perch_r", 4.0)) * s
        for te, mag in ev:
            P = RIG.pose(e, te)
            c = np.array(P["loc"], float)
            c[2] = wz
            self.ring_events.append((te, c[:2], mag, rmax))
            for j in range(int(6 * mag) + 2):
                a = 2 * math.pi * j / (int(6 * mag) + 2) + nprng.uniform(-0.3, 0.3)
                rr = nprng.uniform(0.4, 1.4) * s
                clouds.append((te + 0.03 * j, 1.8, c + np.array((math.cos(a) * rr, math.sin(a) * rr, 0.1 * s)),
                               np.array((math.cos(a), math.sin(a), 0.15)) * 1.6 * s * mag, 0.12 * s, 0.7 * s * mag))
            for _ in range(int(10 * mag)):
                a = nprng.uniform(0, 2 * math.pi)
                vh = nprng.uniform(0.8, 2.6) * mag
                v = np.array((math.cos(a) * vh, math.sin(a) * vh, nprng.uniform(0.6, 2.0) * mag)) * math.sqrt(s)
                r0 = nprng.uniform(0.6, 1.6) * s
                specs.append((te + nprng.uniform(0.0, 0.08), c + np.array((math.cos(a) * r0, math.sin(a) * r0, 0.03)),
                              v, nprng.uniform(0.01, 0.025) * s))
        self.debris = FX.Ballistic(specs, wz, rest=not self.on_water, life=1.5) if specs else None
        self.deb = FX.Blobs("%s_grit" % pid, max(1, len(specs)), self.m_deb, col, None, sub=1, squash=(1.0, 0.9, 0.7),
                            seed=rng.randrange(1 << 30))
        self.cloud_specs = clouds
        self.clouds = FX.Blobs("%s_puffs" % pid, max(1, len(clouds)), self.m_cloud, col, None, sub=2,
                               seed=rng.randrange(1 << 30))
        self.rings = [FX.annulus("%s_ring%d" % (pid, k), 0.5, 96, 4, ring_m, col) for k in range(max(2, len(ev)))]

    # ------------------------------------------------------------------------------------------- update
    def place(self, t):
        P = RIG.pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        self.last_t = t
        P = self.place(t)
        if cam_pos is None:
            return P
        b = P["beats"]
        R, Jr, Jp = FX.bone_arrays(P["bones"], ORDER)
        FX._set_co(self.body, FX.lbs(self.rest, self.idx, self.w, R, Jr, Jp))
        pose_fn = lambda tt: RIG.pose(self.e, tt)                     # noqa: E731
        self.fur.update(t, pose_fn, ORDER, self.s, wind=0.03, gravity=0.1)
        self.collar.update(t, pose_fn, ORDER, self.s, wind=0.05, gravity=0.15)
        self._update_wings(t, P)
        self._update_head(t, P)
        self._update_legs(t, P)
        self._update_glow(t, P, b)
        self._update_fx(t, P, b)
        return P

    def _grids(self, P):
        out = {}
        th = P["bones"]["thorax"]
        for which in ("fore", "hind"):
            XY, ch = self.XY[which]
            for side in (1.0, -1.0):
                out[(which, side)] = wing_grid(P["wings"][which], which, XY, ch, self.V, side, th)
        return out

    def _update_wings(self, t, P):
        G = self._grids(P)
        for ob, which, side in self.wing_obs:
            FX._set_co(ob, G[(which, side)].reshape(-1, 3))
        self.G = G
        # fringe: rooted on the trailing edge, pointing out of the wing plane's edge, dragged by the stroke
        P1 = RIG.pose(self.e, t - 0.07)
        A, c = FX.root_delta(P, P1, self.s)
        th, th1 = P["bones"]["thorax"], P1["bones"]["thorax"]
        cards = []
        k0 = 0
        for which in ("fore", "hind"):
            u = self.fr_u[which]
            V = np.array([0.93, 1.0])
            XY, ch = _plane(which, u, V)
            for side in (1.0, -1.0):
                g = wing_grid(P["wings"][which], which, XY, ch, V, side, th)
                g1 = wing_grid(P1["wings"][which], which, XY[:, 1:], ch, V[1:], side, th1)[:, 0] @ A.T + c
                root, inner = g[:, 1], g[:, 0]
                out = _unit(root - inner)
                tan = np.gradient(root, axis=0)
                tan = _unit(tan)
                drag = g1 - root
                L = self.fr_len[k0:k0 + len(u)][:, None]
                k0 += len(u)
                d1 = _unit(out + 0.6 * drag / np.maximum(L, 1e-3) * 0.15)
                d2 = _unit(out + 2.0 * drag / np.maximum(L, 1e-3) * 0.15 + np.array((0.0, 0.0, -0.3)))
                q0 = root - out * 0.02
                q1 = q0 + d1 * L * 0.5
                q2 = q1 + d2 * L * 0.5
                Q = np.stack([q0, q1, q2], 1)                                     # (n, 3, 3)
                wdt = np.array([0.075, 0.05, 0.012])[None, :, None]
                cards.append(np.stack([Q - tan[:, None, :] * wdt * 0.5, Q + tan[:, None, :] * wdt * 0.5], 2))
        FX._set_co(self.fringe, np.concatenate(cards, 0).reshape(-1, 3))

    def _update_head(self, t, P):
        hd = P["bones"]["head"]
        for ob, L in self.eyes:
            ob.matrix_basis = FX.rigid_matrix(hd, L)
        a_l, a_r = P["antennae"]
        P1 = RIG.pose(self.e, t - 0.08)
        A, c = FX.root_delta(P, P1, self.s)
        shafts, cards = [], []
        q = np.linspace(0.0, 1.0, self.n_st)
        for k, (pts, pts1) in enumerate(((a_l, P1["antennae"][0]), (a_r, P1["antennae"][1]))):
            S = np.asarray(pts)
            shafts.append(S)
            S1 = np.asarray(pts1) @ A.T + c
            x = q * (len(S) - 1)
            i = np.minimum(len(S) - 2, np.floor(x).astype(int))
            f = (x - i)[:, None]
            p = S[i] * (1 - f) + S[i + 1] * f
            p1 = S1[i] * (1 - f) + S1[i + 1] * f
            tan = _unit(S[i + 1] - S[i])
            side = _unit(np.cross(tan, np.array((0.0, 0.0, 1.0))))
            up = _unit(np.cross(side, tan))
            drag = p1 - p
            L = self.barb_len[:, None]
            for sg in (1.0, -1.0):
                d = _unit(side * sg * 0.9 + tan * 0.45 - up * 0.25 + drag * 1.5)
                q0 = p
                q1 = p + d * L * 0.55
                d2 = _unit(d + tan * 0.3 - up * 0.2 + drag * 2.0)
                q2 = q1 + d2 * L * 0.45
                Q = np.stack([q0, q1, q2], 1)
                wdt = np.array([0.05, 0.04, 0.012])[None, :, None] * (1.0 - 0.6 * q)[:, None, None]
                cards.append(np.stack([Q - tan[:, None, :] * wdt * 0.5, Q + tan[:, None, :] * wdt * 0.5], 2))
        self.ant.set(shafts)
        FX._set_co(self.barbs, np.concatenate(cards, 0).reshape(-1, 3))
        R, Jr, Jp = hd
        pr = np.asarray(Jp) + (self.prob_pts - np.asarray(Jr)) @ np.asarray(R).T
        self.prob.set([pr])

    def _update_legs(self, t, P):
        curves, hairs = [], []
        for nm in ("l1", "l2", "l3", "r1", "r2", "r3"):
            H, K, A, F = [np.asarray(v) for v in P["legs"][nm]]
            seg = []
            for a, b in ((H, K), (K, A), (A, F)):
                for u in (0.0, 1 / 3, 2 / 3):
                    seg.append(a + (b - a) * u)
            seg.append(F)
            C = np.array(seg)
            curves.append(C)
            # stiff bristles along the femur and tibia, pointing down-and-out
            u = np.linspace(0.1, 0.9, 12)
            for a, b in ((H, K), (K, A)):
                base = a[None, :] + (b - a)[None, :] * u[:, None]
                tan = _unit(np.repeat((b - a)[None, :], len(u), 0))
                out = _unit(np.cross(tan, np.array((0.0, 0.0, 1.0))) * np.sign(H[0] + 1e-6) + np.array((0.0, 0.0, -0.6)))
                d = _unit(out + tan * 0.6)
                tip = base + d * 0.24
                hairs.append(np.stack([np.stack([base - tan * 0.03, base + tan * 0.03], 1),
                                       np.stack([tip - tan * 0.006, tip + tan * 0.006], 1)], 1))
        self.legs.set(curves)
        FX._set_co(self.leg_hair, np.concatenate(hairs, 0).reshape(-1, 3))

    def _update_glow(self, t, P, b):
        s = self.s
        vis = b["visible"]
        o = max(0.0, min(1.3, b["open"]))
        show = max(0.0, b["show"])
        pulse = 0.85 + 0.15 * math.sin(2 * math.pi * 0.6 * t)
        spot = (0.25 + 1.6 * show + 0.5 * b["fly"]) * pulse
        FX.knob(self.knob_mats, "SPOT_GLOW", 1.0 * spot)
        FX.knob(self.knob_mats, "EYE_GLOW", (0.07 + 0.08 * show) * (0.6 + 0.4 * vis))
        FX.knob(self.knob_mats, "ANT_GLOW", 0.6 * show)
        hd = P["bones"]["head"]
        self.eye_light.location = RIG.apply(hd, RIG.Z((0.0, 2.3, 2.1)))
        self.eye_light.data.energy = 4.0 * s * s * (0.6 + 0.4 * vis)
        for sg, lt in zip((1.0, -1.0), self.spot_lights):
            p = RIG.spot_point(P["wings"]["hind"], "hind", sg, P["bones"])
            lt.location = (p[0], p[1], p[2] + 0.35)
            lt.data.energy = 40.0 * s * s * spot * min(1.0, o)
            lt.hide_render = bool(o < 0.15)
        self.rim.data.energy = 2200.0 * s * s * smooth(vis)

    def _update_fx(self, t, P, b):
        s = self.s
        if self.motes:
            C, r, a = [], [], []
            for t0, o, v, r0, life, ph in self.motes:
                tau = t - t0
                if tau <= 0.0 or tau >= life:
                    C.append(o - np.array((0.0, 0.0, 80.0)))
                    r.append(0.001)
                    a.append(0.0)
                    continue
                dr = 0.7 * (1.0 - math.exp(-tau / 0.7))
                tb = 0.25 * s * np.array((math.sin(1.3 * tau + ph), math.cos(1.1 * tau + 2 * ph), 0.3 * math.sin(0.9 * tau + ph)))
                p = o + v * dr + np.array((0.0, 0.0, -0.1 * tau * s)) + tb * min(1.0, tau)
                p[2] = max(p[2], self.floor + 0.02)
                C.append(p)
                r.append(r0)
                a.append(smooth(tau / 0.08) * (1.0 - tau / life) ** 1.2)
            self.dust.set(np.array(C), np.array(r), np.array(a))
        if self.debris is not None:
            p, r, a, st = self.debris.at(t)
            self.deb.set(p, r, a, st)
        C, r, a = [], [], []
        for t0, life, o, v, r0, r1 in self.cloud_specs:
            tau = t - t0
            if tau <= 0.0 or tau >= life:
                C.append(o - np.array((0.0, 0.0, 80.0)))
                r.append(0.001)
                a.append(0.0)
                continue
            dr = 1.0 - math.exp(-tau / 0.5)
            C.append(o + v * 0.5 * dr + np.array((0.0, 0.0, 0.12 * tau)))
            r.append(r0 + (r1 - r0) * dr)
            a.append(smooth(tau / 0.1) * (1.0 - tau / life) ** 1.6 * (0.5 if not self.on_water else 0.35))
        if C:
            self.clouds.set(np.array(C), np.array(r), np.array(a))
        for k, ring in enumerate(self.rings):
            if k < len(self.ring_events):
                te, xy, mag, rmax = self.ring_events[k]
                tau = t - te
                ok = 0.0 < tau < 2.2
                Rr = min(rmax, (0.6 + 3.0 * max(0.0, tau) ** 0.6) * s * mag)
                FX.put_ring(ring, xy, self.floor + 0.015, Rr, (1.0 - tau / 2.2) ** 1.5 * 0.8 if ok else 0.0)
            else:
                ring.hide_render = True


BUILDER = MothTitan
