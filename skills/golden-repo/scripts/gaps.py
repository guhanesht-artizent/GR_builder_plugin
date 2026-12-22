"""Gaps (T2.2): what the repo still lacks, from deterministic checks only.

    python gaps.py --repo GOLDEN_REPO [--project SLUG] [--register]

Writes `ledger/gaps.jsonl` (SPEC §6) and prints one line per gap. With --register, each gap that
has no open item yet gets an `OI-` row in the project's open-items register.

Rules (each gap names a field, the role to ask, a priority, and the sources it was seen in):
  A  client-only manifest field is `TBD` (project-manifest.yaml, incl. authoritative_systems.*)
  B  a file is a stub: `provenance: stub` or "awaiting source" in its body
  C  an artifact's `sources:` names a repo-relative file that does not exist ("referenced but not provided")
  D  open-decisions log row with Status Open
  E  decision record whose decision_status starts with "Open"
  F  gap returned by a document explorer (`ledger/explorer/*.json`, contract in gr-explore-documents);
     malformed entries are skipped and counted, never guessed at

Open item ids (OI-nnn) are taken from the text where the gap was seen (a `# OI-nnn` comment or a
mention in the file). No model calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import trace  # noqa: E402

OI_RE = re.compile(r"\bOI-\d+\b")
# stub file stem -> client-only field it stands for (priority comes from the client-only table)
STUB_CONCEPTS = {
    "regulatory-applicability": "regulatory-scope",
    "retention-and-disposal": "retention",
    "records-retention-and-evidence-plan": "retention",
    "risk-appetite": "risk-appetite",
    "security-control-baseline": "security-baseline",
    "policy-index": "policy-index",
}
REGISTER_REL = "00-governance/open-items-register.md"


def _priority_for(field: str) -> str:
    for f in grlib.load_client_only():
        if f["field"] == field:
            return f["priority"]
    return "M"


def _manifest_tbd(project: Path) -> list[dict]:
    """TBD values in project-manifest.yaml, with the OI named in the line's comment."""
    text, _ = grlib.read_text(project / "project-manifest.yaml")
    if text is None:
        return []
    client = {f["field"]: f for f in grlib.load_client_only()}
    out, stack = [], []  # stack of (indent, key)
    for n, line in enumerate(text.split("\n"), start=1):
        m = re.match(r"^(\s*)([A-Za-z_][\w-]*):(.*)$", line)
        if not m or line.lstrip().startswith("#"):
            continue
        indent, key, rest = len(m.group(1)), m.group(2), m.group(3)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        value = rest.split("#", 1)[0].strip()
        path = [k for _, k in stack] + [key]
        stack.append((indent, key))
        if value != "TBD":
            continue
        field = f"project-manifest.{'.'.join(path)}"
        parent_field = f"project-manifest.{path[0]}"
        spec = client.get(field) or client.get(parent_field)
        if spec is None and path[0] != "authoritative_systems":
            continue
        ois = OI_RE.findall(line.split("#", 1)[1]) if "#" in line else []
        out.append({"field": field, "line": n,
                    "ask_role": (spec or {}).get("ask_role", "Golden Repo Steward"),
                    "priority": (spec or {}).get("priority", "M"),
                    "open_items": ois,
                    "seen_in": grlib.posix(project / "project-manifest.yaml")})
    return out


def _stub_gaps(repo: Path, project: Path) -> list[dict]:
    out = []
    for f in grlib.walk_files(project):
        if f.suffix != ".md" or "source-documents" in f.parts or f.name.upper() == "README.MD":
            continue
        text, _ = grlib.read_text(f)
        if text is None:
            continue
        fm = grlib.split_front_matter(text)
        if not isinstance(fm.data, dict):
            continue
        if not grlib.is_stub(fm):
            continue
        field = STUB_CONCEPTS.get(f.stem) or grlib.posix(f.relative_to(project))
        # the banner names its own open item ("Awaiting source (OI-024)."); other OI mentions are not its gap
        ois = [oi for ln in fm.body.split("\n") if grlib.AWAITING_BANNER_RE.search(ln) for oi in OI_RE.findall(ln)]
        out.append({"field": field, "ask_role": fm.data.get("owner_role", "Golden Repo Steward"),
                    "priority": _priority_for(STUB_CONCEPTS.get(f.stem, "")) if f.stem in STUB_CONCEPTS else "M",
                    "open_items": ois,
                    "seen_in": grlib.posix(f.relative_to(repo))})
    return out


def _missing_sources(repo: Path, project: Path) -> list[dict]:
    out = []
    for f in grlib.walk_files(project):
        if f.suffix != ".md" or "source-documents" in f.parts:
            continue
        text, _ = grlib.read_text(f)
        if text is None:
            continue
        fm = grlib.split_front_matter(text)
        if not isinstance(fm.data, dict):
            continue
        for src in fm.data.get("sources") or []:
            src = str(src)
            if "@" in src or "://" in src:  # external repo or web page: not a local file
                continue
            path = src.split("#", 1)[0].strip()
            if not path or (repo / path).exists():
                continue
            # attribute only the OI ids on lines that name this source; a whole-body scan would
            # pull every open item into every gap (the register itself names them all)
            ois = [oi for ln in fm.body.split("\n") if path in ln for oi in OI_RE.findall(ln)]
            out.append({"field": f"missing-source:{path}", "ask_role": fm.data.get("owner_role", "Golden Repo Steward"),
                        "priority": "M", "open_items": ois,
                        "seen_in": grlib.posix(f.relative_to(repo))})
    return out


def _open_decisions(repo: Path, project: Path) -> list[dict]:
    out = []
    for csv_path in sorted(project.rglob("open-decisions.csv")):
        header, rows = trace._csv_rows(csv_path)
        for r in rows:
            if r.get("Status", "").lower().startswith("open") and r.get("ID"):
                out.append({"field": f"decision:{r['ID']}", "ask_role": r.get("Owner") or "Product Owner",
                            "priority": "M", "open_items": [],
                            "seen_in": grlib.posix(csv_path.relative_to(repo))})
    return out


def _open_decision_records(repo: Path, project: Path) -> list[dict]:
    out = []
    for md in sorted(project.rglob("*.md")):
        if "source-documents" in md.parts:
            continue
        text, _ = grlib.read_text(md)
        fm = grlib.split_front_matter(text or "")
        if not isinstance(fm.data, dict):
            continue
        status = str(fm.data.get("decision_status") or "")
        if status.lower().startswith("open"):
            did = str(fm.data.get("id", md.stem))
            ois = [oi for ln in fm.body.split("\n") if did in ln for oi in OI_RE.findall(ln)]
            out.append({"field": f"decision:{fm.data.get('id', md.stem)}",
                        "ask_role": fm.data.get("decision_owner") or fm.data.get("owner_role", "Product Owner"),
                        "priority": "M", "open_items": ois,
                        "seen_in": grlib.posix(md.relative_to(repo))})
    return out


PRIORITIES = {"H", "M", "L"}
REQUIRED_EXPLORER_KEYS = ("field", "why", "ask_role", "priority")


def explorer_gaps(repo: Path, project: Path) -> tuple[list[dict], int]:
    """Gaps from explorer JSON. Returns (gaps, number of malformed entries skipped)."""
    out, skipped = [], 0
    for f in sorted((repo / "ledger" / "explorer").glob("*.json")) if (repo / "ledger" / "explorer").is_dir() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            skipped += 1
            continue
        if data.get("project", project.name) != project.name:
            continue
        for g in data.get("gaps") or []:
            ok = isinstance(g, dict) and all(isinstance(g.get(k), str) and g.get(k).strip() for k in REQUIRED_EXPLORER_KEYS)
            if not ok or g["priority"] not in PRIORITIES or not g["ask_role"][:1].isupper():
                skipped += 1
                continue
            cites = [str(c) for c in g.get("citations") or []]
            why = g["why"]
            out.append({"field": g["field"], "ask_role": g["ask_role"], "priority": g["priority"],
                        "open_items": [oi for oi in OI_RE.findall(why)],
                        "seen_in": cites[0] if cites else grlib.posix(f.relative_to(repo)), "why": why})
    return out, skipped


def find_gaps(repo: Path, project: Path) -> list[dict]:
    raw = []
    for g in _manifest_tbd(project):
        raw.append({**g, "why": f"client-only field {g['field']} is TBD; only a client source can set it"})
    for g in _stub_gaps(repo, project):
        raw.append({**g, "why": f"{g['seen_in']} is a stub awaiting client source"})
    for g in _missing_sources(repo, project):
        raw.append({**g, "why": f"{g['seen_in']} cites {g['field'][len('missing-source:'):]}, which is not in the repo"})
    for g in _open_decisions(repo, project) + _open_decision_records(repo, project):
        raw.append({**g, "why": f"decision {g['field'][len('decision:'):]} is still open"})
    ex, _ = explorer_gaps(repo, project)
    for g in ex:
        raw.append({**g, "seen_in": g["seen_in"]})
    merged: dict[str, dict] = {}  # one gap per field; the same decision can be seen in two files
    for g in raw:
        if g["field"] in merged:
            seen = merged[g["field"]]["seen_in_sources"]
            if g["seen_in"] not in seen:
                seen.append(g["seen_in"])
            for oi in g["open_items"]:
                if oi not in merged[g["field"]]["open_items"]:
                    merged[g["field"]]["open_items"].append(oi)
            continue
        merged[g["field"]] = {"id": "", "project": project.name, "field": g["field"], "why": g["why"],
                              "ask_role": g["ask_role"], "priority": g["priority"],
                              "seen_in_sources": [g["seen_in"]], "open_items": list(g["open_items"]), "question": None}
    return list(merged.values())


def write_ledger(repo: Path, gaps: list[dict]) -> Path:
    ledger = repo / "ledger" / "gaps.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in gaps), encoding="utf-8", newline="\n")
    return ledger


def register_open_items(repo: Path, project: Path, gaps: list[dict]) -> int:
    """Give every gap without an open item a new OI row. Returns how many were added."""
    reg = project / REGISTER_REL
    if not reg.is_file():
        raise ValueError(f"no open-items register at {grlib.posix(reg.relative_to(repo))}")
    added = 0
    for g in gaps:
        if g["open_items"]:
            continue
        g["open_items"] = [grlib.add_open_item(reg, f"Gap {g['id']}: {g['field']}", g["why"], g["ask_role"],
                                               g["priority"])]
        added += 1
    return added


def run(repo: Path, project: str | None = None, register: bool = False) -> list[dict]:
    repo = repo.resolve()
    projects = grlib.project_dirs(repo)
    if project:
        projects = [p for p in projects if p.name == project]
        if not projects:
            raise ValueError(f"no project {project!r} in {repo}")
    per_project = [(p, find_gaps(repo, p)) for p in projects]
    all_gaps: list[dict] = []
    for _, gaps in per_project:  # global ids first, so OI rows quote the final GAP- ids
        for g in gaps:
            g["id"] = f"GAP-{len(all_gaps) + 1:03d}"
            all_gaps.append(g)
    if register:
        for p, gaps in per_project:
            register_open_items(repo, p, gaps)
    write_ledger(repo, all_gaps)
    return all_gaps


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--project")
    ap.add_argument("--register", action="store_true", help="add OI rows for gaps without one")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        gaps = run(Path(args.repo), args.project, args.register)
    except ValueError as e:
        print(f"gaps: {e}", file=sys.stderr)
        return 1
    for g in gaps:
        oi = (" " + ", ".join(g["open_items"])) if g["open_items"] else ""
        print(f"{g['id']} {g['priority']} {g['field']} -> {g['ask_role']}{oi}")
    print(f"{len(gaps)} gaps; ledger written to {grlib.posix(Path(args.repo).resolve() / 'ledger' / 'gaps.jsonl')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
