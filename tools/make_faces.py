#!/usr/bin/env python3
"""Draw the 2D face atlases (transparent PNG) used by the swappable face planes.

assets/faces/face_atlas.png   3x2 grid, eyes+brows: neutral happy angry / shocked smug scared
assets/faces/mouth_atlas.png  2x2 grid:            closed open_small / open_wide o_shape
assets/faces/faces.json       index lookup for animator.py

Cells are 512x256 (eyes) and 256x128 (mouth). Drawn at 4x and downsampled for clean edges.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "faces"

EXPRESSIONS = ["neutral", "happy", "angry", "shocked", "smug", "scared"]
MOUTHS = ["closed", "open_small", "open_wide", "o_shape"]
INK = (18, 18, 22, 255)
WHITE = (255, 255, 255, 255)
MOUTH_IN = (90, 20, 30, 255)
TONGUE = (220, 90, 100, 255)
SS = 4  # supersample


def _eye(d: ImageDraw.ImageDraw, cx, cy, w, h, kind):
    if kind == "happy":  # upside-down U arcs
        d.arc([cx - w, cy - h * 0.6, cx + w, cy + h * 1.1], 200, 340, fill=INK, width=int(h * 0.38))
        return
    if kind == "smug":   # half-lidded
        d.ellipse([cx - w * 0.8, cy - h * 0.55, cx + w * 0.8, cy + h * 0.85], fill=INK)
        d.rectangle([cx - w, cy - h * 1.2, cx + w, cy + h * 0.05], fill=(0, 0, 0, 0))
        d.line([cx - w * 0.95, cy + h * 0.05, cx + w * 0.95, cy + h * 0.05], fill=INK, width=int(h * 0.22))
        return
    if kind in {"shocked", "scared"}:  # big whites with small pupils
        d.ellipse([cx - w * 1.0, cy - h * 0.95, cx + w * 1.0, cy + h * 0.95], fill=WHITE, outline=INK, width=int(h * 0.16))
        pr = w * (0.32 if kind == "shocked" else 0.26)
        oy = h * (0.0 if kind == "shocked" else 0.25)
        d.ellipse([cx - pr, cy - pr + oy, cx + pr, cy + pr + oy], fill=INK)
        return
    # neutral / angry: solid ovals with a highlight
    d.ellipse([cx - w * 0.75, cy - h, cx + w * 0.75, cy + h], fill=INK)
    hr = w * 0.22
    d.ellipse([cx - w * 0.3 - hr, cy - h * 0.5 - hr, cx - w * 0.3 + hr, cy - h * 0.5 + hr], fill=WHITE)


def _brow(d, cx, cy, w, kind, side):
    t = int(w * 0.28)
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
    elif kind == "happy":
        d.arc([cx - w, cy - w * 0.55, cx + w, cy + w * 0.5], 210, 330, fill=INK, width=t)
    # neutral: no brows (classic toy look)


def draw_eyes(kind, W=512, H=256):
    im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = 54 * SS, 70 * SS
    for side, cx in (("R", W * SS * 0.30), ("L", W * SS * 0.70)):
        cy = H * SS * 0.60
        _eye(d, cx, cy, w, h, kind)
        _brow(d, cx, H * SS * 0.18 + (12 * SS if kind == "angry" else 0), w * 1.05, kind, side)
    return im.resize((W, H), Image.LANCZOS)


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
    return im.resize((W, H), Image.LANCZOS)


def atlas(cells, cols, rows):
    cw, ch = cells[0].size
    out = Image.new("RGBA", (cw * cols, ch * rows), (0, 0, 0, 0))
    for i, c in enumerate(cells):
        out.paste(c, ((i % cols) * cw, (i // cols) * ch))
    return out


def main(out_dir: Path = OUT):
    out_dir.mkdir(parents=True, exist_ok=True)
    atlas([draw_eyes(k) for k in EXPRESSIONS], 3, 2).save(out_dir / "face_atlas.png")
    atlas([draw_mouth(k) for k in MOUTHS], 2, 2).save(out_dir / "mouth_atlas.png")
    meta = {
        "face_atlas": "face_atlas.png", "face_grid": [3, 2],
        "expressions": {k: i for i, k in enumerate(EXPRESSIONS)},
        "mouth_atlas": "mouth_atlas.png", "mouth_grid": [2, 2],
        "mouths": {k: i for i, k in enumerate(MOUTHS)},
    }
    (out_dir / "faces.json").write_text(json.dumps(meta, indent=2))
    print(f"wrote {out_dir}/face_atlas.png, mouth_atlas.png, faces.json")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
