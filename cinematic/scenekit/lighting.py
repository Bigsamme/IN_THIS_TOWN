"""Cinematic mood lighting: cool blue / slate ambient and sky against warm amber practical lights.

    twilight_dusk    last orange band on the horizon, slate-blue sky fill, amber lanterns + windows, light mist
    moonlit_night    cold moon key, deep navy ambient, sodium-amber streetlamps, low ground fog
    golden_hour      low warm sun key, lavender-blue shadows, practicals just waking up
    moody_interior   dim cool window light from outside, warm lamps carry the faces

Every preset uses AgX and a clamped compositor Fog Glow (render_shot.py), so lanterns and glowing eyes bloom
without washing out faces, and drives the wet / water shaders defined here.
"""
from __future__ import annotations

import math

import bmesh
import bpy

from .common import hex_rgb, rgba

PRESETS = {
    "twilight_dusk": {
        "sky": {"zenith": "#16213d", "mid": "#38507e", "horizon": "#e98a55", "ground": "#10141c",
                "strength": 0.62, "glow_az": 205.0, "glow": "#ff9a5c", "glow_strength": 1.15},
        "key": {"color": "#a9bff0", "energy": 0.55, "elev": 26.0, "az": 25.0, "angle": 0.2},      # cool sky key
        "sunset": {"color": "#ff7f42", "energy": 1.35, "elev": 5.0, "az": 205.0, "angle": 0.05},  # last sun
        "fill": {"color": "#4d6698", "energy": 30.0},                                             # cool bounce
        "practical": {"color": "#ffa44a", "energy_scale": 2.6, "emission": 10.0},
        "fog": {"density": 0.016, "color": "#8494bd", "anisotropy": 0.5},
        "wet": {"wetness": 0.62, "puddles": 0.45},
        "water": {"color": "#142630", "roughness": 0.06, "waves": 0.18},
        "look": "AgX - Medium High Contrast", "exposure": 0.35,
        "glare": {"threshold": 0.95, "strength": 0.3, "size": 7, "maximum": 5.0},
    },
    "moonlit_night": {
        "sky": {"zenith": "#070b18", "mid": "#142246", "horizon": "#2c3f6b", "ground": "#06080d",
                "strength": 0.42, "glow_az": 140.0, "glow": "#9fb4e8", "glow_strength": 0.4},
        "key": {"color": "#9db7ff", "energy": 0.85, "elev": 38.0, "az": 140.0, "angle": 0.03},    # moon
        "sunset": None,
        "fill": {"color": "#33497a", "energy": 22.0},
        "practical": {"color": "#ff9a3c", "energy_scale": 3.2, "emission": 12.0},
        "fog": {"density": 0.016, "color": "#5d6f9e", "anisotropy": 0.55},
        "wet": {"wetness": 0.8, "puddles": 0.6},
        "water": {"color": "#060d15", "roughness": 0.03, "waves": 0.14},
        "look": "AgX - Punchy", "exposure": 0.6,
        "glare": {"threshold": 0.85, "strength": 0.34, "size": 7, "maximum": 4.5},
    },
    "golden_hour": {
        "sky": {"zenith": "#4e74b8", "mid": "#9cb2d6", "horizon": "#ffc382", "ground": "#2a2520",
                "strength": 0.75, "glow_az": 230.0, "glow": "#ffb067", "glow_strength": 1.4},
        "key": {"color": "#ffb45e", "energy": 3.2, "elev": 9.0, "az": 230.0, "angle": 0.04},      # low warm sun
        "sunset": None,
        "fill": {"color": "#8193c9", "energy": 45.0},                                             # lavender shadows
        "practical": {"color": "#ffb05a", "energy_scale": 1.0, "emission": 4.0},
        "fog": {"density": 0.006, "color": "#e2b48c", "anisotropy": 0.6},
        "wet": {"wetness": 0.25, "puddles": 0.2},
        "water": {"color": "#16252c", "roughness": 0.05, "waves": 0.18},
        "look": "AgX - Medium High Contrast", "exposure": 0.0,
        "glare": {"threshold": 1.2, "strength": 0.2, "size": 7, "maximum": 6.0},
    },
    "moody_interior": {
        "sky": {"zenith": "#1a2236", "mid": "#26324d", "horizon": "#3a4a68", "ground": "#0d0f14",
                "strength": 0.3, "glow_az": 0.0, "glow": "#7f95c8", "glow_strength": 0.2},
        "key": {"color": "#8fa6dd", "energy": 0.35, "elev": 30.0, "az": -70.0, "angle": 0.1},     # cold window
        "sunset": None,
        "fill": {"color": "#3c4a6e", "energy": 15.0},
        "practical": {"color": "#ff9d47", "energy_scale": 2.6, "emission": 8.0},
        "fog": {"density": 0.02, "color": "#6a6f86", "anisotropy": 0.3},
        "wet": {"wetness": 0.0, "puddles": 0.0},
        "water": {"color": "#0c1418", "roughness": 0.05, "waves": 0.1},
        "look": "AgX - Punchy", "exposure": 0.45,
        "glare": {"threshold": 0.9, "strength": 0.26, "size": 6, "maximum": 4.0},
    },
    # an enclosed shop after hours: the tubes do the lighting; the "key" only leaks through the front windows
    "store_fluorescent": {
        "sky": {"zenith": "#0a0f1c", "mid": "#141d33", "horizon": "#26324d", "ground": "#08090c",
                "strength": 0.25, "glow_az": 0.0, "glow": "#5f75a8", "glow_strength": 0.1},
        "key": {"color": "#8fa6dd", "energy": 0.2, "elev": 30.0, "az": 180.0, "angle": 0.1},
        "sunset": None,
        "fill": {"color": "#dfe6f2", "energy": 18.0},
        "practical": {"color": "#eef2ff", "energy_scale": 1.0, "emission": 6.0},
        "fog": {"density": 0.004, "color": "#c8ccd6", "anisotropy": 0.2},
        "wet": {"wetness": 0.0, "puddles": 0.0},
        "water": {"color": "#0c1418", "roughness": 0.05, "waves": 0.1},
        "look": "AgX - Medium High Contrast", "exposure": 0.2,
        "glare": {"threshold": 1.1, "strength": 0.15, "size": 6, "maximum": 4.0},
    },
    # bright midday (recess, playground comedy): high warm-white sun, blue sky, sky-blue bounce, dry ground,
    # the set's night dressing (moon, night clouds, moonlight) hidden and its practicals / windows nearly off
    "daylight_bright": {
        "sky": {"zenith": "#3f7fd6", "mid": "#7fb2ee", "horizon": "#d8e8f7", "ground": "#4a4a44",
                "strength": 1.2, "glow_az": 160.0, "glow": "#fff2d8", "glow_strength": 0.5},
        "key": {"color": "#fff1dc", "energy": 4.2, "elev": 58.0, "az": 160.0, "angle": 0.03},     # high sun
        "sunset": None,
        "fill": {"color": "#a9c8f0", "energy": 70.0},                                             # sky bounce
        "practical": {"color": "#fff4e0", "energy_scale": 0.05, "emission": 0.3},
        "fog": {"density": 0.0, "color": "#d8e4f2", "anisotropy": 0.3},
        "wet": {"wetness": 0.0, "puddles": 0.0},
        "water": {"color": "#1d4a63", "roughness": 0.04, "waves": 0.18},
        "look": "AgX - Medium High Contrast", "exposure": 0.0,
        "glare": {"threshold": 1.6, "strength": 0.12, "size": 6, "maximum": 6.0},
        "hide": ("sky_moon", "sky_clouds", "moonlight", "haze_"),
    },
}
WARM_LIGHT = "#ffa44a"


# Minimum light for the dark looks. Night must stay readable: pure black faces and floors read as a broken
# render, not as mood. These are floors, not overrides, so a preset that is already brighter keeps its value,
# and golden_hour (daylight) is left alone. Ambient comes mostly from the moon key and the shadowless fill,
# so the moon still casts the shadows and the practicals still carry the warm accents.
LIGHT_FLOOR = {"key_energy": 2.0, "fill_energy": 75.0, "sky_strength": 0.95, "exposure": 1.0}
FLOORED = ("twilight_dusk", "moonlit_night", "moody_interior")


def preset(name: str | None) -> dict:
    key = name if name in PRESETS else "twilight_dusk"
    p = PRESETS[key]
    if key not in FLOORED:
        return p
    f = LIGHT_FLOOR
    p = {**p, "key": {**p["key"], "energy": max(p["key"]["energy"], f["key_energy"])},
         "fill": {**p["fill"], "energy": max(p["fill"]["energy"], f["fill_energy"])},
         "sky": {**p["sky"], "strength": max(p["sky"]["strength"], f["sky_strength"])},
         "exposure": max(p["exposure"], f["exposure"])}
    return p


def setup_render(scene, name: str) -> None:
    """EEVEE screen-space ray tracing (wet / water reflections), volumetrics out to 200 m, AgX look."""
    p = preset(name)
    ee = scene.eevee
    for attr, val in (("use_raytracing", True), ("ray_tracing_method", "SCREEN"), ("use_fast_gi", True),
                      ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                      ("volumetric_start", 0.5), ("volumetric_end", 200.0), ("volumetric_tile_size", "4"),
                      ("volumetric_samples", 48), ("use_volumetric_shadows", True),
                      ("volumetric_light_clamp", 6.0), ("clamp_surface_indirect", 8.0),
                      # wide lantern-lit shots need a big shadow pool, or dropped pages flicker frame to frame
                      ("shadow_pool_size", "1024")):
        try:
            setattr(ee, attr, val)
        except (AttributeError, TypeError):
            pass
    try:
        ee.ray_tracing_options.resolution_scale = "2"
        ee.ray_tracing_options.screen_trace_quality = 0.35
    except (AttributeError, TypeError):
        pass
    vs = scene.view_settings
    try:
        vs.view_transform = "AgX"
        vs.look = p["look"]
    except TypeError:
        pass
    vs.exposure = p["exposure"]


def apply_world(name: str) -> None:
    """Gradient sky (ground -> horizon band -> mid -> zenith) plus a warm glow lobe toward the last light.
    Mist is NOT a world volume (that blacks out the sky in EEVEE): see add_fog_volume."""
    s = preset(name)["sky"]
    w = bpy.data.worlds.get("cine_world") or bpy.data.worlds.new("cine_world")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "EASE"
    stops = ((0.0, s["ground"]), (0.47, s["ground"]), (0.5, s["horizon"]), (0.56, s["mid"]), (1.0, s["zenith"]))
    while len(cr.elements) < len(stops):
        cr.elements.new(0.5)
    for el, (pos, col) in zip(cr.elements, stops):
        el.position = pos
        el.color = rgba(col)
    mr = nt.nodes.new("ShaderNodeMapRange")          # view z in -1..1 -> 0..1
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    az = math.radians(s["glow_az"])
    dotn = nt.nodes.new("ShaderNodeVectorMath")
    dotn.operation = "DOT_PRODUCT"
    dotn.inputs[1].default_value = (-math.sin(az), math.cos(az), 0.08)
    nt.links.new(tc.outputs["Generated"], dotn.inputs[0])
    pos = nt.nodes.new("ShaderNodeMath")
    pos.operation = "MAXIMUM"
    pos.inputs[1].default_value = 0.0
    nt.links.new(dotn.outputs["Value"], pos.inputs[0])
    powr = nt.nodes.new("ShaderNodeMath")
    powr.operation = "POWER"
    powr.use_clamp = True
    powr.inputs[1].default_value = 10.0
    nt.links.new(pos.outputs[0], powr.inputs[0])
    band = nt.nodes.new("ShaderNodeMapRange")        # the glow hugs the horizon
    band.clamp = True
    band.inputs["From Min"].default_value = 0.0
    band.inputs["From Max"].default_value = 0.32
    band.inputs["To Min"].default_value = 1.0
    band.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], band.inputs["Value"])
    gb = nt.nodes.new("ShaderNodeMath")
    gb.operation = "MULTIPLY"
    nt.links.new(powr.outputs[0], gb.inputs[0])
    nt.links.new(band.outputs["Result"], gb.inputs[1])
    gm = nt.nodes.new("ShaderNodeMath")
    gm.operation = "MULTIPLY"
    gm.inputs[1].default_value = s["glow_strength"]
    nt.links.new(gb.outputs[0], gm.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "ADD"
    mix.inputs[7].default_value = rgba(s["glow"])
    nt.links.new(gm.outputs[0], mix.inputs[0])
    nt.links.new(ramp.outputs["Color"], mix.inputs[6])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = s["strength"]
    nt.links.new(mix.outputs[2], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])


def add_fog_volume(col, name: str, bounds_min, bounds_max):
    """Mist as a BOUNDED volume box: practicals scatter soft halos in it and distance hazes to slate blue."""
    fog = preset(name)["fog"]
    if fog["density"] <= 0:
        return None
    mn, mx = bounds_min, bounds_max
    me = bpy.data.meshes.new("cine_fog")
    bm = bmesh.new()
    verts = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.scale(bm, vec=[mx[i] - mn[i] for i in range(3)], verts=verts)
    bmesh.ops.translate(bm, vec=[(mx[i] + mn[i]) / 2 for i in range(3)], verts=verts)
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.new("cine_fog_" + name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = rgba(fog["color"])
    vol.inputs["Density"].default_value = fog["density"]
    vol.inputs["Anisotropy"].default_value = fog["anisotropy"]
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    me.materials.append(m)
    ob = bpy.data.objects.new("cine_fog", me)
    col.objects.link(ob)
    return ob


def _sun(col, name, spec):
    d = bpy.data.lights.new(name, "SUN")
    d.energy = spec["energy"]
    d.color = hex_rgb(spec["color"])
    d.angle = spec.get("angle", 0.05)
    ob = bpy.data.objects.new(name, d)
    ob.rotation_euler = (math.radians(90 - spec["elev"]), 0.0, math.radians(spec["az"]))
    col.objects.link(ob)
    return ob


def add_lights(name: str, col, center=(0.0, 0.0, 0.0)) -> list:
    """Cool key (sky / moon, or the low warm sun at golden hour), the last warm sunset band and a big shadowless
    cool fill. The warm practicals live in the environment and are tuned by tune_practicals()."""
    p = preset(name)
    obs = [_sun(col, "cine_key", p["key"])]
    if p.get("sunset"):
        obs.append(_sun(col, "cine_sunset", p["sunset"]))
    f = bpy.data.lights.new("cine_fill", "AREA")
    f.shape = "DISK"
    f.size = 30.0
    f.energy = p["fill"]["energy"] * 30.0
    f.color = hex_rgb(p["fill"]["color"])
    f.use_shadow = False
    f.volume_factor = 0.0          # an ambient cheat must not scatter in the mist
    fo = bpy.data.objects.new("cine_fill", f)
    fo.location = (center[0], center[1], center[2] + 25.0)
    col.objects.link(fo)
    obs.append(fo)
    return obs


def tune_practicals(name: str, lights, emissive_materials) -> None:
    """Warm the practical lights and emissive windows / lantern glass to the preset's amber."""
    p = preset(name)["practical"]
    for ob in lights:
        base = ob.get("base_energy", ob.data.energy)
        ob["base_energy"] = base
        ob.data.energy = base * p["energy_scale"]
        ob["tuned_energy"] = ob.data.energy
        if not ob.get("keep_color"):
            ob.data.color = hex_rgb(p["color"])
    for m in emissive_materials:
        if not m or not m.use_nodes:
            continue
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED" and n.inputs["Emission Strength"].default_value > 0:
                base = m.get("base_emission", n.inputs["Emission Strength"].default_value)
                m["base_emission"] = base
                n.inputs["Emission Strength"].default_value = base * p["emission"] / 10.0


def water_material(name: str = "water", look: str = "twilight_dusk"):
    """Dark glassy water: near-mirror roughness and two layers of 4D wave noise (advanced per frame by
    animate_water), so practical lights stretch into long warm streaks."""
    w = preset(look)["water"]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = "WATER_BSDF"
    bsdf.inputs["Base Color"].default_value = rgba(w["color"])
    bsdf.inputs["Roughness"].default_value = w["roughness"]
    bsdf.inputs["Specular IOR Level"].default_value = 0.6
    bsdf.inputs["IOR"].default_value = 1.33
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 2.6, 1.0)        # waves stretched along the shore
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    big = nt.nodes.new("ShaderNodeTexNoise")
    big.name = "WAVE_W"
    big.noise_dimensions = "4D"
    big.inputs["Scale"].default_value = 0.55
    big.inputs["Detail"].default_value = 3.0
    small = nt.nodes.new("ShaderNodeTexNoise")
    small.name = "WAVE_W2"
    small.noise_dimensions = "4D"
    small.inputs["Scale"].default_value = 4.5
    small.inputs["Detail"].default_value = 2.0
    for n in (big, small):
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    add.inputs[1].default_value = 0.35
    nt.links.new(small.outputs["Fac"], add.inputs[0])
    nt.links.new(big.outputs["Fac"], add.inputs[2])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.name = "WAVE_BUMP"
    bump.inputs["Strength"].default_value = w["waves"]
    bump.inputs["Distance"].default_value = 0.15
    nt.links.new(add.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return m


def tune_water(mat, name: str) -> None:
    w = preset(name)["water"]
    n = mat.node_tree.nodes
    if "WATER_BSDF" in n:
        n["WATER_BSDF"].inputs["Base Color"].default_value = rgba(w["color"])
        n["WATER_BSDF"].inputs["Roughness"].default_value = w["roughness"]
    if "WAVE_BUMP" in n:
        n["WAVE_BUMP"].inputs["Strength"].default_value = w["waves"]


def animate_water(mat, wt: float) -> None:
    """Advance the wave noise (world time, so a time-freeze freezes the water too)."""
    n = mat.node_tree.nodes
    if "WAVE_W" in n:
        n["WAVE_W"].inputs["W"].default_value = wt * 0.12
    if "WAVE_W2" in n:
        n["WAVE_W2"].inputs["W"].default_value = wt * 0.35


def make_wet(mat, wetness: float = 0.6, puddles: float = 0.45, scale: float = 0.35):
    """Make a dry material damp: darker and glossier everywhere, with mirror puddles where a noise mask dips.
    Inserts nodes named WET_* that set_wetness() retunes per preset. Keep the surface's bump LOW on wet decks:
    at grazing angles a damp coat over deep grain mirrors the sky as harsh zebra stripes."""
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or "WET_MASK" in nt.nodes:
        return mat
    rough_in, base_in = bsdf.inputs["Roughness"], bsdf.inputs["Base Color"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    mask = nt.nodes.new("ShaderNodeMapRange")
    mask.name = "WET_MASK"
    mask.inputs["From Min"].default_value = 0.62 - 0.22 * puddles
    mask.inputs["From Max"].default_value = 0.68 - 0.22 * puddles
    mask.inputs["To Min"].default_value = 1.0          # 1 = damp, 0 = puddle
    mask.inputs["To Max"].default_value = 0.0
    nt.links.new(noise.outputs["Fac"], mask.inputs["Value"])
    damp = nt.nodes.new("ShaderNodeMath")
    damp.name = "WET_ROUGH"
    damp.operation = "MULTIPLY"
    if rough_in.is_linked:
        nt.links.new(rough_in.links[0].from_socket, damp.inputs[0])
    else:
        damp.inputs[0].default_value = rough_in.default_value
    damp.inputs[1].default_value = 1.0 - 0.55 * wetness
    rmix = nt.nodes.new("ShaderNodeMix")
    rmix.data_type = "FLOAT"
    rmix.inputs["B"].default_value = 0.035
    nt.links.new(damp.outputs[0], rmix.inputs["A"])
    one_minus = nt.nodes.new("ShaderNodeMath")
    one_minus.operation = "SUBTRACT"
    one_minus.inputs[0].default_value = 1.0
    nt.links.new(mask.outputs["Result"], one_minus.inputs[1])
    pud = nt.nodes.new("ShaderNodeMath")
    pud.name = "WET_PUDDLE"
    pud.operation = "MULTIPLY"
    pud.inputs[1].default_value = wetness
    nt.links.new(one_minus.outputs[0], pud.inputs[0])
    nt.links.new(pud.outputs[0], rmix.inputs["Factor"])
    nt.links.new(rmix.outputs["Result"], rough_in)
    cmix = nt.nodes.new("ShaderNodeMix")
    cmix.name = "WET_COLOR"
    cmix.data_type = "RGBA"
    cmix.blend_type = "MULTIPLY"
    cmix.inputs["Factor"].default_value = 0.35 + 0.35 * wetness
    cmix.inputs[7].default_value = (0.42, 0.42, 0.45, 1.0)
    if base_in.is_linked:
        nt.links.new(base_in.links[0].from_socket, cmix.inputs[6])
    else:
        cmix.inputs[6].default_value = tuple(base_in.default_value)
    nt.links.new(cmix.outputs[2], base_in)
    return mat


def set_wetness(mat, wetness: float, puddles: float) -> None:
    n = mat.node_tree.nodes
    if "WET_MASK" not in n:
        return
    n["WET_MASK"].inputs["From Min"].default_value = 0.62 - 0.22 * puddles
    n["WET_MASK"].inputs["From Max"].default_value = 0.68 - 0.22 * puddles
    n["WET_ROUGH"].inputs[1].default_value = 1.0 - 0.55 * wetness
    n["WET_PUDDLE"].inputs[1].default_value = wetness
    n["WET_COLOR"].inputs["Factor"].default_value = 0.35 * wetness + 0.05


def add_reflection_probe(col, z: float, size: float = 60.0, center=(0.0, 0.0)):
    """A planar light probe on the water so lantern reflections stay correct off-screen."""
    try:
        bpy.ops.object.lightprobe_add(type="PLANE", location=(center[0], center[1], z + 0.01))
    except (TypeError, RuntimeError):
        return None
    ob = bpy.context.active_object
    ob.scale = (size / 2.0, size / 2.0, 1.0)
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    return ob
