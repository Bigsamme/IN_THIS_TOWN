"""desert_gas_station: a lonely two-island filling station on a desert highway at dusk.

Ground z = 0, +y north. The two-lane highway runs east-west along y ~ 24 with telephone poles and sagging
lines on its far side. The forecourt (y -7..17) is cracked concrete with oil stains; over it a flat steel
canopy (x -9..9, y 1.5..10.5, roof top z 5.95: the creature's perch) lit underneath by rows of fluorescent
tubes, one of them failing. Two pump islands with old-style pumps, glowing price windows, hoses, a bin and a
squeegee bucket each. South of the canopy the store faces north: big windows onto lit drinks coolers, shelf
aisles and a counter, an OPEN sign, an ice chest, a propane cage and a payphone. A pole sign with a lit
brand panel and price board stands by the road, a dusty pickup is parked by the store, saguaros, barrel
cactus, creosote scrub and rocks dot the sand, and far to the south the mesas stand against the last orange
of the sky.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

CAN = (0.0, 6.0)            # canopy centre
CAN_W, CAN_D = 18.0, 9.0
CAN_LO, CAN_TOP = 5.0, 5.95
STORE_Y = -8.0              # store front line (faces +y)
ROAD_Y = 24.0


def _aim(src, dst):
    from mathutils import Vector
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


def T(x, y):
    """Flat pad round the station, low rolling sand beyond, rising slowly to the far ground."""
    pad = max(abs(x) - 16.0, 0.0) + max(-y - 20.0, 0.0) + max(y - 30.0, 0.0)
    b = 0.06 * math.sin(0.21 * x + 0.7) * math.sin(0.17 * y + 1.3) + 0.03 * math.sin(0.5 * x - 0.4 * y)
    k = min(1.0, pad / 8.0)
    return k * (b * 4.0 + 0.004 * pad * pad / (1.0 + 0.01 * pad))


def saguaro(K, bm, x, y, h, rng, mi=0):
    """A saguaro: a tapering ribbed trunk and 0-3 elbowed arms turning up."""
    z0 = T(x, y) - 0.2
    r = 0.22 + 0.03 * h
    K.bm_rod(bm, (x, y, z0), (x, y, z0 + h), r, 14, mi=mi, r2=r * 0.82)
    K.bm_ball(bm, (x, y, z0 + h), r * 0.82, 14, 6, mi=mi, scale=(1.0, 1.0, 0.8))
    for k in range(rng.choice((0, 1, 2, 2, 3))):
        a = rng.uniform(0, 2 * math.pi)
        zb = z0 + h * rng.uniform(0.35, 0.6)
        L = rng.uniform(0.5, 0.9)
        ex, ey = x + L * math.cos(a), y + L * math.sin(a)
        ar = r * rng.uniform(0.55, 0.7)
        K.bm_rod(bm, (x, y, zb), (ex, ey, zb + 0.25), ar, 12, mi=mi)
        K.bm_ball(bm, (ex, ey, zb + 0.25), ar, 12, 6, mi=mi)
        top = zb + 0.25 + rng.uniform(0.8, h * 0.45)
        K.bm_rod(bm, (ex, ey, zb + 0.25), (ex, ey, top), ar, 12, mi=mi, r2=ar * 0.85)
        K.bm_ball(bm, (ex, ey, top), ar * 0.85, 12, 6, mi=mi, scale=(1.0, 1.0, 0.8))


def scrub(K, bm, x, y, s, rng, mi=0):
    """A creosote / brittlebush clump: a low dome of small twiggy balls."""
    z = T(x, y)
    for k in range(int(6 + 8 * s)):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0.0, 0.55) * s
        rr = rng.uniform(0.12, 0.26) * s
        K.bm_ball(bm, (x + d * math.cos(a), y + d * math.sin(a), z + rr * 0.7 + rng.uniform(0, 0.25) * s), rr, 6, 4,
                  mi=mi, scale=(1.0, 1.0, rng.uniform(0.6, 1.0)))


def pump(kit, K, f, bm, gb, x, y, rng, n):
    """An old-style pump standing on an island (local frame f), faces local -y and +y (two sides)."""
    f.box(bm, (x, y, 0.95), (0.95, 0.62, 1.5), mi=0, rand=rng.random())             # body
    f.box(bm, (x, y, 1.82), (1.05, 0.7, 0.24), mi=1)                                # head cap
    f.box(bm, (x, y, 0.24), (1.05, 0.7, 0.2), mi=2)                                 # plinth
    for s in (-1, 1):
        f.box(bm, (x, y + s * 0.32, 1.35), (0.7, 0.03, 0.42), mi=3)                 # display bezel
        f.box(gb, (x, y + s * 0.335, 1.38), (0.6, 0.012, 0.16))                     # price window (glow)
        f.box(gb, (x - 0.28, y + s * 0.335, 1.2), (0.06, 0.012, 0.06))             # grade buttons
        f.box(gb, (x, y + s * 0.335, 1.2), (0.06, 0.012, 0.06))
        f.box(gb, (x + 0.28, y + s * 0.335, 1.2), (0.06, 0.012, 0.06))
        f.box(bm, (x, y + s * 0.32, 0.75), (0.6, 0.02, 0.3), mi=4)                 # brand plate
        f.box(bm, (x + 0.52 * s, y + s * 0.2, 0.95), (0.12, 0.16, 0.22), mi=3)     # nozzle holster
        f.rod(bm, (x + 0.52 * s, y + s * 0.26, 1.0), (x + 0.52 * s, y + s * 0.38, 0.8), 0.025, 6, mi=3)
    for s in (-1, 1):                                                               # hoses: loop down and up
        hx = x - 0.5 * s
        pts = [(hx, y + 0.25 * s, 1.6), (hx - 0.1 * s, y + 0.55 * s, 0.9), (hx - 0.05 * s, y + 0.5 * s, 0.35),
               (x + 0.52 * s, y + 0.38 * s, 0.8)]
        kit.rope("pump_hose_%d_%d" % (n, (s + 1) // 2), [f.p(p) for p in pts], 0.022,
                 kit.mats["c_hose"], col="DRESSING")


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -3.0                                  # dry set: no water objects
    # ------------------------------------------------------------------ ground, highway
    sand = kit.mat("c_desert_sand", "#a8835c", 0.95, kind="stone", tile=6.0, bump=0.3, rand_tint=0.2, grime=0.4,
                   macro=0.7)
    hard = kit.mat("c_desert_hardpan", "#8e6e4e", 0.95, kind="stone", tile=2.5, bump=0.5, grime=0.6, macro=0.5)
    xs = [-48.0 + 1.0 * i for i in range(97)]
    ys = [-34.0 + 1.0 * j for j in range(81)]
    KC.grid(kit, K, "ground_desert", xs, ys, T, [sand, hard], col="WALK",
            mi_f=lambda x, y, z: 1 if (math.sin(0.3 * x) * math.sin(0.25 * y) > 0.55) else 0)
    oxs = [-100.0 + 4.0 * i for i in range(51)]           # kept compact: the set's bounds size the dusk fog box,
    oys = [-80.0 + 4.0 * j for j in range(36)]             # and a huge box swallows the afterglow on the horizon

    def far(x, y):
        if abs(x) < 46 and -32 < y < 44:
            return T(x, y) - 0.4
        return T(x, y) + 1.5 * math.sin(0.05 * x) * math.sin(0.04 * y) - 0.3
    KC.grid(kit, K, "terrain_far", oxs, oys, far, [sand, hard], col="DRESSING",
            mi_f=lambda x, y, z: 1 if math.sin(0.05 * x + 0.04 * y) > 0.3 else 0)
    asphalt = kit.mat("c_hwy_asphalt", "#2c2a28", 0.8, kind="plaster", tile=1.5, bump=0.25, macro=0.8, grime=0.7,
                      rand_tint=0.2)
    rd = K.new_bm()
    K.bm_box(rd, (0.0, ROAD_Y, 0.03), (200.0, 8.4, 0.06))
    kit.obj("highway", rd, [asphalt], col="WALK")
    lines = B.bm("c_road_lines", [kit.mat("c_line_yellow", "#c89a2a", 0.6, grime=0.6),
                                  kit.mat("c_line_white", "#c8c2b4", 0.6, grime=0.6)])
    x = -100.0
    while x < 100.0:
        K.bm_box(lines, (x, ROAD_Y, 0.065), (3.0, 0.12, 0.01))
        x += 7.5
    for s in (-1, 1):
        K.bm_box(lines, (0.0, ROAD_Y + s * 3.9, 0.065), (200.0, 0.12, 0.01), mi=1)
    # ------------------------------------------------------------------ forecourt slab with joints, cracks, stains
    conc = kit.mat("c_forecourt", "#8a8680", 0.85, kind="plaster", tile=1.0, bump=0.3, macro=0.9, grime=0.9,
                   rand_tint=0.2, streaks=0.2)
    fc = K.new_bm()
    K.bm_poly_slab(fc, [(-16.0, -20.0, 0.06), (16.0, -20.0, 0.06), (16.0, 19.6, 0.06), (-16.0, 19.6, 0.06)], 0.1)
    kit.obj("forecourt", fc, [conc], col="WALK")
    jt = B.bm("c_slab_joints", [kit.mat("c_joint", "#2a2622", 0.9)])
    for k in range(9):
        K.bm_box(jt, (-16.0 + 4.0 * k, 0.0, 0.062), (0.05, 39.6, 0.01))
    for k in range(10):
        K.bm_box(jt, (0.0, -20.0 + 4.0 * k, 0.062), (32.0, 0.05, 0.01))
    for k in range(14):                                                         # cracks: jagged polylines
        px, py = rng.uniform(-15, 15), rng.uniform(-6, 18)
        a = rng.uniform(0, math.pi)
        for j in range(rng.randint(3, 6)):
            L = rng.uniform(0.3, 0.9)
            a += rng.uniform(-0.6, 0.6)
            qx, qy = px + L * math.cos(a), py + L * math.sin(a)
            K.bm_beam(jt, (px, py, 0.062), (qx, qy, 0.062), 0.025, 0.01)
            px, py = qx, qy
    st = B.bm("c_oil_stains", [kit.mat("c_oil", "#1c1a18", 0.25, rand_tint=0.4)], shadow=False)
    for (cx, cy) in ((-4.5, 4.0), (-4.5, 8.0), (4.5, 3.5), (4.5, 8.5), (-2.0, 6.0), (2.2, 5.0), (-11.0, -3.0)):
        for j in range(3):
            K.bm_cyl(st, (cx + rng.uniform(-0.6, 0.6), cy + rng.uniform(-0.8, 0.8), 0.061),
                     rng.uniform(0.25, 0.7), 0.004, 14, rand=rng.random())
    # ------------------------------------------------------------------ canopy
    white = kit.mat("c_canopy_white", "#d8d6d0", 0.5, kind="plaster", tile=1.0, grime=0.7, streaks=0.8,
                    streak_period=1.5, rand_tint=0.1)
    red = kit.mat("c_canopy_red", "#a8201c", 0.45, grime=0.5, streaks=0.5, rand_tint=0.1)
    steel = K.fgm(kit, "iron_dark")
    galv = kit.mat("c_ds_galv", "#9a9ea2", 0.4, kind="rust", tile=1.0, metallic=0.7, wear=0.35, rand_tint=0.3)
    cx, cy = CAN
    cd = K.new_bm()                                                             # the deck: one tight blocker
    K.bm_box(cd, (cx, cy, (CAN_LO + CAN_TOP) / 2), (CAN_W, CAN_D, CAN_TOP - CAN_LO))
    K.bm_box(cd, (cx, cy - CAN_D / 2 - 0.01, CAN_LO + 0.45), (CAN_W + 0.02, 0.04, 0.34), mi=1)    # red bands
    K.bm_box(cd, (cx, cy + CAN_D / 2 + 0.01, CAN_LO + 0.45), (CAN_W + 0.02, 0.04, 0.34), mi=1)
    for s in (-1, 1):
        K.bm_box(cd, (cx + s * (CAN_W / 2 + 0.01), cy, CAN_LO + 0.45), (0.04, CAN_D + 0.02, 0.34), mi=1)
    kit.obj("canopy_deck", cd, [white, red], col="SOLID", bevel=0.02)
    ct = K.new_bm()
    K.bm_box(ct, (cx, cy, CAN_TOP + 0.02), (CAN_W - 0.3, CAN_D - 0.3, 0.04))
    kit.obj("canopy_top", ct, [kit.mat("c_canopy_roof", "#5a5650", 0.8, kind="plaster", tile=1.5, grime=1.0,
                                       macro=0.8)], col="WALK")
    cu = B.bm("c_canopy_under", [kit.mat("c_canopy_soffit", "#b8b6b0", 0.6, kind="corrugated", tile=0.6,
                                         metallic=0.3, wear=0.2), steel])
    K.bm_box(cu, (cx, cy, CAN_LO - 0.02), (CAN_W - 0.2, CAN_D - 0.2, 0.04))    # soffit panels
    for k in range(7):
        K.bm_box(cu, (cx - 7.5 + 2.5 * k, cy, CAN_LO - 0.12), (0.12, CAN_D - 0.4, 0.18), mi=1)
    for k, (dx, dy) in enumerate(((-4.5, -1.6), (-4.5, 1.6), (4.5, -1.6), (4.5, 1.6))):
        pb = K.new_bm()
        K.bm_box(pb, (cx + dx, cy + dy, CAN_LO / 2), (0.42, 0.42, CAN_LO))
        K.bm_box(pb, (cx + dx, cy + dy, 0.5), (0.56, 0.56, 1.0), mi=1)          # red-painted bollard collar
        K.bm_box(pb, (cx + dx, cy + dy, 1.02), (0.6, 0.6, 0.06), mi=2)
        kit.obj("canopy_column_%d" % k, pb, [white, red, steel], col="SOLID", bevel=0.02)
    # fascia brand lettering front and back, the brand stripe glowing faintly from within
    letter = kit.mat("c_brand_letters", "#fff4e0", 0.3, emit=4.5, emit_color="#ffe8c0")
    for s, yaw in ((-1, 0.0), (1, 180.0)):
        K.sign_text(kit, "canopy_brand_%d" % ((s + 1) // 2), "MESA FUEL", (cx - 4.6, cy + s * (CAN_D / 2 + 0.05),
                    CAN_LO + 0.47), yaw if s < 0 else 180.0, 0.36, letter, fit=4.6)
    # fluorescent tubes in housings, cool white; one failing
    tube_m = kit.mat("c_tube", "#f4fbff", 0.3, emit=14.0, emit_color="#e8f4ff")
    tube_bad = kit.mat("c_tube_bad", "#f4fbff", 0.3, emit=14.0, emit_color="#e0f0ff")
    hb = B.bm("c_tube_housings", [galv])
    tb = K.new_bm()
    tbad = K.new_bm()
    n = 0
    for i, tx in enumerate((-7.0, -4.5, -2.0, 2.0, 4.5, 7.0)):
        for j, ty in enumerate((-3.0, -1.0, 1.0, 3.0)):
            x0, y0 = cx + tx, cy + ty
            K.bm_box(hb, (x0, y0, CAN_LO - 0.06), (0.36, 1.32, 0.08))
            dead = (i, j) == (5, 0)
            bad = (i, j) == (1, 2)
            if dead:
                continue
            tgt = tbad if bad else tb
            for dx in (-0.08, 0.08):
                K.bm_rod(tgt, (x0 + dx, y0 - 0.6, CAN_LO - 0.13), (x0 + dx, y0 + 0.6, CAN_LO - 0.13), 0.025, 8)
            n += 1
    K.glow_obj(kit, "canopy_tubes", tb, tube_m)
    bo = K.glow_obj(kit, "canopy_tube_failing", tbad, tube_bad)
    bo["emit_flicker"], bo["phase"] = 0.95, 1.7
    for k, (lx, ly) in enumerate(((-5.0, -2.0), (-5.0, 2.0), (5.0, -2.0), (5.0, 2.0), (0.0, 0.0))):
        lt = K.plight(kit, "canopy_light_%d" % k, "AREA", (cx + lx, cy + ly, CAN_LO - 0.2), "#e4f0ff", 520.0,
                      size=3.0, volume=0.25, rot=(0.0, 0.0, 0.0), keep=True)
        if k == 1:
            lt["emit_flicker"], lt["phase"] = 0.6, 1.7
    # ------------------------------------------------------------------ pump islands
    kit.mats["c_hose"] = kit.mat("c_hose", "#141414", 0.5)
    pump_red = kit.mat("c_pump_red", "#b82a22", 0.4, kind="rust", tile=0.8, metallic=0.2, wear=0.25, rand_tint=0.15)
    chrome = kit.mat("c_pump_chrome", "#c8ccd0", 0.2, metallic=0.9)
    plinth = kit.mat("c_pump_plinth", "#3a3a3a", 0.7, grime=0.7)
    dark = kit.mat("c_pump_dark", "#1a1c1e", 0.4)
    plate = kit.mat("c_pump_plate", "#e8e2d0", 0.5, grime=0.6)
    disp = kit.mat("c_pump_display", "#ffe0a0", 0.3, emit=5.0, emit_color="#ffbf60")
    island = kit.mat("c_island", "#c8c4b8", 0.7, kind="plaster", tile=0.8, grime=0.9)
    yellow = kit.mat("c_island_yellow", "#d8a020", 0.6, grime=0.8, wear=0.5)
    gb = B.bm("c_pump_displays", [disp], col="PRACTICAL", shadow=False)
    for k, ix in enumerate((-4.5, 4.5)):
        f = K.LF((cx + ix, cy, 0.0), 90.0)                                      # local x along the island (y)
        ib = K.new_bm()
        f.box(ib, (0.0, 0.0, 0.17), (7.2, 1.3, 0.22))
        f.box(ib, (0.0, -0.67, 0.17), (7.2, 0.04, 0.22), mi=1)                  # yellow curb faces
        f.box(ib, (0.0, 0.67, 0.17), (7.2, 0.04, 0.22), mi=1)
        kit.obj("pump_island_%d" % k, ib, [island, yellow], col="SOLID", bevel=0.02)
        pb = K.new_bm()
        for j, px in enumerate((-1.75, 1.75)):
            pump(kit, K, f, pb, gb, px, 0.0, rng, 2 * k + j)
        kit.obj("pumps_%d" % k, pb, [pump_red, chrome, plinth, dark, plate], col="SOLID", bevel=0.02)
        db = K.new_bm()                                                          # bin, squeegee bucket, towels
        f.box(db, (0.0, 0.0, 0.7), (0.5, 0.5, 0.9), mi=0)
        f.box(db, (0.0, 0.0, 1.17), (0.56, 0.56, 0.06), mi=1)
        f.rod(db, (0.0, 0.0, 1.2), (0.0, 0.0, 1.3), 0.08, 8, mi=1)
        f.rod(db, (0.45, 0.25, 0.28), (0.45, 0.25, 0.62), 0.14, 10, mi=2, r2=0.16)
        f.rod(db, (0.45, 0.25, 0.6), (0.55, 0.32, 1.05), 0.012, 4, mi=1)
        f.box(db, (0.58, 0.34, 1.07), (0.25, 0.04, 0.05), mi=3)
        f.box(db, (-0.5, 0.0, 1.0), (0.3, 0.22, 0.4), mi=1)                     # towel dispenser on a post
        f.rod(db, (-0.5, 0.0, 0.28), (-0.5, 0.0, 0.8), 0.03, 6, mi=1)
        kit.obj("island_props_%d" % k, db, [kit.mat("c_bin", "#2a4a3a", 0.5, kind="rust", tile=0.6, wear=0.3),
                                            steel, kit.mat("c_bucket", "#2a5aa0", 0.5, grime=0.6), dark],
                col="SOLID", bevel=0.01)
    # ------------------------------------------------------------------ the store
    stucco = kit.mat("c_store_stucco", "#c8b494", 0.9, kind="plaster", tile=0.8, bump=0.5, grime=0.8, streaks=0.6,
                     macro=0.6, rand_tint=0.15)
    trim_r = kit.mat("c_store_trim", "#9a241e", 0.5, grime=0.6, streaks=0.4)
    glass = kit.mat("c_store_glass", "#28343a", 0.05, alpha=0.18)
    sx0, sx1, sy0, sy1, sh = -9.0, 9.0, -17.0, STORE_Y, 4.4
    sb = K.new_bm()                                                             # back and side walls, roof
    K.bm_box(sb, ((sx0 + sx1) / 2, sy0 + 0.15, sh / 2), (sx1 - sx0, 0.3, sh))
    for xw in (sx0 + 0.15, sx1 - 0.15):
        K.bm_box(sb, (xw, (sy0 + sy1) / 2, sh / 2), (0.3, sy1 - sy0, sh))
    K.bm_box(sb, ((sx0 + sx1) / 2, (sy0 + sy1) / 2, sh + 0.15), (sx1 - sx0 + 0.3, sy1 - sy0 + 0.3, 0.3))
    K.bm_box(sb, ((sx0 + sx1) / 2, sy1 + 0.2, sh + 0.55), (sx1 - sx0 + 0.6, 0.4, 0.9), mi=1)  # parapet fascia
    kit.obj("store_shell", sb, [stucco, trim_r], col="SOLID", bevel=0.02)
    fr = K.new_bm()                                                             # front: piers, sill, transom, door
    for xp in (-9.0, -5.4, -1.8, 1.8, 5.4, 9.0):
        K.bm_box(fr, (xp, sy1 - 0.15, sh / 2), (0.5, 0.3, sh))
    K.bm_box(fr, (0.0, sy1 - 0.15, 0.4), (18.0, 0.3, 0.8))
    K.bm_box(fr, (0.0, sy1 - 0.15, 3.6), (18.0, 0.3, 1.6))
    kit.obj("store_front", fr, [stucco], col="SOLID", bevel=0.02)
    gl = K.new_bm()
    for xa, xb in ((-8.75, -5.65), (-5.15, -2.05), (2.05, 5.15), (5.65, 8.75)):
        K.bm_box(gl, ((xa + xb) / 2, sy1 - 0.15, 1.8), (xb - xa, 0.02, 2.0))
    K.bm_box(gl, (0.0, sy1 - 0.12, 1.4), (1.6, 0.02, 2.0))                       # glass door
    go = kit.obj("store_glass", gl, [glass], col="DRESSING")
    go.visible_shadow = False
    dfr = B.bm("c_store_frames", [kit.mat("c_alu", "#a8acb0", 0.35, metallic=0.8)], bevel=0.005)
    for xa, xb in ((-8.75, -5.65), (-5.15, -2.05), (2.05, 5.15), (5.65, 8.75), (-1.8, 1.8)):
        for z in (0.8, 2.8):
            K.bm_box(dfr, ((xa + xb) / 2, sy1 - 0.1, z), (xb - xa, 0.08, 0.06))
    for xd in (-0.82, 0.82, 0.0):
        K.bm_box(dfr, (xd, sy1 - 0.1, 1.4), (0.07, 0.08, 2.8))
    K.bm_box(dfr, (-0.25, sy1 - 0.2, 1.2), (0.04, 0.04, 0.5))                   # door pulls
    K.bm_box(dfr, (0.25, sy1 - 0.2, 1.2), (0.04, 0.04, 0.5))
    # interior: floor, coolers along the back wall, aisles, counter, ceiling lights
    inn = K.new_bm()
    K.bm_box(inn, (0.0, (sy0 + sy1) / 2, 0.08), (17.4, 8.4, 0.04))
    kit.obj("store_floor", inn, [kit.mat("c_store_tiles", "#c8c0b0", 0.4, kind="tiles", tile=0.5, grime=0.5)],
            col="DRESSING")
    cool = K.new_bm()
    cg = K.new_bm()
    for k in range(7):
        x0 = -7.2 + 2.1 * k
        K.bm_box(cool, (x0, sy0 + 0.9, 1.15), (2.0, 1.1, 2.3))
        K.bm_box(cool, (x0, sy0 + 1.47, 2.42), (2.0, 0.08, 0.24), mi=1)        # header strip
        for d in (-0.5, 0.5):
            K.bm_box(cg, (x0 + d, sy0 + 1.46, 1.15), (0.9, 0.02, 1.9))
    kit.obj("coolers", cool, [kit.mat("c_cooler_body", "#d0d0d0", 0.4), kit.mat("c_cooler_head", "#1a4a9a", 0.4)],
            col="DRESSING")
    K.glow_obj(kit, "cooler_doors", cg, kit.mat("c_cooler_glow", "#e8f6ff", 0.2, emit=6.0, emit_color="#d8ecff",
                                                emit_rand=0.4, emit_palette=["#d8ecff", "#ffe8c8", "#c8f0e0"]),
               smooth=False)
    cans = B.bm("c_cooler_goods", [kit.mat("c_goods", "#c03020", 0.4, palette=["#c03020", "#2050c0", "#20a040",
                                                                                "#e0c020", "#e0e0e0", "#602080"],
                                           rand_tint=0.3)], shadow=False)
    for k in range(7):
        x0 = -7.2 + 2.1 * k
        for row in range(5):
            for c in range(9):
                K.bm_box(cans, (x0 - 0.88 + 0.22 * c, sy0 + 1.2, 0.45 + 0.4 * row), (0.14, 0.14, 0.26),
                         rand=rng.random())
    sh_b = K.new_bm()
    gd = B.bm("c_shelf_goods", [kit.mat("c_goods2", "#d08030", 0.5, palette=["#d08030", "#c02828", "#2a6ac0",
                                                                                "#e8d040", "#40a050"], rand_tint=0.3)])
    for ax in (-5.2, -1.4, 2.4):
        K.bm_box(sh_b, (ax, -12.0, 0.75), (2.8, 0.7, 1.5))
        K.bm_box(sh_b, (ax, -12.0, 1.55), (2.9, 0.12, 0.1), mi=1)
        for side in (-1, 1):
            for row in range(3):
                for c in range(10):
                    if rng.random() < 0.15:
                        continue
                    w = rng.uniform(0.15, 0.25)
                    hh = rng.uniform(0.18, 0.34)
                    K.bm_box(gd, (ax - 1.3 + 0.27 * c, -12.0 + side * 0.32, 0.25 + 0.45 * row + hh / 2),
                             (w, 0.1, hh), rand=rng.random())
    K.bm_box(sh_b, (6.6, -10.0, 0.55), (2.6, 0.8, 1.1))                         # counter + register + rack
    K.bm_box(sh_b, (6.2, -10.0, 1.2), (0.4, 0.35, 0.2), mi=1)
    K.bm_box(sh_b, (7.6, -10.6, 1.6), (0.9, 0.3, 1.0), mi=1)
    kit.obj("store_fixtures", sh_b, [kit.mat("c_shelf", "#e0dcd4", 0.5), steel], col="DRESSING")
    cl = K.new_bm()
    for x0 in (-6.0, -2.0, 2.0, 6.0):
        for y0 in (-14.5, -11.0):
            K.bm_box(cl, (x0, y0, sh - 0.06), (2.4, 0.3, 0.05))
    K.glow_obj(kit, "store_ceiling_tubes", cl, kit.mat("c_store_tube", "#f8fff8", 0.3, emit=8.0, emit_color="#eef8ff"),
               smooth=False)
    for k, x0 in enumerate((-4.5, 4.5)):
        K.plight(kit, "store_light_%d" % k, "AREA", (x0, -12.5, sh - 0.2), "#eaf4ff", 260.0, size=4.0, volume=0.0,
                 rot=(0.0, 0.0, 0.0), keep=True)
    K.plight(kit, "store_spill", "AREA", (0.0, sy1 + 0.5, 2.4), "#e8f2ff", 220.0, size=6.0, volume=0.2,
             rot=_aim((0.0, sy1 + 0.5, 2.4), (0.0, sy1 + 6.0, 0.0)), keep=True)
    # OPEN neon, a dead MARKET roof sign, door posters
    neon_r = kit.mat("c_open_neon", "#ff6050", 0.3, emit=9.0, emit_color="#ff3020")
    neon_r2 = kit.mat("c_open_neon_f", "#ff6050", 0.3, emit=9.0, emit_color="#ff3020")
    K.sign_text(kit, "open_sign", "OPEN", (3.6, sy1 - 0.25, 2.3), 180.0, 0.42, neon_r, outline=0.018,
                flicker_char=1, flicker_mat=neon_r2, flicker=0.5)
    K.sign_text(kit, "market_sign", "MARKET", (0.0, sy1 + 0.42, sh + 0.55), 180.0, 0.62,
                kit.mat("c_market_letters", "#f0e6d0", 0.4, emit=2.2, emit_color="#ffd8a0"), fit=5.0)
    pst = B.bm("c_posters", [kit.mat("c_poster", "#d8c040", 0.6, palette=["#d8c040", "#3070c0", "#c03030",
                                                                           "#f0f0f0"], rand_tint=0.2)])
    for xp in (-7.6, -6.4, -4.0, 6.6, 7.8):
        K.bm_box(pst, (xp, sy1 - 0.17, 2.2 + rng.uniform(-0.2, 0.2)), (0.7, 0.01, 0.95), rand=rng.random())
    # ice chest, propane cage, payphone, newspaper box, bench, store-side wall lamp
    ext = K.new_bm()
    K.bm_box(ext, (-4.0, sy1 + 0.6, 0.65), (2.0, 0.9, 1.2))
    K.bm_box(ext, (-4.0, sy1 + 0.6, 1.27), (2.05, 0.95, 0.06), mi=1)
    kit.obj("ice_chest", ext, [kit.mat("c_ice_chest", "#e8eef4", 0.4, grime=0.6, wear=0.3),
                               kit.mat("c_ice_blue", "#1a5aa8", 0.4)], col="SOLID", bevel=0.02)
    K.sign_text(kit, "ice_word", "ICE", (-4.0, sy1 + 1.07, 0.75), 180.0, 0.4,
                kit.mats["c_ice_blue"], extrude=0.01)
    pc = K.new_bm()
    K.bm_box(pc, (-7.4, sy1 + 0.6, 0.9), (1.4, 0.7, 1.8), mi=1)
    for k in range(8):
        K.bm_rod(pc, (-8.1 + 0.2 * k, sy1 + 0.25, 0.05), (-8.1 + 0.2 * k, sy1 + 0.25, 1.8), 0.012, 4)
    for k in range(4):
        K.bm_rod(pc, (-7.4 - 0.4 + 0.27 * k, sy1 + 0.65, 0.1), (-7.4 - 0.4 + 0.27 * k, sy1 + 0.65, 0.7), 0.13, 10,
                 mi=2)
    kit.obj("propane_cage", pc, [steel, kit.mat("c_cage_mesh", "#7a7e80", 0.5, metallic=0.6, alpha=0.5),
                                 kit.mat("c_propane", "#e8e8e0", 0.4, grime=0.5)], col="SOLID")
    ph = K.new_bm()
    K.bm_box(ph, (10.2, -6.2, 1.0), (0.12, 0.12, 2.0))
    K.bm_box(ph, (10.2, -6.4, 1.45), (0.6, 0.3, 0.9), mi=1)
    K.bm_box(ph, (10.2, -6.58, 1.55), (0.2, 0.06, 0.4))
    K.bm_box(ph, (10.2, -6.4, 2.0), (0.7, 0.4, 0.06), mi=1)
    kit.obj("payphone", ph, [steel, galv], col="SOLID", bevel=0.01)
    nb = K.new_bm()
    K.bm_box(nb, (2.8, sy1 + 0.5, 0.55), (0.5, 0.45, 1.0))
    K.bm_box(nb, (2.8, sy1 + 0.5, 1.07), (0.55, 0.5, 0.06), mi=1)
    kit.obj("news_box", nb, [kit.mat("c_newsbox", "#2a6a3a", 0.5, kind="rust", tile=0.5, wear=0.4), steel],
            col="SOLID")
    K.wall_lantern(kit, "store_side_lamp", sx1 + 0.4, -12.0, 3.2, energy=40.0)
    # ------------------------------------------------------------------ the pole sign by the road
    px, py = 11.0, 18.5
    psb = K.new_bm()
    for dx in (-1.2, 1.2):
        K.bm_box(psb, (px + dx, py, 6.0), (0.36, 0.36, 12.0))
    K.bm_box(psb, (px, py, 11.3), (4.0, 0.6, 2.4), mi=1)                       # brand cabinet
    K.bm_box(psb, (px, py, 8.6), (3.6, 0.5, 2.4), mi=1)                        # price board cabinet
    K.bm_box(psb, (px, py, 12.6), (4.2, 0.7, 0.16), mi=2)
    K.bm_box(psb, (px, py, 0.4), (3.2, 0.8, 0.8), mi=3)                        # footing / planter
    kit.obj("pole_sign", psb, [steel, kit.mat("c_sign_cab", "#d8d4cc", 0.4, grime=0.7, streaks=0.6), red, conc],
            col="SOLID", bevel=0.02)
    face = K.new_bm()
    pface = K.new_bm()
    for s in (-1, 1):
        K.bm_box(face, (px, py + s * 0.31, 11.3), (3.7, 0.02, 2.1))
        K.bm_box(pface, (px, py + s * 0.26, 8.6), (3.3, 0.02, 2.1))
    K.glow_obj(kit, "pole_sign_face", face, kit.mat("c_sign_face", "#fff2e0", 0.3, emit=3.5, emit_color="#fff0d8"),
               smooth=False)
    kit.obj("price_board_face", pface, [kit.mat("c_price_board", "#101214", 0.5)], col="DRESSING")
    brand = kit.mat("c_sign_brand", "#b8201c", 0.4, emit=1.2, emit_color="#ff3020")
    for s, yaw in ((-1, 0.0), (1, 180.0)):
        K.sign_text(kit, "pole_brand_%d" % ((s + 1) // 2), "MESA", (px, py + s * 0.34, 11.65), yaw, 0.9, brand,
                    fit=3.2)
        K.sign_text(kit, "pole_brand2_%d" % ((s + 1) // 2), "FUEL", (px, py + s * 0.34, 10.7), yaw, 0.6, brand,
                    fit=3.2)
    digits = kit.mat("c_price_digits", "#ffb060", 0.3, emit=8.0, emit_color="#ff9a30")
    digits_f = kit.mat("c_price_digits_f", "#ffb060", 0.3, emit=8.0, emit_color="#ff9a30")
    for s, yaw in ((-1, 0.0), (1, 180.0)):
        for r, (lab, pr) in enumerate((("REG", "3.89"), ("PLUS", "4.09"), ("DSL", "4.29"))):
            z = 9.3 - 0.65 * r
            dx = 1.0 if s < 0 else -1.0
            K.sign_text(kit, "price_%d_%d" % (r, (s + 1) // 2), pr, (px + 0.45 * dx, py + s * 0.28, z), yaw, 0.46,
                        digits, fit=1.4, flicker_char=1 if (r == 2 and s < 0) else None,
                        flicker_mat=digits_f, flicker=0.7)
            K.sign_text(kit, "grade_%d_%d" % (r, (s + 1) // 2), lab, (px - 1.0 * dx, py + s * 0.28, z), yaw, 0.26,
                        kit.mat("c_grade_txt", "#e8e8e8", 0.4, emit=1.5, emit_color="#ffffff"), fit=0.9)
    K.plight(kit, "pole_sign_glow", "AREA", (px, py - 1.2, 11.3), "#fff0dc", 120.0, size=3.0, volume=0.3,
             rot=_aim((px, py - 1.2, 11.3), (px, py - 6.0, 0.0)), keep=True)
    # ------------------------------------------------------------------ the parked pickup by the store
    tf = K.LF((-12.4, -3.0, 0.0), 160.0)
    tk = K.new_bm()
    tf.box(tk, (0.0, 0.0, 0.85), (1.9, 5.2, 0.7))                                # lower body
    tf.box(tk, (0.0, -0.55, 1.55), (1.8, 1.6, 0.75), mi=3)                      # cab glass band
    tf.box(tk, (0.0, -0.55, 1.95), (1.78, 1.5, 0.08))                            # cab roof
    tf.box(tk, (0.0, -1.9, 1.3), (1.86, 1.4, 0.2))                               # hood
    for dx in (-0.93, 0.93):                                                     # bed sides
        tf.box(tk, (dx, 1.55, 1.45), (0.06, 2.0, 0.5))
    tf.box(tk, (0.0, 2.55, 1.45), (1.9, 0.06, 0.5))
    tf.box(tk, (0.0, -2.62, 0.75), (2.0, 0.14, 0.24), mi=1)                     # bumpers
    tf.box(tk, (0.0, 2.62, 0.75), (2.0, 0.14, 0.24), mi=1)
    tf.box(tk, (0.0, -2.58, 1.05), (1.4, 0.04, 0.3), mi=1)                      # grille
    for wx in (-0.88, 0.88):
        for wy in (-1.7, 1.7):
            tf.rod(tk, (wx - 0.13, wy, 0.4), (wx + 0.13, wy, 0.4), 0.4, 14, mi=2)
            tf.rod(tk, (wx - 0.14 * (1 if wx > 0 else -1), wy, 0.4), (wx + 0.15 * (1 if wx > 0 else -1), wy, 0.4),
                   0.2, 10, mi=1)
            tf.box(tk, (wx * 1.04, wy, 0.75), (0.16, 1.0, 0.1))                 # wheel arch lip
    tf.box(tk, (0.3, 1.4, 1.35), (0.7, 0.9, 0.5), mi=4)                         # a tarp-covered load
    tf.box(tk, (-0.5, 2.0, 1.25), (0.5, 0.5, 0.35), mi=4)
    kit.obj("pickup_truck", tk, [kit.mat("c_truck_paint", "#5a7a8a", 0.55, kind="rust", tile=0.8, metallic=0.3,
                                         wear=0.55, rand_tint=0.1, grime=0.9),
                                 kit.mat("c_truck_chrome", "#a8aaa8", 0.3, metallic=0.8, grime=0.6),
                                 kit.mat("c_tyre", "#161616", 0.85),
                                 kit.mat("c_truck_glass", "#1a2228", 0.08, metallic=0.3),
                                 kit.mat("c_tarp", "#5a5030", 0.8, kind="painted_wood", tile=2.0, wear=0.3)],
            col="SOLID", bevel=0.04)
    # ------------------------------------------------------------------ utility poles and lines along the road
    wood = kit.mat("c_pole_wood", "#4a3a2c", 0.9, kind="wood", tile=1.5, bump=0.6, rand_tint=0.3)
    ins = kit.mat("c_insulator", "#7aa0a8", 0.2, metallic=0.1)
    polb = B.bm("c_util_poles", [wood, ins])
    wire_m = K.fgm(kit, "wire")
    tops = []
    for k in range(-3, 4):
        x = 30.0 * k + 6.0
        y = ROAD_Y + 6.0
        z0 = T(x, y)
        h = 9.0 + 0.4 * math.sin(k * 1.7)
        lean = rng.uniform(-0.12, 0.12)
        K.bm_rod(polb, (x, y, z0 - 0.5), (x + lean, y, z0 + h), 0.17, 8, r2=0.13, rand=rng.random())
        K.bm_box(polb, (x + lean, y, z0 + h - 0.5), (2.6, 0.12, 0.14), rot_z=0.0, rand=rng.random())
        K.bm_beam(polb, (x + lean - 0.8, y, z0 + h - 1.2), (x + lean, y, z0 + h - 0.6), 0.05, 0.05)
        pts = []
        for dx in (-1.1, -0.4, 0.4, 1.1):
            K.bm_rod(polb, (x + lean + dx, y, z0 + h - 0.42), (x + lean + dx, y, z0 + h - 0.22), 0.05, 8, mi=1)
            pts.append((x + lean + dx, y, z0 + h - 0.22))
        tops.append(pts)
    for k in range(len(tops) - 1):
        for w in range(4):
            a, b = tops[k][w], tops[k + 1][w]
            mid = [(a[0] + (b[0] - a[0]) * u, a[1], a[2] + (b[2] - a[2]) * u - 1.1 * 4 * u * (1 - u))
                   for u in (0.0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0)]
            kit.rope("power_line_%d_%d" % (k, w), mid, 0.012, wire_m)
    # service drop from the nearest pole to the store roof
    a = tops[3][0]
    b = (sx0 + 1.0, sy1 - 1.0, sh + 0.3)
    kit.rope("service_drop", [a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2 - 1.6), b], 0.015, wire_m)
    K.bm_rod(polb, (b[0], b[1], sh), (b[0], b[1], sh + 1.4), 0.04, 6)
    # a sodium yard light on the store's east side
    yl = B.bm("c_yard_light", [steel])
    K.bm_rod(yl, (14.0, -4.0, 0.0), (14.0, -4.0, 7.5), 0.09, 8, r2=0.07)
    K.bm_beam(yl, (14.0, -4.0, 7.4), (12.6, -4.0, 7.6), 0.06, 0.06)
    K.bm_box(yl, (12.4, -4.0, 7.55), (0.7, 0.35, 0.18))
    sod = K.new_bm()
    K.bm_box(sod, (12.4, -4.0, 7.44), (0.55, 0.26, 0.04))
    K.glow_obj(kit, "yard_lamp_lens", sod, kit.mat("c_sodium", "#ffc070", 0.3, emit=12.0, emit_color="#ff9a30"),
               smooth=False)
    K.plight(kit, "yard_lamp", "SPOT", (12.4, -4.0, 7.3), "#ffa040", 900.0, radius=0.12, volume=0.5,
             spot=(110.0, 0.6), rot=(0.0, 0.0, 0.0), keep=True)
    # ------------------------------------------------------------------ desert plants, rocks, a tumbleweed
    cac = kit.mat("c_cactus", "#4a6a3a", 0.75, kind="corrugated", tile=0.25, bump=0.6, wear=0.0, rand_tint=0.2)
    cb = B.bm("c_cacti", [cac], smooth=True)

    def clear(x, y):
        return (abs(x) < 17.0 and -21.0 < y < 20.5) or abs(y - ROAD_Y) < 5.0

    sag = [(-21.0, 8.0, 6.5), (-26.0, -6.0, 8.0), (22.0, 4.0, 7.2), (19.5, -14.0, 5.0), (-19.0, 34.0, 7.5),
           (27.0, 36.0, 6.0), (-34.0, 14.0, 9.0), (36.0, -2.0, 8.5), (-14.0, -26.0, 6.0), (8.0, 36.0, 5.5),
           (-40.0, -18.0, 7.0), (42.0, 22.0, 8.0), (-19.5, 13.0, 6.2), (19.5, 12.0, 5.4),
           (-12.0, 31.5, 6.8), (24.0, 30.0, 7.4), (-23.0, -2.0, 4.2)]
    for (x, y, h) in sag:
        saguaro(K, cb, x, y, h, rng)
    bar = B.bm("c_barrel_cacti", [cac, kit.mat("c_cactus_flower", "#e8c030", 0.6)], smooth=True)
    for k in range(26):
        x, y = rng.uniform(-44, 44), rng.uniform(-32, 42)
        if clear(x, y):
            continue
        r = rng.uniform(0.2, 0.42)
        K.bm_ball(bar, (x, y, T(x, y) + r * 0.6), r, 14, 7, scale=(1.0, 1.0, 1.25))
        K.bm_ball(bar, (x, y, T(x, y) + r * 1.5), r * 0.25, 8, 4, mi=1, scale=(1.0, 1.0, 0.5))
    shr = B.bm("c_scrub", [kit.mat("c_scrub", "#6a6a40", 0.9, palette=["#6a6a40", "#7a6a48", "#5a6038"],
                                   rand_tint=0.4)], smooth=True)
    for k in range(120):
        x, y = rng.uniform(-46, 46), rng.uniform(-33, 43)
        if clear(x, y):
            continue
        scrub(K, shr, x, y, rng.uniform(0.6, 1.5), rng)
    for k in range(10):                                                         # some scrub at the pad edges
        x = rng.choice((-1, 1)) * rng.uniform(16.5, 19.0)
        y = rng.uniform(-18.0, 18.0)
        scrub(K, shr, x, y, rng.uniform(0.5, 1.0), rng)
    rock_m = kit.mat("c_desert_rock", "#8a5a40", 0.85, kind="stone", tile=1.2, bump=0.7, rand_tint=0.3, grime=0.4)
    rk = B.bm("c_desert_rocks", [rock_m], smooth=True)
    for k in range(60):
        x, y = rng.uniform(-46, 46), rng.uniform(-33, 43)
        if clear(x, y):
            continue
        s = rng.uniform(0.15, 0.6) if rng.random() < 0.85 else rng.uniform(0.8, 1.6)
        KC.rock(K, rk, (x, y, T(x, y) - 0.05), (s * rng.uniform(1.0, 1.6), s, s * 0.6), rng)
    tw = K.new_bm()
    for k in range(70):
        a1, a2 = rng.uniform(0, 2 * math.pi), rng.uniform(-1.2, 1.2)
        b1, b2 = rng.uniform(0, 2 * math.pi), rng.uniform(-1.2, 1.2)
        p = (0.45 * math.cos(a1) * math.cos(a2), 0.45 * math.sin(a1) * math.cos(a2), 0.45 * math.sin(a2))
        q = (0.45 * math.cos(b1) * math.cos(b2), 0.45 * math.sin(b1) * math.cos(b2), 0.45 * math.sin(b2))
        K.bm_rod(tw, p, q, 0.008, 3)
    to = kit.obj("tumbleweed", tw, [kit.mat("c_tumbleweed", "#8a7050", 0.9)], col="DRESSING")
    to.location = (-8.0, 15.5, 0.45)
    to["spin"] = 0.08
    # ------------------------------------------------------------------ the mesas and buttes to the south
    mesa_m = kit.mat("c_mesa", "#5a3428", 0.9, kind="stone", tile=5.0, bump=0.4, rand_tint=0.2, grime=0.2,
                     streaks=0.8, streak_period=8.0, streak_color="#3a2018")
    for k, (mx, my, w, d, h) in enumerate(((-48.0, -66.0, 52.0, 16.0, 22.0), (34.0, -72.0, 44.0, 14.0, 17.0),
                                           (-6.0, -60.0, 8.0, 7.0, 20.0), (78.0, -70.0, 34.0, 14.0, 13.0),
                                           (-88.0, -72.0, 30.0, 12.0, 15.0))):
        mb = K.new_bm()
        n = 28
        ring = []
        for j in range(n):                                                      # an irregular cap outline
            a = 2 * math.pi * j / n
            rr = 1.0 + 0.08 * math.sin(3 * a + k) + 0.05 * math.sin(7 * a + 2 * k)
            ring.append((mx + 0.5 * w * rr * math.cos(a), my + 0.5 * d * rr * math.sin(a)))
        cap = [mb.verts.new((x, y, h + rng.uniform(-0.8, 0.8))) for x, y in ring]
        cliff = [mb.verts.new((mx + (x - mx) * 1.06, my + (y - my) * 1.06, h * rng.uniform(0.55, 0.7)))
                 for x, y in ring]
        base = [mb.verts.new((mx + (x - mx) * 1.6, my + (y - my) * 1.6, -2.0)) for x, y in ring]
        mb.faces.new(cap)
        for j in range(n):
            i2 = (j + 1) % n
            mb.faces.new((cliff[j], cliff[i2], cap[i2], cap[j]))
            mb.faces.new((base[j], base[i2], cliff[i2], cliff[j]))
        kit.obj("mesa_%d" % k, mb, [mesa_m], col="DRESSING", smooth=False)
    KC.ridge_line(kit, K, "far_hills", -100.0, 100.0, -78.0, 0.0,
                  [(-70.0, 9.0, 40.0), (-15.0, 6.0, 30.0), (60.0, 8.0, 45.0)], rng,
                  kit.mat("c_far_hills", "#3a2a30", 0.9), depth=-2.0, step=4.0)
    # ------------------------------------------------------------------ dust haze
    for k, (c, s, dn) in enumerate((((0.0, 0.0, 1.5), (120.0, 90.0, 4.0), 0.03),)):
        K.fog_bank(kit, "desert_haze_%d" % k, c, s, density=dn, drift=1.0)
    B.flush()
    # ------------------------------------------------------------------ anchors
    moth = (CAN[0], CAN[1], CAN_TOP + 1.6)
    kit.spawn("roadside", (2.1, 27.2, 0.0), 185.0)
    kit.spawn("pump_island", (-2.6, 8.0, 0.0), 160.0)
    kit.spawn("store_door", (1.6, -6.4, 0.0), 10.0)
    kit.spawn("truck_side", (-9.6, -1.0, 0.0), 120.0)
    kit.spawn("forecourt", (5.0, 14.0, 0.0), 200.0)
    kit.waypoint("crane_establish", (8.0, 44.0, 15.0), (0.0, 12.0, 6.5), 24)
    kit.waypoint("road_glide", (-16.0, 25.0, 1.7), (0.0, 12.0, 3.0), 26)
    kit.waypoint("ots_road", (1.1, 30.6, 1.5), moth, 30)
    kit.waypoint("low_forecourt", (-1.0, 19.0, 0.25), (CAN[0], CAN[1], CAN_TOP + 4.0), 20)
    kit.waypoint("reveal_sign", (15.6, 17.0, 9.2), moth, 26)
    kit.waypoint("mesa_wide", (-24.0, 30.0, 2.5), (0.0, -250.0, 30.0), 22)
    K.audit(kit, [("perch zone", (CAN[0] - 3.0, CAN[1] - 2.0, CAN_TOP + 0.08), (CAN[0] + 3.0, CAN[1] + 2.0, CAN_TOP + 4.0),
                   "SOLID")],
            sights=[("ots -> moth", kit.waypoints["ots_road"]["pos"], moth),
                    ("sign -> moth", kit.waypoints["reveal_sign"]["pos"], moth)])
    return {"name": "Lonely desert gas station on the highway at dusk, mesas against the afterglow",
            "recommended_lighting": "twilight_dusk"}
