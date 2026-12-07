#!/usr/bin/env python3
"""Verify the local toolchain for In This Town Studio.

Checks: OS/hardware, Python + packages, Blender (version, headless EEVEE render,
GPU backend), FFmpeg/ffprobe (encoders + filters), espeak-ng, API keys, asset
source reachability, disk space and caption font.

    python tools/setup_check.py            # fast checks
    python tools/setup_check.py --deep     # + Kokoro TTS and faster-whisper smoke test
    python tools/setup_check.py --json     # machine-readable output

Exit code 0 when every REQUIRED check passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


@dataclass
class Check:
    name: str
    status: str  # PASS | WARN | FAIL
    detail: str = ""
    required: bool = True
    fix: str = ""


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)

    def add(self, name, ok, detail="", required=True, fix="", warn=False):
        status = "PASS" if ok else ("WARN" if (warn or not required) else "FAIL")
        self.checks.append(Check(name, status, detail, required, fix if not ok else ""))
        return ok

    @property
    def failed(self):
        return [c for c in self.checks if c.status == "FAIL"]


def _run(cmd, timeout=60, **kw):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", "not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


# --------------------------------------------------------------------------- system
def check_system(r: Report):
    mac = platform.mac_ver()[0]
    r.add("OS", True, f"{platform.system()} {mac or platform.release()} ({platform.machine()})")
    chip = ""
    if sys.platform == "darwin":
        _, chip, _ = _run(["sysctl", "-n", "machdep.cpu.brand_string"])
        _, mem, _ = _run(["sysctl", "-n", "hw.memsize"])
        _, gpu, _ = _run(["system_profiler", "SPDisplaysDataType"], timeout=30)
        cores = next((l.split(":")[1].strip() for l in gpu.splitlines() if "Total Number of Cores" in l), "?")
        metal = next((l.split(":")[1].strip() for l in gpu.splitlines() if "Metal" in l), "?")
        gb = int(mem.strip() or 0) / 2**30
        r.add("Hardware", True, f"{chip.strip()}, {gb:.0f} GB RAM, {cores} GPU cores, {metal}")
        r.add("RAM >= 16 GB", gb >= 16, f"{gb:.0f} GB", required=False)
    du = shutil.disk_usage(ROOT)
    free_gb = du.free / 2**30
    r.add(
        "Free disk >= 40 GB",
        free_gb >= 40,
        f"{free_gb:.0f} GB free",
        required=free_gb >= 15,
        fix="Free space: starter assets ~3-6 GB, each episode render ~2-5 GB of frames.",
        warn=free_gb >= 15,
    )


# --------------------------------------------------------------------------- python
REQUIRED_PKGS = {
    "yaml": "pyyaml", "requests": "requests", "numpy": "numpy", "PIL": "pillow",
    "soundfile": "soundfile", "scipy": "scipy", "faster_whisper": "faster-whisper",
    "kokoro": "kokoro", "pytest": "pytest",
}
OPTIONAL_PKGS = {"elevenlabs": "elevenlabs", "anthropic": "anthropic", "torch": "torch"}


def check_python(r: Report):
    v = sys.version_info
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    r.add(
        "Python 3.10-3.12",
        (3, 10) <= v[:2] <= (3, 12),
        f"{platform.python_version()} at {sys.executable}",
        fix="Use the project venv: .venv/bin/python (created with uv on Python 3.11).",
    )
    r.add("Running in project venv", in_venv and Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
          sys.prefix, required=False, fix="Run with .venv/bin/python")
    for mod, pkg in REQUIRED_PKGS.items():
        ok = importlib.util.find_spec(mod) is not None
        ver = ""
        if ok:
            try:
                from importlib.metadata import version
                ver = version(pkg)
            except Exception:
                pass
        r.add(f"py:{pkg}", ok, ver, fix=f"uv pip install --python .venv/bin/python {pkg}")
    for mod, pkg in OPTIONAL_PKGS.items():
        ok = importlib.util.find_spec(mod) is not None
        r.add(f"py:{pkg} (optional)", ok, "", required=False)
    if importlib.util.find_spec("torch"):
        try:
            import torch
            r.add("torch MPS backend", torch.backends.mps.is_available(), torch.__version__, required=False)
        except Exception as e:  # pragma: no cover
            r.add("torch MPS backend", False, str(e), required=False)


# --------------------------------------------------------------------------- blender
BLENDER_PROBE = r"""
import bpy, json, sys, os, time
out = sys.argv[sys.argv.index('--')+1]
engine = sys.argv[sys.argv.index('--')+2]
look = sys.argv[sys.argv.index('--')+3]
res = {"version": bpy.app.version_string, "engine_ok": False}
sc = bpy.context.scene
try:
    sc.render.engine = engine
    res["engine_ok"] = sc.render.engine == engine
except Exception as e:
    res["engine_err"] = str(e)
sc.render.resolution_x, sc.render.resolution_y = 108, 192
sc.render.resolution_percentage = 100
sc.render.filepath = out
sc.render.image_settings.file_format = "PNG"
try:
    sc.view_settings.view_transform = "AgX"
    res["agx"] = True
    sc.view_settings.look = look
    res["look"] = sc.view_settings.look
except Exception as e:
    res["agx"] = False
    res["agx_err"] = str(e)[:200]
t = time.time()
try:
    bpy.ops.render.render(write_still=True)
    res["render_s"] = round(time.time() - t, 2)
    res["render_ok"] = os.path.exists(out)
except Exception as e:
    res["render_ok"] = False
    res["render_err"] = str(e)
try:  # GPU context only exists after EEVEE has rendered in background mode
    import gpu
    res["gpu_backend"] = gpu.platform.backend_type_get()
    res["gpu_renderer"] = gpu.platform.renderer_get()
except Exception as e:
    res["gpu_backend"] = "unavailable: %s" % e
for k in ("io_scene_gltf2", "io_scene_fbx"):
    try:
        import addon_utils
        res["addon_" + k] = bool(addon_utils.check(k)[1]) or k in bpy.context.preferences.addons
    except Exception:
        pass
res["has_gltf_import"] = hasattr(bpy.ops.import_scene, "gltf")
res["has_fbx_import"] = hasattr(bpy.ops.import_scene, "fbx")
res["has_obj_import"] = hasattr(bpy.ops.wm, "obj_import")
print("SETUP_CHECK_JSON " + json.dumps(res))
"""


def check_blender(r: Report):
    try:
        from engine.config import find_blender, load_config
    except Exception as e:
        r.add("Blender", False, f"cannot import engine.config: {e}", fix="Install pyyaml in the venv.")
        return
    try:
        info = find_blender()
    except FileNotFoundError as e:
        r.add("Blender", False, str(e), fix="Install Blender >= 4.2 and set blender.path in config.yaml")
        return
    r.add("Blender binary", True, f"{info.version_str} at {info.path}")
    engine = info.eevee_engine_id
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "probe.py"
        script.write_text(BLENDER_PROBE)
        out = Path(td) / "probe.png"
        t = time.time()
        code, so, se = _run(
            [str(info.path), "--background", "--factory-startup", "--python-exit-code", "1",
             "--python", str(script), "--", str(out), engine,
             load_config().get("render", {}).get("color", {}).get("look", "None")],
            timeout=300,
        )
        line = next((l for l in so.splitlines() if l.startswith("SETUP_CHECK_JSON ")), None)
        if not line:
            r.add("Blender headless run", False, f"exit {code}: {(se or so)[-400:]}")
            return
        res = json.loads(line.split(" ", 1)[1])
        r.add("Blender headless run", True, f"{time.time() - t:.1f}s total")
        r.add(f"Render engine {engine}", res.get("engine_ok", False), res.get("engine_err", ""))
        r.add("GPU backend", "METAL" in str(res.get("gpu_backend", "")).upper() or "OPENGL" in str(res.get("gpu_backend", "")).upper(),
              f"{res.get('gpu_backend')} / {res.get('gpu_renderer', '')}", required=False)
        r.add("Headless EEVEE render", res.get("render_ok", False),
              f"{res.get('render_s', '?')}s for 108x192" if res.get("render_ok") else res.get("render_err", ""))
        r.add("AgX color management + look", res.get("agx", False),
              res.get("look", res.get("agx_err", "")), required=False,
              fix="Set render.color.look in config.yaml to a valid AgX look name.")
        r.add("glTF importer", res.get("has_gltf_import", False))
        r.add("FBX importer", res.get("has_fbx_import", False), required=False)
        r.add("OBJ importer", res.get("has_obj_import", False), required=False)


# --------------------------------------------------------------------------- ffmpeg
def check_ffmpeg(r: Report):
    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        r.add(tool, bool(path), path or "", fix="brew install ffmpeg")
    if not shutil.which("ffmpeg"):
        return
    _, ver, _ = _run(["ffmpeg", "-version"])
    r.add("ffmpeg version", True, ver.splitlines()[0] if ver else "?")
    _, enc, _ = _run(["ffmpeg", "-hide_banner", "-encoders"])
    _, flt, _ = _run(["ffmpeg", "-hide_banner", "-filters"])
    for e, req in (("libx264", True), ("aac", True), ("h264_videotoolbox", False)):
        r.add(f"encoder {e}", f" {e} " in enc, required=req)
    for f in ("ass", "subtitles", "loudnorm", "sidechaincompress", "atempo", "amix", "adelay", "silenceremove", "ebur128"):
        r.add(f"filter {f}", f" {f} " in flt)
    # End-to-end encode smoke test (1s of 1080x1920 + tone) and ffprobe validation.
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "t.mp4"
        code, _, se = _run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=1",
            "-f", "lavfi", "-i", "sine=f=440:d=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out),
        ], timeout=120)
        ok = code == 0 and out.exists()
        detail = ""
        if ok:
            _, pj, _ = _run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)])
            streams = json.loads(pj).get("streams", [])
            v = next((s for s in streams if s["codec_type"] == "video"), {})
            a = next((s for s in streams if s["codec_type"] == "audio"), {})
            ok = v.get("width") == 1080 and v.get("height") == 1920 and v.get("codec_name") == "h264" and a.get("codec_name") == "aac"
            detail = f"{v.get('codec_name')} {v.get('width')}x{v.get('height')} @ {v.get('r_frame_rate')}, {a.get('codec_name')}"
        else:
            detail = se[-300:]
        r.add("ffmpeg 9:16 encode + ffprobe", ok, detail)


# --------------------------------------------------------------------------- tts deps
def check_tts_system(r: Report):
    path = shutil.which("espeak-ng")
    r.add("espeak-ng (Kokoro OOD words)", bool(path), path or "", required=False, fix="brew install espeak-ng")


def check_keys(r: Report):
    for k, why in (
        ("ELEVENLABS_API_KEY", "ElevenLabs narrator (Kokoro used otherwise)"),
        ("ANTHROPIC_API_KEY", "LLM script writing (template writer used otherwise)"),
        ("SKETCHFAB_TOKEN", "extra Sketchfab CC0/CC-BY assets"),
    ):
        r.add(f"env {k}", bool(os.environ.get(k)), why, required=False)


# --------------------------------------------------------------------------- network
SOURCES = [
    ("Poly Haven API", "https://api.polyhaven.com/types", True),
    ("Poly.pizza", "https://poly.pizza", False),
    ("Quaternius", "https://quaternius.com", False),
    ("Kenney", "https://kenney.nl/assets", False),
    ("Hugging Face (Kokoro/whisper weights)", "https://huggingface.co/api/models/hexgrad/Kokoro-82M", True),
    ("Google Fonts (caption font)", "https://github.com/google/fonts/raw/main/ofl/anton/Anton-Regular.ttf", False),
]


def check_network(r: Report):
    try:
        import requests
    except ImportError:
        r.add("network", False, "requests not installed")
        return
    for name, url, req in SOURCES:
        status = None
        for ua in ("InThisTownStudio/0.1", BROWSER_UA):
            try:
                resp = requests.head(url, headers={"User-Agent": ua}, timeout=15, allow_redirects=True)
                if resp.status_code == 405:
                    resp = requests.get(url, headers={"User-Agent": ua}, timeout=15, stream=True)
                status = resp.status_code
                if status < 400:
                    break
            except Exception as e:
                status = f"error {type(e).__name__}"
        ok = isinstance(status, int) and status < 400
        r.add(f"net {name}", ok, f"HTTP {status}", required=req)


# --------------------------------------------------------------------------- assets
def check_font(r: Report):
    try:
        from engine.config import load_config, resolve_path
        font = resolve_path(load_config()["captions"]["font"])
    except Exception:
        return
    r.add("Caption font", font.exists(), str(font), required=False,
          fix="Fetched automatically by tools/fetch_assets.py (Step 2).")


# --------------------------------------------------------------------------- deep
def check_deep(r: Report):
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "k.wav"
        text = "In this town, every lie makes your house shrink."
        try:
            t = time.time()
            from kokoro import KPipeline
            import numpy as np
            import soundfile as sf
            pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
            chunks = [a for _, _, a in pipe(text, voice="am_adam")]
            audio = np.concatenate([np.asarray(c) for c in chunks])
            sf.write(wav, audio, 24000)
            r.add("Kokoro TTS (am_adam)", True, f"{len(audio) / 24000:.2f}s audio in {time.time() - t:.1f}s")
        except Exception as e:
            r.add("Kokoro TTS (am_adam)", False, f"{type(e).__name__}: {e}"[:300])
            return
        try:
            t = time.time()
            from faster_whisper import WhisperModel
            m = WhisperModel("small.en", device="cpu", compute_type="int8")
            segs, _ = m.transcribe(str(wav), word_timestamps=True)
            words = [w for s in segs for w in (s.words or [])]
            r.add("faster-whisper word timestamps", len(words) >= 8,
                  f"{len(words)} words in {time.time() - t:.1f}s: " + " ".join(w.word.strip() for w in words))
        except Exception as e:
            r.add("faster-whisper word timestamps", False, f"{type(e).__name__}: {e}"[:300])


# --------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deep", action="store_true", help="also run Kokoro + faster-whisper smoke test (downloads weights)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--skip-network", action="store_true")
    ap.add_argument("--skip-blender", action="store_true")
    a = ap.parse_args(argv)

    r = Report()
    check_system(r)
    check_python(r)
    if not a.skip_blender:
        check_blender(r)
    check_ffmpeg(r)
    check_tts_system(r)
    check_keys(r)
    if not a.skip_network:
        check_network(r)
    check_font(r)
    if a.deep:
        check_deep(r)

    if a.json:
        print(json.dumps([asdict(c) for c in r.checks], indent=2))
    else:
        icon = {"PASS": "\033[32mPASS\033[0m", "WARN": "\033[33mWARN\033[0m", "FAIL": "\033[31mFAIL\033[0m"}
        w = max(len(c.name) for c in r.checks)
        for c in r.checks:
            print(f"{icon[c.status]}  {c.name.ljust(w)}  {c.detail}")
            if c.fix:
                print(f"      {''.ljust(w)}  -> {c.fix}")
        n = {s: sum(c.status == s for c in r.checks) for s in ("PASS", "WARN", "FAIL")}
        print(f"\n{n['PASS']} passed, {n['WARN']} warnings, {n['FAIL']} failed")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
