"""Run code adapters and write inventories/<repo>.<kind>.json.

    python adapters/run.py --source PATH --out DIR --name REPO
           [--kind dotnet|blazor|react-ts|ci|iac ...]

Deterministic. No model calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow `python adapters/run.py` and `python -m adapters.run`
_HERE = Path(__file__).resolve().parent
_SCRIPTS = _HERE.parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from adapters import KINDS, detect_kinds, run_adapters  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", required=True, help="code repo root to scan")
    ap.add_argument("--out", required=True, help="inventories/ output directory")
    ap.add_argument("--name", required=True, help="inventory name prefix (repo slug)")
    ap.add_argument(
        "--kind", action="append", dest="kinds",
        choices=sorted(KINDS.keys()),
        help="adapter kind (repeatable; default: auto-detect)",
    )
    ap.add_argument("--json", action="store_true", help="print summary JSON")
    a = ap.parse_args(argv)

    source = Path(a.source)
    if not source.is_dir():
        print(f"adapters: source not a directory: {source}", file=sys.stderr)
        return 1
    kinds = a.kinds or detect_kinds(source)
    written = run_adapters(source, Path(a.out), a.name, kinds)
    summary = {
        "repo": a.name,
        "source": str(source.resolve()),
        "kinds": list(written.keys()),
        "files": {k: str(p) for k, p in written.items()},
        "counts": {},
    }
    for kind, path in written.items():
        data = json.loads(path.read_text(encoding="utf-8"))
        summary["counts"][kind] = data.get("counts", {})
        print(f"{a.name}.{kind}.json  counts={json.dumps(data.get('counts', {}), sort_keys=True)}")
    if a.json:
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
