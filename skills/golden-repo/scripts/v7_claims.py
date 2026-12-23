"""V7 ledger-claim grounding (P3-9): check each claim against its citation anchors.

    python v7_claims.py --repo GOLDEN_REPO [--claims ledger/claims.jsonl] [--apply]
         [--out ledger/v7-claims.json]

Resolves `SRC-nnn:path#anchor` to the matching slice text (heading section or table row).
Missing anchors are unsupported (no whole-file fallback). Negation clashes → contradicted.
Conservative support threshold. Synthesis 2% threshold remains with gr-verifier + v7_merge.py.

No model calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import slice as sl  # noqa: E402

CITE_RE = re.compile(r"^(SRC-\d{3,}):([^#]+)#(.+)$")
STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "is", "are", "be", "as", "on", "at",
    "with", "by", "from", "that", "this", "it", "its",
}
NEG = re.compile(r"\b(not|never|no|without|out of scope|explicitly out)\b", re.I)


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def load_claims(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def resolve_register_path(repo: Path, src_id: str) -> Path | None:
    reg = grlib.load_register(repo)
    if not isinstance(reg, list):
        return None
    for e in reg:
        if isinstance(e, dict) and e.get("id") == src_id and e.get("stored_at"):
            p = repo / str(e["stored_at"])
            return p if p.is_file() else None
    return None


def slugify_heading(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s).strip("-")
    return s or "section"


def anchor_text(repo: Path, citation: str) -> str | None:
    """Return text for the citation anchor, or None if file/anchor cannot be resolved."""
    m = CITE_RE.match(citation)
    if not m:
        return None
    src_id, rel, anchor = m.group(1), m.group(2), m.group(3)
    path = repo / rel
    if not path.is_file():
        path = resolve_register_path(repo, src_id) or path
    if not path.is_file():
        return None
    text, err = grlib.read_text(path)
    if text is None:
        return None
    heading_anchor = anchor.split("/", 1)[0]
    row_id = anchor.split("/", 1)[1] if "/" in anchor else None
    slices = sl.slice_markdown(text, source_id=src_id, rel_path=rel)

    # Exact anchor (incl. table row)
    for s in slices:
        if s.get("anchor") == anchor:
            return s.get("text") or ""
    # All slices under the same heading (table rows + prose) — join for heading-only cites
    heading_parts = [
        s.get("text") or ""
        for s in slices
        if s.get("anchor") == heading_anchor
        or s.get("anchor", "").startswith(heading_anchor + "/")
        or slugify_heading(s.get("heading", "")) == heading_anchor
    ]
    if heading_parts:
        return "\n".join(heading_parts)
    if row_id:
        for s in slices:
            if s.get("table_row_id") == row_id:
                return s.get("text") or ""
    # Missing anchor — do NOT fall back to whole file
    return None


def polarity(text: str) -> str:
    return "neg" if NEG.search(text) else "pos"


def verdict_for_claim(repo: Path, claim: dict) -> tuple[str, str]:
    cites = claim.get("citations") or []
    if not cites:
        return "unsupported", "no citations"
    claim_text = str(claim.get("text", ""))
    claim_toks = tokens(claim_text)
    claim_pol = polarity(claim_text)
    best = 0.0
    best_body = ""
    missing = []
    for c in cites:
        if not isinstance(c, str):
            continue
        body = anchor_text(repo, c)
        if body is None:
            missing.append(c)
            continue
        score = jaccard(claim_toks, tokens(body))
        if score > best:
            best = score
            best_body = body
    if missing and best == 0.0:
        return "unsupported", "missing-anchor:" + ",".join(missing[:2])
    if best_body and best >= 0.35:
        # Negation clash on overlapping content → contradicted
        if claim_pol != polarity(best_body) and jaccard(claim_toks, tokens(best_body)) >= 0.35:
            # Require that the shared content is about the same subject
            shared = claim_toks & tokens(best_body)
            if len(shared) >= 3 and (
                ("scope" in claim_toks and "scope" in tokens(best_body))
                or ("out" in claim_text.lower() or "in scope" in claim_text.lower())
            ):
                return "contradicted", f"negation-clash jaccard={best:.2f}"
        # Soft contains without relying on whole-file
        ct = re.sub(r"\s+", " ", claim_text.strip().lower())
        bt = re.sub(r"\s+", " ", best_body.strip().lower())
        if ct in bt or best >= 0.45:
            # Reject support when claim asserts in-scope and body says out-of-scope (or reverse)
            if re.search(r"\bout of scope\b", bt) and re.search(r"\bin scope\b", ct) and not re.search(r"\bout of scope\b", ct):
                return "contradicted", "scope-polarity"
            if re.search(r"\bout of scope\b", ct) and re.search(r"\bin scope\b", bt) and not re.search(r"\bout of scope\b", bt):
                return "contradicted", "scope-polarity"
            return "supported", f"jaccard={best:.2f}"
    return "unsupported", f"jaccard={best:.2f}"


def run(repo: Path, claims_path: Path, apply: bool, out: Path | None) -> dict:
    claims = load_claims(claims_path)
    rows = []
    counts = {"supported": 0, "unsupported": 0, "contradicted": 0}
    for c in claims:
        verdict, reason = verdict_for_claim(repo, c)
        c["verdict"] = verdict
        counts[verdict] = counts.get(verdict, 0) + 1
        rows.append({"id": c.get("id"), "verdict": verdict, "reason": reason, "citations": c.get("citations")})
    if apply:
        write_jsonl(claims_path, claims)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"summary": counts, "claims": rows}, indent=2) + "\n", encoding="utf-8")
    return {"summary": counts, "n": len(claims)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--claims", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    claims_path = args.claims or (repo / "ledger" / "claims.jsonl")
    if not claims_path.is_file():
        print(f"v7_claims: missing {claims_path}", file=sys.stderr)
        return 1
    print(json.dumps(run(repo, claims_path, args.apply, args.out), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
