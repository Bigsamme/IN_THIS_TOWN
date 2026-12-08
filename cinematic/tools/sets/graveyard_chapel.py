"""graveyard_chapel: a moonlit village churchyard. Ground z = 0, the lane runs along x at y -22..-15, the lych
gate stands in the boundary wall at y = -13 and a gravel path runs north (+y) to a stone chapel whose front
gable (y = 12) carries a big lit stained-glass window over the door; a bell tower with an open belfry, a
swinging bell, a spire and a turning weathervane stands at its front-left corner. Headstones of seven kinds
lean in rows on both sides (a clearing right of the path, x 3.5..9, y -1..4.5, is where the lantern ghost
rises), railed family plots, an open grave, yews, gas lamps along the path, grave candles, low mist, a
treeline and a hillside village behind, the moon in a cloud break beside the spire."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

D2R = math.pi / 180.0


def _mats(kit, K):
    M = {}
    M["wall"] = kit.mat("gy_wall", "#5d5b53", 0.86, kind="stone", tile=0.6, bump=0.55, rand_tint=0.25, moss=1.0,
                        moss_z=0.15, moss_band=0.7, moss_top=0.8, streaks=0.4, macro=0.5)
    M["chapel"] = kit.mat("gy_chapel", "#76736a", 0.84, kind="stone", tile=0.75, bump=0.5, streaks=0.75,
                          streak_period=2.2, streak_offset=0.4, moss=0.8, moss_z=0.2, moss_band=0.8, macro=0.55,
                          grime=0.55)
    M["ashlar"] = kit.mat("gy_ashlar", "#9a9384", 0.78, kind="stone", tile=2.2, bump=0.3, rand_tint=0.3,
                          streaks=0.4, streak_period=1.5, moss_top=0.5, moss=0.4)
    M["slate"] = kit.mat("gy_slate", "#2b3036", 0.55, kind="tiles", tile=0.32, bump=0.45, rand_tint=0.35,
                         moss=0.5, moss_top=0.5, streaks=0.4, streak_period=1.6)
    M["clay"] = kit.mat("gy_clay_tiles", "#5b3025", 0.7, kind="tiles", tile=0.22, bump=0.5, rand_tint=0.4,
                        moss_top=0.7, moss=0.6)
    M["timber"] = kit.mat("gy_timber", "#3b2b1f", 0.8, kind="wood", tile=0.6, bump=0.5, rand_tint=0.4, moss=0.5,
                          moss_z=0.1, moss_band=0.6)
    M["door"] = kit.mat("gy_door", "#3a2418", 0.7, kind="wood", tile=0.5, bump=0.45, rand_tint=0.3)
    M["head"] = kit.mat("gy_headstone", "#7d7a72", 0.82, kind="stone", tile=0.45, bump=0.5, rand_tint=0.55,
                        palette=["#8d8a80", "#6c716d", "#a09a8c", "#5b5d59", "#b3ad9f", "#7e7a6b"],
                        moss=1.0, moss_z=0.05, moss_band=0.45, moss_top=0.9, streaks=0.6, streak_period=0.9)
    M["marble"] = kit.mat("gy_marble", "#c9c6bd", 0.35, kind="stone", tile=0.9, bump=0.2, rand_tint=0.35,
                          streaks=0.7, streak_period=0.8, moss=0.6, moss_z=0.05, moss_band=0.3)
    M["lead"] = kit.mat("gy_lead", "#16181a", 0.45, metallic=0.6)
    M["stained"] = kit.mat("gy_stained", "#f0e6d0", 0.35, emit=7.0, emit_color="#ffd9a0", emit_rand=0.55,
                           emit_palette=["#d8242e", "#2a50e0", "#f0b832", "#2fa84c", "#9038d0", "#f06a1e", "#1fa0c8"],
                           palette=["#8a1a20", "#1c2f80", "#9a7020", "#1d6030", "#5a2480", "#9a4010", "#156078"])
    M["win_warm"] = kit.mat("gy_win_warm", "#ffd9a0", 0.35, emit=5.0, emit_color="#ffae5a", emit_rand=0.4)
    M["earth"] = KA.ground_material(kit, "gy_earth", "#1d1610", "#2c2118", "#3a2c1f", 0.9, 0.6, 0.6)
    M["grass"] = KA.ground_material(kit, "gy_grass", "#1a2417", "#28361f", "#3c4b2c", 0.9, 0.25, 0.45, tufts=0.7)
    M["gravel"] = kit.wet(KA.ground_material(kit, "gy_gravel", "#57524b", "#706a61", "#8b8479", 0.75, 0.9, 0.6,
                                             speck="#a8a090"), 0.55, 0.35, 0.5)
    M["lane"] = kit.wet(KA.ground_material(kit, "gy_lane", "#1e1f21", "#2a2a2a", "#38362f", 0.6, 0.4, 0.25,
                                           speck="#4a4740"), 0.7, 0.55, 0.4)
    M["iron"] = K.fgm(kit, "iron_dark")
    return M


# ------------------------------------------------------------------------------------------------ chapel
def chapel(kit, K, B, M, rng):
    x0, x1, y0, y1, H, ridge = -4.0, 4.0, 12.0, 28.0, 6.0, 10.6
    bm = K.new_bm()                                                        # nave walls (one SOLID shell)
    K.bm_box(bm, (0, (y0 + y1) / 2, H / 2), (x1 - x0, y1 - y0, H))
    K.bm_poly_slab(bm, [(x1, y0, H), (0, y0, ridge), (x0, y0, H)], y1 - y0, mi=0)          # gable volume
    K.bm_box(bm, (0, (y0 + y1) / 2, 0.25), (x1 - x0 + 0.3, y1 - y0 + 0.3, 0.5), mi=1)      # plinth
    kit.obj("chapel_nave", bm, [M["chapel"], M["ashlar"]], bevel=0.02)
    # chancel at the back
    bm = K.new_bm()
    K.bm_box(bm, (0, 31.0, 2.4), (5.6, 6.0, 4.8))
    K.bm_poly_slab(bm, [(2.8, 28.0, 4.8), (0, 28.0, 7.6), (-2.8, 28.0, 4.8)], 6.0)
    kit.obj("chapel_chancel", bm, [M["chapel"]], bevel=0.02)
    # roofs with real thickness, ridge tiles, gable copings with a cross on the front apex
    rb = K.new_bm()
    ov = 0.35
    for s in (-1, 1):
        q = ((s * (x1 + ov), y0 - 0.25, H - 0.25), (0, y0 - 0.25, ridge + 0.05), (0, y1 + 0.25, ridge + 0.05),
             (s * (x1 + ov), y1 + 0.25, H - 0.25))
        K.bm_slab(rb, q if s < 0 else q[::-1], 0.18, 0)
        K.bm_slab(rb, (((s * 3.1, 34.2, 4.6), (0, 34.2, 7.75), (0, 28.0, 7.75), (s * 3.1, 28.0, 4.6)) if s > 0 else
                       ((s * 3.1, 28.0, 4.6), (0, 28.0, 7.75), (0, 34.2, 7.75), (s * 3.1, 34.2, 4.6))), 0.16, 0)
    y = y0 - 0.2
    while y < y1 + 0.2:                                                     # ridge tiles
        K.bm_rod(rb, (0, y, ridge + 0.1), (0, y + 0.42, ridge + 0.1), 0.11, 8, mi=0, rand=rng.random())
        y += 0.44
    kit.obj("chapel_roof", rb, [M["slate"]], col="DRESSING", bevel=0.01)
    cb = K.new_bm()
    for s in (-1, 1):                                                       # front + back gable copings
        for yy in (y0 - 0.15, y1 + 0.15):
            K.bm_beam(cb, (s * (x1 + 0.2), yy, H - 0.1), (0, yy, ridge + 0.25), 0.55, 0.22, rand=rng.random())
        K.bm_box(cb, (s * (x1 + 0.1), y0 - 0.15, H - 0.2), (0.6, 0.6, 0.4), rand=rng.random())   # kneelers
    K.bm_box(cb, (0, y0 - 0.15, ridge + 0.55), (0.12, 0.12, 1.1))                         # cross finial
    K.bm_box(cb, (0, y0 - 0.15, ridge + 0.75), (0.62, 0.12, 0.12))
    K.bm_box(cb, (0, y0 - 0.15, ridge + 0.1), (0.4, 0.4, 0.2))
    # string course + plinth moulding round the nave, quoins on the corners
    for yy in (y0, y1):
        K.bm_box(cb, (0, yy - 0.06 * (1 if yy == y0 else -1), 3.35), (x1 - x0 + 0.16, 0.14, 0.12))
    for xx in (x0, x1):
        K.bm_box(cb, (xx + 0.06 * (1 if xx == x0 else -1) * -1, (y0 + y1) / 2, 3.35), (0.14, y1 - y0 + 0.16, 0.12))
    for xx in (x0, x1):
        for yy in (y0, y1):
            z = 0.5
            k = 0
            while z < H - 0.3:
                h = 0.34
                lx = 0.55 if k % 2 else 0.32
                ly = 0.32 if k % 2 else 0.55
                K.bm_box(cb, (xx, yy, z + h / 2), (lx + 0.08, ly + 0.08, h - 0.02), rand=rng.random())
                z += h
                k += 1
    # buttresses along both side walls (stepped, with weathered set-offs)
    for s in (-1, 1):
        for yy in (12.9, 16.9, 20.9, 24.9, 27.4):
            xw = s * x1
            K.bm_box(cb, (xw + s * 0.45, yy, 1.4), (0.9, 0.65, 2.8), rand=rng.random())
            K.bm_box(cb, (xw + s * 0.27, yy, 3.9), (0.55, 0.55, 2.2), rand=rng.random())
            K.bm_box(cb, (xw + s * 0.3, yy, 2.85), (0.95, 0.72, 0.12), rand=rng.random())
    kit.obj("chapel_dressings", cb, [M["ashlar"]], col="DRESSING", bevel=0.012)
    # gutters and downpipes
    gb = K.new_bm()
    for s in (-1, 1):
        KA.gutter_run(gb, (s * (x1 + 0.42), y0 - 0.2, H - 0.32), (s * (x1 + 0.42), y1 + 0.2, H - 0.32), rand=0.3)
        for yy in (y0 + 0.5, y1 - 0.5):
            KA.downpipe_run(gb, (s * (x1 + 0.42), yy, H - 0.38), 0.0, (s, 0, 0), rand=0.3)
    kit.obj("chapel_gutters", gb, [K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.003)
    big_window(kit, K, B, M, rng)
    door(kit, K, B, M, rng)
    # side lancets: (yc, style)
    plan = {1: [(14.9, "stained"), (18.9, "warm"), (22.9, "flicker"), (26.2, "stained")],
            -1: [(14.9, "dark"), (18.9, "stained"), (22.9, "warm"), (26.2, "dark")]}
    for s, wins in plan.items():
        for k, (yc, st) in enumerate(wins):
            lancet(kit, K, B, M, rng, "lancet_%s%d" % ("R" if s > 0 else "L", k), (s * x1, yc, 0.0), 90 * s, st)
    lancet(kit, K, B, M, rng, "lancet_E", (0, 34.0, 0.0), 180, "stained", w=1.2, hs=1.4, z0=2.0)
    tower(kit, K, B, M, rng)


def big_window(kit, K, B, M, rng):
    """The west window: three lancets and a rose under one big pointed arch, stone tracery and mullions, leaded
    mosaic glass lit from inside, a hood mould with carved stops; three coloured spots spill its light."""
    f = K.LF((0.0, 12.0, 0.0), 0.0)
    W, z0, hs = 3.0, 3.7, 2.1
    gbm = B.bm("gy_stained_glass", [M["stained"]], col="PRACTICAL", shadow=False)
    cbm = B.bm("gy_cames", [M["lead"]], col="DRESSING")
    sbm = B.bm("gy_tracery", [M["ashlar"]], col="DRESSING", bevel=0.006)
    tymp = B.bm("gy_tympanum", [M["chapel"]], col="DRESSING")
    f.slab(tymp, [(x, -0.005, z) for x, z in KA.arch_pts(W, hs, 10, z0)], 0.01)
    lw, gap = 0.76, 0.16
    for i in (-1, 0, 1):
        xc = i * (lw + gap)
        sub = K.LF(f.p((xc, 0.0, 0.0)), 0.0)
        KA.leaded_glass(sub, gbm, cbm, lw, 2.0, z0 + 0.1, y=-0.03, cell=(0.19, 0.25), rng=rng)
    for i in (-1, 1):                                                       # mullions
        f.box(sbm, (i * (lw + gap) / 2, -0.09, z0 + 1.2), (gap, 0.16, 2.6))
    for i in (-1, 0, 1):                                                    # lancet heads
        xc = i * (lw + gap)
        pts = [p for p in KA.arch_pts(lw + 0.08, 2.0, 6, z0 + 0.1) if p[1] >= z0 + 2.1 - 1e-6]
        pts = sorted(pts, key=lambda p: p[0])
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            f.beam(sbm, (xc + ax, -0.09, az), (xc + bx, -0.09, bz), 0.16, 0.07)
    rc = (0.0, z0 + 3.6)                                                    # the rose
    rr = 0.62
    for k in range(10):
        a0, a1 = 2 * math.pi * k / 10, 2 * math.pi * (k + 1) / 10
        q = [(rc[0] + 0.2 * math.cos(a0), rc[1] + 0.2 * math.sin(a0)), (rc[0] + rr * math.cos(a0), rc[1] + rr * math.sin(a0)),
             (rc[0] + rr * math.cos(a1), rc[1] + rr * math.sin(a1)), (rc[0] + 0.2 * math.cos(a1), rc[1] + 0.2 * math.sin(a1))]
        f.slab(gbm, [(x, -0.03, z) for x, z in q[::-1]], 0.012, rand=rng.random())
        f.beam(sbm, (rc[0] + 0.19 * math.cos(a0), -0.08, rc[1] + 0.19 * math.sin(a0)),
               (rc[0] + (rr + 0.02) * math.cos(a0), -0.08, rc[1] + (rr + 0.02) * math.sin(a0)), 0.12, 0.05)
    for k in range(24):
        a0, a1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 1) / 24
        for r, t in ((rr + 0.05, 0.1), (0.2, 0.06)):
            f.beam(sbm, (rc[0] + r * math.cos(a0), -0.09, rc[1] + r * math.sin(a0)),
                   (rc[0] + r * math.cos(a1), -0.09, rc[1] + r * math.sin(a1)), 0.16, t)
    f.rod(gbm, (0, -0.02, rc[1]), (0, -0.045, rc[1]), 0.19, 16)
    KA.arch_frame(f, sbm, W, hs, z0, depth=0.32, th=0.24, y=0.0, rand=0.4)
    pts = [p for p in KA.arch_pts(W + 0.75, hs, 8, z0) if p[1] >= z0 + hs - 1e-6]   # hood mould
    pts = sorted(pts, key=lambda p: p[0])
    for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
        f.beam(sbm, (ax, -0.32, az), (bx, -0.32, bz), 0.16, 0.12)
    for sx in (-1, 1):
        f.ball(sbm, (sx * (W + 0.75) / 2, -0.33, z0 + hs - 0.05), 0.13, 8, 6)
    for k, (col, dx) in enumerate((("#ff5a4a", -0.9), ("#ffd27a", 0.0), ("#5a7aff", 0.9))):
        p = f.p((dx, -0.6, z0 + 2.0))
        tgt = f.p((dx * 1.8, -9.0, 0.0))
        d = (Vector(tgt) - Vector(p)).normalized()
        K.plight(kit, "stained_spill_%d" % k, "SPOT", p, col, 260.0, radius=0.6, volume=0.6, keep=True,
                 rot=tuple(d.to_track_quat("-Z", "Y").to_euler()), spot=(70.0, 0.8))
    K.plight(kit, "stained_inner", "POINT", f.p((0.0, 0.6, z0 + 2.4)), "#ffcf9a", 120.0, radius=0.8, volume=0.0,
             shadow=False, keep=True)


def door(kit, K, B, M, rng):
    """Plank door with strap hinges and studs under a moulded pointed arch, worn step, porch lantern."""
    f = K.LF((0.0, 12.0, 0.0), 0.0)
    w, hs = 1.5, 1.85
    db = K.new_bm()
    pts = KA.arch_pts(w, hs, 7, 0.5)
    f.slab(db, [(x, -0.02, z) for x, z in pts], 0.06)
    for k in range(6):                                                      # planks proud of the leaf
        x = -w / 2 + w * (k + 0.5) / 6
        top = 0.5 + hs + 0.6 * math.cos(x / w * math.pi)
        f.box(db, (x, -0.035, 0.5 + (top - 0.5) / 2), (w / 6 - 0.02, 0.02, top - 0.55), rand=rng.random())
    kit.obj("chapel_door", db, [M["door"]], col="DRESSING", bevel=0.004)
    hb = B.bm("gy_door_iron", [M["iron"]], col="DRESSING")
    for z in (0.9, 2.0):
        f.box(hb, (-0.15, -0.06, z), (1.2, 0.015, 0.06))
        f.ball(hb, (0.45, -0.06, z), 0.05, 8, 6)
    for k in range(14):
        f.ball(hb, (-0.6 + 0.09 * k, -0.065, 1.45), 0.015, 6, 4)
    f.rod(hb, (0.5, -0.06, 1.35), (0.5, -0.16, 1.35), 0.012, 6)
    K.bm_box(hb, f.p((0.5, -0.18, 1.25)), (0.02, 0.02, 0.22))
    sbm = B.bm("gy_tracery", [M["ashlar"]], col="DRESSING", bevel=0.006)
    KA.arch_frame(f, sbm, w, hs, 0.5, depth=0.3, th=0.22, sill=False, rand=0.6)
    sb = K.new_bm()
    K.bm_box(sb, (0, 11.55, 0.25), (2.6, 0.9, 0.5), rand=0.4)                # worn steps
    K.bm_box(sb, (0, 11.1, 0.12), (3.0, 0.8, 0.24), rand=0.7)
    kit.obj("chapel_steps", sb, [M["ashlar"]], col="DRESSING", bevel=0.02)
    lt = K.wall_lantern(kit, "porch_lantern_R", 1.45, 11.75, 2.35, energy=14.0)
    K.wall_lantern(kit, "porch_lantern_L", -1.45, 11.75, 2.35, energy=12.0)
    return lt


def lancet(kit, K, B, M, rng, name, origin, yaw, style, w=0.9, hs=1.8, z0=2.2):
    f = K.LF(origin, yaw)
    sbm = B.bm("gy_tracery", [M["ashlar"]], col="DRESSING", bevel=0.006)
    cbm = B.bm("gy_cames", [M["lead"]], col="DRESSING")
    KA.arch_frame(f, sbm, w, hs, z0, depth=0.24, th=0.18, rand=rng.random())
    if style == "dark":
        g = B.bm("gy_glass_dark", [K.fgm(kit, "glass_dark")], col="DRESSING")
        KA.leaded_glass(f, g, cbm, w, hs, z0, y=-0.03, rng=rng)
        return
    if style == "flicker":
        g = K.new_bm()
        KA.leaded_glass(f, g, cbm, w, hs, z0, y=-0.03, rng=rng)
        ob = K.glow_obj(kit, name + "_glass", g, KA.flick_mat(kit, name, "#ffd9a0", 5.0, "#ffae5a"), smooth=False)
        ob["emit_flicker"], ob["phase"] = 0.9, rng.uniform(0, 6)
        lt = K.plight(kit, name + "_light", "POINT", f.p((0, -0.8, z0 + hs * 0.7)), "#ffb070", 30.0, radius=0.4,
                      volume=0.3, shadow=False)
        lt["emit_flicker"], lt["phase"] = 0.9, ob["phase"]
        return
    g = B.bm("gy_stained_glass" if style == "stained" else "gy_win_warm",
             [M["stained"] if style == "stained" else M["win_warm"]], col="PRACTICAL", shadow=False)
    KA.leaded_glass(f, g, cbm, w, hs, z0, y=-0.03, rng=rng)
    K.plight(kit, name + "_light", "POINT", f.p((0, -0.8, z0 + hs * 0.7)), "#ffbf86" if style == "warm" else "#d8b0ff",
             26.0, radius=0.4, volume=0.3, shadow=False, keep=style != "warm")


def tower(kit, K, B, M, rng):
    """Square west tower: stone shaft with corner buttresses and slit windows, a clock-less open belfry with
    louvre-free arches showing the bell (it swings: "sway"), corbelled parapet, octagonal slate spire, a
    weathervane that veers ("spin") and a red aircraft light."""
    cx, cy, half = -6.2, 12.4, 2.1
    bm = K.new_bm()
    K.bm_box(bm, (cx, cy, 5.0), (2 * half, 2 * half, 10.0))
    K.bm_box(bm, (cx, cy, 0.3), (2 * half + 0.4, 2 * half + 0.4, 0.6), mi=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_box(bm, (cx + sx * (half + 0.15), cy + sy * (half - 0.25), 3.5), (0.3, 0.5, 7.0), mi=1)
            K.bm_box(bm, (cx + sx * (half - 0.25), cy + sy * (half + 0.15), 3.5), (0.5, 0.3, 7.0), mi=1)
    kit.obj("tower_shaft", bm, [M["chapel"], M["ashlar"]], bevel=0.02)
    bb = K.new_bm()                                                          # belfry stage: piers + arches
    zb, ht = 10.0, 3.4
    K.bm_box(bb, (cx, cy, zb + 0.1), (2 * half + 0.2, 2 * half + 0.2, 0.2), mi=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_box(bb, (cx + sx * (half - 0.35), cy + sy * (half - 0.35), zb + ht / 2), (0.7, 0.7, ht))
    for k, yaw in enumerate((0, 90, 180, 270)):
        f = K.LF((cx + half * math.sin(yaw * D2R) * 0 + (half if yaw == 90 else -half if yaw == 270 else 0),
                  cy + (-half if yaw == 0 else half if yaw == 180 else 0), 0.0), yaw)
        pts = [p for p in KA.arch_pts(2 * half - 1.4, 0.4, 6, zb + 0.2) if p[1] >= zb + 0.6 - 1e-6]
        pts = sorted(pts, key=lambda p: p[0])
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            f.beam(bb, (ax, 0.35, az), (bx, 0.35, bz), 0.7, 0.24, mi=1)
        f.box(bb, (0, 0.35, zb + 3.2), (2 * half, 0.7, 0.4))                 # lintel course above the arch
        f.box(bb, (0, 0.3, zb + 0.95), (2 * half - 1.4, 0.1, 0.06), mi=1)     # bell-guard rail
    K.bm_box(bb, (cx, cy, zb + ht + 0.15), (2 * half + 0.5, 2 * half + 0.5, 0.3), mi=1)   # corbel table
    for sx in (-1, 1):
        for k in range(7):
            u = -half + 0.25 + k * (2 * half - 0.5) / 6
            K.bm_box(bb, (cx + u, cy + sx * (half + 0.18), zb + ht - 0.1), (0.18, 0.2, 0.2), mi=1)
            K.bm_box(bb, (cx + sx * (half + 0.18), cy + u, zb + ht - 0.1), (0.2, 0.18, 0.2), mi=1)
    zp = zb + ht + 0.3
    for sx in (-1, 1):                                                       # crenellated parapet
        for k in range(5):
            u = -half - 0.1 + k * (2 * half + 0.2) / 4
            K.bm_box(bb, (cx + u, cy + sx * (half + 0.1), zp + 0.45), (0.45, 0.3, 0.9), mi=1)
            K.bm_box(bb, (cx + sx * (half + 0.1), cy + u, zp + 0.45), (0.3, 0.45, 0.9), mi=1)
        K.bm_box(bb, (cx, cy + sx * (half + 0.1), zp + 0.2), (2 * half + 0.5, 0.3, 0.4), mi=1)
        K.bm_box(bb, (cx + sx * (half + 0.1), cy, zp + 0.2), (0.3, 2 * half + 0.5, 0.4), mi=1)
    kit.obj("tower_belfry", bb, [M["chapel"], M["ashlar"]], col="DRESSING", bevel=0.015)
    sp = K.new_bm()                                                          # octagonal spire + lucarnes
    K.bm_cyl(sp, (cx, cy, zp), half * 0.95, 8.5, 8, r2=0.06)
    for k in range(4):
        a = k * math.pi / 2
        f = K.LF((cx + 1.2 * math.sin(a), cy - 1.2 * math.cos(a), zp + 1.2), k * 90.0)
        f.box(sp, (0, 0, 0.45), (0.5, 0.3, 0.9), mi=1)
        f.slab(sp, [(0.32, -0.16, 0.85), (0, -0.16, 1.25), (-0.32, -0.16, 0.85)], 0.5, mi=0)
    kit.obj("tower_spire", sp, [M["slate"], M["ashlar"]], col="DRESSING", bevel=0.01)
    lbm = K.new_bm()                                                         # slit windows on the shaft
    for z in (3.2, 6.4):
        for yaw, (dx, dy) in ((0, (0, -half)), (270, (-half, 0))):
            f = K.LF((cx + dx, cy + dy, 0.0), yaw)
            f.box(lbm, (0, -0.02, z + 0.45), (0.16, 0.04, 0.9), mi=1)
            f.box(lbm, (0, -0.08, z + 0.95), (0.42, 0.14, 0.12))
            f.box(lbm, (0, -0.08, z - 0.06), (0.42, 0.16, 0.1))
            for sx in (-1, 1):
                f.box(lbm, (sx * 0.15, -0.06, z + 0.45), (0.14, 0.12, 1.0))
    kit.obj("tower_slits", lbm, [M["ashlar"], K.fgm(kit, "glass_dark")], col="DRESSING", bevel=0.006)
    # the bell: headstock on bearings, bell profile, clapper; object origin = the axle, so "sway" swings it
    bell = K.new_bm()
    prof = [(0.0, 0.0), (0.18, -0.02), (0.26, -0.12), (0.3, -0.35), (0.38, -0.62), (0.5, -0.8), (0.52, -0.86)]
    for (r0, z0), (r1, z1) in zip(prof[:-1], prof[1:]):
        K.bm_cyl(bell, (0, 0, z1 - 0.18), r1, z0 - z1, 20, r2=r0)
    K.bm_box(bell, (0, 0, 0.0), (1.5, 0.3, 0.3), mi=1)
    for sx in (-1, 1):
        K.bm_rod(bell, (sx * 0.75, 0, 0), (sx * 0.95, 0, 0), 0.06, 10, mi=2)
    K.bm_rod(bell, (0, 0, -0.3), (0.05, 0, -0.85), 0.025, 6, mi=2)
    K.bm_ball(bell, (0.06, 0, -0.9), 0.07, 8, 6, mi=2)
    bronze = kit.mat("gy_bronze", "#6e5a2c", 0.35, kind="rust", tile=0.6, bump=0.3, metallic=0.85, wear=0.5,
                     world=False)
    bob = kit.obj("tower_bell", bell, [bronze, M["timber"], M["iron"]], col="DRESSING", smooth=True)
    bob.location = (cx, cy, zb + 2.75)
    bob.rotation_euler = (0.0, 0.0, math.pi / 2)
    bob["sway"] = 9.0
    fb = K.new_bm()                                                          # bell frame beams
    for sx in (-1, 1):
        K.bm_beam(fb, (cx - 1.0, cy + sx * 1.0, zb + 0.3), (cx - 1.0, cy + sx * 1.0, zb + 2.75), 0.16, 0.16)
        K.bm_beam(fb, (cx + 1.0, cy + sx * 1.0, zb + 0.3), (cx + 1.0, cy + sx * 1.0, zb + 2.75), 0.16, 0.16)
        K.bm_beam(fb, (cx - 1.0, cy + sx * 1.0, zb + 2.75), (cx + 1.0, cy + sx * 1.0, zb + 2.75), 0.18, 0.18)
    kit.obj("tower_bellframe", fb, [M["timber"]], col="DRESSING", bevel=0.01)
    K.plight(kit, "belfry_glow", "POINT", (cx, cy, zb + 1.2), "#9fc4ff", 25.0, radius=0.5, volume=0.4, shadow=False,
             keep=True)
    vb = K.new_bm()                                                          # weathervane: rooster on an arrow
    K.bm_rod(vb, (0, 0, -0.1), (0, 0, 1.2), 0.025, 8)
    K.bm_ball(vb, (0, 0, 0.2), 0.08, 8, 6)
    for a, L in ((0, 0.55), (math.pi / 2, 0.4), (math.pi, 0.4), (3 * math.pi / 2, 0.4)):
        K.bm_rod(vb, (0, 0, 0.45), (L * math.cos(a), L * math.sin(a), 0.45), 0.01, 6)
    K.bm_beam(vb, (-0.6, 0, 0.85), (0.6, 0, 0.85), 0.02, 0.03)
    K.bm_poly_slab(vb, [(0.6, 0.0, 0.75), (0.85, 0.0, 0.85), (0.6, 0.0, 0.95)], 0.012)
    K.bm_poly_slab(vb, [(-0.6, 0.0, 0.85), (-0.75, 0.0, 1.05), (-0.45, 0.0, 0.88)], 0.012)
    K.bm_poly_slab(vb, [(-0.25, 0.0, 0.9), (0.15, 0.0, 0.9), (0.3, 0.0, 1.15), (0.15, 0.0, 1.35), (-0.05, 0.0, 1.3),
                        (-0.3, 0.0, 1.1)], 0.015)
    vo = kit.obj("tower_weathervane", vb, [K.fgm(kit, "letters_gold")], col="DRESSING")
    vo.location = (cx, cy, zp + 8.4)
    vo["spin"] = 0.012
    rl = K.new_bm()
    K.bm_ball(rl, (cx, cy, zp + 9.75), 0.09, 8, 6)
    ro = K.glow_obj(kit, "spire_redlight", rl, K.fgm(kit, "red_lamp"))
    ro["blink"] = 3.2


# ------------------------------------------------------------------------------------------------ churchyard
def headstone(K, bm, rng, x, y, yaw, kind, mi=0):
    """One memorial into bm, leaning: kinds round / gothic / cross / celtic / obelisk / tomb / ledger / scroll."""
    f = K.LF((x, y, 0.0), yaw)
    r = rng.random()
    vs = []
    if kind in ("round", "gothic", "scroll"):
        w, h, t = rng.uniform(0.5, 0.85), rng.uniform(0.7, 1.25), rng.uniform(0.08, 0.14)
        if kind == "round":
            pts = [(-w / 2, 0.0, -0.15)] + [(-w / 2 * math.cos(a), 0.0, h - w / 2 + w / 2 * math.sin(a)) for a in
                                            [k * math.pi / 10 for k in range(11)]] + [(w / 2, 0.0, -0.15)]
            pts = pts[::-1]
        elif kind == "gothic":
            pts = [(x_, 0.0, z) for x_, z in KA.arch_pts(w, h - w * 0.87, 5, -0.15)]
        else:
            pts = [(w / 2, 0.0, -0.15), (w / 2, 0.0, h - 0.12), (w * 0.3, 0.0, h), (0.0, 0.0, h + 0.08),
                   (-w * 0.3, 0.0, h), (-w / 2, 0.0, h - 0.12), (-w / 2, 0.0, -0.15)]
        vs += f.slab(bm, [(px, -t / 2, pz) for px, _, pz in pts], t, mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.04), (w + 0.14, t + 0.16, 0.12), mi=mi, rand=r)
        if rng.random() < 0.5:
            vs += f.box(bm, (0, -t / 2 - 0.006, h * 0.62), (w * 0.62, 0.012, 0.05), mi=mi, rand=r)
            vs += f.box(bm, (0, -t / 2 - 0.006, h * 0.5), (w * 0.5, 0.012, 0.035), mi=mi, rand=r)
    elif kind in ("cross", "celtic"):
        h = rng.uniform(1.2, 1.9)
        vs += f.box(bm, (0, 0, 0.12), (0.6, 0.45, 0.24), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.32), (0.42, 0.32, 0.18), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.41 + (h - 0.41) / 2), (0.14, 0.12, h - 0.41), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, h - 0.32), (0.6, 0.12, 0.13), mi=mi, rand=r)
        if kind == "celtic":
            for k in range(12):
                a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
                vs += f.beam(bm, (0.2 * math.cos(a0), 0, h - 0.32 + 0.2 * math.sin(a0)),
                             (0.2 * math.cos(a1), 0, h - 0.32 + 0.2 * math.sin(a1)), 0.08, 0.05, mi=mi, rand=r)
    elif kind == "obelisk":
        h = rng.uniform(1.6, 2.4)
        vs += f.box(bm, (0, 0, 0.15), (0.75, 0.75, 0.3), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.45), (0.55, 0.55, 0.3), mi=mi, rand=r)
        o = K.bm_cyl(bm, f.p((0, 0, 0.6)), 0.24, h - 0.75, 4, r2=0.15, mi=mi, rand=r)
        KA.tilt(bm, o, f.p((0, 0, 0)), rz=f.yaw * D2R + math.pi / 4)
        vs += o
        p = K.bm_cyl(bm, f.p((0, 0, h - 0.15)), 0.15, 0.25, 4, r2=0.0, mi=mi, rand=r)
        KA.tilt(bm, p, f.p((0, 0, 0)), rz=f.yaw * D2R + math.pi / 4)
        vs += p
        if rng.random() < 0.5:
            vs += K.bm_ball(bm, f.p((0, 0, h + 0.12)), 0.1, 8, 6, mi=mi, rand=r)
    elif kind == "tomb":
        L = rng.uniform(1.8, 2.2)
        vs += f.box(bm, (0, 0, 0.42), (0.85, L, 0.84), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.9), (1.0, L + 0.15, 0.12), mi=mi, rand=r)
        vs += f.box(bm, (0, 0, 0.06), (1.0, L + 0.15, 0.12), mi=mi, rand=r)
        for sy in (-1, 1):
            for sx in (-1, 1):
                vs += f.box(bm, (sx * 0.4, sy * (L / 2 - 0.02), 0.45), (0.12, 0.12, 0.8), mi=mi, rand=r)
    elif kind == "ledger":
        L = rng.uniform(1.7, 2.0)
        for sx in (-1, 1):
            vs += f.box(bm, (sx * 0.42, 0, 0.08), (0.1, L, 0.16), mi=mi, rand=r)
        for sy in (-1, 1):
            vs += f.box(bm, (0, sy * L / 2, 0.08), (0.94, 0.1, 0.16), mi=mi, rand=r)
        vs += f.box(bm, (0, -L / 2 + 0.2, 0.45), (0.7, 0.1, 0.75), mi=mi, rand=r)
    lean_x, lean_y = rng.gauss(0, 0.07), rng.gauss(0, 0.05)
    if rng.random() < 0.15:
        lean_x += rng.choice((-1, 1)) * rng.uniform(0.12, 0.25)
    if kind in ("tomb", "ledger"):
        lean_x, lean_y = lean_x * 0.15, lean_y * 0.15
    KA.tilt(bm, vs, f.p((0, 0, 0)), rx=lean_x, ry=lean_y)
    for v in vs:
        v.co.z -= 0.03


def grave_row(kit, K, B, M, rng, name, y, x0, x1, yaw=180.0, spacing=(1.3, 2.0), skip=None, kinds=None):
    bm = K.new_bm()
    mb = K.new_bm()
    kinds = kinds or ["round"] * 4 + ["gothic"] * 3 + ["scroll"] * 2 + ["cross"] * 2 + ["celtic", "obelisk", "tomb", "ledger"]
    x = x0 + rng.uniform(0.0, 0.6)
    n = 0
    while x < x1:
        if skip and skip(x, y):
            x += rng.uniform(*spacing)
            continue
        k = rng.choice(kinds)
        target = mb if k in ("tomb",) and rng.random() < 0.5 else bm
        headstone(K, target, rng, x + rng.uniform(-0.15, 0.15), y + rng.uniform(-0.12, 0.12),
                  yaw + rng.uniform(-6, 6), k, mi=0)
        if rng.random() < 0.4:                                               # grave mound in front
            K.bm_ball(B.bm("gy_mounds", [M["earth"], M["grass"]], smooth=True),
                      (x, y + (-0.95 if yaw == 180 else 0.95), -0.12), 1.0, 10, 6, mi=1, rand=rng.random(),
                      scale=(0.42, 0.95, 0.2))
        x += rng.uniform(*spacing)
        n += 1
    if len(bm.verts):
        kit.obj(name, bm, [M["head"]], col="SOLID", bevel=0.01)
    else:
        bm.free()
    if len(mb.verts):
        kit.obj(name + "_marble", mb, [M["marble"]], col="SOLID", bevel=0.01)
    else:
        mb.free()
    return n


def railed_plot(kit, K, B, M, rng, name, x, y, w=2.6, d=3.0):
    """A family plot: kerb, iron railing with finials, a tall monument inside, gravel chippings."""
    kb = K.new_bm()
    for sx in (-1, 1):
        K.bm_box(kb, (x + sx * w / 2, y, 0.1), (0.18, d, 0.2), rand=rng.random())
    for sy in (-1, 1):
        K.bm_box(kb, (x, y + sy * d / 2, 0.1), (w + 0.18, 0.18, 0.2), rand=rng.random())
    K.bm_box(kb, (x, y, 0.06), (w - 0.1, d - 0.1, 0.12), mi=1)
    kit.obj(name + "_kerb", kb, [M["ashlar"], M["gravel"]], col="DRESSING", bevel=0.01)
    K.railing(kit, name + "_rail", [(x - w / 2, y - d / 2), (x + w / 2, y - d / 2), (x + w / 2, y + d / 2),
                                    (x - w / 2, y + d / 2), (x - w / 2, y - d / 2)], h=0.95, spacing=0.12, post=1.3,
              z=0.2, iron="iron_dark", missing=0.06)
    bm = K.new_bm()
    headstone(K, bm, rng, x, y + 0.6, 180.0, rng.choice(("obelisk", "celtic")))
    kit.obj(name + "_monument", bm, [M["marble"]], col="SOLID", bevel=0.01)


def lych_gate(kit, K, B, M, rng, y=-13.0):
    """Timber lych gate over the path: four posts on stone pads with braces (one SOLID object per side, so the
    path between them stays open), wall plates, tie beams, king posts and a clay-tiled gable roof with barge
    boards, benches either side, two gate leaves (one swung open), and a lantern on the tie beam that sways."""
    hx, hy, he, hr = 1.65, 1.15, 2.35, 3.7
    for sx in (-1, 1):
        tb = K.new_bm()
        for sy in (-1, 1):
            K.bm_box(tb, (sx * hx, y + sy * hy, 0.15), (0.38, 0.38, 0.3), mi=1, rand=rng.random())
            K.bm_box(tb, (sx * hx, y + sy * hy, 0.3 + (he - 0.3) / 2), (0.2, 0.2, he - 0.3), rand=rng.random())
            K.bm_beam(tb, (sx * hx, y + sy * hy, he - 0.65), (sx * hx, y + sy * (hy - 0.55), he - 0.05), 0.1, 0.1)
        K.bm_box(tb, (sx * (hx - 0.3), y, 0.45), (0.38, 2.0, 0.07), rand=rng.random())     # bench
        for sy in (-1, 1):
            K.bm_box(tb, (sx * (hx - 0.3), y + sy * 0.8, 0.22), (0.3, 0.08, 0.44))
        kit.obj("lych_gate_side_%d" % (sx > 0), tb, [M["timber"], M["ashlar"]], bevel=0.008)
    tb = K.new_bm()
    for sx in (-1, 1):
        K.bm_beam(tb, (sx * hx, y - hy - 0.3, he), (sx * hx, y + hy + 0.3, he), 0.22, 0.2, rand=rng.random())
        for sy in (-1, 1):
            K.bm_beam(tb, (sx * hx, y + sy * hy, he - 0.65), (sx * (hx - 0.55), y + sy * hy, he - 0.05), 0.1, 0.1)
    for sy in (-1, 1):
        K.bm_beam(tb, (-hx - 0.2, y + sy * hy, he + 0.12), (hx + 0.2, y + sy * hy, he + 0.12), 0.2, 0.2)
        K.bm_beam(tb, (0, y + sy * hy, he + 0.2), (0, y + sy * hy, hr - 0.1), 0.14, 0.14)            # king post
        for sx in (-1, 1):
            K.bm_beam(tb, (sx * (hx + 0.1), y + sy * hy, he + 0.22), (0, y + sy * hy, hr - 0.05), 0.12, 0.12)
    K.bm_beam(tb, (0, y - hy - 0.35, hr), (0, y + hy + 0.35, hr), 0.16, 0.2)                     # ridge beam
    K.bm_beam(tb, (-hx, y, he + 0.05), (hx, y, he + 0.05), 0.14, 0.14)                           # tie beam
    kit.obj("lych_gate_frame", tb, [M["timber"]], col="DRESSING", bevel=0.008)
    rb = K.new_bm()
    for sx in (-1, 1):
        q = ((sx * (hx + 0.55), y - hy - 0.5, he - 0.15), (0, y - hy - 0.5, hr + 0.15), (0, y + hy + 0.5, hr + 0.15),
             (sx * (hx + 0.55), y + hy + 0.5, he - 0.15))
        K.bm_slab(rb, q if sx < 0 else q[::-1], 0.1, 0)
        for sy in (-1, 1):                                                   # barge boards
            K.bm_beam(rb, (sx * (hx + 0.6), y + sy * (hy + 0.52), he - 0.2), (0, y + sy * (hy + 0.52), hr + 0.2), 0.04,
                      0.22, mi=1)
    for k in range(9):
        yy = y - hy - 0.45 + k * (2 * hy + 0.9) / 8
        K.bm_rod(rb, (0, yy, hr + 0.2), (0, yy + 0.28, hr + 0.2), 0.09, 8, mi=0, rand=rng.random())
    kit.obj("lych_gate_roof", rb, [M["clay"], M["timber"]], col="DRESSING", bevel=0.006)
    lb = K.new_bm()
    for k, (sx, ang) in enumerate(((-1, -68.0), (1, 12.0))):               # gate leaves (thin: DRESSING)
        hinge = (sx * (hx - 0.12), y - hy, 0.0)
        f = K.LF(hinge, 0.0)
        L = hx - 0.2
        vs = []
        for zz in (0.25, 0.65, 1.05):
            vs += f.box(lb, (-sx * L / 2, 0, zz), (L, 0.05, 0.09))
        for i in range(8):
            xx = -sx * (0.06 + i * (L - 0.1) / 7)
            vs += f.box(lb, (xx, -0.03, 0.65), (0.06, 0.03, 1.1 + 0.05 * math.sin(i)))
        vs += f.beam(lb, (0, -0.06, 0.25), (-sx * L, -0.06, 1.05), 0.05, 0.08)
        KA.tilt(lb, vs, hinge, rz=ang * D2R * sx * -1)
    kit.obj("lych_gate_leaves", lb, [M["timber"]], col="DRESSING", bevel=0.004)
    lb = K.new_bm()                                                          # lantern, built round its hook
    K.bm_rod(lb, (0, 0, 0), (0, 0, -0.3), 0.008, 6)
    K.bm_box(lb, (0, 0, -0.33), (0.24, 0.24, 0.03))
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_box(lb, (sx * 0.1, sy * 0.1, -0.5), (0.02, 0.02, 0.32))
    K.bm_box(lb, (0, 0, -0.67), (0.24, 0.24, 0.03))
    K.bm_cyl(lb, (0, 0, -0.33), 0.18, 0.12, 4, r2=0.02)
    lo = kit.obj("lych_lantern", lb, [M["iron"]], col="DRESSING", bevel=0.002)
    lo.location = (0.0, y, he - 0.02)
    lo["sway"] = 6.0
    gb = K.new_bm()
    K.bm_box(gb, (0, 0, -0.5), (0.18, 0.18, 0.3))
    go = K.glow_obj(kit, "lych_lantern_glass", gb, K.fgm(kit, "globe_warm"), smooth=False)
    go.parent = lo
    K.plight(kit, "lych_lantern_light", "POINT", (0.0, y, he - 0.52), "#ffb470", 22.0, radius=0.06, volume=0.7)


def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(1717)
    kit.water_z = 0.0
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- ground: lawn (WALK), gravel path (WALK, a hair higher), the lane outside (WALK), earth verges
    bm = K.new_bm()
    K.bm_box(bm, (0.0, 12.0, -0.15), (90.0, 84.0, 0.3))
    kit.obj("churchyard_lawn", bm, [M["grass"]], col="WALK")
    bm = K.new_bm()
    K.bm_box(bm, (0.0, -1.5, -0.12), (2.4, 25.0, 0.3))
    K.bm_box(bm, (0.0, -13.0, -0.12), (2.6, 3.0, 0.3))
    kit.obj("gravel_path", bm, [M["gravel"]], col="WALK")
    bm = K.new_bm()
    K.bm_box(bm, (0.0, -18.5, -0.12), (90.0, 7.0, 0.3))
    kit.obj("lane", bm, [M["lane"]], col="WALK")
    eb = K.new_bm()                                                          # path edging stones
    y = -12.0
    while y < 11.0:
        for sx in (-1, 1):
            K.bm_box(eb, (sx * 1.27, y + 0.22, 0.04), (0.12, 0.42, 0.14), rand=rng.random())
        y += 0.46
    kit.obj("path_edging", eb, [M["ashlar"]], col="DRESSING", bevel=0.01)
    # --- boundary: low wall + iron railing along the lane, taller rubble walls round the sides
    for x0, x1 in ((-40.0, -2.0), (2.0, 40.0)):
        wb = K.new_bm()
        K.bm_box(wb, ((x0 + x1) / 2, -13.0, 0.35), (x1 - x0, 0.5, 0.7))
        K.bm_box(wb, ((x0 + x1) / 2, -13.0, 0.75), (x1 - x0 + 0.1, 0.62, 0.12), mi=1)
        for xx in (x0, x1):
            K.bm_box(wb, (xx, -13.0, 0.75), (0.7, 0.7, 1.5), mi=1)
            K.bm_cyl(wb, (xx, -13.0, 1.5), 0.25, 0.3, 4, r2=0.02, mi=1)
        kit.obj("front_wall_%s" % ("w" if x0 < 0 else "e"), wb, [M["wall"], M["ashlar"]], bevel=0.015)
    K.railing(kit, "front_rail_w", [(-39.6, -13.0), (-2.4, -13.0)], h=1.05, spacing=0.13, post=2.5, z=0.81,
              iron="iron_dark", missing=0.04)
    K.railing(kit, "front_rail_e", [(2.4, -13.0), (39.6, -13.0)], h=1.05, spacing=0.13, post=2.5, z=0.81,
              iron="iron_dark", missing=0.05)
    sb = K.new_bm()
    for sx in (-1, 1):
        K.bm_box(sb, (sx * 40.0, 16.0, 0.65), (0.7, 58.0, 1.3))
    K.bm_box(sb, (0.0, 45.0, 0.65), (80.0, 0.7, 1.3))
    kit.obj("side_walls", sb, [M["wall"]], col="DRESSING", bevel=0.015)
    lych_gate(kit, K, B, M, rng)
    chapel(kit, K, B, M, rng)
    # --- headstone rows (one SOLID object per row segment); the clearing right of the path stays empty
    def clear(x, y):
        return ((2.0 < x < 10.0 and -5.5 < y < 6.0) or abs(x) < 2.3 or (abs(x - 13.0) < 1.8 and abs(y - 7.5) < 1.8)
                or (11.3 < x < 15.2 and -2.9 < y < 0.8) or (abs(x + 4.3) < 1.7 and -0.6 < y < 3.6))
    for k, y in enumerate((-9.6, -7.2, -4.8, -2.4, 0.4, 3.0, 5.6, 8.2)):
        grave_row(kit, K, B, M, rng, "graves_W%d" % k, y, -30.0, -2.8, skip=clear)
        x0 = 5.6 if y < -6 else (10.6 if y < 6.5 else 5.2)
        grave_row(kit, K, B, M, rng, "graves_E%d" % k, y, x0, 30.0, skip=clear)
    for k, y in enumerate((15.0, 18.5, 22.0, 25.5, 29.0, 33.0, 37.0)):
        grave_row(kit, K, B, M, rng, "graves_NW%d" % k, y, -30.0, -11.0, yaw=180.0, spacing=(1.6, 2.6))
        grave_row(kit, K, B, M, rng, "graves_NE%d" % k, y, 8.5, 30.0, yaw=180.0, spacing=(1.6, 2.6))
    railed_plot(kit, K, B, M, rng, "plot_a", -16.0, 11.5)
    railed_plot(kit, K, B, M, rng, "plot_b", 16.5, 11.0, w=2.2, d=2.6)
    # --- the open grave: dark pit, spoil heap, planks, a spade stuck in the earth
    pb = K.new_bm()
    K.bm_box(pb, (12.6, -1.0, 0.005), (0.95, 2.1, 0.02))
    kit.obj("open_grave_pit", pb, [kit.mat("gy_pit", "#030303", 1.0)], col="DRESSING")
    hb = K.new_bm()
    K.bm_ball(hb, (14.0, -1.0, -0.05), 1.0, 14, 8, scale=(0.75, 1.5, 0.55))
    K.bm_ball(hb, (14.4, -0.2, -0.05), 1.0, 12, 7, scale=(0.5, 0.8, 0.4))
    kit.obj("open_grave_spoil", hb, [M["earth"]], col="DRESSING", smooth=True)
    tb = K.new_bm()
    for k in range(3):
        K.bm_box(tb, (12.6 + (k - 1) * 0.35, -2.25, 0.04), (0.28, 0.9, 0.05), rot_z=0.1 * k, rand=rng.random())
    K.bm_rod(tb, (14.2, -1.6, 0.25), (14.0, -1.75, 1.3), 0.02, 6, mi=0)
    K.bm_box(tb, (14.23, -1.58, 0.12), (0.2, 0.04, 0.28), mi=1)
    K.bm_beam(tb, (13.93, -1.79, 1.33), (14.07, -1.71, 1.33), 0.03, 0.03, mi=0)
    kit.obj("open_grave_tools", tb, [M["timber"], M["iron"]], col="DRESSING", bevel=0.004)
    # --- yews, a bare oak, a lone cypress by the tower
    KA.conifer(kit, B, "yew_big", 13.0, 7.5, h=10.5, r=3.9, mat_key="yew", seed=3, trunk_r=0.45)
    KA.conifer(kit, B, "yew_tower", -13.5, 17.0, h=8.0, r=3.0, mat_key="yew", seed=4)
    KA.conifer(kit, B, "yew_gate", -7.5, -15.8, h=6.5, r=2.4, mat_key="yew", seed=5)
    KA.conifer(kit, B, "cypress", 8.0, 21.0, h=9.0, r=1.4, mat_key="pine", seed=6, trunk_r=0.25)
    KA.bare_tree(kit, B, "oak_bare_0", -21.0, -3.0, h=9.0, seed=7)
    KA.bare_tree(kit, B, "oak_bare_1", 24.0, 22.0, h=10.0, seed=8)
    # --- lights along the path, grave candles, bench and bins
    KA.gas_lamp(kit, B, "path_lamp_0", -1.75, -9.0, state="lit", energy=34.0, seed=1)
    KA.gas_lamp(kit, B, "path_lamp_1", 1.75, -3.6, state="lit", energy=38.0, color="#ffd2a0", seed=2)
    KA.gas_lamp(kit, B, "path_lamp_2", -1.75, 1.8, state="flicker", energy=34.0, seed=3)
    KA.gas_lamp(kit, B, "path_lamp_3", 1.75, 7.0, state="lit", energy=32.0, seed=4)
    KA.gas_lamp(kit, B, "path_lamp_4", -1.75, 9.6, state="dead", seed=5)
    KA.gas_lamp(kit, B, "lane_lamp_0", -9.0, -16.0, state="lit", energy=40.0, color="#ffb060", seed=6)
    KA.gas_lamp(kit, B, "lane_lamp_1", 11.0, -16.0, state="lit", energy=40.0, color="#ffb060", seed=7)
    KA.candle_lantern(kit, B, "grave_candle_0", -5.6, -2.1, 0.0, 180.0, seed=1)
    KA.candle_lantern(kit, B, "grave_candle_1", 11.3, 0.7, 0.0, 180.0, seed=2)
    KA.candle_lantern(kit, B, "grave_candle_2", -9.8, 5.9, 0.0, 180.0, seed=3, flicker=False)
    KA.candle_lantern(kit, B, "grave_candle_3", 7.0, -6.9, 0.0, 180.0, seed=4)
    K.bench(kit, "bench_path", -2.25, 4.6, 90.0, L=1.7)
    KA.floodlight(kit, "flood_tower", (-2.6, 3.6, 0.0), (-6.2, 10.2, 9.0), "#cfdcff", 420.0, 34.0)
    KA.floodlight(kit, "flood_front", (3.2, 6.2, 0.0), (0.0, 11.9, 6.0), "#e8eeff", 260.0, 48.0)
    # --- outside the wall: a hedge across the lane, cottages beyond, telegraph line
    hb = K.new_bm()
    K.bm_box(hb, (0, -23.2, 0.9), (90.0, 1.4, 1.8))
    kit.obj("lane_hedge", hb, [KA.mat(kit, "hedge", "#141c12", 0.9, kind="stone", tile=0.3, bump=0.9, rand_tint=0.4)],
            col="DRESSING")
    # --- behind: treeline, hillside village, ridge, fog banks, moon
    KA.treeline(kit, "treeline_n", -60.0, 60.0, 48.0, depth=10.0, h=(6.0, 12.0), seed=11, mat_key="oak")

    def hill(x, y):
        u = max(0.0, (y - 55.0) / 150.0)
        return -0.5 + 34.0 * u ** 1.15 + (6.0 * math.sin(x * 0.023 + 0.7) + 3.0 * math.sin(x * 0.061)) * u
    KA.far_hills(kit, "far_hill", -260.0, 260.0, 52.0, 230.0, hill, "#121820")
    KA.far_cottages(kit, B, "far_village", 70, (-160.0, 160.0), (62.0, 150.0), hill, seed=12, lit=0.4)
    cx, cy = 38.0, 118.0                                                     # a far mill on the ridge
    mb = K.new_bm()
    z0 = hill(cx, cy) - 0.5
    K.bm_cyl(mb, (cx, cy, z0), 3.0, 11.0, 10, r2=2.1)
    K.bm_cyl(mb, (cx, cy, z0 + 11.0), 2.4, 2.4, 10, r2=0.4)
    kit.obj("far_mill", mb, [KA.mat(kit, "far_town_#1c2129", "#1c2129", 0.95)], col="DRESSING")
    sails = K.new_bm()
    for k in range(4):
        a = k * math.pi / 2
        K.bm_beam(sails, (0, 0, 0), (7.5 * math.cos(a), 0, 7.5 * math.sin(a)), 0.25, 0.9)
    so = kit.obj("far_mill_sails", sails, [KA.mat(kit, "far_town_#1c2129", "#1c2129", 0.95)], col="DRESSING")
    so.location = (cx, cy - 3.0, z0 + 11.5)
    so.rotation_euler = (0, 0, 0)
    so["spin"] = 0.0
    for k, (c, s, d) in enumerate((((-14.0, -3.0, 0.45), (26.0, 16.0, 1.3), 0.09), ((15.0, 0.0, 0.4), (24.0, 18.0, 1.2), 0.08),
                                   ((0.0, 26.0, 0.5), (60.0, 18.0, 1.6), 0.07), ((0.0, -18.0, 0.4), (70.0, 6.0, 1.0), 0.05),
                                   ((0.0, 52.0, 1.5), (120.0, 14.0, 4.0), 0.05))):
        K.fog_bank(kit, "ground_mist_%d" % k, c, s, density=d, drift=1.5 + 0.5 * k)
    KA.moon_sky(kit, (0.0, -19.0, 1.6), 196.0, 27.0, 78.0, seed=13, sun_energy=0.55)
    B.flush()
    # --- anchors
    kit.spawn("gate_in", (0.0, -10.8, 0.03), 0.0)
    kit.spawn("path_mid", (0.2, -2.2, 0.03), 302.0)
    kit.spawn("chapel_door", (0.0, 9.4, 0.03), 180.0)
    kit.spawn("graves_left", (-4.3, 1.7, 0.0), 120.0)
    kit.spawn("lane", (5.5, -18.0, 0.03), 0.0)
    kit.waypoint("crane_establish", (-6.5, -21.5, 12.5), (1.0, 10.0, 3.5), 22)
    kit.waypoint("gate_low", (0.6, -19.5, 0.55), (0.0, 6.0, 3.4), 22)
    kit.waypoint("path_glide", (0.45, -9.5, 1.75), (1.5, 6.0, 2.6), 26)
    kit.waypoint("ots_path", (-0.95, -4.1, 1.95), (6.2, 1.6, 3.2), 30)
    kit.waypoint("graves_low", (2.6, -5.2, 0.38), (6.2, 1.6, 3.2), 20)
    kit.waypoint("reveal_chapel", (9.2, -4.2, 2.5), (5.2, 3.0, 3.4), 20)
    kit.waypoint("tower_wide", (-11.0, -9.5, 4.5), (-6.0, 9.6, 9.0), 22)
    rules = [("clear path", (-1.1, -11.4, 0.25), (1.1, 10.4, 2.5), "SOLID"),
             ("ghost clearing", (3.6, -1.2, 0.2), (8.8, 4.6, 6.0), "SOLID")]
    sights = [("ots -> ghost", kit.waypoints["ots_path"]["pos"], (6.2, 1.6, 3.2)), ("reveal -> ghost", kit.waypoints["reveal_chapel"]["pos"], (6.2, 1.6, 3.0)),
              ("low -> ghost", kit.waypoints["graves_low"]["pos"], (6.2, 1.6, 3.2))]
    K.audit(kit, rules, sights)
    return {"name": "Moonlit village churchyard with a stone chapel", "recommended_lighting": "moonlit_night"}
