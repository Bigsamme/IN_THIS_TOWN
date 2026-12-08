"""stilt_walker (Blender side): a small hunched thing carried six metres up on four jointed stilt legs, in a
long trailing coat, a pale porcelain mask with burning eye slits under a tall cowl. Rig:
scenekit/kinds/stilt_walker.py.

Layers: the legs are charred lacquered poles with rag bindings at the joints and iron-shod points, iron knee and
ankle collars, rag strips hanging from the knees that swing late; the body is a hunched torso with a spine of
knuckles under a long coat whose collar stands up round the cowl, whose hem is torn into long tatters and which
tents over the thighs where they leave it and pools on the ground when it crouches. Thin bony arms with long
fingers held together in front (praying) reach at the lens on the lean. The mask (the macro target) is a real
shell with a rim, glazed porcelain with a crackle network, chips and black tear streaks running from two slanted
slits that burn green-white, under a pointed cowl. Secondary motion: the coat rows read the body a moment
earlier, the head lags the body, knee rags lag their knees, the planted leg shudders. Ground: dust where feet
plant (ripple rings on water, and rings around the feet while it stands in water); the coat hem pools on the
ground. A cold rim light and a green mask light.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import HeroPiece, _fx_material, _link, _ripple_mask, _Tubes, angler_bone_material
from ..common import hex_rgb, smooth, wave
from ..kinds import stilt_walker as rig
from . import _cloth_a as C

G = rig.G
LEGS = rig.LEGS


def _sm(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _poly(pts, n):
    return C.resample(np.array(pts, float), n)


class StiltWalker(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "walker")
        self.rng = rng = random.Random(entry.get("seed", 59))
        s = float(entry.get("scale", 1.0))
        self.gz = ((float(water_z) if water_z is not None else float((entry.get("pos") or [0, 0, 0])[2]))
                   - float((entry.get("pos") or [0, 0, 0])[2])) / s
        self.m_coat = C.cloth_material("%s_coat" % pid, pale="#3c3a40", dark="#141317", stain="#262a1f", hem="#08080a",
                                       glow="#9aff7a", knob="COAT_GLOW", sss=0.15, aspect=(8.0, 4.0), coat=0.25,
                                       sheen="#b8c0d8")
        self.m_cowl = C.cloth_material("%s_cowl" % pid, pale="#2c2a30", dark="#0e0d10", stain="#1e2219", hem="#060607",
                                       glow="#9aff7a", knob="COWL_GLOW", sss=0.1, aspect=(4.0, 3.0), coat=0.2)
        self.m_mask = C.mask_material("%s_mask" % pid)
        self.m_mask_back = C.void_material("%s_mask_back" % pid, "#2a5a2a", "SLIT_GLOW")
        self.m_leg = C.stilt_material("%s_stilt" % pid)
        self.m_iron = C.iron_material("%s_iron" % pid)
        self.m_bone = angler_bone_material("%s_bone" % pid, ((0.0, "#2a2826"), (0.4, "#6e6a60"), (0.85, "#a8a294"),
                                                            (1.0, "#1e1a16")), rough=0.45, sss=0.3, coat=0.4)
        self.m_rag = C.cloth_material("%s_rag" % pid, pale="#5a5448", dark="#221f1a", stain="#2e3322", hem="#0f0e0c",
                                      glow="#000000", knob="RAG_GLOW", sss=0.2, aspect=(1.0, 4.0))
        self.m_dust = C.mist_disc_material("%s_dust" % pid, "#7f7a70")
        self._build_body(pid, rng, col)
        self._build_head(pid, rng, col)
        self._build_legs(pid, rng, col)
        self._build_fx(pid, col)
        self._build_lights(pid, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    # ---------------------------------------------------------------------------------------------- build
    def _build_body(self, pid, rng, col):
        self.body = _link(bpy.data.objects.new("%s_body" % pid, None), col, self.root)
        bm = bmesh.new()
        C.ball(bm, (0, 0, 0.05), 1.0, (0.3, 0.27, 0.42), 20, 12)
        C.ball(bm, (0, -0.08, 0.32), 1.0, (0.26, 0.24, 0.2), 16, 10)                    # hump
        for k in range(7):                                                              # spine knuckles
            C.ball(bm, (0, -0.24 - 0.03 * math.sin(k * 0.6), 0.42 - 0.12 * k), 0.045, segs=10, rings=6)
        C.static_obj("%s_torso" % pid, bm, self.m_coat, col, self.body)
        self.neck = _Tubes("%s_neck" % pid, [np.linspace(0.07, 0.05, 5)], 10, self.m_bone, col, self.root)
        self.ct_rc = (28, 45)
        R, Cn = self.ct_rc
        jag = np.array([rng.uniform(-0.35, 0.05) + (0.55 if rng.random() < 0.18 else 0.0) for _ in range(Cn)])
        jag = 0.5 * jag + 0.25 * np.roll(jag, 1) + 0.25 * np.roll(jag, -1)
        jag[-1] = jag[0]
        self.ct_jag = jag
        glow = np.outer(np.linspace(0, 1, R) ** 14 * 0.25, np.ones(Cn))
        self.coat = C.Grid("%s_coat" % pid, R, Cn, self.m_coat, col, self.root, glow=glow)
        self.collar = C.Grid("%s_collar" % pid, 6, Cn, self.m_coat, col, self.root)
        self.arms = {}
        q = np.linspace(0, 1, 7)
        for sx in (1, -1):
            fr = [0.012 * (1 - 0.6 * q[:-1])] * 4
            self.arms[sx] = {"arm": _Tubes("%s_arm_%d" % (pid, sx), [np.linspace(0.038, 0.022, G["arm_n"] - 1)], 8,
                                           self.m_bone, col, self.root),
                             "fing": _Tubes("%s_fingers_%d" % (pid, sx), fr, 6, self.m_bone, col, self.root),
                             "sleeve": C.Grid("%s_sleeve_%d" % (pid, sx), 7, 13, self.m_coat, col, self.root),
                             "len": [rng.uniform(0.2, 0.27) for _ in range(4)],
                             "tat": np.array([rng.uniform(0.0, 0.12) for _ in range(13)])}

    def _build_head(self, pid, rng, col):
        self.hd = _link(bpy.data.objects.new("%s_head" % pid, None), col, self.root)
        R, Cn = 44, 31
        v = np.linspace(0, 1, R)[:, None]
        u = np.linspace(0, 1, Cn)[None, :]
        vv = np.clip(v, 0, 1)
        W = 0.17 * np.sin(np.pi * np.clip(0.04 + vv * 0.96, 0, 1)) ** 0.55 * (1 - 0.35 * np.clip((vv - 0.6) / 0.4, 0, 1))
        x = (u - 0.5) * 2 * W
        xn = (u - 0.5) * 2
        bulge = 0.085 * (1 - xn ** 2) * np.sin(np.pi * np.clip(0.05 + vv * 0.9, 0, 1)) ** 0.6
        nose = 0.03 * np.exp(-((u - 0.5) / 0.07) ** 2) * np.exp(-((v - 0.55) / 0.12) ** 2)
        brow = 0.018 * np.exp(-((v - 0.33) / 0.05) ** 2) * (1 - xn ** 2)
        cheek = 0.012 * np.exp(-((np.abs(u - 0.5) - 0.28) / 0.08) ** 2) * np.exp(-((v - 0.62) / 0.1) ** 2)
        y = 0.12 + bulge + nose + brow + cheek
        z = 0.24 - 0.5 * v
        # sink the slits a few millimetres (the shader draws them; this gives them a real lip)
        sl = np.zeros_like(y)
        for ue, ve, su in ((0.33, 0.4, 1.0), (0.67, 0.4, -1.0)):
            du = (u - ue) / 0.13
            dv = (v - ve - (du * 0.045 * su + du * du * 0.012)) / 0.022
            sl = np.maximum(sl, np.clip(1.6 - (du ** 2 + dv ** 2), 0, 1))
        y = y - 0.006 * sl
        P = np.stack(np.broadcast_arrays(x, y, z), -1)
        self.mask = C.Grid("%s_mask" % pid, R, Cn, self.m_mask, col, self.hd)
        self.mask.set(P)
        back = P.copy()
        back[..., 1] -= 0.014
        mb = C.Grid("%s_mask_back" % pid, R, Cn, self.m_mask_back, col, self.hd)
        mb.set(back)
        border = np.concatenate([P[0, :], P[1:, -1], P[-1, ::-1][1:], P[::-1, 0][1:]])
        border = C.resample(np.vstack([border, border[:1]]), 120)
        bp, _ = C.tube_points(border - np.array((0, 0.007, 0)), np.full(len(border), 0.008), 6, ref=(0.0, 1.0, 0.0))
        rim = C.Grid("%s_mask_rim" % pid, len(border), 7, self.m_mask, col, self.hd)
        rim.set(bp)
        # the cowl: a tall pointed hood whose opening frames the mask, its brim rolled
        Rh, Ch = 20, 37
        vh = np.linspace(0, 1, Rh)[:, None]
        a0 = 0.62 * _sm((vh - 0.1) / 0.25) * (1 - _sm((vh - 0.75) / 0.25))
        A = a0 + (2 * math.pi - 2 * a0) * np.linspace(0, 1, Ch)[None, :]
        el = np.radians(90.0 - 160.0 * vh)
        rad = 0.25 * (1 + 0.3 * _sm((vh - 0.55) / 0.45))
        hx = rad * np.cos(el) * np.sin(A)
        hy = rad * np.cos(el) * np.cos(A) * 1.05 - 0.02
        hz = 0.05 + rad * np.sin(el) * 1.2
        tip = np.exp(-((A - math.pi) / 0.9) ** 2) * np.exp(-(vh / 0.32) ** 2)
        hy = hy - 0.45 * tip
        hz = hz + 0.35 * tip
        ew = (np.exp(-((A - a0) / 0.3) ** 2) + np.exp(-((2 * math.pi - a0 - A) / 0.3) ** 2)) * (a0 > 0.02)
        hy = hy + 0.06 * ew
        H = np.stack(np.broadcast_arrays(hx, hy, hz), -1)
        cowl = C.Grid("%s_cowl" % pid, Rh, Ch, self.m_cowl, col, self.hd)
        cowl.set(H)
        bm = bmesh.new()
        C.ball(bm, (0, -0.02, 0.0), 1.0, (0.16, 0.13, 0.22), 16, 10)
        C.static_obj("%s_head_void" % pid, bm, C.void_material("%s_void" % pid, "#2a5a2a", "SLIT_GLOW"), col, self.hd)

    def _build_legs(self, pid, rng, col):
        n = 17
        q = np.linspace(0, 1, n - 1)
        r = np.where(q < 0.45, 0.09 - 0.03 * q / 0.45, np.where(q < 0.86, 0.06 - 0.022 * (q - 0.45) / 0.41,
                                                               0.036 - 0.03 * (q - 0.86) / 0.14))
        self.legs = _Tubes("%s_legs" % pid, [r] * 4, 10, self.m_leg, col, self.root)
        bm = bmesh.new()
        C.torus(bm, (0, 0, 0), 0.085, 0.022, "Z", 16, 8)
        C.torus(bm, (0, 0, 0.05), 0.08, 0.016, "Z", 16, 6)
        for k in range(6):
            a = k * math.pi / 3
            C.ball(bm, (0.1 * math.cos(a), 0.1 * math.sin(a), 0.025), 0.012, segs=6, rings=4)
        self.collars = []
        for i in range(8):
            ob = C.static_obj("%s_collar_%d" % (pid, i), bm.copy(), self.m_iron, col, self.root)
            self.collars.append(ob)
        bm.free()
        self.rags = []
        for i in range(4):
            g = C.Grid("%s_knee_rag_%d" % (pid, i), 9, 3, self.m_rag, col, self.root)
            self.rags.append({"g": g, "L": rng.uniform(0.7, 1.2), "w": rng.uniform(0.09, 0.15), "ph": rng.uniform(0, 6)})

    def _build_fx(self, pid, col):
        self.dust = [C.disc("%s_dust%d" % (pid, k), self.m_dust, col) for k in range(5)]
        self.rings = []
        if self.water_z is not None:
            rm = _fx_material("%s_ripple" % pid, "#5b7187", 0.03, _ripple_mask)
            self.rings = [C.disc("%s_ripple%d" % (pid, k), rm, col, 120, 3, 0.955) for k in range(9)]

    def _build_lights(self, pid, col):
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 4.0, 0.0
        rl.color = hex_rgb("#b8ccff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.5, -5.0, 9.0)
        self.rim.rotation_euler = (Vector((0.0, 0.5, 5.0)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        ml = bpy.data.lights.new("%s_mask_light" % pid, "POINT")
        ml.color = hex_rgb("#a8ff80")
        ml.energy = 0.0
        ml.shadow_soft_size = 0.05
        ml.volume_factor = 0.3
        self.m_light = _link(bpy.data.objects.new("%s_mask_light" % pid, ml), col, self.hd)
        self.m_light.location = (0.0, 0.75, -0.5)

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
        self.body.location = P["body"]
        self.body.rotation_mode = "QUATERNION"
        self.body.rotation_quaternion = Matrix(np.array(P["body_R"]).tolist()).to_quaternion()
        self.hd.location = P["head"]
        self.hd.rotation_mode = "QUATERNION"
        self.hd.rotation_quaternion = Matrix(np.array(P["head_R"]).tolist()).to_quaternion()
        self.neck.set([C.resample(np.array(P["neck"], float), 6)])
        self._update_legs(t, P, b)
        self._update_coat(t, P)
        self._update_arms(t, P, b)
        self._update_glow(t, P, b)
        self._update_fx(t, P, b)
        return P

    def _leg_pts(self, L):
        hip, knee, ankle, foot = (np.array(x) for x in L)
        a = np.linspace(0, 1, 7)[:-1, None]
        seg1 = hip + (knee - hip) * a
        seg2 = knee + (ankle - knee) * a
        seg3 = ankle + (foot - ankle) * np.linspace(0, 1, 5)[:, None]
        return np.vstack([seg1, seg2, seg3])

    def _update_legs(self, t, P, b):
        pts = [self._leg_pts(P["legs"][k]) for k in LEGS]
        self.legs.set(pts)
        Pm = rig.pose(self.e, t - 0.18)
        for i, k in enumerate(LEGS):
            hip, knee, ankle, foot = (np.array(x) for x in P["legs"][k])
            for j, (p, d) in enumerate(((knee, ankle - knee), (ankle, foot - ankle))):
                ob = self.collars[2 * i + j]
                ob.location = tuple(p)
                ob.rotation_mode = "QUATERNION"
                ob.rotation_quaternion = Vector(d).normalized().to_track_quat("Z", "Y")
            # knee rags: hang from the knee, swing late
            r = self.rags[i]
            km = np.array(Pm["legs"][k][1])
            vel = knee - km
            qn = np.linspace(0, 1, 9)[:, None]
            down = np.array((0.0, 0.0, -1.0)) - vel * 1.6
            down /= np.linalg.norm(down)
            sw = 0.08 * np.sin(2 * math.pi * (0.6 * t - qn) + r["ph"])
            cen = knee + down * r["L"] * qn + np.array((1.0, 0.0, 0.0)) * sw * qn + np.array((0.0, 1.0, 0.0)) * sw * 0.5 * qn
            side = np.cross(down, (0.0, 0.0, 1.0)) if abs(down[2]) < 0.99 else np.array((1.0, 0.0, 0.0))
            side = side / max(1e-6, np.linalg.norm(side)) if np.linalg.norm(side) > 1e-6 else np.array((1.0, 0.0, 0.0))
            w = r["w"] * (1 - 0.5 * qn)
            r["g"].set(np.stack([cen - side * w, cen, cen + side * w], 1))

    def _coat_pts(self, P):
        R, Cn = self.ct_rc
        v = np.linspace(0, 1, R)[:, None]
        B = np.array(P["body"])
        BR = np.array(P["body_R"])
        ax = BR @ np.array((0.0, 0.0, 1.0))
        fw = BR @ np.array((0.0, 1.0, 0.0))
        sd = BR @ np.array((1.0, 0.0, 0.0))
        A = np.linspace(-math.pi, math.pi, Cn)[None, :]
        top = B + ax * 0.42
        L = 4.1 + 0.35 * (1 - np.cos(A)) / 2 + 1.6 * self.ct_jag[None, :]
        # rows run down the body axis, then turn to hang straight down
        s = v * L
        bodyz = np.minimum(s, 0.75)
        hang = np.maximum(s - 0.75, 0.0)
        r = 0.34 + 0.08 * _sm(v / 0.15) + 0.6 * _sm((v - 0.2) / 0.8) + 0.03 * np.sin(5 * A + 2 * v)
        fold = (0.01 + 0.06 * v ** 2) * np.sin(7 * A + 0.6 * np.sin(0.3 * 1.0 + 3 * v))
        rr = r + fold
        cen = top[None, None, :] - ax[None, None, :] * bodyz[..., None] - np.array((0, 0, 1.0))[None, None, :] * hang[..., None]
        cen = cen - fw[None, None, :] * 0.25 * hang[..., None] / 3.0
        pts = cen + sd[None, None, :] * (rr * np.sin(A))[..., None] + fw[None, None, :] * (rr * np.cos(A) * 0.85)[..., None]
        return pts

    def _collide(self, pts, segs, rad):
        flat = pts.reshape(-1, 3)
        for a, b in segs:
            a, b = np.asarray(a), np.asarray(b)
            ab = b - a
            u = np.clip(((flat - a) @ ab) / max(1e-9, ab @ ab), 0, 1)
            cp = a + u[:, None] * ab
            dv = flat - cp
            dist = np.linalg.norm(dv, axis=1)
            push = np.maximum(0.0, rad - dist)
            flat = flat + dv / np.maximum(dist, 1e-6)[:, None] * push[:, None]
        return flat.reshape(pts.shape)

    def _update_coat(self, t, P):
        R, Cn = self.ct_rc
        lags = (0.0, 0.1, 0.2, 0.3, 0.42)
        sets = [self._coat_pts(P if d == 0 else rig.pose(self.e, t - d)) for d in lags]
        v = np.linspace(0, 1, R)
        out = np.empty_like(sets[0])
        for i, vi in enumerate(v):
            f = min(len(lags) - 1.0, max(0.0, (vi - 0.15) / 0.85) ** 1.2 * (len(lags) - 1))
            k0 = int(f)
            k1 = min(len(lags) - 1, k0 + 1)
            w = f - k0
            out[i] = sets[k0][i] * (1 - w) + sets[k1][i] * w
        A = np.linspace(-math.pi, math.pi, Cn)[None, :]
        out[..., 0] += 0.05 * v[:, None] ** 2 * np.sin(2 * math.pi * (0.35 * t - v[:, None]) + 2 * A)
        segs = []
        for k in LEGS:
            hip, knee, ankle, foot = P["legs"][k]
            segs.append((hip, knee))
        out = self._collide(out, segs, 0.13)
        z = out[..., 2]                                                            # pools on the ground
        under = np.maximum(0.0, self.gz + 0.04 - z)
        cen = np.array(P["body"])
        radial = out[..., :2] - cen[None, None, :2]
        rn = np.linalg.norm(radial, axis=-1, keepdims=True)
        out[..., :2] += radial / np.maximum(rn, 1e-6) * under[..., None] * 0.7
        out[..., 2] = np.maximum(z, self.gz + 0.04)
        self.coat.set(out)
        # stand-up collar round the cowl
        top = out[0]
        B = np.array(P["body"])
        BR = np.array(P["body_R"])
        ax = BR @ np.array((0.0, 0.0, 1.0))
        rows = []
        for i in range(6):
            qq = i / 5
            c = B + ax * 0.42
            rows.append(c + (top - c) * (1.0 - 0.15 * qq) + ax * 0.32 * qq)
        self.collar.set(np.array(rows[::-1]))

    def _update_arms(self, t, P, b):
        for sx in (1, -1):
            pts = np.array(P["arms"][sx])
            A = self.arms[sx]
            A["arm"].set([pts])
            Cl = C.resample(pts[: G["arm_n"] // 2 + 2], 7)
            sl, (T, N, Bn, th) = C.tube_points(Cl, np.linspace(0.08, 0.1, 7), 12, ref=(0.0, 0.0, 1.0))
            off = sl - Cl[:, None, :]
            hang = np.maximum(0.0, -off[..., 2]) / 0.1
            ex = np.zeros_like(sl)
            ex[..., 2] -= 0.05 * np.linspace(0, 1, 7)[:, None] * hang
            ex[-1] += np.array((0, 0, -1.0))[None, :] * A["tat"][:, None]
            A["sleeve"].set(sl + ex)
            H = pts[-1]
            Tn = H - pts[-2]
            Tn /= max(1e-6, np.linalg.norm(Tn))
            L = np.cross(Tn, (0.0, 0.0, 1.0))
            L = L / max(1e-6, np.linalg.norm(L)) if np.linalg.norm(L) > 1e-6 else np.array((1.0, 0.0, 0.0))
            U = np.cross(L, Tn)
            curl = 0.55 - 0.45 * min(1.0, b["lean"]) + 0.06 * math.sin(t * 1.7 + sx)
            fl = []
            for k in range(4):
                spread = math.radians(-18 + 12 * k) * (0.5 + 0.8 * min(1.0, b["lean"]))
                d = Tn * math.cos(spread) + L * math.sin(spread) * sx
                p = [H]
                dd = d.copy()
                for j in range(6):
                    ang = curl * (0.12 + 0.07 * j) + 0.05 * math.sin(t * 2.3 + k + j)
                    dd = dd * math.cos(ang) - U * math.sin(ang)
                    dd /= np.linalg.norm(dd)
                    p.append(p[-1] + dd * A["len"][k] / 6)
                fl.append(np.array(p))
            A["fing"].set(fl)

    def _update_glow(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        fl = 0.88 + 0.07 * math.sin(t * 9.3) * math.sin(t * 5.1) + 0.05 * math.sin(t * 21.0)
        g = (1.0 + 11.0 * smooth((b["unfold01"] - 0.3) / 0.6) + 9.0 * b["lean"]) * fl
        mats = self.knob_mats
        C.knob(mats, "SLIT_GLOW", g)
        C.knob(mats, "SLIT_GLOW_T", t * 0.6)
        C.knob(mats, "COAT_GLOW", 0.15 + 0.2 * b["lean"])
        C.knob(mats, "COAT_GLOW_T", t * 0.3)
        C.knob(mats, "COWL_GLOW", 0.0)
        C.knob(mats, "MIST_T", t)
        self.m_light.data.energy = 0.14 * s * s * g
        self.rim.data.energy = 1400.0 * s * s * (0.3 + 0.7 * b["unfold01"])

    def _update_fx(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        uf, st = self.e.get("unfold"), self.e.get("step")
        ev = []
        if uf:
            te = float(uf["at"]) + 0.7 * float(uf.get("dur", 1.0))
            for k in LEGS:
                ev.append((te, k, 0.7))
        if st:
            ev.append((float(st["at"]) + 0.75 * float(st.get("dur", 1.0)), (1, 1), 1.0))
        gw = self.gz * s + float((self.e.get("pos") or [0, 0, 0])[2])
        for d in self.dust:
            d.hide_render = True
        if self.water_z is None:
            for i, (te, k, amp) in enumerate(ev[:5]):
                tau = t - te
                if not 0.0 < tau < 2.4:
                    continue
                f = P["legs"][k][3]
                w = pieces.to_world(P, (f[0], f[1], 0.0))
                r = (0.25 + 1.2 * amp * (1 - math.exp(-tau / 0.45))) * s
                d = self.dust[i]
                d.location = (w[0], w[1], gw + 0.04 * s)
                d.scale = (r, r, 1.0)
                d.color = (1, 1, 1, 0.7 * amp * (1 - tau / 2.4) ** 1.5)
                d.hide_render = False
            return
        for i, ring in enumerate(self.rings):
            if i < 4:
                f = P["legs"][LEGS[i]][3]
                ph = (t * 0.3 + i * 0.25) % 1.0
                R = (0.15 + 0.9 * ph) * s
                al = 0.4 * (1 - ph) ** 1.5 * min(1.0, ph * 6) * (1.0 if f[2] < 0.05 else 0.0)
            else:
                j = i - 4
                if j >= len(ev):
                    ring.hide_render = True
                    continue
                te, k, amp = ev[j]
                tau = t - te
                if not 0.0 < tau < 2.2:
                    ring.hide_render = True
                    continue
                f = P["legs"][k][3]
                R = (0.2 + 2.0 * amp * (1 - math.exp(-tau / 0.6))) * s
                al = 0.6 * amp * (1 - tau / 2.2) ** 1.5
            w = pieces.to_world(P, (f[0], f[1], 0.0))
            ring.location = (w[0], w[1], gw + 0.01)
            ring.scale = (R, R, 1.0)
            ring.color = (1, 1, 1, al)
            ring.hide_render = al < 0.01


BUILDER = StiltWalker
