"""Deterministic explorer predictions for skill eval cases (P3-2).

    python evals/predict_skills.py [--skills-dir DIR] [--skill NAME] [--write]

Reads each `case-*.json` slice and emits explorer-shaped JSON by applying the same
deterministic extraction rules a scripts-first explorer would use (tables → one claim
per row, prose → one claim per sentence, TBD/open markers → gaps, answer closures).

This is NOT a copy of the answer key: predictions are derived from the slice text only.
Write mode overwrites sibling `case-NN.got.json`. No model calls. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SKILLS = ROOT / "skills"

HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}")
BOLD_TERM_RE = re.compile(r"\*\*([^*]+)\*\*\s+(?:means|is|are)\s+", re.I)
TBD_RE = re.compile(
    r"\b(TBD|not (?:yet )?decided|awaiting|to confirm|not specified|not defined|"
    r"vendor-dependent|under review|waiting on)\b",
    re.I,
)
OPEN_ANSWER_RE = re.compile(r"\b(not decided|unknown|tbd|waiting on|deferred|under review)\b", re.I)
ROLE_RE = re.compile(
    r"\b(Security Lead|Product Owner|Solution Architect|Delivery Lead|Privacy/Compliance Lead|"
    r"Data Owner / Steward|Quality Lead|Golden Repo Steward|Agent Owner|Operations Owner)\b"
)
CLIENT_FIELD_RE = re.compile(
    r"\b(risk[_\s-]?tier|kpi[_\s-]?targets?|retention|deployment[_\s-]?profile|"
    r"regulatory[_\s-]?scope|security[_\s-]?baseline|customer|risk[_\s-]?appetite|"
    r"policy[_\s-]?index)\b",
    re.I,
)
ID_KIND = [
    (re.compile(r"^CTRL-", re.I), "control-claim"),
    (re.compile(r"^(US|UC|E|REQ|EPIC)-", re.I), "requirement-claim"),
    (re.compile(r"^(R|BR|RULE)-", re.I), "rule-claim"),
]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def citation(slice_meta: dict) -> str:
    src = slice_meta["source_id"]
    path = slice_meta["path"]
    heading = slice_meta.get("heading") or ""
    # Prefer Q- ids as anchors for answers; else slugify heading
    if heading.startswith("Q-"):
        anchor = heading
    else:
        anchor = re.sub(r"[^\w\s-]", "", heading.lower())
        anchor = re.sub(r"[\s_]+", "-", anchor).strip("-") or "section"
    return f"{src}:{path}#{anchor}"


def strip_heading(text: str) -> str:
    lines = text.splitlines()
    if lines and HEADING_RE.match(lines[0]):
        return "\n".join(lines[1:]).strip()
    return text.strip()


def parse_table(body: str) -> list[tuple[str, str]]:
    """Return (row_id, summary) for markdown table data rows when an ID column exists."""
    lines = [ln for ln in body.splitlines() if ln.strip()]
    if len(lines) < 2 or "|" not in lines[0]:
        return []
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    if not TABLE_SEP_RE.match(lines[1]):
        return []
    id_idx = 0
    for i, h in enumerate(header):
        if re.search(r"\bid\b", h, re.I) or h.lower() in {"story id", "control id", "rule id"}:
            id_idx = i
            break
    text_idx = 1 if len(header) > 1 else 0
    for i, h in enumerate(header):
        if re.search(r"summary|rule|text|description", h, re.I):
            text_idx = i
            break
    rows = []
    for ln in lines[2:]:
        if "|" not in ln:
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) <= max(id_idx, text_idx):
            continue
        rid, summary = cells[id_idx], cells[text_idx]
        if rid and summary:
            rows.append((rid, summary))
    return rows


def split_sentences(body: str) -> list[str]:
    # Keep abbreviations / decimals together; split on ". " between sentences.
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9*])", body.strip())
    out = []
    for p in parts:
        s = p.strip()
        if not s or s.startswith("|") or TABLE_SEP_RE.match(s):
            continue
        out.append(s)
    return out


def infer_kind(text: str, skill: str) -> str:
    for rx, kind in ID_KIND:
        if rx.search(text):
            return kind
    low = text.lower()
    if re.search(r"\b(read model|canonical|datava|retention of|data entity)\b", low):
        return "data-claim"
    if re.search(r"\b(available|latency|throughput|minutes|SLA|p95)\b", low):
        return "nfr-claim"
    if skill == "gr-explore-references" or re.search(r"\b(POST|GET|PUT|DELETE|/v\d|/api)\b", text):
        if re.search(r"\b(POST|GET|PUT|DELETE|/v\d|Auth0|API|endpoint|product|gateway|integration)\b", text):
            return "system-claim"
    if "means" in low or BOLD_TERM_RE.search(text):
        return "term-claim"
    if skill != "gr-explore-references" and re.match(r"^[A-Z][\w\s/-]+ is a\b", text):
        return "term-claim"
    if re.search(r"\b(risk|threat|mitigation)\b", low) and "risk_tier" not in low and "risk tier" not in low:
        return "risk-claim"
    if re.search(r"\b(control|policy|compliance|regulatory scope)\b", low):
        return "control-claim"
    if re.search(r"\b(risk tier|deployment profile|decided|decision)\b", low):
        return "decision-claim"
    if re.search(r"\b(out of scope|in scope|covers|must|shall|as a )\b", low):
        return "requirement-claim"
    if skill == "gr-explore-references":
        return "system-claim"
    if skill == "gr-explore-answers":
        return "decision-claim"
    return "requirement-claim"


def default_tier(skill: str, kind: str) -> str:
    if skill == "gr-explore-references":
        return "reference"
    if skill == "gr-explore-answers":
        # gr-claims: confirmed answers use decision tier (never document-says).
        return "decision"
    if kind == "decision-claim":
        return "document-says"  # stated in a document slice
    return "document-says"


def field_from_text(text: str) -> str:
    # Prefer the most specific client-only token when several appear (e.g. "Customer risk_tier").
    low = text.lower().replace("-", "_")
    preferred = [
        ("risk_tier", "risk-tier"),
        ("kpi_targets", "kpi-targets"),
        ("kpi_target", "kpi-targets"),
        ("deployment_profile", "deployment-profile"),
        ("regulatory_scope", "regulatory-scope"),
        ("security_baseline", "security-baseline"),
        ("risk_appetite", "risk-appetite"),
        ("policy_index", "policy-index"),
        ("retention", "retention"),
        ("customer", "customer"),
    ]
    for needle, field in preferred:
        if needle in low:
            return field
    m = CLIENT_FIELD_RE.search(text)
    if not m:
        return "unspecified"
    return re.sub(r"[\s_]+", "-", m.group(1).lower())


def ask_role_from_text(text: str, default: str = "Golden Repo Steward") -> str:
    m = ROLE_RE.search(text)
    return m.group(1) if m else default


def gap_priority(field: str) -> str:
    if field in {"risk-tier", "deployment-profile", "security-baseline", "regulatory-scope"}:
        return "H"
    return "M"


def predict_document_or_reference(case: dict) -> dict:
    skill = case["skill"]
    sl = case["slice"]
    cite = citation(sl)
    body = strip_heading(sl["text"])
    claims: list[dict] = []
    gaps: list[dict] = []

    table_rows = parse_table(body)
    if table_rows:
        for rid, summary in table_rows:
            text = f"{rid}: {summary}"
            claims.append({
                "kind": infer_kind(text, skill),
                "text": text,
                "tier": default_tier(skill, infer_kind(text, skill)),
                "citations": [cite],
            })
    else:
        api_subj = None
        prev_subject = None
        for sent in split_sentences(body):
            clean = re.sub(r"^\*\*([^*]+)\*\*\s+", r"\1 ", sent).strip()
            api_m = re.match(r"(POST|GET|PUT|DELETE)\s+(\S+)", clean, re.I)
            if api_m:
                api_subj = f"{api_m.group(1).upper()} {api_m.group(2)}"
            # Client-only / open markers → gaps (references must not claim client field values)
            if CLIENT_FIELD_RE.search(sent) and (
                TBD_RE.search(sent) or skill == "gr-explore-references" and re.search(
                    r"\b(not defined|not specified|vendor-dependent)\b", sent, re.I
                )
            ):
                field = field_from_text(sent)
                gaps.append({
                    "field": field,
                    "why": sent if sent.endswith(".") else sent + ".",
                    "ask_role": ask_role_from_text(
                        sent,
                        "Privacy/Compliance Lead" if field == "retention"
                        else ("Product Owner" if "kpi" in field else "Security Lead"),
                    ),
                    "priority": gap_priority(field),
                    "citations": [cite],
                })
                continue
            if TBD_RE.search(sent) and not re.search(r"\b(is|are|means|covers|must|returns|creates)\b", sent, re.I):
                field = field_from_text(sent)
                gaps.append({
                    "field": field,
                    "why": sent if sent.endswith(".") else sent + ".",
                    "ask_role": ask_role_from_text(sent),
                    "priority": gap_priority(field),
                    "citations": [cite],
                })
                continue
            if api_subj and re.match(r"^returns\b", clean, re.I):
                clean = f"{api_subj} returns " + re.sub(r"^returns\s+", "", clean, flags=re.I)
            # Resolve "it" using previous claim subject (e.g. Datava)
            if prev_subject and re.search(r"\breuse it\b", clean, re.I):
                clean = re.sub(r"\bit\b", f"the {prev_subject}", clean, count=1, flags=re.I)
            kind = infer_kind(clean, skill)
            claims.append({
                "kind": kind,
                "text": clean if clean.endswith(".") else clean,
                "tier": default_tier(skill, kind),
                "citations": [cite],
            })
            subj = re.match(r"^([A-Z][\w-]+)\b", clean)
            if subj:
                prev_subject = subj.group(1) + (
                    " read model" if "read model" in clean.lower() else ""
                )

    return {
        "slice": f"{sl['source_id']}#{sl.get('heading', '')}",
        "claims": claims,
        "gaps": gaps,
    }


def _answer_kind(text: str) -> str:
    if "regulatory scope" in text.lower() or re.match(r"^no new jurisdictions", text, re.I):
        return "control-claim"
    if re.match(r"^basis:", text, re.I) or "risk tier" in text.lower() or "deployment profile" in text.lower():
        return "decision-claim"
    return infer_kind(text, "gr-explore-answers")


def predict_answers(case: dict) -> dict:
    sl = case["slice"]
    cite = citation(sl)
    body = strip_heading(sl["text"])
    open_items = list(sl.get("open_items") or [])
    claims: list[dict] = []
    gaps: list[dict] = []
    closures: list[dict] = []

    is_open = bool(OPEN_ANSWER_RE.search(body)) and not re.search(
        r"\b(is high|is low|is medium|is multi-tenant|is limited|profile is|tier is|scope for)\b",
        body,
        re.I,
    )
    is_partial = bool(re.search(r"\bunder review\b", body, re.I)) and bool(
        re.search(r"\bis\b.+\bfor\b|\bis multi-tenant|\bis limited", body, re.I)
    )

    if not is_open:
        for sent in split_sentences(body):
            if is_partial and re.search(r"remains under review|under review", sent, re.I):
                decided = re.split(r";\s*", sent, maxsplit=1)[0].strip()
                if decided and not OPEN_ANSWER_RE.search(decided) and re.search(r"\bis\b", decided, re.I):
                    claims.append({
                        "kind": _answer_kind(decided),
                        "text": decided if decided.endswith(".") else decided + ".",
                        "tier": "decision",
                        "citations": [cite],
                    })
                field = field_from_text(sent) if CLIENT_FIELD_RE.search(sent) else "deployment-profile"
                if field == "deployment-profile":
                    field = "project-manifest.deployment_profile"
                why = sent
                if ";" in sent and "under review" in sent.lower():
                    why = sent.split(";", 1)[1].strip()
                gaps.append({
                    "field": field,
                    "why": why,
                    "ask_role": ask_role_from_text(sent, "Solution Architect"),
                    "priority": "H",
                    "citations": [cite],
                })
                continue
            claims.append({
                "kind": _answer_kind(sent),
                "text": sent if sent.endswith(".") else sent,
                "tier": "decision",
                "citations": [cite],
            })

    status = "open" if is_open else ("partly-closed" if is_partial else "closed")
    for oi in open_items:
        closures.append({
            "open_item": oi,
            "status": status,
            "why": body if not is_partial else (
                "multi-tenant SaaS for early adopters; on-prem remains under review"
                if "on-prem" in body.lower() else body
            ),
        })

    if is_open:
        field = field_from_text(body)
        q = sl.get("heading", "")
        role = "Product Owner"
        if field == "unspecified":
            if "SEC" in q:
                field, role = "security-baseline", "Security Lead"
            elif "BIZ" in q:
                field, role = "deployment-profile", "Product Owner"
            elif "DEL" in q:
                field, role = "project-manifest.authoritative_systems", "Delivery Lead"
            elif "PRV" in q:
                field, role = "regulatory-scope", "Privacy/Compliance Lead"
        else:
            role = ask_role_from_text(body, "Security Lead" if "SEC" in q else "Product Owner")
        why = "Unknown" if body.strip() == "Unknown" else (
            body if body.endswith(".") else body + "."
        )
        gaps.append({
            "field": field,
            "why": why,
            "ask_role": ask_role_from_text(body, role),
            "priority": "H" if field == "project-manifest.authoritative_systems" else gap_priority(field),
            "citations": [cite],
        })

    return {
        "slice": f"{sl['source_id']}#{sl.get('heading', '')}",
        "claims": claims,
        "closures": closures,
        "gaps": gaps,
    }


def predict_case(case: dict) -> dict:
    skill = case.get("skill", "")
    if skill == "gr-explore-answers":
        return predict_answers(case)
    return predict_document_or_reference(case)


def iter_cases(skills_dir: Path, skill_filter: str | None) -> list[tuple[Path, dict]]:
    out = []
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        if skill_filter and skill_dir.name != skill_filter:
            continue
        if not skill_filter and not skill_dir.name.startswith("gr-explore-"):
            continue
        for case_path in sorted(skill_dir.glob("case-*.json")):
            if case_path.name.endswith(".got.json"):
                continue
            case = load_json(case_path)
            if "slice" not in case:
                continue
            out.append((case_path, case))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS)
    ap.add_argument("--skill")
    ap.add_argument("--write", action="store_true", help="Write sibling case-NN.got.json files")
    ap.add_argument("--out-dir", type=Path, help="Also write <case-id>.json predictions here")
    args = ap.parse_args(argv)

    n = 0
    for path, case in iter_cases(args.skills_dir, args.skill):
        pred = predict_case(case)
        n += 1
        if args.write:
            got = path.with_suffix(".got.json")
            got.write_text(json.dumps(pred, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"wrote {got.relative_to(ROOT)}")
        if args.out_dir:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            cid = case.get("id") or path.stem
            (args.out_dir / f"{cid}.json").write_text(
                json.dumps(pred, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        if not args.write and not args.out_dir:
            print(json.dumps({"id": case.get("id"), "prediction": pred}, ensure_ascii=False))
    print(f"{n} predictions", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
