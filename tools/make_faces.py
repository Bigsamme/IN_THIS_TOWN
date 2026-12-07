#!/usr/bin/env python3
"""Draw the 2D face atlases (transparent PNG) used by the swappable face planes.

assets/faces/face_atlas.png   3x3 grid (face_atlas_f.png: lashes + finer brows), eyes+brows: neutral happy angry / shocked smug scared / bored sad
assets/faces/mouth_atlas.png  2x2 grid:            closed open_small / open_wide o_shape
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

EXPRESSIONS = ["neutral", "happy", "angry", "shocked", "smug", "scared", "bored", "sad"]
MOUTHS = ["closed", "open_small", "open_wide", "o_shape"]
INK = (18, 18, 22, 255)
WHITE = (255, 255, 255, 255)
MOUTH_IN = (90, 20, 30, 255)
TONGUE = (220, 90, 100, 255)
SS = 8  # supersample (drawn at 8x, saved at 2x the nominal cell size)
OUT_SCALE = 2


def _eye(d: ImageDraw.ImageDraw, cx, cy, w, h, kind):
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
        pr = w * (0.32 if kind == "shocked" else 0.26)
        oy = h * (0.0 if kind == "shocked" else 0.25)
        d.ellipse([cx - pr, cy - pr + oy, cx + pr, cy + pr + oy], fill=INK)
        return
    # neutral / angry: solid ovals with a highlight
    d.ellipse([cx - w * 0.75, cy - h, cx + w * 0.75, cy + h], fill=INK)
    hr = w * 0.22
    d.ellipse([cx - w * 0.3 - hr, cy - h * 0.5 - hr, cx - w * 0.3 + hr, cy - h * 0.5 + hr], fill=WHITE)


def _lashes(d, cx, cy, w, h, kind, side):
    """Female variant: three short lashes spaced along the upper-outer rim of each eye."""
    if kind in {"happy", "smug", "bored"}:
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
    atlas([draw_mouth(k) for k in MOUTHS], 2, 2).save(out_dir / "mouth_atlas.png")
    meta = {
        "face_atlas": "face_atlas.png", "face_atlas_f": "face_atlas_f.png", "face_grid": [3, 3],
        "expressions": {k: i for i, k in enumerate(EXPRESSIONS)},
        "mouth_atlas": "mouth_atlas.png", "mouth_grid": [2, 2],
        "mouths": {k: i for i, k in enumerate(MOUTHS)},
    }
    (out_dir / "faces.json").write_text(json.dumps(meta, indent=2))
    print(f"wrote {out_dir}/face_atlas.png, mouth_atlas.png, faces.json")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
