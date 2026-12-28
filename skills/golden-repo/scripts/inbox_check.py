"""Inputs that were delivered but never ingested (RC4).

    python inbox_check.py --repo GOLDEN_REPO --inbox DIR [--inbox DIR ...]

Lists every file under each inbox that no source in `sources.yaml` came from (matched by the
`<!-- converted from X -->` comment in the stored file, the stored file name, or the sha256 of the original).
Also flags inbox files that share a base name, because intake stores by base name and one would hide the other.
Exit 1 when anything is uningested. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

CONVERTED_RE = re.compile(r"<!--\s*converted from\s+(.+?)\s*-->")
SKIP = {".ds_store", "thumbs.db", "desktop.ini"}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", Path(name).stem.lower())


def check(repo: Path, inboxes: list[Path]) -> dict:
    text, _ = grlib.read_text(repo / "sources.yaml")
    sources = grlib.load_yaml(text) if text else []
    names, hashes = set(), set()
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        hashes.add(str(s.get("sha256", "")))
        stored = repo / str(s.get("stored_at", ""))
        names.add(_norm(stored.name))
        body, _ = grlib.read_text(stored) if stored.is_file() else (None, None)
        for m in CONVERTED_RE.finditer(body or ""):
            names.add(_norm(m.group(1)))
            names.add(_norm(m.group(1).replace("/", "__")))
    uningested, by_base = [], {}
    for inbox in inboxes:
        for f in sorted(p for p in inbox.rglob("*") if p.is_file() and p.name.lower() not in SKIP and not p.name.startswith("~$")):
            by_base.setdefault(f.name.lower(), []).append(f)
            n = _norm(f.name)
            if n in names or any(n and (n in x or x.endswith(n)) for x in names):
                continue
            if hashlib.sha256(f.read_bytes()).hexdigest() in hashes:
                continue
            uningested.append(f)
    collisions = {k: v for k, v in by_base.items() if len(v) > 1}
    return {"uningested": uningested, "collisions": collisions}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--inbox", required=True, type=Path, action="append")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    r = check(args.repo, args.inbox)
    for f in r["uningested"]:
        print(f"UNINGESTED {f}")
    for k, v in r["collisions"].items():
        print(f"COLLISION {k}: " + ", ".join(str(x) for x in v))
    print(f"{len(r['uningested'])} uningested, {len(r['collisions'])} base-name collisions")
    return 1 if r["uningested"] else 0


if __name__ == "__main__":
    sys.exit(main())
