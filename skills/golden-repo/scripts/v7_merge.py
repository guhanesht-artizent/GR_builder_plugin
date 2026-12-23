"""Merge gr-verifier JSON into ledger claim verdicts and recompute unsupported rate.

    python v7_merge.py --repo REPO --verdicts ledger/v7-grounding.json
         [--claims ledger/claims.jsonl] [--threshold 0.02]

Applies `ledger_claims[].verdict` from the verifier onto claims.jsonl.
Recomputes synthesis unsupported_rate from `sentences[]` and exits 1 if above threshold.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ALLOWED = {"supported", "unsupported", "contradicted"}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--verdicts", type=Path, required=True)
    ap.add_argument("--claims", type=Path)
    ap.add_argument("--threshold", type=float, default=0.02)
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    claims_path = args.claims or (repo / "ledger" / "claims.jsonl")
    data = json.loads(args.verdicts.read_text(encoding="utf-8"))

    claims = load_jsonl(claims_path) if claims_path.is_file() else []
    by_id = {c["id"]: c for c in claims if c.get("id")}
    merged = 0
    for row in data.get("ledger_claims") or []:
        cid = row.get("id")
        verdict = row.get("verdict")
        if cid in by_id and verdict in ALLOWED:
            by_id[cid]["verdict"] = verdict
            merged += 1
    if claims_path.is_file():
        write_jsonl(claims_path, claims)

    sentences = data.get("sentences") or []
    factual = [s for s in sentences if isinstance(s, dict)]
    unsupported = sum(1 for s in factual if not s.get("supported"))
    n = len(factual)
    rate = (unsupported / n) if n else 0.0
    verdict = "pass" if rate <= args.threshold else "block"
    summary = {
        "ledger_claims_merged": merged,
        "factual_sentences": n,
        "unsupported": unsupported,
        "unsupported_rate": round(rate, 6),
        "threshold": args.threshold,
        "verdict": verdict,
    }
    out = repo / "ledger" / "v7-merge.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
