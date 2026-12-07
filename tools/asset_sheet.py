#!/usr/bin/env python3
"""Stitch every asset thumbnail into one labeled contact sheet.

    python tools/asset_sheet.py                 # -> assets/contact_sheet.jpg
    python tools/asset_sheet.py --out x.jpg --cols 8
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "assets"
SECTIONS = [("SETS", "sets"), ("CHARACTERS", "characters"), ("PROPS", "props")]
BG = (24, 26, 32)
FG = (240, 240, 240)
SUB = (150, 156, 170)


def font(size):
    for f in (A / "fonts" / "LuckiestGuy-Regular.ttf", A / "fonts" / "Anton-Regular.ttf"):
        if f.exists():
            return ImageFont.truetype(str(f), size)
    return ImageFont.load_default()


def label_for(m: dict, kind: str) -> str:
    if kind == "sets":
        mk = m.get("markers", {})
        return (f"{m['dimensions'][0]:.0f}x{m['dimensions'][1]:.0f}m  LOC {len(mk.get('LOC', []))}  CAM {len(mk.get('CAM', []))}"
                f"  SEAT {len(mk.get('SEAT', []))}  LANE {len(mk.get('LANE', []))}")
    if kind == "characters":
        return f"{m.get('height', 0):.2f}m  {len(m.get('bone_map', {}))} bones  {len(m.get('actions', []))} clips"
    d = m.get("dimensions", [0, 0, 0])
    return f"{max(d):.2f}m  {m.get('meta', {}).get('source', '')[:28]}"


def build(out: Path, cols: int = 6, tile: int = 300):
    title_f, head_f, name_f, small_f = font(64), font(40), font(26), ImageFont.load_default(14)
    blocks = []
    for title, sub in SECTIONS:
        items = []
        for j in sorted((A / sub).glob("*.json")):
            m = json.loads(j.read_text())
            if "name" not in m or "kind" not in m:
                continue
            png = A / sub / (m.get("thumbnail") or "")
            if not png.exists():
                continue
            items.append((m, png))
        if items:
            blocks.append((title, sub, items))
    W = cols * tile + (cols + 1) * 12
    H = 120
    for title, sub, items in blocks:
        t = tile * (2 if sub == "sets" else 1)
        per_row = cols // (2 if sub == "sets" else 1)
        rows = (len(items) + per_row - 1) // per_row
        H += 70 + rows * (t + 58 + 12)
    sheet = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(sheet)
    d.text((24, 24), "IN THIS TOWN STUDIO  ·  STARTER ASSET LIBRARY", font=title_f, fill=(255, 225, 77))
    y = 120
    for title, sub, items in blocks:
        big = sub == "sets"
        t = tile * 2 + (12 if big else 0) if big else tile
        per_row = cols // 2 if big else cols
        d.text((24, y + 10), f"{title}  ({len(items)})", font=head_f, fill=FG)
        y += 70
        for i, (m, png) in enumerate(items):
            r, c = divmod(i, per_row)
            x0 = 12 + c * (t + 12)
            y0 = y + r * (t + 58 + 12)
            cam = A / sub / (m.get("preview") or "")
            if big and m.get("preview") and cam.exists():
                cw = int(t * 9 / 16)
                im = Image.open(png).convert("RGB")
                side = t - cw - 6
                im = im.resize((side, side), Image.LANCZOS)
                sheet.paste(im, (x0, y0 + (t - side) // 2))
                sheet.paste(Image.open(cam).convert("RGB").resize((cw, t), Image.LANCZOS), (x0 + side + 6, y0))
            else:
                im = Image.open(png).convert("RGB").resize((t, t), Image.LANCZOS)
                sheet.paste(im, (x0, y0))
            d.text((x0 + 4, y0 + t + 4), m["name"], font=name_f, fill=FG)
            d.text((x0 + 4, y0 + t + 36), label_for(m, sub)[:60], font=small_f, fill=SUB)
        rows = (len(items) + per_row - 1) // per_row
        y += rows * (t + 58 + 12)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(A / "contact_sheet.jpg"))
    ap.add_argument("--cols", type=int, default=6)
    a = ap.parse_args()
    print(build(Path(a.out), a.cols))
