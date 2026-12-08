"""Builder B's shared monster parts (Blender side). A leading underscore keeps centerpiece._load_monsters from
treating it as a monster. Everything reuses scenekit.centerpiece helpers rather than copying them.

  creature_skin(...)   layered wet hide: mottling, chromatophores, pores, folds, subsurface, coat, photophores
  carapace_material()  armoured chitin plates: layered lacquer, scratches, worn edges, clear coat
  glow_material()      a plain emissive accent driven by one knob
  VTubes               tapered tubes framed by a supplied ventral vector (suckers / spots know their side)
  Cups                 many small instanced cups (suckers) re-placed every frame
  Shells               many small rigid parts (plates, spikes) re-placed every frame from per-part frames
  SurfaceFX            water (foam, crossings, ripples, spray) or ground (pit, rubble, cracks, dust, debris)
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from ..centerpiece import (_attr, _bump, _drop_mask, _foam_mask, _fx_material, _link, _new_mat, _ramp,
                           _ripple_mask, _set_co, _sum, _tnoise, _tvor, _lines, _val, _xyz, _vec)
from ..common import hex_rgb, rgba
from ..materials import _maprange, _math, _mix


# ------------------------------------------------------------------------------------------------ shaders
def creature_skin(name, light="#c2675a", mid="#7a2434", dark="#2a0b18", belly="#e6b9a0", chroma="#3b0710",
                  glow="#4dfff0", glow_node="PHOTO_GLOW", belly_axis="Z", belly_lo=0.4, belly_hi=-0.6,
                  sss_col=(1.0, 0.35, 0.3), dot_scale=9.0, wet=0.7, use_side=False):
    """Wet cephalopod / eel hide in object space, six layers: big mottled blotches, mid noise, chromatophore
    dots that cluster in patches, fine pores, sagging folds, a pale belly (by height or, for tubes, by the
    "side" attribute) and photophore spots that glow in travelling pulses (glow_node strength, PHOTO_T time).
    Subsurface for thick flesh, clear coat for the wet film."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    g, gt = _val(nt, glow_node), _val(nt, "PHOTO_T")
    mott = _maprange(nt, _tnoise(nt, co, 0.7, 4.0, 0.55), 0.42, 0.66)
    med = _tnoise(nt, co, 3.0, 6.0, 0.6)
    chrom_gate = _maprange(nt, _tnoise(nt, co, 1.6, 3.0), 0.45, 0.6)
    chrom = _math(nt, "MULTIPLY", _maprange(nt, _tvor(nt, co, dot_scale), 0.0, 0.22, 1.0, 0.0), chrom_gate)
    pores = _maprange(nt, _tvor(nt, co, 38.0), 0.0, 0.2, 1.0, 0.0)
    fm = nt.nodes.new("ShaderNodeMapping")
    fm.inputs["Scale"].default_value = (1.2, 1.2, 6.0)
    nt.links.new(co, fm.inputs["Vector"])
    folds = _tnoise(nt, fm.outputs["Vector"], 1.4, 3.0, 0.5)
    if use_side:
        side = _attr(nt, "side")
        bel = _maprange(nt, side, 0.2, 0.85)
    else:
        ax = {"X": X, "Y": Y, "Z": Z}[belly_axis]
        bel = _maprange(nt, ax, belly_lo, belly_hi)
    veins = _math(nt, "MULTIPLY", _lines(nt, _tnoise(nt, co, 1.7, 7.0, 0.62), 0.016),
                  _maprange(nt, _tnoise(nt, co, 0.8, 3.0), 0.5, 0.64))
    c = _mix(nt, mott, rgba(light), rgba(mid))
    c = _mix(nt, _math(nt, "MULTIPLY", med, 0.35), c, rgba(dark))
    c = _mix(nt, _math(nt, "MULTIPLY", _maprange(nt, folds, 0.35, 0.65), 0.3), c, rgba(dark))
    c = _mix(nt, _math(nt, "MULTIPLY", chrom, 0.85), c, rgba(chroma))
    c = _mix(nt, _math(nt, "MULTIPLY", bel, 0.75), c, rgba(belly))
    c = _mix(nt, _math(nt, "MULTIPLY", veins, 0.4), c, rgba("#4a3a6a"))
    c = _mix(nt, _math(nt, "MULTIPLY", pores, 0.35), c, rgba(dark))
    nt.links.new(c, bsdf.inputs["Base Color"])
    rough = _sum(nt, (pores, 0.15), (med, 0.18), (chrom, 0.08), (bel, 0.06))
    nt.links.new(_math(nt, "ADD", rough, 0.22, clamp=True), bsdf.inputs["Roughness"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", mott, -0.25), wet, clamp=True), bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    bsdf.inputs["Subsurface Weight"].default_value = 0.28
    bsdf.inputs["Subsurface Radius"].default_value = sss_col
    bsdf.inputs["Subsurface Scale"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    h = _sum(nt, (med, 0.45), (mott, 0.25), (folds, 0.7), (pores, -0.45), (chrom, 0.25), (veins, 0.25))
    nt.links.new(_bump(nt, h, 0.42, 0.03), bsdf.inputs["Normal"])
    dots = _maprange(nt, _tvor(nt, _math_vs(nt, co, 1.0), dot_scale * 0.55), 0.0, 0.07, 1.0, 0.0)
    gate = _maprange(nt, _tnoise(nt, co, 1.1, 2.0), 0.5, 0.62)
    ph = _sum(nt, (Z, 2.6), (gt, -2.2), (Y, 1.3))
    pulse = _math(nt, "POWER", _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", ph), 0.5), 0.5), 2.0)
    em = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", dots, gate), _math(nt, "MULTIPLY", g,
                                                                        _math(nt, "ADD", _math(nt, "MULTIPLY", pulse, 0.8), 0.2)))
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(em, bsdf.inputs["Emission Strength"])
    return m


def _math_vs(nt, vec, s):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "SCALE"
    nt.links.new(vec, n.inputs[0])
    n.inputs["Scale"].default_value = s
    return n.outputs["Vector"]


def sucker_material(name, rim="#f0c9b4", cup="#5a1a2a", glow="#ff9a6a", glow_node="SUCK_GLOW"):
    """Sucker cups: pale ridged rims, a dark wet cup (by the "cup" attribute 0 rim -> 1 centre), faint glow."""
    m, nt, bsdf = _new_mat(name)
    cupf = _attr(nt, "cup")
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    n = _tnoise(nt, co, 40.0, 3.0)
    c = _mix(nt, _maprange(nt, cupf, 0.35, 0.8), rgba(rim), rgba(cup))
    c = _mix(nt, _math(nt, "MULTIPLY", n, 0.25), c, rgba("#8a5a50"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.3
    bsdf.inputs["Coat Weight"].default_value = 0.9
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    bsdf.inputs["Subsurface Weight"].default_value = 0.4
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.5, 0.4)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    gv = _val(nt, glow_node)
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(_math(nt, "MULTIPLY", _maprange(nt, cupf, 0.6, 1.0), gv), bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, _sum(nt, (cupf, -0.6), (n, 0.3)), 0.4, 0.01), bsdf.inputs["Normal"])
    return m


def carapace_material(name, base="#2a1e16", edge="#8a6a46", lacquer="#4a2a18", glow="#7dff5a",
                      glow_node="SHELL_GLOW", band_axis="Z"):
    """Armoured chitin: dark lacquered base with layered growth bands, scratches and a pale worn edge (by
    the "edge" attribute where present, else pointiness-like noise), pitted micro-detail, clear coat, and a
    faint bioluminescent seam (glow_node)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    ax = {"X": X, "Y": Y, "Z": Z}[band_axis]
    edgef = _attr(nt, "edge")
    bands = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", _sum(nt, (ax, 26.0), (_tnoise(nt, co, 3.0, 4.0), 6.0))), 0.5), 0.5)
    sm = nt.nodes.new("ShaderNodeMapping")
    sm.inputs["Scale"].default_value = (12.0, 0.6, 12.0)
    sm.inputs["Rotation"].default_value = (0.3, 0.9, 0.2)
    nt.links.new(co, sm.inputs["Vector"])
    scratch = _lines(nt, _tnoise(nt, sm.outputs["Vector"], 1.8, 3.0), 0.02)
    pits = _maprange(nt, _tvor(nt, co, 30.0), 0.0, 0.18, 1.0, 0.0)
    mott = _tnoise(nt, co, 1.2, 4.0)
    c = _mix(nt, _math(nt, "MULTIPLY", mott, 0.8), rgba(base), rgba(lacquer))
    c = _mix(nt, _math(nt, "MULTIPLY", bands, 0.25), c, rgba("#120a06"))
    c = _mix(nt, _maprange(nt, edgef, 0.55, 0.95), c, rgba(edge))
    c = _mix(nt, _math(nt, "MULTIPLY", scratch, 0.5), c, rgba(edge))
    c = _mix(nt, _math(nt, "MULTIPLY", pits, 0.5), c, rgba("#050302"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _sum(nt, (scratch, 0.25), (pits, 0.2), (edgef, 0.15)), 0.22, clamp=True),
                 bsdf.inputs["Roughness"])
    bsdf.inputs["Coat Weight"].default_value = 0.85
    bsdf.inputs["Coat Roughness"].default_value = 0.08
    bsdf.inputs["Subsurface Weight"].default_value = 0.08
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.6, 0.3)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    bsdf.inputs["Metallic"].default_value = 0.15
    nt.links.new(_bump(nt, _sum(nt, (bands, 0.25), (scratch, -0.4), (pits, -0.5), (mott, 0.3)), 0.4, 0.015),
                 bsdf.inputs["Normal"])
    gv = _val(nt, glow_node)
    seam = _maprange(nt, edgef, 0.0, 0.12, 1.0, 0.0)
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", seam, _maprange(nt, mott, 0.4, 0.6)), gv),
                 bsdf.inputs["Emission Strength"])
    return m


def glow_material(name, color, node, base="#101010", fresnel=True):
    """An emissive accent (eye ring, photophore, eye cluster): strength from a value node; brighter where it
    faces the lens so it reads as a lit bulb, not a flat sticker."""
    m, nt, bsdf = _new_mat(name)
    gv = _val(nt, node)
    bsdf.inputs["Base Color"].default_value = rgba(base)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Emission Color"].default_value = rgba(color)
    if fresnel:
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.4
        f = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"]), 0.7), 0.3)
        nt.links.new(_math(nt, "MULTIPLY", f, gv), bsdf.inputs["Emission Strength"])
    else:
        nt.links.new(gv, bsdf.inputs["Emission Strength"])
    return m


def bone_material(name, stops, rough=0.3, sss=0.35, glow=None):
    """Teeth / mandibles / frills: ramp along "tv", subsurface, wet coat; glow=(hex, node, gain, power)."""
    m, nt, bsdf = _new_mat(name)
    tv = _attr(nt, "tv")
    nt.links.new(_ramp(nt, tv, stops), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = 0.7
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.7, 0.5)
    bsdf.inputs["Subsurface Scale"].default_value = 0.02
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    nt.links.new(_bump(nt, _tnoise(nt, co, 30.0, 3.0), 0.2, 0.01), bsdf.inputs["Normal"])
    if glow:
        col, node, gain, pw = glow
        g = _val(nt, node)
        bsdf.inputs["Emission Color"].default_value = rgba(col)
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "POWER", tv, pw), _math(nt, "MULTIPLY", g, gain)),
                     bsdf.inputs["Emission Strength"])
    return m


# ------------------------------------------------------------------------------------------------ geometry
class VTubes:
    """Tapered tubes sharing one mesh, rings framed by a given ventral vector per point (not by transport),
    so attribute "side" (+1 on the ventral side, -1 on the back) is stable: the belly shader and the suckers
    agree with it. Point attribute "tv" runs 0 at the root -> 1 at the tip. Tips close on a needle vertex."""

    def __init__(self, name, radii, sides, mats, col, parent=None, flat=1.0):
        self.radii = [np.asarray(r, float) for r in radii]
        self.sides, self.flat = sides, flat
        faces, tv, side, base = [], [], [], 0
        ang = np.linspace(0.0, 2.0 * math.pi, sides, endpoint=False)
        for r in self.radii:
            nr = len(r)
            for i in range(nr - 1):
                for k in range(sides):
                    a, b = base + i * sides + k, base + i * sides + (k + 1) % sides
                    faces.append((a, b, b + sides, a + sides))
            tip = base + nr * sides
            for k in range(sides):
                faces.append((base + (nr - 1) * sides + k, base + (nr - 1) * sides + (k + 1) % sides, tip))
            tv += [i / max(1, nr - 1) for i in range(nr) for _ in range(sides)] + [1.0]
            side += [float(math.cos(a)) for _ in range(nr) for a in ang] + [0.0]
            base = tip + 1
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * base, [], faces)
        for nm, vals in (("tv", tv), ("side", side)):
            at = me.attributes.new(nm, "FLOAT", "POINT")
            at.data.foreach_set("value", np.asarray(vals, dtype=np.float32))
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            me.materials.append(m)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.ca, self.sa = np.cos(ang)[None, :, None], np.sin(ang)[None, :, None]

    @staticmethod
    def frames(P, V):
        P, V = np.asarray(P, float), np.asarray(V, float)
        T = np.gradient(P, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
        V = V - T * (V * T).sum(1, keepdims=True)
        V /= np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)
        return T, V, np.cross(T, V)

    def coords(self, pts_list, vent_list, extra_tip=0.0):
        out = []
        for P, V, r in zip(pts_list, vent_list, self.radii):
            P = np.asarray(P, float)
            T, Vn, Bn = self.frames(P, V)
            ring = (P[:, None, :] + r[:, None, None] * (self.ca * Vn[:, None, :] * self.flat + self.sa * Bn[:, None, :]))
            tip = P[-1] + T[-1] * (r[-1] + extra_tip)
            out += [ring.reshape(-1, 3), tip[None, :]]
        return np.concatenate(out)

    def set(self, pts_list, vent_list):
        _set_co(self.ob, self.coords(pts_list, vent_list))


class Cups:
    """n small instanced parts sharing one mesh (suckers, spots, studs). The template is a disc in local XY
    facing +Z; each frame: centres (n,3), normals (n,3), tangents (n,3), radii (n,). Attribute "cup": 0 at
    the rim -> 1 at the centre."""

    def __init__(self, name, n, mat, col, parent=None, seg=10, depth=0.35, rim=0.25):
        ang = np.linspace(0.0, 2 * math.pi, seg, endpoint=False)
        ring = lambda r, z: [(r * math.cos(a), r * math.sin(a), z) for a in ang]   # noqa: E731
        tmpl = ring(1.0, 0.0) + ring(1.0, rim) + ring(0.62, rim * 1.1) + ring(0.45, -depth * 0.4) + [(0.0, 0.0, -depth)]
        cupv = [0.0] * seg + [0.15] * seg + [0.45] * seg + [0.8] * seg + [1.0]
        faces = []
        for rr in range(3):
            for k in range(seg):
                a, b = rr * seg + k, rr * seg + (k + 1) % seg
                faces.append((a, b, b + seg, a + seg))
        c = 4 * seg
        for k in range(seg):
            faces.append((3 * seg + k, 3 * seg + (k + 1) % seg, c))
        self.tmpl = np.array(tmpl)
        nv = len(tmpl)
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * (nv * n), [], [[i * nv + j for j in f] for i in range(n) for f in faces])
        at = me.attributes.new("cup", "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(cupv * n, dtype=np.float32))
        me.materials.append(mat)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.n = n

    def set(self, C, Nn, Tg, r):
        C, Nn, Tg = np.asarray(C, float), np.asarray(Nn, float), np.asarray(Tg, float)
        Nn = Nn / np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
        Tg = Tg - Nn * (Tg * Nn).sum(1, keepdims=True)
        Tg = Tg / np.maximum(np.linalg.norm(Tg, axis=1, keepdims=True), 1e-9)
        Bt = np.cross(Nn, Tg)
        r = np.asarray(r, float)[:, None, None]
        T = self.tmpl[None, :, :]
        P = C[:, None, :] + r * (T[..., 0:1] * Tg[:, None, :] + T[..., 1:2] * Bt[:, None, :] + T[..., 2:3] * Nn[:, None, :])
        _set_co(self.ob, P.reshape(-1, 3))


class Shells:
    """n rigid parts from ONE template bmesh (local frame: x = across, y = along, z = out), re-placed each
    frame by (centre, along, out, scale(3)) per part: armour plates, spikes, leg segments."""

    def __init__(self, name, n, template_bm, mats, col, parent=None, attrs=None):
        template_bm.verts.index_update()
        tmpl = np.array([v.co[:] for v in template_bm.verts])
        faces = [[v.index for v in f.verts] for f in template_bm.faces]
        mis = [f.material_index for f in template_bm.faces]
        template_bm.free()
        nv = len(tmpl)
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)] * (nv * n), [], [[i * nv + j for j in f] for i in range(n) for f in faces])
        me.polygons.foreach_set("material_index", np.asarray(mis * n, dtype=np.int32))
        for nm, vals in (attrs or {}).items():                       # per-vertex template attribute
            at = me.attributes.new(nm, "FLOAT", "POINT")
            at.data.foreach_set("value", np.asarray(list(vals) * n, dtype=np.float32))
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            me.materials.append(m)
        me.shade_smooth()
        self.ob = _link(bpy.data.objects.new(name, me), col, parent)
        self.tmpl, self.n = tmpl, n

    def set(self, C, A, O, S):
        C, A, O, S = (np.asarray(x, float) for x in (C, A, O, S))
        A = A / np.maximum(np.linalg.norm(A, axis=1, keepdims=True), 1e-9)
        O = O - A * (O * A).sum(1, keepdims=True)
        O = O / np.maximum(np.linalg.norm(O, axis=1, keepdims=True), 1e-9)
        X = np.cross(A, O)
        T = self.tmpl[None, :, :] * S[:, None, :]
        P = C[:, None, :] + T[..., 0:1] * X[:, None, :] + T[..., 1:2] * A[:, None, :] + T[..., 2:3] * O[:, None, :]
        _set_co(self.ob, P.reshape(-1, 3))


def solid_mesh(name, bm, mats, col, parent=None, subsurf=(1, 2)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    me.shade_smooth()
    ob = _link(bpy.data.objects.new(name, me), col, parent)
    if subsurf:
        sub = ob.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = subsurf
    return ob


# ------------------------------------------------------------------------------------------------ lights
def rim_light(name, col, parent, loc, aim, size=4.0, color="#a6e6ff"):
    """A cold edge light from behind: volume_factor 0 (in the mist it would hang as a disc), off until the
    owner says the body is visible."""
    rl = bpy.data.lights.new(name, "AREA")
    rl.shape, rl.size, rl.energy = "DISK", size, 0.0
    rl.color = hex_rgb(color)
    rl.volume_factor = 0.0
    ob = _link(bpy.data.objects.new(name, rl), col, parent)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.hide_render = True
    return ob


def point_light(name, col, parent, loc, color, soft=0.1, volume=0.0):
    ll = bpy.data.lights.new(name, "POINT")
    ll.color = hex_rgb(color)
    ll.energy = 0.0
    ll.shadow_soft_size = soft
    ll.volume_factor = volume
    ob = _link(bpy.data.objects.new(name, ll), col, parent)
    ob.location = loc
    return ob


def set_light(ob, energy):
    ob.data.energy = max(0.0, energy)
    ob.hide_render = bool(energy <= 1e-3)


# ------------------------------------------------------------------------------------------------ surface FX
def _annulus_mesh(name, r_in, seg, nr, mat, col):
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


def _dust_mask(nt, co, bsdf):
    """A soft billowing puff on a unit sphere: dense in the middle, wispy, broken edge."""
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    core = _math(nt, "POWER", lw.outputs["Facing"], 1.5)
    core = _math(nt, "SUBTRACT", 1.0, core)
    n = _maprange(nt, _tnoise(nt, co, 2.2, 5.0, 0.6), 0.3, 0.7)
    return _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", core, n), 0.55)


def _pit_mask(nt, co, bsdf):
    """A dark hole: opaque in the middle, a ragged broken edge (unit disc in object XY)."""
    X, Y, _ = _xyz(nt, co)
    rad = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", X, X), _math(nt, "MULTIPLY", Y, Y)))
    rag = _math(nt, "ADD", 0.82, _math(nt, "MULTIPLY", _tnoise(nt, co, 3.0, 4.0), 0.25))
    return _maprange(nt, _math(nt, "SUBTRACT", rad, rag), -0.08, 0.0, 1.0, 0.0)


class SurfaceFX:
    """Where a monster meets the world. Water (water_z given): a churning foam ring at the body, small foam
    collars wherever a limb crosses the surface (fed each frame), slow idle ripple rings, burst rings and
    ballistic spray at events. Ground (water_z None): a dark broken pit with heaved rubble slabs and radiating
    cracks, dust puffs and flung debris at events. Events: [(t, (x, y), radius, count)] in world units."""

    def __init__(self, pid, col, water_z, ground_z, centre, radius, scale, events, n_cross=12, seed=5,
                 pit=True, foam_color="#d5e0e6", dust_color="#6b5d4c"):
        rng = random.Random(seed)
        self.pid, self.water = pid, water_z is not None
        self.z = water_z if self.water else ground_z
        self.c, self.R, self.s = np.array(centre[:2], float), radius, scale
        self.mats = []
        self.foam, self.cross, self.rings, self.drops, self.dust = [], [], [], None, None
        self.events = [ev for ev in events if ev[0] is not None]
        if self.water:
            foam_m = _fx_material("%s_foam" % pid, foam_color, 0.4, _foam_mask)
            ring_m = _fx_material("%s_ripple" % pid, "#5b7187", 0.03, _ripple_mask)
            drop_m = _fx_material("%s_spray" % pid, "#d9ecf5", 0.06, _drop_mask)
            self.mats += [foam_m, ring_m, drop_m]
            self.foam = [_annulus_mesh("%s_foam%d" % (pid, k), 0.45, 96, 6, foam_m, col) for k in range(2)]
            self.cross = [_annulus_mesh("%s_xfoam%d" % (pid, k), 0.3, 40, 4, foam_m, col) for k in range(n_cross)]
            self.rings = [_annulus_mesh("%s_ripple%d" % (pid, k), 0.955, 160, 3, ring_m, col)
                          for k in range(3 + 2 * len(self.events))]
            self._make_drops(col, drop_m, rng, splash=True)
        else:
            dust_m = _fx_material("%s_dust" % pid, dust_color, 0.95, _dust_mask)
            rock_m = _new_mat("%s_debris" % pid)[0]
            nt = rock_m.node_tree
            bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
            co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
            nt.links.new(_mix(nt, _tnoise(nt, co, 4.0, 4.0), rgba("#2e2924"), rgba("#6a5f52")), bsdf.inputs["Base Color"])
            bsdf.inputs["Roughness"].default_value = 0.9
            self.mats += [dust_m, rock_m]
            if pit:
                self._make_pit(col, rng, rock_m)
            self._make_drops(col, rock_m, rng, splash=False)
            self._make_dust(col, dust_m, rng)

    # ---- construction
    def _make_drops(self, col, mat, rng, splash):
        g = 9.81
        specs = []
        for (te, xy, rad, n) in self.events:
            for _ in range(n):
                a = rng.uniform(0.0, 2 * math.pi)
                k = rng.uniform(0.7, 1.05)
                o = (xy[0] + rad * k * math.cos(a), xy[1] + rad * k * math.sin(a))
                out = np.array((math.cos(a), math.sin(a), 0.0))
                h0 = rng.uniform(0.0, 0.3) * self.s
                vh = rng.uniform(0.6, 3.0) * math.sqrt(self.s)
                vz = (rng.uniform(2.4, 6.5) if splash else rng.uniform(2.0, 5.0)) * math.sqrt(self.s)
                v = out * vh + np.array((0.0, 0.0, vz))
                th = (vz + math.sqrt(vz * vz + 2 * g * h0)) / g
                r = (rng.uniform(0.018, 0.05) if splash else rng.uniform(0.03, 0.11)) * self.s
                specs.append((te + rng.uniform(0.0, 0.45), (o[0], o[1], self.z + h0), tuple(v), r, th))
        if not specs:
            return
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        tmpl = np.array([v.co[:] for v in bm.verts])
        if not splash:                                       # chunky rocks, not beads
            tmpl = tmpl * np.array((1.0, 0.75, 0.55))
        tri = [[v.index for v in f.verts] for f in bm.faces]
        bm.free()
        nv = len(tmpl)
        me = bpy.data.meshes.new("%s_%s" % (self.pid, "spray" if splash else "debris"))
        me.from_pydata([(0.0, 0.0, 0.0)] * (nv * len(specs)), [],
                       [[i * nv + j for j in f] for i in range(len(specs)) for f in tri])
        me.materials.append(mat)
        if splash:
            me.shade_smooth()
        ob = _link(bpy.data.objects.new(me.name, me), col)
        ob.visible_shadow = not splash
        ob.color = (1.0, 1.0, 1.0, 1.0)
        ob.hide_render = True
        self.drops = {"ob": ob, "tmpl": tmpl, "t0": np.array([x[0] for x in specs]), "o": np.array([x[1] for x in specs]),
                      "v": np.array([x[2] for x in specs]), "r": np.array([x[3] for x in specs]),
                      "th": np.array([x[4] for x in specs]), "splash": splash}

    def _make_dust(self, col, mat, rng):
        self.dust = []
        for (te, xy, rad, n) in self.events:
            for k in range(7):
                bm = bmesh.new()
                bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
                for v in bm.verts:
                    v.co *= 1.0 + 0.18 * math.sin(v.co.x * 5.0 + k) * math.cos(v.co.y * 4.0)
                me = bpy.data.meshes.new("%s_dust%d" % (self.pid, len(self.dust)))
                bm.to_mesh(me)
                bm.free()
                me.materials.append(mat)
                me.shade_smooth()
                ob = _link(bpy.data.objects.new(me.name, me), col)
                ob.visible_shadow = False
                ob.hide_render = True
                a = rng.uniform(0, 2 * math.pi)
                self.dust.append({"ob": ob, "t0": te + rng.uniform(0.0, 0.3),
                                  "o": (xy[0] + rad * 0.8 * math.cos(a), xy[1] + rad * 0.8 * math.sin(a)),
                                  "dir": (math.cos(a), math.sin(a)), "r": rad * rng.uniform(0.35, 0.6)})

    def _make_pit(self, col, rng, rock_m):
        pit_m = _fx_material("%s_pit" % self.pid, "#030202", 0.9, _pit_mask, blended=False)
        self.mats.append(pit_m)
        R, z = self.R, self.z
        bm = bmesh.new()
        bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=1.0)
        me = bpy.data.meshes.new("%s_pit" % self.pid)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(pit_m)
        pit = _link(bpy.data.objects.new(me.name, me), col)
        pit.location = (self.c[0], self.c[1], z + 0.012)
        pit.scale = (R * 1.05, R * 1.05, 1.0)
        pit.color = (1, 1, 1, 1)
        self.pit = pit
        bm = bmesh.new()                                       # heaved slabs round the rim, tilted outward
        n = int(26 + 6 * R)
        for k in range(n):
            a = 2 * math.pi * k / n + rng.uniform(-0.08, 0.08)
            r = R * rng.uniform(0.85, 1.25)
            w, d, h = rng.uniform(0.5, 1.2) * self.s ** 0.5, rng.uniform(0.4, 0.9) * self.s ** 0.5, rng.uniform(0.12, 0.3)
            vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            for v in vs:
                v.co = Vector((v.co.x * d, v.co.y * w, v.co.z * h))
                v.co.x += rng.uniform(-0.05, 0.05)
            tilt = rng.uniform(0.25, 0.7)
            M = _rot_y(-tilt)
            for v in vs:
                v.co = M @ v.co
                v.co = _rot_z(a) @ v.co
                v.co += Vector((self.c[0] + r * math.cos(a), self.c[1] + r * math.sin(a), z + 0.12 + 0.25 * tilt))
        for k in range(int(40 + 10 * R)):                       # gravel
            a, r = rng.uniform(0, 2 * math.pi), R * rng.uniform(1.0, 2.2)
            vs = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rng.uniform(0.05, 0.16))["verts"]
            for v in vs:
                v.co = Vector((v.co.x, v.co.y * 0.8, v.co.z * 0.6)) + Vector((self.c[0] + r * math.cos(a), self.c[1] + r * math.sin(a), z + 0.03))
        for k in range(9):                                     # radiating cracks: dark sunk wedges
            a = 2 * math.pi * k / 9 + rng.uniform(-0.2, 0.2)
            L = R * rng.uniform(0.8, 1.8)
            p = Vector((self.c[0] + R * math.cos(a), self.c[1] + R * math.sin(a), z + 0.008))
            for i in range(6):
                a2 = a + rng.uniform(-0.35, 0.35)
                q = p + Vector((math.cos(a2), math.sin(a2), 0.0)) * (L / 6)
                wv = 0.09 * (1 - i / 6) + 0.02
                dd = (q - p).normalized()
                nrm = Vector((-dd.y, dd.x, 0.0)) * wv
                f = [bm.verts.new(p + nrm), bm.verts.new(p - nrm), bm.verts.new(q - nrm * 0.7), bm.verts.new(q + nrm * 0.7)]
                bm.faces.new(f)
                p = q
        me = bpy.data.meshes.new("%s_rubble" % self.pid)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(rock_m)
        _link(bpy.data.objects.new(me.name, me), col)

    # ---- per frame
    def knob(self, name, value):
        for m in self.mats:
            n = m.node_tree.nodes.get(name)
            if n is not None:
                n.outputs[0].default_value = value

    def _put(self, ob, xy, sx, sy, a, z=0.015, yaw=0.0):
        ob.location = (float(xy[0]), float(xy[1]), self.z + z)
        ob.rotation_euler = (0.0, 0.0, yaw)
        ob.scale = (sx, sy, 1.0)
        ob.color = (1.0, 1.0, 1.0, max(0.0, min(1.0, a)))
        ob.hide_render = bool(a < 0.01)

    def update(self, t, centre, vis, churn=0.3, crossings=(), yaw=0.0):
        """centre: world xy of the body at the surface; vis 0..1 how much is out; crossings: [(x, y, r, a)]."""
        self.knob("FOAM_T", t)
        c = np.array(centre[:2], float)
        ch = churn
        for (te, _xy, _r, _n) in self.events:
            if t > te:
                ch += 0.7 * math.exp(-(t - te) / 1.6)
        ch = min(1.0, ch)
        if self.water:
            R = self.R
            self._put(self.foam[0], c, R * (1.05 + 0.08 * ch), R * (1.0 + 0.08 * ch), vis * (0.4 + 0.6 * ch), yaw=yaw)
            self._put(self.foam[1], c, R * 1.6, R * 1.5, vis * 0.35 * ch, 0.012, yaw=yaw + 1.0)
            for k, ob in enumerate(self.cross):
                if k < len(crossings):
                    x, y, r, a = crossings[k]
                    self._put(ob, (x, y), r, r * 0.92, a, 0.018, yaw=k * 0.7)
                else:
                    ob.hide_render = True
            for k in range(3):
                ph = (t * 0.16 + k / 3.0) % 1.0
                self._put(self.rings[k], c, (R + 7.0 * ph * self.s), (R * 0.97 + 7.0 * ph * self.s),
                          vis * 0.3 * (1.0 - ph) ** 1.6 * min(1.0, ph * 8.0), 0.008)
            for i, (te, xy, rad, _n) in enumerate(self.events):
                for j, lag in enumerate((0.0, 0.7)):
                    tau = t - te - lag
                    ok = 0.0 < tau < 4.5
                    Rr = rad + 5.0 * max(0.0, tau) ** 0.8 * self.s
                    self._put(self.rings[3 + 2 * i + j], xy, Rr, Rr * 0.97, (1.0 - tau / 4.5) ** 2 * 0.65 if ok else 0.0, 0.01)
        if self.dust:
            for d in self.dust:
                tau = t - d["t0"]
                ob = d["ob"]
                if tau <= 0.0 or tau > 6.0:
                    ob.hide_render = True
                    continue
                gr = 1.0 - math.exp(-tau / 0.9)
                r = d["r"] * (0.4 + 1.6 * gr)
                ob.location = (d["o"][0] + d["dir"][0] * 1.4 * gr * self.s, d["o"][1] + d["dir"][1] * 1.4 * gr * self.s,
                               self.z + r * 0.55 + 0.6 * gr * self.s)
                ob.scale = (r, r, r * 0.7)
                ob.rotation_euler = (0.0, 0.0, 0.3 * tau)
                ob.color = (1, 1, 1, max(0.0, min(1.0, 1.4 * math.exp(-tau / 2.2) * min(1.0, tau * 4.0))))
                ob.hide_render = False
        dr = self.drops
        if dr is not None:
            tau = t - dr["t0"]
            on = (tau > 0.0) & (tau < dr["th"])
            tc = np.clip(tau, 0.0, None)[:, None]
            p = dr["o"] + dr["v"] * tc + np.array((0.0, 0.0, -4.905)) * tc * tc
            rr = np.where(on, dr["r"] * (1.0 - (0.45 if dr["splash"] else 0.0) * np.clip(tau / dr["th"], 0, 1)), 0.0)
            p = np.where(on[:, None], p, dr["o"] - np.array((0.0, 0.0, 3.0)))
            T = dr["tmpl"][None, :, :]
            if dr["splash"]:
                vel = dr["v"] + np.array((0.0, 0.0, -9.81)) * tc
                spd = np.linalg.norm(vel, axis=1, keepdims=True)
                vh = vel / np.maximum(spd, 1e-6)
                el = np.where(on[:, None], np.minimum(spd * 0.035, 0.45), 0.0)
                proj = (T * vh[:, None, :]).sum(-1, keepdims=True)
                co = p[:, None, :] + rr[:, None, None] * T + vh[:, None, :] * proj * el[:, :, None]
            else:
                co = p[:, None, :] + rr[:, None, None] * T
            _set_co(dr["ob"], co.reshape(-1, 3))
            dr["ob"].hide_render = not bool(on.any())


def _rot_y(a):
    from mathutils import Matrix
    return Matrix.Rotation(a, 3, "Y")


def _rot_z(a):
    from mathutils import Matrix
    return Matrix.Rotation(a, 3, "Z")


def crossings(polys_world, z, r_of, max_n):
    """Where world polylines cross the plane z: [(x, y, r, alpha)] (r from r_of(poly index, point index))."""
    out = []
    for j, P in enumerate(polys_world):
        P = np.asarray(P)
        dz = P[:, 2] - z
        sgn = np.sign(dz)
        idx = np.nonzero(sgn[:-1] * sgn[1:] < 0)[0]
        for i in idx:
            f = dz[i] / (dz[i] - dz[i + 1])
            p = P[i] + (P[i + 1] - P[i]) * f
            out.append((float(p[0]), float(p[1]), r_of(j, i), 0.75))
    out.sort(key=lambda c: -c[2])
    return out[:max_n]
