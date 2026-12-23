"""Deterministic code adapters → inventories/<repo>.<kind>.json. No model calls."""
from __future__ import annotations

from pathlib import Path

from . import blazor, ci, common, dotnet, iac, react_ts

KINDS = {
    "dotnet": dotnet.scan,
    "blazor": blazor.scan,
    "react-ts": react_ts.scan,
    "ci": ci.scan,
    "iac": iac.scan,
}


def detect_kinds(root: Path) -> list[str]:
    """Heuristic which adapters apply to a source tree."""
    root = root.resolve()
    found: list[str] = []
    has_csproj = any(common.walk_files(root, (".csproj",)))
    has_razor = any(common.walk_files(root, (".razor",)))
    has_react = (root / "src").is_dir() and (
        any((root / "src").rglob("package.json")) or (root / "package.json").is_file()
        or any(common.walk_files(root / "src", (".tsx",)))
    )
    if has_csproj and not has_razor:
        found.append("dotnet")
    if has_razor:
        found.append("blazor")
        # Blazor repos still have .csproj — do not double-count as pure dotnet unless asked
        if has_csproj and "dotnet" not in found:
            # optional: still run package inventory via dotnet when requested
            pass
    if has_react or (root / "package.json").is_file():
        # Prefer react-ts when TSX present
        if any(common.walk_files(root, (".tsx",))) or (root / "src" / "routing").is_dir():
            found.append("react-ts")
    found.append("ci")
    found.append("iac")
    # Deduplicate preserving order
    seen: set[str] = set()
    out = []
    for k in found:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def run_adapters(
    source: Path,
    out_dir: Path,
    repo_name: str,
    kinds: list[str] | None = None,
) -> dict[str, Path]:
    source = source.resolve()
    out_dir = out_dir.resolve()
    selected = kinds or detect_kinds(source)
    written: dict[str, Path] = {}
    for kind in selected:
        if kind not in KINDS:
            raise ValueError(f"unknown adapter kind: {kind}")
        payload = KINDS[kind](source, repo_name)
        written[kind] = common.write_inventory(out_dir, repo_name, kind, payload)
    return written
