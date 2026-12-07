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
