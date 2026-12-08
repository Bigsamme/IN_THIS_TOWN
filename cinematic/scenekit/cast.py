"""Blocky Roblox-style R6 stand-ins for shot lists (Blender side). Optional: a shot list without "cast" is
untouched. Used where a shot needs a body in it, e.g. an over-the-shoulder needs a shoulder.

    "cast": [{"spawn": "pier_end", "yaw": 180, "colors": {"torso": "#c4281c", "legs": "#1b2a4a"}}]

Proportions are R6 in studs (torso 2x1x2, limbs 1x1x2, a rounded cylinder head 1.2 tall), smooth plastic,
bevelled so the edges catch the practicals. The checker gets the same box from common.figure_box.
"""
from __future__ import annotations

import math

import bmesh
import bpy

from .common import FIG_STUD, rgba

DEFAULT = {"skin": "#eab892", "torso": "#2d5ba8", "arms": "#eab892", "legs": "#24324f", "hair": "#2a1b14"}


def _plastic(name, hexcol):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba(hexcol)
    b.inputs["Roughness"].default_value = 0.32
    b.inputs["Specular IOR Level"].default_value = 0.5
    return m


def _box(bm, c, s):
    v = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.scale(bm, vec=s, verts=v)
    bmesh.ops.translate(bm, vec=c, verts=v)


def build(entry, env_entry, col):
    sp = env_entry["spawns"][entry["spawn"]]
    yaw = float(entry.get("yaw", sp["yaw"]))
    cols = dict(DEFAULT, **(entry.get("colors") or {}))
    k = FIG_STUD
    root = bpy.data.objects.new("cast_%s" % entry["spawn"], None)
    col.objects.link(root)
    root.location = sp["pos"]
    root.rotation_euler = (0.0, 0.0, math.radians(yaw))
    parts = (("torso", (0, 0, 3), (2, 1, 2)), ("arms", (1.5, 0, 3), (1, 1, 2)), ("arms", (-1.5, 0, 3), (1, 1, 2)),
             ("legs", (0.5, 0, 1), (1, 1, 2)), ("legs", (-0.5, 0, 1), (1, 1, 2)))
    for i, (key, c, s) in enumerate(parts):
        bm = bmesh.new()
        _box(bm, [v * k for v in c], [v * k for v in s])
        me = bpy.data.meshes.new("cast_part%d" % i)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(_plastic("cast_%s_%d" % (key, i), cols[key]))
        ob = bpy.data.objects.new(me.name, me)
        col.objects.link(ob)
        ob.parent = root
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width, bv.segments = 0.065 * k, 2
    for name, z0, h, r, colkey in (("head", 4.0, 1.2, 0.6, "skin"), ("hair", 4.75, 0.5, 0.66, "hair")):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=r * k, radius2=r * k, depth=h * k)
        bmesh.ops.translate(bm, vec=(0, 0.03 * k if name == "hair" else 0, (z0 + h / 2) * k), verts=bm.verts)
        me = bpy.data.meshes.new("cast_" + name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(_plastic("cast_" + name, cols[colkey]))
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(me.name, me)
        col.objects.link(ob)
        ob.parent = root
        bv = ob.modifiers.new("bevel", "BEVEL")         # the pill-shaped R6 head: rounded rims
        bv.width, bv.segments, bv.limit_method = 0.28 * k, 5, "ANGLE"
    return root
