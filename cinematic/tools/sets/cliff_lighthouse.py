"""cliff_lighthouse: a red-and-white lighthouse on a basalt headland at night, its two beams sweeping the
mist; a whitewashed keeper's cottage with lit windows, laundry and a picket garden; a timber stair hung on
the cliff face in two flights with rope railings and storm lanterns; a lower boardwalk to a jetty on piles
with a lit fishing boat, rowboats, creels and a lone mooring pile off its end (the kraken coils that one);
sea stacks with heaving foam, a surf line along the cliff foot, far headlands with a second light, a moon in
a cloud break. Water z = 0, cliff top z = 14, land +y, the sea and the creature -y.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
TOP = 14.0


def y_edge(x):
    y = 11.6 + 0.6 * math.exp(-((x - 0.0) / 9.0) ** 4)                  # the stair bay sits back a little
    y -= 8.6 * math.exp(-((x + 27.0) / 7.5) ** 2)                     # the lighthouse headland
    w = min(1.0, max(0.0, (abs(x - 2.0) - 13.0) / 6.0))
    y += w * (2.4 * math.sin(x * 0.11) + 1.4 * math.sin(x * 0.27 + 2.0) + 0.02 * (x - 2.0) * (1 if x > 0 else -0.6))
    return y


PROFILE = [(-40, -7.0), (-16, -5.0), (-8, -3.2), (-4, -1.6), (-2.2, -0.4), (-1.4, 0.7), (-0.8, 2.0), (-0.45, 4.2),
           (-0.2, 7.2), (0.0, 10.2), (0.18, 12.6), (0.45, 13.6), (0.9, 13.92), (2.0, 13.95), (8.0, 13.96),
           (14.0, 14.2), (24.0, 15.4), (40.0, 18.5), (70.0, 26.0)]


def prof(v):
    for (a, za), (b, zb) in zip(PROFILE[:-1], PROFILE[1:]):
        if v <= b:
            u = (v - a) / (b - a)
            u = u * u * (3 - 2 * u)
            return za + (zb - za) * u
    return PROFILE[-1][1]


def build(kit, K):
    rng = kit.rng
    wz = kit.water_z = 0.0
    B = K.Batch(kit)
    # ---------------------------------------------------------------------------------------- sea + cliffs
    bm = K.new_bm()
    vs = [bm.verts.new(p) for p in ((-320, -320, wz), (320, -320, wz), (320, 14, wz), (-320, 14, wz))]
    bm.faces.new(vs)
    kit.obj("cl_water", bm, [K.lighting.water_material("cl_water")], col="WATER")
    kit.water.append("cl_water")
    rock_m = (KB.mat(kit, "basalt", "#6b655c", 0.86, kind="stone", tile=1.6, bump=0.6, macro=0.8, grime=0.6,
                            streaks=0.7, streak_period=2.2, streak_color="#1d1a17", moss=1.0, moss_z=-0.2,
                            moss_band=1.6, moss_top=0.9, moss_color="#3a4a22"))
    grass_m = KB.mat(kit, "turf", "#3b4a2a", 0.92, kind="stone", tile=4.0, bump=0.3, macro=0.9, grime=0.2,
                     palette=["#3b4a2a", "#4d5530", "#5a5a3a", "#33402a"], rand_tint=0.3)
    vs_ = [-40, -16, -10, -7, -5, -3.6, -2.6, -2.0, -1.5, -1.1, -0.8, -0.62, -0.5, -0.42, -0.35, -0.28, -0.22, -0.16,
           -0.1, -0.05, 0.0, 0.05, 0.1, 0.15, 0.22, 0.3, 0.4, 0.52, 0.65, 0.8, 1.0, 1.6, 2.6, 4.0, 6.0, 9.0, 13.0, 18.0,
           26.0, 40.0, 70.0]
    xs = [-150 + 0.75 * i for i in range(401)]

    def cliff(i, j):
        x, v = xs[i], vs_[j]
        ye = y_edge(x)
        z = prof(v)
        face = max(0.0, min(1.0, (z - 0.8) / 2.0)) * max(0.0, min(1.0, (13.6 - z) / 1.5))
        calm = 0.6 if -10.0 < x < 10.0 else 1.0                      # the stair face stays a little flatter
        dy = calm * face * (0.45 * math.sin(z * 2.3 + 1.7 * math.sin(x * 0.4)) + 0.6 * KB.fbm(x * 2.2, z * 2.6, 3.0)
                            + 0.25 * math.sin(x * 1.9 + 3.0 * math.sin(z * 0.7)) + 0.3)
        dy += 0.25 * KB.fbm(x * 0.8, v * 0.8, 7.0) * (1.0 - face)
        if v > 0.9:
            z += 0.06 * KB.fbm(x * 1.5, v * 1.5, 1.0) - 0.06
        elif v < -0.6:
            z += 0.35 * KB.fbm(x * 1.7, v * 2.0, 5.0)
        return (x, ye + v + dy, z)

    def cmat(c):
        return 1 if c.z > 13.85 and c.y > y_edge(c.x) + 0.7 else 0
    KB.grid(kit, K, "cl_cliffs", len(xs), len(vs_), cliff, [rock_m, grass_m], mi_fn=cmat)
    # talus boulders along the foot, sea stacks, a surf line
    tb = K.new_bm()
    for k in range(150):
        x = rng.uniform(-110, 110)
        if -9.5 < x < 12.5 and rng.random() < 0.7:
            continue
        ye = y_edge(x)
        y = ye - rng.uniform(1.4, 3.6)
        r = rng.uniform(0.4, 1.4)
        KB.rock(tb, (x, y, prof(y - ye) + r * 0.2), r, rng)
    stacks = [(-17.0, 0.5, 3.2, 5.5), (-38.0, -4.0, 4.0, 8.5), (-46.0, 1.0, 2.2, 4.0), (22.0, 3.0, 3.0, 6.0),
              (31.0, -6.0, 2.4, 3.5), (-24.0, -16.0, 1.6, 2.0), (19.0, -24.0, 1.4, 1.6), (40.0, 1.0, 3.6, 9.0)]
    for (x, y, r, h) in stacks:
        for k in range(int(3 + h / 2)):
            KB.rock(tb, (x + rng.uniform(-0.4, 0.4) * r, y + rng.uniform(-0.4, 0.4) * r, -1.0 + k * h / (3 + h / 2)),
                    r * (1.0 - 0.12 * k), rng, squash=(1.0, 0.9, 0.9))
    for k in range(70):                                                    # outcrops and ledges on the face
        x = rng.uniform(-60, 45)
        if -9.0 < x < 9.0 and rng.random() < 0.6:
            continue
        z = rng.uniform(1.5, 12.5)
        r = rng.uniform(0.5, 1.4)
        KB.rock(tb, (x, y_edge(x) - 0.25 + (0.4 if -9 < x < 9 else 0.0), z), r, rng, squash=(1.6, 0.7, 0.55))
    kit.obj("cl_rocks", tb, [rock_m], col="DRESSING", smooth=True)
    foam_m = KB.mat(kit, "foam", "#dfe7ea", 0.85, kind="fabric", tile=0.3, bump=0.6, rand_tint=0.25)
    for k, (x, y, r, h) in enumerate(stacks):
        fb = K.new_bm()
        n = int(10 + r * 6)
        for i in range(n):
            a = 2 * math.pi * i / n + rng.uniform(-0.1, 0.1)
            rr = r * rng.uniform(1.05, 1.5)
            K.bm_ball(fb, (rr * math.cos(a), rr * math.sin(a), 0.02), rng.uniform(0.25, 0.6), 8, 5,
                      scale=(1.6, 1.0, 0.22), yaw=a, rand=rng.random())
        ob = kit.obj("cl_stack_foam_%d" % k, fb, [foam_m], col="DRESSING", smooth=True)
        ob.location = (x, y, wz)
        ob["bob"] = 2.2
    for seg in range(14):                                                  # the surf line at the cliff foot
        x0 = -110 + seg * 16
        if 4.0 < x0 + 8 < 12.0:
            continue
        fb = K.new_bm()
        for i in range(40):
            x = x0 + rng.uniform(0, 16)
            ye = y_edge(x)
            y = ye - rng.uniform(1.8, 3.2)
            K.bm_ball(fb, (x - x0, y, 0.03), rng.uniform(0.3, 0.9), 8, 5, scale=(2.2, 0.8, 0.2), rand=rng.random())
        ob = kit.obj("cl_surf_%d" % seg, fb, [foam_m], col="DRESSING", smooth=True)
        ob.location = (x0, 0.0, 0.0)
        ob["bob"] = 1.6
    # ---------------------------------------------------------------------------------------- the lighthouse
    lighthouse(kit, K, B, -27.0, 6.4, TOP)
    # ---------------------------------------------------------------------------------------- the cottage
    with KB.Offset(kit, K, (0.0, 0.0, TOP)) as B2:
        cottage(kit, K, B2, -17.5, 16.0)
    # ---------------------------------------------------------------------------------------- paths (WALK)
    path_m = kit.wet(KB.mat(kit, "flags", "#77716a", 0.75, kind="stone", tile=0.7, bump=0.5, rand_tint=0.4,
                            macro=0.6, grime=0.5, moss=0.6, moss_top=0.5, moss_z=-5, moss_band=0.1), 0.5, 0.4, 0.4)
    pb = K.new_bm()
    for (x0, x1, y0, y1) in ((-15.5, -6.2, 12.3, 13.3), (-14.4, -13.0, 13.3, 15.6), (-26.0, -15.5, 12.0, 13.2),
                             (-8.5, -6.2, 11.0, 12.3)):
        x = x0
        while x < x1 - 0.05:
            w = min(x1 - x, rng.uniform(0.5, 0.9))
            y = y0
            while y < y1 - 0.05:
                d = min(y1 - y, rng.uniform(0.4, 0.8))
                K.bm_box(pb, (x + w / 2, y + d / 2, TOP + 0.035), (w - 0.04, d - 0.04, 0.09), rand=rng.random())
                y += d
            x += w
    kit.obj("cl_path", pb, [path_m], col="WALK", bevel=0.01)
    # ---------------------------------------------------------------------------------------- the stair
    tread = KB.mat(kit, "tread", "#7d6a55", 0.8, kind="wood", tile=0.6, bump=0.45, rand_tint=0.5, grime=0.55)
    kit.wet(tread, 0.5, 0.3, 0.4)
    KB.deck(kit, K, "cl_landing_top", -8.6, -6.4, 9.5, 11.0, TOP + 0.08)
    KB.stair_flight(kit, K, "cl_flight_a", (-6.4, 10.2, TOP + 0.08), (5.6, 10.2, 7.9), width=1.2, tread_mat=tread)
    KB.deck(kit, K, "cl_landing_mid", 5.6, 7.6, 8.45, 10.85, 7.9)
    KB.stair_flight(kit, K, "cl_flight_b", (5.6, 9.05, 7.9), (-6.4, 9.05, 1.65), width=1.15, tread_mat=tread,
                    supports_to=-0.5)
    KB.deck(kit, K, "cl_landing_low", -8.4, -6.4, 7.6, 9.7, 1.65)
    fr = K.new_bm()                                                       # brackets into the rock under flight A
    for k in range(6):
        x = -5.0 + k * 2.0
        z = TOP + 0.08 + (7.9 - TOP - 0.08) * (x + 6.4) / 12.0
        K.bm_beam(fr, (x, 10.84, z - 0.2), (x, 12.6, z - 1.6), 0.1, 0.1, rand=rng.random())
        K.bm_beam(fr, (x, 9.56, z - 0.2), (x, 12.6, z - 1.9), 0.08, 0.08, rand=rng.random())
    for (x, y) in ((5.75, 8.55), (7.5, 8.55), (7.5, 10.75)):
        K.bm_beam(fr, (x, y, 7.8), (x, y, -0.4), 0.14, 0.14, rand=rng.random())
    for (x, y) in ((-8.3, 7.7), (-6.5, 7.7), (-8.3, 9.6)):
        K.bm_beam(fr, (x, y, 1.55), (x, y, -0.8), 0.14, 0.14, rand=rng.random())
    kit.obj("cl_stair_brackets", fr, [KB.mat(kit, "stair_frame", "#4f4236", 0.85, kind="wood", tile=0.7, bump=0.5,
                                             rand_tint=0.35, grime=0.7)], col="DRESSING", bevel=0.01)
    za = lambda x: TOP + 0.08 + (7.9 - TOP - 0.08) * (x + 6.4) / 12.0           # noqa: E731
    zb = lambda x: 7.9 + (1.65 - 7.9) * (5.6 - x) / 12.0                      # noqa: E731
    KB.rope_rail(kit, K, "cl_rail_a", [(x, 9.58, za(x)) for x in (-6.4, -2.4, 1.6, 5.6)], post_every=2.0)
    KB.rope_rail(kit, K, "cl_rail_b", [(x, 8.45, zb(x)) for x in (5.6, 1.6, -2.4, -6.4)], post_every=2.0)
    KB.rope_rail(kit, K, "cl_rail_mid", [(5.6, 8.45, 7.9), (7.6, 8.45, 7.9), (7.6, 10.85, 7.9)], post_every=1.2)
    KB.rope_rail(kit, K, "cl_rail_top", [(-6.4, 9.5, TOP + 0.08), (-8.6, 9.5, TOP + 0.08)], post_every=1.1)
    # ---------------------------------------------------------------------------------------- boardwalk + jetty
    jz = 1.65
    KB.deck(kit, K, "cl_boardwalk", -8.4, 4.0, 6.0, 7.6, jz)
    KB.deck(kit, K, "cl_jetty_head", 4.0, 12.0, 2.0, 7.6, jz, along="y")
    KB.deck(kit, K, "cl_jetty", 6.2, 9.8, -13.0, 2.0, jz)
    pp = []
    for x in (-7.6, -4.0, -0.4, 3.2):
        pp += [(x, 6.15), (x, 7.45)]
    for y in (2.2, 4.8, 7.4):
        pp += [(4.2, y), (8.0, y), (11.8, y)]
    y = 0.0
    while y > -13.5:
        pp += [(6.35, y), (9.65, y)]
        y -= 2.6
    KB.piles(kit, K, "cl_piles", pp, jz - 0.12, -3.0)
    cb = K.new_bm()                                                        # cap beams + bracing under the jetty
    y = 0.0
    while y > -13.5:
        K.bm_box(cb, (8.0, y, jz - 0.28), (3.7, 0.24, 0.24), rand=rng.random())
        K.bm_beam(cb, (6.35, y + 0.15, jz - 0.4), (9.65, y + 0.15, -0.6), 0.07, 0.16, rand=rng.random())
        K.bm_beam(cb, (9.65, y - 0.15, jz - 0.4), (6.35, y - 0.15, -0.6), 0.07, 0.16, rand=rng.random())
        y -= 2.6
    for xx in (6.45, 9.55):
        K.bm_box(cb, (xx, -5.5, jz - 0.16), (0.12, 17.0, 0.22), rand=rng.random())
    kit.obj("cl_jetty_frame", cb, [KB.mat(kit, "pile_b", "#3e342a", 0.85)], col="DRESSING", bevel=0.01)
    KB.rope_rail(kit, K, "cl_rail_bw", [(-8.4, 6.05, jz), (4.0, 6.05, jz)], post_every=2.0)
    KB.rope_rail(kit, K, "cl_rail_jw", [(6.25, 1.9, jz), (6.25, -12.9, jz)], post_every=2.4, two=False)
    KB.rope_rail(kit, K, "cl_rail_je", [(9.75, 1.9, jz), (9.75, -10.0, jz)], post_every=2.4, two=False)
    # the lone mooring pile the creature grabs, bollards, cleats
    gp = K.new_bm()
    K.bm_cyl(gp, (8.0, -14.2, -3.0), 0.24, 6.2, 14, rand=0.3)
    K.bm_cyl(gp, (8.0, -14.2, 3.2), 0.27, 0.08, 14, rand=0.3)
    kit.obj("cl_grab_pile", gp, [KB.mat(kit, "pile_tar", "#2b2622", 0.7, kind="wood", tile=0.5, bump=0.5,
                                       moss=1.0, moss_z=0.4, moss_band=0.8, moss_color="#2a3a1c")], bevel=0.01)
    kit.rope("cl_grab_rope", [(8.0, -14.0, 2.6), (8.0, -13.4, 2.0), (8.1, -12.8, jz + 0.25)], 0.03,
             KB.mat(kit, "hemp", "#9c8358", 0.85, kind="fabric", bump=0.6, rand_tint=0.3))
    for (x, y) in ((6.6, -12.6), (9.4, -12.6), (6.6, -4.0), (9.4, -6.5), (11.4, 2.4)):
        K.bollard(kit, "cl_bollard_%d_%d" % (int(x * 10), int(-y * 10)), x, y, z=jz)
    # props on the jetty: creels, rope coils, crates, nets, a life-ring board with a sign
    pm = [KB.mat(kit, "creel_frame", "#5b4a36", 0.8, kind="wood", tile=0.4, rand_tint=0.4),
          KB.mat(kit, "net", "#2e4a52", 0.9, kind="fabric", tile=0.2, rand_tint=0.4)]
    cb = K.new_bm()
    for k, (x, y, yaw) in enumerate(((9.1, -2.0, 10), (9.15, -2.85, -6), (9.12, -2.4, 4), (6.9, 3.4, 80),
                                     (10.6, 5.6, 30), (11.0, 4.9, -20))):
        f = K.LF((x, y, jz + (0.38 if k == 2 else 0.0)), yaw)
        KB.lobster_pot(cb, K, f, (0, 0, 0), rng)
    for (x, y) in ((7.0, -9.5), (10.9, 3.2)):
        KB.rope_coil(cb, K, (x, y, jz), 0.3, mi=1, rand=rng.random())
    kit.obj("cl_creels", cb, pm, col="DRESSING", bevel=0.003)
    for k, (x, y, s, yaw) in enumerate(((9.2, 0.9, 0.7, 12), (9.25, 0.15, 0.55, -8), (5.0, 6.8, 0.6, 30))):
        K.crate(kit, "cl_crate_%d" % k, x, y, z=jz, s=s, yaw=yaw)
    sb = K.new_bm()
    K.bm_box(sb, (4.1, 2.3, jz + 1.1), (0.08, 1.4, 0.55), rand=0.4)
    for zz in (0.0, 1.0):
        K.bm_beam(sb, (4.12, 1.7, jz), (4.12, 1.7, jz + 1.4), 0.08, 0.08, rand=0.2)
        K.bm_beam(sb, (4.12, 2.9, jz), (4.12, 2.9, jz + 1.4), 0.08, 0.08, rand=0.2)
    kit.obj("cl_signboard", sb, [KB.mat(kit, "sign_board", "#1f3a4a", 0.6, kind="painted_wood", wear=0.5)], col="DRESSING")
    K.sign_text(kit, "cl_sign_txt", "HARBOUR - NO MOORING", (4.04, 2.3, jz + 1.14), 90.0, 0.13,
                KB.mat(kit, "letters_cream", "#e8dfc4", 0.55), fit=1.3)
    K.sign_text(kit, "cl_sign_top", "TO LIGHTHOUSE ^", (-7.5, 11.05, TOP + 1.25), 0.0, 0.16,
                KB.mat(kit, "letters_cream", "#e8dfc4", 0.55), fit=1.6)
    sb = K.new_bm()
    K.bm_box(sb, (-7.5, 11.1, TOP + 1.25), (1.8, 0.06, 0.32), rand=0.6)
    K.bm_beam(sb, (-7.5, 11.15, TOP), (-7.5, 11.15, TOP + 1.1), 0.08, 0.08, rand=0.3)
    kit.obj("cl_signpost", sb, [KB.mat(kit, "sign_board", "#1f3a4a", 0.6, kind="painted_wood", wear=0.5)], col="DRESSING")
    # boats
    KB.fishing_boat(kit, K, "cl_fishing_boat", 3.6, -6.0, wz - 0.55, yaw=180.0, hull="#2b4a5c", length=6.4)
    K.boat(kit, "cl_rowboat_0", 11.3, -2.5, wz - 0.18, yaw=6, color="#8a3a2e", length=3.2)
    K.boat(kit, "cl_rowboat_1", 11.5, -7.5, wz - 0.18, yaw=-10, color="#3c5a50", length=3.0)
    kit.rope("cl_moor_0", [(10.2, -2.3, jz + 0.1), (10.6, -2.4, 0.6), (11.1, -2.5, 0.5)], 0.02,
             KB.mat(kit, "hemp", "#9c8358", 0.85))
    kit.rope("cl_moor_1", [(9.5, -4.0, jz + 0.1), (5.6, -4.2, 1.2), (4.8, -4.0, 1.0)], 0.02, KB.mat(kit, "hemp", "#9c8358", 0.85))
    K.buoy(kit, "cl_buoy_red", -12.0, -22.0, wz, "#b8322c", blink=3.0)
    K.buoy(kit, "cl_buoy_green", 21.0, -14.0, wz, "#2f6b45")
    # ---------------------------------------------------------------------------------------- practicals
    for k, (x, y, z, en) in enumerate(((-6.6, 9.6, TOP + 1.5, 16.0), (7.45, 8.55, 9.4, 18.0), (-6.6, 7.75, 3.2, 16.0))):
        pb = K.new_bm()                                                   # gallows posts for the storm lanterns
        K.bm_beam(pb, (x, y, z - 1.5), (x, y, z + 0.4), 0.1, 0.1, rand=0.3)
        K.bm_beam(pb, (x, y, z + 0.35), (x + 0.6, y, z + 0.35), 0.06, 0.08, rand=0.3)
        kit.obj("cl_gallows_%d" % k, pb, [KB.mat(kit, "post_wood", "#6a5844", 0.8)], col="DRESSING", bevel=0.01)
        KB.lantern_hang(kit, K, "cl_storm_lantern_%d" % k, (x + 0.55, y, z + 0.3), energy=en, sway=5.0)
    for k, (x, y) in enumerate(((9.55, -12.2), (6.45, -0.5), (6.45, -6.2), (-1.5, 7.45), (11.8, 7.4))):
        K.lantern_post(kit, "cl_jetty_lamp_%d" % k, x, y, z=jz, height=2.2, energy=45.0)
    fl = K.new_bm()                                                       # a floodlight on a pole at the jetty head
    K.bm_beam(fl, (4.3, 2.3, jz), (4.3, 2.3, jz + 5.2), 0.16, 0.16, rand=0.4)
    K.bm_beam(fl, (4.3, 2.3, jz + 5.0), (4.9, 2.3, jz + 5.0), 0.08, 0.08, rand=0.4)
    K.bm_box(fl, (5.0, 2.2, jz + 4.85), (0.45, 0.3, 0.3), rand=0.6)
    kit.obj("cl_flood_pole", fl, [KB.mat(kit, "lh_iron", "#1b2222", 0.45)], bevel=0.01)
    gl = K.new_bm()
    K.bm_box(gl, (5.0, 2.03, jz + 4.82), (0.36, 0.04, 0.22))
    K.glow_obj(kit, "cl_flood_lens", gl, kit.mat("kb_flood_lens", "#f4f8ff", 0.2, emit=14.0, emit_color="#e6eeff"))
    K.plight(kit, "cl_floodlight", "SPOT", (5.0, 1.95, jz + 4.8), "#dfe8ff", 1400.0, radius=0.15, volume=0.5, keep=True,
             rot=(58.0 * D2R, 0.0, 200.0 * D2R), spot=(70.0, 0.6))
    for k, (x, y, z) in enumerate(((-1.0, 10.9, 12.2), (1.5, 9.6, 6.6), (-3.0, 8.4, 4.4))):
        K.plight(kit, "cl_stair_fill_%d" % k, "POINT", (x, y, z), "#ffb060", 22.0, radius=0.1, volume=0.2, shadow=False)
    moon_fill = K.plight(kit, "cl_moon_bounce", "AREA", (-30.0, -70.0, 34.0), "#7f98d8", 60000.0, radius=1.0, volume=0.0,
                         keep=True, size=40.0)
    moon_fill.data.specular_factor = 0.0                                  # fill only: no 40 m panel in the water
    moon_fill.rotation_euler = (Vector((-2.0, 9.0, 7.0)) - Vector((-30.0, -70.0, 34.0))).to_track_quat("-Z", "Y").to_euler()
    for k, a in enumerate((-60.0, 60.0)):                                 # uplights washing the tower
        lx, ly = -27.0 + 3.1 * math.cos(math.radians(a - 90)), 6.4 + 3.1 * math.sin(math.radians(a - 90))
        up = K.plight(kit, "cl_lh_uplight_%d" % k, "SPOT", (lx, ly, TOP + 0.3), "#ffe8c8", 900.0, radius=0.1, volume=0.3,
                      keep=True, spot=(30.0, 0.5))
        up.rotation_euler = (Vector((-27.0, 6.4, TOP + 12.0)) - Vector((lx, ly, TOP + 0.3))).to_track_quat("-Z", "Y").to_euler()
        ub = K.new_bm()
        K.bm_box(ub, (lx, ly, TOP + 0.15), (0.35, 0.35, 0.3), rand=0.5)
        kit.obj("cl_uplight_box_%d" % k, ub, [KB.mat(kit, "lh_iron", "#1b2222", 0.45)], col="DRESSING")
    # ---------------------------------------------------------------------------------------- far layers
    far_m = KB.mat(kit, "far_head", "#151a20", 0.97, kind="stone", tile=8.0, bump=0.2, grime=0.0)

    def far(x0, x1, y0, y1, hmax, seed):
        nx, ny = 46, 22

        def fn(i, j):
            x = x0 + (x1 - x0) * i / (nx - 1)
            y = y0 + (y1 - y0) * j / (ny - 1)
            u = min(1.0, max(0.0, min(i, nx - 1 - i, j, ny - 1 - j) / 5.0))
            return (x, y, -4.0 + hmax * u ** 0.7 * (0.75 + 0.25 * KB.fbm(x * 0.5, y * 0.5, seed)))
        return fn
    KB.grid(kit, K, "cl_far_left", 46, 22, far(-260, -70, -210, -90, 34.0, 2.0), [far_m])
    KB.grid(kit, K, "cl_far_right", 46, 22, far(70, 300, -260, -120, 42.0, 5.0), [far_m])
    KB.grid(kit, K, "cl_far_back", 46, 22, far(-300, 300, 60, 200, 60.0, 9.0), [far_m])
    lb = K.new_bm()
    K.bm_cyl(lb, (150.0, -150.0, 26.0), 1.2, 9.0, 12, r2=0.8)
    kit.obj("cl_far_light_tower", lb, [far_m], col="DRESSING")
    gb = K.new_bm()
    K.bm_ball(gb, (150.0, -150.0, 35.4), 0.9, 10, 6)
    fo = K.glow_obj(kit, "cl_far_light", gb, kit.mat("kb_far_beacon", "#fff4d8", 0.3, emit=40.0, emit_color="#ffe0a0"))
    fo["blink"], fo["phase"] = 5.0, 1.3
    KB.far_lights(kit, K, B, [(-150 + rng.uniform(-30, 30), -100 - rng.uniform(0, 30), 14 + rng.uniform(0, 10)) for _ in range(9)]
                  + [(120 + rng.uniform(-30, 40), -135 - rng.uniform(0, 30), 18 + rng.uniform(0, 12)) for _ in range(7)],
                  kit.mat("kb_far_window", "#ffcf8a", 0.4, emit=6.0, emit_color="#ffb060"), r=0.45)
    for k, (c, s, dens) in enumerate((((-30.0, -30.0, 1.2), (40.0, 18.0, 3.0), 0.06),
                                      ((30.0, -36.0, 1.0), (34.0, 18.0, 2.6), 0.05),
                                      ((0.0, -70.0, 1.6), (80.0, 30.0, 4.0), 0.05),
                                      ((-50.0, 0.0, 0.8), (40.0, 14.0, 2.0), 0.06),
                                      ((-20.0, 30.0, 16.0), (40.0, 30.0, 4.0), 0.03))):
        K.fog_bank(kit, "cl_mist_%d" % k, c, s, density=dens, drift=2.5 + k * 0.5)
    K.moon_and_clouds(kit, E=(7.0, -4.0, 3.0), az=-24.0, el=17.0, dist=70.0)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("jetty_end", (8.0, -7.0, jz), 180.0)
    kit.spawn("jetty_head", (7.0, 4.6, jz), 180.0)
    kit.spawn("boardwalk", (-3.0, 6.8, jz), 180.0)
    kit.spawn("mid_landing", (6.6, 9.7, 7.9), 180.0)
    kit.spawn("cliff_top", (-10.5, 12.8, TOP + 0.08), 180.0)
    kit.spawn("cottage_door", (-13.7, 13.9, TOP + 0.08), 180.0)
    kit.waypoint("crane_cove", (26.0, -34.0, 24.0), (-8.0, 8.0, 12.0), 24)
    kit.waypoint("jetty_low", (8.9, -2.6, jz + 0.35), (5.0, -18.5, 6.0), 20)
    kit.waypoint("ots_jetty", (9.6, -4.2, jz + 2.0), (4.6, -18.0, 4.6), 30)
    kit.waypoint("reveal_stair", (6.9, 9.3, 9.5), (5.0, -18.5, 5.0), 30)
    kit.waypoint("cliff_top_view", (-12.0, 12.6, TOP + 1.8), (4.0, -17.0, 4.0), 22)
    kit.waypoint("boardwalk_glide", (-6.0, 6.8, jz + 1.7), (8.0, -10.0, 3.2), 24)
    kit.waypoint("sea_low", (-14.0, -26.0, 1.2), (-14.0, 6.0, 12.0), 22)
    K.audit(kit, [("kraken zone", (-2.0, -26.0, wz + 0.05), (12.5, -14.6, 25.0), "SOLID"),
                  ("jetty walk clear", (7.3, -12.8, jz + 0.05), (8.7, 1.5, jz + 2.0), "SOLID")],
            sights=[("ots_jetty -> kraken", kit.waypoints["ots_jetty"]["pos"], (5.0, -18.5, 5.0)),
                    ("reveal_stair -> kraken", kit.waypoints["reveal_stair"]["pos"], (5.0, -18.5, 5.0))])
    return {"name": "Lighthouse on the cliffs at night", "recommended_lighting": "moonlit_night"}


# ------------------------------------------------------------------------------------------------ lighthouse
def lighthouse(kit, K, B, x, y, z0):
    rng = kit.rng
    white = kit.wet(KB.mat(kit, "lh_white", "#e4e0d6", 0.7, kind="stucco", tile=1.0, bump=0.3, streaks=0.8,
                           streak_period=3.5, streak_color="#5a4e42", macro=0.5), 0.3, 0.1)
    red = KB.mat(kit, "lh_red", "#a8261e", 0.65, kind="stucco", tile=1.0, bump=0.3, streaks=0.7, streak_period=3.5,
                 streak_color="#3a1a14")
    stone = KB.mat(kit, "lh_stone", "#6e6a62", 0.85, kind="stone", tile=0.8, bump=0.5, moss=0.8, moss_top=0.5,
                   moss_z=z0 - 1.0, moss_band=1.2)
    iron = KB.mat(kit, "lh_iron", "#1b2222", 0.45, kind="rust", tile=0.5, metallic=0.5, wear=0.4, rand_tint=0.3)
    copper = KB.mat(kit, "lh_copper", "#4c7d6c", 0.5, kind="rust", tile=0.5, metallic=0.3, wear=0.3)
    trim = KB.mat(kit, "lh_trim", "#e9e4d6", 0.5, kind="painted_wood", tile=0.6, wear=0.4)
    glass = kit.mat("kb_lh_glass", "#ffe9c0", 0.1, emit=2.2, emit_color="#ffcf80")
    win = kit.mat("kb_lh_win", "#ffcf8a", 0.3, emit=5.0, emit_color="#ffa851", emit_rand=0.4)
    bm = K.new_bm()
    H = 14.5
    K.bm_cyl(bm, (x, y, z0 - 0.6), 2.9, 1.3, 8, mi=2, rand=0.3)                      # plinth
    K.bm_cyl(bm, (x, y, z0 + 0.7), 2.55, 0.25, 8, mi=2, r2=2.35, rand=0.5)
    bands = 5
    for k in range(bands):
        za, zb = z0 + 0.9 + k * H / bands, z0 + 0.9 + (k + 1) * H / bands
        ra = 2.15 - 0.62 * (za - z0 - 0.9) / H
        rb = 2.15 - 0.62 * (zb - z0 - 0.9) / H
        K.bm_cyl(bm, (x, y, za), ra, zb - za, 32, mi=0 if k % 2 == 0 else 1, r2=rb)
    zt = z0 + 0.9 + H
    for k in range(24):                                                           # corbels under the gallery
        a = 2 * math.pi * k / 24
        K.bm_beam(bm, (x + 1.45 * math.cos(a), y + 1.45 * math.sin(a), zt - 0.7),
                  (x + 2.05 * math.cos(a), y + 2.05 * math.sin(a), zt - 0.05), 0.14, 0.16, mi=0)
    K.bm_cyl(bm, (x, y, zt - 0.08), 2.25, 0.2, 32, mi=3)                          # gallery deck
    n = 56
    for k in range(n):                                                            # balusters
        a = 2 * math.pi * k / n
        K.bm_rod(bm, (x + 2.12 * math.cos(a), y + 2.12 * math.sin(a), zt + 0.1),
                 (x + 2.12 * math.cos(a), y + 2.12 * math.sin(a), zt + 1.0), 0.02, 5, mi=3, rand=rng.random())
    for zz in (zt + 0.12, zt + 1.02):
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            K.bm_rod(bm, (x + 2.12 * math.cos(a0), y + 2.12 * math.sin(a0), zz),
                     (x + 2.12 * math.cos(a1), y + 2.12 * math.sin(a1), zz), 0.035, 5, mi=3)
    K.bm_cyl(bm, (x, y, zt + 0.1), 1.35, 0.7, 24, mi=1)                           # lantern parapet
    for k in range(12):                                                           # astragals
        a = 2 * math.pi * k / 12
        K.bm_beam(bm, (x + 1.3 * math.cos(a), y + 1.3 * math.sin(a), zt + 0.8),
                  (x + 1.3 * math.cos(a), y + 1.3 * math.sin(a), zt + 2.7), 0.06, 0.06, mi=3)
    for zz in (zt + 0.8, zt + 1.75, zt + 2.7):
        K.bm_cyl(bm, (x, y, zz - 0.04), 1.34, 0.08, 24, mi=3)
    K.bm_cyl(bm, (x, y, zt + 2.74), 1.5, 1.2, 24, mi=4, r2=0.22)                  # dome
    K.bm_ball(bm, (x, y, zt + 4.05), 0.26, 12, 8, mi=4)
    K.bm_rod(bm, (x, y, zt + 4.2), (x, y, zt + 5.4), 0.025, 6, mi=3, r2=0.004)
    for k in range(4):                                                            # tower windows, spiralling
        a = math.radians(-90 + 70 * k - 40)
        zz = z0 + 3.2 + k * 3.0
        rr = 2.15 - 0.62 * (zz - z0 - 0.9) / H + 0.02
        c = (x + rr * math.cos(a), y + rr * math.sin(a), zz)
        yaw = a + math.pi / 2
        K.bm_box(bm, (c[0], c[1], c[2] - 0.52), (0.75, 0.25, 0.08), rot_z=yaw, mi=3)          # sill
        K.bm_box(bm, (c[0], c[1], c[2] + 0.5), (0.7, 0.18, 0.12), rot_z=yaw, mi=3)             # head
        for s in (-1, 1):
            K.bm_box(bm, (c[0] + s * 0.32 * math.cos(yaw), c[1] + s * 0.32 * math.sin(yaw), c[2]), (0.07, 0.16, 0.95),
                     rot_z=yaw, mi=3)
        wb = B.bm("kb_lh_windows", [win], col="PRACTICAL", shadow=False) if k % 2 == 0 else bm
        K.bm_box(wb, (c[0], c[1], c[2]), (0.58, 0.1, 0.9), rot_z=yaw, mi=0 if k % 2 == 0 else 5, rand=rng.random())
    a = 0.0                                                                       # the door (faces +x, the cottage)
    dx, dy = x + 2.12, y
    K.bm_box(bm, (dx, dy, z0 + 2.0), (0.2, 1.2, 2.2), mi=6)
    K.bm_box(bm, (dx + 0.08, dy, z0 + 3.2), (0.3, 1.5, 0.12), mi=3)
    K.bm_poly_slab(bm, [(dx + 0.15, dy - 0.85, z0 + 3.3), (dx + 0.15, dy + 0.85, z0 + 3.3), (dx + 0.15, dy, z0 + 3.9)], 0.3, mi=1)
    K.bm_box(bm, (dx + 0.45, dy, z0 + 0.85), (0.9, 1.6, 0.3), mi=2)
    kit.obj("cl_lighthouse", bm, [white, red, stone, iron, copper, KB.mat(kit, "lh_glass_dark", "#121822", 0.08),
                                  trim], col="SOLID", bevel=0.01)
    gb = K.new_bm()                                                               # lantern glazing + lens
    K.bm_cyl(gb, (x, y, zt + 0.8), 1.28, 1.9, 24)
    go = K.glow_obj(kit, "cl_lh_glazing", gb, glass)
    lb = K.new_bm()
    K.bm_cyl(lb, (x, y, zt + 0.95), 0.5, 1.4, 16, r2=0.42)
    for k in range(6):
        K.bm_cyl(lb, (x, y, zt + 1.0 + k * 0.22), 0.55, 0.05, 16)
    K.glow_obj(kit, "cl_lh_lens", lb, kit.mat("kb_lh_lens", "#fffbe8", 0.2, emit=30.0, emit_color="#ffe8b0"))
    K.plight(kit, "cl_lh_lamp", "POINT", (x, y, zt + 1.7), "#ffe2a8", 260.0, radius=0.4, volume=0.6, keep=True)
    for k, yaw in enumerate((20.0, 200.0)):
        bl = K.plight(kit, "cl_lh_beam_%d" % k, "SPOT", (x, y, zt + 1.7), "#fff0c8", 9000.0, radius=0.35, volume=1.0,
                      keep=True, rot=(88.0 * D2R, 0.0, yaw * D2R), spot=(7.0, 0.35))
        bl["spin"] = 0.07
        KB.light_beam(kit, K, "cl_lh_shaft_%d" % k, (x, y, zt + 1.7), yaw, length=70.0, r0=0.45, r1=5.0,
                      strength=0.9, spin=0.07)
    lp = K.plight(kit, "cl_lh_door_light", "POINT", (dx + 0.5, dy - 0.95, z0 + 2.7), "#ffb060", 18.0, radius=0.05)
    db = K.new_bm()
    K.bm_box(db, (dx + 0.45, dy - 0.95, z0 + 2.7), (0.18, 0.18, 0.28))
    K.glow_obj(kit, "cl_lh_door_lamp", db, kit.mat("kb_lantern_box", "#ffe2b0", 0.3, emit=9.0, emit_color="#ffae55"))
    return lp


# ------------------------------------------------------------------------------------------------ cottage
def cottage(kit, K, B, x0, yf, w=7.2, d=5.2, h=3.3):
    """The keeper's cottage, built at ground z = 0 (Offset lifts it): whitewashed rubble walls, slate roof
    with real thickness, two gable chimneys with pots, a porch, sash windows (one flickering, one with
    shutters), gutters + downpipes, a water butt, a lean-to shed, a picket garden and a washing line."""
    rng = kit.rng
    wall = kit.wet(KB.mat(kit, "whitewash", "#d8d3c6", 0.85, kind="stone", tile=0.6, bump=0.45, streaks=0.9,
                          streak_period=3.0, streak_color="#6a5e50", macro=0.5, moss=0.7, moss_z=-1, moss_band=1.3,
                          moss_color="#4a5530"), 0.3, 0.1)
    trim = KB.mat(kit, "cot_trim", "#2d4a3c", 0.55, kind="painted_wood", tile=0.6, wear=0.55, rand_tint=0.3)
    slate = KB.mat(kit, "cot_slate", "#2c3138", 0.6, kind="stone", tile=0.35, bump=0.6, rand_tint=0.3, moss=0.8,
                   moss_top=0.4, moss_z=-5, moss_band=0.1, moss_color="#5a6a3a")
    glass = KB.mat(kit, "cot_glass", "#121a24", 0.06, metallic=0.1)
    door = KB.mat(kit, "cot_door", "#2f5a46", 0.5, kind="painted_wood", tile=0.5, wear=0.6)
    brick = KB.mat(kit, "cot_chimney", "#8a7e70", 0.85, kind="stone", tile=0.5, bump=0.5, streaks=0.8)
    lead = KB.mat(kit, "cot_lead", "#3a3f42", 0.5, kind="rust", tile=0.5, metallic=0.4, wear=0.4)
    pot = KB.mat(kit, "cot_pot", "#8a4a32", 0.7)
    mats = [wall, trim, slate, glass, door, brick, lead, pot]
    bm = K.new_bm()
    x1, yb = x0 + w, yf + d
    K.bm_box(bm, (x0 + w / 2, yf + d / 2, h / 2), (w, d, h))
    K.bm_box(bm, (x0 + w / 2, yf + d / 2, 0.15), (w + 0.2, d + 0.2, 0.3), mi=5)              # plinth
    ov, ym, rz = 0.3, yf + d / 2, h + 2.3
    K.bm_slab(bm, ((x0 - ov, yf - ov, h - 0.1), (x1 + ov, yf - ov, h - 0.1), (x1 + ov, ym, rz), (x0 - ov, ym, rz)), 0.16, 2)
    K.bm_slab(bm, ((x1 + ov, yb + ov, h - 0.1), (x0 - ov, yb + ov, h - 0.1), (x0 - ov, ym, rz), (x1 + ov, ym, rz)), 0.16, 2)
    for xx in (x0, x1):
        pts = [(xx, yf, h), (xx, yb, h), (xx, ym, rz - 0.05)]
        K.bm_prism(bm, pts if xx == x1 else list(reversed(pts)), 0)
        K.bm_box(bm, (xx, ym, rz + 0.4), (0.7, 1.0, 1.6), mi=5)                                # chimney stack
        K.bm_box(bm, (xx, ym, rz + 1.22), (0.82, 1.12, 0.1), mi=5)
        for k in (-1, 1):
            K.bm_cyl(bm, (xx, ym + k * 0.24, rz + 1.27), 0.1, 0.4, 10, mi=7, r2=0.08, rand=rng.random())
    K.bm_rod(bm, (x0 - ov, ym, rz + 0.06), (x1 + ov, ym, rz + 0.06), 0.09, 8, mi=6)         # ridge roll
    K.gutter(bm, x0 - ov, x1 + ov, yf - ov - 0.05, h - 0.06, 6)
    K.downpipe(bm, x0 + 0.35, yf - ov - 0.05, yf, h - 0.06, 6)
    K.downpipe(bm, x1 - 0.35, yf - ov - 0.05, yf, h - 0.06, 6)
    K.window(kit, B, bm, x0 + 1.6, yf, 1.75, w=0.9, h=1.2, style="warm", shutters="open", mi_trim=1, mi_glass=3)
    K.window(kit, B, bm, x1 - 1.6, yf, 1.75, w=0.9, h=1.2, style="flicker", shutters=None, mi_trim=1, mi_glass=3,
             tag="cottage")
    dx = x0 + w / 2
    K.bm_box(bm, (dx, yf - 0.03, 1.05), (0.95, 0.06, 2.1), mi=4)
    for s in (-1, 1):
        K.bm_box(bm, (dx + s * 0.55, yf - 0.06, 1.1), (0.12, 0.1, 2.3), mi=1)
    K.bm_box(bm, (dx, yf - 0.06, 2.28), (1.25, 0.12, 0.14), mi=1)
    K.bm_poly_slab(bm, [(dx - 1.0, yf - 1.2, 2.55), (dx + 1.0, yf - 1.2, 2.55), (dx + 1.0, yf, 3.0), (dx - 1.0, yf, 3.0)],
                   0.08, mi=2)                                                                  # porch roof
    for s in (-1, 1):
        K.bm_beam(bm, (dx + s * 0.9, yf - 1.1, 0.0), (dx + s * 0.9, yf - 1.1, 2.55), 0.1, 0.1, mi=1)
    K.bm_box(bm, (dx, yf - 0.6, 0.1), (1.6, 1.3, 0.2), mi=5)                                  # step
    for xx in (x0, x1):                                                                       # gable windows
        K.bm_box(bm, (xx + (-0.03 if xx == x0 else 0.03), ym, 1.75), (0.06, 0.8, 1.0), mi=3)
        K.bm_box(bm, (xx + (-0.07 if xx == x0 else 0.07), ym, 1.2), (0.12, 1.0, 0.07), mi=1)
    kit.obj("cl_cottage", bm, mats, col="SOLID", bevel=0.012)
    for k, xx in enumerate((x0 + 1.6, x1 - 1.6)):                                             # room light spill
        K.plight(kit, "cl_cottage_room_%d" % k, "POINT", (xx, yf + 0.5, 1.9), "#ffa850", 30.0, radius=0.3, volume=0.0,
                 shadow=False)
    gb = K.new_bm()                                                                            # gable glow (warm)
    K.bm_box(gb, (x1 + 0.04, ym, 1.75), (0.03, 0.7, 0.9))
    K.glow_obj(kit, "cl_cottage_gable_glow", gb, kit.mat("kb_win_warm2", "#ffcf8a", 0.3, emit=5.0, emit_color="#ff9a40"))
    K.wall_lantern(kit, "cl_cottage_lantern", dx + 0.85, yf, 2.0, energy=16.0)
    K.sign_text(kit, "cl_cottage_name", "KEEPER'S COTTAGE", (dx, yf - 1.24, 2.72), 0.0, 0.13,
                KB.mat(kit, "letters_cream", "#e8dfc4", 0.55), fit=1.7)
    # shed with corrugated roof, a water butt
    sb = K.new_bm()
    K.bm_box(sb, (x0 - 1.1, yf + 1.6, 1.0), (2.0, 2.6, 2.0))
    K.bm_slab(sb, ((x0 - 2.3, yf + 0.1, 2.0), (x0, yf + 0.1, 2.5), (x0, yf + 3.1, 2.5), (x0 - 2.3, yf + 3.1, 2.0)), 0.05, 1)
    K.bm_box(sb, (x0 - 1.1, yf + 0.29, 0.95), (0.8, 0.05, 1.8), mi=2)
    kit.obj("cl_shed", sb, [KB.mat(kit, "shed_boards", "#5d5a52", 0.8, kind="wood", tile=0.5, bump=0.5, rand_tint=0.3),
                            KB.mat(kit, "shed_roof", "#6f7476", 0.55, kind="corrugated", metallic=0.4, wear=0.7),
                            door], bevel=0.008)
    wb = K.new_bm()
    K.bm_cyl(wb, (x1 - 0.35, yf - 0.55, 0.0), 0.36, 0.95, 14, rand=0.4)
    for zz in (0.15, 0.8):
        K.bm_cyl(wb, (x1 - 0.35, yf - 0.55, zz), 0.375, 0.05, 14, mi=1)
    kit.obj("cl_water_butt", wb, [KB.mat(kit, "barrel", "#5a4430", 0.7, kind="wood", tile=0.4, rand_tint=0.3), lead],
            col="DRESSING", bevel=0.005)
    K.picket_fence(kit, "cl_fence_l", (x0 - 0.4, yf - 2.4), (dx - 0.9, yf - 2.4))
    K.picket_fence(kit, "cl_fence_r", (dx + 0.9, yf - 2.4), (x1 + 0.4, yf - 2.4))
    K.bench(kit, "cl_cottage_bench", x0 + 1.6, yf - 0.7, 0.0, L=1.5)
    # washing line between two poles with laundry that flaps
    pa, pb_ = (x1 + 1.2, yf + 0.2), (x1 + 1.2, yf + 5.0)
    lb = K.new_bm()
    for (px, py) in (pa, pb_):
        K.bm_beam(lb, (px, py, 0.0), (px, py, 2.2), 0.08, 0.08, rand=rng.random())
        K.bm_beam(lb, (px, py - 0.4, 2.15), (px, py + 0.4, 2.15), 0.06, 0.06, rand=rng.random())
    kit.obj("cl_line_poles", lb, [KB.mat(kit, "post_wood", "#6a5844", 0.8)], col="DRESSING")
    kit.rope("cl_line", [(pa[0], pa[1], 2.1), (pa[0], (pa[1] + pb_[1]) / 2, 1.85), (pb_[0], pb_[1], 2.1)], 0.008,
             KB.mat(kit, "hemp", "#9c8358", 0.85))
    cloth = KB.mat(kit, "laundry", "#d8d2c4", 0.9, kind="fabric", tile=0.3, rand_tint=0.4,
                   palette=["#d8d2c4", "#8a9aa8", "#b85a48", "#e6e0d0"])
    for k in range(4):
        yy = pa[1] + 0.7 + k * 1.05
        zz = 2.1 - 0.25 * math.sin(math.pi * (yy - pa[1]) / (pb_[1] - pa[1]))
        cb = K.new_bm()
        ww, hh = rng.uniform(0.5, 0.8), rng.uniform(0.5, 0.9)
        K.bm_box(cb, (0, 0, -hh / 2), (ww, 0.02, hh), rand=K.slot(k % 4, 4, rng))
        ob = kit.obj("cl_laundry_%d" % k, cb, [cloth], col="DRESSING")
        ob.location = (pa[0], yy, zz)
        ob.rotation_euler = (0.0, 0.0, math.pi / 2)            # local x along the line: "flap" swings about it
        ob["flap"] = 14.0
