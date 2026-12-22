"""Lint client inputs (document | decision | answers | reference) against SPEC §3.

    python lint_inputs.py FILE_OR_DIR... [--repo GOLDEN_REPO] [--json]

Output: `file:line: message` per problem (warnings carry a `warning:` prefix). Exit 1 on any error.
With --repo, `affects` IDs and answer Q-IDs are checked against what exists in that golden repo.
No model calls. Deps: PyYAML, jsonschema.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jsonschema import Draft202012Validator  # noqa: E402

import grlib  # noqa: E402
from grlib import Issue  # noqa: E402

INPUT_TYPES = ("document", "decision", "answers", "reference")
DECISION_SECTIONS = ("Decision", "Context", "Rejected")
ID_COLUMN_RE = re.compile(r"(?i)\b(id|identifier)\b")
Q_HEADING_RE = re.compile(r"^Q-([A-Z]{2,6})-\d{2,}$")
Q_TOKEN_RE = re.compile(r"\bQ-[A-Z]{2,6}-\d{2,}\b")
PACK_RE = re.compile(r"^QP-([A-Z]{2,6})-\d{2,}$")
ID_SHAPE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*$")
PATH_EXT = (".md", ".yaml", ".yml", ".csv", ".json", ".docx", ".xlsx")

_validators: dict[str, Draft202012Validator] = {}


def _validator(source_type: str) -> Draft202012Validator:
    if source_type not in _validators:
        schema = json.loads((grlib.SCHEMAS / f"input-{source_type}.schema.json").read_text(encoding="utf-8"))
        _validators[source_type] = Draft202012Validator(schema)
    return _validators[source_type]


@dataclass
class Known:
    ids: set[str] = field(default_factory=set)
    questions: set[str] | None = None            # None: no questionnaire to check against


@dataclass
class LintResult:
    issues: list[Issue]
    source_type: str | None
    fm: dict | None
    tables: list[grlib.Table]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]


def is_path_like(item: str) -> bool:
    return "/" in item or item.lower().endswith(PATH_EXT)


def lint_text(path: str, text: str, known: Known | None = None) -> LintResult:
    issues: list[Issue] = []

    def add(line: int, code: str, msg: str, sev: str = "error") -> None:
        issues.append(Issue(path, line, code, msg, sev))

    fm = grlib.split_front_matter(text)
    if not fm.present:
        add(1, "no-front-matter", "missing YAML front matter (--- block at the top of the file)")
        return LintResult(issues, None, None, [])
    if fm.error:
        add(1, "bad-front-matter", fm.error)
        return LintResult(issues, None, None, [])
    if not isinstance(fm.data, dict):
        add(1, "bad-front-matter", "front matter must be a YAML mapping")
        return LintResult(issues, None, None, [])
    data: dict = fm.data
    stype = data.get("source_type")
    if stype not in INPUT_TYPES:
        add(grlib.fm_key_line(fm.text, "source_type"), "bad-source-type",
            f"source_type must be one of {', '.join(INPUT_TYPES)} (got {stype!r})")
        return LintResult(issues, None, data, [])

    # ---- front matter vs schema
    for e in sorted(_validator(stype).iter_errors(data), key=lambda e: list(e.path)):
        key = str(e.path[0]) if e.path else ""
        line = grlib.fm_key_line(fm.text, key) if key else 1
        if e.validator == "required":
            m = re.match(r"'([^']+)' is a required property", e.message)
            add(1, "missing-field", f"front matter: missing required field '{m.group(1) if m else e.message}'")
        elif e.validator == "additionalProperties":
            add(1, "unknown-field", f"front matter: {e.message}")
        else:
            add(line, "bad-value", f"front matter: {key or '(root)'}: {e.message[:140]}")
    for key in ("date", "retrieved"):
        v = data.get(key)
        if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            try:
                dt.date.fromisoformat(v)
            except ValueError:
                add(grlib.fm_key_line(fm.text, key), "bad-date", f"front matter: {key} '{v}' is not a real calendar date")

    headings, tables = grlib.scan_markdown(fm.body, fm.body_line)
    h2 = [h for h in headings if h.level == 2]

    if stype == "document":
        _lint_document(add, headings, tables)
    elif stype == "decision":
        _lint_decision(add, fm, data, fm.body, h2, known)
    elif stype == "answers":
        _lint_answers(add, data, fm.body, fm.body_line, headings, known)
    elif stype == "reference":
        content = [ln for ln in fm.body.splitlines() if ln.strip() and not grlib.HEADING_RE.match(ln)
                   and not ln.strip().startswith("<!--")]
        if not content:
            add(fm.body_line, "empty-snapshot", "reference snapshot has no content; paste what was read, as read")
    issues.sort(key=lambda i: (i.line, i.code))
    return LintResult(issues, stype, data, tables)


def _lint_document(add, headings: list[grlib.Heading], tables: list[grlib.Table]) -> None:
    if not headings:
        add(1, "no-headings", "document has no headings; use headings for structure")
    seen_heading: dict[int, int] = {}
    for t in tables:
        label = f"table under '{t.heading}'" if t.heading else "table before any heading"
        seen_heading[t.heading_line] = seen_heading.get(t.heading_line, 0) + 1
        if seen_heading[t.heading_line] > 1:
            add(t.line, "multi-table-heading", f"{label}: more than one table under one heading")
        if not t.sep_ok:
            add(t.line, "table-no-separator", f"{label}: header row is not followed by a |---| separator row")
        blanks = [i + 1 for i, c in enumerate(t.columns) if not c]
        if blanks:
            add(t.line, "empty-header", f"{label}: empty header cell in column {blanks[0]}")
        lowered = [c.lower() for c in t.columns if c]
        dup_cols = {c for c in lowered if lowered.count(c) > 1}
        if dup_cols:
            add(t.line, "dup-column", f"{label}: duplicate column name '{sorted(dup_cols)[0]}'")
        if not t.columns or not ID_COLUMN_RE.search(t.columns[0]):
            add(t.line, "no-id-column", f"{label}: first column '{t.columns[0] if t.columns else ''}' is not an ID column")
        seen: dict[str, int] = {}
        for line, cells in t.rows:
            if len(cells) != len(t.columns):
                add(line, "ragged-row", f"{label}: row has {len(cells)} cells, header has {len(t.columns)}")
            rid = cells[0] if cells else ""
            if not rid:
                add(line, "empty-id", f"{label}: empty ID cell")
            elif rid in seen:
                add(line, "dup-id", f"{label}: duplicate ID '{rid}' (first seen on line {seen[rid]})")
            else:
                seen[rid] = line
        if not t.rows:
            add(t.line, "empty-table", f"{label}: no data rows", "warn")


def _lint_decision(add, fm: grlib.FrontMatter, data: dict, body: str, h2: list[grlib.Heading],
                   known: Known | None) -> None:
    have = {h.text.lower() for h in h2}
    for sec in DECISION_SECTIONS:
        if sec.lower() not in have:
            add(1, "missing-section", f"missing required section '## {sec}'")
        else:
            txt = grlib.section_text(body, sec) or ""
            if not re.sub(r"<!--.*?-->", "", txt, flags=re.S).strip():
                line = next(h.line for h in h2 if h.text.lower() == sec.lower())
                add(line, "empty-section", f"section '## {sec}' is empty")
    affects = data.get("affects")
    if isinstance(affects, list):
        line = grlib.fm_key_line(fm.text, "affects")
        for item in affects:
            if not isinstance(item, str):
                add(line, "affects-not-id", f"affects entry {item!r} must be a string ID or artifact path")
                continue
            if not (ID_SHAPE_RE.match(item) or is_path_like(item)) or (" " in item and not is_path_like(item)):
                add(line, "affects-not-id", f"affects entry '{item}' is not an ID or artifact path")
            elif known is not None and item not in known.ids:
                add(line, "unknown-affects", f"affects '{item}' does not exist in the golden repo or its registered inputs")


def _lint_answers(add, data: dict, body: str, body_line: int, headings: list[grlib.Heading],
                  known: Known | None) -> None:
    pack = data.get("pack")
    pm = PACK_RE.match(pack) if isinstance(pack, str) else None
    qs = [h for h in headings if h.level == 2]
    if not qs:
        add(body_line, "no-answers", "no '## Q-XXX-NN' headings found")
        return
    seen: dict[str, int] = {}
    lines = body.splitlines()
    for idx, h in enumerate(qs):
        if not Q_HEADING_RE.match(h.text):
            add(h.line, "bad-question-id", f"heading '{h.text}' is not a question ID like Q-SEC-03")
            continue
        if h.text in seen:
            add(h.line, "dup-question", f"duplicate answer for {h.text} (first on line {seen[h.text]})")
        else:
            seen[h.text] = h.line
        area = Q_HEADING_RE.match(h.text).group(1)
        if pm and area != pm.group(1):
            add(h.line, "question-pack-mismatch", f"{h.text} does not belong to pack {pack} (area {pm.group(1)})")
        nxt = qs[idx + 1].line if idx + 1 < len(qs) else body_line + len(lines)
        seg = lines[h.line - body_line + 1: nxt - body_line]
        seg_text = re.sub(r"<!--.*?-->", "", "\n".join(seg), flags=re.S)
        seg_text = "\n".join(ln for ln in seg_text.splitlines() if not grlib.HEADING_RE.match(ln))
        if not seg_text.strip():
            add(h.line, "empty-answer", f"{h.text} has no answer; write 'Unknown' or 'Not decided'")
        if known is not None and known.questions is not None and h.text not in known.questions:
            add(h.line, "unknown-question", f"{h.text} was not issued in any questionnaire pack")
    if known is not None and known.questions is not None:
        for q in sorted(known.questions):
            if pm and q.startswith(f"Q-{pm.group(1)}-") and q not in seen:
                add(body_line, "unanswered-question", f"{q} is in the pack but has no answer", "warn")


def lint_file(path: Path, known: Known | None = None, display: str | None = None) -> LintResult:
    shown = display or grlib.posix(path)
    text, err = grlib.read_text(path)
    if text is None:
        return LintResult([Issue(shown, 1, "unreadable", err or "unreadable")], None, None, [])
    return lint_text(shown, text, known)


# --------------------------------------------------------------------------- known IDs of a golden repo

def collect_known(repo: Path, extra: list[LintResult] | None = None, pack: str | None = None) -> Known:
    """IDs that exist in a golden repo: registered inputs' ID columns, open items, gaps, artifact ids/paths, SRC ids."""
    ids: set[str] = set()
    for e in grlib.load_register(repo):
        ids.add(e["id"])
        if e.get("type") in ("code-repo",) or "stored_at" not in e:
            continue
        p = repo / e["stored_at"]
        if p.suffix == ".md" and p.is_file():
            res = lint_file(p)
            for t in res.tables:
                for _, cells in t.rows:
                    if cells and cells[0]:
                        ids.add(cells[0])
    for res in extra or []:
        for t in res.tables:
            for _, cells in t.rows:
                if cells and cells[0]:
                    ids.add(cells[0])
    for oi in grlib.read_open_items(repo):
        ids.add(oi["id"])
    gaps = repo / "ledger" / "gaps.jsonl"
    if gaps.is_file():
        for ln in gaps.read_text(encoding="utf-8").splitlines():
            try:
                ids.add(json.loads(ln)["id"])
            except (ValueError, KeyError):
                pass
    for f in grlib.walk_files(repo):
        rel = grlib.posix(f.relative_to(repo))
        ids.add(rel)
        if f.suffix == ".md" and "source-documents" not in rel.split("/"):
            text, _ = grlib.read_text(f)
            if text:
                data = grlib.split_front_matter(text).data
                if isinstance(data, dict) and isinstance(data.get("id"), str):
                    ids.add(data["id"])
    return Known(ids=ids, questions=_questions(repo, pack))


def _questions(repo: Path, pack: str | None) -> set[str] | None:
    qdir = repo / "questionnaires"
    if not qdir.is_dir():
        return None
    files = [f for f in qdir.rglob("*.md")]
    if pack:
        exact = [f for f in files if f.stem == pack]
        if exact:
            files = exact
    qs: set[str] = set()
    for f in files:
        text, _ = grlib.read_text(f)
        if text:
            qs |= set(Q_TOKEN_RE.findall(text))
    return qs or None


# --------------------------------------------------------------------------- CLI

def expand(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        pp = Path(p)
        if pp.is_dir():
            out.extend(sorted(f for f in pp.rglob("*.md") if not (grlib.SKIP_DIRS & set(f.parts))))
        else:
            out.append(pp)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--repo", help="golden repo root, to check affects / Q-IDs against")
    ap.add_argument("--json", action="store_true", help="print issues as JSON")
    args = ap.parse_args(argv)

    files = expand(args.paths)
    known_base = collect_known(Path(args.repo)) if args.repo else None
    all_issues: list[Issue] = []
    batch: list[LintResult] = []
    results: list[tuple[Path, LintResult]] = []
    for f in files:
        res = lint_file(f)  # first pass: tables only, to learn IDs from the batch itself
        batch.append(res)
    for f, first in zip(files, batch):
        known = None
        if known_base is not None:
            known = Known(ids=set(known_base.ids), questions=known_base.questions)
            for other in batch:
                for t in other.tables:
                    for _, cells in t.rows:
                        if cells and cells[0]:
                            known.ids.add(cells[0])
            pack = (first.fm or {}).get("pack") if first.fm else None
            if args.repo and isinstance(pack, str):
                known.questions = _questions(Path(args.repo), pack)
        results.append((f, lint_file(f, known)))
    for f, res in results:
        all_issues.extend(res.issues)
    if args.json:
        print(json.dumps([i.as_dict() for i in all_issues], indent=2))
    else:
        for i in all_issues:
            print(i.format())
    return 1 if any(i.severity == "error" for i in all_issues) else 0


if __name__ == "__main__":
    sys.exit(main())
