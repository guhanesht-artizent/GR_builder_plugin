"""V4 traceability (T2.1): dangling IDs block; missing links warn.

    python trace.py --repo GOLDEN_REPO [--project SLUG] [--json]

Checks, per project:
  block  epic -> story: a story's Epic is not in the epic inventory
  block  use case -> story: a UC's "Related Stories" names an unknown story
  block  UAT -> story / use case: a UAT names an unknown story or use case
  block  decision -> anything: `affects` (or related_* front matter) names an unknown ID
  warn   story -> AC or UAT: a story has no acceptance criteria, or no UAT covers it
  warn   control -> evidence: a control named in related_controls has no evidence link (OI-free)

Deterministic. No model calls. Exit 1 when any block-severity issue exists.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

ID_RE = re.compile(r"\b(?:US|UC|UAT|OD|OI|ADR|DEC|E|C|CLM|GAP|Q)-[A-Za-z0-9][A-Za-z0-9-]*\b")
LINK_KEYS = ("affects", "related_requirements", "related_epics", "related_controls")
CSV_ID_COLUMNS = ("Story ID", "UC ID", "Test ID", "ID", "Epic")


def _csv_rows(path: Path) -> tuple[list[str], list[dict]]:
    """Header + rows of a CSV whose first real line may be a title block. Header = first row with >=3 cells."""
    text, err = grlib.read_text(path)
    if text is None:
        return [], []
    rows = list(csv.reader(io.StringIO(text)))
    for i, row in enumerate(rows):
        if len([c for c in row if c.strip()]) >= 2 and any(c.strip() in CSV_ID_COLUMNS + ("Story ID",) for c in row):
            header = [c.strip() for c in row]
            out = []
            for r in rows[i + 1:]:
                if any(c.strip() for c in r):
                    out.append({h: (r[j].strip() if j < len(r) else "") for j, h in enumerate(header) if h})
            return header, out
    return [], []


def _project_csvs(project: Path) -> list[Path]:
    return sorted(p for p in project.rglob("*.csv") if "source-documents" not in p.parts)


def _split_ids(value: str) -> list[str]:
    return [v for v in re.split(r"[;,\s]+", value or "") if v]


def collect(project: Path) -> dict:
    """Stories, use cases, UATs, epics and every ID defined by the project's files."""
    model = {"stories": {}, "epics": set(), "ucs": {}, "uats": {}, "defined": set(), "decisions": {}}
    for csv_path in _project_csvs(project):
        header, rows = _csv_rows(csv_path)
        if not header:
            continue
        rel = grlib.posix(csv_path.relative_to(project))
        if "Story ID" in header:
            for r in rows:
                model["stories"][r["Story ID"]] = {**r, "_file": rel}
                model["defined"].add(r["Story ID"])
        if "UC ID" in header:
            for r in rows:
                model["ucs"][r["UC ID"]] = {**r, "_file": rel}
                model["defined"].add(r["UC ID"])
        if "Test ID" in header:
            for r in rows:
                model["uats"][r["Test ID"]] = {**r, "_file": rel}
                model["defined"].add(r["Test ID"])
        if "Epic" in header and "Epic Name" in header and "Story ID" not in header:
            for r in rows:
                model["epics"].add(r["Epic"])
                model["defined"].add(r["Epic"])
        if "ID" in header and "Status" in header:  # open-decisions style logs
            for r in rows:
                if r.get("ID"):
                    model["defined"].add(r["ID"])
    for md in sorted(project.rglob("*.md")):
        if "source-documents" in md.parts:
            continue
        text, _ = grlib.read_text(md)
        if text is None:
            continue
        fm = grlib.split_front_matter(text)
        if not isinstance(fm.data, dict):
            continue
        if fm.data.get("id"):
            model["defined"].add(str(fm.data["id"]))
        if fm.data.get("decision_status") is not None or fm.data.get("artifact_type") == "product-decision":
            model["decisions"][str(fm.data.get("id", md.stem))] = (md, fm.data)
    return model


def _links(fm: dict) -> list[tuple[str, str]]:
    out = []
    for key in LINK_KEYS:
        val = fm.get(key) or []
        if isinstance(val, str):
            val = [val]
        for v in val:
            out.append((key, str(v)))
    return out


def check_project(repo: Path, project: Path) -> tuple[list[grlib.Issue], dict]:
    m = collect(project)
    issues: list[grlib.Issue] = []
    rel = lambda p: grlib.posix(p.relative_to(repo))  # noqa: E731

    for sid, s in m["stories"].items():
        epic = s.get("Epic", "")
        if epic and epic not in m["epics"] and m["epics"]:
            issues.append(grlib.Issue(rel(project / s["_file"]), 1, "dangling-epic",
                                      f"{sid}: epic {epic} is not in the epic inventory", "error"))

    for uid, uc in m["ucs"].items():
        for story in _split_ids(uc.get("Related Stories", "")):
            if not re.match(r"^US-", story):
                continue
            if story not in m["stories"]:
                issues.append(grlib.Issue(rel(project / uc["_file"]), 1, "dangling-story",
                                          f"{uid}: related story {story} does not exist", "error"))

    for tid, t in m["uats"].items():
        story = t.get("Related Story", "")
        if story and story not in m["stories"]:
            issues.append(grlib.Issue(rel(project / t["_file"]), 1, "dangling-story",
                                      f"{tid}: related story {story} does not exist", "error"))
        uc = t.get("Related Use Case", "")
        if uc and uc not in m["ucs"]:
            issues.append(grlib.Issue(rel(project / t["_file"]), 1, "dangling-use-case",
                                      f"{tid}: related use case {uc} does not exist", "error"))

    covered = {t.get("Related Story", "") for t in m["uats"].values()}
    covered |= {s for uc in m["ucs"].values() for s in _split_ids(uc.get("Related Stories", ""))}
    no_ac = no_uat = 0
    for sid, s in m["stories"].items():
        ac = s.get("Acceptance Criteria (Given / When / Then)", "")
        if not ac.strip():
            no_ac += 1
            issues.append(grlib.Issue(rel(project / s["_file"]), 1, "story-no-ac",
                                      f"{sid} has no acceptance criteria", "warn"))
        if sid not in covered:
            no_uat += 1
            issues.append(grlib.Issue(rel(project / s["_file"]), 1, "story-no-uat",
                                      f"{sid} has no UAT case or use case", "warn"))

    dangling = 0
    for did, (md, fm) in m["decisions"].items():
        for key, target in _links(fm):
            if target not in m["defined"]:
                dangling += 1
                code = "dangling-control" if key == "related_controls" else "dangling-link"
                sev = "warn" if key == "related_controls" else "error"
                issues.append(grlib.Issue(rel(md), 1,
                                          code, f"{did}: {key} names {target}, which is not defined", sev))

    stats = {"stories": len(m["stories"]), "use_cases": len(m["ucs"]), "uat_cases": len(m["uats"]),
             "epics": len(m["epics"]), "decisions": len(m["decisions"]), "stories_without_ac": no_ac,
             "stories_without_uat": no_uat, "dangling_links": dangling}
    return issues, stats


def run(repo: Path, project: str | None = None) -> dict:
    repo = repo.resolve()
    projects = grlib.project_dirs(repo)
    if project:
        projects = [p for p in projects if p.name == project]
        if not projects:
            raise ValueError(f"no project {project!r} in {repo}")
    report = {"projects": {}, "issues": []}
    for p in projects:
        issues, stats = check_project(repo, p)
        report["projects"][p.name] = stats
        report["issues"] += [i.as_dict() for i in issues]
    report["blocks"] = sum(1 for i in report["issues"] if i["severity"] == "error")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--project")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        rep = run(Path(args.repo), args.project)
    except ValueError as e:
        print(f"trace: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        for name, st in rep["projects"].items():
            print(f"{name}: " + ", ".join(f"{k}={v}" for k, v in st.items()))
        for i in rep["issues"]:
            sev = "" if i["severity"] == "error" else "warning: "
            print(f"{i['path']}:{i['line']}: {sev}{i['message']}  [{i['code']}]")
        print(f"blocks: {rep['blocks']}  warnings: {len(rep['issues']) - rep['blocks']}")
    return 1 if rep["blocks"] else 0


if __name__ == "__main__":
    sys.exit(main())
