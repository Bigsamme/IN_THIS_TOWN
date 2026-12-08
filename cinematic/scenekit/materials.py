"""Procedural layered PBR materials from shader nodes only: no image files.

    m = pbr("quay_cobble", "#8d8a86", rough=0.72, kind="cobble", tile=1.0, bump=0.5)

Layers on every textured material:
  1. a pattern (brick, siding, wood, stone, cobble, noise) that varies colour, roughness and bump height;
  2. per-object / per-plank tint from a float face attribute "rand" (rand_tint > 0), so repeats never match;
  3. grime: crevice darkening from an Ambient Occlusion node plus a large-scale dirt noise (grime > 0).
Coordinates are WORLD-space metres by default (static sets: nothing stretches, neighbours line up); pass
world=False for objects that move, so the pattern sticks to them. `tile` = metres per pattern repeat.

Opt-in extras (all OFF by default: an existing pbr(...) call builds exactly the same node graph):
  kinds "painted_wood" (boards with chipped paint showing bare wood), "rust" (painted iron with rust blooms),
  "corrugated" (sheet-metal ridges that follow the wall / roof slope, rusting with `wear`) and "tiles"
  (square slabs with grout, on floors AND walls);
  palette=[hex, ...]   per-instance base colour picked by the "rand" face attribute (gondolas, stall panels);
  macro=0..1           20 m scale tone + roughness drift, so big surfaces never show a repeat from a drone;
  streaks=0..1         dirty water runs down walls, starting under every `streak_period` metres (sills, eaves);
  moss=0..1            algae band below moss_z + moss_band (water line) and on up-facing tops (moss_top);
  emit_rand / emit_palette   per-bulb brightness / colour from "rand", so a string of bulbs never matches.
"""
from __future__ import annotations

import bpy

from .common import hex_rgb, rgba


def _math(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in ((0, a), (1, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _maprange(nt, v, a, b, c=0.0, d=1.0):
    n = nt.nodes.new("ShaderNodeMapRange")
    n.clamp = True
    n.inputs["From Min"].default_value = a
    n.inputs["From Max"].default_value = b
    n.inputs["To Min"].default_value = c
    n.inputs["To Max"].default_value = d
    nt.links.new(v, n.inputs["Value"])
    return n.outputs["Result"]


def _mix(nt, fac, a, b, blend="MIX"):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    if isinstance(fac, (int, float)):
        n.inputs[0].default_value = fac
    else:
        nt.links.new(fac, n.inputs[0])
    return n.outputs[2]


def _coords(nt, world, tile):
    if world:
        src = nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    else:
        src = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / max(1e-3, tile)
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(src, mp.inputs["Vector"])
    return mp.outputs["Vector"]


def _wall(nt, vec):
    """(x + y, z, 0): a 2D pattern that runs horizontally along ANY axis-aligned wall and stays upright."""
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(vec, sep.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "ADD", sep.outputs["X"], sep.outputs["Y"]), comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    return comb.outputs[0]


def _bw(nt, col):
    n = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(col, n.inputs[0])
    return n.outputs[0]


def _noise(nt, vec, scale, detail=4.0, rough=0.55):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def _pattern(nt, kind, vec):
    """-> (variation 0..1, height 0..1) sockets for one pattern family."""
    if kind == "brick":
        b = nt.nodes.new("ShaderNodeTexBrick")
        b.offset = 0.5
        b.inputs["Color1"].default_value = (1, 1, 1, 1)
        b.inputs["Color2"].default_value = (0.5, 0.5, 0.5, 1)
        b.inputs["Mortar"].default_value = (0, 0, 0, 1)
        b.inputs["Scale"].default_value = 1.0
        b.inputs["Mortar Size"].default_value = 0.012
        b.inputs["Brick Width"].default_value = 0.25           # metres at tile=1
        b.inputs["Row Height"].default_value = 0.075
        nt.links.new(_wall(nt, vec), b.inputs["Vector"])
        var = _math(nt, "ADD", _math(nt, "MULTIPLY", _bw(nt, b.outputs["Color"]), 0.7),
                    _math(nt, "MULTIPLY", _noise(nt, vec, 9.0), 0.3))
        return var, _math(nt, "SUBTRACT", 1.0, b.outputs["Fac"])
    if kind == "siding":                                         # horizontal clapboards, ~0.2 m per board
        w = nt.nodes.new("ShaderNodeTexWave")
        w.wave_type = "BANDS"
        w.bands_direction = "Z"
        w.wave_profile = "SAW"
        w.inputs["Scale"].default_value = 3.1
        nt.links.new(vec, w.inputs["Vector"])
        return _noise(nt, vec, 3.0), w.outputs["Fac"]
    if kind == "wood":                                           # grain streaks with knots
        w = nt.nodes.new("ShaderNodeTexWave")
        w.wave_type = "BANDS"
        w.bands_direction = "X"
        w.inputs["Scale"].default_value = 1.6
        w.inputs["Distortion"].default_value = 9.0
        w.inputs["Detail"].default_value = 4.0
        nt.links.new(vec, w.inputs["Vector"])
        var = _math(nt, "ADD", _math(nt, "MULTIPLY", w.outputs["Fac"], 0.45), _math(nt, "MULTIPLY", _noise(nt, vec, 3.0), 0.55))
        return var, _math(nt, "MULTIPLY", w.outputs["Fac"], 0.6)
    if kind in ("stone", "cobble"):                              # irregular blocks with recessed joints
        cell = nt.nodes.new("ShaderNodeTexVoronoi")
        cell.inputs["Scale"].default_value = 2.2 if kind == "stone" else 7.0
        nt.links.new(vec, cell.inputs["Vector"])
        edge = nt.nodes.new("ShaderNodeTexVoronoi")
        edge.feature = "DISTANCE_TO_EDGE"
        edge.inputs["Scale"].default_value = cell.inputs["Scale"].default_value
        nt.links.new(vec, edge.inputs["Vector"])
        var = _math(nt, "ADD", _math(nt, "MULTIPLY", _bw(nt, cell.outputs["Color"]), 0.7),
                    _math(nt, "MULTIPLY", _noise(nt, vec, 14.0), 0.3))
        return var, _maprange(nt, edge.outputs["Distance"], 0.0, 0.06)
    n = _noise(nt, vec, 4.0, 6.0)                                # stucco, metal, fabric, bark, plaster ...
    return n, n


def _sep(nt, vec):
    n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(vec, n.inputs[0])
    return n.outputs


def _combine(nt, x, y, z=0.0):
    n = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _scale_col(nt, col, f):
    """colour * scalar socket (Vector Math SCALE; colour <-> vector converts implicitly)."""
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "SCALE"
    if isinstance(col, tuple):
        n.inputs[0].default_value = col[:3]
    else:
        nt.links.new(col, n.inputs[0])
    if isinstance(f, (int, float)):
        n.inputs["Scale"].default_value = f
    else:
        nt.links.new(f, n.inputs["Scale"])
    return n.outputs[0]


def _rand(nt):
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "GEOMETRY"
    attr.attribute_name = "rand"
    return attr.outputs["Fac"]


def _palette(nt, colors):
    """A colour per instance: the "rand" face attribute indexes a CONSTANT colour ramp."""
    cols = list(colors) if len(colors) > 1 else [colors[0], colors[0]]
    k = len(cols)
    n = nt.nodes.new("ShaderNodeValToRGB")
    cr = n.color_ramp
    cr.interpolation = "CONSTANT"
    cr.elements[0].position, cr.elements[0].color = 0.0, rgba(cols[0])
    cr.elements[1].position, cr.elements[1].color = (k - 1) / k, rgba(cols[-1])
    for i in range(1, k - 1):
        cr.elements.new(i / k).color = rgba(cols[i])
    nt.links.new(_rand(nt), n.inputs["Fac"])
    return n.outputs["Color"]


def _normal_abs(nt):
    """|world normal| per axis: lets one pattern pick floor or wall coordinates by itself."""
    g = nt.nodes.new("ShaderNodeNewGeometry")
    s = _sep(nt, g.outputs["Normal"])
    return _math(nt, "ABSOLUTE", s["X"]), _math(nt, "ABSOLUTE", s["Y"]), _math(nt, "ABSOLUTE", s["Z"])


NEW_KINDS = ("painted_wood", "rust", "corrugated", "tiles")


def _rust_mask(nt, vec, wear):
    """Rust blooms: a low-frequency patch noise plus pitting, thresholded by wear (0 = pristine)."""
    patch = _noise(nt, vec, 1.6, 8.0, 0.62)
    pits = _noise(nt, vec, 9.0, 4.0, 0.5)
    t = 0.74 - 0.38 * wear
    mask = _maprange(nt, _math(nt, "ADD", patch, _math(nt, "MULTIPLY", pits, 0.25)), t + 0.08, t + 0.16)
    rc = _mix(nt, _noise(nt, vec, 14.0, 3.0), rgba("#4e2410"), rgba("#a4552a"))
    return mask, rc


def _pattern_new(nt, kind, vec, wear, under_color):
    """-> (variation, height, extra) for the opt-in kinds. extra may carry "chip" (0..1 mask) with "under"
    (the colour it reveals: bare wood or rust), "under_rough" and "metal_off" (rust is not metallic)."""
    if kind == "painted_wood":                               # horizontal boards, chips concentrate on seams
        w = nt.nodes.new("ShaderNodeTexWave")
        w.wave_type = "BANDS"
        w.bands_direction = "Z"
        w.wave_profile = "SAW"
        w.inputs["Scale"].default_value = 2.4
        nt.links.new(vec, w.inputs["Vector"])
        s = w.outputs["Fac"]
        seam = _maprange(nt, _math(nt, "MINIMUM", s, _math(nt, "SUBTRACT", 1.0, s)), 0.0, 0.09, 1.0, 0.0)
        grain = _noise(nt, _math_vec_stretch(nt, vec), 5.0, 6.0, 0.6)
        chipn = _noise(nt, vec, 6.5, 8.0, 0.7)
        t = 0.8 - 0.36 * wear
        chip = _maprange(nt, _math(nt, "ADD", chipn, _math(nt, "MULTIPLY", seam, 0.22)), t, t + 0.035)
        var = _math(nt, "ADD", _math(nt, "MULTIPLY", _noise(nt, vec, 1.8), 0.6), _math(nt, "MULTIPLY", grain, 0.4))
        uc = rgba(under_color or "#6b5641")
        under = _mix(nt, grain, tuple(c * 0.62 for c in uc[:3]) + (1.0,), tuple(min(1.0, c * 1.1) for c in uc[:3]) + (1.0,))
        height = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", s, 0.35), _math(nt, "MULTIPLY", chip, 0.45))
        return var, height, {"chip": chip, "under": under, "under_rough": 0.86}
    if kind == "rust":
        mask, rc = _rust_mask(nt, vec, wear)
        var = _noise(nt, vec, 3.0, 4.0)
        height = _math(nt, "ADD", _math(nt, "MULTIPLY", mask, 0.6), _math(nt, "MULTIPLY", _noise(nt, vec, 22.0), 0.15))
        return var, height, {"chip": mask, "under": rc, "under_rough": 0.92, "metal_off": True}
    if kind == "corrugated":                                 # ridges run down the slope / up the wall
        ax, _, _ = _normal_abs(nt)
        s = _sep(nt, vec)
        u = _math(nt, "ADD", s["X"], _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", s["Y"], s["X"]), ax))
        w = nt.nodes.new("ShaderNodeTexWave")
        w.wave_type = "BANDS"
        w.bands_direction = "X"
        w.wave_profile = "SIN"
        w.inputs["Scale"].default_value = 4.1                 # ~7.6 cm pitch at tile=1
        nt.links.new(_combine(nt, u, s["Z"]), w.inputs["Vector"])
        var = _noise(nt, vec, 2.5, 4.0)
        extra = {}
        if wear:
            mask, rc = _rust_mask(nt, vec, wear)
            extra = {"chip": mask, "under": rc, "under_rough": 0.9, "metal_off": True}
        return var, w.outputs["Fac"], extra
    # tiles: square slabs + grout; floor coordinates (x, y) on up-facing faces, (x + y, z) on walls
    _, _, az = _normal_abs(nt)
    s = _sep(nt, vec)
    floor = _combine(nt, s["X"], s["Y"])
    wall = _combine(nt, _math(nt, "ADD", s["X"], s["Y"]), s["Z"])
    mv = nt.nodes.new("ShaderNodeMix")
    mv.data_type = "VECTOR"
    nt.links.new(_math(nt, "GREATER_THAN", az, 0.5), mv.inputs["Factor"])
    nt.links.new(wall, mv.inputs[4])
    nt.links.new(floor, mv.inputs[5])
    b = nt.nodes.new("ShaderNodeTexBrick")
    b.offset = 0.5
    b.inputs["Color1"].default_value = (1, 1, 1, 1)
    b.inputs["Color2"].default_value = (0.45, 0.45, 0.45, 1)
    b.inputs["Mortar"].default_value = (0, 0, 0, 1)
    b.inputs["Scale"].default_value = 1.0
    b.inputs["Mortar Size"].default_value = 0.008
    b.inputs["Mortar Smooth"].default_value = 0.25
    b.inputs["Brick Width"].default_value = 0.6
    b.inputs["Row Height"].default_value = 0.6
    nt.links.new(mv.outputs[1], b.inputs["Vector"])
    var = _math(nt, "ADD", _math(nt, "MULTIPLY", _bw(nt, b.outputs["Color"]), 0.72),
                _math(nt, "MULTIPLY", _noise(nt, vec, 7.0), 0.28))
    grout = b.outputs["Fac"]
    gc = rgba("#2a2826")
    return var, _math(nt, "SUBTRACT", 1.0, grout), {"chip": grout, "under": gc, "under_rough": 0.95}


def _math_vec_stretch(nt, vec):
    """Stretch coordinates along x for wood grain (fibres run along the board)."""
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.18, 1.0, 1.0)
    nt.links.new(vec, mp.inputs["Vector"])
    return mp.outputs["Vector"]


def _world_pos(nt):
    return nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]


def pbr(name, color, rough=0.6, kind=None, tile=1.0, bump=0.35, metallic=0.0, emit=0.0, emit_color=None,
        alpha=1.0, world=True, rand_tint=0.0, grime=0.35, palette=None, macro=0.0, streaks=0.0,
        streak_period=3.0, streak_offset=0.0, streak_color="#2a241d", moss=0.0, moss_z=0.0, moss_band=0.6,
        moss_top=0.0, moss_color="#2b3a1b", wear=0.0, under_color=None, emit_rand=0.0, emit_palette=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base = rgba(color)
    bsdf.inputs["Base Color"].default_value = base
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if kind:
        vec = _coords(nt, world, tile)
        extra = {}
        if kind in NEW_KINDS:
            var, height, extra = _pattern_new(nt, kind, vec, wear, under_color)
        else:
            var, height = _pattern(nt, kind, vec)
        if palette:                                    # per-instance paint colour, then the same light/dark swing
            pal = _palette(nt, palette)
            col = _mix(nt, var, _scale_col(nt, pal, 0.68), _scale_col(nt, pal, 1.15))
        else:
            dark = tuple(c * 0.68 for c in base[:3]) + (1.0,)
            light = tuple(min(1.0, c * 1.15) for c in base[:3]) + (1.0,)
            col = _mix(nt, var, dark, light)
        rough_s = _maprange(nt, var, 0.0, 1.0, max(0.04, rough - 0.12), min(1.0, rough + 0.12))
        if "chip" in extra:                            # chipped paint / rust / grout reveals what is under it
            col = _mix(nt, extra["chip"], col, extra["under"])
            rough_s = _mix_f(nt, extra["chip"], rough_s, extra.get("under_rough", 0.85))
            if extra.get("metal_off") and metallic:
                nt.links.new(_math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, extra["chip"]), metallic),
                             bsdf.inputs["Metallic"])
        if rand_tint:
            attr = nt.nodes.new("ShaderNodeAttribute")
            attr.attribute_type = "GEOMETRY"
            attr.attribute_name = "rand"
            col = _mix(nt, _math(nt, "MULTIPLY", attr.outputs["Fac"], rand_tint), col, (0.62, 0.55, 0.5, 1.0),
                       "MULTIPLY")
        if grime:
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples = 8
            ao.inputs["Distance"].default_value = 0.4
            crevice = _math(nt, "SUBTRACT", 1.0, ao.outputs["AO"])
            dirt = _maprange(nt, _noise(nt, vec, 0.35, 3.0), 0.45, 0.75)
            mask = _math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "MULTIPLY", crevice, 1.6),
                                               _math(nt, "MULTIPLY", dirt, 0.5)), grime, clamp=True)
            col = _mix(nt, mask, col, (0.035, 0.03, 0.025, 1.0))
            rough_s = _math(nt, "ADD", rough_s, _math(nt, "MULTIPLY", mask, 0.15), clamp=True)
        if macro or streaks or moss:
            col, rough_s, height = _stains(nt, col, rough_s, height, macro, streaks, streak_period, streak_offset,
                                           streak_color, moss, moss_z, moss_band, moss_top, moss_color)
        nt.links.new(col, bsdf.inputs["Base Color"])
        nt.links.new(rough_s, bsdf.inputs["Roughness"])
        if bump:
            bn = nt.nodes.new("ShaderNodeBump")
            bn.inputs["Strength"].default_value = bump
            bn.inputs["Distance"].default_value = 0.02 if world else 0.01
            nt.links.new(height, bn.inputs["Height"])
            nt.links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    elif palette:                                      # untextured paint, still one colour per instance
        nt.links.new(_palette(nt, palette), bsdf.inputs["Base Color"])
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*hex_rgb(emit_color or color), 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit
        if emit_palette or emit_rand:                  # festoon bulbs: colour / brightness per bulb from "rand"
            ec = _palette(nt, emit_palette) if emit_palette else (*hex_rgb(emit_color or color), 1.0)
            if emit_rand:
                ec = _scale_col(nt, ec, _maprange(nt, _rand(nt), 0.0, 1.0, 1.0 - emit_rand, 1.0))
            nt.links.new(ec, bsdf.inputs["Emission Color"])
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    return m


def _mix_f(nt, fac, a, b):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    for key, v in (("Factor", fac), ("A", a), ("B", b)):
        if isinstance(v, (int, float)):
            n.inputs[key].default_value = v
        else:
            nt.links.new(v, n.inputs[key])
    return n.outputs["Result"]


def _stains(nt, col, rough_s, height, macro, streaks, period, offset, streak_color, moss, moss_z, moss_band,
            moss_top, moss_color):
    """Weathering in WORLD metres (independent of `tile`): macro tone, rain streaks under ledges, algae."""
    pos = _world_pos(nt)
    p = _sep(nt, pos)
    _, _, az = _normal_abs(nt)
    if macro:                     # two octaves of very low-frequency tone so a 40 m deck never repeats
        n1 = _noise(nt, pos, 0.045, 2.0, 0.5)
        n2 = _noise(nt, pos, 0.13, 2.0, 0.5)
        f = _maprange(nt, _math(nt, "ADD", _math(nt, "MULTIPLY", n1, 0.65), _math(nt, "MULTIPLY", n2, 0.35)), 0.32, 0.68)
        col = _mix(nt, _math(nt, "MULTIPLY", f, macro), col, (0.58, 0.56, 0.53, 1.0), "MULTIPLY")
        rough_s = _math(nt, "ADD", rough_s, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", f, 0.5), 0.16 * macro),
                        clamp=True)
    if streaks:                   # thin vertical runs that start under every ledge line and fade downwards
        u = _math(nt, "ADD", p["X"], p["Y"])
        sn = _noise(nt, _combine(nt, _math(nt, "MULTIPLY", u, 7.5), _math(nt, "MULTIPLY", p["Z"], 0.32)), 1.0, 3.0, 0.55)
        streak = _maprange(nt, sn, 0.47, 0.64)
        band = _math(nt, "FRACT", _math(nt, "DIVIDE", _math(nt, "SUBTRACT", p["Z"], offset), max(0.1, period)))
        fade = _math(nt, "POWER", band, 1.7)
        vert = _math(nt, "SUBTRACT", 1.0, az)
        mask = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", streak, fade), _math(nt, "MULTIPLY", vert, streaks),
                     clamp=True)
        col = _mix(nt, mask, col, rgba(streak_color))
        rough_s = _math(nt, "ADD", rough_s, _math(nt, "MULTIPLY", mask, 0.1), clamp=True)
    if moss:                      # algae: a band above the water line plus up-facing tops, broken by noise
        low = _maprange(nt, p["Z"], moss_z + moss_band, moss_z, 0.0, 1.0)
        top = _math(nt, "MULTIPLY", _maprange(nt, az, 0.6, 0.95), moss_top)
        brk = _maprange(nt, _noise(nt, pos, 1.7, 5.0, 0.6), 0.36, 0.6)
        mask = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "ADD", low, top), brk), moss, clamp=True)
        mc = rgba(moss_color)
        mcol = _mix(nt, _noise(nt, pos, 11.0, 3.0), tuple(c * 0.6 for c in mc[:3]) + (1.0,),
                    tuple(min(1.0, c * 1.3) for c in mc[:3]) + (1.0,))
        col = _mix(nt, mask, col, mcol)
        height = _math(nt, "ADD", height, _math(nt, "MULTIPLY", mask, _noise(nt, pos, 18.0, 2.0)))
    return col, rough_s, height


def mist_material(name, color="#8a97b8", density=0.06, anisotropy=0.35, noise_scale=0.12):
    """A drifting mist bank: a volume whose density is a soft noise that fades to ZERO on every face of the
    box (Generated coords), so the bank never shows a cut-off edge in the global fog. Object-space noise:
    when envload's "drift" moves the box, the wisps travel with it. Peak density = density x the object's
    colour (red channel), so one shared material serves thin and thick banks."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    g = _sep(nt, tc.outputs["Generated"])
    fall = None
    for ax, lo in (("X", 0.22), ("Y", 0.22), ("Z", 0.35)):
        edge = _math(nt, "MINIMUM", g[ax], _math(nt, "SUBTRACT", 1.0, g[ax]))     # 0 at a face, 0.5 inside
        f = _maprange(nt, edge, 0.0, lo)
        fall = f if fall is None else _math(nt, "MULTIPLY", fall, f)
    low = _maprange(nt, g["Z"], 0.15, 1.0, 1.0, 0.25)                             # denser near the water
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (noise_scale, noise_scale * 1.6, noise_scale * 3.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    wisp = _maprange(nt, _noise(nt, mp.outputs["Vector"], 1.0, 5.0, 0.6), 0.35, 0.75)
    oi = _sep(nt, nt.nodes.new("ShaderNodeObjectInfo").outputs["Color"])
    dens = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", fall, low), wisp),
                 _math(nt, "MULTIPLY", oi["X"], density))
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = rgba(color)
    vol.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(dens, vol.inputs["Density"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return m


def moon_material(name, color="#e9efff", strength=24.0):
    """The moon: emission with darker maria (low-frequency noise) and a soft limb, so it reads as a sphere
    and not a flat disc. Registered as emissive so presets scale it with the windows."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.02, 0.02, 0.025, 1.0)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    maria = _maprange(nt, _noise(nt, tc.outputs["Object"], 0.9, 4.0, 0.55), 0.4, 0.62, 1.0, 0.62)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    limb = _maprange(nt, lw.outputs["Facing"], 0.2, 1.0, 1.0, 0.55)
    col = _scale_col(nt, rgba(color), _math(nt, "MULTIPLY", maria, limb))
    nt.links.new(col, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength
    return m


def cloud_material(name, color="#151c2b", rim_color="#9fb6e6", rim=1.2):
    """Night cloud masses: dark, rough, with a cool silver lining where the surface turns away from the
    camera (Layer Weight facing), as if the moon behind them caught the edges."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    tc = nt.nodes.new("ShaderNodeTexCoord")
    brk = _maprange(nt, _noise(nt, tc.outputs["Object"], 0.35, 4.0, 0.6), 0.3, 0.7, 0.35, 1.0)
    edge = _math(nt, "MULTIPLY", _math(nt, "POWER", lw.outputs["Facing"], 2.2), brk)
    nt.links.new(_scale_col(nt, rgba(rim_color), edge), bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = rim
    return m
