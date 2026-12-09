"""Shared config loading and Blender discovery.

Used by host-side tools (not inside Blender). Keeps a single source of truth for
paths, the Blender binary and the version-dependent EEVEE engine id.
"""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"
ENV_PATH = ROOT / ".env"
# misspellings people write in .env -> the name the code reads
ENV_ALIASES = {"ELLEVEN_LABS_API_KEY": "ELEVENLABS_API_KEY", "ELEVEN_LABS_API_KEY": "ELEVENLABS_API_KEY",
               "ELEVENLABS_KEY": "ELEVENLABS_API_KEY", "CLAUDE_API_KEY": "ANTHROPIC_API_KEY"}


KNOWN_ENV = ("ELEVENLABS_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "BLENDER_BIN")


def _canonical(key: str) -> str:
    """Map a misspelled .env name (ELLEVENLAPS_API_KEY) to the one the code reads, with a warning."""
    import difflib
    import sys
    if key in KNOWN_ENV:
        return key
    fixed = ENV_ALIASES.get(key) or next(iter(difflib.get_close_matches(key, KNOWN_ENV, n=1, cutoff=0.8)), None)
    if fixed:
        print(f".env: reading {key} as {fixed} (rename it in .env to silence this)", file=sys.stderr)
        return fixed
    return key


def load_env(path: str | os.PathLike | None = None, override: bool = False) -> list[str]:
    """Read KEY=value lines from the project's .env into os.environ (no dependency on python-dotenv).

    Blank lines and # comments are skipped, an optional leading `export ` is allowed, matching single or double
    quotes around the value are removed. Variables already set in the shell win unless override=True.
    Returns the names that were set (never the values)."""
    p = Path(path) if path else ENV_PATH
    if not p.is_file():
        return []
    set_names = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        elif " #" in val:                                   # trailing comment on an unquoted value
            val = val.split(" #", 1)[0].rstrip()
        key = _canonical(key)
        if not key or (key in os.environ and not override):
            continue
        os.environ[key] = val
        set_names.append(key)
    return set_names


load_env()


@lru_cache(maxsize=1)
def load_config(path: str | os.PathLike | None = None) -> dict:
    p = Path(path) if path else CONFIG_PATH
    with open(p, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def resolve_path(p: str | os.PathLike) -> Path:
    p = Path(os.path.expanduser(str(p)))
    return p if p.is_absolute() else (ROOT / p)


@dataclass(frozen=True)
class BlenderInfo:
    path: Path
    version: tuple[int, int, int]
    version_str: str

    @property
    def eevee_engine_id(self) -> str:
        return eevee_engine_id(self.version)


def eevee_engine_id(version: tuple[int, int, int]) -> str:
    """BLENDER_EEVEE_NEXT for 4.2–4.5, BLENDER_EEVEE otherwise."""
    major, minor = version[0], version[1]
    if major == 4 and 2 <= minor <= 5:
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_EEVEE"


_VERSION_RE = re.compile(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?")


def probe_blender(path: Path, timeout: float = 60.0) -> BlenderInfo | None:
    if not path.exists():
        return None
    try:
        out = subprocess.run(
            [str(path), "--version"], capture_output=True, text=True, timeout=timeout
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = _VERSION_RE.search(out)
    if not m:
        return None
    ver = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    return BlenderInfo(path=path, version=ver, version_str=".".join(map(str, ver)))


def _parse_version(s: str) -> tuple[int, int, int]:
    parts = [int(x) for x in s.split(".")] + [0, 0, 0]
    return parts[0], parts[1], parts[2]


@lru_cache(maxsize=1)
def find_blender() -> BlenderInfo:
    """Return the first usable Blender: $BLENDER_BIN, config path, then fallbacks."""
    cfg = load_config().get("blender", {})
    min_ver = _parse_version(cfg.get("min_version", "4.2.0"))
    candidates: list[str] = []
    if os.environ.get("BLENDER_BIN"):
        candidates.append(os.environ["BLENDER_BIN"])
    if cfg.get("path"):
        candidates.append(cfg["path"])
    candidates += cfg.get("fallbacks", [])
    tried = []
    for c in candidates:
        info = probe_blender(resolve_path(c))
        tried.append(c)
        if info and info.version >= min_ver:
            return info
    raise FileNotFoundError(
        "No usable Blender >= %s found. Tried: %s. Set BLENDER_BIN or blender.path in config.yaml."
        % (".".join(map(str, min_ver)), tried)
    )
