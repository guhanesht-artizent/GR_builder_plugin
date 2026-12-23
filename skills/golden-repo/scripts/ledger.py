"""Deterministic claims/gaps ledger builder (T3.3 / P3-4).

    python ledger.py --in DIR --out ledger/claims.jsonl [--existing ledger/claims.jsonl]
    python ledger.py --in DIR --gaps-out ledger/gaps.jsonl [--existing-gaps ledger/gaps.jsonl]
         [--closures-out ledger/closures.jsonl] [--apply-closures --repo REPO]

Reads `*.json` explorer outputs (`{"slice", "claims", "gaps"?, "closures"?}`),
deduplicates claims by `(kind, tier, normalized_text)` merging `citations`, assigns
sequential `CLM-NNNN` ids, validates against `claim.schema.json`.

Explorer gaps (`field`/`why`/`ask_role`/`priority`/`citations`) are completed into
`gap.schema.json` records (`id`, `open_item`, `seen_in_sources` as SRC- ids).

Answer `closures` are written to `ledger/closures.jsonl` and, with `--apply-closures --repo`,
update matching open-item Status cells (Closed / Partly closed / Open).

Malformed entries are skipped and counted. No model calls.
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
GAP_ID_RE = re.compile(r"^GAP-(\d+)$")
SRC_RE = re.compile(r"^(SRC-\d{3,})")
ALLOWED_KEYS = {
    "id", "kind", "text", "tier", "citations",
    "conflicts_with", "verdict", "code_verdict", "target",
}
CLOSURE_STATUS_MAP = {
    "closed": "Closed",
    "partly-closed": "Partly closed",
    "partly_closed": "Partly closed",
    "open": "Open",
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


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for c in rows:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")


def _iter_explorer_files(in_dir: Path) -> list[Path]:
    if in_dir.is_dir():
        return sorted(in_dir.glob("*.json"))
    if in_dir.is_file():
        return [in_dir]
    return []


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
    for f in _iter_explorer_files(in_dir):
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
                merged = sorted(set(by_key[k]["citations"]) | set(cand["citations"]))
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


def _src_ids_from_citations(citations: list) -> list[str]:
    out: list[str] = []
    for c in citations or []:
        if not isinstance(c, str):
            continue
        m = SRC_RE.match(c)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def merge_explorer_gaps(
    in_dir: Path,
    *,
    existing_path: Path | None = None,
) -> tuple[list[dict], int]:
    """Complete explorer gaps into gap.schema.json records. Returns (gaps, skipped)."""
    schema = json.loads((grlib.SCHEMAS / "gap.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)

    existing = load_jsonl(existing_path) if existing_path else []
    by_field: dict[str, dict] = {}
    ordered: list[dict] = []
    max_num = 0
    for g in existing:
        field = str(g.get("field", ""))
        by_field[field] = g
        ordered.append(g)
        m = GAP_ID_RE.match(str(g.get("id", "")))
        if m:
            max_num = max(max_num, int(m.group(1)))

    skipped = 0
    for f in _iter_explorer_files(in_dir):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            skipped += 1
            continue
        if not isinstance(payload, dict):
            continue
        for raw in payload.get("gaps") or []:
            if not isinstance(raw, dict):
                skipped += 1
                continue
            field = str(raw.get("field") or "").strip()
            why = str(raw.get("why") or "").strip()
            ask_role = str(raw.get("ask_role") or "").strip()
            priority = str(raw.get("priority") or "").strip()
            if not field or not why or not ask_role or priority not in {"H", "M", "L"}:
                skipped += 1
                continue
            seen = _src_ids_from_citations(raw.get("citations") or [])
            # Allow explorers to pass open_item; else leave placeholder OI derived later
            open_item = str(raw.get("open_item") or "").strip()
            oi_from_why = re.findall(r"\bOI-\d{3,}\b", why)
            if not open_item and oi_from_why:
                open_item = oi_from_why[0]
            if not open_item or open_item == "OI-000":
                # Schema requires a real open_item; skip until gaps.py --register / explorer supplies one.
                skipped += 1
                continue

            if field in by_field:
                eg = by_field[field]
                for s in seen:
                    if s not in eg.get("seen_in_sources", []):
                        eg.setdefault("seen_in_sources", []).append(s)
                continue

            max_num += 1
            gap = {
                "id": f"GAP-{max_num:03d}",
                "field": field,
                "why": why,
                "ask_role": ask_role,
                "priority": priority,
                "seen_in_sources": seen,
                "open_item": open_item,
            }
            q = raw.get("question")
            if isinstance(q, str) and q.strip():
                gap["question"] = q.strip()
            if list(validator.iter_errors(gap)):
                # OI-000 may fail if pattern requires 3+ digits — OI-000 is 3 digits, OK.
                # If still invalid (e.g. empty seen_in_sources is allowed as []), skip.
                # Relax: if open_item OI-000 is undesirable, still accept for merge then fix.
                errs = list(validator.iter_errors(gap))
                if errs:
                    max_num -= 1
                    skipped += 1
                    continue
            by_field[field] = gap
            ordered.append(gap)

    return ordered, skipped


def collect_closures(in_dir: Path) -> list[dict]:
    """Gather answer closures from explorer outputs (last write wins per open_item)."""
    by_oi: dict[str, dict] = {}
    for f in _iter_explorer_files(in_dir):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        for raw in payload.get("closures") or []:
            if not isinstance(raw, dict):
                continue
            oi = str(raw.get("open_item") or "").strip()
            status = str(raw.get("status") or "").strip().lower()
            why = str(raw.get("why") or "").strip()
            if not oi or status not in CLOSURE_STATUS_MAP:
                continue
            by_oi[oi] = {"open_item": oi, "status": status, "why": why}
    return list(by_oi.values())


def apply_closures_to_register(
    repo: Path,
    closures: list[dict],
    *,
    project: str | None = None,
) -> int:
    """Update open-items Status by column header. Scope to one project when given."""
    updated = 0
    by_oi = {c["open_item"]: c for c in closures}
    if not by_oi:
        return 0
    regs = grlib.register_files(repo)
    if project:
        regs = [r for r in regs if project in r.parts]
    for reg in regs:
        text = reg.read_text(encoding="utf-8")
        lines = text.splitlines()
        # Find header row under ## Register to locate Status column
        status_idx = None
        header_seen = False
        changed = False
        for i, ln in enumerate(lines):
            if not ln.strip().startswith("|"):
                continue
            cells = grlib.split_row(ln)
            if not cells:
                continue
            cols_l = [c.lower() for c in cells]
            if cols_l and cols_l[0] == "id" and "status" in cols_l:
                status_idx = cols_l.index("status")
                header_seen = True
                continue
            if not header_seen or status_idx is None:
                continue
            if re.match(r"^:?-{3,}", cells[0]):
                continue
            if not re.fullmatch(r"OI-\d{3,}", cells[0].strip()):
                continue
            oi = cells[0].strip()
            if oi not in by_oi or status_idx >= len(cells):
                continue
            new_status = CLOSURE_STATUS_MAP[by_oi[oi]["status"]]
            if cells[status_idx] == new_status:
                continue
            cells[status_idx] = new_status
            lines[i] = "| " + " | ".join(cells) + " |"
            changed = True
            updated += 1
        if changed:
            reg.write_text("\n".join(lines) + ("\n" if text.endswith("\n") else ""), encoding="utf-8", newline="\n")
    return updated


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Merge explorer JSON outputs into ledger claims/gaps/closures.")
    ap.add_argument("--in", dest="in_dir", type=Path, required=True, help="Directory (or file) of explorer JSON outputs")
    ap.add_argument("--out", type=Path, help="Output claims.jsonl path")
    ap.add_argument("--existing", type=Path, help="Existing claims.jsonl to preserve CLM ids")
    ap.add_argument("--gaps-out", type=Path, help="Output gaps.jsonl path (explorer gaps completed to schema)")
    ap.add_argument("--existing-gaps", type=Path, help="Existing gaps.jsonl to preserve GAP ids")
    ap.add_argument("--closures-out", type=Path, help="Output closures.jsonl path")
    ap.add_argument("--apply-closures", action="store_true", help="Apply closures to open-items register Status")
    ap.add_argument("--repo", type=Path, help="Golden repo root (required with --apply-closures)")
    ap.add_argument("--project", help="Limit closure application to this project slug")
    args = ap.parse_args(argv)

    if not args.out and not args.gaps_out and not args.closures_out and not args.apply_closures:
        ap.error("provide --out and/or --gaps-out and/or --closures-out / --apply-closures")

    if args.out:
        claims, skipped = merge_explorer_outputs(args.in_dir, existing_path=args.existing)
        write_jsonl(args.out, claims)
        print(f"wrote {len(claims)} claims ({skipped} skipped) -> {args.out}")

    if args.gaps_out:
        gaps, skipped_g = merge_explorer_gaps(args.in_dir, existing_path=args.existing_gaps)
        # Never persist OI-000 placeholders
        gaps = [g for g in gaps if g.get("open_item") and g["open_item"] != "OI-000"]
        write_jsonl(args.gaps_out, gaps)
        print(f"wrote {len(gaps)} gaps ({skipped_g} skipped) -> {args.gaps_out}")

    closures = collect_closures(args.in_dir) if (args.closures_out or args.apply_closures) else []
    if args.closures_out:
        write_jsonl(args.closures_out, closures)
        print(f"wrote {len(closures)} closures -> {args.closures_out}")

    if args.apply_closures:
        if not args.repo:
            ap.error("--apply-closures requires --repo")
        if not args.project:
            ap.error("--apply-closures requires --project (OI ids are per-project)")
        n = apply_closures_to_register(args.repo, closures, project=args.project)
        print(f"applied {n} closures to open-items register(s)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
