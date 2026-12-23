"""Answers intake (T2.5): lint + register client answers packs, then map each `## Q-` to its open item.

    python answers_intake.py --repo GOLDEN_REPO [--project SLUG] FILE...

1. Runs intake.py on each answers pack: lint, SHA-256, byte-for-byte copy, register in sources.yaml.
   A pack that fails lint is rejected (exit 1) and nothing is registered for it.
2. For each registered answer, finds the issued question pack `questionnaires/<pack>.md`, reads each
   question's `Gaps: GAP-nnn, ...` line, and looks those gaps up in `ledger/gaps.jsonl` to find their
   open items (OI-nnn). Writes one row per question to `ledger/answers-map.jsonl`.

The mapping does not close anything. Whether an answer closes, partly closes or leaves open an item
is the answer explorer's judgment (T3); until then every OI keeps its status. No model calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import intake  # noqa: E402

Q_HEAD_RE = re.compile(r"^##\s+(Q-[A-Z]+-\d{2,})\s*$")
GAPS_LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?Gaps?:\s*(.+)$", re.I)
GAP_RE = re.compile(r"GAP-\d{3,}")


def parse_questions(text: str) -> dict[str, dict]:
    """{question id: {'answer': str, 'gaps': [GAP-...]}} for an answers body or an issued pack."""
    out: dict[str, dict] = {}
    cur = None
    for ln in text.split("\n"):
        m = Q_HEAD_RE.match(ln)
        if m:
            cur = m.group(1)
            out.setdefault(cur, {"answer": "", "gaps": []})
            continue
        if grlib.HEADING_RE.match(ln):  # any other heading ends the question
            cur = None
            continue
        if cur is None:
            continue
        g = GAPS_LINE_RE.match(ln)
        if g:
            out[cur]["gaps"] += GAP_RE.findall(g.group(1))
        elif ln.strip() and not ln.strip().startswith("<!--"):
            out[cur]["answer"] = (out[cur]["answer"] + " " + ln.strip()).strip()
    return out


def _load_ledger(repo: Path) -> dict[str, dict]:
    path = repo / "ledger" / "gaps.jsonl"
    if not path.is_file():
        return {}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["id"]: r for r in rows}


def map_answers(repo: Path, answers_file: Path, pack: str, ledger: dict[str, dict]) -> list[dict]:
    text, _ = grlib.read_text(answers_file)
    answers = parse_questions(grlib.split_front_matter(text or "").body)
    issued_file = repo / "questionnaires" / f"{pack}.md"
    issued = parse_questions(grlib.read_text(issued_file)[0] or "") if issued_file.is_file() else {}
    rows = []
    for qid, a in answers.items():
        gap_ids = issued.get(qid, {}).get("gaps", [])
        oi = []
        for g in gap_ids:
            if g not in ledger:
                continue
            row = ledger[g]
            if row.get("open_item"):
                oi.append(str(row["open_item"]))
            for item in row.get("open_items") or []:
                oi.append(str(item))
        rows.append({"pack": pack, "question": qid, "gaps": gap_ids, "open_items": sorted(set(oi)),
                     "answered": bool(a["answer"].strip()), "issued_pack_found": issued_file.is_file(),
                     "source": grlib.posix(answers_file.relative_to(repo)) if answers_file.is_relative_to(repo)
                     else answers_file.name})
    return rows


def run(repo: Path, files: list[Path], project: str | None = None) -> dict:
    repo = repo.resolve()
    res = intake.intake(repo, files, project=project)
    ledger = _load_ledger(repo)
    rows: list[dict] = []
    for r in res["registered"]:
        stored = repo / r["stored_at"]
        pack = (grlib.split_front_matter(grlib.read_text(stored)[0] or "").data or {}).get("pack", "")
        rows += map_answers(repo, stored, pack, ledger)
    if rows:
        out = repo / "ledger" / "answers-map.jsonl"
        existing = []
        if out.is_file():  # keep rows from earlier packs; replace rows for the packs just registered
            packs = {r["pack"] for r in rows}
            existing = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()
                        if x.strip() and json.loads(x)["pack"] not in packs]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in existing + rows),
                       encoding="utf-8", newline="\n")
    res["map"] = rows
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--project")
    args = ap.parse_args(argv)
    try:
        res = run(Path(args.repo), [Path(f) for f in args.files], args.project)
    except (ValueError, RuntimeError) as e:
        print(f"answers_intake: {e}", file=sys.stderr)
        return 1
    for r in res["registered"]:
        print(f"{r['id']}  {r['stored_at']}")
    for s in res["skipped"]:
        print(f"skipped {s['file']}: {s['reason']}")
    for r in res["rejected"]:
        for line in r["issues"]:
            print(line)
    for m in res["map"]:
        oi = ", ".join(m["open_items"]) or "no open item"
        print(f"{m['question']} ({m['pack']}): {'answered' if m['answered'] else 'NOT answered'} -> {oi}")
    return 1 if res["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
