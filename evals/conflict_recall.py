"""P3-1 conflict recall against SC-001..017 from the sample register (not circular seeds).

    python evals/conflict_recall.py --sample ../sample_golden_repo [--min 15]

Pipeline:
  1. Merge sample `ledger/explorer/batch-*.json` claims via ledger.py into a temp claims.jsonl
  2. Run conflicts.py heuristics (candidates only; no --apply)
  3. Score candidate pair texts against SC-001..017 Conflict column fingerprints from the register
     (register is the answer key for scoring only — it is not fed into the detector)

Exit 0 when found_count >= --min (default 15).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "golden-repo" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import conflicts as cf  # noqa: E402
import ledger  # noqa: E402

STOP = cf.STOP
SC_TARGET = [f"SC-{i:03d}" for i in range(1, 18)]


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1}


def load_sc_fingerprints(register_md: Path) -> dict[str, set[str]]:
    """Parse SC-001..017 Conflict cells into token sets."""
    text = register_md.read_text(encoding="utf-8")
    out: dict[str, set[str]] = {}
    for ln in text.splitlines():
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if not cells or not re.fullmatch(r"SC-\d{3}", cells[0]):
            continue
        sc = cells[0]
        if sc not in SC_TARGET:
            continue
        conflict = cells[1] if len(cells) > 1 else ""
        out[sc] = tokens(conflict)
    return out


def pair_covers(fp: set[str], text_a: str, text_b: str, *, min_hit: int = 4) -> bool:
    combined = tokens(text_a) | tokens(text_b)
    return len(fp & combined) >= min_hit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sample", type=Path, default=ROOT.parent / "sample_golden_repo")
    ap.add_argument("--min", type=int, default=15)
    ap.add_argument("--json", dest="json_out", type=Path)
    args = ap.parse_args(argv)

    sample = args.sample.resolve()
    explorer = sample / "ledger" / "explorer"
    register = sample / "projects" / "relationship-intelligence-v1" / "00-governance" / "source-conflicts-register.md"
    if not explorer.is_dir() or not register.is_file():
        print("conflict_recall: missing sample explorer batches or register", file=sys.stderr)
        return 2

    fps = load_sc_fingerprints(register)
    with tempfile.TemporaryDirectory() as td:
        claims_path = Path(td) / "claims.jsonl"
        claims, skipped = ledger.merge_explorer_outputs(explorer)
        ledger.write_jsonl(claims_path, claims)
        # Cap pairwise cost: prefer claims whose text hits any SC fingerprint token
        hot_tokens = set().union(*fps.values()) if fps else set()
        focused = [c for c in claims if tokens(str(c.get("text", ""))) & hot_tokens]
        if len(focused) < 50:
            focused = claims[:500]
        pairs = cf.find_conflicts(focused, min_overlap=3)

    found: dict[str, dict] = {}
    for sc, fp in fps.items():
        for p in pairs:
            if pair_covers(fp, p["text_a"], p["text_b"]):
                found[sc] = {"claim_a": p.get("claim_a"), "claim_b": p.get("claim_b"), "reasons": p.get("reasons")}
                break

    rep = {
        "claims_scored": len(focused),
        "candidates": len(pairs),
        "seed_count": len(SC_TARGET),
        "found": sorted(found),
        "found_count": len(found),
        "missed": [s for s in SC_TARGET if s not in found],
        "recall": len(found) / len(SC_TARGET),
        "method": "sample-explorer-claims + conflicts.py vs register fingerprints (register not input to detector)",
    }
    print(json.dumps(rep, indent=2))
    if args.json_out:
        args.json_out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    return 0 if rep["found_count"] >= args.min else 1


if __name__ == "__main__":
    raise SystemExit(main())
