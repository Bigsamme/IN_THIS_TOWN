"""mine_entrance: a worked-out hard-rock mine at night under a full moon. A timbered adit portal (squared posts,
cap beam, knee braces, lagging, a BLACKWATER MINE No.3 board, two hanging lanterns) is set into a rock face
of jointed boulders below a scree mountain; cart rails on sleepers run out of the dark (timber sets and a
dying bulb string recede inside) across a gravel yard, split at a set of points and end at a buffer stop;
ore carts (one tipped and spilled); a tall braced timber headframe with a turning sheave wheel, its cable
running down to a hoist house; a corrugated tool shed with a lit window, a tool rack, workbench and oil drums;
lamp strings on poles, a mercury floodlight, a burn barrel; crates, barrels, timber stacks, ore piles, a
wheelbarrow and a wire fence; ridge silhouettes behind. The ground is z = 0 in the yard.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Matrix, Vector  # noqa: E402

D2R = math.pi / 180.0
FACE_Y = 13.0
PIT = (-1.5, 3.0)


def ground_z(x, y):
    """The yard is flat; north of the rock face the mountain climbs; elsewhere a gentle roll."""
    base = 0.25 * KB.fbm(x * 0.05, y * 0.05, 3.0) - 0.1
    r = math.hypot(x / 26.0, (y + 2.0) / 20.0)
    yard = max(0.0, min(1.0, (r - 1.0) / 0.6))
    z = base * yard
    if y > FACE_Y - 1.0:
        u = y - (FACE_Y - 1.0)
        z += 4.5 * min(1.0, u / 1.2) + 1.15 * max(0.0, u - 1.2) + 2.5 * KB.fbm(x * 0.08, y * 0.08, 7.0) * min(1.0, u / 4.0)
    elif r > 1.0:
        z += 1.8 * (r - 1.0) ** 1.6
    return z


def build(kit, K):
    rng = kit.rng
    kit.water_z = 0.0                     # no water objects: monsters meet the ground
    B = K.Batch(kit)
    gravel = kit.wet(KB.mat(kit, "mn_gravel", "#5a544c", 0.9, kind="cobble", tile=8.0, bump=0.6, rand_tint=0.3, grime=0.6,
                            macro=0.8), 0.3, 0.3, 0.5)
    scree = KB.mat(kit, "mn_scree", "#4a4640", 0.92, kind="stone", tile=0.7, bump=0.7, macro=0.9, moss=0.4, moss_top=0.3,
                   moss_color="#2a3020")
    rockm = KB.mat(kit, "mn_rock", "#5c564e", 0.85, kind="stone", tile=0.6, bump=0.8, rand_tint=0.35, grime=0.8,
                   streaks=0.6, streak_period=1.5, streak_color="#2a241c")
    timber = KB.mat(kit, "mn_timber", "#5a4a38", 0.85, kind="wood", tile=0.5, bump=0.6, rand_tint=0.45, grime=0.8,
                    streaks=0.4, streak_period=1.8)
    iron = KB.mat(kit, "mn_iron", "#2a2724", 0.5, kind="rust", tile=0.5, metallic=0.55, wear=0.8, rand_tint=0.25)
    # ---------------------------------------------------------------------------------------- ground + mountain
    KB.grid(kit, K, "mn_terrain", 61, 49, lambda i, j: (-90 + 3.0 * i, -60 + 3.0 * j, ground_z(-90 + 3.0 * i, -60 + 3.0 * j)),
            [scree], col="DRESSING")
    yb = K.new_bm()
    K.bm_box(yb, (0.0, -2.0, -0.25), (40.0, 28.0, 0.5))
    kit.obj("mn_yard", yb, [gravel], col="WALK")
    rb = K.new_bm()                                                       # the jointed rock face round the portal
    for k in range(70):
        x = rng.uniform(-24, 24)
        if abs(x) < 2.6:
            continue
        z = rng.uniform(-0.3, 7.5)
        KB.rock(rb, (x, FACE_Y + rng.uniform(-0.3, 1.2), z), rng.uniform(0.9, 2.2), rng, squash=(1.2, 0.8, 0.8),
                rand=rng.random())
    for k in range(9):                                                    # above the portal
        KB.rock(rb, (rng.uniform(-3, 3), FACE_Y + rng.uniform(0.5, 1.5), rng.uniform(5.0, 8.5)), rng.uniform(1.0, 1.8), rng,
                squash=(1.2, 0.9, 0.8), rand=rng.random())
    for k in range(40):                                                   # talus at the foot, boulders in the yard
        a = rng.uniform(0, 2 * math.pi)
        x, y = rng.uniform(-22, 22), FACE_Y - rng.uniform(0.5, 3.0)
        if abs(x) < 3.0:
            continue
        KB.rock(rb, (x, y, 0.0), rng.uniform(0.25, 0.8), rng, rand=rng.random())
    kit.obj("mn_rockface", rb, [rockm], col="DRESSING", smooth=True)
    # far ridges
    fr = K.new_bm()
    for layer, (dist, hmax) in enumerate(((95.0, 48.0), (120.0, 62.0))):
        pts = []
        for i in range(41):
            x = -130 + 6.5 * i
            pts.append((x, dist + 5 * layer, 18 + hmax * (0.5 + 0.5 * math.sin(x * 0.045 + layer)) * (0.6 + 0.4 * KB.fbm(x * 0.03, layer, 2.0))))
        for a, b in zip(pts[:-1], pts[1:]):
            K.bm_poly_slab(fr, [(a[0], a[1], -5), (b[0], b[1], -5), (b[0], b[1], b[2]), (a[0], a[1], a[2])], 2.0)
    kit.obj("mn_ridges", fr, [KB.mat(kit, "mn_ridge", "#14161c", 0.95)], col="DRESSING")
    # ---------------------------------------------------------------------------------------- the portal
    portal(kit, K, B, timber, iron, rockm)
    # ---------------------------------------------------------------------------------------- rails
    rails(kit, K, B, timber, iron, rng)
    for k, (y, tipped) in enumerate(((9.5, False), (-6.0, False), (1.2, True))):
        x = 0.0 if not tipped else 2.6
        ore_cart(kit, K, "mn_cart_%d" % k, x, y, tipped, iron, rng)
    # ---------------------------------------------------------------------------------------- headframe + hoist
    headframe(kit, K, B, timber, iron, (13.0, 6.0))
    # ---------------------------------------------------------------------------------------- tool shed
    with KB.Offset(kit, K, (-12.5, 2.0, 0.0), yaw=90.0) as B2:
        shed(kit, K, B2, timber, iron)
    # ---------------------------------------------------------------------------------------- yard dressing
    for k, (x, y, s, yaw) in enumerate(((-6.5, 8.5, 0.7, 12), (-7.2, 8.0, 0.55, -20), (-6.8, 7.6, 0.6, 40),
                                        (6.0, 9.6, 0.7, 5), (7.5, -2.0, 0.6, 30), (-8.0, -4.5, 0.65, -12))):
        K.crate(kit, "mn_crate_%d" % k, x, y, z=0.0, s=s, yaw=yaw)
    bb = K.new_bm()
    for k, (x, y) in enumerate(((5.5, 10.2), (6.2, 10.6), (-9.0, -3.6), (-9.6, -4.2), (-8.8, -4.6))):
        r = rng.random()
        K.bm_cyl(bb, (x, y, 0.0), 0.3, 0.9, 14, rand=r)
        for z in (0.12, 0.45, 0.78):
            K.bm_cyl(bb, (x, y, z), 0.315, 0.05, 14, mi=1, rand=r)
    kit.obj("mn_barrels", bb, [KB.mat(kit, "mn_barrel", "#6a4a30", 0.8, kind="wood", tile=0.4, rand_tint=0.4), iron],
            col="DRESSING", bevel=0.004)
    tb = K.new_bm()                                                       # timber stacks
    for k in range(4):
        for j in range(5 - k):
            K.bm_box(tb, (8.0 + j * 0.32 + k * 0.16, -6.0, 0.15 + k * 0.3), (0.28, 4.0, 0.28), rand=rng.random())
    for j in range(6):
        K.bm_box(tb, (-15.5, -7.0 + j * 0.34, 0.15), (3.6, 0.3, 0.3), rand=rng.random())
        if j < 5:
            K.bm_box(tb, (-15.5, -6.83 + j * 0.34, 0.45), (3.6, 0.3, 0.3), rand=rng.random())
    kit.obj("mn_timberstack", tb, [timber], col="DRESSING", bevel=0.01)
    ore = K.new_bm()                                                      # ore and waste piles
    for (cx, cy, r, n) in ((-5.0, 11.0, 1.8, 50), (16.0, -2.0, 2.6, 80), (-18.0, 7.0, 3.0, 70)):
        for k in range(n):
            a, d = rng.uniform(0, 2 * math.pi), r * math.sqrt(rng.random())
            h = (1.0 - d / r) * r * 0.55
            KB.rock(ore, (cx + d * math.cos(a), cy + d * math.sin(a), rng.uniform(0.0, h)), rng.uniform(0.12, 0.35), rng,
                    sub=1, rand=rng.random())
    kit.obj("mn_ore", ore, [KB.mat(kit, "mn_ore_rock", "#4a4038", 0.8, kind="stone", tile=1.5, rand_tint=0.5,
                                   palette=["#4a4038", "#6a4a32", "#3a3836", "#7a6a50"])], col="DRESSING", smooth=True)
    wheelbarrow(kit, K, "mn_barrow", -4.2, -3.0, 30.0, iron, timber)
    fb = K.new_bm()                                                       # post-and-wire fence on the yard edge
    pts = [(-19.0, -14.0), (-6.0, -15.5), (6.0, -15.5), (19.0, -13.0), (22.0, -2.0)]
    for a, b in zip(pts[:-1], pts[1:]):
        A, Bv = Vector(a), Vector(b)
        n = int((Bv - A).length / 2.5)
        for i in range(n + 1):
            p = A.lerp(Bv, i / n)
            lean = rng.uniform(-0.06, 0.06)
            K.bm_beam(fb, (p.x, p.y, -0.2), (p.x + lean, p.y, 1.3), 0.1, 0.1, rand=rng.random())
        for z in (0.5, 0.9, 1.2):
            K.bm_rod(fb, (A.x, A.y, z), (Bv.x, Bv.y, z - 0.08), 0.006, 3, mi=1)
    kit.obj("mn_fence", fb, [timber, iron], col="DRESSING")
    # ---------------------------------------------------------------------------------------- practicals
    for k, (x, y) in enumerate(((-7.5, 6.0), (4.5, 0.5), (-7.5, -7.0), (8.5, -12.0))):
        pb = K.new_bm()
        K.bm_beam(pb, (x, y, -0.3), (x, y, 5.2), 0.18, 0.18, rand=rng.random())
        K.bm_beam(pb, (x - 0.5, y, 4.9), (x + 0.5, y, 4.9), 0.1, 0.12, rand=rng.random())
        for dx in (-0.4, 0.4):
            K.bm_cyl(pb, (x + dx, y, 4.95), 0.04, 0.12, 6, mi=1)
        kit.obj("mn_pole_%d" % k, pb, [timber, KB.mat(kit, "mn_insulator", "#3a6a5a", 0.2)], col="DRESSING", bevel=0.01)
        K.lantern_post(kit, "mn_polelamp_%d" % k, x + 0.25, y + 0.25, z=0.0, height=2.1, energy=40.0)
    K.string_lights(kit, B, "mn_lamps_a", (-7.5, 6.0, 4.7), (4.5, 0.5, 4.7), sag=0.7, lights=(3,), flick=(6,))
    K.string_lights(kit, B, "mn_lamps_b", (4.5, 0.5, 4.7), (-7.5, -7.0, 4.7), sag=0.8, lights=(5,), dead=0.15)
    K.string_lights(kit, B, "mn_lamps_c", (-7.5, -7.0, 4.7), (8.5, -12.0, 4.7), sag=0.6, lights=(4,))
    K.string_lights(kit, B, "mn_lamps_d", (-7.5, 6.0, 4.7), (-2.2, FACE_Y - 0.6, 4.6), sag=0.5, lights=(2,))
    # mercury floodlight on the headframe: the cool motivated source
    fl = K.new_bm()
    K.bm_box(fl, (11.4, 4.3, 9.0), (0.5, 0.3, 0.35))
    kit.obj("mn_flood_housing", fl, [iron], col="DRESSING")
    gb = K.new_bm()
    K.bm_box(gb, (11.4, 4.13, 9.0), (0.42, 0.04, 0.28))
    g = K.glow_obj(kit, "mn_flood_lens", gb, kit.mat("kb_mercury", "#e8fbff", 0.3, emit=16.0, emit_color="#bfe8ff"))
    lt = K.plight(kit, "mn_flood", "SPOT", (11.4, 4.0, 9.0), "#b8dcff", 2600.0, radius=0.2, volume=0.6, keep=True,
                  rot=(math.radians(58.0), 0.0, math.radians(150.0)), spot=(70.0, 0.5))
    for o in (g, lt):
        o["emit_flicker"], o["phase"] = 0.12, 1.1
    burn_barrel(kit, K, "mn_burn", 6.5, -4.0, iron)
    for k, sx in enumerate((-1, 1)):                                      # work lights washing the portal and face
        x = sx * 6.0
        wl = K.new_bm()
        K.bm_beam(wl, (x, FACE_Y - 4.0, -0.2), (x, FACE_Y - 4.0, 3.2), 0.1, 0.1, rand=rng.random())
        K.bm_box(wl, (x, FACE_Y - 4.0, 3.35), (0.45, 0.3, 0.3), mi=1)
        kit.obj("mn_worklight_%d" % k, wl, [timber, iron], col="DRESSING")
        gl = K.new_bm()
        K.bm_box(gl, (x, FACE_Y - 3.84, 3.35), (0.38, 0.04, 0.24))
        K.glow_obj(kit, "mn_worklight_lens_%d" % k, gl, kit.mat("kb_worklamp", "#fff0d0", 0.3, emit=14.0,
                                                                  emit_color="#ffd9a0"))
        K.plight(kit, "mn_worklight_spot_%d" % k, "SPOT", (x, FACE_Y - 3.7, 3.35), "#ffd8a0", 1800.0, radius=0.15,
                 volume=0.4, rot=(math.radians(70.0), 0.0, math.radians(sx * 30.0)), spot=(80.0, 0.6))
    K.plight(kit, "mn_moonfill", "AREA", (0.0, -20.0, 18.0), "#8fa6dd", 2500.0, volume=0.0, keep=True, size=20.0,
             rot=(math.radians(-50.0), 0.0, 0.0)).data.specular_factor = 0.0
    for k, (c, s, d) in enumerate((((0.0, 6.0, 0.6), (50.0, 30.0, 1.2), 0.07), ((0.0, 30.0, 8.0), (120.0, 40.0, 14.0), 0.02))):
        K.fog_bank(kit, "mn_mist_%d" % k, c, s, density=d, drift=1.2 + k)
    K.moon_and_clouds(kit, E=(0.0, -4.0, 1.6), az=150.0, el=30.0, dist=90.0)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("yard_front", (4.65, -5.95, 0.0), 30.0)
    kit.spawn("yard_west", (-6.0, -2.0, 0.0), 60.0)
    kit.spawn("shed_door", (-11.2, 2.25, 0.0), 90.0)
    kit.spawn("rails_south", (0.8, -11.5, 0.0), 0.0)
    kit.spawn("headframe", (10.0, 3.0, 0.0), 230.0)
    kit.waypoint("crane_mine", (-14.0, -22.0, 13.0), (-1.0, 4.0, 2.0), 24)
    kit.waypoint("yard_glide", (-9.5, -14.0, 1.7), (-1.0, 4.0, 2.0), 26)
    kit.waypoint("yard_glide_end", (-6.0, -10.0, 1.6), (-1.0, 3.0, 2.2), 26)
    kit.waypoint("ots_yard", (5.6, -8.6, 1.75), (-1.2, -1.0, 2.0), 24)
    kit.waypoint("low_yard", (2.5, -9.5, 0.35), (-1.2, -1.5, 2.2), 18)
    kit.waypoint("reveal_head", (11.0, -1.0, 6.0), (-1.5, 1.0, 1.5), 24)
    K.audit(kit, [("crawler zone", (-6.0, -9.0, 0.05), (3.0, 9.0, 8.0), "SOLID")],
            sights=[("ots -> crawler", kit.waypoints["ots_yard"]["pos"], (-1.5, 0.0, 1.5)),
                    ("reveal -> crawler", kit.waypoints["reveal_head"]["pos"], (-1.5, 1.0, 1.5))])
    return {"name": "Mine entrance by moonlight", "recommended_lighting": "moonlit_night"}


def portal(kit, K, B, timber, iron, rockm):
    rng = kit.rng
    bm = K.new_bm()
    y = FACE_Y - 0.4
    for sx in (-1, 1):
        K.bm_box(bm, (sx * 1.9, y, 1.9), (0.42, 0.42, 3.8), rand=rng.random())
        K.bm_beam(bm, (sx * 1.9, y - 0.1, 2.9), (sx * 1.35, y - 0.1, 3.75), 0.22, 0.22, rand=rng.random())   # knee braces
        K.bm_box(bm, (sx * 1.9, y, 0.08), (0.7, 0.7, 0.16), mi=1)                                         # sill plate
    K.bm_box(bm, (0.0, y, 4.0), (4.8, 0.5, 0.5), rand=rng.random())                                        # cap
    for k in range(9):                                                                                      # lagging
        K.bm_box(bm, (-2.0 + k * 0.5, y + 0.4, 4.4), (0.44, 1.4, 0.12), rand=rng.random())
    for d in range(1, 6):                                                                                   # sets inside
        yy = y + d * 2.2
        for sx in (-1, 1):
            K.bm_box(bm, (sx * 1.7, yy, 1.75), (0.32, 0.32, 3.5), rand=rng.random())
        K.bm_box(bm, (0.0, yy, 3.6), (3.8, 0.34, 0.34), rand=rng.random())
        for k in range(7):
            K.bm_box(bm, (-1.5 + k * 0.5, yy + 1.1, 3.85), (0.4, 2.2, 0.08), rand=rng.random())
    kit.obj("mn_portal", bm, [timber, iron], col="DRESSING", bevel=0.012)
    vb = K.new_bm()
    K.bm_box(vb, (0.0, y + 8.0, 1.8), (4.6, 14.0, 3.6))
    kit.obj("mn_tunnel_dark", vb, [KB.mat(kit, "mn_void", "#040404", 0.95)], col="DRESSING")
    wb = K.new_bm()                                                       # rough rock walls/roof inside
    for d in range(14):
        for sx in (-1, 1):
            KB.rock(wb, (sx * 2.4, y + 0.8 * d + 0.5, rng.uniform(0.5, 3.4)), rng.uniform(0.5, 0.9), rng, rand=rng.random())
    kit.obj("mn_tunnel_rock", wb, [rockm], col="DRESSING", smooth=True)
    sb = K.new_bm()
    K.bm_box(sb, (0.0, y - 0.3, 4.75), (3.6, 0.08, 0.6), rand=0.3)
    kit.obj("mn_sign", sb, [KB.mat(kit, "mn_sign_board", "#3a3026", 0.8, kind="painted_wood", tile=0.4, wear=0.9)],
            col="DRESSING")
    K.sign_text(kit, "mn_sign_txt", "BLACKWATER MINE No.3", (0.0, y - 0.35, 4.75), 0.0, 0.26,
                KB.mat(kit, "mn_letters", "#d8cfae", 0.7), fit=3.3)
    for sx in (-1, 1):
        KB.lantern_hang(kit, K, "mn_portal_lantern_%d" % (sx > 0), (sx * 1.6, y - 0.45, 3.5), energy=32.0, sway=5.0,
                        chain=0.3)
    # a dying bulb string into the dark
    K.string_lights(kit, B, "mn_tunnel_bulbs", (0.0, y + 0.5, 3.3), (0.0, y + 11.0, 3.2), sag=0.25, spacing=2.0,
                    lights=(1, 3), flick=(2,), dead=0.3, energy=6.0)


def rails(kit, K, B, timber, iron, rng):
    """Two rails on sleepers from deep in the adit to a buffer stop, broken where the ground caved in;
    a set of points with a throw lever splits a siding off to the east."""
    sl = K.new_bm()
    rl = K.new_bm()
    y = FACE_Y + 9.0

    def broken(px, py):
        return math.hypot(px - PIT[0], py - PIT[1]) < 3.2

    while y > -12.0:
        if not broken(0.0, y):
            K.bm_box(sl, (rng.uniform(-0.04, 0.04), y, 0.05), (1.6, 0.24, 0.12), rand=rng.random())
        y -= 0.7
    for sx in (-0.5, 0.5):
        segs = [(FACE_Y + 9.0, PIT[1] + 3.2 + 0.0), (PIT[1] - 3.2, -12.0)]
        for a, b in segs:
            K.bm_box(rl, (sx, (a + b) / 2, 0.18), (0.07, abs(a - b), 0.12))
    for sx in (-0.5, 0.5):                                                # bent rail ends over the hole
        K.bm_beam(rl, (sx, PIT[1] + 3.2, 0.18), (sx * 1.3, PIT[1] + 2.2, -0.6), 0.07, 0.12)
        K.bm_beam(rl, (sx, PIT[1] - 3.2, 0.18), (sx * 0.7, PIT[1] - 2.3, 0.7), 0.07, 0.12)
    pts = [(0.0, -4.0), (0.8, -6.5), (2.2, -9.0), (3.4, -12.0)]           # the siding
    for a, b in zip(pts[:-1], pts[1:]):
        for sx in (-0.5, 0.5):
            K.bm_beam(rl, (a[0] + sx, a[1], 0.18), (b[0] + sx, b[1], 0.18), 0.07, 0.12)
        A, Bv = Vector(a), Vector(b)
        for i in range(4):
            p = A.lerp(Bv, i / 4)
            K.bm_box(sl, (p.x + 0.4, p.y, 0.05), (1.8, 0.24, 0.12), rand=rng.random())
    K.bm_box(rl, (-0.9, -5.5, 0.3), (0.3, 0.2, 0.4))                      # point lever
    K.bm_beam(rl, (-0.9, -5.5, 0.4), (-1.1, -5.3, 1.2), 0.04, 0.04)
    K.bm_ball(rl, (-1.1, -5.3, 1.25), 0.08, 8, 6, mi=1)
    K.bm_box(sl, (0.0, -12.4, 0.5), (2.0, 0.4, 1.0))                      # buffer stop
    K.bm_beam(sl, (0.0, -12.2, 0.9), (0.0, -11.2, 0.0), 0.3, 0.3)
    kit.obj("mn_sleepers", sl, [timber], col="DRESSING", bevel=0.01)
    kit.obj("mn_rails", rl, [iron, KB.mat(kit, "mn_red_paint", "#8a1a1a", 0.6)], col="DRESSING")


def ore_cart(kit, K, name, x, y, tipped, iron, rng):
    bm = K.new_bm()
    for sx in (-0.5, 0.5):
        for sy in (-0.45, 0.45):
            vs = K.bm_cyl(bm, (0, 0, -0.04), 0.2, 0.08, 14, mi=0)
            KB.xform(bm, vs, KB.M_at(sx * 1.1 * 0.5, sy, 0.22) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    K.bm_box(bm, (0.0, 0.0, 0.42), (1.0, 1.4, 0.12), mi=0)
    pts = [(-0.55, -0.75, 0.5), (0.55, -0.75, 0.5), (0.7, -0.9, 1.25), (-0.7, -0.9, 1.25)]
    for s in (1, -1):
        K.bm_poly_slab(bm, [(p[0], s * p[1], p[2]) for p in pts][::s], 0.05, mi=1, rand=rng.random())
    for s in (1, -1):
        K.bm_poly_slab(bm, [(s * 0.55, -0.75, 0.5), (s * 0.55, 0.75, 0.5), (s * 0.7, 0.9, 1.25), (s * 0.7, -0.9, 1.25)][::s],
                       0.05, mi=1, rand=rng.random())
    for z in (0.75, 1.2):
        for s in (1, -1):
            K.bm_box(bm, (s * (0.56 + 0.12 * (z - 0.5) / 0.75), 0.0, z), (0.06, 1.7, 0.06), mi=0)
    if not tipped:
        for k in range(14):
            KB.rock(bm, (rng.uniform(-0.45, 0.45), rng.uniform(-0.6, 0.6), 1.15 + rng.uniform(0, 0.2)), rng.uniform(0.12, 0.22),
                    rng, sub=1, mi=2, rand=rng.random())
    ob = kit.obj(name, bm, [iron, KB.mat(kit, "mn_cart_paint", "#6a3a22", 0.6, kind="rust", tile=0.5, wear=0.9),
                            KB.mat(kit, "mn_ore_rock", "#4a4038", 0.8, kind="stone", tile=1.5, rand_tint=0.5)],
                 col="DRESSING", bevel=0.01)
    ob.location = (x, y, 0.0)
    if tipped:
        ob.rotation_euler = (0.0, math.radians(-95.0), math.radians(25.0))
        ob.location = (x, y, 0.75)
        sp = K.new_bm()
        for k in range(30):
            KB.rock(sp, (x + rng.uniform(-1.8, 0.2), y + rng.uniform(-1.0, 1.0), 0.05), rng.uniform(0.1, 0.25), rng, sub=1,
                    rand=rng.random())
        kit.obj(name + "_spill", sp, [KB.mat(kit, "mn_ore_rock", "#4a4038", 0.8)], col="DRESSING", smooth=True)
    return ob


def headframe(kit, K, B, timber, iron, c):
    """A braced four-leg timber headframe with a sheave wheel on top that turns, a ladder, a landing, and a
    cable down to the hoist house drum."""
    rng = kit.rng
    x0, y0 = c
    H = 12.0
    bm = K.new_bm()
    legs = [(-1.6, -1.6), (1.6, -1.6), (1.6, 1.6), (-1.6, 1.6)]
    tops = [(-0.7, -0.7), (0.7, -0.7), (0.7, 0.7), (-0.7, 0.7)]
    for (a, b) in zip(legs, tops):
        K.bm_beam(bm, (x0 + a[0], y0 + a[1], -0.3), (x0 + b[0], y0 + b[1], H), 0.32, 0.32, rand=rng.random())
    for lvl in range(5):                                                  # girts + X braces
        z0, z1 = lvl * H / 5, (lvl + 1) * H / 5
        for i in range(4):
            a0, b0 = legs[i], legs[(i + 1) % 4]
            a1, b1 = tops[i], tops[(i + 1) % 4]
            fa0 = [a0[q] + (a1[q] - a0[q]) * z0 / H for q in (0, 1)]
            fb0 = [b0[q] + (b1[q] - b0[q]) * z0 / H for q in (0, 1)]
            fa1 = [a0[q] + (a1[q] - a0[q]) * z1 / H for q in (0, 1)]
            fb1 = [b0[q] + (b1[q] - b0[q]) * z1 / H for q in (0, 1)]
            K.bm_beam(bm, (x0 + fa1[0], y0 + fa1[1], z1), (x0 + fb1[0], y0 + fb1[1], z1), 0.2, 0.2, rand=rng.random())
            K.bm_beam(bm, (x0 + fa0[0], y0 + fa0[1], z0 + 0.2), (x0 + fb1[0], y0 + fb1[1], z1 - 0.2), 0.14, 0.14,
                      rand=rng.random())
    K.bm_box(bm, (x0, y0, H + 0.15), (2.2, 2.2, 0.3), rand=0.5)          # sheave deck + bearings
    for sx in (-0.6, 0.6):
        K.bm_box(bm, (x0 + sx, y0, H + 0.6), (0.2, 0.5, 0.6), mi=1)
    K.bm_beam(bm, (x0 - 1.6, y0 - 1.6, 2.6), (x0 - 1.6 - 3.0, y0 - 1.6, -0.3), 0.26, 0.26, rand=0.3)    # back leg
    for k in range(int(H / 0.35)):                                       # ladder
        K.bm_rod(bm, (x0 + 1.0, y0 - 1.25 - 0.0, 0.3 + k * 0.35), (x0 + 1.4, y0 - 1.25, 0.3 + k * 0.35), 0.02, 4, mi=1)
    kit.obj("mn_headframe", bm, [timber, iron], col="DRESSING", bevel=0.01)
    lb = K.new_bm()
    K.bm_box(lb, (x0, y0, 0.15), (1.5, 1.5, 0.3), rand=0.4)
    kit.obj("mn_headframe_base", lb, [timber], col="SOLID")
    wb = K.new_bm()                                                       # the sheave wheel (disc in YZ, turns about X)
    R = 1.15
    for k in range(28):
        a0, a1 = 2 * math.pi * k / 28, 2 * math.pi * (k + 1) / 28
        K.bm_rod(wb, (0, R * math.cos(a0), R * math.sin(a0)), (0, R * math.cos(a1), R * math.sin(a1)), 0.07, 6)
    for k in range(8):
        a = 2 * math.pi * k / 8
        K.bm_rod(wb, (0, 0, 0), (0, R * math.cos(a), R * math.sin(a)), 0.035, 5)
    K.bm_cyl(wb, (-0.2, 0, 0), 0.14, 0.4, 10)
    ob = kit.obj("mn_sheave", wb, [iron], col="DRESSING")
    ob.location = (x0, y0, H + 1.25)
    ob["wheel"] = 0.18
    hh = K.new_bm()                                                       # hoist house + cable
    hx, hy = x0 + 6.0, y0 - 1.0
    K.bm_box(hh, (hx, hy, 1.6), (4.0, 3.4, 3.2), rand=0.3)
    KB.corrugated_roof(hh, K, hx - 2.3, hx + 2.3, hy - 2.0, hy + 2.0, 3.2, 3.9, mi=1)
    kit.obj("mn_hoisthouse", hh, [KB.mat(kit, "mn_hoist_boards", "#4e4438", 0.85, kind="wood", tile=0.5, rand_tint=0.4,
                                         streaks=0.6), KB.mat(kit, "mn_tin", "#6a5c50", 0.6, kind="rust", tile=0.6,
                                                              metallic=0.4, wear=0.8)], col="SOLID", bevel=0.01)
    hw = K.new_bm()
    K.window(kit, B, hw, hx, hy - 1.72, 1.8, w=0.9, h=0.8, style="warm", mi_trim=0, mi_glass=1)
    kit.obj("mn_hoist_window", hw, [timber, KB.mat(kit, "mn_glass", "#101214", 0.08)], col="DRESSING")
    K.plight(kit, "mn_hoist_room", "POINT", (hx, hy - 0.5, 2.0), "#ffa040", 30.0, radius=0.3, volume=0.0, shadow=False)
    kit.rope("mn_cable", [(x0, y0 + R, H + 1.25), (hx - 2.0, hy + 0.3, 2.6)], 0.02, iron)
    kit.rope("mn_cable_down", [(x0, y0 - R, H + 1.25), (x0, y0 - R, 0.5)], 0.02, iron)
    KB.flag(kit, K, "mn_windsock", (x0 + 1.1, y0 - 1.1, H + 0.6), w=0.9, h=0.35, colors=("#d8501a", "#e8e0d0"), yaw=200.0)


def shed(kit, K, B, timber, iron):
    """Tool shed in its own frame (front facing -y at y = 0, ground z = 0)."""
    rng = kit.rng
    boards = KB.mat(kit, "mn_shed_boards", "#5f5446", 0.85, kind="wood", tile=0.45, bump=0.6, rand_tint=0.45, streaks=0.7)
    tin = KB.mat(kit, "mn_tin", "#6a5c50", 0.6, kind="rust", tile=0.6, metallic=0.4, wear=0.8)
    glass = KB.mat(kit, "mn_glass", "#101214", 0.08)
    door = KB.mat(kit, "mn_shed_door", "#4a3a2a", 0.7, kind="painted_wood", tile=0.5, wear=0.8)
    W, D, H = 4.6, 3.6, 2.8
    bm = K.new_bm()
    rb = K.new_bm()
    K.bm_box(bm, (0, D / 2, H / 2), (W, D, H))
    x = -W / 2 + 0.1
    while x < W / 2:
        K.bm_box(bm, (x, -0.03, H / 2), (0.06, 0.06, H), rand=rng.random())
        x += 0.45
    KB.corrugated_roof(rb, K, -W / 2 - 0.4, W / 2 + 0.4, -0.6, D + 0.4, H + 0.1, H + 0.75, mi=1)
    K.gutter(rb, -W / 2 - 0.4, W / 2 + 0.4, -0.65, H + 0.06, 1)
    K.downpipe(rb, W / 2 + 0.3, -0.65, -0.05, H, 1)
    K.window(kit, B, bm, -1.2, 0.0, 1.55, w=0.9, h=0.9, style="warm", mi_trim=0, mi_glass=2)
    K.window(kit, B, bm, 1.45, 0.0, 1.55, w=0.7, h=0.8, style="flicker", shutters="hanging", mi_trim=0, mi_glass=2,
             tag="mn_shed")
    K.bm_box(bm, (0.25, -0.02, 1.0), (0.9, 0.06, 2.0), mi=3)
    kit.obj("mn_shed", bm, [boards, tin, glass, door], col="SOLID", bevel=0.008)
    kit.obj("mn_shed_roof", rb, [boards, tin], col="DRESSING", bevel=0.008)
    K.plight(kit, "mn_shed_room", "POINT", (-1.0, 1.2, 1.8), "#ffa040", 40.0, radius=0.3, volume=0.0, shadow=False)
    K.wall_lantern(kit, "mn_shed_lantern", 0.95, 0.0, 2.2, energy=20.0)
    tb = K.new_bm()                                                       # workbench + tool rack
    K.bm_box(tb, (-1.4, -0.7, 0.85), (1.6, 0.6, 0.08), mi=0)
    for dx in (-0.7, 0.7):
        for dy in (-0.25, 0.25):
            K.bm_box(tb, (-1.4 + dx, -0.7 + dy, 0.42), (0.07, 0.07, 0.84), mi=0)
    K.bm_box(tb, (1.6, -0.06, 2.0), (1.4, 0.05, 0.1), mi=0)
    for k in range(5):                                                    # picks and shovels on the rack
        x = 1.05 + 0.27 * k
        K.bm_beam(tb, (x, -0.12, 2.05), (x, -0.14, 0.6), 0.04, 0.04, mi=0, rand=rng.random())
        if k % 2:
            K.bm_box(tb, (x, -0.16, 0.5), (0.22, 0.03, 0.3), mi=1)
        else:
            K.bm_beam(tb, (x - 0.3, -0.16, 2.1), (x + 0.3, -0.16, 2.0), 0.05, 0.05, mi=1)
    kit.obj("mn_tools", tb, [timber, iron], col="DRESSING", bevel=0.004)
    sb = K.new_bm()
    K.bm_box(sb, (0.0, -0.06, H - 0.25), (2.2, 0.05, 0.36), rand=0.3)
    kit.obj("mn_shed_sign", sb, [KB.mat(kit, "mn_sign_board", "#3a3026", 0.8, kind="painted_wood", tile=0.4, wear=0.9)],
            col="DRESSING")
    K.sign_text(kit, "mn_shed_sign_txt", "TOOLS - NO ENTRY", (0.0, -0.1, H - 0.25), 0.0, 0.16,
                KB.mat(kit, "mn_letters", "#d8cfae", 0.7), fit=2.0)


def wheelbarrow(kit, K, name, x, y, yaw, iron, timber):
    bm = K.new_bm()
    K.bm_poly_slab(bm, [(-0.35, -0.4, 0.35), (0.35, -0.4, 0.35), (0.45, 0.5, 0.7), (-0.45, 0.5, 0.7)], 0.03, mi=0)
    for s in (-1, 1):
        K.bm_poly_slab(bm, [(s * 0.35, -0.4, 0.35), (s * 0.45, 0.5, 0.7), (s * 0.45, -0.6, 0.75)][::s], 0.03, mi=0)
        K.bm_beam(bm, (s * 0.25, -0.75, 0.35), (s * 0.3, 1.1, 0.55), 0.05, 0.05, mi=1)
        K.bm_beam(bm, (s * 0.3, 0.6, 0.0), (s * 0.3, 0.6, 0.45), 0.04, 0.04, mi=0)
    vs = K.bm_cyl(bm, (0, 0, -0.04), 0.22, 0.08, 14)
    KB.xform(bm, vs, KB.M_at(0.0, -0.75, 0.22) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    ob = kit.obj(name, bm, [iron, timber], col="DRESSING", bevel=0.005)
    ob.location = (x, y, 0.0)
    ob.rotation_euler = (0.0, 0.0, yaw * D2R)


def burn_barrel(kit, K, name, x, y, iron):
    bm = K.new_bm()
    K.bm_cyl(bm, (x, y, 0.0), 0.32, 0.9, 14)
    for z in (0.2, 0.6):
        K.bm_cyl(bm, (x, y, z), 0.335, 0.05, 14)
    kit.obj(name, bm, [iron], col="DRESSING", bevel=0.004)
    fb = K.new_bm()
    for k in range(5):
        a = 2 * math.pi * k / 5
        K.bm_ball(fb, (x + 0.12 * math.cos(a), y + 0.12 * math.sin(a), 0.95), 0.12, 8, 5, scale=(1.0, 1.0, 2.2))
    f = K.glow_obj(kit, name + "_fire", fb, kit.mat("kb_fire", "#ffb040", 0.5, emit=18.0, emit_color="#ff7a1a"))
    f["emit_flicker"], f["phase"] = 0.5, 0.4
    lt = K.plight(kit, name + "_light", "POINT", (x, y, 1.3), "#ff8a30", 90.0, radius=0.3, volume=0.5)
    lt["emit_flicker"], lt["phase"] = 0.5, 0.4
