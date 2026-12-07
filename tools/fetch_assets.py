#!/usr/bin/env python3
"""Programmatic CC0 / permissive asset harvester.

Downloads models, HDRIs, audio and fonts from sources that allow scripted access
(Poly Haven public API, GitHub repos, direct static files), then hands each asset to
headless Blender (tools/prep_blend.py) to normalize, tag, pack and save as a
self-contained .blend + .json manifest under assets/.

    python tools/fetch_assets.py --bootstrap-starter-pack     # full starter library
    python tools/fetch_assets.py --need basketball police_car # just-in-time props
    python tools/fetch_assets.py --list                       # what's in the library
    python tools/fetch_assets.py --only characters --force    # rebuild one group

The catalog of sources lives in tools/asset_catalog.yaml. Every entry records its
license and source URL; the manifest copies them so credits can be generated.

This tool never uses login-gated, donation-gated or signed-link download flows.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.config import find_blender, load_config  # noqa: E402

ASSETS = ROOT / "assets"
CACHE = ASSETS / "_cache"
CATALOG = ROOT / "tools" / "asset_catalog.yaml"
PREP = ROOT / "tools" / "prep_blend.py"
POLYHAVEN = "https://api.polyhaven.com"
KIND_DIR = {"set": "sets", "character": "characters", "prop": "props"}

_session = None


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = load_config()["assets"].get("user_agent", "InThisTownStudio/0.1")
    return _session


def log(*a):
    print("[fetch]", *a, flush=True)

# ---------------------------------------------------------------------------- downloads

def cache_path(url: str) -> Path:
    h = hashlib.sha1(url.encode()).hexdigest()[:12]
    name = Path(urlparse(url).path).name or "file"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)[-80:]
    return CACHE / "dl" / f"{h}_{name}"


def download(url: str, dest: Path | None = None, retries: int = 3, min_bytes: int = 64) -> Path:
    dest = dest or cache_path(url)
    if dest.exists() and dest.stat().st_size >= min_bytes:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(retries):
        try:
            with session().get(url, stream=True, timeout=60, allow_redirects=True) as r:
                r.raise_for_status()
                ctype = r.headers.get("content-type", "")
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_content(1 << 16):
                        fh.write(chunk)
            if tmp.stat().st_size < min_bytes:
                raise IOError(f"suspiciously small download ({tmp.stat().st_size} B)")
            if "text/html" in ctype and dest.suffix.lower() not in {".html", ".htm"}:
                raise IOError(f"got HTML instead of a file from {url}")
            tmp.rename(dest)
            return dest
        except Exception as e:  # pragma: no cover - network
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"download failed: {url}: {last}")


def extract(archive: Path) -> Path:
    out = archive.with_suffix("")
    out = out.parent / (out.name + "_x")
    if out.exists() and any(out.iterdir()):
        return out
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for m in z.infolist():
            p = (out / m.filename).resolve()
            if not str(p).startswith(str(out.resolve())):  # zip-slip guard
                continue
            z.extract(m, out)
    return out


def github_tree(repo: str, ref: str = "HEAD") -> list[str]:
    """List file paths in a public GitHub repo (cached)."""
    cp = CACHE / "gh" / (repo.replace("/", "__") + f"@{ref}.json")
    if cp.exists():
        return json.loads(cp.read_text())
    url = f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1"
    r = session().get(url, timeout=60)
    r.raise_for_status()
    paths = [t["path"] for t in r.json().get("tree", []) if t["type"] == "blob"]
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(paths))
    return paths


def github_raw(repo: str, path: str, ref: str = "HEAD") -> str:
    from urllib.parse import quote
    return f"https://raw.githubusercontent.com/{repo}/{ref}/{quote(path)}"

# ---------------------------------------------------------------------------- poly haven

def polyhaven_files(asset_id: str) -> dict:
    r = session().get(f"{POLYHAVEN}/files/{asset_id}", timeout=60)
    r.raise_for_status()
    return r.json()


def polyhaven_info(asset_id: str) -> dict:
    r = session().get(f"{POLYHAVEN}/info/{asset_id}", timeout=60)
    r.raise_for_status()
    return r.json()


def polyhaven_search(query: str, kind: str = "models", limit: int = 5) -> list[str]:
    r = session().get(f"{POLYHAVEN}/assets", params={"t": kind}, timeout=60)
    r.raise_for_status()
    q = query.lower().replace("_", " ").split()
    scored = []
    for aid, a in r.json().items():
        hay = " ".join([aid, a.get("name", ""), " ".join(a.get("tags", [])), " ".join(a.get("categories", []))]).lower()
        s = sum(w in hay for w in q)
        if s:
            scored.append((s, a.get("download_count", 0), aid))
    scored.sort(reverse=True)
    return [aid for *_, aid in scored[:limit]]


def polyhaven_model(asset_id: str, res: str = "1k") -> Path:
    """Download a Poly Haven model as glTF (with its textures) and return the .gltf path."""
    files = polyhaven_files(asset_id)
    g = files.get("gltf", {})
    entry = g.get(res) or g.get("1k") or next(iter(g.values()))
    gl = entry["gltf"]
    root = CACHE / "polyhaven" / asset_id / res
    main = root / Path(urlparse(gl["url"]).path).name
    download(gl["url"], main)
    for rel, inc in gl.get("include", {}).items():
        download(inc["url"], root / rel)
    return main


def polyhaven_hdri(asset_id: str, res: str = "2k") -> Path:
    files = polyhaven_files(asset_id)
    h = files["hdri"].get(res) or files["hdri"]["1k"]
    f = h.get("hdr") or h.get("exr")
    dest = CACHE / "hdri" / f"{asset_id}_{res}{Path(urlparse(f['url']).path).suffix}"
    return download(f["url"], dest)

# ---------------------------------------------------------------------------- source resolution

def resolve_file(spec: dict) -> Path:
    """Turn one catalog `src` spec into a local file path."""
    t = spec["type"]
    if t == "polyhaven_model":
        return polyhaven_model(spec["id"], spec.get("res", load_config()["assets"].get("polyhaven_resolution", "1k")))
    if t == "url":
        p = download(spec["url"])
        if spec.get("member"):
            return extract(p) / spec["member"]
        return p
    if t == "github":
        repo, ref = spec["repo"], spec.get("ref", "HEAD")
        path = spec["path"]
        local = CACHE / "gh" / repo.replace("/", "__") / path
        download(github_raw(repo, path, ref), local)
        # glTF with external buffers/textures: fetch siblings referenced by the file
        if local.suffix.lower() == ".gltf":
            data = json.loads(local.read_text())
            for key in ("buffers", "images"):
                for it in data.get(key, []):
                    uri = it.get("uri")
                    if uri and not uri.startswith("data:"):
                        from urllib.parse import unquote
                        sib = str(Path(path).parent / unquote(uri))
                        download(github_raw(repo, sib, ref), CACHE / "gh" / repo.replace("/", "__") / sib)
        # OBJ: fetch .mtl and textures referenced by it
        if local.suffix.lower() == ".obj":
            for line in local.read_text(errors="ignore").splitlines():
                if line.startswith("mtllib"):
                    mtl = str(Path(path).parent / line.split(None, 1)[1].strip())
                    ml = CACHE / "gh" / repo.replace("/", "__") / mtl
                    download(github_raw(repo, mtl, ref), ml)
                    for l2 in ml.read_text(errors="ignore").splitlines():
                        if l2.strip().startswith(("map_Kd", "map_d", "map_Bump")):
                            tex = str(Path(mtl).parent / l2.split()[-1])
                            try:
                                download(github_raw(repo, tex, ref), CACHE / "gh" / repo.replace("/", "__") / tex)
                            except Exception as e:
                                log("texture fetch failed", tex, e)
        for extra in spec.get("extra", []):  # explicit sibling files (textures, .bin)
            download(github_raw(repo, extra, ref), CACHE / "gh" / repo.replace("/", "__") / extra)
        return local
    raise ValueError(f"unknown source type {t}")

# ---------------------------------------------------------------------------- blender jobs

def run_prep(job: dict, timeout: int = 900) -> dict:
    info = find_blender()
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(job, fh)
        jp = fh.name
    t = time.time()
    p = subprocess.run(
        [str(info.path), "--background", "--factory-startup", "--python-exit-code", "1",
         "--python", str(PREP), "--", "--job", jp],
        capture_output=True, text=True, timeout=timeout,
    )
    os.unlink(jp)
    results = [json.loads(l.split(" ", 1)[1]) for l in p.stdout.splitlines() if l.startswith("PREP_RESULT ")]
    logdir = CACHE / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    (logdir / f"{job['kind']}_{job['name']}.log").write_text(p.stdout[-200000:] + "\n--- stderr ---\n" + p.stderr[-50000:])
    ok = p.returncode == 0 and results and all(r.get("ok") for r in results)
    return {"ok": bool(ok), "name": job["name"], "kind": job["kind"], "seconds": round(time.time() - t, 1),
            "results": results, "error": None if ok else (results[-1].get("error") if results else p.stderr[-1500:] or p.stdout[-1500:])}


def faces_paths() -> dict:
    meta = json.loads((ASSETS / "faces" / "faces.json").read_text())
    out = {"face_atlas": str(ASSETS / "faces" / meta["face_atlas"]), "face_atlas_grid": meta["face_grid"],
           "mouth_atlas": str(ASSETS / "faces" / meta["mouth_atlas"]), "mouth_atlas_grid": meta["mouth_grid"]}
    if meta.get("face_atlas_f"):
        out["face_atlas_f"] = str(ASSETS / "faces" / meta["face_atlas_f"])
    return out


def build_job(entry: dict, kind: str) -> dict:
    out_dir = ASSETS / KIND_DIR[kind]
    name = entry["name"]
    inputs = []
    if kind == "set":
        pieces = expand_layout(entry)
        cache = {}
        for pc in pieces:
            key = json.dumps(pc["src"], sort_keys=True)
            if key not in cache:
                cache[key] = str(resolve_file(pc["src"]))
            inputs.append({"file": cache[key], "location": pc.get("at", [0, 0, 0]),
                           "rotation_z": pc.get("rot", 0), "scale": pc.get("scale", entry.get("piece_scale", 1.0)),
                           "role": pc.get("role"), "name": pc.get("name"), "center": pc.get("center", True),
                           "flat_color": pc.get("flat_color"), "only": pc.get("only")})
    else:
        inputs.append({"file": str(resolve_file(entry["src"])), "flat_color": entry.get("flat_color"),
                       "only": entry.get("only")})
    opts = dict(entry.get("options", {}))
    if kind == "set":
        hd = sorted((ASSETS / "hdri").glob("day_sky.*")) + sorted((ASSETS / "hdri").glob("*.hdr"))
        if hd:
            opts.setdefault("preview_hdri", str(hd[0]))
    if kind == "character":
        opts.update(faces_paths())
        if entry.get("r6"):
            # authentic R6 avatar: procedural body + classic clothing templates; the Blocky
            # source file only provides the 27 animation clips (re-homed onto R6 pivots)
            sys.path.insert(0, str(ROOT / "tools"))
            import make_outfits  # noqa: E402
            r6 = {k: v for k, v in entry["r6"].items() if k != "outfit"}
            opts["r6"] = r6
            opts["outfits"] = make_outfits.build(name, entry["r6"].get("outfit", {}))
            base = float((load_config().get("characters") or {}).get("stud_m", 1 / 3))
            # roster height: 1.1 = default adult (5.1 studs = 1.70 m); kids 1.0, elves 0.85, tall adults 1.25
            opts.setdefault("stud", base * float(entry.get("height", 1.1)) / 1.1)
        for v in opts.get("variants", []):
            if isinstance(v.get("hat"), dict):
                v["hat"] = str(resolve_file(v["hat"]))
    return {
        "kind": kind, "name": name, "inputs": inputs, "options": opts,
        "output_blend": str(out_dir / f"{name}.blend"),
        "output_json": str(out_dir / f"{name}.json"),
        "thumbnail": str(out_dir / f"{name}.png"),
        "meta": {k: entry.get(k) for k in ("license", "author", "source", "url", "tags", "notes") if entry.get(k)},
    }


def expand_layout(entry: dict) -> list[dict]:
    """Expand a set layout: plain pieces + `repeat` rows + `grid` fills."""
    out = []
    palette = entry.get("palette", {})
    for pc in entry["layout"]:
        pc = dict(pc)
        if isinstance(pc.get("src"), str):
            pal = palette[pc["src"]]
            if "src" in pal:  # palette entry with defaults (scale, role, flat_color, only, ...)
                for k, v in pal.items():
                    if k == "src":
                        pc["src"] = v
                    else:
                        pc.setdefault(k, v)
            else:
                pc["src"] = pal
        if "repeat" in pc:
            n, step = pc["repeat"], pc.get("step", [1, 0, 0])
            base = pc.get("at", [0, 0, 0])
            for i in range(n):
                q = dict(pc)
                q["at"] = [base[0] + step[0] * i, base[1] + step[1] * i, base[2] + step[2] * i]
                q.pop("repeat")
                out.append(q)
        elif "grid" in pc:
            (nx, ny), (sx, sy) = pc["grid"], pc.get("step", [1, 1])
            base = pc.get("at", [0, 0, 0])
            for ix in range(nx):
                for iy in range(ny):
                    q = dict(pc)
                    q["at"] = [base[0] + sx * ix, base[1] + sy * iy, base[2]]
                    q.pop("grid")
                    out.append(q)
        else:
            out.append(pc)
    return out

# ---------------------------------------------------------------------------- non-model assets

def fetch_simple(entry: dict, subdir: str) -> Path:
    dest_dir = ASSETS / subdir
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = entry["src"]
    if src["type"] == "polyhaven_hdri":
        p = polyhaven_hdri(src["id"], src.get("res", load_config()["assets"].get("hdri_resolution", "2k")))
    else:
        p = resolve_file(src)
    audio_ext = {".wav", ".ogg", ".mp3", ".flac"}
    if zipfile.is_zipfile(p):
        x = extract(p)
        files = [f for f in x.rglob("*") if f.suffix.lower() in audio_ext and not f.name.startswith("._")]
        if not files:
            raise RuntimeError(f"no audio files in {p.name}")
        if subdir.startswith("audio/music"):  # one bed per entry: the longest file
            p = max(files, key=lambda f: f.stat().st_size)
        else:  # sfx pack: keep every sound, flattened into a folder
            dest = dest_dir / entry["name"]
            dest.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(f, dest / re.sub(r"[^A-Za-z0-9._-]", "_", f.name))
            meta = {k: entry.get(k) for k in ("name", "license", "author", "source", "url", "tags", "category") if entry.get(k)}
            meta["folder"] = dest.name
            meta["files"] = sorted(q.name for q in dest.iterdir())
            (dest_dir / f"{entry['name']}.json").write_text(json.dumps(meta, indent=2))
            return dest
    ext = p.suffix
    dest = dest_dir / f"{entry['name']}{ext}"
    if p.resolve() != dest.resolve():
        shutil.copy2(p, dest)
    meta = {k: entry.get(k) for k in ("name", "license", "author", "source", "url", "tags", "mood", "category") if entry.get(k)}
    meta["file"] = dest.name
    (dest_dir / f"{entry['name']}.json").write_text(json.dumps(meta, indent=2))
    return dest

# ---------------------------------------------------------------------------- orchestration

def load_catalog() -> dict:
    return yaml.safe_load(CATALOG.read_text())


def exists(kind: str, name: str) -> bool:
    d = ASSETS / KIND_DIR[kind]
    if not ((d / f"{name}.blend").exists() and (d / f"{name}.json").exists()):
        return False
    try:  # a build with missing textures does not count as cached
        return not json.loads((d / f"{name}.json").read_text()).get("textures", {}).get("missing")
    except Exception:
        return False


def bootstrap(only: list[str] | None = None, force: bool = False, workers: int = 3) -> list[dict]:
    cat = load_catalog()
    groups = only or ["fonts", "hdri", "audio", "faces", "props", "characters", "sets"]
    report = []
    if "faces" in groups:
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_faces.py")], check=True)
    for g, sub in (("fonts", "fonts"), ("hdri", "hdri")):
        if g in groups:
            for e in cat.get(g, []):
                try:
                    p = fetch_simple(e, sub)
                    report.append({"ok": True, "kind": g, "name": e["name"], "file": str(p)})
                except Exception as ex:
                    report.append({"ok": False, "kind": g, "name": e["name"], "error": str(ex)})
    if "audio" in groups:
        for e in cat.get("music", []):
            report.append(_safe(lambda e=e: fetch_simple(e, "audio/music"), "music", e["name"]))
        for e in cat.get("sfx", []):
            report.append(_safe(lambda e=e: fetch_simple(e, f"audio/sfx/{e.get('category', 'misc')}"), "sfx", e["name"]))
    jobs = []
    for g, kind in (("props", "prop"), ("characters", "character"), ("sets", "set")):
        if g not in groups:
            continue
        for e in cat.get(g, []):
            if not force and exists(kind, e["name"]):
                report.append({"ok": True, "kind": kind, "name": e["name"], "cached": True})
                continue
            jobs.append((e, kind))
    log(f"{len(jobs)} Blender prep jobs")

    def _do(ek):
        e, kind = ek
        try:
            job = build_job(e, kind)
        except Exception as ex:
            return {"ok": False, "kind": kind, "name": e["name"], "error": f"fetch: {ex}"}
        r = run_prep(job)
        log(("OK  " if r["ok"] else "FAIL"), kind, e["name"], f"{r['seconds']}s", "" if r["ok"] else (r["error"] or "")[-300:])
        return r

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        report.extend(ex.map(_do, jobs))
    write_index()
    (ASSETS / "_bootstrap_report.json").write_text(json.dumps(report, indent=2, default=str))
    return report


def _safe(fn, kind, name):
    try:
        p = fn()
        return {"ok": True, "kind": kind, "name": name, "file": str(p)}
    except Exception as ex:
        return {"ok": False, "kind": kind, "name": name, "error": str(ex)}


def write_index() -> dict:
    """assets/index.json: every manifest, keyed by kind, plus searchable tags."""
    idx = {}
    for kind, sub in KIND_DIR.items():
        idx[sub] = {}
        for j in sorted((ASSETS / sub).glob("*.json")):
            try:
                m = json.loads(j.read_text())
            except Exception:
                continue
            idx[sub][m["name"]] = {"blend": f"{sub}/{m['blend']}", "json": f"{sub}/{j.name}",
                                   "tags": m.get("meta", {}).get("tags", []),
                                   "license": m.get("meta", {}).get("license"),
                                   "missing_textures": len(m.get("textures", {}).get("missing", []))}
    for sub in ("hdri", "fonts", "audio/music"):
        idx[sub] = sorted(p.name for p in (ASSETS / sub).glob("*.json"))
    idx["audio/sfx"] = sorted(str(p.relative_to(ASSETS / "audio" / "sfx")) for p in (ASSETS / "audio" / "sfx").rglob("*.json"))
    cast = load_catalog().get("characters", [])
    idx["character_aliases"] = {a: e["name"] for e in cast for a in e.get("aliases", [])}
    idx["cast"] = {e["name"]: {"role": e.get("role"), "height": e.get("height", 1.1)} for e in cast}
    (ASSETS / "index.json").write_text(json.dumps(idx, indent=2))
    return idx


def need(names: list[str]) -> list[dict]:
    """Just-in-time: make sure each named prop exists, fetching it if necessary."""
    cat = load_catalog()
    by_name = {e["name"]: e for e in cat.get("props", [])}
    aliases = {a: e["name"] for e in cat.get("props", []) for a in e.get("aliases", [])}
    out = []
    for raw in names:
        n = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
        n = aliases.get(n, n)
        if exists("prop", n):
            out.append({"ok": True, "name": n, "cached": True})
            continue
        entry = by_name.get(n)
        if entry is None:
            hits = polyhaven_search(n, "models", 1)
            if not hits:
                out.append({"ok": False, "name": n, "error": "no catalog entry and no Poly Haven match"})
                continue
            info = polyhaven_info(hits[0])
            entry = {"name": n, "src": {"type": "polyhaven_model", "id": hits[0]},
                     "license": "CC0", "source": "Poly Haven", "url": f"https://polyhaven.com/a/{hits[0]}",
                     "author": ", ".join(info.get("authors", {}).keys()), "tags": info.get("tags", []),
                     "options": {"target_max_dim": float(info.get("dimensions", [500])[0]) / 1000 if info.get("dimensions") else 0.5}}
            log(f"'{n}' not in catalog: using Poly Haven '{hits[0]}'")
        out.append(run_prep(build_job(entry, "prop")))
    write_index()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bootstrap-starter-pack", action="store_true")
    ap.add_argument("--only", nargs="*", help="groups: fonts hdri audio faces props characters sets")
    ap.add_argument("--name", nargs="*", help="limit model jobs to these catalog names")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--need", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(write_index(), indent=2))
        return 0
    if a.need:
        res = need(a.need)
        print(json.dumps(res, indent=2, default=str))
        return 0 if all(r.get("ok") for r in res) else 1
    if a.bootstrap_starter_pack or a.only:
        if a.name:
            global load_catalog
            _orig = load_catalog

            def load_catalog():  # type: ignore
                c = _orig()
                for g in ("props", "characters", "sets"):
                    c[g] = [e for e in c.get(g, []) if e["name"] in a.name]
                return c
        rep = bootstrap(a.only, a.force, a.workers)
        bad = [r for r in rep if not r.get("ok")]
        ok = [r for r in rep if r.get("ok")]
        print(f"\n{len(ok)} ok, {len(bad)} failed")
        for r in bad:
            print("FAIL", r.get("kind"), r.get("name"), str(r.get("error"))[-400:])
        return 1 if bad else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
