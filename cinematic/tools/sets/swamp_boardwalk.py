"""swamp_boardwalk: a raised plank boardwalk winding through a bald-cypress swamp at dusk. Knees and buttressed
trunks stand in black-green water under lily pads and duckweed; Spanish moss hangs from every branch; a tin-
roofed stilt shack (BAIT & TACKLE) glows at the end of a side walk with a lantern porch, festoon bulbs to a
tree, a buzzing mercury yard light and a rain barrel; fireflies drift and blink over the water; a half-sunk
jon boat rots by the walk; fog lies in layers; a tree-line silhouette rings the horizon. The boardwalk ends in
a viewing platform over open water where the kraken surfaces. Water z = 0, deck top z = 1.0, entry +y.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
DZ = 1.0
KRAKEN = (1.5, -13.0)
POST = (5.0, -9.5)


def build(kit, K):
    rng = kit.rng
    wz = kit.water_z = 0.0
    B = K.Batch(kit)
    # ---------------------------------------------------------------------------------------- water + floor
    bm = K.new_bm()
    vs = [bm.verts.new(p) for p in ((-260, -260, wz), (260, -260, wz), (260, 260, wz), (-260, 260, wz))]
    bm.faces.new(vs)
    kit.obj("sw_water", bm, [K.lighting.water_material("sw_water")], col="WATER")
    kit.water.append("sw_water")
    mud = KB.mat(kit, "swamp_mud", "#1e1a12", 0.95, kind="stone", tile=3.0, bump=0.3, grime=0.0)
    KB.grid(kit, K, "sw_bottom", 41, 41, lambda i, j: (-200 + 10 * i, -200 + 10 * j, -1.4 + 0.5 * KB.fbm(i * 3.0, j * 3.0, 2.0)),
            [mud])
    weed = KB.mat(kit, "duckweed", "#4a6a24", 0.6, kind="fabric", tile=0.05, bump=0.2, rand_tint=0.6,
                  palette=["#4a6a24", "#5f7a2a", "#3a5520", "#6a7a30"])
    dw = B.bm("sw_duckweed", [weed], shadow=False)
    for k in range(70):
        cx, cy = rng.uniform(-40, 40), rng.uniform(-45, 30)
        if abs(cx - KRAKEN[0]) < 5.5 and abs(cy - KRAKEN[1]) < 5.5:
            continue
        r = rng.uniform(0.8, 3.2)
        pts = [(cx + r * (0.7 + 0.3 * math.sin(3 * a + k)) * math.cos(a), cy + r * (0.7 + 0.3 * math.cos(2 * a + k)) * math.sin(a), wz + 0.008)
               for a in [2 * math.pi * i / 14 for i in range(14)]]
        K.bm_poly_slab(dw, pts, 0.004, rand=rng.random())
    for (c, r, n) in (((-3.5, -7.5), 2.6, 55), ((7.0, -1.5), 2.2, 40), ((-6.0, 10.5), 3.0, 60), ((8.5, 5.0), 2.0, 35),
                      ((-14.0, -6.0), 3.0, 50), ((10.0, -16.0), 2.4, 40), ((-8.0, -18.0), 2.6, 45), ((4.0, 10.0), 1.6, 25)):
        KB.lily_pads(kit, K, B, c, r, n, rng, wz)
    # ---------------------------------------------------------------------------------------- boardwalk
    plank = kit.wet(KB.mat(kit, "sw_plank", "#6f5d48", 0.8, kind="wood", tile=0.6, bump=0.5, rand_tint=0.6, macro=0.6,
                           grime=0.7, moss=0.8, moss_top=0.35, moss_z=-9, moss_band=0.1, moss_color="#4f5f2a"), 0.6, 0.35, 0.4)
    path = [(1.0, 18.0), (0.0, 9.5), (3.0, 3.5), (2.7, -1.0)]
    branch = [(0.4, 7.4), (-5.5, 4.6), (-9.7, 3.0)]
    for k, (a, b) in enumerate(zip(path[:-1], path[1:])):
        KB.deck_seg(kit, K, "sw_walk_%d" % k, a, b, 1.7, DZ, matl=plank, gaps=0.03)
    for k, (a, b) in enumerate(zip(branch[:-1], branch[1:])):
        KB.deck_seg(kit, K, "sw_branch_%d" % k, a, b, 1.4, DZ, matl=plank, gaps=0.06)
    KB.deck(kit, K, "sw_platform", 0.2, 5.4, -3.4, -0.6, DZ, matl=plank)
    pp = []
    for (a, b, w) in [(path[i], path[i + 1], 1.7) for i in range(3)] + [(branch[i], branch[i + 1], 1.4) for i in range(2)]:
        A, Bv = Vector(a), Vector(b)
        d = Bv - A
        u = d.normalized()
        side = Vector((-u.y, u.x))
        s = 0.3
        while s < d.length:
            c = A + u * s
            for sd in (-1, 1):
                q = c + side * (w / 2 - 0.12) * sd
                pp.append((q.x, q.y))
            s += 2.2
    for x in (0.4, 2.8, 5.2):
        for y in (-3.2, -0.8):
            pp.append((x, y))
    KB.piles(kit, K, "sw_piles", pp, DZ - 0.15, -2.2, r=0.12)
    KB.stick_rail(kit, K, "sw_rail_l", [(p[0] - 0.85, p[1]) for p in path[:3]], DZ, col="DRESSING")
    KB.stick_rail(kit, K, "sw_rail_plat", [(0.2, -0.75), (0.2, -3.35), (5.35, -3.35), (5.35, -0.6), (3.7, -0.6)], DZ)
    KB.stick_rail(kit, K, "sw_rail_br", [(-1.0, 5.7), (-5.5, 3.95), (-8.6, 2.75)], DZ, post=2.0, col="DRESSING")
    # the mooring pile out in the water (the kraken coils it) with a frayed rope to the platform
    gp = K.new_bm()
    K.bm_cyl(gp, (POST[0], POST[1], -2.0), 0.2, 4.2, 12, rand=0.3)
    K.bm_cyl(gp, (POST[0], POST[1], 2.2), 0.22, 0.07, 12, rand=0.3)
    pile_m = KB.mat(kit, "pile_tar", "#2b2622", 0.7, kind="wood", tile=0.5, bump=0.5, moss=1.0, moss_z=0.3,
                    moss_band=0.8, moss_color="#2a3a1c")
    kit.obj("sw_grab_pile", gp, [pile_m], bevel=0.01)
    hemp = KB.mat(kit, "hemp", "#9c8358", 0.85, kind="fabric", bump=0.6, rand_tint=0.3)
    kit.rope("sw_pile_rope", [(POST[0], POST[1] + 0.1, 1.9), (4.9, -6.5, 0.4), (4.9, -3.4, DZ - 0.05)], 0.025, hemp)
    # ---------------------------------------------------------------------------------------- trees
    trees = [(-4.0, 13.0, 13), (5.5, 14.0, 11), (-7.0, 8.0, 14), (7.0, 8.0, 12), (-2.8, 1.0, 10), (8.0, 0.5, 15),
             (-6.5, -5.5, 12), (12.0, -3.0, 13), (-11.0, -8.0, 14), (14.0, -12.0, 16), (-11.5, -15.0, 15),
             (12.5, -22.0, 14), (-9.0, -24.5, 12), (3.0, -27.5, 17), (-3.0, -31.0, 13), (17.0, -4.0, 11),
             (-17.0, -2.0, 13), (-16.0, 10.0, 15), (15.0, 9.0, 12), (9.0, 17.0, 14), (-12.0, 17.0, 12),
             (21.0, -17.0, 15), (-19.0, -13.0, 14), (0.0, -37.0, 16), (-14.0, -33.0, 15), (14.0, -34.0, 14),
             (-24.0, 4.0, 15), (24.0, 2.0, 14), (-6.0, 22.0, 13), (7.0, 24.0, 15)]
    for k, (x, y, h) in enumerate(trees):
        KB.cypress(kit, K, B, "sw_cypress_%d" % k, x, y, h * rng.uniform(0.9, 1.1), rng, wz)
    far_m = KB.mat(kit, "sw_far_trees", "#10140f", 0.97)
    fb = K.new_bm()
    for k in range(240):                                                   # the tree-line silhouette
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(55, 110)
        x, y = d * math.cos(a), d * math.sin(a) - 8
        h = rng.uniform(9, 22)
        K.bm_cyl(fb, (x, y, -0.5), rng.uniform(0.3, 0.6), h, 6, r2=0.15)
        for j in range(3):
            K.bm_ball(fb, (x + rng.uniform(-1.5, 1.5), y + rng.uniform(-1.5, 1.5), h * rng.uniform(0.7, 1.0)),
                      rng.uniform(1.8, 3.6), 7, 5, scale=(1.3, 1.3, 0.55))
    kit.obj("sw_treeline", fb, [far_m], col="DRESSING", smooth=True)
    # ---------------------------------------------------------------------------------------- the shack
    with KB.Offset(kit, K, (-11.5, 3.0, DZ), yaw=90.0) as B2:
        shack(kit, K, B2)
    # ---------------------------------------------------------------------------------------- half-sunk boat
    jon_boat(kit, K, "sw_sunk_boat", -4.6, -7.4, wz - 0.35, yaw=35.0, roll=-14.0, pitch=9.0)
    # ---------------------------------------------------------------------------------------- practicals
    hook_m = KB.mat(kit, "hook_iron", "#1e1f1f", 0.5, kind="rust", tile=0.4, metallic=0.5, wear=0.6)
    for k, (x, y, en) in enumerate(((-0.85, 13.5, 16.0), (1.3, 6.0, 18.0), (2.0, 1.2, 16.0), (0.3, -3.3, 20.0),
                                    (-3.0, 5.85, 14.0))):
        hb = K.new_bm()                                                   # shepherd's hook posts
        K.bm_rod(hb, (x, y, DZ - 0.3), (x, y, DZ + 2.1), 0.03, 6)
        pts = [(x + 0.25 * math.sin(math.pi * i / 6) * 1.0, y, DZ + 2.1 + 0.25 * (1 - math.cos(math.pi * i / 6))) for i in range(7)]
        for a, b in zip(pts[:-1], pts[1:]):
            K.bm_rod(hb, a, b, 0.022, 5)
        kit.obj("sw_hook_%d" % k, hb, [hook_m], col="DRESSING")
        KB.lantern_hang(kit, K, "sw_lantern_%d" % k, (x + 0.5, y, DZ + 2.32), energy=en, sway=6.0, chain=0.12)
    # ---------------------------------------------------------------------------------------- fireflies
    for k, (c, sz, n) in enumerate((((-2.0, 3.0, 1.8), (3.0, 2.5, 0.8), 18), ((5.0, -1.0, 1.6), (3.0, 2.0, 0.7), 14),
                                    ((-7.0, -2.0, 1.4), (3.0, 3.0, 0.8), 16), ((3.0, 10.0, 2.0), (3.0, 3.0, 1.0), 14),
                                    ((-9.0, 9.0, 1.6), (3.0, 3.0, 0.9), 14), ((-12.0, 0.0, 2.2), (2.0, 3.0, 1.0), 12),
                                    ((8.0, -6.0, 1.5), (2.5, 2.5, 0.8), 12), ((-4.0, -12.0, 1.8), (3.0, 3.0, 1.0), 14))):
        KB.fireflies(kit, K, "sw_fireflies_%d" % k, c, sz, n, rng, period=rng.uniform(1.6, 3.2), drift=rng.uniform(1.2, 2.4),
                     phase=rng.uniform(0, 3))
    # ---------------------------------------------------------------------------------------- fog + sky
    for k, (c, s, dens) in enumerate((((0.0, -10.0, 0.5), (60.0, 50.0, 1.2), 0.09), ((-15.0, 10.0, 0.6), (40.0, 30.0, 1.4), 0.08),
                                      ((18.0, 5.0, 0.6), (30.0, 40.0, 1.3), 0.08), ((0.0, -40.0, 3.0), (90.0, 30.0, 6.0), 0.04),
                                      ((-30.0, -20.0, 2.0), (30.0, 40.0, 4.0), 0.04), ((30.0, -25.0, 2.0), (30.0, 40.0, 4.0), 0.04))):
        K.fog_bank(kit, "sw_mist_%d" % k, c, s, density=dens, drift=1.5 + k * 0.4)
    K.moon_and_clouds(kit, E=(2.0, -2.0, 2.0), az=-30.0, el=24.0, dist=80.0)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("platform", (2.6, -2.4, DZ), 180.0)
    kit.spawn("walk_mid", (1.6, 6.0, DZ), 200.0)
    kit.spawn("walk_entry", (0.8, 15.0, DZ), 180.0)
    kit.spawn("branch", (-3.2, 5.45, DZ), 250.0)
    kit.spawn("shack_porch", (-10.4, 3.9, DZ), 90.0)
    kit.waypoint("crane_swamp", (-3.0, 24.0, 16.0), (1.5, -10.0, 2.0), 24)
    kit.waypoint("walk_glide", (0.7, 14.5, DZ + 1.6), (2.0, -10.0, 3.2), 26)
    kit.waypoint("walk_glide_end", (4.0, 1.5, DZ + 1.9), (1.5, -13.0, 4.0), 24)
    kit.waypoint("platform_low", (4.4, -2.0, DZ + 1.1), (1.5, -13.0, 5.5), 20)
    kit.waypoint("ots_platform", (3.6, 0.2, DZ + 2.0), (1.2, -13.0, 4.3), 30)
    kit.waypoint("reveal_shack", (-9.9, 5.2, DZ + 1.7), (1.5, -13.0, 4.5), 24)
    K.audit(kit, [("kraken zone", (-5.0, -19.0, wz + 0.05), (8.5, -10.6, 25.0), "SOLID"),
                  ("platform clear", (1.0, -3.0, DZ + 0.05), (4.6, -1.0, DZ + 2.0), "SOLID")],
            sights=[("ots -> kraken", kit.waypoints["ots_platform"]["pos"], (1.5, -13.0, 4.5)),
                    ("shack -> kraken", kit.waypoints["reveal_shack"]["pos"], (1.5, -13.0, 4.5))])
    return {"name": "Swamp boardwalk at dusk", "recommended_lighting": "twilight_dusk"}


def shack(kit, K, B):
    """A stilt shack in its local frame (front porch facing -y at y = -1.8, floor top z = 0): board-and-batten
    walls, a rusty corrugated roof with real ribs, gutter + downpipe into a barrel, windows (warm with torn
    curtains, a flickering one, a dark one with a hanging shutter), a screen door, a porch with posts and a
    stick rail, a hanging porch lantern, festoon bulbs to the next tree, a mercury yard light, a sign."""
    rng = kit.rng
    boards = KB.mat(kit, "shack_boards", "#6d6152", 0.85, kind="wood", tile=0.45, bump=0.6, rand_tint=0.45,
                    streaks=0.8, streak_period=2.6, streak_color="#2e2a22", moss=0.6, moss_z=-0.2, moss_band=0.6)
    trim = KB.mat(kit, "shack_trim", "#8a8f7a", 0.7, kind="painted_wood", tile=0.5, wear=0.8, rand_tint=0.3)
    tin = KB.mat(kit, "shack_tin", "#7a6c5e", 0.6, kind="rust", tile=0.6, metallic=0.4, wear=0.85, rand_tint=0.3)
    glass = KB.mat(kit, "shack_glass", "#151c1a", 0.08)
    door = KB.mat(kit, "shack_door", "#3f5a52", 0.6, kind="painted_wood", tile=0.5, wear=0.7)
    mats = [boards, trim, tin, glass, door]
    W, D, H = 4.8, 3.4, 2.7
    bm = K.new_bm()
    rb = K.new_bm()
    KB.deck(kit, K, "sw_shack_floor", -3.0, 3.0, -1.8, 3.4, 0.0, along="x")
    for x in (-2.8, 0.0, 2.8):
        for y in (-1.6, 0.8, 3.2):
            K.bm_cyl(rb, (x, y, -3.2), 0.13, 3.1, 8, rand=rng.random())
    K.bm_box(bm, (0, D / 2 + 0.05, H / 2), (W, D, H))
    x = -W / 2 + 0.15
    while x < W / 2:                                                       # battens
        K.bm_box(bm, (x, -0.0 + 0.05 - 0.03, H / 2), (0.06, 0.05, H), rand=rng.random())
        x += 0.42
    KB.corrugated_roof(rb, K, -W / 2 - 0.5, W / 2 + 0.5, -1.95, D + 0.5, H + 0.15, H + 0.85, mi=2)
    K.gutter(rb, -W / 2 - 0.5, W / 2 + 0.5, -2.0, H + 0.12, 2)
    K.window(kit, B, bm, -1.45, 0.02, 1.45, w=0.9, h=1.0, style="warm", shutters=None, mi_trim=1, mi_glass=3)
    K.window(kit, B, bm, 1.5, 0.02, 1.45, w=0.8, h=0.95, style="flicker", shutters="hanging", mi_trim=1, mi_glass=3,
             tag="shack")
    K.bm_box(bm, (0.0, 0.0, 1.0), (0.85, 0.06, 2.0), mi=4)                 # screen door + frame
    for dx in (-0.47, 0.47):
        K.bm_box(bm, (dx, -0.04, 1.05), (0.08, 0.08, 2.1), mi=1)
    K.bm_box(bm, (0.0, -0.04, 2.1), (1.0, 0.08, 0.08), mi=1)
    for x in (-2.8, -0.9, 0.9, 2.8):                                       # porch posts
        K.bm_beam(rb, (x, -1.7, 0.0), (x, -1.7, H + 0.2), 0.12, 0.12, mi=0, rand=rng.random())
    K.bm_box(rb, (0, -1.7, H + 0.15), (6.0, 0.16, 0.16), mi=0, rand=0.4)
    kit.obj("sw_shack", bm, mats, col="SOLID", bevel=0.008)
    kit.obj("sw_shack_roof", rb, mats, col="DRESSING", bevel=0.008)
    db = K.new_bm()
    K.downpipe(db, 2.75, -2.0, -1.75, H + 0.1, 0)
    K.bm_cyl(db, (2.75, -2.25, 0.0), 0.32, 0.85, 14, mi=1, rand=0.4)
    for zz in (0.12, 0.72):
        K.bm_cyl(db, (2.75, -2.25, zz), 0.335, 0.05, 14, mi=0)
    kit.obj("sw_downpipe", db, [tin, KB.mat(kit, "barrel", "#5a4430", 0.7, kind="wood", tile=0.4, rand_tint=0.3)],
            col="DRESSING", bevel=0.004)
    KB.stick_rail(kit, K, "sw_porch_rail", [(-3.0, -1.75), (-0.75, -1.75)], 0.0, h=0.9, col="DRESSING")
    KB.stick_rail(kit, K, "sw_porch_rail_r", [(0.75, -1.75), (3.0, -1.75)], 0.0, h=0.9, col="DRESSING")
    KB.lantern_hang(kit, K, "sw_porch_lantern", (-0.9, -1.45, H + 0.05), energy=26.0, sway=4.0, chain=0.3)
    K.plight(kit, "sw_shack_room", "POINT", (-1.0, 1.4, 1.7), "#ffa040", 40.0, radius=0.3, volume=0.0, shadow=False)
    sb = K.new_bm()
    K.bm_box(sb, (0.0, -1.82, H + 0.45), (2.6, 0.05, 0.42), rand=0.3)
    kit.obj("sw_shack_sign", sb, [KB.mat(kit, "sign_white", "#cfc8b2", 0.7, kind="painted_wood", tile=0.4, wear=0.8)],
            col="DRESSING")
    K.sign_text(kit, "sw_shack_sign_txt", "BAIT & TACKLE", (0.0, -1.86, H + 0.45), 0.0, 0.2,
                KB.mat(kit, "letters_red", "#8a2a20", 0.6), fit=2.3)
    # mercury yard light on a pole at the porch corner: the cool motivated source, buzzing
    pb = K.new_bm()
    K.bm_beam(pb, (3.25, -2.2, -0.2), (3.25, -2.2, 4.6), 0.14, 0.14, rand=0.5)
    K.bm_beam(pb, (3.25, -2.2, 4.4), (3.25, -3.1, 4.6), 0.06, 0.06, rand=0.5)
    K.bm_cyl(pb, (3.25, -3.2, 4.45), 0.28, 0.2, 12, r2=0.12, rand=0.5)
    kit.obj("sw_yard_pole", pb, [KB.mat(kit, "pole_wood", "#4a3f33", 0.85, kind="wood", tile=0.5, rand_tint=0.3)],
            col="DRESSING", bevel=0.01)
    lb = K.new_bm()
    K.bm_ball(lb, (3.25, -3.2, 4.38), 0.2, 12, 6, scale=(1, 1, 0.5))
    lo = K.glow_obj(kit, "sw_yard_lamp", lb, kit.mat("kb_mercury", "#e8fbff", 0.3, emit=16.0, emit_color="#bfe8ff"))
    lt = K.plight(kit, "sw_yard_light", "SPOT", (3.25, -3.2, 4.3), "#b8dcff", 900.0, radius=0.15, volume=0.8, keep=True,
                  spot=(95.0, 0.7))
    for o in (lo, lt):
        o["emit_flicker"], o["phase"] = 0.35, 2.0
    K.string_lights(kit, B, "sw_festoon", (-2.9, -1.7, H + 0.1), (-8.0, -4.6, 3.6), sag=0.8, lights=(4,), flick=(7,))
    for k, (x, y) in enumerate(((2.2, -1.2), (2.55, -0.9))):
        K.crate(kit, "sw_crate_%d" % k, x, y, z=0.0, s=0.55, yaw=rng.uniform(-20, 20))


def jon_boat(kit, K, name, x, y, z, yaw=0.0, roll=0.0, pitch=0.0):
    """A flat-bottomed aluminium jon boat, half sunk and listing: riveted hull with a raked bow, three bench
    thwarts, oarlocks, a dead outboard motor tilted up, a bailing bucket; it sways a little."""
    rng = kit.rng
    al = KB.mat(kit, "jon_alu", "#6f7a72", 0.5, kind="rust", tile=0.6, metallic=0.55, wear=0.6, world=False,
                rand_tint=0.2)
    paint = KB.mat(kit, "jon_paint", "#3e5a3a", 0.6, kind="painted_wood", tile=0.5, wear=0.85, world=False)
    seat = KB.mat(kit, "jon_seat", "#7a6a55", 0.7, kind="wood", tile=0.4, rand_tint=0.4, world=False)
    motor = KB.mat(kit, "jon_motor", "#2a2a2c", 0.45, kind="rust", tile=0.4, metallic=0.4, wear=0.5, world=False)
    bm = K.new_bm()
    L, W, D = 4.2, 1.4, 0.55
    K.bm_box(bm, (0, -0.25, 0.03), (W, L - 0.5, 0.05), mi=0)
    for s in (-1, 1):
        K.bm_box(bm, (s * W / 2, -0.25, D / 2), (0.04, L - 0.5, D), mi=1)
        K.bm_poly_slab(bm, [(s * W / 2, L / 2 - 0.5, 0.0), (s * W / 2, L / 2 + 0.3, D + 0.05), (s * W / 2, L / 2 - 0.5, D)],
                       0.04, mi=1)
        K.bm_box(bm, (s * W / 2, -0.25, D + 0.02), (0.07, L - 0.5, 0.05), mi=0)
        K.bm_box(bm, (s * W / 2, 0.1, D + 0.08), (0.04, 0.12, 0.1), mi=0)            # oarlock
    K.bm_poly_slab(bm, [(-W / 2, L / 2 - 0.5, 0.0), (W / 2, L / 2 - 0.5, 0.0), (W / 2, L / 2 + 0.3, D + 0.05),
                        (-W / 2, L / 2 + 0.3, D + 0.05)], 0.04, mi=0)
    K.bm_box(bm, (0, -L / 2 - 0.2, D / 2), (W, 0.05, D), mi=0)                         # transom
    for yy in (-1.6, -0.2, 1.0):
        K.bm_box(bm, (0, yy, D - 0.12), (W - 0.06, 0.3, 0.05), mi=2, rand=rng.random())
    K.bm_box(bm, (0, -L / 2 - 0.42, D + 0.2), (0.3, 0.35, 0.45), mi=3)                 # outboard head
    K.bm_beam(bm, (0, -L / 2 - 0.42, D), (0, -L / 2 - 0.9, -0.4), 0.09, 0.12, mi=3)
    K.bm_cyl(bm, (0.3, -0.9, 0.05), 0.15, 0.25, 10, mi=1, r2=0.12)                     # bucket
    ob = kit.obj(name, bm, [al, paint, seat, motor], col="DRESSING", bevel=0.01)
    ob.location = (x, y, z)
    ob.rotation_euler = (pitch * D2R, roll * D2R, yaw * D2R)
    ob["bob"] = 0.3
    return ob
