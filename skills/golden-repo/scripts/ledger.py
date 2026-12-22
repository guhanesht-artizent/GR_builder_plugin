"""Deterministic claims ledger builder (T3.3): merge explorer outputs, dedupe, assign CLM ids.

    python ledger.py --in DIR [--out ledger/claims.jsonl] [--existing ledger/claims.jsonl]

Reads `*.json` files produced by explorer agents (each containing `{"slice": ..., "claims": [...]}`),
deduplicates by `(kind, tier, normalized_text)` merging `citations`, assigns sequential `CLM-NNNN`
IDs (preserving IDs from `--existing` if given), validates against `claim.schema.json`, and writes
`ledger/claims.jsonl`. Malformed claim entries are skipped and counted. No model calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import jsonschema

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

CLM_ID_RE = re.compile(r"^CLM-(\d+)$")
ALLOWED_KEYS = {
    "id", "kind", "text", "tier", "citations",
    "conflicts_with", "verdict", "code_verdict", "target",
}


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def _dedupe_key(claim: dict) -> tuple[str, str, str]:
    return (str(claim.get("kind", "")), str(claim.get("tier", "")), _norm_text(str(claim.get("text", ""))))


def load_existing(path: Path) -> tuple[list[dict], int]:
    """Load existing claims.jsonl, returning (claims, max_id_number)."""
    if not path.is_file():
        return [], 0
    claims: list[dict] = []
    max_num = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        claims.append(obj)
        m = CLM_ID_RE.match(str(obj.get("id", "")))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return claims, max_num


def merge_explorer_outputs(
    in_dir: Path,
    *,
    existing_path: Path | None = None,
) -> tuple[list[dict], int]:
    """Merge explorer JSON files in `in_dir` into a deduplicated, schema-valid claims list.

    Returns (claims, skipped_count).
    """
    schema = json.loads((grlib.SCHEMAS / "claim.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)

    existing_claims, next_num = load_existing(existing_path) if existing_path else ([], 0)
    by_key: dict[tuple[str, str, str], dict] = {}
    ordered: list[dict] = []

    for c in existing_claims:
        k = _dedupe_key(c)
        by_key[k] = c
        ordered.append(c)

    skipped = 0
    if in_dir.is_dir():
        files = sorted(in_dir.glob("*.json"))
    elif in_dir.is_file():
        files = [in_dir]
    else:
        files = []

    for f in files:
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            skipped += 1
            continue
        raw_claims = payload.get("claims") if isinstance(payload, dict) else None
        if not isinstance(raw_claims, list):
            continue
        for raw in raw_claims:
            if not isinstance(raw, dict):
                skipped += 1
                continue
            cand = {k: v for k, v in raw.items() if k in ALLOWED_KEYS and k != "id"}
            cites = cand.get("citations")
            if not isinstance(cites, list) or not cites or not all(isinstance(x, str) for x in cites):
                skipped += 1
                continue
            cand["citations"] = sorted(set(cites))
            if not isinstance(cand.get("text"), str) or not cand["text"].strip():
                skipped += 1
                continue
            cand["text"] = cand["text"].strip()

            k = _dedupe_key(cand)
            if k in by_key:
                # Merge citations into existing claim
                merged = sorted(set(by_key[k]["citations"]) | set(cand["citations"]))
                # Validate merged citations
                probe = dict(by_key[k], citations=merged)
                if list(validator.iter_errors(probe)):
                    skipped += 1
                    continue
                by_key[k]["citations"] = merged
                continue

            next_num += 1
            cand["id"] = f"CLM-{next_num:04d}"
            if list(validator.iter_errors(cand)):
                next_num -= 1
                skipped += 1
                continue
            by_key[k] = cand
            ordered.append(cand)

    return ordered, skipped


def write_jsonl(path: Path, claims: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for c in claims:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Merge explorer JSON outputs into ledger/claims.jsonl.")
    ap.add_argument("--in", dest="in_dir", type=Path, required=True, help="Directory (or file) of explorer JSON outputs")
    ap.add_argument("--out", type=Path, required=True, help="Output claims.jsonl path")
    ap.add_argument("--existing", type=Path, help="Existing claims.jsonl to preserve CLM ids")
    args = ap.parse_args(argv)

    claims, skipped = merge_explorer_outputs(args.in_dir, existing_path=args.existing)
    write_jsonl(args.out, claims)
    print(f"wrote {len(claims)} claims ({skipped} skipped) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
