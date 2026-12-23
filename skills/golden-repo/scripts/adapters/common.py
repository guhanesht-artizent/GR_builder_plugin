"""Shared helpers for deterministic code adapters. Stdlib only. No model calls."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {
    ".git", ".svn", ".hg", ".vscode", ".idea", ".vs",
    "node_modules", "bin", "obj", "dist", "build", "coverage",
    "__pycache__", ".venv", "venv", "web-publish", "wwwroot",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def posix(path: Path | str, root: Path | None = None) -> str:
    p = Path(path)
    if root is not None:
        try:
            p = p.relative_to(root)
        except ValueError:
            pass
    return str(p).replace("\\", "/")


def walk_files(root: Path, suffixes: tuple[str, ...] | None = None):
    """Yield files under root, skipping tool/VCS/build dirs, sorted."""
    root = root.resolve()
    for dirpath, dirnames, filenames in __import__("os").walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if suffixes and not any(fn.endswith(s) for s in suffixes):
                continue
            yield Path(dirpath) / fn


def read_text(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    try:
        return raw.decode("utf-8").lstrip("\ufeff")
    except UnicodeDecodeError:
        try:
            return raw.decode("utf-8", errors="replace").lstrip("\ufeff")
        except Exception:
            return None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_inventory(out_dir: Path, repo_name: str, kind: str, payload: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{repo_name}.{kind}.json"
    payload.setdefault("kind", kind)
    payload.setdefault("repo", repo_name)
    payload.setdefault("scannedAt", now_iso())
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


RE_TARGET_FW = re.compile(r"<TargetFramework(?:s)?>([^<]+)</TargetFramework(?:s)?>", re.I)
RE_PKG_REF = re.compile(r"""<PackageReference\s+Include=["']([^"']+)["']""", re.I)
RE_PROJ_REF = re.compile(r"""<ProjectReference\s+Include=["']([^"']+)["']""", re.I)
RE_SDK = re.compile(r"""<Project\s+Sdk=["']([^"']+)["']""", re.I)
RE_PKG_VER = re.compile(
    r"""<PackageVersion\s+Include=["']([^"']+)["']\s+Version=["']([^"']+)["']""", re.I
)
