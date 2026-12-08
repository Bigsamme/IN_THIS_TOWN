"""old_town_canal: an old Dutch-style canal at golden hour. Stone quay walls with coping, mooring rings and
water steps; cobbled quays lined with pollarded limes, iron railings with individual balusters and a bicycle
leaning on them; rows of tall narrow brick and plaster houses with stepped, bell and spout gables, hoist
beams, cornice bands, sash windows with shutters, window boxes in flower, wall lanterns, gutters and
downpipes, shop signs (BAKKERIJ, KOFFIE, an APOTHEEK green cross). Two humped brick bridges with voussoir
arches and stone balustrades carry lamp standards; festoon bulbs cross the water; moored rowboats, a canal
barge with a lit cabin and a tiny motor launch bob; a church tower with a lit clock stands over a roofline
skyline. Water z = 0, quay tops z = 1.6, canal between y = -7 and 7, running along x.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Matrix, Vector  # noqa: E402

D2R = math.pi / 180.0
QZ = 1.6
QY = 7.0
EEL = (2.0, 1.0)
BRIDGES = (-17.0, 20.0)


def build(kit, K):
    rng = kit.rng
    wz = kit.water_z = 0.0
    B = K.Batch(kit)
    # ---------------------------------------------------------------------------------------- water + canal bed
    bm = K.new_bm()
    vs = [bm.verts.new(p) for p in ((-110, -QY - 0.2, wz), (110, -QY - 0.2, wz), (110, QY + 0.2, wz), (-110, QY + 0.2, wz))]
    bm.faces.new(vs)
    kit.obj("oc_water", bm, [K.lighting.water_material("oc_water")], col="WATER")
    kit.water.append("oc_water")
    silt = KB.mat(kit, "oc_silt", "#1c1a14", 0.95, kind="stone", tile=2.0)
    bb = K.new_bm()
    K.bm_box(bb, (0, 0, -2.6), (220, 2 * QY + 1, 0.4))
    kit.obj("oc_bed", bb, [silt], col="DRESSING")
    # ---------------------------------------------------------------------------------------- quays
    qstone = kit.wet(KB.mat(kit, "oc_quay_stone", "#6e675c", 0.8, kind="stone", tile=0.9, bump=0.6, rand_tint=0.4,
                            moss=1.0, moss_z=0.5, moss_band=0.7, moss_color="#2f3a1e", grime=0.8, streaks=0.6,
                            streak_period=1.4, streak_color="#29261f"), 0.5, 0.2, 0.4)
    coping = KB.mat(kit, "oc_coping", "#a59c8a", 0.7, kind="stone", tile=0.5, bump=0.4, rand_tint=0.5, grime=0.6)
    cobble = kit.wet(KB.mat(kit, "oc_cobble", "#5d5850", 0.75, kind="cobble", tile=1.0, bump=0.7, rand_tint=0.3,
                            grime=0.6, macro=0.6), 0.55, 0.45, 0.35)
    iron = KB.mat(kit, "oc_iron", "#18191b", 0.45, kind="rust", tile=0.5, metallic=0.6, wear=0.35)
    for s in (-1, 1):
        wb = K.new_bm()
        x = -60.0
        while x < 60.0:                                                   # quay wall: courses of dressed blocks
            for z0 in (-1.6, -0.9, -0.2, 0.5):
                L = rng.uniform(0.7, 1.4)
                K.bm_box(wb, (x + L / 2, s * (QY + 0.25) + s * rng.uniform(-0.03, 0.03), z0 + 0.35), (L - 0.03, 0.5, 0.68),
                         rand=rng.random())
            x += rng.uniform(0.9, 1.3)
        kit.obj("oc_quaywall_%d" % (s > 0), wb, [qstone], col="DRESSING", bevel=0.02)
        cb = K.new_bm()
        x = -60.0
        while x < 60.0:
            L = rng.uniform(1.1, 1.7)
            K.bm_box(cb, (x + L / 2, s * (QY + 0.3), QZ - 0.2), (L - 0.02, 0.75, 0.4), rand=rng.random())
            x += L
        kit.obj("oc_coping_%d" % (s > 0), cb, [coping], col="DRESSING", bevel=0.02)
        qb = K.new_bm()
        K.bm_box(qb, (0, s * (QY + 4.0), QZ - 0.7), (120.0, 7.4, 1.4))
        kit.obj("oc_quay_%s" % ("n" if s > 0 else "s"), qb, [cobble], col="WALK")
        rb = K.new_bm()                                                   # mooring rings + ladders
        for x in range(-50, 51, 7):
            yy = s * (QY - 0.02)
            K.bm_box(rb, (x, yy, 0.9), (0.12, 0.06, 0.12))
            for k in range(14):
                a = 2 * math.pi * k / 14
                a2 = 2 * math.pi * (k + 1) / 14
                K.bm_rod(rb, (x + 0.14 * math.sin(a), yy - s * 0.05, 0.75 + 0.14 * math.cos(a)),
                         (x + 0.14 * math.sin(a2), yy - s * 0.05, 0.75 + 0.14 * math.cos(a2)), 0.018, 5)
        for x in (-31.0, 9.0, 33.0):
            for dx in (-0.22, 0.22):
                K.bm_rod(rb, (x + dx, s * (QY - 0.05), -1.0), (x + dx, s * (QY - 0.05), QZ + 0.6), 0.025, 6)
            for z in [i * 0.3 - 0.9 for i in range(9)]:
                K.bm_rod(rb, (x - 0.22, s * (QY - 0.05), z), (x + 0.22, s * (QY - 0.05), z), 0.02, 5)
        kit.obj("oc_rings_%d" % (s > 0), rb, [iron], col="DRESSING")
    # water steps down to a landing on the north quay
    KB.stair_flight(kit, K, "oc_watersteps", (-6.0, QY + 2.6, QZ), (-6.0, QY + 0.1, 0.35), width=1.3, rise=0.18,
                    tread_mat=coping, frame_mat=qstone, col="DRESSING")
    # ---------------------------------------------------------------------------------------- houses
    with KB.Offset(kit, K, (0.0, 0.0, QZ)) as B2:
        house_row(kit, K, B2, "n", -46.0, 46.0, QY + 5.0, seed=3)
    with KB.Offset(kit, K, (0.0, 0.0, QZ), yaw=180.0) as B3:
        house_row(kit, K, B3, "s", -46.0, 46.0, QY + 5.0, seed=8)
    for k, yaw in enumerate((-90.0, 90.0)):                               # the canal ends in a water gate under houses
        with KB.Offset(kit, K, (0.0, 0.0, QZ), yaw=yaw) as B5:
            house_row(kit, K, B5, "e%d" % k, -15.0, 15.0, 52.0, seed=13 + k)
        xg = 52.0 if yaw < 0 else -52.0
        gb = K.new_bm()
        sx = -1 if yaw < 0 else 1
        for y in [-7.5 + 0.5 * i for i in range(31)]:
            za = -1.6 if abs(y) > 4.5 else 1.0 * math.sqrt(max(0.0, 1 - (y / 4.5) ** 2)) + 0.1
            K.bm_box(gb, (xg - sx * 0.3, y, (za + QZ) / 2), (0.6, 0.5, QZ - za), rand=rng.random())
        kit.obj("oc_watergate_%d" % k, gb, [qstone], col="DRESSING", bevel=0.01)
        db = K.new_bm()
        K.bm_box(db, (xg + sx * 3.0, 0.0, 0.0), (6.0, 9.0, 3.4))
        kit.obj("oc_watergate_dark_%d" % k, db, [KB.mat(kit, "oc_void", "#050505", 0.9)], col="DRESSING")
    # ---------------------------------------------------------------------------------------- bridges
    for k, xb in enumerate(BRIDGES):
        bridge(kit, K, B, "oc_bridge_%d" % k, xb)
    # ---------------------------------------------------------------------------------------- quay furniture
    for s, ys in ((1, QY + 0.75), (-1, -QY - 0.75)):
        runs, x = [], -45.0
        gaps = [(-7.2, -4.8), (BRIDGES[0] - 3.0, BRIDGES[0] + 3.0), (BRIDGES[1] - 3.0, BRIDGES[1] + 3.0)]
        while x < 45.0:
            g = [gg for gg in gaps if gg[0] <= x + 4.0 and gg[1] > x]
            if g:
                if g[0][0] > x + 0.5:
                    runs.append((x, g[0][0]))
                x = g[0][1]
                continue
            runs.append((x, x + 4.0))
            x += 4.0
        for j, (a, b) in enumerate(runs):
            K.railing(kit, "oc_rail_%s_%d" % ("n" if s > 0 else "s", j), [(a, ys), (b, ys)], h=1.0, spacing=0.13,
                      post=2.0, z=QZ, col="DRESSING")
    for k, x in enumerate((-36.0, -26.0, -20.5, 4.0, 13.0, 31.0, 39.0)):
        lime(kit, K, B, "oc_lime_n%d" % k, x, QY + 1.9, rng)
    for k, x in enumerate((-33.0, -22.0, -3.0, 11.0, 28.0)):
        lime(kit, K, B, "oc_lime_s%d" % k, x, -QY - 1.9, rng)
    bicycle(kit, K, "oc_bicycle", -2.3, QY + 0.98, QZ, yaw=0.0, lean=-12.0)
    bicycle(kit, K, "oc_bicycle_2", 24.6, -QY - 0.98, QZ, yaw=180.0, lean=-10.0, basket=False, frame="#2a4a7a")
    for k, (x, y) in enumerate(((-12.0, QY + 0.5), (-1.0, QY + 0.45), (8.0, QY + 0.5), (-28.0, -QY - 0.5), (16.0, -QY - 0.5))):
        K.bollard(kit, "oc_bollard_%d" % k, x, y, z=QZ)
    K.bench(kit, "oc_bench_n", 7.5, QY + 3.0, yaw=180.0, L=1.9, col="DRESSING")
    for k, (x, y) in enumerate(((10.2, QY + 3.3), (10.8, QY + 3.0))):
        K.crate(kit, "oc_crate_%d" % k, x, y, z=QZ, s=0.55, yaw=rng.uniform(-25, 25))
    # ---------------------------------------------------------------------------------------- boats
    KB.fishing_boat(kit, K, "oc_barge", -27.0, QY - 1.5, wz, yaw=90.0, hull="#2c3f2e", cabin="#c9bba0", length=9.0, lit=True)
    KB.fishing_boat(kit, K, "oc_launch", 30.0, -QY + 1.4, wz, yaw=-90.0, hull="#6a2a22", cabin="#d8d2c2", length=5.5,
                    lit=False)
    for k, (x, y, yaw, colr) in enumerate(((-11.0, QY - 1.2, 84.0, "#3f6a8a"), (-8.6, QY - 1.1, 96.0, "#d9d2c3"),
                                           (13.5, QY - 1.2, 92.0, "#8a3a2a"), (-36.0, -QY + 1.2, -88.0, "#d9d2c3"),
                                           (12.0, -QY + 1.25, -95.0, "#3a5a3a"))):
        ob = K.boat(kit, "oc_rowboat_%d" % k, x, y, wz, yaw=yaw, color=colr, length=3.6)
    # ---------------------------------------------------------------------------------------- practicals
    for k, x in enumerate((-31.0, -4.0, 9.0, 36.0)):
        with KB.Offset(kit, K, (0.0, 0.0, QZ)) as B4:
            K.globe_lamp(kit, B4, "oc_quaylamp_n%d" % k, x, QY + 1.0, h=4.2, energy=60.0)
    for k, x in enumerate((-29.0, 2.0, 31.0)):
        with KB.Offset(kit, K, (0.0, 0.0, QZ)) as B4:
            K.globe_lamp(kit, B4, "oc_quaylamp_s%d" % k, x, -QY - 1.0, h=4.2, energy=60.0,
                         state="flicker" if k == 1 else "lit")
    K.string_lights(kit, B, "oc_festoon_a", (-9.0, QY + 1.0, QZ + 4.3), (-9.0, -QY - 1.0, QZ + 4.3), sag=1.1, flick=(5,),
                    lights=(3, 9))
    K.string_lights(kit, B, "oc_festoon_b", (13.0, QY + 1.0, QZ + 4.3), (13.0, -QY - 1.0, QZ + 4.3), sag=1.0, lights=(4,))
    # ---------------------------------------------------------------------------------------- skyline
    skyline(kit, K, B, rng)
    for k, (c, s, d) in enumerate((((0, 0, 0.6), (120, 14, 1.2), 0.06), ((0, 40, 6), (160, 30, 12), 0.025),
                                   ((0, -40, 6), (160, 30, 12), 0.025))):
        K.fog_bank(kit, "oc_haze_%d" % k, c, s, density=d, drift=1.0 + k * 0.5)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("quay_n", (-0.5, QY + 1.4, QZ), 170.0)
    kit.spawn("quay_n_east", (8.5, QY + 2.0, QZ), 200.0)
    kit.spawn("bridge_top", (BRIDGES[0], 0.0, bridge_z(0.0)), 90.0)
    kit.spawn("quay_s", (4.0, -QY - 2.2, QZ), 0.0)
    kit.spawn("steps", (-6.0, QY + 3.2, QZ), 180.0)
    kit.waypoint("quay_glide", (-14.0, QY + 3.2, QZ + 1.7), (3.0, 0.5, 3.0), 26)
    kit.waypoint("quay_glide_end", (-6.5, QY + 2.4, QZ + 1.8), (2.0, 0.5, 3.6), 26)
    kit.waypoint("crane_canal", (-26.0, 2.0, 15.0), (2.0, 0.5, 2.5), 24)
    kit.waypoint("ots_quay", (-2.4, QY + 3.6, QZ + 1.7), (0.6, 0.3, 4.5), 20)
    kit.waypoint("low_quay", (-1.0, QY - 0.2, QZ + 0.5), (1.5, 1.0, 4.5), 22)
    kit.waypoint("reveal_bridge", (BRIDGES[0] + 1.0, -2.5, bridge_z(-2.5) + 1.7), (3.0, 1.0, 3.8), 26)
    K.audit(kit, [("eel zone", (-6.0, -6.5, wz + 0.05), (11.0, 6.5, 12.0), "SOLID"),
                  ("quay clear", (-5.0, QY + 1.6, QZ + 0.05), (-2.0, QY + 2.8, QZ + 2.0), "SOLID")],
            sights=[("ots -> eel", kit.waypoints["ots_quay"]["pos"], (2.0, 1.0, 4.5)),
                    ("bridge -> eel", kit.waypoints["reveal_bridge"]["pos"], (2.0, 1.0, 4.0))])
    return {"name": "Old town canal at golden hour", "recommended_lighting": "golden_hour"}


# ============================================================================================== houses
GABLES = ("step", "bell", "spout", "step", "neck", "step", "bell")


def house_row(kit, K, B, tag, x0, x1, yf, seed=0):
    import random
    rng = random.Random(seed)
    x = x0
    k = 0
    signs = {2: "BAKKERIJ", 5: "KOFFIE", 9: "ANTIEK", 12: "BOEKEN"} if tag == "n" else {3: "BLOEMEN", 7: "CAFE",
                                                                                        11: "KAAS"}
    while x < x1 - 3.5:
        w = rng.choice((4.2, 4.6, 5.0, 5.6, 6.2))
        floors = rng.choice((3, 3, 4, 4, 5)) if abs(x) < 30 else rng.choice((3, 4))
        canal_house(kit, K, B, "oc_%s_house_%d" % (tag, k), x, w, yf, floors, GABLES[(k + seed) % len(GABLES)], rng,
                    sign=signs.get(k), lit=rng.random(), pharmacy=(tag == "n" and k == 7))
        x += w + rng.uniform(0.0, 0.08)
        k += 1


def canal_house(kit, K, B, name, x0, w, yf, floors, gable, rng, sign=None, lit=0.5, pharmacy=False):
    """A narrow canal house (front at y = yf facing -y, ground z = 0): brick or plaster facade with sandstone
    cornice bands, sash windows (some shuttered, some with window boxes), a door up two steps, a hoist beam and
    hook under the gable top, a gable (step / bell / spout / neck) with coping, a tiled roof behind it, a party-
    wall downpipe from a box gutter, and optional shop sign or wall lantern."""
    brick = KB.mat(kit, "oc_brick", "#7c3b2b", 0.85, kind="brick", tile=1.4, bump=0.6, rand_tint=0.25, grime=0.7,
                   streaks=0.5, streak_period=2.0, streak_color="#2a1c16",
                   palette=["#7c3b2b", "#6a2f24", "#8a4a32", "#5a2a22", "#93563a"])
    plaster = KB.mat(kit, "oc_plaster", "#d8cbb0", 0.85, kind="stone", tile=0.25, bump=0.2, rand_tint=0.2, grime=0.6,
                     streaks=0.6, streak_period=1.8, palette=["#d8cbb0", "#c9b48a", "#e2dcc8", "#b9c2b0", "#d9b9a0"])
    trim = KB.mat(kit, "oc_trim", "#e8e2d2", 0.6, kind="painted_wood", tile=0.5, wear=0.4, rand_tint=0.15)
    stone = KB.mat(kit, "oc_sandstone", "#c2b394", 0.75, kind="stone", tile=0.5, bump=0.4, rand_tint=0.3, grime=0.7)
    glass = KB.mat(kit, "oc_glass", "#121618", 0.06)
    door = KB.mat(kit, "oc_door", "#2f4a3a", 0.55, kind="painted_wood", tile=0.5, wear=0.5,
                  palette=["#2f4a3a", "#1f2f4a", "#6a1f1f", "#2a2a2a", "#3a5a6a"])
    roof = KB.mat(kit, "oc_roof", "#4a3a36", 0.7, kind="tiles", tile=0.8, bump=0.6, rand_tint=0.35, moss=0.6, moss_top=0.3)
    zinc = KB.mat(kit, "oc_zinc", "#5f6266", 0.45, kind="rust", tile=0.5, metallic=0.6, wear=0.3)
    mats = [brick, trim, stone, glass, door, plaster, roof, zinc]
    use_plaster = rng.random() < 0.3
    wall_mi = 5 if use_plaster else 0
    r = rng.random()
    fh = 3.0
    H = floors * fh + 0.4
    D = 9.0
    xc = x0 + w / 2
    bm = K.new_bm()
    rb = K.new_bm()
    K.bm_box(bm, (xc, yf + D / 2, H / 2), (w - 0.02, D, H), mi=wall_mi, rand=r)
    for f in range(1, floors + 1):                                        # cornice / string-course bands
        K.bm_box(bm, (xc, yf - 0.06, f * fh + 0.02), (w, 0.14, 0.16), mi=2, rand=rng.random())
    K.bm_box(bm, (xc, yf - 0.08, 0.3), (w, 0.18, 0.6), mi=2, rand=rng.random())     # plinth
    # ---- gable
    top = H
    ns = 4
    hs = 0.75
    if gable in ("step", "neck"):
        steps = ns if gable == "step" else 2
        for k in range(steps):
            ww = w - 2 * k * (w / 2 - (0.8 if gable == "step" else 1.4)) / steps
            K.bm_box(bm, (xc, yf + 0.18, H + (k + 0.5) * hs), (ww, 0.36, hs), mi=wall_mi, rand=r)
            for sd in (-1, 1):
                K.bm_box(bm, (xc + sd * (ww / 2 - 0.12), yf + 0.16, H + (k + 1) * hs + 0.05), (0.42, 0.5, 0.1), mi=2)
        top = H + steps * hs
        if gable == "neck":                                               # the neck: a tall narrow panel + scrolls
            K.bm_box(bm, (xc, yf + 0.18, top + 0.9), (1.6, 0.36, 1.8), mi=wall_mi, rand=r)
            for sd in (-1, 1):
                K.bm_poly_slab(bm, [(xc + sd * 0.8, yf - 0.02, top), (xc + sd * 1.5, yf - 0.02, top),
                                    (xc + sd * 0.8, yf - 0.02, top + 1.2)], 0.3, mi=2)
            K.bm_box(bm, (xc, yf + 0.16, top + 1.85), (2.0, 0.5, 0.12), mi=2)
            top += 1.8
        K.bm_box(bm, (xc, yf + 0.16, top + 0.25), (0.35, 0.35, 0.5), mi=2)                # finial plinth
        K.bm_ball(bm, (xc, yf + 0.16, top + 0.62), 0.2, 10, 6, mi=2)
    elif gable == "bell":
        n = 14
        pts = []
        for k in range(n + 1):
            u = k / n
            xx = x0 + 0.15 + u * (w - 0.3)
            prof = math.sin(math.pi * u) ** 0.7
            pts.append((xx, yf - 0.0, H + 3.0 * prof * (0.85 + 0.15 * math.cos(6 * math.pi * u))))
        K.bm_poly_slab(bm, [(x0 + 0.15, yf, H), (x0 + w - 0.15, yf, H)] + pts[1:-1][::-1], 0.36, mi=wall_mi, rand=r)
        for a, b in zip(pts[:-1], pts[1:]):
            K.bm_beam(bm, (a[0], yf - 0.05, a[2] + 0.06), (b[0], yf - 0.05, b[2] + 0.06), 0.18, 0.12, mi=2)
        top = H + 3.0
        K.bm_ball(bm, (xc, yf - 0.02, top + 0.15), 0.2, 10, 6, mi=2)
    else:                                                                 # spout: plain triangle with a cornice lip
        K.bm_poly_slab(bm, [(x0 + 0.1, yf, H), (x0 + w - 0.1, yf, H), (xc, yf, H + 2.6)], 0.36, mi=wall_mi, rand=r)
        for sd in (-1, 1):
            K.bm_beam(bm, (xc + sd * (w / 2 - 0.05), yf - 0.06, H + 0.05), (xc, yf - 0.06, H + 2.65), 0.2, 0.14, mi=2)
        top = H + 2.6
    # hoist beam with a hook, just under the gable top
    hz = top - (1.0 if gable != "bell" else 1.3)
    K.bm_beam(bm, (xc, yf + 0.1, hz), (xc, yf - 0.95, hz), 0.16, 0.2, mi=1)
    K.bm_rod(bm, (xc, yf - 0.85, hz - 0.1), (xc, yf - 0.85, hz - 0.6), 0.012, 4, mi=7)
    K.bm_rod(bm, (xc, yf - 0.85, hz - 0.6), (xc + 0.06, yf - 0.85, hz - 0.72), 0.02, 4, mi=7)
    gw = K.new_bm()
    K.window(kit, B, gw, xc, yf, hz - 1.0, w=0.7, h=0.9, style="dark" if rng.random() < 0.6 else "warm",
             mi_trim=1, mi_glass=3)
    kit.obj(name + "_gablewin", gw, mats, col="DRESSING", bevel=0.004)
    # roof behind the gable (ridge along y)
    rz = top - 0.6
    for sd in (-1, 1):
        K.bm_poly_slab(rb, [(xc + sd * (w / 2 + 0.05), yf + 0.36, H - 0.1), (xc, yf + 0.36, rz),
                            (xc, yf + D, rz), (xc + sd * (w / 2 + 0.05), yf + D, H - 0.1)], 0.12, mi=6, rand=rng.random())
    if rng.random() < 0.6:                                                # a dormer-ish chimney
        K.bm_box(rb, (xc + rng.uniform(-0.6, 0.6), yf + D * 0.6, rz + 0.5), (0.6, 0.8, 1.4), mi=0, rand=r)
    # ---- windows
    nw = 2 if w < 5.0 else 3
    styles = ["warm", "dark", "warm", "blinds", "dark", "warm"]
    for f in range(1, floors):
        for i in range(nw):
            x = x0 + w * (i + 0.5) / nw
            st = rng.choice(styles) if rng.random() < 0.4 + 0.5 * lit else "dark"
            if pharmacy and f == 1 and i == 0:
                st = "tv"
            sh = rng.choice((None, None, "open", "closed")) if f < floors - 1 else None
            K.window(kit, B, bm, x, yf, f * fh + 1.5, w=0.95 if nw == 3 else 1.1, h=1.7, style=st, shutters=sh,
                     mi_trim=1, mi_glass=3, tag=name)
            if f == 1 and rng.random() < 0.55:                            # window box in flower
                fb = B.bm("oc_flowerboxes", [KB.mat(kit, "oc_box", "#4a3324", 0.8, kind="wood", tile=0.4)], bevel=0.004)
                K.bm_box(fb, (x, yf - 0.3, f * fh + 0.42), (1.05, 0.26, 0.24), rand=rng.random())
                fl = B.bm("oc_flowers", [KB.mat(kit, "oc_flowers", "#c83a4a", 0.7, rand_tint=0.0, kind="fabric",
                                                palette=["#c83a4a", "#e8d24a", "#e86a9a", "#f0f0e8", "#b04ac8"])])
                lv = B.bm("oc_leaves", [KB.mat(kit, "oc_leaves", "#3f6a2a", 0.7, kind="fabric", rand_tint=0.4)])
                for q in range(9):
                    K.bm_ball(lv, (x - 0.45 + 0.11 * q, yf - 0.3 + rng.uniform(-0.06, 0.06), f * fh + 0.6),
                              rng.uniform(0.08, 0.13), 6, 4, rand=rng.random())
                    if rng.random() < 0.7:
                        K.bm_ball(fl, (x - 0.45 + 0.11 * q + rng.uniform(-0.04, 0.04), yf - 0.36, f * fh + 0.7 + rng.uniform(0, 0.08)),
                                  rng.uniform(0.045, 0.07), 6, 4, rand=rng.random())
    # ---- ground floor: door up two steps, shop window or another sash
    dx = x0 + (0.9 if rng.random() < 0.5 else w - 0.9)
    K.bm_box(bm, (dx, yf - 0.01, 1.25), (1.0, 0.06, 2.3), mi=4, rand=rng.random())
    K.bm_box(bm, (dx, yf - 0.06, 2.55), (1.3, 0.14, 0.24), mi=2)
    for sd in (-1, 1):
        K.bm_box(bm, (dx + sd * 0.58, yf - 0.06, 1.25), (0.14, 0.12, 2.5), mi=2)
    for k in range(2):
        K.bm_box(bm, (dx, yf - 0.25 - 0.25 * k, 0.09 + 0.18 * k - 0.18), (1.4 - 0.1 * k, 0.5, 0.18), mi=2)
    K.bm_box(bm, (dx, yf - 0.06, 2.05), (0.8, 0.05, 0.4), mi=3)                      # fanlight
    sx = x0 + w - 1.6 if dx < xc else x0 + 1.6
    if sign:
        K.bm_box(B.bm("fg_win_warm", [K.fgm(kit, "win_warm")], col="PRACTICAL", shadow=False),
                 (sx, yf - 0.02, 1.55), (2.0, 0.03, 1.7), rand=rng.random())
        for dz in (0.65, 2.45):
            K.bm_box(bm, (sx, yf - 0.06, dz), (2.3, 0.14, 0.12), mi=1)
        for dd in (-1.1, 0.0, 1.1):
            K.bm_box(bm, (sx + dd, yf - 0.06, 1.55), (0.08, 0.12, 1.8), mi=1)
        brd = K.new_bm()
        K.bm_box(brd, (xc, yf - 0.07, 2.78), (w - 0.6, 0.06, 0.42), rand=rng.random())
        kit.obj(name + "_fascia", brd, [KB.mat(kit, "oc_fascia", "#1e2a22", 0.5, kind="painted_wood", tile=0.4, wear=0.3,
                                               palette=["#1e2a22", "#2a1e1e", "#1e2230", "#3a2a1a"])], col="DRESSING")
        K.sign_text(kit, name + "_sign", sign, (xc, yf - 0.11, 2.78), 0.0, 0.26,
                    KB.mat(kit, "oc_gilt", "#d8b45a", 0.3, metallic=0.8), fit=w - 1.0)
        if rng.random() < 0.6:                                            # a hanging bracket sign that sways
            hb = K.new_bm()
            K.bm_beam(hb, (sx, yf, 3.35), (sx, yf - 0.9, 3.35), 0.04, 0.04)
            kit.obj(name + "_bracket", hb, [zinc], col="DRESSING")
            pv = K.new_bm()
            K.bm_box(pv, (0.0, -0.45, -0.35), (0.05, 0.6, 0.5), rand=rng.random())
            ob = kit.obj(name + "_hangsign", pv, [KB.mat(kit, "oc_hangsign", "#7a2a1a", 0.6, kind="painted_wood", wear=0.5,
                                                         palette=["#7a2a1a", "#1a3a5a", "#2a4a2a"])], col="DRESSING")
            ob.location = (sx, yf, 3.3)
            ob["sway"] = 5.0
    else:
        K.window(kit, B, bm, sx, yf, 1.55, w=1.1, h=1.6, style=rng.choice(("warm", "dark", "blinds")),
                 shutters=rng.choice((None, "closed")), mi_trim=1, mi_glass=3, tag=name + "g")
    if pharmacy:                                                          # APOTHEEK: a green neon cross
        cb = K.new_bm()
        K.bm_box(cb, (sx, yf - 0.95, 3.4), (0.1, 0.5, 0.16))
        K.bm_box(cb, (sx, yf - 0.95, 3.4), (0.1, 0.16, 0.5))
        neon = K.glow_obj(kit, name + "_cross", cb, kit.mat("kb_neon_green", "#40ff7a", 0.3, emit=22.0, emit_color="#30ff70"))
        neon["emit_flicker"], neon["phase"] = 0.15, 1.3
        K.plight(kit, name + "_cross_light", "POINT", (sx, yf - 1.2, 3.4), "#40ff80", 30.0, radius=0.2, volume=0.4,
                 keep=True)
        hb = K.new_bm()
        K.bm_beam(hb, (sx, yf, 3.4), (sx, yf - 0.85, 3.4), 0.04, 0.04)
        kit.obj(name + "_crossarm", hb, [zinc], col="DRESSING")
    elif rng.random() < 0.55:
        K.wall_lantern(kit, name + "_lantern", dx + (0.95 if dx < xc else -0.95), yf, 2.3, energy=22.0)
    # gutter + downpipe on the party wall
    K.gutter(rb, x0 + 0.1, x0 + w - 0.1, yf + 0.5, H - 0.05, 7)
    K.downpipe(rb, x0 + 0.12, yf + 0.5, yf, H - 0.1, 7)
    kit.obj(name, bm, mats, col="SOLID", bevel=0.006)
    kit.obj(name + "_roof", rb, mats, col="DRESSING", bevel=0.006)


# ============================================================================================== bridge
def bridge_z(y):
    return QZ + 0.9 * max(0.0, 1.0 - (y / 9.0) ** 2)


def bridge(kit, K, B, name, xb):
    """A humped brick bridge along y: a barrel vault of individual voussoirs over the water, brick spandrels,
    a cobbled deck (WALK), stone balustrades with turned balusters, and four lamp standards at the ends."""
    rng = kit.rng
    brick = KB.mat(kit, "oc_bridge_brick", "#6e3428", 0.85, kind="brick", tile=1.5, bump=0.6, rand_tint=0.3, grime=0.8,
                   moss=1.0, moss_z=0.4, moss_band=0.9, moss_color="#2f3a1e", streaks=0.6, streak_period=1.6)
    stone = KB.mat(kit, "oc_bridge_stone", "#b5aa92", 0.75, kind="stone", tile=0.5, bump=0.4, rand_tint=0.35, grime=0.7)
    cob = kit.wet(KB.mat(kit, "oc_bridge_cobble", "#5a554e", 0.75, kind="cobble", tile=1.0, bump=0.7, rand_tint=0.3),
                  0.5, 0.4, 0.35)
    W = 4.6
    span, rise, spring = 6.4, 2.1, -0.2
    bm = K.new_bm()
    n = 25
    for i in range(n):                                                    # voussoirs: the vault, stone by stone
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        p0 = Vector((0.0, -span * math.cos(a0), spring + rise * math.sin(a0)))
        p1 = Vector((0.0, -span * math.cos(a1), spring + rise * math.sin(a1)))
        mid = (p0 + p1) / 2
        nrm = Vector((0.0, -math.cos((a0 + a1) / 2) * rise, math.sin((a0 + a1) / 2) * span)).normalized()
        for sd in (-1, 1):                                                 # the face rings stand proud
            K.bm_beam(bm, (xb + sd * (W / 2 - 0.15), mid.y, mid.z), (xb + sd * (W / 2 - 0.15) + 0.0, mid.y + nrm.y * 0.55,
                                                                     mid.z + nrm.z * 0.55),
                      0.34, (p1 - p0).length * 0.96, mi=1, rand=rng.random())
        K.bm_beam(bm, (xb - W / 2 + 0.3, mid.y, mid.z + 0.02), (xb + W / 2 - 0.3, mid.y, mid.z + 0.02), 0.22,
                  (p1 - p0).length * 1.02, mi=0, rand=rng.random())
    ys = [-9.0 + 0.3 * k for k in range(61)]                              # spandrels: brick from vault to deck
    for a, b in zip(ys[:-1], ys[1:]):
        yc = (a + b) / 2
        za = spring + rise * math.sqrt(max(0.0, 1 - (yc / span) ** 2)) if abs(yc) < span else -1.6
        zt = bridge_z(yc) - 0.05
        if zt - za > 0.05:
            for sd in (-1, 1):
                K.bm_box(bm, (xb + sd * (W / 2 - 0.2), yc, (za + zt) / 2), (0.4, 0.31, zt - za), mi=0, rand=rng.random())
    kit.obj(name, bm, [brick, stone], col="DRESSING", bevel=0.01)
    db = K.new_bm()                                                       # cobbled deck (humped)
    for a, b in zip(ys[:-1], ys[1:]):
        za, zb = bridge_z(a), bridge_z(b)
        K.bm_poly_slab(db, [(xb - W / 2 + 0.4, a, za), (xb + W / 2 - 0.4, a, za), (xb + W / 2 - 0.4, b, zb),
                            (xb - W / 2 + 0.4, b, zb)], 0.12)
    kit.obj(name + "_deck", db, [cob], col="WALK")
    for sd in (-1, 1):                                                    # balustrades, one per side
        pb = K.new_bm()
        xx = xb + sd * (W / 2 - 0.2)
        for a, b in zip(ys[:-1], ys[1:]):
            if abs(a) > 8.4:
                continue
            za, zb = bridge_z(a), bridge_z(b)
            K.bm_beam(pb, (xx, a, za + 0.08), (xx, b, zb + 0.08), 0.42, 0.16, mi=0)        # plinth
            K.bm_beam(pb, (xx, a, za + 0.95), (xx, b, zb + 0.95), 0.4, 0.14, mi=0)        # coping
            yc = (a + b) / 2
            zc = bridge_z(yc)
            K.bm_cyl(pb, (xx, yc, zc + 0.16), 0.06, 0.16, 8, mi=0, r2=0.1)                # turned baluster
            K.bm_cyl(pb, (xx, yc, zc + 0.32), 0.1, 0.36, 8, mi=0, r2=0.05)
            K.bm_cyl(pb, (xx, yc, zc + 0.68), 0.05, 0.2, 8, mi=0, r2=0.08)
        for y in (-8.6, -4.5, 0.0, 4.5, 8.6):
            z = bridge_z(y)
            K.bm_box(pb, (xx, y, z + 0.55), (0.5, 0.5, 1.1), mi=0, rand=rng.random())
            K.bm_box(pb, (xx, y, z + 1.14), (0.58, 0.58, 0.1), mi=0)
        kit.obj(name + "_balustrade_%d" % (sd > 0), pb, [stone], col="SOLID", bevel=0.008)
    for k, (dx, y) in enumerate(((-1, -8.6), (1, -8.6), (-1, 8.6), (1, 8.6))):
        z = bridge_z(y)
        with KB.Offset(kit, K, (0.0, 0.0, z + 1.2)) as B4:
            K.globe_lamp(kit, B4, "%s_lamp_%d" % (name, k), xb + dx * (W / 2 - 0.2), y, h=3.0, energy=45.0,
                         globe="globe_white" if (k == 1 and xb < 0) else "globe_warm",
                         color="#bfe0ff" if (k == 1 and xb < 0) else None, keep=(k == 1 and xb < 0))


# ============================================================================================== props
def lime(kit, K, B, name, x, y, rng):
    """A pollarded lime: a stout trunk with knuckled stubs and a tight cloud of leafy balls (rand tint)."""
    bark = KB.mat(kit, "oc_bark", "#4a4238", 0.9, kind="wood", tile=0.4, bump=0.7, rand_tint=0.3, moss=0.7, moss_z=0.5)
    leaf = KB.mat(kit, "oc_lime_leaf", "#4a6a2a", 0.75, kind="fabric", tile=0.08, bump=0.4, rand_tint=0.5,
                  palette=["#4a6a2a", "#5a7a30", "#6a8a3a", "#3f5f28"])
    bm = K.new_bm()
    h = rng.uniform(4.2, 5.2)
    K.bm_cyl(bm, (x, y, QZ - 0.1), 0.26, h, 10, r2=0.18, rand=rng.random())
    kit.obj(name, bm, [bark], col="SOLID", bevel=0.01)
    br = B.bm("oc_lime_branches", [bark])
    lf = B.bm("oc_lime_leaves", [leaf])
    top = Vector((x, y, QZ + h - 0.2))
    for k in range(6):
        a = 2 * math.pi * k / 6 + rng.uniform(-0.3, 0.3)
        e = top + Vector((math.cos(a) * 1.0, math.sin(a) * 1.0, rng.uniform(0.7, 1.3)))
        K.bm_rod(br, top, e, 0.08, 6, r2=0.05)
        K.bm_ball(br, e, 0.12, 6, 4)
        for j in range(3):
            c = e + Vector((rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), rng.uniform(0.0, 0.9)))
            K.bm_ball(lf, c, rng.uniform(0.6, 1.0), 9, 6, rand=rng.random(), scale=(1.0, 1.0, 0.8))


def bicycle(kit, K, name, x, y, z, yaw=0.0, lean=-12.0, basket=True, frame="#7a1f1f"):
    """A Dutch bicycle leaning on the railing: spoked wheels, step-through frame, mudguards, chain guard,
    saddle, swept-back bars, a rack and a wicker basket of flowers."""
    fm = KB.mat(kit, "oc_bike_" + frame, frame, 0.4, kind="painted_wood", tile=0.3, wear=0.3, world=False)
    chrome = KB.mat(kit, "oc_chrome", "#b8bcc0", 0.2, metallic=1.0)
    rub = KB.mat(kit, "oc_tyre", "#141414", 0.8)
    wick = KB.mat(kit, "oc_wicker", "#a07a46", 0.8, kind="fabric", bump=0.6, world=False)
    bm = K.new_bm()
    R = 0.34
    for wx in (-0.55, 0.55):
        c = Vector((wx, 0.0, R))
        n = 24
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            K.bm_rod(bm, c + Vector((R * math.cos(a0), 0, R * math.sin(a0))), c + Vector((R * math.cos(a1), 0, R * math.sin(a1))),
                     0.022, 6, mi=2)
            K.bm_rod(bm, c + Vector((0.92 * R * math.cos(a0), 0, 0.92 * R * math.sin(a0))),
                     c + Vector((0.92 * R * math.cos(a1), 0, 0.92 * R * math.sin(a1))), 0.008, 4, mi=1)
        for k in range(12):
            a = 2 * math.pi * k / 12
            K.bm_rod(bm, c, c + Vector((0.9 * R * math.cos(a), 0.0, 0.9 * R * math.sin(a))), 0.003, 3, mi=1)
        for k in range(10):                                                # mudguard
            a0, a1 = math.pi * (0.1 + 0.08 * k), math.pi * (0.1 + 0.08 * (k + 1))
            K.bm_rod(bm, c + Vector((1.12 * R * math.cos(a0), 0, 1.12 * R * math.sin(a0))),
                     c + Vector((1.12 * R * math.cos(a1), 0, 1.12 * R * math.sin(a1))), 0.03, 4, mi=0)
    bb = Vector((0.0, 0.0, R))
    head = Vector((0.42, 0.0, 0.86))
    seat = Vector((-0.2, 0.0, 0.78))
    for a, b in ((bb, head), (bb + Vector((0, 0, 0.05)), head + Vector((0, 0, -0.1))), (bb, seat), (seat, Vector((-0.55, 0, R))),
                 (bb, Vector((-0.55, 0, R))), (head, Vector((0.55, 0, R))), (head, head + Vector((0, 0, 0.18)))):
        K.bm_rod(bm, a, b, 0.024, 6, mi=0)
    K.bm_rod(bm, head + Vector((0, 0, 0.18)), head + Vector((-0.15, -0.28, 0.2)), 0.015, 5, mi=1)
    K.bm_rod(bm, head + Vector((0, 0, 0.18)), head + Vector((-0.15, 0.28, 0.2)), 0.015, 5, mi=1)
    K.bm_rod(bm, seat, seat + Vector((-0.04, 0, 0.14)), 0.014, 5, mi=1)
    K.bm_box(bm, seat + Vector((-0.04, 0, 0.17)), (0.26, 0.15, 0.06), mi=2)
    K.bm_box(bm, Vector((-0.27, 0.06, R)), (0.42, 0.02, 0.12), mi=0)           # chain guard
    K.bm_box(bm, Vector((-0.5, 0, 0.74)), (0.4, 0.14, 0.03), mi=1)            # rack
    if basket:
        K.bm_box(bm, head + Vector((0.2, 0, -0.08)), (0.3, 0.36, 0.24), mi=3)
        fl = KB.mat(kit, "oc_flowers", "#c83a4a", 0.7, kind="fabric", palette=["#c83a4a", "#e8d24a", "#e86a9a", "#f0f0e8"])
        for k in range(7):
            K.bm_ball(bm, head + Vector((0.2 + 0.08 * math.cos(k), 0.1 * math.sin(k * 2.1), 0.07 + 0.04 * (k % 2))), 0.05, 6, 4,
                      mi=4, rand=k / 7.0)
    ob = kit.obj(name, bm, [fm, chrome, rub, wick, KB.mat(kit, "oc_flowers", "#c83a4a", 0.7, kind="fabric")],
                 col="DRESSING")
    ob.location = (x, y, z)
    ob.rotation_euler = (lean * D2R, 0.0, yaw * D2R)
    return ob


def skyline(kit, K, B, rng):
    """Beyond the canal rows: roofline silhouettes with sparse lit windows, and a church tower with a lit
    clock and a copper spire."""
    town = KB.mat(kit, "oc_far_roofs", "#2a2522", 0.9, kind="brick", tile=0.5, rand_tint=0.4)
    bm = K.new_bm()
    lights = []
    for s in (-1, 1):
        x = -80.0
        while x < 80.0:
            w = rng.uniform(4.0, 7.0)
            h = rng.uniform(11.0, 17.0)
            y0 = s * rng.uniform(26.0, 34.0)
            K.bm_box(bm, (x + w / 2, y0, h / 2), (w - 0.1, 8.0, h), rand=rng.random())
            tri = [(x + 0.05, y0 - s * 4.0, h), (x + w - 0.05, y0 - s * 4.0, h), (x + w / 2, y0 - s * 4.0, h + w * 0.6)]
            K.bm_poly_slab(bm, tri if s > 0 else [tri[1], tri[0], tri[2]], 8.0, rand=rng.random())
            for k in range(rng.randint(0, 3)):
                lights.append((x + rng.uniform(0.8, w - 0.8), y0 - s * 4.05, rng.uniform(4.0, h - 1.0)))
            x += w
    kit.obj("oc_skyline", bm, [town], col="DRESSING")
    KB.far_lights(kit, K, B, lights, K.fgm(kit, "far_window"), r=0.3)
    tb = K.new_bm()
    cx, cy = 8.0, 46.0
    K.bm_box(tb, (cx, cy, 13.0), (6.0, 6.0, 26.0), rand=0.3)
    K.bm_box(tb, (cx, cy, 26.4), (6.6, 6.6, 0.8), rand=0.3)
    K.bm_cyl(tb, (cx, cy, 26.8), 2.4, 4.5, 8, rand=0.3)
    for k in range(8):
        a = 2 * math.pi * k / 8
        K.bm_box(tb, (cx + 2.5 * math.cos(a), cy + 2.5 * math.sin(a), 29.0), (0.3, 0.3, 4.0), rand=0.3)
    kit.obj("oc_church", tb, [KB.mat(kit, "oc_church_brick", "#4a3a32", 0.85, kind="brick", tile=0.8, grime=0.8)],
            col="DRESSING", bevel=0.02)
    sb = K.new_bm()
    K.bm_cyl(sb, (cx, cy, 31.3), 2.5, 10.0, 8, r2=0.05)
    K.bm_ball(sb, (cx, cy, 41.5), 0.35, 8, 6)
    kit.obj("oc_spire", sb, [KB.mat(kit, "oc_copper", "#4f8a74", 0.55, kind="rust", tile=0.6, metallic=0.5, wear=0.2)],
            col="DRESSING")
    cb = K.new_bm()
    K.bm_cyl(cb, (0.0, 0.0, 0.0), 1.4, 0.06, 24)
    ob = K.glow_obj(kit, "oc_clock", cb, kit.mat("kb_clock_face", "#fff2cc", 0.4, emit=5.0, emit_color="#ffe2a0"))
    ob.rotation_euler = (math.pi / 2, 0.0, 0.0)
    ob.location = (cx, cy - 3.0, 21.5)
    hb = K.new_bm()
    K.bm_box(hb, (cx + 0.3, cy - 3.12, 21.8), (0.12, 0.04, 0.9), rot_z=0.0)
    K.bm_box(hb, (cx - 0.25, cy - 3.12, 21.4), (0.6, 0.04, 0.1))
    kit.obj("oc_clock_hands", hb, [KB.mat(kit, "oc_iron", "#18191b", 0.45, kind="rust", tile=0.5, metallic=0.6)],
            col="DRESSING")
