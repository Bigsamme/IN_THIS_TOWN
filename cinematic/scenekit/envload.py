"""Load a pre-built .blend environment into the current scene and animate it.

    env = load_environment("harbor_pier", look="twilight_dusk")
    animate(env, t)                                  # every frame

Appends the ENV_<id> collection, hides the anchor empties, and gathers what a lighting preset retunes and
what moves: practical lights, emissive materials, water and wet materials, and objects tagged with custom
properties by the builder: "bob" (boats), "spin" (turns per second: a lighthouse beam), "sway" (signs,
hanging lamps) and "flicker" (lights that stutter).
Opt-in tags (objects without them are untouched):
  "wheel"        turns per second about the object's local X (a Ferris wheel whose disc faces +-x);
  "hang"         degrees of sway for a child of a "wheel": it counter-rotates by the wheel's angle so it hangs level;
  "drift"        metres of slow wander in x / y (mist banks);
  "flap"         degrees of gusty flutter about local X (torn awnings, flags, tarps);
  "blink"        period in seconds: a navigation light (LIGHT energy or the MESH's own emissive material);
  "emit_flicker" 0..1 stutter for a LIGHT or the MESH's own emissive material (failing bulb, neon, window);
                 an optional "phase" property lets a bulb and its light stutter together.
"""
from __future__ import annotations

import json
import math
import os

import bpy

from . import lighting
from .common import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_ROOT = os.path.join(ROOT, "assets", "environments")
MANIFEST = os.path.join(ENV_ROOT, "environments_manifest.json")


ANIM_TAGS = ("bob", "spin", "sway", "flicker", "wheel", "hang", "drift", "flap", "blink", "emit_flicker")
EMIT_TAGS = ("blink", "emit_flicker")


def manifest() -> dict:
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


def _base(name: str) -> str:
    """Appended data may get ".001" suffixes when names collide: compare by the original name."""
    head, _, tail = name.rpartition(".")
    return head if head and tail.isdigit() else name


def load_environment(env_id: str, col=None, look: str | None = None) -> dict:
    env = manifest()["environments"][env_id]
    path = os.path.join(ENV_ROOT, env["blend"])
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.collections = [env["collection"]]
    root = dst.collections[0]
    (col or bpy.context.scene.collection).children.link(root)
    subs = {_base(c.name): c for c in root.children_recursive}
    objs = list(root.all_objects)
    mats = {}
    for ob in objs:
        for slot in getattr(ob, "material_slots", []):
            if slot.material:
                mats.setdefault(_base(slot.material.name), slot.material)
    pcols = [subs[c] for c in env["practical_lights"] if c in subs]
    water_names = set(env["water"]["objects"])
    water_objs = [ob for ob in objs if _base(ob.name) in water_names]
    anchors = subs.get("ANCHORS_%s" % env_id)
    if anchors is not None:
        anchors.hide_render = True
    h = {"id": env_id, "env": env, "root": root, "objects": objs,
         "practicals": [ob for c in pcols for ob in c.all_objects if ob.type == "LIGHT"],
         "emissive": [mats[n] for n in env["emissive_materials"] if n in mats],
         "water_materials": list({m.name: m for ob in water_objs for m in ob.data.materials if m}.values()),
         "wet_materials": [mats[n] for n in env["wet_surfaces"] if n in mats],
         "animated": [ob for ob in objs if any(k in ob for k in ANIM_TAGS)],
         "water_objects": water_objs,
         "water_z": float(env["water"]["z"])}
    for ob in h["animated"]:
        ob["rest_loc"] = list(ob.location)
        ob["rest_rot"] = list(ob.rotation_euler)
    if look:
        apply_look(h, look)
    return h


def apply_look(h: dict, look: str) -> None:
    lighting.tune_practicals(look, h["practicals"], h["emissive"])
    for m in h["water_materials"]:
        lighting.tune_water(m, look)
    wet = lighting.preset(look)["wet"]
    for m in h["wet_materials"]:
        lighting.set_wetness(m, wet["wetness"], wet["puddles"])
    for ob in h["animated"]:                       # remember the tuned glow that blink / emit_flicker modulate
        if ob.type == "MESH" and any(k in ob for k in EMIT_TAGS):
            for n in _emission_nodes(ob):
                n.id_data["tuned_emission"] = n.inputs["Emission Strength"].default_value


def _emission_nodes(ob):
    """Principled nodes of the object's OWN emissive materials (the builder gives each animated one its own)."""
    out = []
    for slot in getattr(ob, "material_slots", []):
        m = slot.material
        if m and m.use_nodes:
            out += [n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"
                    and (n.inputs["Emission Strength"].default_value > 0 or "tuned_emission" in m)]
    return out


def _set_glow(ob, factor: float) -> None:
    if ob.type == "LIGHT":
        ob.data.energy = ob.get("tuned_energy", ob.get("base_energy", ob.data.energy)) * factor
        return
    for n in _emission_nodes(ob):
        m = n.id_data
        base = m.get("tuned_emission", m.get("base_emission", n.inputs["Emission Strength"].default_value))
        m["tuned_emission"] = base
        n.inputs["Emission Strength"].default_value = base * factor


def animate(h: dict, t: float) -> None:
    for k, ob in enumerate(h["animated"]):
        loc, rot = ob["rest_loc"], ob["rest_rot"]
        ph = k * 1.7
        if "bob" in ob:
            a = float(ob["bob"])
            ob.location = (loc[0], loc[1], loc[2] + 0.045 * a * math.sin(t * 1.25 + ph))
            ob.rotation_euler = (rot[0] + 0.035 * a * math.sin(t * 0.9 + ph + 0.6),
                                 rot[1] + 0.05 * a * math.sin(t * 1.1 + ph), rot[2])
        if "spin" in ob:
            ob.rotation_euler = (rot[0], rot[1], rot[2] + 2 * math.pi * float(ob["spin"]) * t)
        if "sway" in ob:                                   # degrees of swing about local X
            ob.rotation_euler = (rot[0] + math.radians(float(ob["sway"])) * wave(t, 0.35, ph), rot[1], rot[2])
        if "flicker" in ob and ob.type == "LIGHT":
            base = ob.get("tuned_energy", ob.get("base_energy", ob.data.energy))
            dip = max(0.0, wave(t * 3.0, 1.7, ph)) ** 4         # mostly steady, occasional stutters
            ob.data.energy = base * (1.0 - float(ob["flicker"]) * dip)
        if "wheel" in ob:                                  # a Ferris wheel: slow constant turn about local X
            ob.rotation_euler = (rot[0] + 2 * math.pi * float(ob["wheel"]) * t, rot[1], rot[2])
        if "hang" in ob:                                   # a gondola: cancel the parent wheel's turn, then sway
            par = ob.parent
            th = 2 * math.pi * float(par["wheel"]) * t if par is not None and "wheel" in par else 0.0
            ob.rotation_euler = (rot[0] - th + math.radians(float(ob["hang"])) * wave(t, 0.42, ph), rot[1], rot[2])
        if "drift" in ob:                                  # mist banks wander slowly; never a visible loop
            a = float(ob["drift"])
            ob.location = (loc[0] + a * wave(t, 0.031, ph), loc[1] + 0.5 * a * wave(t, 0.023, ph + 1.3), loc[2])
        if "flap" in ob:                                   # canvas in gusts: a slow gust envelope on a fast flutter
            gust = 0.55 + 0.45 * wave(t, 0.09, ph)
            flut = 0.65 * math.sin(2 * math.pi * 1.55 * t + ph) + 0.35 * math.sin(2 * math.pi * 3.7 * t + 2.0 * ph)
            ob.rotation_euler = (rot[0] + math.radians(float(ob["flap"])) * gust * flut, rot[1], rot[2])
        if "blink" in ob:                                  # navigation light: short soft-edged flash per period
            per = max(0.2, float(ob["blink"]))
            u = ((t + float(ob.get("phase", 0.0))) % per) / per
            _set_glow(ob, 0.04 + 0.96 * max(0.0, min(1.0, (0.3 - abs(u - 0.18)) / 0.12)))
        if "emit_flicker" in ob:                           # a failing bulb: mostly on, bursts of stutter
            p = float(ob.get("phase", ph))
            dip = max(0.0, wave(t * 2.2, 0.9, p)) ** 3
            buzz = 0.5 + 0.5 * math.sin(t * 61.0 + p * 7.0)
            _set_glow(ob, 1.0 - float(ob["emit_flicker"]) * min(1.0, dip * 2.2) * (0.35 + 0.65 * buzz))
    for m in h["water_materials"]:
        lighting.animate_water(m, t)
