from __future__ import annotations

from pathlib import Path

import validate

FIX = Path(__file__).resolve().parent / "fixtures"


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def append(path: Path, text: str) -> None:
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8", newline="\n")


def findings(root: Path, layer: str, **kw) -> list[dict]:
    return validate.run_all(root, [layer], offline=kw.pop("offline", True), **kw)["findings"]


def codes(fs: list[dict], severity: str | None = None) -> set[str]:
    return {f["code"] for f in fs if severity is None or f["severity"] == severity}


def good_doc(tmp: Path, name: str = "document.md") -> Path:
    p = tmp / name
    p.write_text((FIX / "inputs" / "good" / "document.md").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    return p


def copy_sample(tmp: Path) -> Path:
    """A throwaway copy of ../sample_golden_repo, so tests that write never touch the sample."""
    import shutil
    from conftest import SAMPLE
    dst = tmp / "sample"
    shutil.copytree(SAMPLE, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "ledger"))
    return dst
