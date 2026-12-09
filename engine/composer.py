"""Frames + mix.wav + plan captions -> out.mp4 (1080x1920, 30 fps, H.264 + AAC, -14 LUFS). Pure Python + ffmpeg.

  * grade      gentle contrast/saturation lift and a touch of warmth in the shadows (the renders are graded
               in-engine; this only finishes them)
  * captions   ASS karaoke: 3-5 word chunks in LuckiestGuy, the spoken word turns yellow and pops; each chunk
               sits where qa_validator's caption layout put it (below faces, outside the bottom 20% / right 15%)
  * audio      loudness-normalised to -14 LUFS integrated, -1 dBTP
  * check      ffprobe: size, fps, duration within a frame of the voice track, audio present

    python -m engine.composer episodes/<slug> [--frames DIR] [--out out.mp4]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from engine.director import ROOT, world_from_plan
from engine import camera_rig as C

W, H = 1080, 1920
FONT_DIR = ROOT / "assets" / "fonts"
FONT = "Luckiest Guy"
SIZE = 78
YELLOW = "&H0028E6FF&"     # ASS is BGR
WHITE = "&H00FFFFFF&"
MARGIN_L = int(C.CAPTION_X0 * W)
MARGIN_R = int(W - (C.CAPTION_X0 + C.CAPTION_W) * W)


def _ts(t):
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def _clean(w):
    return w.replace("{", "(").replace("}", ")").replace("\\", "").upper()


def ass(plan, caption_y, offset: float = 0.0) -> str:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},{SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,7,3,8,{MARGIN_L},{MARGIN_R},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    cx = (MARGIN_L + W - MARGIN_R) // 2
    lines = []
    for ch, y in zip(plan["captions"], caption_y):
        words = ch["words"]
        py = int(y * H)
        for i, w in enumerate(words):
            t0 = (w["t0"] if i else ch["t0"]) - offset
            t1 = (words[i + 1]["t0"] if i + 1 < len(words) else ch["t1"]) - offset
            if t1 <= max(t0, 0.0):
                continue
            t0 = max(0.0, t0)
            if t1 <= t0:
                continue
            parts = []
            for j, x in enumerate(words):
                txt = _clean(x["text"])
                if j == i:
                    parts.append(r"{\c" + YELLOW + r"\fscx112\fscy112}" + txt + r"{\c" + WHITE + r"\fscx100\fscy100}")
                else:
                    parts.append(txt)
            pop = r"\fscx70\fscy70\t(0,90,\fscx100\fscy100)" if i == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(t0)},{_ts(t1)},Cap,,0,0,0,,{{\\an8\\pos({cx},{py}){pop}}}" + " ".join(parts))
    return head + "\n".join(lines) + "\n"


def probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def compose(ep: Path, frames: Path | None = None, out: Path | None = None, span=None) -> dict:
    plan = json.loads((ep / "plan.json").read_text())
    frames = frames or ep / "frames"
    out = out or ep / "out.mp4"
    qa = ep / "qa_report.json"
    if qa.exists() and len(json.loads(qa.read_text()).get("caption_y", [])) == len(plan["captions"]):
        cy = json.loads(qa.read_text())["caption_y"]
    else:
        from engine.config import load_config
        cy = C.caption_layout(plan, world_from_plan(plan), load_config())
    sub = ep / "captions.ass"
    fps = plan["fps"]
    first = min(int(p.stem.split("_")[1]) for p in frames.glob("f_*.png"))
    off = first / fps if span else 0.0                    # a preview slice: captions and audio start at its time
    sub.write_text(ass(plan, cy, off), encoding="utf-8")
    grade = ("eq=contrast=1.06:saturation=1.10:gamma=0.98,"
             "colorbalance=rs=0.02:bs=-0.01:rm=0.01,"
             f"subtitles=filename='{sub}':fontsdir='{FONT_DIR}'")
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-start_number", str(first),
           "-i", str(frames / "f_%05d.png")] + (["-ss", f"{off:.3f}"] if off else []) + ["-i", str(ep / "mix.wav"),
           "-vf", f"scale={W}:{H}:flags=lanczos,{grade}",
           "-af", "loudnorm=I=-14:TP=-1:LRA=11",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    info = probe(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    dur = float(info["format"]["duration"])
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    problems = []
    if (int(v["width"]), int(v["height"])) != (W, H):
        problems.append(f"size {v['width']}x{v['height']}")
    if abs(num / den - fps) > 0.01:
        problems.append(f"fps {num / den}")
    if not a:
        problems.append("no audio")
    want = (span[1] - span[0]) if span else plan["duration"]
    if abs(dur - want) > 2.0 / fps + 0.08:
        problems.append(f"duration {dur:.2f}s vs voice {plan['duration']:.2f}s")
    rep = {"out": str(out), "duration": round(dur, 3), "size": [int(v["width"]), int(v["height"])],
           "fps": round(num / den, 3), "audio": bool(a), "captions": len(plan["captions"]), "problems": problems}
    (ep / "compose_report.json").write_text(json.dumps(rep, indent=1))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    ap.add_argument("--frames", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    rep = compose(Path(a.episode), Path(a.frames) if a.frames else None, Path(a.out) if a.out else None)
    print(json.dumps(rep))
    return 1 if rep["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
