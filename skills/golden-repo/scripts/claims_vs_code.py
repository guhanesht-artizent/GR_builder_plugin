"""Assemble products/<slug>/evidence/claims-vs-code.md from code-explorer verdicts.

    python claims_vs_code.py --repo GOLDEN --product SLUG
           [--verdicts PATH|DIR] [--claims ledger/claims.jsonl]
           [--commit 40HEX] [--source-id SRC-NNN]

Verdicts come from explorer JSON files (each may contain `code_verdicts` or a list of
`{claim_id|text, code_verdict, evidence, citations}`) or from `code_verdict` fields already
on ledger claims.

Status vocabulary (SPEC / sample): verified | contradicted | partly | not-determinable
(aliases: partially verified → partly, not determinable → not-determinable).

Deterministic. No model calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

STATUS_ALIASES = {
    "verified": "verified",
    "contradicted": "contradicted",
    "partly": "partly",
    "partially": "partly",
    "partially verified": "partly",
    "partially-verified": "partly",
    "not-determinable": "not-determinable",
    "not determinable": "not-determinable",
    "not_determinable": "not-determinable",
}
STATUS_LABEL = {
    "verified": "Verified",
    "partly": "Partially verified",
    "contradicted": "Contradicted",
    "not-determinable": "Not determinable",
}
CLM_RE = re.compile(r"^CLM-\d+$")


class ClaimsVsCodeError(ValueError):
    pass


def normalize_status(raw: str | None) -> str | None:
    if raw is None:
        return None
    key = re.sub(r"\s+", " ", str(raw).strip().lower())
    return STATUS_ALIASES.get(key)


def load_claims(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def _iter_verdict_files(path: Path) -> list[Path]:
    if path.is_dir():
        return sorted(path.glob("*.json"))
    if path.is_file():
        return [path]
    return []


def load_verdicts(path: Path) -> list[dict]:
    """Flatten explorer / verdict JSON into rows with claim_id, text, code_verdict, evidence, citations."""
    rows: list[dict] = []
    for fp in _iter_verdict_files(path):
        data = json.loads(fp.read_text(encoding="utf-8"))
        items = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            if "code_verdicts" in data:
                items = data["code_verdicts"]
            elif "verdicts" in data:
                items = data["verdicts"]
            elif "code_verdict" in data or "claim_id" in data:
                items = [data]
        for it in items:
            if not isinstance(it, dict):
                continue
            status = normalize_status(it.get("code_verdict") or it.get("status") or it.get("verdict"))
            if not status:
                continue
            rows.append({
                "claim_id": it.get("claim_id") or it.get("id"),
                "text": it.get("text") or it.get("claim") or "",
                "code_verdict": status,
                "evidence": it.get("evidence") or it.get("what_code_shows") or "",
                "citations": it.get("citations") or [],
                "target": it.get("target"),
            })
    return rows


def merge_from_claims(claims: list[dict]) -> list[dict]:
    rows = []
    for c in claims:
        status = normalize_status(c.get("code_verdict"))
        if not status:
            continue
        if c.get("kind") and c["kind"] != "system-claim":
            # Prefer system-claims; still allow if explicitly coded
            pass
        rows.append({
            "claim_id": c.get("id"),
            "text": c.get("text", ""),
            "code_verdict": status,
            "evidence": c.get("evidence") or "",
            "citations": c.get("citations") or [],
            "target": c.get("target"),
        })
    return rows


def score_accuracy(got: list[dict], expected: list[dict]) -> dict:
    """Compare got verdicts to expected by claim_id (preferred) or normalized text. Returns metrics."""
    by_id = {r["claim_id"]: r for r in got if r.get("claim_id")}
    by_text = {re.sub(r"\s+", " ", r.get("text", "").strip().lower()): r for r in got if r.get("text")}
    matched = 0
    total = len(expected)
    details = []
    for exp in expected:
        key_id = exp.get("claim_id") or exp.get("id")
        g = by_id.get(key_id) if key_id else None
        if g is None and exp.get("text"):
            g = by_text.get(re.sub(r"\s+", " ", exp["text"].strip().lower()))
        exp_s = normalize_status(exp.get("code_verdict") or exp.get("status"))
        got_s = g["code_verdict"] if g else None
        ok = got_s == exp_s and exp_s is not None
        if ok:
            matched += 1
        details.append({"claim_id": key_id, "expected": exp_s, "got": got_s, "ok": ok})
    rate = (matched / total) if total else 1.0
    return {"matched": matched, "total": total, "accuracy": rate, "details": details}


def render_markdown(
    product_id: str,
    product_slug: str,
    rows: list[dict],
    *,
    source_id: str | None = None,
    commit: str | None = None,
    front_matter: dict | None = None,
) -> str:
    tallies = Counter(r["code_verdict"] for r in rows)
    fm = {
        "id": f"{product_slug.upper()[:8]}-EVD-CVC",
        "title": "Claims versus code",
        "artifact_type": "control-evidence-matrix",
        "status": "draft",
        "owner_role": "Golden Repo Steward",
        "approver_roles": ["Golden Repo Steward", "Product Owner", "Solution Architect"],
        "applies_to": [product_id],
        "related_requirements": [],
        "related_controls": [],
        "data_classification": "confidential",
        "effective_date": None,
        "review_due": None,
        "supersedes": [],
        "source_of_truth": "golden-repo",
        "provenance": "derived-from-code",
        "sources": [],
    }
    if front_matter:
        fm.update(front_matter)
    if source_id and commit:
        fm["sources"] = list(fm.get("sources") or []) + [f"{source_id}@{commit}"]
    elif source_id:
        fm["sources"] = list(fm.get("sources") or []) + [source_id]

    lines = ["---", grlib.dump_yaml(fm).rstrip(), "---", ""]
    pin = f" Pinned code `{source_id}@{commit}`." if source_id and commit else ""
    lines.append(
        "> **Draft derived from pinned code inventories and explorer verdicts.**"
        f"{pin} Status values: **verified**, **partially verified**, **contradicted**, "
        "**not determinable**. Code does not overrule a client decision — contradictions are recorded, not reconciled."
    )
    lines.append("")
    lines.append("# Claims versus code")
    lines.append("")
    lines.append("## Tally")
    lines.append("")
    lines.append("| Status | Rows |")
    lines.append("| --- | --- |")
    for key in ("verified", "partly", "contradicted", "not-determinable"):
        lines.append(f"| {STATUS_LABEL[key]} | {tallies.get(key, 0)} |")
    lines.append(f"| **Total** | **{len(rows)}** |")
    lines.append("")
    lines.append("## Claims versus code")
    lines.append("")
    lines.append("| # | Claim | Status | What the code shows | Citations |")
    lines.append("| --- | --- | --- | --- | --- |")
    for i, r in enumerate(rows, 1):
        claim = r.get("text") or r.get("claim_id") or ""
        claim = claim.replace("|", "\\|").replace("\n", " ")
        status = STATUS_LABEL.get(r["code_verdict"], r["code_verdict"])
        evidence = (r.get("evidence") or "").replace("|", "\\|").replace("\n", " ")
        cites = "; ".join(f"`{c}`" for c in (r.get("citations") or [])[:6])
        cid = r.get("claim_id")
        if cid and CLM_RE.match(str(cid)):
            claim = f"`{cid}` {claim}".strip()
        lines.append(f"| {i} | {claim} | {status} | {evidence} | {cites} |")
    lines.append("")
    return "\n".join(lines)


def assemble(
    golden: Path,
    product: str,
    verdicts_path: Path | None = None,
    claims_path: Path | None = None,
    source_id: str | None = None,
    commit: str | None = None,
) -> Path:
    golden = golden.resolve()
    prod_dir = golden / "products" / product
    if not prod_dir.is_dir():
        raise ClaimsVsCodeError(f"product directory missing: products/{product}")
    out = prod_dir / "evidence" / "claims-vs-code.md"
    out.parent.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    if verdicts_path:
        rows.extend(load_verdicts(verdicts_path))
    claims_file = claims_path or (golden / "ledger" / "claims.jsonl")
    if claims_file.is_file():
        # Prefer explicit explorer verdicts; fill from ledger code_verdict when empty
        ledger_rows = merge_from_claims(load_claims(claims_file))
        if not rows:
            rows = ledger_rows
        else:
            have = {r.get("claim_id") for r in rows if r.get("claim_id")}
            for lr in ledger_rows:
                if lr.get("claim_id") and lr["claim_id"] not in have:
                    rows.append(lr)

    # Stable order: claim_id then text
    rows.sort(key=lambda r: (str(r.get("claim_id") or ""), str(r.get("text") or "")))

    manifest = prod_dir / "product-manifest.yaml"
    product_id = product
    if manifest.is_file():
        data = grlib.load_yaml(manifest.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("id"):
            product_id = data["id"]

    if commit and not grlib.SHA40.match(commit):
        raise ClaimsVsCodeError("commit must be the full 40-character lowercase SHA")

    text = render_markdown(product_id, product, rows, source_id=source_id, commit=commit)
    out.write_text(text, encoding="utf-8", newline="\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, help="golden repo root")
    ap.add_argument("--product", required=True, help="product slug")
    ap.add_argument("--verdicts", help="explorer JSON file or directory with code_verdicts")
    ap.add_argument("--claims", help="claims.jsonl (default: ledger/claims.jsonl)")
    ap.add_argument("--source-id", help="SRC- id of the pinned code repo")
    ap.add_argument("--commit", help="full 40-char commit SHA")
    ap.add_argument("--score", help="answer-key JSON to score against; print accuracy and exit 1 if < --min-accuracy")
    ap.add_argument("--min-accuracy", type=float, default=0.90)
    a = ap.parse_args(argv)
    try:
        if a.score:
            expected = json.loads(Path(a.score).read_text(encoding="utf-8"))
            if isinstance(expected, dict) and "verdicts" in expected:
                expected = expected["verdicts"]
            got = []
            if a.verdicts:
                got = load_verdicts(Path(a.verdicts))
            elif a.claims or Path(a.repo, "ledger", "claims.jsonl").is_file():
                got = merge_from_claims(load_claims(Path(a.claims) if a.claims else Path(a.repo) / "ledger" / "claims.jsonl"))
            metrics = score_accuracy(got, expected)
            print(json.dumps({k: metrics[k] for k in ("matched", "total", "accuracy")}, indent=2))
            return 0 if metrics["accuracy"] >= a.min_accuracy else 1

        out = assemble(
            Path(a.repo), a.product,
            Path(a.verdicts) if a.verdicts else None,
            Path(a.claims) if a.claims else None,
            a.source_id, a.commit,
        )
    except (ClaimsVsCodeError, OSError, json.JSONDecodeError, ValueError) as e:
        print(f"claims_vs_code: {e}", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
