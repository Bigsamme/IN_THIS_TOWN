#!/usr/bin/env python3
"""Procedural story props (our own designs, no downloads): writes assets/props/<name>.blend/.json/.png.

    python tools/make_props.py                     # draws the label textures, then runs Blender to model
    Blender -b --python tools/make_props.py -- cereal_box

cereal_box   a 0.20 x 0.07 x 0.28 m cereal carton ("MOON LOOPS"), origin bottom centre, front = -y
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "props"
TEX = ROOT / "assets" / "textures" / "props"
FONT = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
FONT2 = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
PROPS = {"cereal_box": {"size": (0.20, 0.07, 0.28)}}


def draw_cereal_label(path: Path):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 512, 716                                         # 0.20 x 0.28 front panel
    im = Image.new("RGB", (W, H), (214, 38, 46))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 70], fill=(255, 206, 46))
    d.rectangle([0, H - 60, W, H], fill=(255, 206, 46))
    font = ImageFont.truetype(FONT if os.path.exists(FONT) else FONT2, 96)
    small = ImageFont.truetype(FONT2, 34)
    for k, word in enumerate(("MOON", "LOOPS")):
        w = d.textlength(word, font=font)
        y = 96 + k * 104
        d.text(((W - w) / 2 + 5, y + 5), word, font=font, fill=(90, 10, 20))
        d.text(((W - w) / 2, y), word, font=font, fill=(255, 255, 255))
    # the bowl with loops
    cx, cy = W // 2, 520
    d.ellipse([cx - 190, cy - 40, cx + 190, cy + 40], fill=(240, 240, 245))
    d.chord([cx - 190, cy - 120, cx + 190, cy + 130], 0, 180, fill=(70, 120, 200))
    cols = [(255, 140, 30), (120, 200, 60), (250, 220, 60), (180, 90, 200), (255, 90, 120)]
    for k in range(11):
        x = cx - 150 + (k * 29) % 300
        y = cy - 30 - (k * 37) % 50
        d.ellipse([x - 22, y - 22, x + 22, y + 22], fill=cols[k % 5])
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(240, 240, 245))
    w = d.textlength("NIGHT SHIFT SIZE", font=small)
    d.text(((W - w) / 2, 18), "NIGHT SHIFT SIZE", font=small, fill=(150, 20, 30))
    im.save(path)


def build_blend(name: str):
    import bmesh
    import bpy
    spec = PROPS[name]
    sx, sy, sz = spec["size"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    side = bpy.data.materials.new(name + "_side")
    side.use_nodes = True
    side.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.96, 0.62, 0.03, 1)
    side.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.55
    front = bpy.data.materials.new(name + "_front")
    front.use_nodes = True
    nt = front.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(TEX / (name + "_front.png")))
    tex.image.pack()
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.5
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = (v.co.z + 0.5) * sz                         # origin at the bottom centre
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        if abs(n.y) > 0.9:                                    # front (-y) and back (+y): the label
            f.material_index = 1
            for lp in f.loops:
                u = (lp.vert.co.x / sx + 0.5)
                lp[uv].uv = ((u if n.y < 0 else 1 - u), lp.vert.co.z / sz)
        else:
            f.material_index = 0
            for lp in f.loops:
                lp[uv].uv = (0.5, 0.5)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(side)
    me.materials.append(front)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bev = ob.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = 0.004, 2
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / (name + ".blend")), compress=True)
    man = {"name": name, "kind": "prop", "meta": {"license": "own", "author": "IN_THIS_TOWN",
                                                  "source": "tools/make_props.py (procedural)"},
           "scale_factor": 1.0, "sources": [], "origin": "bottom_center", "grip": "center",
           "textures": {"missing": [], "problems_before_pack": [], "packed": 1},
           "stats": {"objects": 1, "meshes": 1, "materials": 2, "images": 1},
           "dimensions": [sx, sy, sz], "blender_version": bpy.app.version_string, "blend": name + ".blend",
           "thumbnail": name + ".png"}
    (OUT / (name + ".json")).write_text(json.dumps(man, indent=2))
    print("SAVED", OUT / (name + ".blend"))


def main():
    if "--" in sys.argv:                                      # inside Blender
        for name in sys.argv[sys.argv.index("--") + 1:] or list(PROPS):
            build_blend(name)
        return 0
    TEX.mkdir(parents=True, exist_ok=True)
    draw_cereal_label(TEX / "cereal_box_front.png")
    from PIL import Image
    Image.open(TEX / "cereal_box_front.png").resize((256, 358)).save(OUT / "cereal_box.png")
    sys.path.insert(0, str(ROOT))
    from engine.config import find_blender
    subprocess.run([str(find_blender().path), "-b", "--python", __file__, "--", *PROPS], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
