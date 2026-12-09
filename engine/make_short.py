"""One command from premise to out.mp4, stage by stage, with key-beat options to pick from.

    python -m engine.make_short episodes/<slug> --stages plan,qa,variants,render,audio,compose --variants 3
    python -m engine.make_short episodes/<slug> --stages render,compose --pick twist=2      # after looking
    python -m engine.make_short "In this town, secrets turn into mice" --stages all          # new episode

Stages: script, voice, plan, qa, variants, render, audio, compose (all = every stage in that order).
  variants  renders 3 stills per option for each key beat (hook, twist, reveal) and a labelled contact sheet
            (episodes/<slug>/variants/<beat>.jpg); choose with --pick beat=i, or re-roll with --seed
  render    the full episode in Blender (background-safe; logs to render.log)
QA runs after plan (camera / continuity / captions) and again after render (frames); errors stop the run.
"""
from __future__ import annotations

import argparse
import json
import math
import textwrap
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from engine.config import ROOT, find_blender

STAGES = ["script", "voice", "plan", "qa", "variants", "render", "audio", "compose"]


def blender(args, log=None):
    b = str(find_blender().path)
    cmd = [b, "-b", "--factory-startup", "-P", str(ROOT / "engine" / "render_episode.py"), "--"] + args
    with open(log, "w") if log else subprocess.DEVNULL as fh:
        r = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=ROOT)
    if r.returncode:
        raise RuntimeError(f"Blender failed ({r.returncode}); see {log}")


def sheet(rows, out: Path, title: str):
    """rows: [(label, [png paths])] -> one labelled JPEG contact sheet."""
    from PIL import Image, ImageDraw, ImageFont
    tw, th = 300, 533
    font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "LuckiestGuy-Regular.ttf"), 26)
    ncol = max(len(r[1]) for r in rows)
    W, H = 20 + ncol * (tw + 10), 70 + len(rows) * (th + 60)
    im = Image.new("RGB", (W, H), (18, 18, 22))
    d = ImageDraw.Draw(im)
    d.text((20, 20), title, fill=(255, 230, 40), font=font)
    for r, (label, pngs) in enumerate(rows):
        y = 70 + r * (th + 60)
        d.text((20, y), label, fill=(255, 255, 255), font=font)
        for c, p in enumerate(pngs):
            if Path(p).exists():
                im.paste(Image.open(p).convert("RGB").resize((tw, th)), (20 + c * (tw + 10), y + 40))
    im.save(out, quality=88)


def _compass(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if math.hypot(dx, dy) < 0.3:
        return "in place"
    ang = (math.degrees(math.atan2(dx, dy)) + 360) % 360          # 0 = +y (north, into the store)
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((ang + 22.5) // 45) % 8]


def shot_labels(ep: Path, plan: dict) -> list[dict]:
    """One label per shot for the QA sheet: #, time, location [INTERIOR/EXTERIOR], the spoken words, hero /
    cast / creature verbs with anchors and directions, key props, camera."""
    from engine import acting as A
    from engine import creature_verbs as CV
    from engine.director import perf_from_json
    tim = json.loads((ep / "timings.json").read_text())
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    roles = {c["id"]: c["role"] for c in plan["characters"]}
    vbs = plan.get("visual_beats", [])
    out = []
    for i, sh in enumerate(plan["shots"]):
        t0, t1 = sh["t0"], sh["t1"]
        tm = (t0 + t1) / 2
        words = " ".join(w["text"] for w in tim["words"] if t0 <= w["start"] < t1)
        vb = next((b for b in vbs if b["t0"] - 0.2 <= tm <= b["t1"] + 0.3), None)
        if vb is None and vbs:
            vb = min(vbs, key=lambda b: min(abs(b["t0"] - tm), abs(b["t1"] - tm)))
        st = (vb or {}).get("setting_type", plan.get("setting_type", "exterior_street"))
        loc = (vb or {}).get("location_id") or plan.get("location_id") or plan["set"]
        moves = []
        for cid, p in perfs.items():
            if roles[cid] == "extra":
                continue
            a, b = A.root_at(p, t0), A.root_at(p, t1)
            acts = sorted({x.verb for x in p.actions if t0 - 0.3 <= x.start < t1})
            moves.append(f"{cid}: {', '.join(acts) or 'hold'} ({_compass(a, b)})")
        hero = next(c for c, r in roles.items() if r == "narrator")
        lines = [f"#{i + 1:02d}  {t0:5.2f}-{t1:5.2f}s  {loc} [{'INTERIOR' if st == 'interior' else 'EXTERIOR'}]",
                 f"\u201c{words[:90]}\u201d" if words else "(pause)"]
        if vb:
            lines.append(f"HERO {vb['hero']} @ {vb['hero_anchor']}")
            if vb.get("creature"):
                cp = (plan.get("centerpieces") or [{}])[0]
                mode = "on screen" if cp and tm >= cp.get("visible_from", 0) else "hidden"
                q = CV.pose(cp, tm) if cp else None
                lines.append(f"CREATURE {vb['creature']} @ {vb.get('creature_anchor')}"
                             + (f" (lean {q['pitch']:.0f}\u00b0)" if q and q["pitch"] > 1 else "") + f", {mode}")
            if vb.get("props"):
                lines.append("PROPS " + ", ".join(vb["props"][:3]))
        lines.append("MOVE " + "; ".join(moves))
        if any(e["t"] <= tm for e in plan.get("light_events", [])):
            lines.append("LIGHTS OUT (only freezers + lantern)")
        lines.append(f"CAM {sh['framing']} / {sh.get('style', 'static')}" + (f" [{sh['vs_camera']}]"
                                                                             if sh.get("vs_camera") else ""))
        out.append({"t": round(tm, 3), "lines": lines})
    return out


def labelled_sheets(ep: Path, frames: Path, labels: list[dict], title: str, per_sheet=12) -> list[Path]:
    """sheet_01.jpg, sheet_02.jpg, ...: 4 columns of 9:16 stills, each with its label block underneath."""
    from PIL import Image, ImageDraw, ImageFont
    fps = json.loads((ep / "plan.json").read_text())["fps"]
    tw, th, lh = 330, 587, 190
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 14)
        bold = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 15)
    except OSError:
        font = bold = ImageFont.load_default()
    head = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "LuckiestGuy-Regular.ttf"), 30)
    outs = []
    for k in range(0, len(labels), per_sheet):
        page = labels[k:k + per_sheet]
        cols = 4
        rows = (len(page) + cols - 1) // cols
        W, H = 20 + cols * (tw + 14), 70 + rows * (th + lh + 16)
        im = Image.new("RGB", (W, H), (16, 16, 20))
        d = ImageDraw.Draw(im)
        d.text((20, 18), f"{title}  ({k // per_sheet + 1}/{(len(labels) + per_sheet - 1) // per_sheet})",
                fill=(255, 230, 40), font=head)
        for j, lb in enumerate(page):
            x, y = 20 + (j % cols) * (tw + 14), 70 + (j // cols) * (th + lh + 16)
            f = frames / f"f_{int(round(lb['t'] * fps)):05d}.png"
            if f.exists():
                im.paste(Image.open(f).convert("RGB").resize((tw, th)), (x, y))
            else:
                d.rectangle((x, y, x + tw, y + th), outline=(120, 40, 40))
            yy = y + th + 6
            for n, line in enumerate(lb["lines"]):
                for part in textwrap.wrap(line, 46)[:3 if n == 1 else 2]:
                    d.text((x, yy), part, fill=(255, 220, 80) if n == 0 else (235, 235, 235) if n == 1
                           else (170, 210, 255), font=bold if n == 0 else font)
                    yy += 17
        out = ep / f"sheet_{k // per_sheet + 1:02d}.jpg"
        im.save(out, quality=88)
        outs.append(out)
    return outs


def preview(ep: Path, t0: float, t1: float, res=960, samples=8) -> dict:
    """A short audio-mixed clip of [t0, t1): renders those frames, mixes the whole track, composes the slice."""
    from engine import audio_mix, composer
    plan = json.loads((ep / "plan.json").read_text())
    fdir = ep / "preview_frames"
    if fdir.exists():
        shutil.rmtree(fdir)
    blender([str(ep), "--out", str(fdir), "--from", f"{t0:.3f}", "--to", f"{t1:.3f}", "--res", str(res),
             "--samples", str(samples)], log=ep / "preview_render.log")
    mixrep = audio_mix.mix(ep)
    rep = composer.compose(ep, fdir, ep / "preview.mp4", span=(t0, t1))
    rep["mix"] = mixrep
    return rep


def run(ep: Path, stages, n_variants=3, picks=None, seed=0, set_id=None, res=1080, samples=16, premise=None,
        fmt="punchline", sheet_only=False):
    picks = picks or {}
    log = []
    if "script" in stages:
        from engine import script_gen
        script = script_gen.generate(premise, fmt, seed=seed)
        ep = ROOT / "episodes" / script_gen.slugify(script["rule"])
        script_gen.write_episode(script, ep)
        log.append(f"script -> {ep}")
    if "voice" in stages:
        subprocess.run([sys.executable, "-m", "engine.voice_align", str(ep)], check=True, cwd=ROOT)
        log.append("voice ok")
    if "plan" in stages:
        from engine import director
        plan, rep = director.build(ep, set_id, seed, picks, n_variants=n_variants)
        (ep / "plan.json").write_text(json.dumps(plan, indent=1))
        log.append(f"plan: {len(plan['shots'])} shots, unresolved cameras {sum(not r['ok'] for r in rep)}")
    if "qa" in stages:
        from engine import qa_validator
        r = qa_validator.validate(ep, None, picks)
        log.append(f"qa: {r['errors']} errors, {r['warnings']} warnings")
        if r["errors"]:
            raise SystemExit(f"QA failed: see {ep / 'qa_report.json'}")
    if sheet_only:                              # one still per shot (its middle), labelled: check before rendering
        plan = json.loads((ep / "plan.json").read_text())
        plan["shots"] = __import__("engine.director", fromlist=["x"]).apply_picks(plan["shots"], plan["variants"],
                                                                                  picks)
        labels = shot_labels(ep, plan)
        sdir = ep / "sheet_frames"
        if sdir.exists():
            shutil.rmtree(sdir)
        args = [str(ep), "--out", str(sdir), "--times", ",".join(f"{lb['t']:.3f}" for lb in labels),
                "--res", str(min(res, 960)), "--samples", str(min(samples, 8))]
        for k, v in picks.items():
            args += ["--pick", f"{k}={v}"]
        t = time.time()
        blender(args, log=ep / "sheet_render.log")
        outs = labelled_sheets(ep, sdir, labels, plan["episode"])
        log.append(f"sheet-only: {len(labels)} shots in {time.time() - t:.0f}s -> " + ", ".join(map(str, outs)))
        return ep, log
    if "variants" in stages:
        plan = json.loads((ep / "plan.json").read_text())
        vdir = ep / "variants"
        vdir.mkdir(exist_ok=True)
        for beat, alts in plan["variants"].items():
            orig = [s for s in plan["shots"] if s.get("beat") == beat]
            if not orig:
                continue
            t0, t1 = orig[0]["t0"], orig[-1]["t1"]
            times = [t0 + 0.25, (t0 + t1) / 2, t1 - 0.2]
            rows = []
            for i, alt in enumerate(alts[:n_variants]):
                out = vdir / f"{beat}_{i}"
                if out.exists():                       # stale stills from an earlier plan would mix in
                    shutil.rmtree(out)
                blender([str(ep), "--out", str(out), "--pick", f"{beat}={i}", "--times",
                         ",".join(f"{t:.3f}" for t in times), "--res", "960", "--samples", "8"],
                        log=out.with_suffix(".log"))
                pngs = sorted(out.glob("f_*.png"))
                label = f"{beat} #{i}: " + " / ".join(f"{s['framing']} {s.get('style', '')}" for s in alt)
                rows.append((label, pngs))
            sheet(rows, vdir / f"{beat}.jpg", f"{plan['episode']} - {beat} options (--pick {beat}=N)")
            log.append(f"variants: {vdir / (beat + '.jpg')}")
    if "render" in stages:
        args = [str(ep), "--res", str(res), "--samples", str(samples)]
        for k, v in picks.items():
            args += ["--pick", f"{k}={v}"]
        t = time.time()
        blender(args, log=ep / "render.log")
        log.append(f"render: {time.time() - t:.0f}s")
        from engine import qa_validator
        r = qa_validator.validate(ep, ep / "frames", picks)
        log.append(f"qa (frames): {r['errors']} errors, {r['warnings']} warnings")
    if "audio" in stages:
        from engine import audio_mix
        log.append(f"audio: {audio_mix.mix(ep)}")
    if "compose" in stages:
        from engine import composer
        if picks:                                   # the final cut uses the picked options
            from engine import director
            plan = json.loads((ep / "plan.json").read_text())
            plan["shots"] = director.apply_picks(plan["shots"], plan["variants"], picks)
            plan["picks"] = picks
            (ep / "plan.json").write_text(json.dumps(plan, indent=1))
        rep = composer.compose(ep)
        log.append(f"compose: {rep}")
    return ep, log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="episode folder, or a premise when --stages includes script")
    ap.add_argument("--stages", default="plan,qa,variants,render,audio,compose")
    ap.add_argument("--variants", type=int, default=3)
    ap.add_argument("--pick", action="append", default=[], help="beat=index, e.g. twist=2")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--set", default=None)
    ap.add_argument("--format", default="punchline")
    ap.add_argument("--res", type=int, default=1440, help="render height (upscaled to 1920 by the composer)")
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--sheet-only", action="store_true", help="plan + QA + one labelled still per shot "
                    "(sheet_01.jpg ...), no full render")
    ap.add_argument("--preview", nargs=2, type=float, metavar=("FROM", "TO"),
                    help="after the stages: an audio-mixed clip of FROM..TO seconds (preview.mp4)")
    a = ap.parse_args(argv)
    stages = STAGES if a.stages == "all" else [s.strip() for s in a.stages.split(",")]
    bad = [s for s in stages if s not in STAGES]
    if bad:
        ap.error(f"unknown stages {bad}")
    picks = {k: int(v) for k, v in (p.split("=") for p in a.pick)}
    premise = a.target if "script" in stages else None
    ep = Path(a.target) if not premise else None
    if ep is not None and not re.match(r".*episodes", str(ep.resolve())):
        ep = ROOT / "episodes" / a.target
    if a.sheet_only and a.stages == "plan,qa,variants,render,audio,compose":
        stages = ["plan", "qa"]
    ep, log = run(ep, stages, a.variants, picks, a.seed, a.set, a.res, a.samples, premise, a.format,
                  sheet_only=a.sheet_only)
    if a.preview:
        log.append(f"preview: {preview(ep, a.preview[0], a.preview[1], min(a.res, 1080), a.samples)}")
    for line in log:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
