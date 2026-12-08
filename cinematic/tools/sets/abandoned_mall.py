"""abandoned_mall: a dead two-level shopping mall at night, moonlight falling through a cracked skylight.

Ground floor z = 0, upper gallery z = 5.2, +y north. A central void (x -7..7, y -24..24) runs under a pitched
glass skylight (z 10.4..13) whose mullions throw shafts of moonlight through the dust; a footbridge crosses
the void at y -4..-1; a pair of escalators climbs from the south (one dead, steps missing). Storefronts line
both levels on both sides: roller shutters down, half up or torn open on black interiors, dead letter signs,
a few still lit (CINEMA, ARCADE in blue neon, a pharmacy) and FOOD COURT stuttering. A dry fountain sits in
front of the glass entrance (a sodium lamp in the empty car park beyond), potted palms (some dead), benches,
a shopping cart, litter, puddles under the leaks, a torn sale banner hanging from the skylight. The
creature's ground (x -5..1, y 4..22) is open floor down the void.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

UZ = 5.2                    # upper gallery floor
CZ = 10.4                   # ceiling / skylight springing


def _aim(src, dst):
    from mathutils import Vector
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


SHOPS_GROUND = ["CINEMA", "KAY'S SHOES", "BOOK NOOK", "PHARMACY", "TOY HAUS", "MODA", "OPTICS", "CANDY",
                "PETS", "MUSIC", "GIFTS", "TECH", "SPORTS", "CAFE", "LUGGAGE", "JEWELS"]
SHOPS_UPPER = ["ARCADE", "FOOD COURT", "SALON", "VIDEO", "HOBBY", "PHOTO", "BRIDAL", "MATTRESS",
               "PIANO", "TEA", "NAILS", "KIDS", "OUTDOOR", "LAMPS", "PRINT", "WATCH"]


def storefront(kit, K, B, name, origin, yaw, label, state, sign, rng, W=7.0, H=4.6, D=6.0):
    """A unit facing -y in its frame: pilasters, a sign band with letters, a roller-shutter housing and
    shutter (down / half / open), glazing with mullions and a door where open, and the dark (or lit) shop
    behind with a back wall, side walls, ceiling and shelving silhouettes. state: down / half / open / lit.
    sign: dead / lit / flicker / blue."""
    f = K.LF(origin, yaw)
    frame = kit.mat("c_mall_frame", "#2c2f33", 0.45, kind="rust", tile=1.0, metallic=0.5, wear=0.25, rand_tint=0.25)
    band = kit.mat("c_sign_band", "#d8d2c4", 0.6, kind="painted_wood", tile=1.0, wear=0.5, grime=0.8, streaks=0.7,
                   palette=["#d8d2c4", "#2a3a5a", "#5a2a2a", "#2f4a3a", "#3a3a3e"], rand_tint=0.2)
    shut = kit.mat("c_shutter", "#8a8c8e", 0.5, kind="corrugated", tile=1.6, metallic=0.6, wear=0.5, grime=0.8,
                   streaks=0.8, rand_tint=0.3)
    wall = kit.mat("c_shop_inner", "#2a2826", 0.9, kind="stone", tile=2.0, grime=0.6)
    r = rng.random()
    bm = K.new_bm()
    for s in (-1, 1):
        f.box(bm, (s * W / 2, -0.15, H / 2), (0.45, 0.6, H), rand=r)
    f.box(bm, (0.0, -0.18, H - 0.45), (W, 0.36, 0.9), mi=1, rand=K.slot(rng.randrange(5), 5, rng))
    f.box(bm, (0.0, 0.1, H - 1.15), (W - 0.45, 0.4, 0.42), rand=r)                       # shutter housing
    for s in (-1, 1):                                                                       # shutter guides
        f.box(bm, (s * (W / 2 - 0.3), 0.05, (H - 1.3) / 2), (0.08, 0.12, H - 1.3), rand=r)
    f.box(bm, (0.0, D, H / 2), (W, 0.2, H), mi=2)                                           # back wall
    for s in (-1, 1):
        f.box(bm, (s * W / 2, D / 2, H / 2), (0.2, D, H), mi=2)
    f.box(bm, (0.0, D / 2, H - 0.05), (W, D, 0.1), mi=2)                                    # ceiling
    if state in ("open", "lit", "half"):
        for k in range(3):                                                                  # shelving silhouettes
            x = -2.2 + 2.2 * k
            f.box(bm, (x, D * 0.55, 0.9), (1.2, 0.5, 1.8), mi=2, rand=rng.random())
            for z in (0.5, 1.0, 1.5):
                f.box(bm, (x, D * 0.55 - 0.3, z), (1.2, 0.1, 0.03), mi=0)
        f.box(bm, (1.8, 1.4, 0.5), (1.6, 0.7, 1.0), mi=2)                                   # counter
    ob = kit.obj(name, bm, [frame, band, wall], col="SOLID", bevel=0.01)
    # shutter: corrugated sheet down to z_bot with a bottom rail; torn ones hang skewed
    zb = {"down": 0.02, "half": rng.uniform(1.2, 2.1), "open": H - 1.25, "lit": H - 1.25}[state]
    if zb < H - 1.4:
        sb = K.new_bm()
        f.box(sb, (0.0, 0.08, (zb + H - 1.3) / 2), (W - 0.6, 0.04, H - 1.3 - zb), rand=rng.random())
        f.box(sb, (0.0, 0.06, zb + 0.04), (W - 0.6, 0.1, 0.08), mi=1)
        so = kit.obj(name + "_shutter", sb, [shut, frame], col="DRESSING")
        if state == "half" and rng.random() < 0.5:
            so.rotation_euler = (0.0, 0.0, 0.0)
    if state != "down":                                                                     # glazing
        gl = B.bm("c_shop_glass", [kit.mat("c_shop_glass", "#1a2026", 0.05, alpha=0.25)], shadow=False)
        for s in (-1, 1):
            if rng.random() < 0.8:
                f.box(gl, (s * 1.9, 0.3, (H - 1.3) / 2), (2.4, 0.02, H - 1.4))
            f.box(B.bm("c_shop_mullions", [frame]), (s * 0.65, 0.3, (H - 1.3) / 2), (0.08, 0.1, H - 1.3))
    if state == "lit":
        lp = K.new_bm()
        f.box(lp, (0.0, D / 2, H - 0.12), (W - 0.8, D - 1.0, 0.03))
        K.glow_obj(kit, name + "_lit_ceiling", lp, kit.mat("c_shop_panel", "#e8f4ff", 0.3, emit=3.0,
                                                            emit_color="#d8ecff"), smooth=False)
        K.plight(kit, name + "_lit_light", "AREA", f.p((0.0, D / 2, H - 0.3)), "#d8ecff", 220.0, size=4.0,
                 volume=0.4, rot=(0.0, 0.0, 0.0), keep=True)
    # sign letters
    pos = f.p((0.0, -0.4, H - 0.45))
    if sign == "dead":
        K.sign_text(kit, name + "_sign", label, pos, yaw, 0.44, kit.mat("c_letters_dead", "#3a3634", 0.5,
                                                                         kind="rust", tile=1.0, wear=0.6), fit=W - 1.2)
    else:
        col = {"lit": ("#fff0d0", "#ffd890"), "flicker": ("#ffe0c0", "#ff9a5a"), "blue": ("#c8e8ff", "#5aa8ff"),
               "red": ("#ffd0c8", "#ff4a3a")}[sign]
        m = kit.mat("c_letters_%s_%s" % (sign, name), col[0], 0.4, emit=6.0, emit_color=col[1])
        obs = K.sign_text(kit, name + "_sign", label, pos, yaw, 0.46, m, fit=W - 1.2)
        lt = K.plight(kit, name + "_sign_light", "POINT", f.p((0.0, -1.0, H - 0.6)), col[1], 70.0, radius=0.4,
                      volume=0.7, keep=sign in ("blue", "red"))
        if sign == "flicker":
            ph = rng.uniform(0, 6)
            for o in obs + [lt]:
                o["emit_flicker"], o["phase"] = 0.95, ph
    return ob


def palm(kit, K, name, x, y, z, h, dead=False, rng=None):
    """A potted palm: a square concrete planter with soil, a ringed trunk and arching fronds of leaflets."""
    rng = rng or kit.rng
    pot = K.new_bm()
    K.bm_box(pot, (x, y, z + 0.45), (1.3, 1.3, 0.9))
    K.bm_box(pot, (x, y, z + 0.88), (1.1, 1.1, 0.04), mi=1)
    po = kit.obj(name + "_planter", pot, [kit.mat("c_planter", "#8a847a", 0.8, kind="stone", tile=1.5, grime=0.8,
                                                   streaks=0.8), kit.mat("c_soil", "#2a2018", 0.95)],
                 col="SOLID", bevel=0.03)
    tb = K.new_bm()
    lean = (rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25))
    top = (x + lean[0], y + lean[1], z + 0.9 + h)
    for k in range(int(h / 0.18)):
        u0, u1 = k * 0.18 / h, min(1.0, (k + 1) * 0.18 / h)
        a = (x + lean[0] * u0, y + lean[1] * u0, z + 0.9 + h * u0)
        b = (x + lean[0] * u1, y + lean[1] * u1, z + 0.9 + h * u1)
        K.bm_rod(tb, a, b, 0.13 - 0.03 * u0, 10, r2=0.11 - 0.03 * u1)
    kit.obj(name + "_trunk", tb, [KC.bark_mat(kit)], col="DRESSING", smooth=True)
    fm = kit.mat("c_frond_dead" if dead else "c_frond", "#6a5a32" if dead else "#2f4a24", 0.7,
                 palette=["#6a5a32", "#7a6a3a", "#5a4a2a"] if dead else ["#2f4a24", "#3a5a2a", "#4a5a2a", "#6a6a34"],
                 rand_tint=0.4)
    fb = K.new_bm()
    for k in range(9):
        a = 2 * math.pi * k / 9 + rng.uniform(-0.2, 0.2)
        L = rng.uniform(1.4, 2.0)
        droop = rng.uniform(0.6, 1.2) * (1.6 if dead else 1.0)
        pts = []
        for i in range(9):
            u = i / 8
            pts.append((top[0] + math.cos(a) * L * u, top[1] + math.sin(a) * L * u,
                        top[2] + 0.5 * u - droop * u * u))
        r = rng.random()
        for i in range(8):
            K.bm_rod(fb, pts[i], pts[i + 1], 0.015, 4, rand=r)
            for s in (-1, 1):
                w = 0.32 * math.sin(math.pi * (i + 0.5) / 8)
                p = pts[i]
                q = (p[0] - math.sin(a) * s * w, p[1] + math.cos(a) * s * w, p[2] - 0.12 * w)
                K.bm_poly_slab(fb, [p, pts[i + 1], q], 0.004, rand=r)
    kit.obj(name + "_fronds", fb, [fm], col="DRESSING")
    return po


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -2.0                                   # dry indoors: no water objects
    tile = kit.mat("c_mall_tile", "#b9b2a4", 0.35, kind="tiles", tile=0.9, bump=0.25, macro=0.7, grime=0.9,
                   rand_tint=0.25)
    kit.wet(tile, wetness=0.5, puddles=0.55, scale=0.25)
    upper_tile = kit.mat("c_mall_tile_up", "#a8a296", 0.4, kind="tiles", tile=0.8, bump=0.25, macro=0.6, grime=0.8,
                         rand_tint=0.25)
    concrete = K.fgm(kit, "concrete")
    wallm = kit.mat("c_mall_wall", "#8a8378", 0.8, kind="plaster", tile=2.5, grime=0.9, streaks=0.9, macro=0.6)
    # ------------------------------------------------------------------ floors, walls, ceilings
    fl = K.new_bm()
    K.bm_box(fl, (0.0, 0.0, -0.15), (36.0, 70.0, 0.3))
    kit.obj("ground_floor", fl, [tile], col="WALK")
    for s in (-1, 1):
        g = K.new_bm()
        K.bm_box(g, (s * 12.5, 0.0, UZ - 0.2), (11.0, 64.0, 0.4))
        K.bm_box(g, (s * 7.1, 0.0, UZ - 0.55), (0.3, 48.0, 0.5), mi=1)                      # fascia
        kit.obj("gallery_floor_%s" % ("e" if s > 0 else "w"), g, [upper_tile, concrete], col="WALK", bevel=0.01)
        for e in (-1, 1):
            g = K.new_bm()
            K.bm_box(g, (s * 3.5, e * 28.0, UZ - 0.2), (7.0, 8.0, 0.4))
            K.bm_box(g, (s * 3.5, e * 24.1, UZ - 0.55), (7.0, 0.3, 0.5), mi=1)
            kit.obj("gallery_end_%s%s" % ("e" if s > 0 else "w", "n" if e > 0 else "s"), g, [upper_tile, concrete],
                    col="WALK", bevel=0.01)
        c = K.new_bm()
        K.bm_box(c, (s * 12.5, 0.0, CZ + 0.2), (11.0, 64.0, 0.4))
        kit.obj("ceiling_%s" % ("e" if s > 0 else "w"), c, [concrete], col="DRESSING")
        w = K.new_bm()
        K.bm_box(w, (s * 18.2, 0.0, CZ / 2), (0.4, 70.0, CZ + 0.8))
        kit.obj("outer_wall_%s" % ("e" if s > 0 else "w"), w, [wallm], col="SOLID")
    for e in (-1, 1):
        c = K.new_bm()
        K.bm_box(c, (0.0, e * 28.5, CZ + 0.2), (14.0, 9.0, 0.4))
        kit.obj("ceiling_end_%s" % ("n" if e > 0 else "s"), c, [concrete], col="DRESSING")
    nw = K.new_bm()                                                          # north end wall
    K.bm_box(nw, (0.0, 34.2, CZ / 2), (36.0, 0.4, CZ + 0.8))
    kit.obj("end_wall_n", nw, [wallm], col="SOLID")
    for s in (-1, 1):                                                        # south wall either side of the doors
        sw = K.new_bm()
        K.bm_box(sw, (s * 11.0, -34.2, CZ / 2), (14.0, 0.4, CZ + 0.8))
        kit.obj("end_wall_s_%s" % ("e" if s > 0 else "w"), sw, [wallm], col="SOLID")
    hd = K.new_bm()
    K.bm_box(hd, (0.0, -34.2, 3.6 + (CZ - 3.6) / 2), (8.0, 0.4, CZ - 3.6 + 0.8))
    kit.obj("entrance_header", hd, [wallm], col="DRESSING")
    # entrance: glass doors and side lights, an exit sign, the car park beyond
    eg = K.new_bm()
    for k in range(6):
        x = -3.4 + 1.36 * k
        K.bm_box(eg, (x, -34.25, 1.8), (0.08, 0.16, 3.6), mi=0)
    K.bm_box(eg, (0.0, -34.25, 3.55), (8.0, 0.16, 0.12))
    K.bm_box(eg, (0.0, -34.25, 2.3), (8.0, 0.12, 0.08))
    for k in range(4):
        K.bm_box(eg, (-1.36 + 0.9 * k, -34.4, 1.1), (0.04, 0.1, 0.5))
    kit.obj("entrance_frames", eg, [kit.mats["c_mall_frame"] if "c_mall_frame" in kit.mats else
                                    kit.mat("c_mall_frame", "#2c2f33", 0.45, kind="rust", tile=1.0, metallic=0.5,
                                            wear=0.25, rand_tint=0.25)], col="SOLID", bevel=0.005)
    egl = K.new_bm()
    K.bm_box(egl, (0.0, -34.22, 1.8), (8.0, 0.02, 3.5))
    go = kit.obj("entrance_glass", egl, [kit.mat("c_door_glass", "#202a30", 0.05, alpha=0.2)], col="DRESSING")
    go.visible_shadow = False
    pk = K.new_bm()
    K.bm_box(pk, (0.0, -80.0, -0.2), (200.0, 90.0, 0.3))
    kit.obj("car_park", pk, [kit.mat("c_asphalt", "#2a2a2c", 0.7, kind="stone", tile=2.0, grime=0.6)], col="DRESSING")
    kit.wet(kit.mats["c_asphalt"], 0.8, 0.6)
    for k, (x, y) in enumerate(((-6.0, -48.0), (9.0, -60.0), (-14.0, -75.0))):
        pl = K.new_bm()
        K.bm_cyl(pl, (x, y, 0.0), 0.12, 8.0, 8)
        K.bm_beam(pl, (x, y, 7.9), (x + 1.2, y, 7.9), 0.1, 0.1)
        kit.obj("lot_pole_%d" % k, pl, [K.fgm(kit, "iron_dark")], col="DRESSING")
        hb = K.new_bm()
        K.bm_box(hb, (x + 1.2, y, 7.75), (0.6, 0.3, 0.12))
        K.glow_obj(kit, "lot_lamp_%d" % k, hb, kit.mat("c_sodium", "#ffb860", 0.3, emit=12.0, emit_color="#ff9a30"),
                   smooth=False)
        if k == 0:
            K.plight(kit, "lot_lamp_light", "SPOT", (x + 1.2, y, 7.6), "#ff9a30", 1400.0, radius=0.2, volume=0.8,
                     spot=(90.0, 0.4), keep=True)
    for k in range(9):                                                       # a dark town skyline beyond the lot
        x = -90.0 + 22.0 * k + rng.uniform(-5, 5)
        h = rng.uniform(10.0, 30.0)
        bb = K.new_bm()
        K.gable_block(bb, x, x + rng.uniform(10, 18), -150.0, -135.0, 0.0, h, rng.uniform(0, 4))
        kit.obj("far_block_%d" % k, bb, [kit.mat("c_far_block", "#121418", 0.9)], col="DRESSING")
        fw = K.new_bm()
        for j in range(rng.randint(2, 6)):
            K.bm_box(fw, (x + rng.uniform(2, 9), -135.2, rng.uniform(2, h - 2)), (1.2, 0.05, 0.9))
        K.glow_obj(kit, "far_block_win_%d" % k, fw, K.fgm(kit, "far_window"), smooth=False)
    # columns down both sides of the void
    colm = kit.mat("c_column", "#cfc8bc", 0.5, kind="plaster", tile=1.0, grime=0.8, streaks=0.7, rand_tint=0.2)
    for s in (-1, 1):
        for k in range(7):
            y = -24.0 + 8.0 * k
            cb = K.new_bm()
            K.bm_cyl(cb, (s * 7.4, y, 0.0), 0.38, CZ, 16)
            K.bm_cyl(cb, (s * 7.4, y, 0.0), 0.5, 0.25, 16)
            K.bm_cyl(cb, (s * 7.4, y, UZ - 0.9), 0.48, 0.35, 16)
            kit.obj("column_%s%d" % ("e" if s > 0 else "w", k), cb, [colm], col="SOLID", bevel=0.01)
    # ------------------------------------------------------------------ storefronts, both levels
    for lvl, (z0, names) in enumerate(((0.0, SHOPS_GROUND), (UZ, SHOPS_UPPER))):
        for side, s in enumerate((-1, 1)):
            for k in range(8):
                y = -24.5 + 7.0 * k
                label = names[side * 8 + k]
                state = rng.choice(["down", "down", "half", "open"])
                sign = "dead"
                if label == "CINEMA":
                    state, sign = "open", "red"
                elif label == "PHARMACY":
                    state, sign = "lit", "lit"
                elif label == "ARCADE":
                    state, sign = "half", "blue"
                elif label == "FOOD COURT":
                    state, sign = "open", "flicker"
                elif label == "TEA":
                    state = "lit"
                yaw = -90.0 if s > 0 else 90.0
                storefront(kit, K, B, "shop_%d%s%d" % (lvl, "e" if s > 0 else "w", k), (s * 12.0, y, z0), yaw,
                           label, state, sign, rng)
    # ------------------------------------------------------------------ railings: gallery edges and the bridge
    for s in (-1, 1):
        K.railing(kit, "rail_%s_s" % ("e" if s > 0 else "w"), [(s * 7.15, -24.0), (s * 7.15, -4.2)], h=1.05,
                  spacing=0.14, post=2.4, z=UZ, iron="iron_dark")
        K.railing(kit, "rail_%s_n" % ("e" if s > 0 else "w"), [(s * 7.15, -0.8), (s * 7.15, 24.0)], h=1.05,
                  spacing=0.14, post=2.4, z=UZ, iron="iron_dark")
    for e in (-1, 1):
        K.railing(kit, "rail_end_%s" % ("n" if e > 0 else "s"), [(-7.0, e * 24.15), (7.0, e * 24.15)], h=1.05,
                  spacing=0.14, post=2.4, z=UZ, iron="iron_dark")
    br = K.new_bm()
    K.bm_box(br, (0.0, -2.5, UZ - 0.2), (14.6, 3.2, 0.4))
    kit.obj("bridge_deck", br, [upper_tile], col="WALK", bevel=0.01)
    bs = K.new_bm()
    K.bm_box(bs, (0.0, -2.5, UZ - 0.6), (14.6, 2.6, 0.4))
    kit.obj("bridge_soffit", bs, [concrete], col="DRESSING")
    K.railing(kit, "rail_bridge_n", [(-7.0, -1.0), (7.0, -1.0)], h=1.05, spacing=0.14, post=2.4, z=UZ, iron="iron_dark")
    for k, (a, b) in enumerate(((-7.0, 1.7), (5.4, 7.0))):                 # the escalators arrive between these
        K.railing(kit, "rail_bridge_s%d" % k, [(a, -4.0), (b, -4.0)], h=1.05, spacing=0.14, post=2.4, z=UZ,
                  iron="iron_dark")
    # ------------------------------------------------------------------ escalators (one running dark, one dead)
    for k, x in enumerate((2.6, 4.5)):
        es = K.new_bm()
        y0, y1 = -14.0, -4.4
        L = math.hypot(y1 - y0, UZ)
        K.bm_beam(es, (x, y0 - 1.0, -0.3), (x, y1, UZ - 0.45), 1.5, 0.9)              # truss
        K.bm_box(es, (x, y0 - 1.6, 0.1), (1.5, 1.6, 0.2))                               # landing plates
        K.bm_box(es, (x, y1 + 0.6, UZ + 0.02), (1.5, 1.4, 0.04))
        n = 28
        for i in range(n):
            if k == 1 and i in (9, 10, 17):
                continue                                                                # missing steps
            u = (i + 0.5) / n
            yy, zz = y0 + (y1 - y0) * u, UZ * u
            K.bm_box(es, (x, yy, zz + 0.1), (1.1, (y1 - y0) / n + 0.02, 0.2), mi=1)
        for sx in (-0.68, 0.68):
            K.bm_beam(es, (x + sx, y0 - 1.0, 0.5), (x + sx, y1 + 0.2, UZ + 0.55), 0.1, 0.9, mi=2)  # balustrade
            K.bm_beam(es, (x + sx, y0 - 1.0, 1.0), (x + sx, y1 + 0.2, UZ + 1.05), 0.09, 0.07, mi=3)  # handrail
        kit.obj("escalator_%d" % k, es, [kit.mat("c_esc_steel", "#7a7e84", 0.35, kind="rust", tile=1.0, metallic=0.8,
                                                  wear=0.4), kit.mat("c_esc_steps", "#3a3c40", 0.45, kind="corrugated",
                                                                     tile=3.0, metallic=0.7),
                                         kit.mat("c_esc_glass", "#2a3438", 0.1, alpha=0.4),
                                         kit.mat("c_handrail_rubber", "#141414", 0.5)], col="SOLID", bevel=0.01)
    # ------------------------------------------------------------------ the skylight over the void
    sk = K.new_bm()
    ridge = CZ + 2.6
    for s in (-1, 1):
        for k in range(33):
            y = -24.0 + 1.5 * k
            K.bm_beam(sk, (s * 7.0, y, CZ), (0.0, y, ridge), 0.08, 0.14)
        for k in range(5):
            u = k / 4
            K.bm_beam(sk, (s * 7.0 * (1 - u), -24.0, CZ + 2.6 * u), (s * 7.0 * (1 - u), 24.0, CZ + 2.6 * u), 0.1, 0.12)
    K.bm_beam(sk, (0.0, -24.0, ridge + 0.05), (0.0, 24.0, ridge + 0.05), 0.2, 0.2)
    for s in (-1, 1):
        K.bm_beam(sk, (s * 7.0, -24.0, CZ - 0.1), (s * 7.0, 24.0, CZ - 0.1), 0.5, 0.4)
    kit.obj("skylight_frame", sk, [K.fgm(kit, "iron_dark")], col="DRESSING")
    sg = K.new_bm()
    broken = set(rng.sample(range(64), 6))
    for s in (-1, 1):
        for k in range(32):
            if (k + (32 if s > 0 else 0)) in broken:
                continue
            y = -24.0 + 1.5 * k
            K.bm_poly_slab(sg, [(s * 7.0, y, CZ), (s * 7.0, y + 1.5, CZ), (0.0, y + 1.5, ridge), (0.0, y, ridge)], 0.01)
    gm = kit.mat("c_skylight_glass", "#3a4a50", 0.08, alpha=0.18, grime=1.0)
    so = kit.obj("skylight_glass", sg, [gm], col="DRESSING")
    so.visible_shadow = False
    for e in (-1, 1):
        eg2 = K.new_bm()
        K.bm_poly_slab(eg2, [(-7.0, e * 24.0, CZ), (7.0, e * 24.0, CZ), (0.0, e * 24.0, ridge)], 0.2)
        kit.obj("skylight_gable_%d" % e, eg2, [concrete], col="DRESSING")
    # moonlight through the skylight: a cool keep-colour sun, raked so its shafts fall across the void
    sun = K.plight(kit, "moon_shafts", "SUN", (0.0, 0.0, 30.0), "#a8c0ff", 1.6, keep=True, volume=1.0,
                   rot=_aim((8.0, -14.0, 30.0), (0.0, 0.0, 0.0)))
    sun.data.angle = 0.01
    # ------------------------------------------------------------------ the dry fountain by the entrance
    fc = (0.0, -21.0)
    fo = K.new_bm()
    n = 24
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        for rr, hh, ww in ((3.0, 0.6, 0.35),):
            p = (fc[0] + rr * math.cos((a0 + a1) / 2), fc[1] + rr * math.sin((a0 + a1) / 2), hh / 2)
            K.bm_box(fo, p, (ww, 2 * rr * math.sin(math.pi / n) + 0.02, hh), rot_z=(a0 + a1) / 2)
    K.bm_cyl(fo, (fc[0], fc[1], 0.0), 2.9, 0.12, 32, mi=1)
    K.bm_cyl(fo, (fc[0], fc[1], 0.0), 0.5, 1.4, 16)
    K.bm_cyl(fo, (fc[0], fc[1], 1.4), 1.3, 0.18, 24, r2=1.4)
    K.bm_cyl(fo, (fc[0], fc[1], 1.58), 0.3, 1.0, 12)
    K.bm_cyl(fo, (fc[0], fc[1], 2.58), 0.7, 0.14, 20, r2=0.8)
    K.bm_ball(fo, (fc[0], fc[1], 3.0), 0.3, 12, 8)
    kit.obj("fountain", fo, [kit.mat("c_fountain_stone", "#bab2a2", 0.55, kind="stone", tile=1.0, grime=1.0,
                                     streaks=1.0, macro=0.6),
                             kit.mat("c_fountain_tile", "#2f6a7a", 0.3, kind="tiles", tile=0.3, grime=1.0, macro=0.8)],
            col="SOLID", bevel=0.02)
    lit = B.bm("c_litter", [kit.mat("c_paper", "#d8d2c0", 0.8, palette=["#d8d2c0", "#c8a870", "#8a8a8a", "#b84a3a"],
                                    rand_tint=0.4)], shadow=True)
    for k in range(40):                                                     # coins and leaves in the dry basin
        a, rr = rng.uniform(0, 2 * math.pi), rng.uniform(0.7, 2.7)
        K.bm_box(lit, (fc[0] + rr * math.cos(a), fc[1] + rr * math.sin(a), 0.13), (0.12, 0.09, 0.005),
                 rot_z=rng.uniform(0, 3), rand=rng.random())
    # ------------------------------------------------------------------ palms, benches, cart, litter, banner
    for k, (x, y, dead) in enumerate(((-5.5, -12.0, False), (5.8, 8.0, True), (-5.6, 24.5, False),
                                      (5.6, 22.0, False), (-10.0, -16.0, True), (10.0, 14.0, False))):
        palm(kit, K, "palm_%d" % k, x, y, UZ if abs(x) > 8 else 0.0, rng.uniform(2.4, 3.4), dead, rng)
    bnm = kit.mat("c_bench_wood", "#6a4a32", 0.7, kind="wood", tile=1.0, rand_tint=0.3, grime=0.6)
    for k, (x, y, yaw, tipped) in enumerate(((5.5, 2.0, 90, False), (-5.8, -6.0, 90, False), (5.0, 16.0, 70, True))):
        bf = K.LF((x, y, 0.0), yaw)
        bb = K.new_bm()
        for j in range(3):
            bf.box(bb, (0.0, -0.2 + 0.2 * j, 0.45), (1.8, 0.16, 0.05), rand=rng.random())
        for j in range(3):
            bf.box(bb, (0.0, 0.28, 0.65 + 0.16 * j), (1.8, 0.04, 0.12), rand=rng.random())
        for xx in (-0.8, 0.8):
            bf.box(bb, (xx, 0.0, 0.22), (0.06, 0.55, 0.44), mi=1)
        kit.obj("bench_%d" % k, bb, [bnm, K.fgm(kit, "iron_dark")], col="SOLID", bevel=0.005)
    cart = K.new_bm()
    cf = K.LF((-5.0, -8.5, 0.0), 35.0)
    for zz in (0.55, 1.0):
        for s in (-1, 1):
            cf.rod(cart, (s * 0.28, -0.45, zz), (s * 0.28, 0.45, zz), 0.01, 4)
        cf.rod(cart, (-0.28, -0.45, zz), (0.28, -0.45, zz), 0.01, 4)
        cf.rod(cart, (-0.28, 0.45, zz), (0.28, 0.45, zz), 0.01, 4)
    for j in range(9):
        y = -0.45 + 0.1125 * j
        for s in (-1, 1):
            cf.rod(cart, (s * 0.28, y, 0.55), (s * 0.28, y, 1.0), 0.006, 4)
    for xx in (-0.25, 0.25):
        for yy in (-0.4, 0.4):
            cf.rod(cart, (xx, yy, 0.12), (xx, yy, 0.55), 0.012, 4)
            cf.rod(cart, (xx, yy - 0.04, 0.06), (xx, yy + 0.04, 0.06), 0.06, 8)
    cf.rod(cart, (-0.3, 0.55, 1.05), (0.3, 0.55, 1.05), 0.02, 6)
    kit.obj("shopping_cart", cart, [kit.mat("c_chrome", "#b8bcc0", 0.25, metallic=0.9, wear=0.4)], col="SOLID")
    for k in range(260):                                                    # paper, cans, leaves, glass shards
        x, y = rng.uniform(-11.5, 11.5), rng.uniform(-32.0, 32.0)
        if math.hypot(x - fc[0], y - fc[1]) < 3.3:
            continue
        if rng.random() < 0.8:
            K.bm_box(lit, (x, y, 0.005), (rng.uniform(0.08, 0.3), rng.uniform(0.06, 0.25), 0.004),
                     rot_z=rng.uniform(0, 3), rand=rng.random())
        else:
            K.bm_cyl(lit, (x, y, 0.035), 0.033, 0.12, 8, rand=rng.random())
    for k in range(60):                                                     # litter on the upper gallery
        s = rng.choice((-1, 1))
        x, y = s * rng.uniform(7.5, 11.5), rng.uniform(-30.0, 30.0)
        K.bm_box(lit, (x, y, UZ + 0.005), (rng.uniform(0.08, 0.3), rng.uniform(0.06, 0.25), 0.004),
                 rot_z=rng.uniform(0, 3), rand=rng.random())
    ban = K.new_bm()
    K.bm_box(ban, (0.0, 0.0, -1.0), (5.0, 0.03, 2.0))
    bo = kit.obj("sale_banner", ban, [kit.mat("c_banner", "#b82a2a", 0.8, kind="fabric", tile=1.0, grime=0.7)],
                 col="DRESSING")
    bo.location = (0.0, 16.0, CZ + 1.2)
    bo["flap"] = 5.0
    K.sign_text(kit, "sale_banner_text", "EVERYTHING MUST GO", (0.0, 15.97, CZ + 0.15), 0.0, 0.32,
                kit.mat("c_banner_letters", "#f2e8d0", 0.7), fit=4.4)
    for k, w in enumerate((-2.4, 2.4)):
        kit.rope("banner_wire_%d" % k, [(w, 16.0, CZ + 1.2), (w * 1.2, 16.0, ridge - 0.4)], 0.008, K.fgm(kit, "wire"))
    # ------------------------------------------------------------------ hanging lights, exit signs, vending
    for k, (x, y, z, state) in enumerate(((-9.5, -12.0, CZ - 0.6, "lit"), (9.5, 6.0, CZ - 0.6, "flicker"),
                                          (-9.5, 18.0, CZ - 0.6, "sway"), (9.5, -20.0, UZ - 0.9, "lit"))):
        fx = K.new_bm()
        K.bm_box(fx, (0.0, 0.0, -0.6), (0.35, 1.6, 0.12))
        for dy in (-0.7, 0.7):
            K.bm_rod(fx, (0.0, dy, -0.55), (0.0, dy, 0.0), 0.006, 4)
        fo2 = kit.obj("tube_fixture_%d" % k, fx, [K.fgm(kit, "iron_dark")], col="DRESSING")
        fo2.location = (x, y, z)
        tb = K.new_bm()
        K.bm_rod(tb, (0.0, -0.75, -0.68), (0.0, 0.75, -0.68), 0.03, 8)
        to = K.glow_obj(kit, "tube_%d" % k, tb, K.flicker_mat(kit, "tube_%d" % k, "tube") if state == "flicker"
                        else K.fgm(kit, "tube"))
        to.parent = fo2
        lt = K.plight(kit, "tube_light_%d" % k, "POINT", (0.0, 0.0, -0.8), "#e0f0ff", 110.0, radius=0.3, volume=0.5,
                      keep=True)
        lt.parent = fo2
        if state == "flicker":
            for o in (to, lt):
                o["emit_flicker"], o["phase"] = 0.95, 2.2
        if state == "sway":
            fo2["sway"] = 7.0
    for k, (x, y, z, yaw) in enumerate(((0.0, -33.9, 3.9, 0.0), (-17.9, 20.0, 2.6, 90.0), (0.0, 33.9, UZ + 2.4, 180.0))):
        ex = K.new_bm()
        K.bm_box(ex, (0.0, 0.0, 0.0), (0.7, 0.1, 0.28))
        eo = K.glow_obj(kit, "exit_sign_%d" % k, ex, kit.mat("c_exit_green", "#b8ffcc", 0.3, emit=6.0,
                                                            emit_color="#2aff7a"), smooth=False)
        eo.location = (x, y, z)
        eo.rotation_euler = (0.0, 0.0, math.radians(yaw))
        K.sign_text(kit, "exit_sign_text_%d" % k, "EXIT", (x, y - 0.06 * math.cos(math.radians(yaw)) +
                                                           0.0, z), yaw, 0.16, kit.mat("c_exit_letters", "#0a2a14", 0.5),
                    fit=0.5)
        K.plight(kit, "exit_light_%d" % k, "POINT", (x, y - 0.4 * math.cos(math.radians(yaw)), z - 0.2), "#3aff8a",
                 18.0, radius=0.2, volume=0.5, keep=True)
    vm = K.new_bm()
    K.bm_box(vm, (-11.0, 7.5, 0.95), (0.9, 0.8, 1.9))
    kit.obj("vending_machine", vm, [kit.mat("c_vend_red", "#a8201c", 0.4, wear=0.3)], col="SOLID", bevel=0.02)
    vg = K.new_bm()
    K.bm_box(vg, (-10.54, 7.5, 1.1), (0.02, 0.6, 1.3))
    K.glow_obj(kit, "vending_front", vg, kit.mat("c_vend_glow", "#e8f8ff", 0.2, emit=5.0, emit_color="#cfe8ff"),
               smooth=False)
    K.plight(kit, "vending_light", "POINT", (-10.0, 7.5, 1.2), "#cfe8ff", 40.0, radius=0.4, volume=0.4, keep=True)
    # recessed emergency panels under the gallery soffits and in the upper-level ceiling: half are dead
    for k, (x, y, z, st) in enumerate(((-10.5, -18.0, UZ - 0.42, "on"), (-10.5, 4.0, UZ - 0.42, "on"),
                                       (-10.5, 20.0, UZ - 0.42, "dead"), (10.5, -10.0, UZ - 0.42, "on"),
                                       (10.5, 12.0, UZ - 0.42, "flicker"), (10.5, 26.0, UZ - 0.42, "on"),
                                       (-12.0, -2.0, CZ - 0.02, "on"), (12.0, 20.0, CZ - 0.02, "on"),
                                       (-12.0, 24.0, CZ - 0.02, "dead"))):
        pb = K.new_bm()
        K.bm_box(pb, (x, y, z - 0.03), (1.3, 0.7, 0.06))
        nm = "soffit_panel_%d" % k
        if st == "dead":
            kit.obj(nm, pb, [kit.mat("c_panel_dead", "#9a9a94", 0.4)], col="DRESSING")
            continue
        m = K.flicker_mat(kit, nm, "tube") if st == "flicker" else kit.mat("c_soffit_panel", "#e8f0ff", 0.3,
                                                                                emit=2.5, emit_color="#dce8ff")
        po = K.glow_obj(kit, nm, pb, m, smooth=False)
        lt = K.plight(kit, nm + "_light", "AREA", (x, y, z - 0.12), "#dce8ff", 160.0, size=1.2, volume=0.3,
                      rot=(0.0, 0.0, 0.0), keep=(k % 2 == 0))
        if st == "flicker":
            for o in (po, lt):
                o["emit_flicker"], o["phase"] = 0.9, 4.1
    # dust in the shafts: slow drifting motes
    for k in range(5):
        db = K.new_bm()
        for i in range(140):
            K.bm_ball(db, (rng.gauss(0, 2.5), rng.gauss(0, 6.0), rng.uniform(0.5, 9.0)), rng.uniform(0.008, 0.02), 4, 3)
        do = kit.obj("dust_%d" % k, db, [kit.mat("c_dust_mote", "#d8d0c0", 0.6, emit=0.4, emit_color="#e8e0d0")],
                     col="DRESSING")
        do.location = (rng.uniform(-5, 5), -18.0 + 9.0 * k, 0.0)
        do.visible_shadow = False
        do["drift"] = 0.8
    B.flush()
    # ------------------------------------------------------------------ anchors
    kit.spawn("atrium", (-3.5, 3.0, 0.0), 0.0)
    kit.spawn("fountain", (-4.2, -17.0, 0.0), 0.0)
    kit.spawn("gallery_w", (-9.5, 11.0, UZ), -90.0)
    kit.spawn("bridge", (-1.0, -2.5, UZ), 0.0)
    kit.spawn("entrance", (1.5, -31.0, 0.0), 0.0)
    wolf = (-2.0, 13.0, 2.8)
    kit.waypoint("crane_establish", (-5.5, -27.0, 9.2), (-2.0, 10.0, 2.0), 22)
    kit.waypoint("atrium_glide", (-4.0, -15.5, 1.8), (-2.0, 6.0, 2.2), 26)
    kit.waypoint("ots_atrium", (-2.75, 1.75, 2.3), wolf, 32)
    kit.waypoint("low_tiles", (1.5, 4.0, 0.25), (-2.0, 13.0, 3.0), 20)
    kit.waypoint("reveal_gallery", (-7.8, 3.5, 7.5), (-2.0, 13.0, 2.6), 24)
    kit.waypoint("bridge_view", (-3.0, -2.5, 7.0), (-2.0, 13.0, 2.5), 26)
    K.audit(kit, [("creature zone", (-5.0, 4.0, 0.1), (1.0, 22.0, 6.0), "SOLID")],
            sights=[("ots -> wolf", kit.waypoints["ots_atrium"]["pos"], wolf),
                    ("low -> wolf", kit.waypoints["low_tiles"]["pos"], wolf),
                    ("gallery -> wolf", kit.waypoints["reveal_gallery"]["pos"], wolf)])
    return {"name": "Abandoned two-level shopping mall, moonlight through the skylight", "recommended_lighting":
            "moody_interior"}
