#!/usr/bin/env python3
"""Draw the 2D face atlases (transparent PNG) used by the swappable face planes.

assets/faces/face_atlas.png   3x3 grid (face_atlas_f.png: lashes + finer brows), eyes+brows: neutral happy angry / shocked smug scared / bored sad
assets/faces/mouth_atlas.png  3x3 grid:            closed open_small open_wide / o_shape frown gasp / fear flat -
                              (frown/gasp/fear/flat: the closed mouth of sad/angry, shocked, scared, bored faces)
assets/faces/faces.json       index lookup for animator.py

Cells are 1024x512 (eyes) and 512x256 (mouth). Drawn at 4x and downsampled for clean edges.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "faces"

EXPRESSIONS = ["neutral", "happy", "angry", "shocked", "smug", "scared", "bored", "sad", "blink"]
MOUTHS = ["closed", "open_small", "open_wide", "o_shape", "frown", "gasp", "fear", "flat"]
# resting mouth per expression: a scared or shocked face never keeps the default smile
EXPRESSION_MOUTH = {"neutral": "closed", "happy": "closed", "smug": "closed", "angry": "frown", "sad": "frown",
                    "shocked": "gasp", "scared": "fear", "bored": "flat", "blink": "closed"}
BLUSH = (255, 120, 140, 95)
SWEAT = (150, 215, 255, 235)
TEAR = (120, 200, 255, 230)
INK = (18, 18, 22, 255)
WHITE = (255, 255, 255, 255)
MOUTH_IN = (90, 20, 30, 255)
TONGUE = (220, 90, 100, 255)
SS = 8  # supersample (drawn at 8x, saved at 2x the nominal cell size)
OUT_SCALE = 2


def _catchlight(d, cx, cy, r, big=0.36, small=0.16):
    """Two highlights on a dark pupil (top-left big, bottom-right small): the eyes read as alive and wet."""
    rb, rs = r * big, r * small
    d.ellipse([cx - r * 0.38 - rb, cy - r * 0.42 - rb, cx - r * 0.38 + rb, cy - r * 0.42 + rb], fill=WHITE)
    d.ellipse([cx + r * 0.36 - rs, cy + r * 0.34 - rs, cx + r * 0.36 + rs, cy + r * 0.34 + rs], fill=WHITE)


def _eye(d: ImageDraw.ImageDraw, cx, cy, w, h, kind):
    if kind == "blink":  # closed lids: a soft downward curve with a lash line
        d.arc([cx - w * 0.8, cy - h * 0.55, cx + w * 0.8, cy + h * 0.45], 20, 160, fill=INK, width=int(h * 0.2))
        return
    if kind == "happy":  # upside-down U arcs
        d.arc([cx - w, cy - h * 0.6, cx + w, cy + h * 1.1], 200, 340, fill=INK, width=int(h * 0.38))
        return
    if kind == "bored":  # heavy flat lids over both eyes, pupils low
        d.ellipse([cx - w * 0.8, cy - h * 0.45, cx + w * 0.8, cy + h * 0.9], fill=INK)
        d.rectangle([cx - w, cy - h * 1.2, cx + w, cy + h * 0.22], fill=(0, 0, 0, 0))
        d.rectangle([cx - w * 0.95, cy + h * 0.12, cx + w * 0.95, cy + h * 0.30], fill=INK)
        return
    if kind == "smug":   # half-lidded
        d.ellipse([cx - w * 0.8, cy - h * 0.55, cx + w * 0.8, cy + h * 0.85], fill=INK)
        d.rectangle([cx - w, cy - h * 1.2, cx + w, cy + h * 0.05], fill=(0, 0, 0, 0))
        d.line([cx - w * 0.95, cy + h * 0.05, cx + w * 0.95, cy + h * 0.05], fill=INK, width=int(h * 0.22))
        return
    if kind in {"shocked", "scared"}:  # big whites with small pupils
        d.ellipse([cx - w * 1.0, cy - h * 0.95, cx + w * 1.0, cy + h * 0.95], fill=WHITE, outline=INK, width=int(h * 0.16))
        pr = w * (0.34 if kind == "shocked" else 0.28)
        oy = h * (0.0 if kind == "shocked" else 0.25)
        d.ellipse([cx - pr, cy - pr + oy, cx + pr, cy + pr + oy], fill=INK)
        _catchlight(d, cx, cy + oy, pr, big=0.34, small=0.0)
        return
    # neutral / angry / sad: solid ovals with two catchlights
    d.ellipse([cx - w * 0.75, cy - h, cx + w * 0.75, cy + h], fill=INK)
    hr = w * 0.24
    d.ellipse([cx - w * 0.3 - hr, cy - h * 0.48 - hr, cx - w * 0.3 + hr, cy - h * 0.48 + hr], fill=WHITE)
    sr = w * 0.11
    d.ellipse([cx + w * 0.26 - sr, cy + h * 0.38 - sr, cx + w * 0.26 + sr, cy + h * 0.38 + sr], fill=WHITE)


def _lashes(d, cx, cy, w, h, kind, side):
    """Female variant: three short lashes spaced along the upper-outer rim of each eye."""
    if kind in {"happy", "smug", "bored", "blink"}:
        return
    rx, ry = (w * 1.0, h * 0.95) if kind in {"shocked", "scared"} else (w * 0.75, h)
    out = -1 if side == "R" else 1  # character's right eye sits on image left: lashes point outward
    for k, a_deg in enumerate((58, 38, 18)):  # angle above the horizontal, measured on the outer side
        a = math.radians(a_deg)
        bx, by = cx + out * rx * math.cos(a), cy - ry * math.sin(a)
        # outward normal of the ellipse at that point, tilted up a little
        nx, ny = out * math.cos(a) / rx, -math.sin(a) / ry
        nl = math.hypot(nx, ny)
        nx, ny = nx / nl, ny / nl - 0.35
        nl = math.hypot(nx, ny)
        nx, ny = nx / nl, ny / nl
        L, th = w * (0.42 - 0.06 * k), w * 0.085
        tx, ty = bx + nx * L, by + ny * L
        px, py = -ny, nx
        d.polygon([(bx + px * th - nx * th, by + py * th - ny * th), (bx - px * th - nx * th, by - py * th - ny * th), (tx, ty)], fill=INK)


def _brow(d, cx, cy, w, kind, side, variant="m"):
    t = int(w * (0.28 if variant == "m" else 0.17))
    s = -1 if side == "L" else 1  # L is the character's left = image right; inner brow ends dip when angry
    if kind == "angry":
        d.line([cx - w, cy - w * 0.2 * s, cx + w, cy + w * 0.35 * s], fill=INK, width=t)
    elif kind == "scared":
        d.line([cx - w, cy + w * 0.25 * s, cx + w, cy - w * 0.35 * s], fill=INK, width=t)
    elif kind == "shocked":
        d.arc([cx - w, cy - w * 0.45, cx + w, cy + w * 0.85], 200, 340, fill=INK, width=t)
    elif kind == "smug":
        if side == "R":
            d.line([cx - w, cy - w * 0.25, cx + w, cy - w * 0.25], fill=INK, width=t)
        else:
            d.arc([cx - w, cy - w * 0.8, cx + w, cy + w * 0.3], 200, 340, fill=INK, width=t)
    elif kind == "sad":  # inner ends raised
        d.line([cx - w, cy + w * 0.30 * s, cx + w, cy - w * 0.30 * s], fill=INK, width=t)
    elif kind == "bored":
        d.line([cx - w * 0.9, cy + w * 0.35, cx + w * 0.9, cy + w * 0.35], fill=INK, width=t)
    elif kind == "happy":
        d.arc([cx - w, cy - w * 0.55, cx + w, cy + w * 0.5], 210, 330, fill=INK, width=t)
    # neutral: no brows (classic toy look)


def _extras(im, kind, W, H, w, h):
    """Cheek blush on a happy / smug face, a sweat drop on a scared one, a tear on a sad one."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cy = H * 0.60
    if kind in ("happy", "smug"):
        for cx in (W * 0.30, W * 0.70):
            d.ellipse([cx - w * 0.75, cy + h * 0.78, cx + w * 0.75, cy + h * 1.18], fill=BLUSH)
    if kind == "scared":                        # on the character's right temple (image left)
        x, y, r = W * 0.085, H * 0.36, w * 0.42
        d.polygon([(x, y - r * 2.1), (x - r * 0.92, y - r * 0.25), (x + r * 0.92, y - r * 0.25)], fill=SWEAT)
        d.ellipse([x - r, y - r, x + r, y + r], fill=SWEAT, outline=INK, width=int(r * 0.16))
        d.line([(x, y - r * 2.1), (x - r * 0.92, y - r * 0.3)], fill=INK, width=int(r * 0.16))
        d.line([(x, y - r * 2.1), (x + r * 0.92, y - r * 0.3)], fill=INK, width=int(r * 0.16))
        d.ellipse([x - r * 0.45, y - r * 0.5, x - r * 0.1, y - r * 0.05], fill=WHITE)
    if kind == "sad":                           # a tear under the character's left eye (image right)
        x, y, r = W * 0.70 + w * 0.62, cy + h * 0.62, w * 0.2
        d.polygon([(x, y - r * 2.0), (x - r * 0.9, y - r * 0.2), (x + r * 0.9, y - r * 0.2)], fill=TEAR)
        d.ellipse([x - r, y - r, x + r, y + r], fill=TEAR)
    return Image.alpha_composite(ov, im)        # under the ink


def draw_eyes(kind, W=512, H=256, variant="m"):
    im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = 54 * SS, 70 * SS
    for side, cx in (("R", W * SS * 0.30), ("L", W * SS * 0.70)):
        cy = H * SS * 0.60
        _eye(d, cx, cy, w, h, kind)
        if variant == "f":
            _lashes(d, cx, cy, w, h, kind, side)
        _brow(d, cx, H * SS * 0.18 + (12 * SS if kind == "angry" else 0), w * (1.05 if variant == "m" else 0.9), kind, side, variant)
    im = _extras(im, kind, W * SS, H * SS, w, h)
    return im.resize((W * OUT_SCALE, H * OUT_SCALE), Image.LANCZOS)


def draw_mouth(kind, W=256, H=128):
    im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = W * SS / 2, H * SS / 2
    t = 12 * SS
    if kind == "closed":
        d.arc([cx - 70 * SS, cy - 60 * SS, cx + 70 * SS, cy + 30 * SS], 20, 160, fill=INK, width=t)
    elif kind == "open_small":
        d.chord([cx - 50 * SS, cy - 22 * SS, cx + 50 * SS, cy + 34 * SS], 0, 180, fill=MOUTH_IN, outline=INK, width=t // 2)
        d.line([cx - 50 * SS, cy + 6 * SS, cx + 50 * SS, cy + 6 * SS], fill=INK, width=t // 2)
    elif kind == "open_wide":
        d.chord([cx - 78 * SS, cy - 46 * SS, cx + 78 * SS, cy + 56 * SS], 0, 180, fill=MOUTH_IN, outline=INK, width=t // 2)
        d.line([cx - 78 * SS, cy + 5 * SS, cx + 78 * SS, cy + 5 * SS], fill=INK, width=t // 2)
        d.rectangle([cx - 60 * SS, cy + 5 * SS, cx + 60 * SS, cy + 18 * SS], fill=WHITE)
        d.ellipse([cx - 34 * SS, cy + 26 * SS, cx + 34 * SS, cy + 52 * SS], fill=TONGUE)
    elif kind == "o_shape":
        d.ellipse([cx - 30 * SS, cy - 40 * SS, cx + 30 * SS, cy + 40 * SS], fill=MOUTH_IN, outline=INK, width=t // 2)
    elif kind == "frown":                     # corners down
        d.arc([cx - 64 * SS, cy - 4 * SS, cx + 64 * SS, cy + 84 * SS], 200, 340, fill=INK, width=t)
    elif kind == "gasp":                      # shocked: tall dropped-jaw oval
        d.ellipse([cx - 38 * SS, cy - 46 * SS, cx + 38 * SS, cy + 54 * SS], fill=MOUTH_IN, outline=INK, width=t // 2)
        d.ellipse([cx - 22 * SS, cy + 22 * SS, cx + 22 * SS, cy + 46 * SS], fill=TONGUE)
    elif kind == "fear":                      # scared: clenched teeth grimace, corners pulled down
        x0, x1, y0, y1 = cx - 70 * SS, cx + 70 * SS, cy - 20 * SS, cy + 26 * SS
        d.rounded_rectangle([x0, y0, x1, y1], radius=14 * SS, fill=WHITE, outline=INK, width=t // 2)
        d.line([x0, (y0 + y1) / 2, x1, (y0 + y1) / 2], fill=INK, width=t // 3)
        for k in range(1, 5):
            x = x0 + (x1 - x0) * k / 5
            d.line([x, y0, x, y1], fill=INK, width=t // 4)
        d.line([x0 + 2 * SS, y1 - 6 * SS, x0 - 14 * SS, y1 + 16 * SS], fill=INK, width=t // 2)
        d.line([x1 - 2 * SS, y1 - 6 * SS, x1 + 14 * SS, y1 + 16 * SS], fill=INK, width=t // 2)
    elif kind == "flat":
        d.line([cx - 52 * SS, cy + 10 * SS, cx + 52 * SS, cy + 10 * SS], fill=INK, width=t)
    return im.resize((W * OUT_SCALE, H * OUT_SCALE), Image.LANCZOS)


def atlas(cells, cols, rows):
    cw, ch = cells[0].size
    out = Image.new("RGBA", (cw * cols, ch * rows), (0, 0, 0, 0))
    for i, c in enumerate(cells):
        out.paste(c, ((i % cols) * cw, (i // cols) * ch))
    return out


def main(out_dir: Path = OUT):
    out_dir.mkdir(parents=True, exist_ok=True)
    atlas([draw_eyes(k) for k in EXPRESSIONS], 3, 3).save(out_dir / "face_atlas.png")
    atlas([draw_eyes(k, variant="f") for k in EXPRESSIONS], 3, 3).save(out_dir / "face_atlas_f.png")
    atlas([draw_mouth(k) for k in MOUTHS], 3, 3).save(out_dir / "mouth_atlas.png")
    meta = {
        "face_atlas": "face_atlas.png", "face_atlas_f": "face_atlas_f.png", "face_grid": [3, 3],
        "expressions": {k: i for i, k in enumerate(EXPRESSIONS)},
        "mouth_atlas": "mouth_atlas.png", "mouth_grid": [3, 3],
        "mouths": {k: i for i, k in enumerate(MOUTHS)},
        "expression_mouth": EXPRESSION_MOUTH,
    }
    (out_dir / "faces.json").write_text(json.dumps(meta, indent=2))
    print(f"wrote {out_dir}/face_atlas.png, mouth_atlas.png, faces.json")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
