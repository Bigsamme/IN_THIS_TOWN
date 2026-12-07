#!/usr/bin/env python3
"""Draw classic Roblox Shirt / Pants templates (585x559 PNG) from an outfit spec.

The layout is Roblox's classic clothing template, so the R6 body built by prep_blend
can wear either these generated outfits or any template-format PNG you own.
Transparent pixels show the body colour underneath (exactly like Roblox).

    python tools/make_outfits.py                # every character in asset_catalog.yaml
    python tools/make_outfits.py --name kid

Outfit spec (asset_catalog.yaml -> characters[].r6.outfit):
    shirt:  {color, style: tee|longsleeve|hoodie|jacket|suit|uniform|torn|tank, accent, detail: [...]}
    pants:  {color, style: jeans|slacks|shorts|torn, shoes, belt}
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import zlib
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "textures" / "outfits"
W, H = 585, 559

# Classic template regions (x0, y0, x1, y1), end-exclusive. Torso faces are 128x128 (U/D 128x64),
# limb faces 64x128 (U/D 64x64). "R"/"L" limb = the character's right/left limb.
TORSO = {"U": (231, 8, 359, 72), "F": (231, 74, 359, 202), "D": (231, 204, 359, 268),
         "L": (361, 74, 425, 202), "R": (165, 74, 229, 202), "B": (427, 74, 555, 202)}
LIMB_R = {"U": (217, 289, 281, 353), "F": (217, 355, 281, 483), "D": (217, 485, 281, 549),
          "L": (151, 355, 215, 483), "B": (85, 355, 149, 483), "R": (19, 355, 83, 483)}
LIMB_L = {"U": (308, 289, 372, 353), "F": (308, 355, 372, 483), "D": (308, 485, 372, 549),
          "L": (374, 355, 438, 483), "B": (440, 355, 504, 483), "R": (506, 355, 570, 483)}
REGIONS = {"torso": TORSO, "limb_R": LIMB_R, "limb_L": LIMB_L}
SIDES = ("F", "L", "B", "R")  # wrap order around a limb, used for horizontal seams


def rgb(c, a=255):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (a,)
    if max(c) <= 1.0:
        c = [round(v * 255) for v in c]
    return tuple(int(v) for v in c[:3]) + (a,)


def shade(c, f):
    r, g, b, a = c
    return (max(0, min(255, int(r * f))), max(0, min(255, int(g * f))), max(0, min(255, int(b * f))), a)


def fill(d, box, col):
    x0, y0, x1, y1 = box
    d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=col)


def band(d, box, frac0, frac1, col):
    """Horizontal band across a vertical face: frac 0 = top of the face, 1 = bottom."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    d.rectangle([x0, y0 + int(h * frac0), x1 - 1, y0 + int(h * frac1) - 1], fill=col)


def soft_noise(im, box, amount=6, seed=0):
    """Very subtle fabric variation so flat colours don't look like untextured plastic."""
    rnd = random.Random(seed)
    px = im.load()
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            n = rnd.randint(-amount, amount)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)), a)


# ---------------------------------------------------------------------------- shirt

def draw_shirt(spec: dict, seed=1) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    style = spec.get("style", "tee")
    col = rgb(spec.get("color", [0.2, 0.4, 0.85]))
    acc = rgb(spec.get("accent", shade(col, 0.7)))
    dark = shade(col, 0.82)
    # torso
    for k, box in TORSO.items():
        if style == "tank" and k in ("L", "R"):
            fill(d, box, col)
            continue
        fill(d, box, col)
    # sleeves: fraction of the arm covered from the top
    sleeve = {"tee": 0.42, "torn": 0.36, "tank": 0.0, "uniform": 0.42}.get(style, 1.0)
    sleeve = spec.get("sleeve", sleeve)
    for limb in (LIMB_R, LIMB_L):
        if sleeve > 0:
            fill(d, limb["U"], col)
            for s in SIDES:
                band(d, limb[s], 0, sleeve, col)
            if sleeve >= 1.0:
                fill(d, limb["D"], col)
                if style in ("hoodie", "longsleeve", "jacket"):
                    for s in SIDES:  # cuffs
                        band(d, limb[s], 0.9, 1.0, dark)
            else:
                for s in SIDES:  # sleeve hem
                    band(d, limb[s], sleeve - 0.05, sleeve, dark)
    F = TORSO["F"]
    fx0, fy0, fx1, fy1 = F
    cx = (fx0 + fx1) // 2
    if style in ("tee", "torn", "tank", "longsleeve"):
        # crew neck collar on front/back
        d.chord([cx - 26, fy0 - 18, cx + 26, fy0 + 16], 0, 180, fill=dark)
        d.chord([cx - 22, fy0 - 16, cx + 22, fy0 + 11], 0, 180, fill=(0, 0, 0, 0))
    if style == "hoodie":
        d.polygon([(cx - 34, fy0), (cx, fy0 + 26), (cx + 34, fy0)], fill=dark)  # hood seam
        d.line([(cx - 9, fy0 + 20), (cx - 11, fy0 + 52)], fill=(245, 245, 245, 255), width=3)  # strings
        d.line([(cx + 9, fy0 + 20), (cx + 11, fy0 + 52)], fill=(245, 245, 245, 255), width=3)
        d.rounded_rectangle([fx0 + 26, fy0 + 82, fx1 - 26, fy1 - 10], 8, fill=dark)  # kangaroo pocket
        band(d, F, 0.92, 1.0, dark)
        B = TORSO["B"]
        d.ellipse([B[0] + 30, B[1] - 20, B[2] - 30, B[1] + 34], fill=dark)  # hood on the back
    if style == "jacket":
        d.rectangle([cx - 2, fy0, cx + 2, fy1], fill=acc)  # zipper
        d.polygon([(cx - 30, fy0), (cx - 4, fy0 + 30), (cx - 4, fy0)], fill=dark)
        d.polygon([(cx + 30, fy0), (cx + 4, fy0 + 30), (cx + 4, fy0)], fill=dark)
        d.rectangle([fx0 + 14, fy0 + 70, fx0 + 40, fy0 + 74], fill=dark)
        d.rectangle([fx1 - 40, fy0 + 70, fx1 - 14, fy0 + 74], fill=dark)
    if style == "suit":
        shirt_w = rgb(spec.get("inner", [0.96, 0.96, 0.96]))
        d.polygon([(cx - 26, fy0), (cx + 26, fy0), (cx, fy0 + 70)], fill=shirt_w)
        tie = rgb(spec.get("accent", [0.75, 0.1, 0.12]))
        d.polygon([(cx - 7, fy0 + 4), (cx + 7, fy0 + 4), (cx + 4, fy0 + 14), (cx - 4, fy0 + 14)], fill=tie)
        d.polygon([(cx - 4, fy0 + 14), (cx + 4, fy0 + 14), (cx + 9, fy0 + 62), (cx, fy0 + 72), (cx - 9, fy0 + 62)], fill=tie)
        d.line([(cx - 26, fy0), (cx - 6, fy0 + 76)], fill=dark, width=4)  # lapels
        d.line([(cx + 26, fy0), (cx + 6, fy0 + 76)], fill=dark, width=4)
        for y in (fy0 + 86, fy0 + 106):
            d.ellipse([cx - 4, y - 4, cx + 4, y + 4], fill=shade(col, 0.6))
    if style == "uniform":
        d.polygon([(cx - 28, fy0), (cx, fy0 + 22), (cx + 28, fy0)], fill=dark)
        d.rectangle([cx - 2, fy0 + 20, cx + 2, fy1], fill=dark)  # placket
        for y in range(fy0 + 34, fy1 - 6, 22):
            d.ellipse([cx - 4, y - 4, cx + 4, y + 4], fill=(230, 230, 235, 255))
        d.rectangle([fx0 + 16, fy0 + 30, fx0 + 46, fy0 + 52], outline=dark, width=3)  # pockets
        d.rectangle([fx1 - 46, fy0 + 30, fx1 - 16, fy0 + 52], outline=dark, width=3)
        badge = rgb(spec.get("accent", [0.95, 0.78, 0.2]))
        bx, by = fx1 - 31, fy0 + 22  # badge on the character's left chest (image right)
        pts = [(bx + 10 * math.cos(a), by + 10 * math.sin(a)) for a in [i * math.pi / 3 + math.pi / 6 for i in range(6)]]
        d.polygon(pts, fill=badge, outline=shade(badge, 0.6))
        for limb in (LIMB_R, LIMB_L):  # shoulder patches
            d.rectangle([limb["R"][0] + 14, limb["R"][1] + 12, limb["R"][2] - 14, limb["R"][1] + 40], fill=acc)
            d.rectangle([limb["L"][0] + 14, limb["L"][1] + 12, limb["L"][2] - 14, limb["L"][1] + 40], fill=acc)
    if style == "torn":
        rnd = random.Random(seed)
        for k in ("F", "B"):
            x0, y0, x1, y1 = TORSO[k]
            pts = [(x0, y1)]
            x = x0
            while x < x1:
                x = min(x1, x + rnd.randint(8, 18))
                pts.append((x, y1 - rnd.randint(6, 26)))
            pts.append((x1, y1))
            d.polygon(pts, fill=(0, 0, 0, 0))
            for _ in range(3):  # holes and stains
                hx, hy = rnd.randint(x0 + 12, x1 - 12), rnd.randint(y0 + 20, y1 - 30)
                d.ellipse([hx - 7, hy - 5, hx + 7, hy + 5], fill=(0, 0, 0, 0))
                sx, sy = rnd.randint(x0 + 10, x1 - 10), rnd.randint(y0 + 10, y1 - 30)
                d.ellipse([sx - 9, sy - 6, sx + 9, sy + 6], fill=shade(col, 0.62))
    for det in spec.get("detail", []):
        kind = det.get("kind")
        c2 = rgb(det.get("color", [1, 1, 1]))
        if kind == "stripe":  # horizontal chest stripe around the torso
            for k in ("F", "B", "L", "R"):
                band(d, TORSO[k], det.get("y0", 0.32), det.get("y1", 0.46), c2)
        elif kind == "emblem":  # simple shape on the chest
            r = det.get("size", 18)
            shape = det.get("shape", "circle")
            ey = fy0 + int((fy1 - fy0) * det.get("y", 0.42))
            if shape == "star":
                pts = []
                for i in range(10):
                    a = -math.pi / 2 + i * math.pi / 5
                    rr = r if i % 2 == 0 else r * 0.45
                    pts.append((cx + rr * math.cos(a), ey + rr * math.sin(a)))
                d.polygon(pts, fill=c2)
            elif shape == "bolt":
                d.polygon([(cx + 4, ey - r), (cx - 10, ey + 2), (cx, ey + 2), (cx - 4, ey + r), (cx + 10, ey - 2), (cx, ey - 2)], fill=c2)
            else:
                d.ellipse([cx - r, ey - r, cx + r, ey + r], fill=c2)
        elif kind == "sash":  # diagonal sash across the front (mayor)
            d.polygon([(fx0 + 6, fy0), (fx0 + 30, fy0), (fx1 - 4, fy1 - 24), (fx1 - 4, fy1)], fill=c2)
            d.line([(fx0 + 6, fy0), (fx1 - 4, fy1)], fill=shade(c2, 0.7), width=2)
        elif kind == "plaid":
            step = det.get("step", 16)
            for key, box in [("t" + k, b) for k, b in TORSO.items()] + [("a", b) for limb in (LIMB_R, LIMB_L) for b in limb.values()]:
                x0, y0, x1, y1 = box
                for x in range(x0 + step // 2, x1, step):
                    d.line([(x, y0), (x, y1 - 1)], fill=c2[:3] + (70,), width=4)
                for y in range(y0 + step // 2, y1, step):
                    d.line([(x0, y), (x1 - 1, y)], fill=c2[:3] + (70,), width=4)
    soft_noise(im, (0, 0, W, H), amount=4, seed=seed)
    return im


# ---------------------------------------------------------------------------- pants

def draw_pants(spec: dict, seed=2) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    style = spec.get("style", "jeans")
    col = rgb(spec.get("color", [0.16, 0.22, 0.42]))
    dark = shade(col, 0.78)
    shoes = rgb(spec.get("shoes", [0.12, 0.12, 0.14]))
    sole = rgb(spec.get("sole", [0.94, 0.94, 0.94])) if spec.get("sneakers", True) else shade(shoes, 0.7)
    # lower torso: waist/hips area of pants covers the bottom of the torso
    hip = spec.get("rise", 0.18)
    for k in ("F", "B", "L", "R"):
        band(d, TORSO[k], 1 - hip, 1.0, col)
    fill(d, TORSO["D"], col)
    if spec.get("belt", True):
        belt = rgb(spec.get("belt_color", [0.18, 0.12, 0.08]))
        for k in ("F", "B", "L", "R"):
            band(d, TORSO[k], 1 - hip, 1 - hip + 0.06, belt)
        F = TORSO["F"]
        cx = (F[0] + F[2]) // 2
        by = F[1] + int((F[3] - F[1]) * (1 - hip + 0.03))
        d.rectangle([cx - 7, by - 5, cx + 7, by + 5], outline=(200, 190, 120, 255), width=2)
    length = {"shorts": 0.45}.get(style, 1.0)
    shoe_h = spec.get("shoe_height", 0.14)
    for limb in (LIMB_R, LIMB_L):
        fill(d, limb["U"], col)
        for s in SIDES:
            band(d, limb[s], 0, length, col)
            if style == "jeans":
                x0, y0, x1, y1 = limb[s]
                d.line([(x0 + 3, y0), (x0 + 3, y1)], fill=shade(col, 0.9), width=1)  # seam
            if length < 1.0:
                band(d, limb[s], length - 0.05, length, dark)
            band(d, limb[s], 1 - shoe_h, 1.0, shoes)
            band(d, limb[s], 1 - 0.035, 1.0, sole)
        fill(d, limb["D"], sole)
        if spec.get("sneakers", True):  # toe cap on the front face
            x0, y0, x1, y1 = limb["F"]
            d.rectangle([x0, y1 - int((y1 - y0) * shoe_h), x1 - 1, y1 - int((y1 - y0) * shoe_h) + 4], fill=sole)
    if style == "torn":
        rnd = random.Random(seed)
        for limb in (LIMB_R, LIMB_L):
            for s in ("F", "B"):
                x0, y0, x1, y1 = limb[s]
                yy = y0 + int((y1 - y0) * 0.68)
                pts = [(x0, yy)]
                x = x0
                while x < x1:
                    x = min(x1, x + rnd.randint(6, 12))
                    pts.append((x, yy + rnd.randint(-6, 10)))
                pts += [(x1, yy + 26), (x0, yy + 26)]
                d.polygon(pts, fill=(0, 0, 0, 0))
                band(d, limb[s], 1 - shoe_h, 1.0, shoes)
    soft_noise(im, (0, 0, W, H), amount=4, seed=seed)
    return im


def build(name: str, outfit: dict) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    s = draw_shirt(outfit.get("shirt", {}), seed=zlib.crc32(name.encode()) & 0xFFFF)
    p = draw_pants(outfit.get("pants", {}), seed=(zlib.crc32(name.encode()) >> 3) & 0xFFFF)
    sp, pp = OUT / f"{name}_shirt.png", OUT / f"{name}_pants.png"
    s.save(sp)
    p.save(pp)
    return {"shirt": str(sp), "pants": str(pp)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--name")
    a = ap.parse_args(argv)
    cat = yaml.safe_load((ROOT / "tools" / "asset_catalog.yaml").read_text())
    res = {}
    for c in cat.get("characters", []):
        if a.name and c["name"] != a.name:
            continue
        outfit = (c.get("r6") or {}).get("outfit")
        if outfit:
            res[c["name"]] = build(c["name"], outfit)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    sys.exit(main())
