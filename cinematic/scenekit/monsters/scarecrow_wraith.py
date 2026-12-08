"""scarecrow_wraith (Blender side): a straw man lashed to a weathered T post that wakes, tears itself off the
crossbar and lurches at you. Rig: scenekit/kinds/scarecrow_wraith.py.

Layers: the post (split, nailed, rope-lashed crossbar, a broken tether left on the bar), a burlap sack head with
a real over-under weave, gathered and tied with twine into a ruffled collar; the face is the macro target:
two slanted ember eyes sewn over with thick X stitches and a running stitch, a button nose, a stitched grin
that glows between its stitches, an old forehead repair seam and a ticking patch on the cheek, with light
leaking through the weave around them. A floppy torn felt hat with a band and a crow feather. A long patched
coat (four sewn patches with running stitches, a V collar, open below the waist over a plaid shirt), bell
sleeves with tattered cuffs and crooked twig fingers, patched trousers over split old boots, straw bursting
from the collar, cuffs, ankles, belly and a torn shoulder. A crow on the left shoulder (iridescent plumage,
fanned tail, a red-glinting eye) jerks its head about and flaps up when the scarecrow moves. Secondary motion:
the coat hem reads the body a moment earlier, the sleeves drape and lag, the hat lags the head and bounces on
landing, the crow lags its perch. Ground: straw that falls off lands and lies on the ground (or floats on the
water), a dust burst / ripple rings where the boots land and step. Cool rim light, ember eye light.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import materials, pieces
from ..centerpiece import HeroPiece, _fx_material, _link, _ripple_mask, _Tubes
from ..common import hex_rgb, smooth, wave
from ..kinds import scarecrow_wraith as rig
from . import _cloth_a as C

G = rig.G


def _sm(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


# ------------------------------------------------------------------------------------------- sack surface
def sack_pt(th, A):
    """Head-local point on the sack (th: polar angle from the crown, A: azimuth, 0 = the face)."""
    th, A = np.asarray(th, float), np.asarray(A, float)
    lump = (1 + 0.035 * np.sin(3 * A + 1) * np.sin(2 * th) + 0.025 * np.sin(5 * A + 0.4) * np.cos(3 * th)
            + 0.02 * np.sin(7 * A) * np.sin(th) ** 2)
    flat = 1 - 0.12 * np.maximum(np.cos(A), 0) ** 2 * np.sin(th) ** 2
    x = 0.19 * np.sin(th) * np.sin(A) * lump
    y = 0.185 * np.sin(th) * np.cos(A) * lump * flat
    z = 0.225 * np.cos(th) * lump * np.where(th < 0.5, 0.93 + 0.14 * th, 1.0)
    return np.stack([x, y, z], -1)


def sack_n(th, A):
    e = 1e-3
    a = sack_pt(th + e, A) - sack_pt(th - e, A)
    b = sack_pt(th, A + e) - sack_pt(th, A - e)
    n = np.cross(a, b)
    n = n * np.sign(np.sum(n * sack_pt(th, A), axis=-1, keepdims=True) + 1e-12)
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def on_sack(th, A, lift):
    return sack_pt(th, A) + sack_n(th, A) * np.asarray(lift, float)[..., None] if np.ndim(lift) else \
        sack_pt(th, A) + sack_n(th, A) * lift


def _normals(P):
    du = np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0)
    n = np.cross(du, dv)
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def tuft_bm(rng, n, L=(0.08, 0.2), spread=0.6, w=0.0035, seg=4):
    """A bundle of straw stalks fanning out along +z: thin curved ribbons with "sv" (per stalk) and "tv"
    (along) attributes for the straw shader."""
    bm = bmesh.new()
    sv = bm.verts.layers.float.new("sv")
    tv = bm.verts.layers.float.new("tv")
    for k in range(n):
        a = rng.uniform(0, 2 * math.pi)
        tilt = spread * math.sqrt(rng.random())
        d = Vector((math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)))
        side = d.cross(Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.95 else Vector((1.0, 0.0, 0.0))).normalized()
        bend = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), -0.6)).normalized() * rng.uniform(0.1, 0.5)
        Lk = rng.uniform(*L)
        base = Vector((rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.0)))
        s = rng.random()
        ww = w * rng.uniform(0.7, 1.4)
        prev = None
        for i in range(seg + 1):
            q = i / seg
            c = base + d * (Lk * q) + bend * (Lk * q * q)
            hw = ww * (1 - 0.7 * q)
            v1, v2 = bm.verts.new(c - side * hw), bm.verts.new(c + side * hw)
            for v in (v1, v2):
                v[sv], v[tv] = s, q
            if prev:
                bm.faces.new((prev[0], prev[1], v2, v1))
            prev = (v1, v2)
    return bm


def _track(d, up=(0.0, 0.0, 1.0)):
    d = Vector(d)
    if d.length < 1e-9:
        return Matrix.Identity(3)
    return d.normalized().to_track_quat("Z", "Y").to_matrix()


class ScarecrowWraith(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "scarecrow")
        self.rng = rng = random.Random(entry.get("seed", 47))
        self.ground_w = float(water_z) if water_z is not None else float((entry.get("pos") or [0, 0, 0])[2])
        self._mats(pid)
        self._build_post(pid, rng, col)
        self._build_head(pid, rng, col)
        self._build_hat(pid, rng, col)
        self._build_body(pid, rng, col)
        self._build_limbs(pid, rng, col)
        self._build_crow(pid, rng, col)
        self._build_straw(pid, rng, col)
        self._build_fx(pid, col)
        self._build_lights(pid, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    # ---------------------------------------------------------------------------------------------- build
    def _mats(self, pid):
        self.m_sack = C.burlap_material("%s_sack" % pid)
        self.m_eye = C.glow_material("%s_eye" % pid, "#ffd88a", "#ff4c10", "EYE_GLOW", 0.4, "#1a0802")
        self.m_mouth = C.glow_material("%s_mouth" % pid, "#ffd890", "#ff3a08", "MOUTH_GLOW", 0.4, "#120502")
        self.m_thread = C.thread_material("%s_thread" % pid)
        self.m_twine = C.thread_material("%s_twine" % pid, "#6b5434")
        self.m_cheek = C.patch_material("%s_patch_ticking" % pid, "#c9bfa4", "#2a1f16", stripe=("#3a4a6a", 90.0))
        self.m_button = materials.pbr("%s_button" % pid, "#2b211a", 0.25, kind="stone", tile=40.0, bump=0.2,
                                      world=False)
        self.m_hat = C.cloth_material("%s_hat" % pid, pale="#4c4439", dark="#1d1915", stain="#2e3322", hem="#0f0c0a",
                                      glow="#000000", knob="HAT_GLOW", sss=0.08, aspect=(6.0, 2.0), coat=0.08,
                                      sheen="#a09484")
        self.m_band = C.patch_material("%s_patch_band" % pid, "#6a2420", "#c8b890", aspect=(8.0, 0.6))
        self.m_coat = C.cloth_material("%s_coat" % pid, pale="#6f5c45", dark="#2b231b", stain="#3a3920",
                                       hem="#15110d", glow="#ff7a2a", knob="COAT_GLOW", sss=0.12, aspect=(7.0, 4.0),
                                       coat=0.15, sheen="#cbb89a")
        self.m_trouser = C.cloth_material("%s_trousers" % pid, pale="#5a6670", dark="#22292f", stain="#34392a",
                                          hem="#14181b", glow="#000000", knob="TROUSER_GLOW", sss=0.1,
                                          aspect=(5.0, 4.0), coat=0.1, sheen="#c0ccd8")
        self.m_shirt = C.patch_material("%s_patch_shirt" % pid, "#7a221c", "#7a221c", stripe=("#1d1612", 70.0),
                                        aspect=(3.0, 2.0))
        self.m_patches = [C.patch_material("%s_patch_%d" % (pid, k), c, th, stripe=st, aspect=asp)
                          for k, (c, th, st, asp) in enumerate((("#8a6a2a", "#e0d2a8", None, (1.0, 1.4)),
                                                                ("#4a5a74", "#d8d0b4", ("#8094b0", 50.0), (1.2, 1.0)),
                                                                ("#7a2a22", "#e8dcb8", ("#2a1a12", 60.0), (1.0, 1.0)),
                                                                ("#5a6a3a", "#d0c8a0", None, (1.3, 1.0))))]
        self.m_straw = C.straw_material("%s_straw" % pid)
        self.m_twig = materials.pbr("%s_twig" % pid, "#3a2c20", 0.75, kind="wood", tile=6.0, bump=0.5, world=False)
        self.m_wood = materials.pbr("%s_post" % pid, "#5b4a38", 0.8, kind="wood", tile=1.6, bump=0.6, world=False,
                                    grime=0.6, moss=0.4, moss_z=0.0, moss_band=0.5)
        self.m_iron = C.iron_material("%s_nail" % pid)
        self.m_rope = C.thread_material("%s_rope" % pid, "#7a6342")
        self.m_boot = materials.pbr("%s_boot" % pid, "#3d2c20", 0.5, kind="stone", tile=9.0, bump=0.45, world=False,
                                    grime=0.6)
        self.m_sole = materials.pbr("%s_sole" % pid, "#17120e", 0.8, kind="stone", tile=12.0, bump=0.3, world=False)
        self.m_feather = C.feather_material("%s_feather" % pid)
        self.m_beak = materials.pbr("%s_beak" % pid, "#1c1c1e", 0.35, kind="stone", tile=30.0, bump=0.15, world=False)
        self.m_crow_eye = C.glow_material("%s_crow_eye" % pid, "#ffb0a0", "#ff1a08", "CROW_EYE", 0.3, "#050000")
        self.m_dust = C.mist_disc_material("%s_dust" % pid, "#8f7d62")

    def _build_post(self, pid, rng, col):
        px, py = G["post"]
        bm = bmesh.new()
        n = 9
        for i in range(n):                                       # a lumpy, slightly crooked post
            z0, z1 = G["post_top"] * i / n - 0.05, G["post_top"] * (i + 1) / n - 0.05
            o0 = 0.012 * math.sin(i * 1.3)
            o1 = 0.012 * math.sin((i + 1) * 1.3)
            C.cyl(bm, (px + o0, py, z0), (px + o1, py, z1 + 0.01), 0.075 + 0.006 * math.sin(i * 2.1), 12,
                  r2=0.075 + 0.006 * math.sin((i + 1) * 2.1))
        C.cyl(bm, (px, py, G["post_top"] - 0.05), (px, py, G["post_top"] + 0.02), 0.07, 12, r2=0.045)
        bz, bh = G["bar_z"], G["bar_half"]
        C.box(bm, (px, py + 0.0, bz), (2 * bh, 0.1, 0.11))
        for sx in (-1, 1):                                       # split ends
            C.box(bm, (px + sx * (bh + 0.04), py + 0.02, bz + 0.02), (0.1, 0.05, 0.06))
        self.post = C.static_obj("%s_post" % pid, bm, self.m_wood, col, self.root, smooth=False)
        bm = bmesh.new()
        for k in range(6):                                       # nails and a bolt plate
            C.cyl(bm, (px + rng.uniform(-0.05, 0.05), py + 0.05, bz + rng.uniform(-0.04, 0.04)),
                  (px + rng.uniform(-0.05, 0.05), py + 0.075, bz + rng.uniform(-0.04, 0.04)), 0.009, 6)
        C.box(bm, (px, py + 0.058, bz), (0.16, 0.012, 0.13))
        C.static_obj("%s_nails" % pid, bm, self.m_iron, col, self.root, smooth=False)
        bm = bmesh.new()                                         # rope lashing round the joint, X wrapped
        for k in range(5):
            a = (k - 2) * 0.03
            C.torus(bm, (px + a, py, bz), 0.085, 0.009, "X", 14, 6)
        for k, sgn in enumerate((-1, 1)):
            for j in range(3):
                C.cyl(bm, (px - 0.09, py + 0.07, bz + sgn * (0.08 - 0.03 * j)), (px + 0.09, py + 0.07, bz - sgn * (0.08 - 0.03 * j)),
                      0.009, 6)
        for sx in (-1, 1):                                       # the wrist tethers' loops on the bar
            for k in range(3):
                C.torus(bm, (px + sx * (G["bar_half"] - 0.26 + 0.035 * k), py, bz), 0.066, 0.008, "X", 14, 6)
        self.lashing = C.static_obj("%s_lashing" % pid, bm, self.m_rope, col, self.root)
        # broken tether ends hanging from the bar loops (shown once the arms tear free)
        self.broken = []
        for sx in (-1, 1):
            bm = bmesh.new()
            x0 = px + sx * (G["bar_half"] - 0.22)
            pts = [(x0, py + 0.07, bz - 0.04)]
            for k in range(1, 7):
                pts.append((x0 + sx * 0.01 * k + 0.01 * math.sin(k), py + 0.075 + 0.004 * k, bz - 0.04 - 0.045 * k))
            for a, b in zip(pts[:-1], pts[1:]):
                C.cyl(bm, a, b, 0.01, 6)
            e = pts[-1]
            for k in range(6):                                   # frayed fibres
                d = (rng.uniform(-1, 1) * 0.03, rng.uniform(-1, 1) * 0.03, -rng.uniform(0.04, 0.08))
                C.cyl(bm, e, (e[0] + d[0], e[1] + d[1], e[2] + d[2]), 0.0025, 4, r2=0.0008)
            ob = C.static_obj("%s_broken_tether_%d" % (pid, sx), bm, self.m_rope, col, self.root)
            self.broken.append(ob)
        # live tethers bar -> wrist (unit rods stretched per frame) and the rope cuffs on the wrists
        self.tethers, self.cuffs = [], []
        for sx in (1, -1):
            bm = bmesh.new()
            C.cyl(bm, (0, 0, 0), (0, 0, 1.0), 0.011, 6)
            self.tethers.append(C.static_obj("%s_tether_%d" % (pid, sx), bm, self.m_rope, col, self.root))
            bm = bmesh.new()
            for k in range(3):
                C.torus(bm, (0, 0, -0.02 + 0.018 * k), 0.07, 0.009, "Z", 16, 6)
            for k in range(4):
                C.cyl(bm, (0.06, 0.0, 0.0), (0.075 + rng.uniform(0, 0.02), rng.uniform(-0.02, 0.02), -0.06 - rng.uniform(0, 0.05)),
                      0.0035, 4, r2=0.001)
            self.cuffs.append(C.static_obj("%s_cuff_%d" % (pid, sx), bm, self.m_rope, col, self.root))
        if self.water_z is None:                                 # trodden dirt mound with a few weeds at the foot
            bm = bmesh.new()
            C.ball(bm, (px, py, -0.04), 1.0, (0.42, 0.38, 0.08), 18, 8)
            self.mound = C.static_obj("%s_mound" % pid, bm, materials.pbr("%s_dirt" % pid, "#3b3024", 0.95,
                                                                           kind="cobble", tile=6.0, bump=0.6,
                                                                           world=False), col, self.root)

    def _build_head(self, pid, rng, col):
        self.hd = _link(bpy.data.objects.new("%s_head" % pid, None), col, self.root)
        R, Cn = 34, 49
        v = np.linspace(0, 1, R)[:, None]
        A = np.linspace(-math.pi, math.pi, Cn)[None, :]
        th = np.minimum(v / 0.8, 1.0) * 0.87 * math.pi
        P = sack_pt(th + 0 * A, A + 0 * v)
        # the gathered neck tie, then the ruffled collar below it
        g = _sm((v - 0.8) / 0.06)
        rad_tie = 0.056
        tie = np.stack(np.broadcast_arrays(rad_tie * np.sin(A), rad_tie * np.cos(A) * 0.95, -0.225 + 0 * A), -1)
        P = P * (1 - g[..., None]) + tie * g[..., None]
        fl = _sm((v - 0.86) / 0.14)
        jag = np.array([rng.uniform(-0.02, 0.02) for _ in range(Cn)])
        jag[-1] = jag[0]
        fr = rad_tie + fl * (0.085 + 0.02 * np.sin(9 * A + 0.6) + jag[None, :])
        ruff = np.stack(np.broadcast_arrays(fr * np.sin(A), fr * np.cos(A) * 0.95,
                                            -0.225 - 0.085 * fl + 0.015 * np.sin(9 * A) * fl), -1)
        P = np.where((v > 0.86)[..., None], ruff, P)
        # where the ember light leaks: round the eyes, the mouth seam
        self.eyes_at = [(0.455 * math.pi, 0.37), (0.455 * math.pi, -0.37)]
        feat = [sack_pt(t_, a_) for t_, a_ in self.eyes_at]
        mA = np.linspace(-0.55, 0.55, 15)
        self.mouth_th = lambda a: 0.665 * math.pi - 0.06 * (a / 0.55) ** 2 + 0.012 * np.sin(a * 11.0)
        mouth = sack_pt(self.mouth_th(mA), mA)
        dist_e = np.min([np.linalg.norm(P - f, axis=-1) for f in feat], 0)
        dist_m = np.min(np.linalg.norm(P[:, :, None, :] - mouth[None, None], axis=-1), -1)
        glow = np.clip(np.exp(-(dist_e / 0.05) ** 2) + 0.8 * np.exp(-(dist_m / 0.035) ** 2), 0, 1)
        self.sack = C.Grid("%s_sack" % pid, R, Cn, self.m_sack, col, self.hd, glow=glow)
        self.sack.set(P)
        # twine tied round the neck, its ends hanging
        bm = bmesh.new()
        for k in range(3):
            C.torus(bm, (0, 0, -0.218 - 0.01 * k), 0.06, 0.0065, "Z", 18, 6)
        knot = (0.04, 0.045, -0.225)
        C.ball(bm, knot, 0.014, segs=8, rings=6)
        for k, d in enumerate(((0.03, 0.03, -0.09), (0.05, 0.0, -0.11))):
            C.cyl(bm, knot, (knot[0] + d[0], knot[1] + d[1], knot[2] + d[2]), 0.005, 6, r2=0.003)
        C.static_obj("%s_neck_twine" % pid, bm, self.m_twine, col, self.hd)
        # eyes: slanted ember almonds sewn onto the sack
        self._eye_maps = []
        bm = bmesh.new()
        sbm = bmesh.new()                                       # all stitches (one thread mesh)
        for (te, ae) in self.eyes_at:
            sg = 1.0 if ae > 0 else -1.0

            def emap(s, w, te=te, ae=ae, sg=sg, shrink=True):
                hw = np.sqrt(np.clip(1 - np.asarray(s) ** 2, 0, 1)) if shrink else 1.0
                return te + np.asarray(w) * 0.078 * hw - 0.065 * np.asarray(s) * sg, ae + np.asarray(s) * 0.24
            self._eye_maps.append(emap)
            ns, nw = 13, 7
            S, W = np.meshgrid(np.linspace(-1, 1, ns), np.linspace(-1, 1, nw), indexing="ij")
            th_, a_ = emap(S, W)
            lift = 0.003 + 0.01 * (1 - S ** 2) * (1 - W ** 2)
            pts = on_sack(th_, a_, lift)
            vs = [[bm.verts.new(pts[i, j]) for j in range(nw)] for i in range(ns)]
            for i in range(ns - 1):
                for j in range(nw - 1):
                    try:
                        bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
                    except ValueError:
                        pass
            for c in (-0.55, 0.0, 0.55):                         # thick X stitches over the ember
                self._stitch(sbm, emap(np.array([c - 0.17, c + 0.17]), np.array([-1.55, 1.55]), shrink=False),
                             0.0055, 0.016)
                self._stitch(sbm, emap(np.array([c + 0.17, c - 0.17]), np.array([-1.55, 1.55]), shrink=False),
                             0.0055, 0.016)
            for k in range(0, 22, 2):                            # running stitch round the socket
                ph0, ph1 = 2 * math.pi * k / 22, 2 * math.pi * (k + 1) / 22
                ph = np.linspace(ph0, ph1, 4)
                self._stitch(sbm, emap(1.28 * np.cos(ph), 1.75 * np.sin(ph), shrink=False), 0.0032, 0.004)
        self.eyes = C.static_obj("%s_eyes" % pid, bm, self.m_eye, col, self.hd, shadow=False)
        # mouth: a glowing seam with cross stitches; button nose; forehead repair seam
        mA = np.linspace(-0.55, 0.55, 30)
        mp = on_sack(self.mouth_th(mA), mA, 0.002)
        bm = bmesh.new()
        for a, b in zip(mp[:-1], mp[1:]):
            C.cyl(bm, a, b, 0.0065, 8)
        self.mouth = C.static_obj("%s_mouth" % pid, bm, self.m_mouth, col, self.hd, shadow=False)
        for a in np.linspace(-0.52, 0.52, 13):
            t0 = self.mouth_th(a)
            self._stitch(sbm, (np.array([t0 - 0.05, t0 + 0.05]), np.array([a + 0.012, a - 0.012])), 0.0045, 0.01)
        for k, t0 in enumerate(np.linspace(0.12 * math.pi, 0.4 * math.pi, 9)):
            a0 = 0.12 + 0.04 * math.sin(k)
            self._stitch(sbm, (np.array([t0, t0 + 0.02]), np.array([a0 - 0.05, a0 + 0.05])), 0.0035, 0.006)
        self._stitch(sbm, (np.linspace(0.12 * math.pi, 0.41 * math.pi, 12), 0.12 + 0.01 * np.sin(np.linspace(0, 6, 12))),
                     0.0022, 0.0015)
        bt, ba = 0.565 * math.pi, 0.0
        bc = on_sack(bt, ba, 0.004)
        bn = sack_n(bt, ba)
        bm = bmesh.new()
        C.cyl(bm, bc, bc + bn * 0.008, 0.021, 18, r2=0.019)
        C.torus(bm, tuple(bc + bn * 0.008), 0.017, 0.0025, "Y", 16, 6)
        nb = C.static_obj("%s_button" % pid, bm, self.m_button, col, self.hd)
        self.button = nb
        for d in ((0.006, 0.006), (0.006, -0.006)):              # thread X through the button holes
            a_ = np.array([ba - d[0] * 2, ba + d[0] * 2])
            t_ = np.array([bt - d[1] * 2, bt + d[1] * 2])
            self._stitch(sbm, (t_, a_), 0.002, 0.012)
        # ticking patch on the left cheek, sewn on
        pt0, pa0 = 0.56 * math.pi, -0.86
        Rp, Cp = 6, 7
        TT, AA = np.meshgrid(np.linspace(pt0 - 0.11, pt0 + 0.11, Rp), np.linspace(pa0 - 0.2, pa0 + 0.2, Cp), indexing="ij")
        TT = TT + 0.03 * (AA - pa0)
        pg = C.Grid("%s_cheek_patch" % pid, Rp, Cp, self.m_cheek, col, self.hd)
        pg.set(on_sack(TT, AA, 0.0035))
        self.stitches = C.static_obj("%s_stitches" % pid, sbm, self.m_thread, col, self.hd)
        # straw poking out under the collar
        tb = tuft_bm(rng, 36, (0.06, 0.16), 1.25, 0.004)
        bmesh.ops.transform(tb, matrix=Matrix.Translation((0, 0, -0.26)) @ Matrix.Rotation(math.pi, 4, "X"), verts=tb.verts)
        C.static_obj("%s_collar_straw" % pid, tb, self.m_straw, col, self.hd, smooth=False)

    def _stitch(self, bm, ta, r, arch):
        """A thread on the sack surface from (th, A) samples: resampled, lifted, arched over the cloth."""
        th, A = ta
        th = np.interp(np.linspace(0, 1, 7), np.linspace(0, 1, len(np.atleast_1d(th))), np.atleast_1d(th))
        A = np.interp(np.linspace(0, 1, 7), np.linspace(0, 1, len(np.atleast_1d(A))), np.atleast_1d(A))
        q = np.linspace(0, 1, 7)
        pts = on_sack(th, A, 0.004 + arch * np.sin(math.pi * q) + r)
        for a, b in zip(pts[:-1], pts[1:]):
            C.cyl(bm, a, b, r, 6)

    def _build_hat(self, pid, rng, col):
        self.hat = _link(bpy.data.objects.new("%s_hat" % pid, None), col, self.hd)
        R, Cn = 14, 41
        v = np.linspace(0, 1, R)[:, None]
        A = np.linspace(-math.pi, math.pi, Cn)[None, :]
        wall = v < 0.7
        vw = np.clip(v / 0.7, 0, 1)
        r = 0.172 * (1 - 0.22 * vw) + 0.006 * np.sin(5 * A + 1.0)
        z = 0.19 * vw - 0.01
        vt = np.clip((v - 0.7) / 0.3, 0, 1)
        rt = 0.172 * 0.78 * (1 - vt) + 0.004 * np.sin(5 * A)
        x_t = rt * np.sin(A)
        zt = 0.18 - 0.02 * vt - 0.05 * np.exp(-(x_t / 0.05) ** 2) * _sm(vt * 1.6)
        rr = np.where(wall, r, rt)
        zz = np.where(wall, z, zt)
        P = np.stack(np.broadcast_arrays(rr * np.sin(A), rr * np.cos(A) * 1.06, zz), -1)
        crown = C.Grid("%s_hat_crown" % pid, R, Cn, self.m_hat, col, self.hat)
        crown.set(P)
        Rb, Cb = 8, 61
        u = np.linspace(0, 1, Rb)[:, None]
        Ab = np.linspace(-math.pi, math.pi, Cb)[None, :]
        jag = np.array([rng.uniform(-0.012, 0.012) for _ in range(Cb)])
        jag[-1] = jag[0]
        tear = np.exp(-((Ab - 2.3) / 0.25) ** 2)
        r_out = 0.37 + jag[None, :] - 0.09 * tear
        rb = 0.16 + (r_out - 0.16) * u
        droop = 0.085 * u ** 1.6 * (0.6 + 0.4 * np.sin(2 * Ab + 0.8)) - 0.02 * u * np.maximum(np.cos(Ab), 0) + 0.05 * tear * u
        Pb = np.stack(np.broadcast_arrays(rb * np.sin(Ab), rb * np.cos(Ab) * 1.04, -0.008 - droop), -1)
        brim = C.Grid("%s_hat_brim" % pid, Rb, Cb, self.m_hat, col, self.hat)
        brim.set(Pb)
        edge = Pb[-1]
        bp, _ = C.tube_points(edge, np.full(len(edge), 0.008), 6, ref=(0.0, 0.0, 1.0))
        roll = C.Grid("%s_hat_roll" % pid, len(edge), 7, self.m_hat, col, self.hat)
        roll.set(bp)
        Ah = np.linspace(-math.pi, math.pi, Cn)[None, :]
        vh = np.linspace(0, 1, 3)[:, None]
        rh = 0.174 - 0.005 * vh
        Ph = np.stack(np.broadcast_arrays(rh * np.sin(Ah), rh * np.cos(Ah) * 1.06, 0.0 + 0.045 * vh), -1)
        band = C.Grid("%s_hat_band" % pid, 3, Cn, self.m_band, col, self.hat)
        band.set(Ph)
        bm = bmesh.new()                                        # a crow feather stuck in the band
        base = np.array((0.16, -0.06, 0.03))
        d = np.array((0.25, -0.55, 0.8))
        d /= np.linalg.norm(d)
        side = np.cross(d, (0.0, 1.0, 0.0))
        side /= np.linalg.norm(side)
        prev = None
        for i in range(9):
            q = i / 8
            c = base + d * 0.2 * q + np.array((0.0, -0.03, 0.0)) * q * q
            w = 0.022 * math.sin(math.pi * min(1.0, q * 1.1 + 0.05)) + 0.002
            vs = (bm.verts.new(c - side * w * 0.4), bm.verts.new(c + side * w))
            if prev:
                bm.faces.new((prev[0], prev[1], vs[1], vs[0]))
            prev = vs
        C.cyl(bm, base - d * 0.02, base + d * 0.19, 0.0018, 5)
        C.static_obj("%s_hat_feather" % pid, bm, self.m_feather, col, self.hat)
        for k, ang in enumerate((1.1, -1.25)):                   # straw poking out under the brim
            tb = tuft_bm(rng, 18, (0.05, 0.12), 0.7, 0.0035)
            M = Matrix.Translation((0.17 * math.sin(ang), 0.16 * math.cos(ang) - 0.03, -0.03)) @ \
                (_track((math.sin(ang), 0.2, -0.45))).to_4x4()
            bmesh.ops.transform(tb, matrix=M, verts=tb.verts)
            C.static_obj("%s_temple_straw_%d" % (pid, k), tb, self.m_straw, col, self.hd, smooth=False)

    def _build_body(self, pid, rng, col):
        self.ct_rc = (24, 41)
        R, Cn = self.ct_rc
        self.ct_u = np.linspace(0, 1, Cn)
        jag = np.array([rng.uniform(-0.07, 0.03) + (0.12 if rng.random() < 0.12 else 0.0) for _ in range(Cn)])
        jag = 0.5 * jag + 0.25 * np.roll(jag, 1) + 0.25 * np.roll(jag, -1)
        self.ct_jag = jag
        self.coat = C.Grid("%s_coat" % pid, R, Cn, self.m_coat, col, self.root)
        self.shirt_rc = (12, 25)
        self.shirt = C.Grid("%s_shirt" % pid, *self.shirt_rc, self.m_shirt, col, self.root)
        # sewn patches: (row0, row1, col0, col1) on the coat grid
        self.patch_idx = [(5, 10, 4, 9), (13, 19, 28, 34), (3, 8, 24, 28), (15, 21, 12, 16)]
        self.patches = [C.Grid("%s_coat_patch_%d" % (pid, k), r1 - r0, c1 - c0, self.m_patches[k], col, self.root)
                        for k, (r0, r1, c0, c1) in enumerate(self.patch_idx)]
        self.belt = C.Grid("%s_belt" % pid, 3, 29, self.m_rope, col, self.root)

    def _build_limbs(self, pid, rng, col):
        self.sl_rc = (13, 15)
        self.sleeves = {}
        for sx in (1, -1):
            tat = np.array([rng.uniform(0.0, 0.07) for _ in range(self.sl_rc[1])])
            tat[-1] = tat[0]
            self.sleeves[sx] = {"g": C.Grid("%s_sleeve_%d" % (pid, sx), *self.sl_rc, self.m_coat, col, self.root),
                                "tat": tat}
        self.elbow_patch = C.Grid("%s_elbow_patch" % pid, 4, 5, self.m_patches[1], col, self.root)
        q = np.linspace(0.0, 1.0, 5)
        self.fing = {}
        for sx in (1, -1):
            kinks = [np.array([(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(6)]) * 0.012
                     for _ in range(5)]
            self.fing[sx] = {"t": _Tubes("%s_twigs_%d" % (pid, sx), [0.011 * (1 - 0.65 * q)] * 5, 6, self.m_twig, col,
                                         self.root),
                             "kinks": kinks, "len": [rng.uniform(0.13, 0.2) for _ in range(5)]}
        self.tr_rc = (14, 15)
        self.trousers = {}
        for sx in (1, -1):
            tat = np.array([rng.uniform(0.0, 0.05) for _ in range(self.tr_rc[1])])
            tat[-1] = tat[0]
            self.trousers[sx] = {"g": C.Grid("%s_trouser_%d" % (pid, sx), *self.tr_rc, self.m_trouser, col, self.root),
                                 "tat": tat}
        self.knee_patch = C.Grid("%s_knee_patch" % pid, 4, 5, self.m_patches[0], col, self.root)
        self.feet = {}
        for sx in (1, -1):
            fe = _link(bpy.data.objects.new("%s_foot_%d" % (pid, sx), None), col, self.root)
            bm = bmesh.new()
            C.cyl(bm, (0, 0, -0.06), (0, 0.0, 0.1), 0.068, 14, r2=0.074)          # shaft
            C.ball(bm, (0, 0.055, -0.06), 1.0, (0.064, 0.135, 0.05), 16, 10)     # vamp
            C.ball(bm, (0, 0.13, -0.065), 1.0, (0.058, 0.07, 0.042), 14, 8)      # toe cap
            C.ball(bm, (0, -0.03, -0.055), 1.0, (0.06, 0.07, 0.05), 12, 8)       # heel counter
            ob = C.static_obj("%s_boot_%d" % (pid, sx), bm, self.m_boot, col, fe)
            bm = bmesh.new()
            C.box(bm, (0, 0.04, -0.093), (0.125, 0.29, 0.024))
            C.box(bm, (0, -0.06, -0.075), (0.11, 0.08, 0.03))
            sole = C.static_obj("%s_sole_%d" % (pid, sx), bm, self.m_sole, col, fe, smooth=False)
            if sx > 0:                                           # the sole has come away at the toe
                for v in sole.data.vertices:
                    if v.co.y > 0.1:
                        v.co.z -= (v.co.y - 0.1) * 0.25
            bm = bmesh.new()
            for k in range(4):                                   # laces
                z = -0.03 + 0.03 * k
                C.cyl(bm, (-0.03, 0.05 + 0.01 * k, z), (0.03, 0.06 + 0.01 * k, z + 0.02), 0.0035, 5)
                C.cyl(bm, (0.03, 0.05 + 0.01 * k, z), (-0.03, 0.06 + 0.01 * k, z + 0.02), 0.0035, 5)
            C.static_obj("%s_laces_%d" % (pid, sx), bm, self.m_thread, col, fe)
            self.feet[sx] = fe

    def _build_crow(self, pid, rng, col):
        cr = self.crow = _link(bpy.data.objects.new("%s_crow" % pid, None), col, self.root)
        bm = bmesh.new()
        C.ball(bm, (0, 0, 0), 1.0, (0.052, 0.1, 0.058), 18, 12)                 # body
        C.ball(bm, (0, 0.05, -0.012), 1.0, (0.045, 0.05, 0.05), 14, 10)         # chest
        for k in range(7):                                                      # fanned tail feathers
            a = (k - 3) * 0.07
            base = np.array((0.0, -0.07, -0.0))
            d = np.array((math.sin(a), -math.cos(a) * 0.9, -0.35))
            self._blade(bm, base, d, 0.17, 0.018, (0, 0, 1))
        for sx in (1, -1):                                                      # legs and toes gripping
            C.cyl(bm, (sx * 0.02, 0.0, -0.04), (sx * 0.022, 0.012, -0.08), 0.0045, 5)
            for k, d in enumerate(((0.0, 0.04), (0.015, 0.035), (-0.015, 0.035), (0.0, -0.03))):
                C.cyl(bm, (sx * 0.022, 0.012, -0.08), (sx * 0.022 + d[0], 0.012 + d[1], -0.085), 0.0035, 5, r2=0.0015)
        C.static_obj("%s_crow_body" % pid, bm, self.m_feather, col, cr)
        self.crow_head = _link(bpy.data.objects.new("%s_crow_head" % pid, None), col, cr)
        self.crow_head.location = (0.0, 0.085, 0.055)
        bm = bmesh.new()
        C.ball(bm, (0, 0, 0), 1.0, (0.036, 0.045, 0.036), 16, 10)
        for k in range(5):                                                      # throat hackles
            a = (k - 2) * 0.35
            self._blade(bm, np.array((0.012 * math.sin(a), 0.02, -0.02)), np.array((math.sin(a) * 0.3, 0.3, -1.0)),
                        0.035, 0.008, (0, 1, 0))
        C.static_obj("%s_crow_headmesh" % pid, bm, self.m_feather, col, self.crow_head)
        bm = bmesh.new()
        C.cyl(bm, (0, 0.03, 0.002), (0, 0.075, -0.006), 0.012, 10, r2=0.006)
        C.cyl(bm, (0, 0.075, -0.006), (0, 0.092, -0.014), 0.006, 8, r2=0.001)
        C.static_obj("%s_crow_beak" % pid, bm, self.m_beak, col, self.crow_head)
        bm = bmesh.new()
        for sx in (1, -1):
            C.ball(bm, (sx * 0.026, 0.018, 0.01), 0.0075, segs=10, rings=6)
        C.static_obj("%s_crow_eyes" % pid, bm, self.m_crow_eye, col, self.crow_head, shadow=False)
        self.wings = {}
        for sx in (1, -1):
            w = _link(bpy.data.objects.new("%s_crow_wing_%d" % (pid, sx), None), col, cr)
            w.location = (sx * 0.045, 0.035, 0.03)
            w.rotation_mode = "ZYX"
            bm = bmesh.new()
            C.ball(bm, (sx * 0.004, -0.04, -0.005), 1.0, (0.014, 0.075, 0.04), 12, 8)   # covert plate
            for k in range(8):                                                   # primaries + secondaries
                a = sx * (0.02 + 0.06 * k)
                base = np.array((sx * 0.006, -0.02 - 0.012 * k, -0.01))
                d = np.array((math.sin(a) * 0.6, -1.0, -0.12 - 0.02 * k))
                self._blade(bm, base, d, 0.13 + 0.012 * (7 - k), 0.017, (sx, 0, 0))
            C.static_obj("%s_crow_wingmesh_%d" % (pid, sx), bm, self.m_feather, col, w)
            self.wings[sx] = w

    def _blade(self, bm, base, d, L, w, nrm):
        """One feather: a tapered, slightly curved vane with a quill."""
        d = d / np.linalg.norm(d)
        side = np.cross(d, np.asarray(nrm, float))
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(d, (0.0, 0.0, 1.0))
        side /= np.linalg.norm(side)
        up = np.cross(side, d)
        prev = None
        for i in range(6):
            q = i / 5
            c = base + d * L * q + up * 0.012 * q * q
            ww = w * math.sin(math.pi * min(1.0, 0.15 + q * 0.9)) + 0.001
            vs = (bm.verts.new(c - side * ww), bm.verts.new(c + up * 0.002), bm.verts.new(c + side * ww))
            if prev:
                bm.faces.new((prev[0], prev[1], vs[1], vs[0]))
                bm.faces.new((prev[1], prev[2], vs[2], vs[1]))
            prev = vs

    def _build_straw(self, pid, rng, col):
        """Straw tufts at the cuffs, ankles, belly gap and a torn shoulder (placed per frame), plus loose
        stalks that fall off when it moves and lie where they land."""
        self.tufts = []
        for name, n, L, spread in (("cuff_r", 30, (0.06, 0.17), 0.75), ("cuff_l", 30, (0.06, 0.17), 0.75),
                                   ("ankle_r", 26, (0.05, 0.13), 0.9), ("ankle_l", 26, (0.05, 0.13), 0.9),
                                   ("belly", 34, (0.07, 0.2), 0.85), ("shoulder", 18, (0.05, 0.12), 0.6),
                                   ("collar", 40, (0.07, 0.18), 1.1)):
            ob = C.static_obj("%s_tuft_%s" % (pid, name), tuft_bm(rng, n, L, spread), self.m_straw, col, self.root,
                              smooth=False)
            ob.rotation_mode = "QUATERNION"
            self.tufts.append(ob)
        me_bm = tuft_bm(rng, 3, (0.08, 0.13), 0.25, 0.004)
        me = bpy.data.meshes.new("%s_chaff" % pid)
        me_bm.to_mesh(me)
        me_bm.free()
        me.materials.append(self.m_straw)
        self.chaff = []
        ev = []
        for key, n in (("twitch", 5), ("unhook", 16), ("lurch", 7)):
            k = self.e.get(key)
            if not k:
                continue
            at, dur = float(k.get("at", 0)), float(k.get("dur", 1))
            for i in range(n):
                ev.append((at + rng.uniform(0.0, dur * 1.2), key, rng.random()))
        for i, (ts, key, r) in enumerate(ev):
            ob = _link(bpy.data.objects.new("%s_chaff_%d" % (pid, i), me), col, self.root)
            ob["fx"] = 1
            ob.rotation_mode = "XYZ"
            self.chaff.append({"ob": ob, "ts": ts, "key": key, "r": r, "v": (rng.uniform(-0.6, 0.6), rng.uniform(-0.2, 0.9),
                                                                             rng.uniform(0.0, 0.6)),
                               "w": (rng.uniform(-9, 9), rng.uniform(-9, 9), rng.uniform(-4, 4)),
                               "ph": rng.uniform(0, 6.28), "yaw": rng.uniform(0, 6.28), "src": rng.random()})

    def _build_fx(self, pid, col):
        self.dust = [C.disc("%s_dust%d" % (pid, k), self.m_dust, col) for k in range(3)]
        self.rings = []
        if self.water_z is not None:
            rm = _fx_material("%s_ripple" % pid, "#5b7187", 0.03, _ripple_mask)
            self.rings = [C.disc("%s_ripple%d" % (pid, k), rm, col, 160, 3, 0.955) for k in range(6)]

    def _build_lights(self, pid, col):
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 3.0, 0.0
        rl.color = hex_rgb("#b8ccff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.4, -3.4, 4.6)
        self.rim.rotation_euler = (Vector((0.0, 0.6, 1.9)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        el = bpy.data.lights.new("%s_eye_light" % pid, "POINT")
        el.color = hex_rgb("#ff7a26")
        el.energy = 0.0
        el.shadow_soft_size = 0.04
        el.volume_factor = 0.3
        self.e_light = _link(bpy.data.objects.new("%s_eye_light" % pid, el), col, self.hd)
        self.e_light.location = (0.0, 0.62, 0.05)

    # --------------------------------------------------------------------------------------------- per frame
    def place(self, t):
        P = rig.pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        self.last_t = t
        P = self.place(t)
        b = P["beats"]
        self._update_head(t, P, b)
        self._update_coat(t, P)
        self._update_arms(t, P, b)
        self._update_legs(t, P, b)
        self._update_crow(t, P, b)
        self._update_straw(t, P, b)
        self._update_glow(t, P, b)
        self._update_fx(t, P, b)
        return P

    def _update_head(self, t, P, b):
        self.hd.location = P["head"]
        self.hd.rotation_euler = P["head_rot"]
        # hat lags the head and pops on the jolt / bounces on landing
        Q = rig.pose(self.e, t - 0.09)
        dr = [a - c for a, c in zip(Q["head_rot"], P["head_rot"])]
        pop = max(0.0, b["jolt"]) * 0.03 + 0.025 * b["land"] * abs(math.sin(t * 11.0))
        self.hat.location = (0.0, -0.03, 0.175 + pop)
        self.hat.rotation_euler = (0.2 + 0.6 * dr[0], 0.16 + 0.6 * dr[1], 0.1 + 0.4 * dr[2])

    def _coat_pts(self, P, t):
        R, Cn = self.ct_rc
        v = np.linspace(0, 1, R)
        pel, neck, d, side = (np.array(P[k]) for k in ("pelvis", "neck", "spine_dir", "side"))
        fwd = np.cross(d, side)
        fwd = -fwd if fwd[1] < 0 else fwd
        knees = (np.array(P["legs"][1][1]) + np.array(P["legs"][-1][1])) / 2
        cs, rx, ry = [], [], []
        for vi in v:
            if vi <= 0.62:
                q = vi / 0.62
                c = neck + (pel - neck) * q
                rx.append(0.2 + 0.11 * _sm(q / 0.12) - 0.06 * _sm((q - 0.3) / 0.7))
                ry.append(0.15 + 0.03 * _sm(q / 0.2) - 0.01 * q)
            else:
                q = (vi - 0.62) / 0.38
                down = -d * (1 - 0.5 * q) + np.array((0.0, 0.0, -1.0)) * 0.5 * q
                down /= np.linalg.norm(down)
                c = pel + down * 0.52 * q
                c = c + np.array((0.0, 1.0, 0.0)) * 0.45 * q * max(0.0, (knees - pel)[1] - 0.05)
                rx.append(0.25 + 0.08 * q)
                ry.append(0.16 + 0.07 * q)
            cs.append(c)
        cs, rx, ry = np.array(cs), np.array(rx)[:, None], np.array(ry)[:, None]
        a0 = 0.38 * _sm((v - 0.5) / 0.2) + 0.32 * (1 - _sm(v / 0.28))
        A = a0[:, None] + (2 * math.pi - 2 * a0[:, None]) * self.ct_u[None, :]
        fold = (0.008 + 0.03 * v[:, None] ** 2) * np.sin(6 * A + 0.5 * np.sin(0.4 * t + 2 * v[:, None]))
        rxx, ryy = rx + fold, ry + fold
        lap = 0.025 * np.exp(-((A - a0[:, None]) / 0.25) ** 2) + 0.025 * np.exp(-((2 * math.pi - a0[:, None] - A) / 0.25) ** 2)
        pts = (cs[:, None, :] + side[None, None, :] * (rxx * np.sin(A))[..., None]
               + fwd[None, None, :] * ((ryy + lap) * np.cos(A))[..., None])
        hem = (v[:, None] > 0.95) * self.ct_jag[None, :]
        pts = pts + np.array((0, 0, 1.0))[None, None, :] * hem[..., None]
        return pts, cs, fwd

    def _update_coat(self, t, P):
        R, Cn = self.ct_rc
        v = np.linspace(0, 1, R)
        lags = (0.0, 0.08, 0.16, 0.24, 0.32)
        sets = [self._coat_pts(P if d == 0 else rig.pose(self.e, t - d), t)[0] for d in lags]
        out = np.empty_like(sets[0])
        for i, vi in enumerate(v):
            f = min(len(lags) - 1.0, max(0.0, (vi - 0.3) / 0.7) ** 1.3 * (len(lags) - 1))
            k0 = int(f)
            k1 = min(len(lags) - 1, k0 + 1)
            w = f - k0
            out[i] = sets[k0][i] * (1 - w) + sets[k1][i] * w
        self.coat.set(out)
        nrm = _normals(out)
        for g, (r0, r1, c0, c1) in zip(self.patches, self.patch_idx):
            g.set(out[r0:r1, c0:c1] + nrm[r0:r1, c0:c1] * 0.006)
        _, cs, fwd = self._coat_pts(P, t)
        side = np.array(P["side"])
        Rs, Cs = self.shirt_rc
        q = np.linspace(0, 1, Rs)
        ci = np.array([cs[min(R - 1, int(round(x * 0.66 * (R - 1))))] for x in q])
        A = np.linspace(-math.pi, math.pi, Cs)[None, :]
        rx = 0.18 + 0.03 * np.sin(math.pi * q)[:, None]
        ry = 0.135 + 0.02 * np.sin(math.pi * q)[:, None]
        sp = ci[:, None, :] + side[None, None] * (rx * np.sin(A))[..., None] + fwd[None, None] * (ry * np.cos(A))[..., None]
        self.shirt.set(sp)
        wi = int(0.6 * (R - 1))                                  # rope belt round the waist, over the coat
        ring = out[wi]
        cen = ring.mean(0)
        Ab = np.linspace(0, 1, 29)
        src = np.interp(Ab, np.linspace(0, 1, Cn), np.arange(Cn))
        rr = np.array([ring[int(s)] * (1 - (s - int(s))) + ring[min(Cn - 1, int(s) + 1)] * (s - int(s)) for s in src])
        rr = cen + (rr - cen) * 1.04
        d = np.array(P["spine_dir"])
        self.belt.set(np.stack([rr - d * 0.022, rr + (rr - cen) * 0.03, rr + d * 0.022]))

    def _update_arms(self, t, P, b):
        R, Cn = self.sl_rc
        Pm = rig.pose(self.e, t - 0.12)
        for sx, arm, armp in ((1, P["arm_r"], Pm["arm_r"]), (-1, P["arm_l"], Pm["arm_l"])):
            Cl = C.resample(arm, R)
            Clp = C.resample(armp, R)
            q = np.linspace(0, 1, R)
            rad = 0.085 + 0.045 * q ** 2.5
            P0, (T, N, Bn, th) = C.tube_points(Cl, rad, Cn - 1, ref=(0.0, 0.0, 1.0))
            off = P0 - Cl[:, None, :]
            hang = np.maximum(0.0, -off[..., 2] / np.maximum(rad[:, None], 1e-6))
            lag = -(Cl - Clp) * 0.9
            n = np.linalg.norm(lag, axis=-1, keepdims=True)
            lag = lag * np.minimum(1.0, 0.18 / np.maximum(n, 1e-9))
            ex = np.zeros_like(P0)
            ex[..., 2] -= (0.07 * q ** 1.5)[:, None] * hang
            ex += lag[:, None, :] * (q[:, None] * (0.3 + hang))[..., None]
            tat = self.sleeves[sx]["tat"]
            ex[-1] += T[-1][None, :] * tat[:, None] + np.array((0, 0, -0.4))[None, :] * tat[:, None]
            S = P0 + ex
            self.sleeves[sx]["g"].set(S)
            if sx < 0:
                nr = _normals(S)
                self.elbow_patch.set(S[5:9, 3:8] + nr[5:9, 3:8] * 0.006)
            self._twigs(sx, t, arm, b)
            # rope cuff at the wrist, tether to the bar while still tied
            W = np.array(C.resample(arm, 40)[33])
            Td = np.array(arm[-1]) - np.array(arm[-3])
            cuff = self.cuffs[0 if sx > 0 else 1]
            cuff.location = tuple(W)
            cuff.rotation_euler = _track(Td).to_euler()
            teth = self.tethers[0 if sx > 0 else 1]
            bar = np.array((G["post"][0] + sx * (G["bar_half"] - 0.22), G["post"][1] + 0.06, G["bar_z"] - 0.03))
            dv = W - bar
            teth.location = tuple(bar)
            teth.rotation_euler = _track(dv).to_euler()
            teth.scale = (1.0, 1.0, max(1e-3, float(np.linalg.norm(dv))))
            tied = b["un01"] < 0.04
            teth.hide_render = not tied
            self.broken[0 if sx < 0 else 1].hide_render = tied

    def _twigs(self, sx, t, arm, b):
        H = np.array(arm[-1])
        W = np.array(C.resample(arm, 40)[33])
        T = H - W
        T /= max(1e-6, np.linalg.norm(T))
        L = np.cross(T, (0.0, 0.0, 1.0))
        if np.linalg.norm(L) < 1e-3:
            L = np.array((1.0, 0.0, 0.0))
        L /= np.linalg.norm(L)
        U = np.cross(L, T)
        reach = b["lu_arm"] if sx > 0 else 0.0
        jit = 0.25 * abs(b["jolt"]) + 0.04
        F = self.fing[sx]
        pts = []
        for k in range(5):
            spread = math.radians(-34 + 17 * k) * (0.7 + 0.5 * min(1.0, reach))
            d = T * math.cos(spread) + L * math.sin(spread) * sx
            curl = 0.5 - 0.4 * min(1.0, reach) + jit * math.sin(t * 13.0 + k * 1.7)
            p = [H - T * 0.03]
            dd = d.copy()
            for j in range(5):
                ang = curl * 0.25
                dd = dd * math.cos(ang) - U * math.sin(ang)
                dd /= np.linalg.norm(dd)
                p.append(p[-1] + dd * F["len"][k] / 5 + F["kinks"][k][j])
            pts.append(np.array(p))
        F["t"].set(pts)

    def _update_legs(self, t, P, b):
        R, Cn = self.tr_rc
        Pm = rig.pose(self.e, t - 0.1)
        for sx in (1, -1):
            Hp, K, A = (np.array(x) for x in P["legs"][sx])
            Hm, Km, Am = (np.array(x) for x in Pm["legs"][sx])
            Cl = C.resample(np.array([Hp, Hp + (K - Hp) * 0.5, K, K + (A - K) * 0.5, A + np.array((0, 0, 0.04))]), R)
            Clm = C.resample(np.array([Hm, Hm + (Km - Hm) * 0.5, Km, Km + (Am - Km) * 0.5, Am + np.array((0, 0, 0.04))]), R)
            q = np.linspace(0, 1, R)
            rad = 0.11 - 0.025 * q + 0.03 * _sm((q - 0.8) / 0.2)
            P0, (T, N, Bn, th) = C.tube_points(Cl, rad, Cn - 1, ref=(0.0, 1.0, 0.0))
            ex = np.zeros_like(P0)
            lag = -(Cl - Clm) * 0.8
            nl = np.linalg.norm(lag, axis=-1, keepdims=True)
            lag = lag * np.minimum(1.0, 0.1 / np.maximum(nl, 1e-9))
            ex += lag[:, None, :] * (q ** 2)[:, None, None]
            ex += 0.012 * np.sin(5 * th[None, :] + 3 * q[:, None] + 0.4 * t)[..., None] * (P0 - Cl[:, None, :]) / rad[:, None, None]
            tat = self.trousers[sx]["tat"]
            ex[-1] += np.array((0, 0, -1.0))[None, :] * tat[:, None]
            S = P0 + ex
            self.trousers[sx]["g"].set(S)
            if sx > 0:
                nr = _normals(S)
                self.knee_patch.set(S[5:9, 5:10] + nr[5:9, 5:10] * 0.006)
            A_, pitch, yaw = P["feet"][sx]
            fe = self.feet[sx]
            fe.location = A_
            fe.rotation_euler = (pitch, 0.0, yaw)

    def _update_crow(self, t, P, b):
        c = P["crow"]
        self.crow.location = c["pos"]
        self.crow.rotation_euler = (c["pitch"], 0.0, c["yaw"])
        self.crow_head.rotation_euler = (0.15 * math.sin(t * 1.7) * (1 - c["F"]), 0.0, c["head_yaw"])
        sp = min(1.0, c["F"] * 3.0)
        for sx, w in self.wings.items():
            w.rotation_euler = (0.0, -sx * c["wing"], sx * 1.25 * sp)

    def _update_straw(self, t, P, b):
        arm_r, arm_l = np.array(P["arm_r"]), np.array(P["arm_l"])
        d = np.array(P["spine_dir"])
        side = np.array(P["side"])
        fwd = np.cross(d, side)
        fwd = -fwd if fwd[1] < 0 else fwd
        wob = 0.12 * math.sin(t * 2.3) + 0.25 * b["jolt"]
        sites = []
        for arm in (arm_r, arm_l):
            Wc = C.resample(arm, 40)[33]
            dirv = arm[-1] - arm[-3]
            sites.append((Wc + dirv / max(1e-6, np.linalg.norm(dirv)) * 0.01, dirv))
        for sx in (1, -1):
            A_ = np.array(P["legs"][sx][2])
            sites.append((A_ + np.array((0, 0, 0.07)), np.array((0.15 * sx, 0.1, -1.0))))
        pel = np.array(P["pelvis"])
        sites.append((pel + d * 0.22 + fwd * 0.12, fwd + d * 0.2))
        sites.append((np.array(P["shoulders"][1]) + d * 0.03 + fwd * 0.04, d + side * 0.5 + fwd * 0.3))
        sites.append((np.array(P["neck"]) - d * 0.04, d + fwd * 0.2))
        for ob, (p, dv) in zip(self.tufts, sites):
            ob.location = tuple(p)
            q = _track(dv).to_quaternion()
            ob.rotation_quaternion = q @ Matrix.Rotation(wob * 0.3, 3, "X").to_quaternion()
        # loose stalks: fall with drag, flutter, tumble, land flat (or float on the water)
        s = float(self.e.get("scale", 1.0))
        gz = (self.ground_w - float((self.e.get("pos") or [0, 0, 0])[2])) / s
        for c in self.chaff:
            ob = c["ob"]
            tau = t - c["ts"]
            if tau < 0:
                ob.hide_render = True
                continue
            ob.hide_render = False
            Q = rig.pose(self.e, c["ts"])
            src = np.array(Q["arm_r"][-2] if c["src"] < 0.3 else Q["arm_l"][-2] if c["src"] < 0.6 else
                           Q["pelvis"] if c["src"] < 0.8 else Q["neck"])
            if c["key"] == "twitch":
                src = np.array(Q["neck"])
            vt, k = 0.75, 2.2
            vx, vy, vz = c["v"]
            zf = src[2] + vz * (1 - math.exp(-k * tau)) / k - vt * (tau - (1 - math.exp(-k * tau)) / k)
            dr = (1 - math.exp(-1.5 * tau)) / 1.5
            x = src[0] + vx * dr + 0.05 * math.sin(5.0 * tau + c["ph"])
            y = src[1] + vy * dr + 0.05 * math.cos(4.3 * tau + c["ph"])
            if zf <= gz + 0.004:
                if self.water_z is not None:
                    tl = max(0.0, tau - (src[2] - gz) / vt)
                    ob.location = (x + 0.03 * tl, y + 0.02 * tl, gz + 0.003 + 0.003 * math.sin(2.0 * t + c["ph"]))
                else:
                    ob.location = (x, y, gz + 0.004)
                ob.rotation_euler = (math.pi / 2, 0.0, c["yaw"])
            else:
                ob.location = (x, y, zf)
                w = c["w"]
                ob.rotation_euler = (w[0] * tau, w[1] * tau, w[2] * tau)

    def _update_glow(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        aw = b["awake01"]
        fl = 0.86 + 0.08 * math.sin(t * 11.3) * math.sin(t * 6.1) + 0.06 * math.sin(t * 23.0)
        flare = max(0.0, b["jolt"]) * 14.0 + 5.0 * b["land"] + 6.0 * max(0.0, b["lu"] - 0.5)
        eye = (1.2 + 12.0 * smooth((aw - 0.2) / 0.5) + flare) * fl
        mats = self.knob_mats
        C.knob(mats, "EYE_GLOW", eye)
        C.knob(mats, "MOUTH_GLOW", 0.5 * eye)
        C.knob(mats, "SACK_GLOW", 0.25 * eye)
        C.knob(mats, "SACK_GLOW_T", t * 0.5)
        C.knob(mats, "CROW_EYE", 2.5 + 3.0 * P["crow"]["F"])
        self.e_light.data.energy = 0.4 * s * s * eye
        self.rim.data.energy = 520.0 * s * s * (0.45 + 0.55 * aw)

    def _update_fx(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        un, lu = self.e.get("unhook"), self.e.get("lurch")
        events = []
        if un:
            events.append((float(un["at"]) + float(un.get("dur", 1.0)) * 0.85, P["feet"][1][0], P["feet"][-1][0], 1.0))
        if lu:
            events.append((float(lu["at"]) + 0.62 * float(lu.get("dur", 1.0)), P["feet"][1][0], None, 0.6))
            events.append((float(lu["at"]) + float(lu.get("dur", 1.0)), P["feet"][-1][0], None, 0.4))
        for k, disc in enumerate(self.dust):
            disc.hide_render = True
        if self.water_z is None:
            for k, (te, f1, f2, amp) in enumerate(events[:3]):
                tau = t - te
                disc = self.dust[k]
                if not 0.0 < tau < 2.6:
                    continue
                f = np.array(f1) if f2 is None else (np.array(f1) + np.array(f2)) / 2
                w = pieces.to_world(P, (f[0], f[1], 0.0))
                r = (0.35 + 1.5 * amp * (1 - math.exp(-tau / 0.5))) * s
                disc.location = (w[0], w[1], self.ground_w + 0.05 * s)
                disc.scale = (r, r * 0.85, 1.0)
                disc.color = (1, 1, 1, 0.75 * amp * (1 - tau / 2.6) ** 1.6)
                disc.hide_render = False
            C.knob(self.knob_mats, "MIST_T", t)
            return
        # on water: rings spread from the post always, and from the feet where it lands and steps
        post = pieces.to_world(P, (G["post"][0], G["post"][1], 0.0))
        for k, ring in enumerate(self.rings):
            if k < 2:
                ph = (t * 0.25 + k * 0.5) % 1.0
                R = (0.2 + 1.4 * ph) * s
                ring.location = (post[0], post[1], self.ground_w + 0.01)
                al = 0.35 * (1 - ph) ** 1.5 * min(1.0, ph * 6)
            else:
                j = k - 2
                if j >= len(events):
                    ring.hide_render = True
                    continue
                te, f1, f2, amp = events[j]
                tau = t - te
                if not 0.0 < tau < 2.4:
                    ring.hide_render = True
                    continue
                f = np.array(f1) if f2 is None else (np.array(f1) + np.array(f2)) / 2
                w = pieces.to_world(P, (f[0], f[1], 0.0))
                R = (0.3 + 2.4 * amp * (1 - math.exp(-tau / 0.7))) * s
                ring.location = (w[0], w[1], self.ground_w + 0.01)
                al = 0.6 * amp * (1 - tau / 2.4) ** 1.5
            ring.scale = (R, R, 1.0)
            ring.color = (1, 1, 1, al)
            ring.hide_render = al < 0.01


BUILDER = ScarecrowWraith
