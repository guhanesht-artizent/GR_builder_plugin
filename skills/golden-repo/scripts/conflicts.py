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
# Any upper-case ticket/row id (AC-45, DC-29, R-02, APIAHJ-T14-R003), issue refs (C#1738, PWA#1065),
# dates and clock times: their digits are not quantities.
GENERIC_ID_RE = re.compile(r"\b[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]+)*-\d+[A-Z0-9-]*\b|\b[A-Z][A-Za-z]*#\d+\b")
DATE_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?\b|\b\d{1,2}:\d{2}\b|"
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b(?:\s+\d{4})?|"
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?\b|"
    r"\b(?:19|20)\d{2}\b|\b(?:week|wk|sprint|phase|wave|v)\s*\d+(?:\.\d+)*\b",
    re.I,
)
NUMBER_RE = re.compile(r"\b(\d{1,4})\b")
# number immediately followed (up to two words) by its unit: "5 days", "20 business days", "30%"
QUANTITY_RE = re.compile(
    r"\b(\d{1,4}(?:\.\d+)?)-?\s*(?:[a-z-]+\s+){0,2}?(days?|epics?|minutes?|hours?|percent|%|ms|seconds?|"
    r"personas?|waves?|cores?|layers?|stories|story|weeks?|months?|users?|hotfix(?:es)?|bugs?)\b",
    re.I,
)
LABEL_RE = re.compile(r"\b([a-z]+::[a-z][\w-]*)|\blabel(?:led|ed)?\s+(?:as\s+)?['\"‘“]([^'\"’”]{2,40})['\"’”]|"
                      r"\bwith\s+an?\s+['\"‘“]([^'\"’”]{2,40})['\"’”]\s+label", re.I)
DEFINITION_RE = re.compile(
    r"(?:^|[.;:]\s+|['\"‘“])([A-Za-z][A-Za-z ]{2,30}?)['\"’”]?\s+(?:metric\s+)?"
    r"(?:=|is defined as|is calculated as|is measured as|metric is|is the (?:share|number|count|ratio|percentage) of)\s+([^;]{8,})",
)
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
    return DATE_RE.sub(" ", GENERIC_ID_RE.sub(" ", ID_TOKEN_RE.sub(" ", text)))


def quantities(text: str) -> dict[str, set[str]]:
    """unit -> numbers attached to it (ids and dates removed first)."""
    out: dict[str, set[str]] = {}
    for m in QUANTITY_RE.finditer(strip_ids(text)):
        u = m.group(2).lower().rstrip("s").replace("percent", "%")
        out.setdefault(u, set()).add(m.group(1))
    return out


def labels(text: str) -> set[str]:
    out = set()
    for m in LABEL_RE.finditer(text):
        raw = next(g for g in m.groups() if g)
        core = re.sub(r"[^a-z0-9]", "", raw.lower())
        core = core[4:] if core.startswith("type") and len(core) > 4 else core
        out.add(core)
    return out


SUBJECT_LABEL_RES = [
    # hotfix (label "type::bugfix-regression")
    re.compile(r"\b([A-Za-z]+)\s*\(\s*label\s+['\"‘“]([^'\"’”]{2,40})['\"’”]\s*\)", re.I),
    # 'hotfix' is the count of stories having label "type::hotfix" / Metric "Hotfix" is the count of Stories with label ...
    re.compile(r"['\"‘“]([A-Za-z]+)['\"’”]\s+is\s+the\s+(?:count|number)\s+of\s+\w+\s+(?:having|with)\s+(?:the\s+)?label\s+"
               r"['\"‘“]([^'\"’”]{2,40})['\"’”]", re.I),
    # hotfixes are ... labelled 'type hotfix'
    re.compile(r"\b([A-Za-z]+?)(?:es|s)?\s+are\s+(?:[a-z ]{0,40}?\s)?label(?:l)?ed\s+['\"‘“]([^'\"’”]{2,40})['\"’”]", re.I),
]


GENERIC_SUBJECTS = {"story", "stori", "issue", "item", "ticket", "task", "record", "row", "closed", "open", "all", "with"}


def _label_core(raw: str) -> str:
    core = re.sub(r"[^a-z0-9]", "", raw.lower())
    return core[4:] if core.startswith("type") and len(core) > 4 else core


def subject_labels(text: str) -> dict[str, set[str]]:
    """subject word (singular, lower) -> label cores the claim gives it."""
    out: dict[str, set[str]] = {}
    for rx in SUBJECT_LABEL_RES:
        for m in rx.finditer(text):
            subj = m.group(1).lower()
            subj = re.sub(r"(es|s)$", "", subj) if len(subj) > 4 and subj not in ("status",) else subj
            if subj in GENERIC_SUBJECTS:
                continue
            out.setdefault(subj, set()).add(_label_core(m.group(2)))
    return out


def definitions(text: str) -> dict[str, set[str]]:
    """defined term -> tokens of its definition."""
    out = {}
    for m in DEFINITION_RE.finditer(text):
        term = m.group(1).strip().lower().split()[-1]
        if term in STOP or len(term) < 4:
            continue
        out[term] = tokens(m.group(2)) - {term}
    return out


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

    # Number mismatch only when the same unit carries disagreeing numbers in both claims
    qa, qb = quantities(ta), quantities(tb)
    if len(overlap) >= min_overlap:
        for u in qa.keys() & qb.keys():
            if qa[u] and qb[u] and not (qa[u] <= qb[u] or qb[u] <= qa[u]):
                reasons.append("number-mismatch")
                break

    # Definition clash: same label family named two ways (type::bugfix vs 'bug fix-regression'),
    # or the same term defined with different formulas (capacity = ... vs capacity is defect density ...)
    sla, slb = subject_labels(ta), subject_labels(tb)
    for subj in sla.keys() & slb.keys():
        if not (sla[subj] & slb[subj]):
            reasons.append("definition-clash")
            break
    src_a = {str(c).split("@")[0].split(":")[0] for c in a.get("citations") or []}
    src_b = {str(c).split("@")[0].split(":")[0] for c in b.get("citations") or []}
    if "definition-clash" not in reasons and src_a and src_b and not (src_a & src_b):
        da, db = definitions(ta), definitions(tb)
        for term in da.keys() & db.keys():
            x, y = da[term], db[term]
            if x and y and len(x & y) / len(x | y) < 0.2:
                reasons.append("definition-clash")
                break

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
