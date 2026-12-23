"""Deterministic pairwise conflict detection (P3-8).

    python conflicts.py --claims ledger/claims.jsonl [--out ledger/conflict-candidates.jsonl]
         [--apply] [--min-overlap N]

Finds high-confidence claim pairs that cannot both be true. Writes candidates for
`gr-conflict-finder`. Does NOT reconcile.

`--apply` writes `conflicts_with` only for pairs that are not escalate-only noise;
prefer leaving apply to the conflict-finder after confirmation (see `/gr-gaps`).

No model calls. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Standalone counts / windows — ignore digits inside IDs (CTRL-RI-001, US-A1-1, OI-004, SC-011).
ID_TOKEN_RE = re.compile(
    r"\b(?:CTRL|US|UC|UCAT|UAT|E|EPIC|REQ|BR|RULE|OI|SC|C|CLM|GAP|Q-[A-Z]+|OD|ADR|ASM|DEP|DT|CAP)"
    r"[-_][A-Z0-9]+(?:[-_][A-Z0-9]+)*\b",
    re.I,
)
NUMBER_RE = re.compile(r"\b(\d{1,4})\b")
UNIT_RE = re.compile(
    r"\b(days?|epics?|exists|extend|build|minutes?|hours?|percent|%|ms|seconds?|"
    r"personas?|waves?|cores?|layers?|stories|story)\b",
    re.I,
)
SCOPE_OUT = re.compile(r"\b(out of scope|explicitly out of scope|not in scope)\b", re.I)
SCOPE_IN = re.compile(r"\b(in scope|within scope|is in scope)\b", re.I)
OPEN_SIDE = re.compile(
    r"\b(unresolved|still open|remains open|needs a decision|is open|not (?:yet )?written|"
    r"overstates|may move outside|is enabled)\b",
    re.I,
)
CLOSED_SIDE = re.compile(
    r"\b(resolves|resolved|closes|assigns|full write-ups|includes full|limits|"
    r"keep(?:s)? actions inside|gates|behind legal|has no n5|v1 launch|fast-follow)\b",
    re.I,
)
STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "is", "are", "be", "as", "on", "at",
    "with", "by", "from", "that", "this", "it", "its", "vs", "per", "not", "no", "yes", "can",
    "must", "shall", "any", "all", "each", "every",
}
SYNONYM_CLASHES = [
    ({"household"}, {"financial", "relationship"}),
]


def load_claims(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def strip_ids(text: str) -> str:
    return ID_TOKEN_RE.sub(" ", text)


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", strip_ids(text).lower()) if t not in STOP and len(t) > 1}


def numbers(text: str) -> set[int]:
    cleaned = strip_ids(text)
    return {int(m.group(1)) for m in NUMBER_RE.finditer(cleaned)}


def units(text: str) -> set[str]:
    return {m.group(1).lower() for m in UNIT_RE.finditer(text)}


def pair_conflict(a: dict, b: dict, *, min_overlap: int = 3) -> dict | None:
    if a.get("id") == b.get("id"):
        return None
    ta, tb = str(a.get("text", "")), str(b.get("text", ""))
    sa, sb = tokens(ta), tokens(tb)
    overlap = sa & sb
    if len(overlap) < min_overlap and not (
        ({"household"} & sa and {"financial", "relationship"} <= sb)
        or ({"household"} & sb and {"financial", "relationship"} <= sa)
    ):
        # Synonym clash can fire with smaller overlap
        syn_ok = False
        for left, right in SYNONYM_CLASHES:
            if (left & sa and right <= sb) or (left & sb and right <= sa):
                syn_ok = True
                break
        if not syn_ok:
            return None

    reasons: list[str] = []

    na, nb = numbers(ta), numbers(tb)
    ua, ub = units(ta), units(tb)
    shared_units = ua & ub
    # Number mismatch only when same unit vocabulary and clear disagreeing counts
    if len(overlap) >= min_overlap and shared_units and na and nb and na != nb:
        if not na.issubset(nb) and not nb.issubset(na):
            reasons.append("number-mismatch")

    out_a, in_a = bool(SCOPE_OUT.search(ta)), bool(SCOPE_IN.search(ta))
    out_b, in_b = bool(SCOPE_OUT.search(tb)), bool(SCOPE_IN.search(tb))
    if len(overlap) >= 2 and ((out_a and in_b) or (out_b and in_a)):
        reasons.append("scope-polarity")

    for left, right in SYNONYM_CLASHES:
        if (left & sa and right <= sb) or (left & sb and right <= sa):
            reasons.append("synonym-clash")

    if len(overlap) >= min_overlap and (
        (OPEN_SIDE.search(ta) and CLOSED_SIDE.search(tb))
        or (OPEN_SIDE.search(tb) and CLOSED_SIDE.search(ta))
    ):
        reasons.append("open-vs-resolved")

    if len(overlap) >= 2 and (
        (re.search(r"\boutside\b", ta, re.I) and re.search(r"\binside\b", tb, re.I))
        or (re.search(r"\boutside\b", tb, re.I) and re.search(r"\binside\b", ta, re.I))
    ):
        reasons.append("outside-vs-inside")

    # N5-style: one side asserts label, other asserts absence
    if re.search(r"\bN5\b", ta) and re.search(r"\bno N5\b|\bthere is no N5\b", tb, re.I):
        reasons.append("id-presence")
    if re.search(r"\bN5\b", tb) and re.search(r"\bno N5\b|\bthere is no N5\b", ta, re.I):
        reasons.append("id-presence")

    # Spelling / layer label variants
    if len(overlap) >= 2 and (
        (re.search(r"deterministic workflow", ta, re.I) and re.search(r"orchestration\s*[–-]\s*deterministic", tb, re.I))
        or (re.search(r"deterministic workflow", tb, re.I) and re.search(r"orchestration\s*[–-]\s*deterministic", ta, re.I))
        or (re.search(r"long-running process", ta, re.I) and re.search(r"orchestration\s*[–-]\s*long-running", tb, re.I))
        or (re.search(r"long-running process", tb, re.I) and re.search(r"orchestration\s*[–-]\s*long-running", ta, re.I))
    ):
        reasons.append("label-spelling")

    if not reasons:
        return None

    escalate = False
    if "legal" in sa or "legal" in sb or "regulatory" in sa or "regulatory" in sb:
        escalate = True
    sources_a = {c.split(":")[0] for c in a.get("citations") or [] if isinstance(c, str)}
    sources_b = {c.split(":")[0] for c in b.get("citations") or [] if isinstance(c, str)}
    if len(sources_a | sources_b) > 2:
        escalate = True

    return {
        "claim_a": a.get("id"),
        "claim_b": b.get("id"),
        "reasons": reasons,
        "overlap_tokens": sorted(overlap)[:12],
        "escalate": "opus" if escalate else None,
        "text_a": ta,
        "text_b": tb,
        "confirmed": False,
    }


def find_conflicts(claims: list[dict], *, min_overlap: int = 3) -> list[dict]:
    out = []
    for i in range(len(claims)):
        for j in range(i + 1, len(claims)):
            hit = pair_conflict(claims[i], claims[j], min_overlap=min_overlap)
            if hit:
                out.append(hit)
    return out


def apply_conflicts_with(claims: list[dict], pairs: list[dict], *, only_confirmed: bool = True) -> list[dict]:
    by_id = {c["id"]: c for c in claims if c.get("id")}
    for p in pairs:
        if only_confirmed and not p.get("confirmed"):
            continue
        a, b = p["claim_a"], p["claim_b"]
        if a not in by_id or b not in by_id:
            continue
        for x, y in ((a, b), (b, a)):
            cur = list(by_id[x].get("conflicts_with") or [])
            if y not in cur:
                cur.append(y)
            by_id[x]["conflicts_with"] = sorted(cur)
    return claims


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--claims", type=Path, required=True)
    ap.add_argument("--out", type=Path, help="Write conflict-candidates.jsonl")
    ap.add_argument(
        "--apply",
        action="store_true",
        help="Write conflicts_with for confirmed pairs only (default: none are confirmed)",
    )
    ap.add_argument("--min-overlap", type=int, default=3)
    args = ap.parse_args(argv)

    claims = load_claims(args.claims)
    pairs = find_conflicts(claims, min_overlap=args.min_overlap)
    escalate = [p for p in pairs if p.get("escalate")]
    print(f"{len(pairs)} conflict candidates ({len(escalate)} escalate to Opus)")
    for p in pairs[:50]:
        tag = f" [escalate:{p['escalate']}]" if p.get("escalate") else ""
        print(f"  {p['claim_a']} vs {p['claim_b']}: {','.join(p['reasons'])}{tag}")
    if len(pairs) > 50:
        print(f"  ... {len(pairs) - 50} more")

    if args.out:
        write_jsonl(args.out, pairs)
        print(f"wrote {args.out}")

    if args.apply:
        claims = apply_conflicts_with(claims, pairs, only_confirmed=True)
        write_jsonl(args.claims, claims)
        n = sum(1 for p in pairs if p.get("confirmed"))
        print(f"applied conflicts_with for {n} confirmed pairs (candidates stay unconfirmed until finder marks them)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
