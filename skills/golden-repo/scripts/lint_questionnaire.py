"""Lint questionnaire packs against the gaps ledger (RC8).

    python lint_questionnaire.py --repo GOLDEN_REPO [--max-per-role 12]

Block:
  Q1  a question uses a deictic phrase ("this row", "the above", ...) and quotes nothing
  Q2  a gap id appears under more than one question
  Q3  a question lists a gap whose route is not `questionnaire` (delivery-actions / raid)
  Q4  two gaps of the same group are asked in different questions
  Q7  a question's area (Q-<AREA>-) differs from its pack's area (QP-<AREA>-)
Warn:
  Q5  a role's packs hold more than --max-per-role questions
  Q6  a question lists a gap with `answered_by` but does not ask to confirm

Exit 1 on any block. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEICTIC_RE = re.compile(r"\b(this|that|the above|above|said)\s+(row|sheet|table|item|entry|action|line|section)\b|\bas noted\b|\bthe above\b", re.I)
QUOTE_RE = re.compile(r"[\"“'‘].{6,}?[\"”'’]")
QHEAD_RE = re.compile(r"^##\s+(Q-[A-Z]{2,6}-\d{2,})\s*$")
GAP_RE = re.compile(r"\bGAP-\d{3,}\b")
ROLE_RE = re.compile(r'^answered_by_role:\s*"?([^"\n]+)"?\s*$', re.M)
CONFIRM_RE = re.compile(r"\b(confirm|still right|still correct|still true|is that right)\b", re.I)


def parse_pack(text: str) -> list[tuple[str, str, list[str]]]:
    """(question id, question body, gap ids) per `## Q-` section."""
    out, cur, body = [], None, []
    for ln in text.splitlines():
        m = QHEAD_RE.match(ln)
        if m:
            if cur:
                out.append((cur, "\n".join(body), GAP_RE.findall("\n".join(body))))
            cur, body = m.group(1), []
        elif cur:
            body.append(ln)
    if cur:
        out.append((cur, "\n".join(body), GAP_RE.findall("\n".join(body))))
    return out


def lint(repo: Path, max_per_role: int = 12) -> list[dict]:
    gaps = {}
    led = repo / "ledger" / "gaps.jsonl"
    if led.is_file():
        for ln in led.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                g = json.loads(ln)
                gaps[g["id"]] = g
    findings: list[dict] = []
    seen_gap: dict[str, str] = {}
    seen_group: dict[str, str] = {}
    per_role: dict[str, int] = {}
    qdir = repo / "questionnaires"
    for f in sorted(qdir.glob("QP-*.md")) if qdir.is_dir() else []:
        text = f.read_text(encoding="utf-8")
        rm = ROLE_RE.search(text)
        role = rm.group(1).strip() if rm else "?"
        qs = parse_pack(text)
        per_role[role] = per_role.get(role, 0) + len(qs)
        pack_area = f.stem.split("-")[1] if f.stem.count("-") >= 2 else ""
        for qid, body, gids in qs:
            where = f"{f.name}#{qid}"
            if pack_area and qid.split("-")[1] != pack_area:
                findings.append({"rule": "Q7", "severity": "block", "where": where,
                                 "message": f"question area {qid.split('-')[1]} is in a {pack_area} pack"})
            question = body.strip().splitlines()[0] if body.strip() else ""
            if DEICTIC_RE.search(question) and not QUOTE_RE.search(question):
                findings.append({"rule": "Q1", "severity": "block", "where": where,
                                 "message": "question points at 'this row/the above' without quoting it"})
            for gid in gids:
                if gid in seen_gap and seen_gap[gid] != where:
                    findings.append({"rule": "Q2", "severity": "block", "where": where,
                                     "message": f"{gid} is also asked in {seen_gap[gid]}"})
                seen_gap.setdefault(gid, where)
                g = gaps.get(gid, {})
                if g.get("route") and g["route"] != "questionnaire":
                    findings.append({"rule": "Q3", "severity": "block", "where": where,
                                     "message": f"{gid} is routed to {g['route']}, not to the client"})
                grp = g.get("group")
                if grp:
                    if grp in seen_group and seen_group[grp] != where:
                        findings.append({"rule": "Q4", "severity": "block", "where": where,
                                         "message": f"{gid} ({grp}) is split from {seen_group[grp]}; ask the group once"})
                    seen_group.setdefault(grp, where)
                if g.get("answered_by") and not CONFIRM_RE.search(question):
                    findings.append({"rule": "Q6", "severity": "warn", "where": where,
                                     "message": f"{gid} looks answered by {', '.join(g['answered_by'])}; ask to confirm instead"})
    for role, n in sorted(per_role.items()):
        if n > max_per_role:
            findings.append({"rule": "Q5", "severity": "warn", "where": role,
                             "message": f"{n} questions for one role (max {max_per_role}); defer M/L gaps"})
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--max-per-role", type=int, default=12)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    findings = lint(Path(args.repo), args.max_per_role)
    for x in findings:
        print(f"{x['severity'].upper()} {x['rule']} {x['where']}: {x['message']}")
    blocks = sum(x["severity"] == "block" for x in findings)
    print(f"{len(findings)} findings, {blocks} block")
    return 1 if blocks else 0


if __name__ == "__main__":
    sys.exit(main())
