"""suburban_cul_de_sac: a quiet 1980s cul-de-sac at dusk. A short street runs north from the south edge into a
round turnaround; five different two-storey houses stand around the bulb, each turned to face its centre: lap
siding in a different colour, a front porch with columns, a railing of individual balusters and a hanging bench
swing, an attached garage with a sectional door and a light over it, a concrete driveway, a paver walk, eaves
gutters and swan-necked downpipes, brick chimneys and foundations, shutters, and lit windows (warm rooms, blinds,
two blue TV glows that stutter). Lawns with clipped shrubs and two rotating sprinklers, mailboxes on posts with
red flags, wheelie bins at the kerb, a parked car, a basketball hoop over one driveway and a kid's bike dropped
on the sidewalk with its front wheel still turning. Cobra-head streetlights (sodium; one cold mercury light that
stutters), telegraph poles and sagging wires, back-yard privacy fences, garden trees, a treeline behind the
houses, a water tower with a blinking beacon and low hills on the skyline. Cameras look north up the street into
the bulb, where the stilt walker stands over the cars."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
O = (0.0, 22.0)          # centre of the turnaround
R_ROAD, R_WALK, R_HOUSE = 13.0, 14.8, 25.5
ST_X = 5.0               # half width of the straight street

HOUSES = [  # theta (deg about O), width, depth, siding, trim, door, garage side, roof colour, lit, tv window
    dict(th=18.0, w=8.6, d=8.5, siding="#8a9a8c", trim="#efe9dc", door="#6a2222", gside=1, roof="#3a3836",
         shutters="open", tv=None, hoop=False),
    dict(th=54.0, w=9.2, d=9.0, siding="#c9b48e", trim="#f2ede2", door="#24405a", gside=-1, roof="#463b33",
         shutters=None, tv=(1, 0), hoop=True),
    dict(th=90.0, w=9.6, d=9.0, siding="#5f6f86", trim="#e6e4dc", door="#a8862c", gside=1, roof="#2e3034",
         shutters="open", tv=None, hoop=False),
    dict(th=126.0, w=8.8, d=8.5, siding="#a3786a", trim="#efe6d6", door="#2c3a2c", gside=-1, roof="#3b3330",
         shutters="closed", tv=(0, 2), hoop=False),
    dict(th=162.0, w=9.0, d=9.0, siding="#d8d2bf", trim="#ffffff", door="#3a2a5a", gside=1, roof="#393a3e",
         shutters=None, tv=None, hoop=False),
]


def polar(r, th, z=0.0):
    return (O[0] + r * math.cos(th * D2R), O[1] + r * math.sin(th * D2R), z)


def _mats(kit, K):
    M = {}
    M["grass"] = KA.ground_material(kit, "cs_lawn", "#1d2a14", "#2a3a1c", "#3c4d27", 0.9, 0.45, 0.45, tufts=1.0)
    M["asphalt"] = kit.wet(KA.ground_material(kit, "cs_asphalt", "#1b1c1e", "#26272a", "#323336", 0.75, 0.9, 0.3,
                                              speck="#4a4a4c"), 0.35, 0.05, 0.5)
    M["concrete"] = kit.wet(kit.mat("cs_concrete", "#8d8a84", 0.82, kind="tiles", tile=0.45, bump=0.25,
                                    rand_tint=0.12, streaks=0.4), 0.35, 0.15, 0.4)
    M["paver"] = kit.mat("cs_paver", "#7a6a5c", 0.85, kind="cobble", tile=1.2, bump=0.4, rand_tint=0.3, moss=0.3)
    M["kerb"] = kit.mat("cs_kerb", "#9c9890", 0.8, kind="stone", tile=0.8, bump=0.3, rand_tint=0.2)
    M["brick"] = kit.mat("cs_brick", "#7d4a3a", 0.86, kind="brick", tile=1.0, bump=0.45, rand_tint=0.2, moss=0.2)
    M["metal"] = kit.mat("cs_gutter", "#d8d6cf", 0.45, kind="rust", tile=0.6, metallic=0.4, wear=0.25)
    M["glass"] = K.fgm(kit, "glass_dark")
    M["fence"] = kit.mat("cs_fence", "#5e4c3a", 0.85, kind="wood", tile=0.6, bump=0.45, rand_tint=0.4, moss=0.25)
    M["pole"] = kit.mat("cs_pole", "#4a3f34", 0.85, kind="wood", tile=0.5, bump=0.5, rand_tint=0.3)
    M["steel"] = kit.mat("cs_steel", "#6a6e72", 0.45, kind="rust", tile=0.8, metallic=0.6, wear=0.35, rand_tint=0.2)
    M["shrub"] = KA.mat(kit, "cs_shrub", "#1f2e18", 0.9, kind="stone", tile=0.3, bump=0.8, rand_tint=0.45)
    M["mailbox"] = kit.mat("cs_mailbox", "#2a2e34", 0.4, kind="rust", tile=0.5, metallic=0.5, wear=0.4,
                           rand_tint=0.6)
    M["red"] = kit.mat("cs_red", "#b02a22", 0.45)
    M["bin"] = kit.mat("cs_bin", "#2d4a33", 0.6, rand_tint=0.5)
    M["white"] = kit.mat("cs_white", "#e8e6e0", 0.5, kind="painted_wood", tile=1.0, wear=0.3)
    M["orange"] = kit.mat("cs_orange", "#d0501a", 0.5)
    M["rubber"] = kit.mat("cs_rubber", "#141414", 0.75)
    return M


# ================================================================================================ the houses
def house(kit, K, B, M, rng, i, spec, px, py):
    """Two-storey house facing -y with its front wall at y = py, centred on x = px; garage to spec.gside."""
    w, d, gs = spec["w"], spec["d"], spec["gside"]
    h, rh = 5.9, 2.6
    x0, x1, yf, yb = px - w / 2, px + w / 2, py, py + d
    wall = kit.mat("cs_siding_%d" % i, spec["siding"], 0.72, kind="siding", tile=1.0, bump=0.35, rand_tint=0.15,
                   streaks=0.35, moss=0.15)
    trim = kit.mat("cs_trim_%d" % i, spec["trim"], 0.5, kind="painted_wood", tile=1.0, wear=0.25)
    roof = kit.mat("cs_roof_%d" % i, spec["roof"], 0.85, kind="tiles", tile=2.6, bump=0.6, rand_tint=0.25,
                   moss=0.35, streaks=0.3)
    door = kit.mat("cs_door_%d" % i, spec["door"], 0.4, kind="painted_wood", tile=1.0, wear=0.2)
    mats = [wall, trim, roof, M["glass"], door, M["brick"], M["metal"]]
    bm = K.new_bm()
    K.bm_box(bm, (px, yf + d / 2, h / 2 + 0.4), (w, d, h - 0.8 + 0.01))
    K.bm_box(bm, (px, yf + d / 2, 0.22), (w + 0.12, d + 0.12, 0.44), mi=5)                 # brick foundation
    ov, t, ym, rz = 0.45, 0.14, yf + d / 2, h + rh
    K.bm_slab(bm, ((x0 - ov, yf - ov, h - 0.12), (x1 + ov, yf - ov, h - 0.12), (x1 + ov, ym, rz), (x0 - ov, ym, rz)),
              t, 2)
    K.bm_slab(bm, ((x1 + ov, yb + ov, h - 0.12), (x0 - ov, yb + ov, h - 0.12), (x0 - ov, ym, rz), (x1 + ov, ym, rz)),
              t, 2)
    for xx in (x0, x1):
        pts = [(xx, yf, h), (xx, yb, h), (xx, ym, rz - 0.05)]
        K.bm_prism(bm, pts if xx == x1 else list(reversed(pts)), 0)
    K.bm_box(bm, (px, ym, rz + 0.04), (w + 2 * ov + 0.05, 0.22, 0.1), mi=1)                 # ridge cap
    K.bm_box(bm, (px, yf - ov - 0.02, h - 0.2), (w + 2 * ov, 0.05, 0.2), mi=1)              # fascia
    K.bm_box(bm, (px, yb + ov + 0.02, h - 0.2), (w + 2 * ov, 0.05, 0.2), mi=1)
    for xx in (x0 - 0.02, x1 + 0.02):                                                     # rake boards
        for s in (-1, 1):
            a = Vector((xx, ym + s * (d / 2 + ov), h - 0.1))
            b = Vector((xx, ym, rz + 0.02))
            K.bm_beam(bm, tuple(a), tuple(b), 0.06, 0.2, mi=1)
    for xx in (x0 + 0.07, x1 - 0.07):
        K.bm_box(bm, (xx, yf - 0.04, h / 2 + 0.2), (0.16, 0.09, h - 0.4), mi=1)               # corner boards
    K.bm_box(bm, (px, yf - 0.04, 3.05), (w, 0.08, 0.18), mi=1)                             # frieze between floors
    K.gutter(bm, x0 - ov, x1 + ov, yf - ov - 0.1, h - 0.1, 6)
    K.downpipe(bm, x0 + 0.35 if gs > 0 else x1 - 0.35, yf - ov - 0.1, yf, h - 0.1, 6)
    cx = px + gs * (-w * 0.3)
    K.bm_box(bm, (cx, ym + d * 0.22, rz - 0.4), (0.7, 0.6, 2.4), mi=5)                     # chimney
    K.bm_box(bm, (cx, ym + d * 0.22, rz + 0.83), (0.82, 0.72, 0.1), mi=1)
    # windows: 3 up, 2 down + door; styles from rng and the tv slot
    tv = spec.get("tv")
    ups = [px - w * 0.33, px, px + w * 0.33]
    downs = [px - w * 0.3, px + w * 0.3]
    door_x = px
    tvs = []
    for fl, xs, zc in ((1, ups, 4.45), (0, downs, 1.55)):
        for k, x in enumerate(xs):
            if tv and tv == (fl, k):
                K.window(kit, B, bm, x, yf, zc, 1.15 if fl == 0 else 0.95, 1.4, style="dark",
                         shutters=spec["shutters"], tag="cs%d_%d%d" % (i, fl, k))
                tvs.append((x, zc, 1.15 if fl == 0 else 0.95))
                continue
            st = rng.choice(["warm", "warm", "blinds", "dark", "warm"])
            K.window(kit, B, bm, x, yf, zc, 1.15 if fl == 0 else 0.95, 1.4, style=st, shutters=spec["shutters"],
                     tag="cs%d_%d%d" % (i, fl, k))
    for k, (x, zc, ww) in enumerate(tvs):                                    # the TV glow: cold, stuttering
        tb = K.new_bm()
        K.bm_box(tb, (x, yf - 0.035, zc), (ww - 0.02, 0.01, 1.38))
        ob = K.glow_obj(kit, "tv_glow_%d_%d" % (i, k), tb, KA.flick_mat(kit, "tv_%d_%d" % (i, k), "#9fb8ff", 4.5,
                                                                       "#6f8fff"), smooth=False)
        ob["emit_flicker"], ob["phase"] = 0.8, 1.3 * i + k
        lt = K.plight(kit, "tv_light_%d_%d" % (i, k), "POINT", (x, yf - 0.6, zc), "#7f9fff", 30.0, radius=0.3,
                      volume=0.4, keep=True)
        lt["emit_flicker"], lt["phase"] = 0.8, 1.3 * i + k
    # door: panelled, sidelights, glowing transom
    K.bm_box(bm, (door_x, yf - 0.04, 0.44 + 1.05), (0.95, 0.06, 2.1), mi=4)
    for dz in (0.75, 1.5):
        for dx in (-0.2, 0.2):
            K.bm_box(bm, (door_x + dx, yf - 0.075, 0.44 + dz), (0.3, 0.02, 0.55), mi=4)
    K.bm_box(bm, (door_x + 0.32, yf - 0.09, 0.44 + 1.05), (0.06, 0.05, 0.06), mi=6)         # knob
    for dx in (-0.75, 0.75):
        K.bm_box(bm, (door_x + dx, yf - 0.03, 0.44 + 1.05), (0.34, 0.04, 1.9), mi=3)
        K.bm_box(bm, (door_x + dx, yf - 0.06, 0.44 + 1.05), (0.44, 0.06, 2.0), mi=1)
    gb = K.new_bm()
    K.bm_box(gb, (door_x, yf - 0.045, 0.44 + 2.28), (1.9, 0.03, 0.3))
    K.glow_obj(kit, "transom_%d" % i, gb, KA.emit_mat(kit, "cs_transom", "#ffe0a8", 5.0, "#ffb860"), smooth=False)
    kit.obj("house_%d" % i, bm, mats, col="SOLID", bevel=0.01)
    for sd in (-1, 1):                                          # side walls: windows built on a -y wall, turned
        xs_ = x1 if sd > 0 else x0

        def side(Bp2, sd=sd, xs_=xs_):
            sb = K.new_bm()
            for fl, zc in ((1, 4.45), (0, 1.55)):
                if fl == 0 and sd == gs:
                    continue                                    # the garage covers this side downstairs
                for a in ((-1.6, 1.6) if fl == 1 else (0.0,)):
                    st = rng.choice(["warm", "dark", "dark", "blinds"])
                    K.window(kit, Bp2, sb, xs_ + a, yf + d / 2, zc, 0.9, 1.3, style=st, tag="cs%d_s%d%d" % (i, sd, fl))
            kit.obj("house_side_%d_%d" % (i, sd), sb, mats, col="DRESSING", bevel=0.006)
        KA.turned(kit, (xs_, yf + d / 2, 0.0), 90.0 * sd, side)
    porch(kit, K, B, M, rng, i, px, yf, trim, wall)
    garage(kit, K, B, M, rng, i, spec, (x1 if gs > 0 else x0), yf, gs, wall, trim, roof)
    # front walk, shrubs under the windows
    pv = B.bm("cs_pavers", [M["paver"]], col="DRESSING")
    y = yf - 2.9
    while y > yf - 10.7:
        for dx in (-0.45, 0.0, 0.45):
            K.bm_box(pv, (door_x + dx + rng.uniform(-0.03, 0.03), y, 0.02), (0.42, 0.58, 0.05), rand=rng.random())
        y -= 0.62
    sb = B.bm("cs_shrubs", [M["shrub"]], col="DRESSING", smooth=True)
    for x in downs:
        for k in range(3):
            K.bm_ball(sb, (x + (k - 1) * 0.6, yf - 0.6 + rng.uniform(-0.1, 0.1), 0.35), rng.uniform(0.38, 0.5), 10, 7,
                      rand=rng.random(), scale=(1.0, 0.85, 0.8))


def porch(kit, K, B, M, rng, i, px, yf, trim, wall):
    pw, pd, ph, rz = 4.6, 2.4, 0.44, 2.85
    bm = K.new_bm()
    K.bm_box(bm, (px, yf - pd / 2, ph / 2), (pw, pd, ph), mi=2)                                # deck on brick
    K.bm_box(bm, (px, yf - pd / 2, ph + 0.02), (pw + 0.1, pd + 0.1, 0.05), mi=0)
    for k in range(3):                                                                       # steps
        K.bm_box(bm, (px, yf - pd - 0.18 - 0.3 * k, ph - 0.15 * (k + 1) + 0.07), (1.5, 0.32, 0.15), mi=0)
    cols = [px - pw / 2 + 0.15, px - 0.9, px + 0.9, px + pw / 2 - 0.15]
    for x in cols:
        K.bm_box(bm, (x, yf - pd + 0.15, ph + (rz - ph) / 2), (0.18, 0.18, rz - ph), mi=0)
        K.bm_box(bm, (x, yf - pd + 0.15, ph + 0.12), (0.28, 0.28, 0.24), mi=0)
        K.bm_box(bm, (x, yf - pd + 0.15, rz - 0.08), (0.28, 0.28, 0.16), mi=0)
    K.bm_slab(bm, ((px - pw / 2 - 0.3, yf - pd - 0.3, rz), (px + pw / 2 + 0.3, yf - pd - 0.3, rz),
                   (px + pw / 2 + 0.3, yf, rz + 0.55), (px - pw / 2 - 0.3, yf, rz + 0.55)), 0.12, 1)
    K.bm_box(bm, (px, yf - pd - 0.32, rz - 0.05), (pw + 0.62, 0.06, 0.22), mi=0)               # fascia
    K.bm_box(bm, (px, yf - pd + 0.15, rz - 0.18), (pw, 0.18, 0.2), mi=0)                        # beam
    kit.obj("porch_%d" % i, bm, [trim, kit.mat("cs_shingle_%d" % i, "#2e2c2a", 0.85, kind="tiles", tile=2.6,
                                                 bump=0.6, rand_tint=0.25, moss=0.3), M["brick"]],
            col="DRESSING", bevel=0.008)
    rb = B.bm("cs_porch_rail_%d" % i, [trim], col="DRESSING", bevel=0.003)
    yr = yf - pd + 0.15
    for a, b in ((cols[0], cols[1]), (cols[2], cols[3])):                                     # front runs
        K.bm_box(rb, ((a + b) / 2, yr, ph + 0.92), (b - a, 0.1, 0.06))
        K.bm_box(rb, ((a + b) / 2, yr, ph + 0.12), (b - a, 0.08, 0.05))
        x = a + 0.17
        while x < b - 0.1:
            K.bm_box(rb, (x, yr, ph + 0.52), (0.04, 0.04, 0.76), rand=rng.random())
            x += 0.13
    for x in (cols[0], cols[3]):                                                               # side runs
        K.bm_box(rb, (x, yr + (pd - 0.15) / 2, ph + 0.92), (0.1, pd - 0.15, 0.06))
        K.bm_box(rb, (x, yr + (pd - 0.15) / 2, ph + 0.12), (0.08, pd - 0.15, 0.05))
        y = yr + 0.17
        while y < yf - 0.08:
            K.bm_box(rb, (x, y, ph + 0.52), (0.04, 0.04, 0.76), rand=rng.random())
            y += 0.13
    # the porch swing hangs from the ceiling on chains and drifts
    sw = K.new_bm()
    K.bm_box(sw, (0.0, 0.0, -1.85), (1.3, 0.45, 0.05))
    K.bm_box(sw, (0.0, 0.2, -1.6), (1.3, 0.05, 0.45))
    for dx in (-0.62, 0.62):
        K.bm_box(sw, (dx, 0.0, -1.72), (0.05, 0.45, 0.25))
        K.bm_rod(sw, (dx, -0.15, 0.0), (dx, -0.15, -1.85), 0.008, 4)
        K.bm_rod(sw, (dx, 0.18, 0.0), (dx, 0.18, -1.6), 0.008, 4)
    so = kit.obj("porch_swing_%d" % i, sw, [trim], col="DRESSING")
    so.location = (px - pw / 2 + 0.95, yf - 0.6, rz + 0.25)
    so["sway"] = 4.0
    K.wall_lantern(kit, "porch_lantern_%d" % i, px + 1.15, yf, 2.25, energy=18.0)


def garage(kit, K, B, M, rng, i, spec, xw, yf, gs, wall, trim, roof):
    gw, gd, gh, grh = 6.0, 7.0, 3.1, 1.7
    xa, xb = (xw, xw + gs * gw)
    x0, x1 = min(xa, xb), max(xa, xb)
    gy = yf + 0.6
    xc = (x0 + x1) / 2
    bm = K.new_bm()
    K.bm_box(bm, (xc, gy + gd / 2, gh / 2), (gw, gd, gh))
    ov, ym, rz = 0.35, gy + gd / 2, gh + grh
    K.bm_slab(bm, ((x0 - ov, gy - ov, gh - 0.1), (x1 + ov, gy - ov, gh - 0.1), (x1 + ov, ym, rz), (x0 - ov, ym, rz)),
              0.14, 2)
    K.bm_slab(bm, ((x1 + ov, gy + gd + ov, gh - 0.1), (x0 - ov, gy + gd + ov, gh - 0.1), (x0 - ov, ym, rz),
                   (x1 + ov, ym, rz)), 0.14, 2)
    for xx in (x0, x1):
        pts = [(xx, gy, gh), (xx, gy + gd, gh), (xx, ym, rz - 0.05)]
        K.bm_prism(bm, pts if xx == x1 else list(reversed(pts)), 0)
    K.bm_box(bm, (xc, gy - ov - 0.02, gh - 0.18), (gw + 2 * ov, 0.05, 0.18), mi=1)
    K.gutter(bm, x0 - ov, x1 + ov, gy - ov - 0.1, gh - 0.08, 3)
    # sectional door with grooves and a row of little windows
    dw, dh = 4.8, 2.25
    K.bm_box(bm, (xc, gy - 0.03, dh / 2), (dw, 0.05, dh), mi=1)
    for k in range(1, 4):
        K.bm_box(bm, (xc, gy - 0.06, dh * k / 4), (dw, 0.02, 0.03), mi=0)
    for k in range(6):
        K.bm_box(bm, (xc - dw / 2 + (k + 0.5) * dw / 6, gy - 0.06, dh * 0.82), (0.55, 0.02, 0.3), mi=4)
    for dx in (-dw / 2 - 0.08, dw / 2 + 0.08):
        K.bm_box(bm, (xc + dx, gy - 0.05, dh / 2 + 0.05), (0.14, 0.1, dh + 0.1), mi=1)
    K.bm_box(bm, (xc, gy - 0.05, dh + 0.1), (dw + 0.3, 0.1, 0.14), mi=1)
    kit.obj("garage_%d" % i, bm, [wall, trim, roof, M["metal"], M["glass"]], col="SOLID", bevel=0.008)
    # light over the door
    lb = K.new_bm()
    K.bm_box(lb, (xc, gy - 0.1, dh + 0.55), (0.18, 0.12, 0.26))
    kit.obj("garage_lamp_%d" % i, lb, [K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.003)
    gl = K.new_bm()
    K.bm_box(gl, (xc, gy - 0.18, dh + 0.52), (0.13, 0.05, 0.18))
    K.glow_obj(kit, "garage_lamp_glass_%d" % i, gl, K.fgm(kit, "globe_warm"), smooth=False)
    K.plight(kit, "garage_light_%d" % i, "SPOT", (xc, gy - 0.3, dh + 0.5), "#ffc58a", 120.0, radius=0.08,
             volume=0.6, rot=(0.35, 0.0, 0.0), spot=(120.0, 0.6))
    # driveway out to the kerb with expansion joints
    dv = K.new_bm()
    L = 11.0
    K.bm_box(dv, (xc, gy - L / 2, 0.03), (5.2, L, 0.06))
    kit.obj("driveway_%d" % i, dv, [M["concrete"]], col="WALK")
    jb = B.bm("cs_joints", [M["asphalt"]], col="DRESSING")
    for k in range(1, 4):
        K.bm_box(jb, (xc, gy - L * k / 4, 0.061), (5.2, 0.025, 0.004))
    return xc, gy


# ================================================================================================ street props
def cobra_light(kit, K, M, name, base, toward, color="#ffb066", energy=900.0, flick=False):
    x, y = base
    d = Vector((toward[0] - x, toward[1] - y, 0.0)).normalized()
    head = (x + d.x * 2.4, y + d.y * 2.4, 8.05)
    bm = K.new_bm()
    K.bm_rod(bm, (x, y, 0.0), (x, y, 8.0), 0.11, 10, r2=0.07, rand=0.5)
    K.bm_cyl(bm, (x, y, 0.0), 0.2, 0.5, 10, r2=0.13)
    K.bm_rod(bm, (x, y, 7.6), (x + d.x * 1.2, y + d.y * 1.2, 8.15), 0.05, 8)
    K.bm_rod(bm, (x + d.x * 1.2, y + d.y * 1.2, 8.15), head, 0.045, 8)
    K.bm_ball(bm, (head[0], head[1], head[2] + 0.06), 0.3, 12, 7, scale=(1.0, 1.0, 0.4))
    kit.obj(name, bm, [M["steel"]], col="DRESSING", bevel=0.004)
    gb = K.new_bm()
    K.bm_ball(gb, (head[0], head[1], head[2] - 0.04), 0.22, 12, 6, scale=(1.0, 1.0, 0.35))
    mat = KA.flick_mat(kit, name, color, 14.0, color) if flick else KA.emit_mat(kit, "cobra_" + color[1:], color, 14.0)
    g = K.glow_obj(kit, name + "_globe", gb, mat)
    lt = K.plight(kit, name + "_light", "SPOT", (head[0], head[1], head[2] - 0.15), color, energy, radius=0.15,
                  volume=0.8, keep=True, rot=(0.0, 0.0, 0.0), spot=(120.0, 0.55))
    if flick:
        for o in (g, lt):
            o["emit_flicker"], o["phase"] = 0.85, 0.4
    return lt


def mailbox(kit, K, B, M, rng, x, y, yaw, k):
    f = K.LF((x, y, 0.0), yaw)
    pb = B.bm("cs_mail_posts", [M["pole"]], col="DRESSING", bevel=0.004)
    f.box(pb, (0, 0, 0.55), (0.1, 0.1, 1.1), rand=rng.random())
    f.box(pb, (0, 0.05, 1.08), (0.18, 0.5, 0.05), rand=rng.random())
    mb = B.bm("cs_mailboxes", [M["mailbox"]], col="DRESSING", smooth=True)
    for j in range(10):
        a0, a1 = math.pi * j / 10, math.pi * (j + 1) / 10
        f.box(mb, (0.11 * math.cos((a0 + a1) / 2), 0.05, 1.22 + 0.11 * math.sin((a0 + a1) / 2)),
              (0.04, 0.48, 0.04), rand=k * 0.17 % 1.0, rz=0.0)
    f.box(mb, (0, 0.05, 1.2), (0.22, 0.48, 0.1), rand=k * 0.17 % 1.0)
    fl = B.bm("cs_mail_flags", [M["red"]], col="DRESSING")
    up = rng.random() < 0.5
    f.box(fl, (0.125, 0.15, 1.38 if up else 1.22), (0.015, 0.05, 0.3 if up else 0.05))
    f.box(fl, (0.125, 0.2 if not up else 0.17, 1.5 if up else 1.22), (0.015, 0.14 if not up else 0.1, 0.07))


def wheelie_bin(kit, K, B, M, rng, x, y, yaw):
    f = K.LF((x, y, 0.0), yaw)
    bb = B.bm("cs_bins", [M["bin"], M["rubber"]], col="DRESSING", bevel=0.01)
    r = rng.random()
    f.box(bb, (0, 0, 0.55), (0.58, 0.7, 1.0), mi=0, rand=r)
    f.box(bb, (0, -0.03, 1.08), (0.62, 0.78, 0.06), mi=0, rand=r)
    f.box(bb, (0, 0.39, 1.0), (0.5, 0.06, 0.06), mi=0, rand=r)
    for sx in (-1, 1):
        f.box(bb, (sx * 0.27, 0.32, 0.1), (0.06, 0.2, 0.2), mi=1)


def sprinkler(kit, K, M, name, x, y, phase=0.0):
    """A rotating impact sprinkler: a little head on a riser and two arcs of spray beads that turn with it."""
    bm = K.new_bm()
    K.bm_cyl(bm, (0, 0, -0.02), 0.05, 0.14, 8)
    K.bm_rod(bm, (0, 0, 0.12), (0.18, 0, 0.2), 0.012, 5)
    K.bm_rod(bm, (0, 0, 0.12), (-0.08, 0, 0.18), 0.01, 5)
    ob = kit.obj(name, bm, [M["steel"]], col="DRESSING")
    ob.location = (x, y, 0.0)
    ob["spin"] = 0.18
    sp = K.new_bm()
    for arm, (L, H, n) in enumerate(((3.4, 1.15, 26), (1.6, 0.6, 14))):
        sgn = 1 if arm == 0 else -1
        for k in range(n):
            u = (k + 1) / n
            px, pz = sgn * L * u, 0.2 + 4 * H * u * (1 - u)
            K.bm_ball(sp, (px, 0.04 * math.sin(k * 1.7), pz), 0.03 + 0.02 * u, 5, 4, rand=random.random())
    so = kit.obj(name + "_spray", sp, [KA.glass_mat(kit, "cs_spray", "#d6e8ff", 0.35, 0.02)], col="DRESSING",
                 smooth=True)
    so.parent = ob
    return ob


def hoop(kit, K, M, x, y, yaw):
    f = K.LF((x, y, 0.0), yaw)
    bm = K.new_bm()
    f.rod(bm, (0, 0, 0), (0, 0, 3.3), 0.06, 10)
    f.rod(bm, (0, 0, 3.0), (0, -0.7, 3.15), 0.04, 8)
    f.box(bm, (0, 0.3, 0.12), (0.5, 0.9, 0.24), mi=2)                     # base ballast
    kit.obj("hoop_pole", bm, [M["steel"], M["white"], M["rubber"]], col="DRESSING", bevel=0.004)
    bb = K.new_bm()
    f.box(bb, (0, -0.75, 3.35), (1.8, 0.04, 1.05), mi=0)
    f.box(bb, (0, -0.78, 3.15), (0.6, 0.01, 0.45), mi=1)
    f.box(bb, (0, -0.78, 3.15), (0.52, 0.012, 0.37), mi=0)
    kit.obj("hoop_board", bb, [M["white"], M["orange"]], col="DRESSING", bevel=0.004)
    rb = K.new_bm()
    c = Vector(f.p((0, -1.02, 3.05)))
    for k in range(24):
        a0, a1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 1) / 24
        K.bm_rod(rb, tuple(c + Vector((0.23 * math.cos(a0), 0.23 * math.sin(a0), 0))),
                 tuple(c + Vector((0.23 * math.cos(a1), 0.23 * math.sin(a1), 0))), 0.01, 4)
    for k in range(12):
        a = 2 * math.pi * k / 12
        a2 = a + 2 * math.pi / 24
        top = c + Vector((0.23 * math.cos(a), 0.23 * math.sin(a), 0))
        bot = c + Vector((0.14 * math.cos(a2), 0.14 * math.sin(a2), -0.42))
        K.bm_rod(rb, tuple(top), tuple(bot), 0.004, 3)
    kit.obj("hoop_rim", rb, [M["orange"]], col="DRESSING")


def bike(kit, K, M, x, y, yaw):
    """A kid's BMX dropped on its side; the front wheel still turns."""
    f = K.LF((x, y, 0.0), yaw)
    fr = K.new_bm()
    pts = {"rear": (0, 0.45, 0.06), "front": (0, -0.45, 0.06), "seat": (0.05, 0.18, 0.5), "bb": (0.02, 0.05, 0.25),
           "head": (0.08, -0.32, 0.5)}
    P = {k: f.p(v) for k, v in pts.items()}
    for a, b in (("rear", "bb"), ("bb", "seat"), ("seat", "rear"), ("bb", "head"), ("seat", "head"),
                 ("head", "front")):
        K.bm_rod(fr, P[a], P[b], 0.016, 6)
    K.bm_rod(fr, P["head"], f.p((0.4, -0.38, 0.65)), 0.012, 5)
    K.bm_rod(fr, f.p((0.4, -0.38, 0.65)), f.p((-0.2, -0.32, 0.6)), 0.012, 5)
    K.bm_ball(fr, f.p((0.05, 0.2, 0.55)), 0.09, 8, 5, scale=(1.0, 1.8, 0.5), mi=1)
    kit.obj("bike_frame", fr, [kit.mat("cs_bike", "#c8202a", 0.35, metallic=0.4), M["rubber"]], col="DRESSING")
    for nm, key, spin in (("bike_wheel_rear", "rear", 0.0), ("bike_wheel_front", "front", 0.45)):
        wb = K.new_bm()
        for k in range(20):
            a0, a1 = 2 * math.pi * k / 20, 2 * math.pi * (k + 1) / 20
            K.bm_rod(wb, (0, 0.27 * math.cos(a0), 0.27 * math.sin(a0)), (0, 0.27 * math.cos(a1), 0.27 * math.sin(a1)),
                     0.03, 6, mi=1)
        for k in range(12):
            a = 2 * math.pi * k / 12
            K.bm_rod(wb, (0, 0, 0), (0, 0.25 * math.cos(a), 0.25 * math.sin(a)), 0.004, 3)
        K.bm_rod(wb, (-0.04, 0, 0), (0.04, 0, 0), 0.025, 6)
        wo = kit.obj(nm, wb, [M["steel"], M["rubber"]], col="DRESSING")
        wo.location = P[key]
        wo.rotation_euler = (0.0, -88.0 * D2R, yaw * D2R)
        if spin:
            wo["wheel"] = spin


def privacy_fence(kit, B, K, M, rng, a, b, h=1.9):
    fb = B.bm("cs_privacy_fence", [M["fence"]], col="DRESSING")
    A, Bv = Vector(a), Vector(b)
    L = (Bv - A).length
    d = (Bv - A).normalized()
    yaw = math.atan2(d.y, d.x)
    n = int(L / 0.16)
    for k in range(n):
        p = A + d * (k + 0.5) * L / n
        if rng.random() < 0.02:
            continue
        K.bm_box(fb, (p.x, p.y, h / 2 + rng.uniform(-0.03, 0.03)), (0.15, 0.025, h), rot_z=yaw, rand=rng.random())
    for zz in (0.35, h - 0.35):
        K.bm_box(fb, ((A.x + Bv.x) / 2, (A.y + Bv.y) / 2, zz), (L, 0.05, 0.1), rot_z=yaw)


def water_tower(kit, K, M, x, y, z0=0.0):
    bm = K.new_bm()
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        K.bm_rod(bm, (x + 4.0 * math.cos(a), y + 4.0 * math.sin(a), z0), (x + 2.6 * math.cos(a), y + 2.6 * math.sin(a),
                                                                            z0 + 20.0), 0.22, 8)
    for zz in (6.0, 13.0):
        for k in range(4):
            a, b = math.pi / 4 + k * math.pi / 2, math.pi / 4 + (k + 1) * math.pi / 2
            r = 4.0 - 1.4 * zz / 20.0
            K.bm_rod(bm, (x + r * math.cos(a), y + r * math.sin(a), z0 + zz), (x + r * math.cos(b), y + r * math.sin(b),
                                                                                z0 + zz), 0.1, 6)
    K.bm_ball(bm, (x, y, z0 + 24.0), 5.0, 20, 12, scale=(1.0, 1.0, 0.75))
    K.bm_cyl(bm, (x, y, z0 + 26.5), 1.0, 1.6, 12, r2=0.2)
    kit.obj("water_tower", bm, [kit.mat("cs_tower", "#5a6670", 0.6, kind="rust", tile=0.2, metallic=0.4, wear=0.5)],
            col="DRESSING", smooth=True)
    rb = K.new_bm()
    K.bm_ball(rb, (x, y, z0 + 28.3), 0.3, 10, 7)
    o = K.glow_obj(kit, "tower_beacon", rb, KA.flick_mat(kit, "tower_beacon", "#ff5a40", 20.0, "#ff2a1a"))
    o["blink"] = 1.9
    lt = K.plight(kit, "tower_beacon_light", "POINT", (x, y, z0 + 28.6), "#ff3020", 120.0, radius=0.1, volume=0.4,
                  keep=True)
    lt["blink"] = 1.9


# ================================================================================================ build
def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(4242)
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- ground: lawn everywhere, asphalt street + bulb, kerbs and sidewalks
    g = K.new_bm()
    K.bm_box(g, (0.0, 20.0, -0.25), (200.0, 180.0, 0.5))
    kit.obj("lawns", g, [M["grass"]], col="WALK")
    rd = K.new_bm()
    K.bm_box(rd, (0.0, -28.0, 0.0175), (2 * ST_X, 80.0, 0.035))
    n = 64
    c = rd.verts.new((O[0], O[1], 0.04))
    ring = [rd.verts.new((O[0] + R_ROAD * math.cos(2 * math.pi * k / n), O[1] + R_ROAD * math.sin(2 * math.pi * k / n),
                          0.04)) for k in range(n)]
    for k in range(n):
        rd.faces.new((c, ring[k], ring[(k + 1) % n]))
    kit.obj("road", rd, [M["asphalt"]], col="WALK")
    kb = B.bm("cs_kerbs", [M["kerb"]], col="DRESSING", bevel=0.01)
    wk = K.new_bm()
    gap = math.degrees(math.asin((ST_X + 0.2) / R_ROAD))
    for k in range(72):
        th = k * 5.0 + 2.5
        if abs(((th - 270.0 + 180.0) % 360.0) - 180.0) < gap + 2.5:
            continue
        p = polar(R_ROAD + 0.12, th)
        K.bm_box(kb, (p[0], p[1], 0.08), (0.25, 2 * math.pi * R_ROAD / 72 + 0.02, 0.16), rot_z=th * D2R,
                 rand=rng.random())
        q = polar((R_ROAD + R_WALK) / 2 + 0.12, th)
        K.bm_box(wk, (q[0], q[1], 0.06), (R_WALK - R_ROAD - 0.25, 2 * math.pi * (R_ROAD + R_WALK) / 2 / 72 + 0.03, 0.12),
                 rot_z=th * D2R, rand=rng.random())
    for sx in (-1, 1):
        K.bm_box(kb, (sx * (ST_X + 0.12), -29.0, 0.08), (0.25, 78.0, 0.16))
        y = -68.0
        while y < O[1] - R_ROAD + 0.5:
            K.bm_box(wk, (sx * (ST_X + 1.15), y + 0.75, 0.06), (1.6, 1.48, 0.12), rand=rng.random())
            y += 1.5
    kit.obj("sidewalks", wk, [M["concrete"]], col="WALK", bevel=0.005)
    lb = B.bm("cs_road_lines", [kit.mat("cs_paint", "#c8b45a", 0.5, kind="tiles", tile=0.3, wear=0.6)],
              col="DRESSING")
    y = -66.0
    while y < 6.0:
        K.bm_box(lb, (0.0, y, 0.042), (0.12, 3.0, 0.004))
        y += 6.0
    # --- the five houses, each turned to face the bulb
    yards = []
    for i, spec in enumerate(HOUSES):
        th = spec["th"]
        px, py, _ = polar(R_HOUSE, th)
        yaw = th - 90.0

        def fn(Bp, i=i, spec=spec, px=px, py=py):
            house(kit, K, Bp, M, rng, i, spec, px, py)
            gx = px + spec["gside"] * (spec["w"] / 2 + 3.0)
            mailbox(kit, K, Bp, M, rng, px - spec["gside"] * 2.2, py - 11.0, 0.0, i)
            wheelie_bin(kit, K, Bp, M, rng, gx + spec["gside"] * 3.2, py - 10.6, 0.0)
            if i in (0, 2, 4):
                wheelie_bin(kit, K, Bp, M, rng, gx + spec["gside"] * 3.95, py - 10.7, 8.0)
            if spec["hoop"]:
                hoop(kit, K, M, gx + spec["gside"] * 2.9, py - 6.5, 90.0 * spec["gside"])
            if i == 2:
                KA.car(kit, "drive_car", gx, py - 4.2, 180.0, "#6a2a2a", "wagon", seed=8)
            if i in (1, 3):
                sprinkler(kit, K, M, "sprinkler_%d" % i, px - spec["gside"] * 2.6, py - 6.0, phase=i)
            if i in (0, 4):
                KA.bare_tree(kit, Bp, "yard_tree_%d" % i, px - spec["gside"] * 4.0, py - 7.0, h=7.5, seed=40 + i)
            if i == 0:
                K.picket_fence(kit, "picket_%d" % i, (px - spec["w"] / 2 - 2.0, py - 10.0),
                               (px + 0.0 - 1.2, py - 10.0))
            # back-yard privacy fence
            privacy_fence(kit, Bp, K, M, rng, (px - 9.5, py + 18.0), (px + 9.5, py + 18.0))
            privacy_fence(kit, Bp, K, M, rng, (px - 9.5, py + 10.0), (px - 9.5, py + 18.0))
        KA.turned(kit, (px, py, 0.0), yaw, fn)
        yards.append((px, py, yaw))
    # a car parked at the kerb of the bulb, two simple houses down the street for depth
    KA.car(kit, "kerb_car", -8.6, 13.5, 205.0, "#2f4a6a", "sedan", seed=3)

    def far_house(Bp, x, y, wall):
        K.house(kit, "street_house_%d" % int(x), x - 4.5, y, 9.0, 8.0, 5.6, 2.4, wall, lit=0.5, floors=2)
    KA.turned(kit, (-19.0, -26.0, 0.0), -90.0, lambda Bp: far_house(Bp, -19.0, -26.0, "#7d8a7a"))
    KA.turned(kit, (19.0, -14.0, 0.0), 90.0, lambda Bp: far_house(Bp, 19.0, -14.0, "#b39c80"))
    for k, (x, y) in enumerate(((-12.0, -31.0), (12.0, -19.0))):
        mailbox(kit, K, B, M, rng, x, y, 90.0 if x < 0 else -90.0, 10 + k)
    # kid's bike on the sidewalk in front of the hoop house, front wheel turning
    bx, by, _ = polar(R_WALK - 0.9, 47.0)
    bike(kit, K, M, bx, by, 60.0)
    # --- streetlights (sodium; the one at the mouth of the bulb is cold mercury and stutters)
    cobra_light(kit, K, M, "cobra_0", polar(R_WALK + 0.4, 0.0)[:2], O, energy=900.0)
    cobra_light(kit, K, M, "cobra_1", polar(R_WALK + 0.4, 108.0)[:2], O, energy=900.0)
    cobra_light(kit, K, M, "cobra_2", polar(R_WALK + 0.4, 214.0)[:2], O, color="#cfe8ff", energy=1100.0, flick=True)
    cobra_light(kit, K, M, "cobra_3", (ST_X + 1.0, -14.0), (0.0, -14.0), energy=800.0)
    cobra_light(kit, K, M, "cobra_4", (-ST_X - 1.0, -42.0), (0.0, -42.0), energy=800.0)
    # --- telegraph poles and wires down the west side of the street, into the bulb
    hooks = []
    for k, (x, y) in enumerate(((-8.5, -50.0), (-8.5, -24.0), (-8.6, 2.0), polar(R_WALK + 3.5, 160.0)[:2],
                                polar(R_WALK + 3.5, 125.0)[:2])):
        hooks.append(KA.telegraph_pole(kit, B, "tpole_%d" % k, x, y, h=8.6, yaw=0.0 if k < 3 else 30.0,
                                       arms=1 if k > 2 else 2, seed=k))
    for k in range(len(hooks) - 1):
        for j in range(min(len(hooks[k]), len(hooks[k + 1]))):
            KA.wire(kit, "tw_%d_%d" % (k, j), hooks[k][j], hooks[k + 1][j], sag=0.55, r=0.01)
    # service drops to two houses
    for i in (3, 4):
        px, py, yaw = yards[i]
        KA.wire(kit, "drop_%d" % i, hooks[3 if i == 4 else 4][0], (px, py + 2.0, 6.0), sag=0.8, r=0.008)
    # --- garden trees between and behind the houses, the treeline, hills, water tower, sky
    for k, th in enumerate((0.0, 36.0, 72.0, 108.0, 144.0, 180.0)):
        p = polar(R_HOUSE + 10.0 + rng.uniform(-1.0, 2.0), th + rng.uniform(-4.0, 4.0))
        KA.conifer(kit, B, "garden_pine_%d" % k, p[0], p[1], h=rng.uniform(9.0, 13.0), r=rng.uniform(2.4, 3.2),
                   mat_key="pine", seed=60 + k)
    for k, th in enumerate((10.0, 70.0, 135.0, 170.0)):
        p = polar(R_HOUSE + 24.0, th)
        KA.conifer(kit, B, "back_maple_%d" % k, p[0], p[1], h=rng.uniform(11.0, 15.0), r=rng.uniform(3.5, 4.5),
                   mat_key="maple", seed=70 + k)
    for k, (x, y) in enumerate(((-26.0, -4.0), (24.0, 4.0), (-24.0, -44.0), (26.0, -38.0), (-30.0, 20.0),
                                (31.0, 24.0))):
        KA.bare_tree(kit, B, "street_oak_%d" % k, x, y, h=rng.uniform(8.0, 11.0), seed=80 + k)
    KA.treeline(kit, "treeline_n", -95.0, 95.0, 80.0, 10.0, (10.0, 16.0), seed=9, mat_key="oak")
    KA.treeline(kit, "treeline_s", -95.0, 95.0, -72.0, 8.0, (8.0, 13.0), seed=10, mat_key="pine")

    def hill(x, y):
        u = max(0.0, (y - 88.0) / 30.0)
        return -0.5 + 16.0 * u ** 1.2 + 4.0 * math.sin(x * 0.04) * u
    KA.far_hills(kit, "far_hills", -110.0, 110.0, 88.0, 118.0, hill, "#151b24")
    KA.far_cottages(kit, B, "far_roofs", 8, (-95.0, 95.0), (92.0, 108.0), hill, seed=12, lit=0.6)
    water_tower(kit, K, M, 34.0, 96.0, hill(34.0, 96.0) - 0.5)
    for k, (cc, s) in enumerate((((0.0, 30.0, 1.2), (90.0, 70.0, 2.4)), ((0.0, 85.0, 2.0), (200.0, 30.0, 4.0)))):
        K.fog_bank(kit, "haze_%d" % k, cc, s, density=0.04 if k == 0 else 0.05, drift=1.5)
    KA.moon_sky(kit, (0.0, 0.0, 0.0), 160.0, 16.0, dist=95.0, seed=14, moon_r=2.6, sun_energy=0.35)
    B.flush()
    # --- anchors (the monster stands in the bulb at ~(1.5, 21))
    kit.spawn("street_mid", (-1.8, -8.0, 0.04), 0.0)
    kit.spawn("street_mouth", (1.6, 4.0, 0.04), 10.0)
    kit.spawn("bulb_south", (-2.5, 12.0, 0.04), 20.0)
    kit.spawn("sidewalk_w", (-(ST_X + 1.15), -2.0, 0.12), 0.0)
    kit.spawn("driveway_0", (polar(R_HOUSE - 8.0, 18.0)[0] + 1.5, polar(R_HOUSE - 8.0, 18.0)[1], 0.06), 110.0)
    kit.waypoint("crane_establish", (-6.0, -36.0, 16.0), (0.0, 32.0, 9.0), 24)
    kit.waypoint("street_glide", (3.0, -20.0, 1.7), (-9.0, 30.0, 4.0), 28)
    kit.waypoint("low_hero", (0.2, 7.5, 0.35), (1.5, 21.0, 5.0), 20)
    kit.waypoint("ots_street", (-4.3, 8.4, 2.1), (1.5, 21.0, 4.8), 30)
    kit.waypoint("reveal_porch", (10.8, 13.0, 2.2), (2.2, 20.5, 5.0), 22)
    kit.waypoint("bulb_wide", (-11.0, 6.0, 5.0), (3.0, 26.0, 4.0), 22)
    rules = [("walker clearing", (-2.5, 17.0, 0.3), (5.5, 25.0, 8.0), "SOLID")]
    sights = [("low -> walker", kit.waypoints["low_hero"]["pos"], (1.5, 21.0, 5.5)),
              ("ots -> walker", kit.waypoints["ots_street"]["pos"], (1.5, 21.0, 5.0))]
    K.audit(kit, rules, sights)
    return {"name": "suburban cul-de-sac at dusk, TVs flickering", "recommended_lighting": "twilight_dusk"}
