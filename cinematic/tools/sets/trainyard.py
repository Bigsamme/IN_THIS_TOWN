"""trainyard: a freight marshalling yard at dusk under mixed sodium and mercury floodlight. Five tracks on
ballast (individual sleepers, tie plates, rails) with a crossover set of points and a switch stand; strings of
freight wagons (ribbed boxcars with sliding doors, ladders, roof walks and reporting marks, a tank car with a
dome and hazard placard, a flatcar carrying a container); a signal gantry spanning the tracks with coloured
three-aspect heads (one blinking), dwarf signals; a riveted water tower on steel legs with a spout arm; the
switchman's brick hut with a lit window, a lamp over the door and a stovepipe; three lattice floodlight masts
(two sodium, one mercury); buffer stops, sleeper stacks, oil drums, cable troughs and puddles; a highway
overpass with its own lamps and a lit city skyline beyond. Ground z = 0, tracks along x.
"""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Matrix, Vector  # noqa: E402

D2R = math.pi / 180.0
TRACKS = (-8.0, -4.0, 0.0, 4.0, 8.0)
RAIL_Z = 0.32


def build(kit, K):
    rng = kit.rng
    kit.water_z = 0.0
    B = K.Batch(kit)
    ballast = kit.wet(KB.mat(kit, "ty_ballast", "#3a3834", 0.9, kind="cobble", tile=12.0, bump=0.7, rand_tint=0.2, grime=0.7,
                             macro=0.8), 0.45, 0.4, 0.5)
    sleeper_m = KB.mat(kit, "ty_sleeper", "#3e3328", 0.9, kind="wood", tile=0.5, bump=0.5, rand_tint=0.5, grime=0.8)
    rail_m = KB.mat(kit, "ty_rail", "#5a4c40", 0.45, kind="rust", tile=0.4, metallic=0.7, wear=0.7)
    steel = KB.mat(kit, "ty_steel", "#3a3c3e", 0.5, kind="rust", tile=0.5, metallic=0.6, wear=0.5, rand_tint=0.2)
    # ---------------------------------------------------------------------------------------- ground
    gb = K.new_bm()
    K.bm_box(gb, (0.0, 0.0, -0.25), (100.0, 50.0, 0.5))
    kit.obj("ty_ground", gb, [ballast], col="WALK")
    dirt = KB.mat(kit, "ty_dirt", "#3e3a30", 0.95, kind="stone", tile=0.5, macro=0.9, moss=0.5, moss_top=0.4,
                  moss_color="#2f3a20")
    KB.grid(kit, K, "ty_terrain", 41, 31, lambda i, j: (-120 + 6 * i, -90 + 6 * j,
                                                         _terrain(-120 + 6 * i, -90 + 6 * j)), [dirt], col="DRESSING")
    # ---------------------------------------------------------------------------------------- tracks
    for k, y in enumerate(TRACKS):
        track(kit, K, "ty_track_%d" % k, -48.0, 48.0, y, sleeper_m, rail_m, rng,
              gap=(-1.5, 4.0) if y == 0.0 else None)
    crossover(kit, K, "ty_points", (-24.0, 0.0), (-12.0, 4.0), sleeper_m, rail_m, steel, rng)
    # ---------------------------------------------------------------------------------------- rolling stock
    pal = ["#7a2a1e", "#2a4a6a", "#6a5a2a", "#3a4a3a", "#5a2a3a"]
    for k, (x, y, c) in enumerate(((-34.0, 4.0, 0), (-20.5, 4.0, 1), (16.0, 4.0, 2), (29.5, 4.0, 3), (-30.0, 8.0, 4),
                                   (24.0, -8.0, 0), (-36.0, -4.0, 2))):
        boxcar(kit, K, "ty_boxcar_%d" % k, x, y, pal[c], rng, marks="TCX %d" % (40417 + 131 * k))
    tank_car(kit, K, "ty_tanker", 17.0, -4.0, rng)
    flatcar(kit, K, "ty_flatcar", -42.0, -8.0, rng)
    for k, (x, y) in enumerate(((47.0, 8.0), (47.0, -8.0), (-47.0, 0.0))):
        buffer_stop(kit, K, "ty_buffer_%d" % k, x, y, steel)
    # ---------------------------------------------------------------------------------------- structures
    gantry(kit, K, B, "ty_gantry", 22.0, steel)
    water_tower(kit, K, "ty_water_tower", -28.0, 14.5, steel)
    with KB.Offset(kit, K, (-7.0, 13.0, 0.0)) as B2:
        hut(kit, K, B2, steel)
    for k, (x, y, kind) in enumerate(((-15.0, -13.0, "sodium"), (8.0, 13.0, "sodium"), (32.0, -13.0, "mercury"))):
        mast(kit, K, "ty_mast_%d" % k, x, y, kind, steel, aim=(2.0 - x, 0.0 - y))
    overpass(kit, K, B, steel, rng)
    skyline(kit, K, B, rng)
    # ---------------------------------------------------------------------------------------- dressing
    sb = K.new_bm()
    for k, (x, y) in enumerate(((-4.0, -12.5), (14.0, 12.0))):
        for j in range(5):
            for i in range(6 - j % 2):
                K.bm_box(sb, (x + (i - 2.5) * 0.3 + 0.15 * (j % 2), y, 0.13 + 0.26 * j), (0.26, 2.6, 0.24), rand=rng.random())
    kit.obj("ty_sleeper_stacks", sb, [sleeper_m], col="DRESSING", bevel=0.01)
    db = K.new_bm()
    for k, (x, y) in enumerate(((-9.5, 11.5), (-9.0, 12.1), (5.0, -12.0), (5.6, -12.4), (5.3, -11.4))):
        r = rng.random()
        K.bm_cyl(db, (x, y, 0.0), 0.3, 0.9, 14, rand=r)
        for z in (0.3, 0.6):
            K.bm_cyl(db, (x, y, z), 0.315, 0.04, 14, mi=1, rand=r)
    kit.obj("ty_drums", db, [KB.mat(kit, "ty_drum", "#2a4a6a", 0.5, kind="rust", tile=0.4, wear=0.6,
                                    palette=["#2a4a6a", "#8a2a1a", "#3a5a2a", "#6a6a6a"]), steel], col="DRESSING")
    cb = K.new_bm()                                                       # cable troughs along the cess
    for y in (-11.0, 11.0):
        x = -46.0
        while x < 46.0:
            K.bm_box(cb, (x + 0.95, y, 0.1), (1.9, 0.4, 0.2), rand=rng.random())
            x += 2.0
    kit.obj("ty_troughs", cb, [KB.mat(kit, "ty_concrete", "#6a6862", 0.85, kind="stone", tile=0.4, grime=0.8, rand_tint=0.3)],
            col="DRESSING", bevel=0.01)
    for k, (x, y) in enumerate(((-9.0, 2.0), (6.0, -2.0), (-26.0, 6.0))):  # dwarf signals
        dw = K.new_bm()
        K.bm_box(dw, (x, y, 0.35), (0.35, 0.3, 0.7))
        kit.obj("ty_dwarf_%d" % k, dw, [steel], col="DRESSING")
        lb = K.new_bm()
        K.bm_cyl(lb, (0, 0, 0), 0.06, 0.03, 10)
        o = K.glow_obj(kit, "ty_dwarf_lamp_%d" % k, lb, kit.mat("kb_sig_white", "#fffbe8", 0.3, emit=10.0,
                                                                  emit_color="#fff6d8"))
        o.location = (x, y - 0.16, 0.5)
        o.rotation_euler = (math.pi / 2, 0.0, 0.0)
    for k, (c, s, d) in enumerate((((0.0, 0.0, 0.8), (90.0, 30.0, 1.6), 0.05), ((0.0, 40.0, 8.0), (180.0, 40.0, 16.0), 0.02),
                                   ((-7.0, 14.0, 4.0), (6.0, 6.0, 4.0), 0.12))):
        K.fog_bank(kit, "ty_haze_%d" % k, c, s, density=d, drift=1.0 + 1.5 * k)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("between_tracks", (-8.2, -2.0, 0.0), 60.0)
    kit.spawn("hut_door", (-7.0, 11.6, 0.0), 180.0)
    kit.spawn("cess_south", (2.0, -10.6, 0.0), 0.0)
    kit.spawn("gantry_foot", (20.0, -10.4, 0.0), 300.0)
    kit.spawn("track_west", (-14.0, 2.0, 0.0), 90.0)
    kit.waypoint("crane_yard", (-30.0, -24.0, 15.0), (2.0, 0.0, 1.5), 24)
    kit.waypoint("cess_glide", (-22.0, -10.5, 1.7), (2.0, 0.0, 1.8), 26)
    kit.waypoint("cess_glide_end", (-12.0, -10.0, 1.6), (1.0, 0.0, 2.0), 26)
    kit.waypoint("ots_tracks", (-10.6, -4.2, 1.75), (0.0, 0.5, 2.0), 22)
    kit.waypoint("low_tracks", (-9.0, -1.0, 0.3), (0.0, 0.0, 2.0), 18)
    kit.waypoint("reveal_hut", (-8.5, 10.0, 2.6), (0.5, 0.0, 1.5), 24)
    K.audit(kit, [("crawler zone", (-6.5, -2.8, 0.4), (8.0, 2.8, 7.0), "SOLID")],
            sights=[("ots -> crawler", kit.waypoints["ots_tracks"]["pos"], (1.0, 0.0, 1.5)),
                    ("hut -> crawler", kit.waypoints["reveal_hut"]["pos"], (1.0, 0.0, 1.5))])
    return {"name": "Freight yard at dusk", "recommended_lighting": "twilight_dusk"}


def _terrain(x, y):
    r = max(abs(x) / 50.0, abs(y) / 25.0)
    return -0.2 + (0.0 if r < 1.0 else 2.5 * (r - 1.0) ** 1.3) + 0.6 * KB.fbm(x * 0.04, y * 0.04, 5.0) * min(1.0, max(0.0, r - 0.9))


def track(kit, K, name, x0, x1, y, sleeper_m, rail_m, rng, gap=None):
    sb = K.new_bm()
    rb = K.new_bm()
    x = x0
    while x < x1:
        if not (gap and gap[0] - 2.5 < x < gap[1] + 2.5):
            K.bm_box(sb, (x + rng.uniform(-0.03, 0.03), y + rng.uniform(-0.05, 0.05), 0.08), (0.24, 2.6, 0.16), rand=rng.random(),
                     rot_z=rng.uniform(-0.03, 0.03))
            for sy in (-0.72, 0.72):
                K.bm_box(rb, (x, y + sy, 0.18), (0.18, 0.34, 0.03), mi=0)
        x += 0.62
    segs = [(x0, x1)] if not gap else [(x0, gap[0] - 2.5), (gap[1] + 2.5, x1)]
    for a, b in segs:
        for sy in (-0.72, 0.72):
            K.bm_box(rb, ((a + b) / 2, y + sy, 0.25), (b - a, 0.07, 0.04), mi=0)       # foot
            K.bm_box(rb, ((a + b) / 2, y + sy, RAIL_Z - 0.03), (b - a, 0.025, 0.1), mi=0)  # web
            K.bm_box(rb, ((a + b) / 2, y + sy, RAIL_Z + 0.02), (b - a, 0.07, 0.04), mi=1)  # head (polished)
    if gap:                                                               # torn rails where the ground broke
        for sy in (-0.72, 0.72):
            K.bm_beam(rb, (gap[0] - 2.5, y + sy, RAIL_Z), (gap[0] - 1.2, y + sy * 1.6, -0.4), 0.07, 0.12, mi=0)
            K.bm_beam(rb, (gap[1] + 2.5, y + sy, RAIL_Z), (gap[1] + 1.3, y + sy * 0.6, 0.9), 0.07, 0.12, mi=0)
    kit.obj(name + "_sleepers", sb, [sleeper_m], col="DRESSING", bevel=0.008)
    kit.obj(name + "_rails", rb, [rail_m, KB.mat(kit, "ty_railhead", "#9a9892", 0.25, metallic=0.9)], col="DRESSING")
    bb = K.new_bm()
    K.bm_poly_slab(bb, [(x0, y - 2.0, -0.02), (x1, y - 2.0, -0.02), (x1, y - 1.4, 0.12), (x0, y - 1.4, 0.12)], 0.1)
    K.bm_poly_slab(bb, [(x0, y + 1.4, 0.12), (x1, y + 1.4, 0.12), (x1, y + 2.0, -0.02), (x0, y + 2.0, -0.02)], 0.1)
    K.bm_box(bb, ((x0 + x1) / 2, y, 0.06), (x1 - x0, 2.8, 0.12))
    kit.obj(name + "_bed", bb, [KB.mat(kit, "ty_ballast_bed", "#45413b", 0.9, kind="cobble", tile=14.0, bump=0.8, rand_tint=0.2)],
            col="DRESSING")


def crossover(kit, K, name, a, b, sleeper_m, rail_m, steel, rng):
    A, Bv = Vector(a), Vector(b)
    d = Bv - A
    L = d.length
    u = d / L
    nrm = Vector((-u.y, u.x))
    sb, rb = K.new_bm(), K.new_bm()
    s = 0.0
    while s < L:
        p = A + u * s
        K.bm_box(sb, (p.x, p.y, 0.1), (0.24, 2.6, 0.16), rot_z=math.atan2(u.y, u.x), rand=rng.random())
        s += 0.62
    for sy in (-0.72, 0.72):
        K.bm_beam(rb, (A.x + nrm.x * sy, A.y + nrm.y * sy, RAIL_Z), (Bv.x + nrm.x * sy, Bv.y + nrm.y * sy, RAIL_Z), 0.07, 0.12)
    kit.obj(name + "_sleepers", sb, [sleeper_m], col="DRESSING")
    kit.obj(name + "_rails", rb, [rail_m], col="DRESSING")
    st = K.new_bm()                                                       # switch stand with a target lamp
    x, y = A.x + 2.5, A.y - 1.9
    K.bm_box(st, (x, y, 0.4), (0.4, 0.4, 0.8))
    K.bm_rod(st, (x, y, 0.8), (x, y, 1.9), 0.04, 6)
    K.bm_beam(st, (x, y, 0.85), (x + 0.6, y, 1.2), 0.05, 0.05)
    K.bm_box(st, (x, y, 2.05), (0.35, 0.08, 0.35), mi=1)
    kit.obj(name + "_stand", st, [steel, KB.mat(kit, "ty_target_red", "#a8201c", 0.5)], col="DRESSING")
    lb = K.new_bm()
    K.bm_cyl(lb, (0, 0, 0), 0.08, 0.05, 10)
    o = K.glow_obj(kit, name + "_lamp", lb, kit.mat("kb_sig_amber", "#ffc040", 0.3, emit=12.0, emit_color="#ffa020"))
    o.location = (x, y - 0.06, 2.3)
    o.rotation_euler = (math.pi / 2, 0.0, 0.0)


def _bogie(bm, K, x, y, mi):
    K.bm_box(bm, (x, y, 0.62), (2.4, 2.0, 0.3), mi=mi)
    for dx in (-0.85, 0.85):
        for sy in (-0.72, 0.72):
            vs = K.bm_cyl(bm, (0, 0, -0.06), 0.42, 0.12, 16, mi=mi)
            KB.xform(bm, vs, KB.M_at(x + dx, y + sy, 0.5) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    for sy in (-1.0, 1.0):
        K.bm_box(bm, (x, y + sy, 0.62), (1.9, 0.12, 0.5), mi=mi)


def boxcar(kit, K, name, x, y, color, rng, marks="TCX 40417"):
    body = KB.mat(kit, "ty_box_" + color.strip("#"), color, 0.6, kind="rust", tile=0.5, metallic=0.3, wear=0.75,
                  rand_tint=0.2, streaks=0.6, streak_period=1.2, streak_color="#2a1a12")
    steel = KB.mat(kit, "ty_steel", "#3a3c3e", 0.5, kind="rust", tile=0.5, metallic=0.6, wear=0.5, rand_tint=0.2)
    L, W, H = 12.5, 2.9, 3.2
    z0 = 1.1
    bm = K.new_bm()
    K.bm_box(bm, (x, y, z0 + H / 2), (L, W, H), mi=0, rand=rng.random())
    for k in range(int(L / 0.9)):                                         # ribs
        xx = x - L / 2 + 0.45 + k * 0.9
        for sy in (-1, 1):
            K.bm_box(bm, (xx, y + sy * (W / 2 + 0.04), z0 + H / 2), (0.1, 0.08, H - 0.1), mi=0)
    for sy in (-1, 1):                                                    # sliding doors + tracks
        K.bm_box(bm, (x + 1.0, y + sy * (W / 2 + 0.12), z0 + H / 2 - 0.05), (3.0, 0.06, H - 0.3), mi=0)
        K.bm_box(bm, (x + 1.0, y + sy * (W / 2 + 0.16), z0 + H - 0.12), (6.2, 0.08, 0.1), mi=1)
        K.bm_box(bm, (x + 1.0, y + sy * (W / 2 + 0.16), z0 + 0.12), (6.2, 0.08, 0.1), mi=1)
        for k in range(7):                                                # ladder at one end
            K.bm_rod(bm, (x - L / 2 + 0.3, y + sy * (W / 2 + 0.12), z0 + 0.3 + 0.4 * k),
                     (x - L / 2 + 0.8, y + sy * (W / 2 + 0.12), z0 + 0.3 + 0.4 * k), 0.02, 4, mi=1)
    K.bm_box(bm, (x, y, z0 + H + 0.08), (L - 0.4, 0.6, 0.06), mi=1)       # roof walk
    K.bm_box(bm, (x, y, z0 - 0.12), (L, W - 0.4, 0.24), mi=1)            # underframe
    for sx in (-1, 1):
        K.bm_box(bm, (x + sx * (L / 2 + 0.35), y, z0 + 0.0), (0.7, 0.3, 0.3), mi=1)    # couplers
        _bogie(bm, K, x + sx * (L / 2 - 2.0), y, 1)
    kit.obj(name, bm, [body, steel], col="SOLID", bevel=0.01)
    for sy, yaw in ((-1, 0.0), (1, 180.0)):
        K.sign_text(kit, "%s_marks_%d" % (name, sy > 0), marks, (x - 3.6, y + sy * (W / 2 + 0.1), z0 + H - 0.6), yaw, 0.32,
                    KB.mat(kit, "ty_stencil", "#e8e2d2", 0.7), fit=2.8)


def tank_car(kit, K, name, x, y, rng):
    tank = KB.mat(kit, "ty_tank", "#1e1e20", 0.45, kind="rust", tile=0.5, metallic=0.4, wear=0.4, streaks=0.7,
                  streak_period=1.0, streak_color="#3a2a1a")
    steel = KB.mat(kit, "ty_steel", "#3a3c3e", 0.5, kind="rust", tile=0.5, metallic=0.6, wear=0.5, rand_tint=0.2)
    bm = K.new_bm()
    L, R = 11.0, 1.45
    vs = K.bm_cyl(bm, (0, 0, -L / 2), R, L, 24, mi=0)
    KB.xform(bm, vs, KB.M_at(x, y, 1.2 + R) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    for sx in (-1, 1):                                                    # dished heads
        K.bm_ball(bm, (x + sx * L / 2, y, 1.2 + R), R, 20, 10, mi=0, scale=(0.35, 1.0, 1.0))
    K.bm_cyl(bm, (x, y, 1.2 + 2 * R - 0.1), 0.55, 0.5, 16, mi=0)         # dome
    K.bm_box(bm, (x, y, 1.2 + 2 * R + 0.42), (1.6, 1.4, 0.05), mi=1)     # platform
    for z in (0.5, 0.9):
        for sy in (-0.7, 0.7):
            K.bm_rod(bm, (x - 0.8, y + sy, 1.2 + 2 * R + 0.42 + z), (x + 0.8, y + sy, 1.2 + 2 * R + 0.42 + z), 0.02, 4, mi=1)
    for sx in (-1, 1):
        _bogie(bm, K, x + sx * (L / 2 - 1.8), y, 1)
    K.bm_box(bm, (x, y, 1.0), (L, 1.0, 0.3), mi=1)
    kit.obj(name, bm, [tank, steel], col="SOLID", bevel=0.01)
    pb = K.new_bm()
    pb_vs = K.bm_box(pb, (0, 0, 0), (0.7, 0.03, 0.7))
    KB.xform(pb, pb_vs, Matrix.Rotation(math.pi / 4, 4, "Y"))
    o = kit.obj(name + "_placard", pb, [KB.mat(kit, "ty_placard", "#e8a020", 0.5)], col="DRESSING")
    o.location = (x + 2.0, y - R - 0.03, 1.2 + R)
    K.sign_text(kit, name + "_un", "1203", (x + 2.0, y - R - 0.06, 1.2 + R), 0.0, 0.2, KB.mat(kit, "ty_ink", "#111111", 0.6),
                fit=0.5)


def flatcar(kit, K, name, x, y, rng):
    steel = KB.mat(kit, "ty_steel", "#3a3c3e", 0.5, kind="rust", tile=0.5, metallic=0.6, wear=0.5, rand_tint=0.2)
    cont = KB.mat(kit, "ty_container", "#2a5a8a", 0.55, kind="corrugated", tile=0.6, wear=0.6, rand_tint=0.2)
    bm = K.new_bm()
    K.bm_box(bm, (x, y, 1.1), (13.0, 2.8, 0.3), mi=0)
    for sx in (-1, 1):
        _bogie(bm, K, x + sx * 4.5, y, 0)
    K.bm_box(bm, (x, y, 1.25 + 1.3), (12.0, 2.44, 2.6), mi=1)
    for sx in (-1, 1):
        for k in range(4):
            K.bm_rod(bm, (x + sx * 6.03, y - 0.9 + 0.6 * k, 1.4), (x + sx * 6.03, y - 0.9 + 0.6 * k, 3.7), 0.03, 4, mi=0)
    kit.obj(name, bm, [steel, cont], col="SOLID", bevel=0.01)


def buffer_stop(kit, K, name, x, y, steel):
    bm = K.new_bm()
    s = 1 if x > 0 else -1
    K.bm_box(bm, (x, y, 0.75), (0.4, 2.6, 0.5), mi=1)
    for sy in (-0.72, 0.72):
        K.bm_beam(bm, (x, y + sy, 0.9), (x + s * 2.0, y + sy, 0.3), 0.2, 0.2, mi=0)
        K.bm_cyl(bm, (x - s * 0.25, y + sy, 0.75), 0.18, 0.1, 12, mi=0)
    kit.obj(name, bm, [steel, KB.mat(kit, "ty_hazard", "#d8b020", 0.6, kind="painted_wood", wear=0.7)], col="DRESSING")


def gantry(kit, K, B, name, x, steel):
    """A lattice signal gantry over the tracks with a three-aspect head above each line."""
    bm = K.new_bm()
    H = 6.5
    for y in (-10.5, 10.5):
        for dx in (-0.4, 0.4):
            for dy in (-0.4, 0.4):
                K.bm_box(bm, (x + dx, y + dy, H / 2), (0.1, 0.1, H))
        for k in range(8):
            z = 0.4 + k * 0.8
            K.bm_beam(bm, (x - 0.4, y - 0.4, z), (x + 0.4, y + 0.4, z + 0.8), 0.05, 0.05)
            K.bm_beam(bm, (x + 0.4, y - 0.4, z), (x - 0.4, y + 0.4, z + 0.8), 0.05, 0.05)
    for z in (H - 0.6, H):
        for dx in (-0.4, 0.4):
            K.bm_box(bm, (x + dx, 0.0, z), (0.1, 21.8, 0.1))
    y = -10.5
    while y < 10.5:
        K.bm_beam(bm, (x - 0.4, y, H - 0.6), (x - 0.4, y + 0.8, H), 0.05, 0.05)
        K.bm_beam(bm, (x + 0.4, y, H - 0.6), (x + 0.4, y + 0.8, H), 0.05, 0.05)
        y += 0.8
    K.bm_box(bm, (x - 0.5, 0.0, H + 0.05), (0.6, 21.0, 0.04), mi=1)       # walkway
    kit.obj(name, bm, [steel, KB.mat(kit, "ty_grating", "#2a2c2e", 0.6, kind="metal", metallic=0.6)], col="DRESSING")
    heads = K.new_bm()
    aspects = ("red", "green", "red", "amber", "green")
    cols = {"red": "#ff2a1a", "green": "#2aff8a", "amber": "#ffb020"}
    for k, ty in enumerate(TRACKS):
        K.bm_box(heads, (x - 0.55, ty, H - 1.4), (0.3, 0.6, 1.5))
        K.bm_box(heads, (x - 0.55, ty, H - 0.55), (0.1, 0.1, 0.4))
        for j, z in enumerate((H - 0.95, H - 1.4, H - 1.85)):
            vs = K.bm_cyl(heads, (0, 0, 0), 0.2, 0.25, 12)
            KB.xform(heads, vs, KB.M_at(x - 0.75, ty, z) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
        asp = aspects[k]
        z = {"red": H - 0.95, "amber": H - 1.4, "green": H - 1.85}[asp]
        lb = K.new_bm()
        vs = K.bm_cyl(lb, (0, 0, 0), 0.13, 0.04, 12)
        KB.xform(lb, vs, Matrix.Rotation(math.pi / 2, 4, "Y"))
        o = K.glow_obj(kit, "%s_lamp_%d" % (name, k), lb, kit.mat("kb_sig_%s" % asp + ("_b" if k == 3 else ""),
                                                                    cols[asp], 0.3, emit=26.0, emit_color=cols[asp]))
        o.location = (x - 0.89, ty, z)
        if k == 3:
            o["blink"] = 1.2
        K.plight(kit, "%s_glow_%d" % (name, k), "POINT", (x - 1.3, ty, z), cols[asp], 8.0, radius=0.1, volume=0.6, keep=True)
    kit.obj(name + "_heads", heads, [KB.mat(kit, "ty_sig_black", "#111214", 0.5)], col="DRESSING", bevel=0.005)


def water_tower(kit, K, name, x, y, steel):
    wood = KB.mat(kit, "ty_staves", "#5a4632", 0.85, kind="wood", tile=0.5, rand_tint=0.4, streaks=0.8, streak_period=1.0,
                  moss=0.4, moss_top=0.3)
    bm = K.new_bm()
    for a in range(4):
        aa = math.pi / 4 + a * math.pi / 2
        K.bm_beam(bm, (x + 3.0 * math.cos(aa), y + 3.0 * math.sin(aa), 0.0), (x + 2.2 * math.cos(aa), y + 2.2 * math.sin(aa), 8.0),
                  0.25, 0.25, mi=1)
    for z in (2.7, 5.4):
        for a in range(4):
            a0, a1 = math.pi / 4 + a * math.pi / 2, math.pi / 4 + (a + 1) * math.pi / 2
            r = 3.0 - 0.8 * z / 8.0
            K.bm_beam(bm, (x + r * math.cos(a0), y + r * math.sin(a0), z), (x + r * math.cos(a1), y + r * math.sin(a1), z), 0.1, 0.1,
                      mi=1)
    K.bm_cyl(bm, (x, y, 8.0), 3.2, 0.25, 24, mi=1)
    n = 40
    for k in range(n):                                                    # staves
        a = 2 * math.pi * k / n
        vs = K.bm_box(bm, (0, 0, 0), (0.48, 0.08, 4.0), mi=0, rand=kit.rng.random())
        KB.xform(bm, vs, KB.M_at(x + 3.0 * math.cos(a), y + 3.0 * math.sin(a), 10.25, a / D2R + 90.0))
    for z in (8.8, 9.7, 10.6, 11.5):
        K.bm_cyl(bm, (x, y, z), 3.07, 0.06, 32, mi=1)
    K.bm_cyl(bm, (x, y, 12.25), 3.3, 1.3, 16, mi=0, r2=0.2)
    K.bm_beam(bm, (x + 2.9, y - 1.0, 9.0), (x + 6.0, y - 3.0, 7.5), 0.35, 0.35, mi=1)   # spout arm
    for k in range(26):
        K.bm_rod(bm, (x + 2.4, y - 2.3, 0.3 + k * 0.4), (x + 2.9, y - 2.0, 0.3 + k * 0.4), 0.02, 4, mi=1)
    kit.obj(name, bm, [wood, steel], col="DRESSING", bevel=0.01)
    base = K.new_bm()
    K.bm_box(base, (x, y, 0.2), (6.6, 6.6, 0.4))
    kit.obj(name + "_base", base, [KB.mat(kit, "ty_concrete", "#6a6862", 0.85, kind="stone", tile=0.4)], col="SOLID")


def hut(kit, K, B, steel):
    """The switchman's hut in its frame (front facing -y at y = 0): brick, a lit window with blinds, a flickering
    one, a door with a caged lamp, a stovepipe, a YARD OFFICE board and a bench."""
    rng = kit.rng
    brick = KB.mat(kit, "ty_brick", "#6a3426", 0.85, kind="brick", tile=1.4, bump=0.6, rand_tint=0.25, grime=0.8, streaks=0.5)
    trim = KB.mat(kit, "ty_trim", "#c9c0a8", 0.6, kind="painted_wood", tile=0.5, wear=0.6)
    glass = KB.mat(kit, "ty_glass", "#101214", 0.08)
    door = KB.mat(kit, "ty_door", "#2a4a3a", 0.6, kind="painted_wood", tile=0.5, wear=0.7)
    roof = KB.mat(kit, "ty_felt", "#2a2a2c", 0.8, kind="tiles", tile=0.8, moss=0.4, moss_top=0.3)
    W, D, H = 5.0, 3.6, 2.9
    bm = K.new_bm()
    K.bm_box(bm, (0, D / 2, H / 2), (W, D, H))
    K.bm_box(bm, (0, D / 2, H + 0.12), (W + 0.5, D + 0.5, 0.24), mi=4)
    K.bm_box(bm, (0, -0.05, H - 0.05), (W + 0.1, 0.12, 0.2), mi=1)
    K.window(kit, B, bm, -1.3, 0.0, 1.55, w=1.2, h=1.1, style="blinds", mi_trim=1, mi_glass=2)
    K.window(kit, B, bm, 1.7, 0.0, 1.55, w=0.7, h=0.9, style="flicker", mi_trim=1, mi_glass=2, tag="ty_hut")
    K.bm_box(bm, (0.4, -0.02, 1.0), (0.9, 0.06, 2.0), mi=3)
    K.bm_cyl(bm, (1.6, D - 0.6, H + 0.2), 0.12, 1.6, 10, mi=5)
    K.bm_cyl(bm, (1.6, D - 0.6, H + 1.8), 0.2, 0.15, 10, mi=5, r2=0.05)
    kit.obj("ty_hut", bm, [brick, trim, glass, door, roof, steel], col="SOLID", bevel=0.006)
    K.plight(kit, "ty_hut_room", "POINT", (-1.2, 1.4, 1.8), "#ffb050", 45.0, radius=0.3, volume=0.0, shadow=False)
    KB.lantern_hang(kit, K, "ty_hut_lamp", (1.15, -0.45, 2.55), energy=24.0, sway=4.0, chain=0.15)
    sb = K.new_bm()
    K.bm_box(sb, (-1.0, -0.12, H - 0.42), (2.4, 0.05, 0.4), rand=0.3)
    kit.obj("ty_hut_board", sb, [KB.mat(kit, "ty_board", "#1a2a4a", 0.6, kind="painted_wood", wear=0.6)], col="DRESSING")
    K.sign_text(kit, "ty_hut_board_txt", "YARD OFFICE", (-1.0, -0.16, H - 0.42), 0.0, 0.2,
                KB.mat(kit, "ty_letters", "#e8e2d2", 0.6), fit=2.1)
    K.bench(kit, "ty_hut_bench", -1.4, -0.7, yaw=0.0, L=1.6, col="DRESSING")
    K.gutter(bm := K.new_bm(), -W / 2 - 0.25, W / 2 + 0.25, -0.3, H + 0.02, 0)
    K.downpipe(bm, W / 2 + 0.15, -0.3, -0.05, H, 0)
    kit.obj("ty_hut_gutter", bm, [steel], col="DRESSING")


def mast(kit, K, name, x, y, kind, steel, aim=(0.0, 1.0)):
    """A lattice floodlight mast: tapering 4-leg tower, ladder, a platform with four lamp heads."""
    H = 17.0
    bm = K.new_bm()
    for (dx, dy) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        K.bm_beam(bm, (x + dx * 0.9, y + dy * 0.9, 0.0), (x + dx * 0.35, y + dy * 0.35, H), 0.1, 0.1)
    for k in range(17):
        z0, z1 = k, k + 1
        r0, r1 = 0.9 - 0.55 * z0 / H, 0.9 - 0.55 * z1 / H
        for (a, b) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            K.bm_beam(bm, (x + a[0] * r0, y + a[1] * r0, z0), (x + b[0] * r1, y + b[1] * r1, z1), 0.04, 0.04)
    K.bm_box(bm, (x, y, H + 0.05), (2.4, 2.4, 0.1))
    for k in range(4):
        K.bm_rod(bm, (x - 1.2 + 0.8 * k, y - 1.2, H), (x - 1.2 + 0.8 * k, y - 1.2, H + 1.0), 0.02, 4)
    kit.obj(name, bm, [steel], col="DRESSING")
    fwd = Vector((aim[0], aim[1], 0.0)).normalized()
    yaw = math.atan2(-fwd.x, fwd.y)
    col = "#ffa040" if kind == "sodium" else "#c8e6ff"
    lens = kit.mat("kb_lens_" + kind, "#fff0d0", 0.3, emit=18.0, emit_color=col)
    hb, gb = K.new_bm(), K.new_bm()
    side = Vector((fwd.y, -fwd.x, 0.0))
    for k in range(4):
        c = Vector((x, y, H + 0.9)) + side * (-0.9 + 0.6 * k) + fwd * 1.0
        K.bm_box(hb, tuple(c), (0.5, 0.5, 0.35), rot_z=yaw)
        K.bm_box(gb, tuple(c + fwd * 0.27 - Vector((0, 0, 0.05))), (0.42, 0.04, 0.26), rot_z=yaw)
    kit.obj(name + "_heads", hb, [steel], col="DRESSING")
    K.glow_obj(kit, name + "_lenses", gb, lens)
    d = Vector((aim[0], aim[1], 0.0))
    dist = d.length
    pitch = math.atan2(H, dist)
    lt = K.plight(kit, name + "_flood", "SPOT", (x + fwd.x * 1.3, y + fwd.y * 1.3, H + 0.8), col, 9000.0, radius=0.4,
                  volume=0.5, keep=True, rot=(math.pi / 2 - pitch, 0.0, math.atan2(-d.x, d.y)), spot=(75.0, 0.5))
    return lt


def overpass(kit, K, B, steel, rng):
    """A concrete highway overpass crossing the far end of the yard, piers, parapet and its own sodium lamps."""
    conc = KB.mat(kit, "ty_overpass", "#7a766e", 0.85, kind="stone", tile=0.3, grime=0.9, streaks=0.8, streak_period=0.8,
                  rand_tint=0.2)
    bm = K.new_bm()
    yo = 30.0
    K.bm_box(bm, (0.0, yo, 9.0), (160.0, 12.0, 1.2))
    for sy in (-1, 1):
        K.bm_box(bm, (0.0, yo + sy * 5.9, 10.1), (160.0, 0.3, 1.0))
    for x in range(-70, 71, 20):
        K.bm_box(bm, (x, yo, 4.2), (1.6, 6.0, 8.4))
        K.bm_box(bm, (x, yo, 8.2), (2.2, 10.0, 0.6))
    kit.obj("ty_overpass", bm, [conc], col="DRESSING", bevel=0.02)
    for k, x in enumerate(range(-60, 61, 15)):
        lb = K.new_bm()
        K.bm_rod(lb, (x, yo - 5.6, 10.6), (x, yo - 5.6, 15.0), 0.08, 6)
        K.bm_beam(lb, (x, yo - 5.6, 15.0), (x, yo - 4.0, 15.0), 0.08, 0.08)
        kit.obj("ty_overpass_pole_%d" % k, lb, [steel], col="DRESSING")
        gb = K.new_bm()
        K.bm_box(gb, (x, yo - 4.0, 14.88), (0.3, 0.6, 0.12))
        K.glow_obj(kit, "ty_overpass_lamp_%d" % k, gb, kit.mat("kb_lens_sodium", "#fff0d0", 0.3, emit=18.0, emit_color="#ffa040"))
        if k % 3 == 1:
            K.plight(kit, "ty_overpass_light_%d" % k, "POINT", (x, yo - 4.0, 14.5), "#ffa040", 300.0, radius=0.2, volume=0.4,
                     keep=True)


def skyline(kit, K, B, rng):
    bm = K.new_bm()
    lights = []
    x = -110.0
    while x < 110.0:
        w = rng.uniform(6, 14)
        h = rng.uniform(10, 38)
        yb = rng.uniform(55, 75)
        K.bm_box(bm, (x + w / 2, yb, h / 2), (w - 0.5, 10.0, h), rand=rng.random())
        for k in range(rng.randint(2, 7)):
            lights.append((x + rng.uniform(1, w - 1), yb - 5.05, rng.uniform(3, h - 1)))
        x += w + rng.uniform(0.5, 4.0)
    kit.obj("ty_skyline", bm, [KB.mat(kit, "ty_city", "#1c1e24", 0.9, kind="brick", tile=0.3, rand_tint=0.3)], col="DRESSING")
    KB.far_lights(kit, K, B, lights, K.fgm(kit, "far_window"), r=0.4)
