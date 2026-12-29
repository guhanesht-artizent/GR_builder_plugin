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
  G  a need every build agent has (target repo, coding standards, MR rules, test tooling...) that no claim covers
  F  gap returned by a document explorer (`ledger/explorer/*.json`, contract in gr-explore-documents);
     malformed entries are skipped and counted, never guessed at

Open item ids (OI-nnn) are taken from the text where the gap was seen (a `# OI-nnn` comment or a
mention in the file). No model calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import trace  # noqa: E402
import gap_triage  # noqa: E402

OI_RE = re.compile(r"\bOI-\d+\b")
SRC_RE = re.compile(r"^(SRC-\d{3,})")
# stub file stem -> client-only field it stands for (priority comes from the client-only table)
STUB_CONCEPTS = {
    "regulatory-applicability": "regulatory-scope",
    "retention-and-disposal": "retention",
    "records-retention-and-evidence-plan": "retention",
    "risk-appetite": "risk-appetite",
    "security-control-baseline": "security-baseline",
    "policy-index": "policy-index",
}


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
    """Stub files. A stub that stands for a client-only field asks the client; any other stub is an empty
    template page the builder fills from sources, so with a gr-profile.yaml it goes to the delivery team."""
    out = []
    template_party = gap_triage.load_profile(repo)["template_stubs"]
    # create: on-content -> only required pages may stand empty; anything else is not a gap until content arrives
    lazy = grlib.load_structure(repo).get("create", "stub") == "on-content"
    required = grlib.required_patterns(repo) or [] if lazy else []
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
        if lazy and not any(fnmatch.fnmatch(grlib.posix(f.relative_to(repo)), p) for p in required):
            continue
        field = STUB_CONCEPTS.get(f.stem) or grlib.posix(f.relative_to(project))
        # the banner names its own open item ("Awaiting source (OI-024)."); other OI mentions are not its gap
        ois = [oi for ln in fm.body.split("\n") if grlib.AWAITING_BANNER_RE.search(ln) for oi in OI_RE.findall(ln)]
        out.append({"field": field, "ask_role": fm.data.get("owner_role", "Golden Repo Steward"),
                    "priority": _priority_for(STUB_CONCEPTS.get(f.stem, "")) if f.stem in STUB_CONCEPTS else "M",
                    "open_items": ois,
                    "seen_in": grlib.posix(f.relative_to(repo)),
                    **({} if f.stem in STUB_CONCEPTS or template_party == "client"
                       else {"party": template_party, "subject": "product"})})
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


def _src_ids(*refs: str) -> list[str]:
    out: list[str] = []
    for ref in refs:
        if not ref:
            continue
        m = SRC_RE.match(str(ref).strip())
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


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
            ois = [oi for oi in OI_RE.findall(why)]
            if isinstance(g.get("open_item"), str) and re.fullmatch(r"OI-\d{3,}", g["open_item"].strip()):
                oi = g["open_item"].strip()
                if oi not in ois:
                    ois.insert(0, oi)
            rec = {"field": g["field"], "ask_role": g["ask_role"], "priority": g["priority"],
                   "open_items": ois, "_citations": cites,
                   "seen_in": cites[0] if cites else grlib.posix(f.relative_to(repo)), "why": why}
            for k in ("party", "subject"):
                if isinstance(g.get(k), str):
                    rec[k] = g[k]
            out.append(rec)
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
    raw += gap_triage.consumer_need_gaps(repo)
    merged: dict[str, dict] = {}  # one gap per field
    for g in raw:
        srcs = _src_ids(g.get("seen_in", ""))
        if g["field"] in merged:
            for s in srcs:
                if s not in merged[g["field"]]["seen_in_sources"]:
                    merged[g["field"]]["seen_in_sources"].append(s)
            for oi in g["open_items"]:
                if oi not in merged[g["field"]]["open_items"]:
                    merged[g["field"]]["open_items"].append(oi)
            merged[g["field"]]["_citations"] += [c for c in g.get("_citations") or [] if c not in merged[g["field"]]["_citations"]]
            continue
        merged[g["field"]] = {
            "id": "",
            "field": g["field"],
            "why": g["why"],
            "ask_role": g["ask_role"],
            "priority": g["priority"],
            "seen_in_sources": srcs,
            "open_items": list(g["open_items"]),
            "question": None,
            "_project": project.name,
            "_citations": list(g.get("_citations") or []),
            **{k: g[k] for k in ("party", "subject") if k in g},
        }
    out = list(merged.values())
    profile = gap_triage.load_profile(repo)
    out = gap_triage.apply_regulated(out, profile)
    out = gap_triage.drop_superseded(out, gap_triage.superseded_sources(repo))
    gap_triage.triage(repo, out)
    return out


def _existing_oi_by_field(project: Path) -> dict[str, str]:
    """Map gap field → OI id already present in the register (from prior Gap GAP-N: field rows)."""
    reg = grlib.open_items_file(project.parent.parent, project.name)
    out: dict[str, str] = {}
    text, _ = grlib.read_text(reg)
    if not text:
        return out
    for ln in text.splitlines():
        if not ln.strip().startswith("|"):
            continue
        cells = grlib.split_row(ln)
        if len(cells) < 2 or not re.fullmatch(r"OI-\d{3,}", cells[0].strip()):
            continue
        m = re.search(r"Gap\s+GAP-\d+:\s*(\S+)", cells[1])
        if m:
            out[m.group(1)] = cells[0].strip()
    return out


def register_open_items(repo: Path, project: Path, gaps: list[dict]) -> int:
    """Give every gap without an open item a new OI row. Reuses existing OI for the same field."""
    reg = grlib.open_items_file(repo, project.name)
    if not reg.is_file():
        raise ValueError(f"no open-items register at {grlib.posix(reg.relative_to(repo))}")
    existing = _existing_oi_by_field(project)
    added = 0
    for g in gaps:
        if g.get("open_items"):
            continue
        if g["field"] in existing:
            g["open_items"] = [existing[g["field"]]]
            continue
        oid = grlib.add_open_item(reg, f"Gap {g['id']}: {g['field']}", g["why"], g["ask_role"], g["priority"])
        g["open_items"] = [oid]
        existing[g["field"]] = oid
        added += 1
    return added


def to_schema_record(g: dict) -> dict | None:
    """SPEC §6 / gap.schema.json shape. Returns None if open_item is still unknown (run --register)."""
    ois = [oi for oi in (g.get("open_items") or []) if re.fullmatch(r"OI-\d{3,}", str(oi))]
    if not ois:
        return None
    rec = {
        "id": g["id"],
        "field": g["field"],
        "why": g["why"],
        "ask_role": g["ask_role"],
        "priority": g["priority"],
        "seen_in_sources": [s for s in (g.get("seen_in_sources") or []) if SRC_RE.match(str(s))],
        "open_item": ois[0],
    }
    q = g.get("question")
    if isinstance(q, str) and q.strip():
        rec["question"] = q.strip()
    for k in ("party", "subject", "route", "group"):
        if g.get(k):
            rec[k] = g[k]
    if g.get("answered_by"):
        rec["answered_by"] = list(g["answered_by"])
    return rec


def write_ledger(repo: Path, gaps: list[dict]) -> Path:
    ledger = repo / "ledger" / "gaps.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for g in gaps:
        rec = to_schema_record(g)
        if rec is None:
            # Still emit a row for tooling, but mark open_item pending via first available or skip schema
            # Prefer writing only schema-valid rows; keep open_items in a side field for migration readers.
            continue
        rows.append(rec)
    # If some gaps lack OI, also write them with open_item from comments when present after normalize
    if len(rows) < len(gaps):
        for g in gaps:
            if to_schema_record(g) is not None:
                continue
            # Last resort: omit from file (caller should --register). Keep count in stderr via run().
            pass
    ledger.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return ledger


def run(repo: Path, project: str | None = None, register: bool = False) -> list[dict]:
    repo = repo.resolve()
    projects = grlib.project_dirs(repo)
    if project:
        projects = [p for p in projects if p.name == project]
        if not projects:
            raise ValueError(f"no project {project!r} in {repo}")
    per_project = [(p, find_gaps(repo, p)) for p in projects]
    all_gaps: list[dict] = []
    for _, gaps_list in per_project:
        for g in gaps_list:
            g["id"] = f"GAP-{len(all_gaps) + 1:03d}"
            all_gaps.append(g)
    if register:
        for p, gaps_list in per_project:
            register_open_items(repo, p, gaps_list)
    write_ledger(repo, all_gaps)
    out = []
    for g in all_gaps:
        rec = to_schema_record(g)
        if rec is None:
            out.append({
                "id": g["id"], "field": g["field"], "why": g["why"], "ask_role": g["ask_role"],
                "priority": g["priority"], "seen_in_sources": g.get("seen_in_sources") or [],
                "open_item": None, "open_items": list(g.get("open_items") or []),
            })
        else:
            rec["open_items"] = [rec["open_item"]]
            out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--project")
    ap.add_argument("--register", action="store_true", help="add OI rows for gaps without one")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        gap_rows = run(Path(args.repo), args.project, args.register)
    except ValueError as e:
        print(f"gaps: {e}", file=sys.stderr)
        return 1
    for g in gap_rows:
        oi = f" {g.get('open_item', '')}" if g.get("open_item") else ""
        print(f"{g['id']} {g['priority']} {g['field']} -> {g['ask_role']}{oi}")
    print(f"{len(gap_rows)} gaps; ledger written to {grlib.posix(Path(args.repo).resolve() / 'ledger' / 'gaps.jsonl')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
