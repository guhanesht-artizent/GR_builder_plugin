"""Readiness (T2.3): the 12-item checklist from the setup guide, met / partly / not met, with evidence.

    python readiness.py --repo GOLDEN_REPO [--project SLUG] [--json]

Read-only. Reports, does not gate (SPEC §8: "Readiness reported, not gated"). A state is "met" only
when a deterministic check finds the evidence; nothing is marked met on a model's say-so.
Exit 0 always, unless the repo is not a golden repo (exit 1).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import validate  # noqa: E402

MET, PARTLY, NOT = "met", "partly", "not met"
GOV_FILES = ["golden-repo-charter.md", "taxonomy.md", "artifact-status-model.md", "governance-model.md"]
RETENTION_FILES = ["retention-and-disposal.md"]
TBD_CHECK_KEYS = ["risk_tier", "deployment_profile"]


def _md(path: Path):
    text, _ = grlib.read_text(path)
    return grlib.split_front_matter(text or "")


def _is_stub(path: Path) -> bool:
    fm = _md(path)
    if not fm.present:
        return False
    return grlib.is_stub(fm)


def _md_files(base: Path) -> list[Path]:
    return [f for f in grlib.walk_files(base) if f.suffix == ".md" and "source-documents" not in f.parts] if base.is_dir() else []


def _manifests(repo: Path, project: str | None) -> list[tuple[str, dict]]:
    out = []
    for p in grlib.project_dirs(repo):
        if project and p.name != project:
            continue
        m = p / "project-manifest.yaml"
        if m.is_file():
            data = grlib.load_yaml(grlib.read_text(m)[0] or "") or {}
            out.append((p.name, data))
    return out


def item_1(repo, project, manifests):
    files = [repo / "global" / "00-control-plane" / f for f in GOV_FILES]
    present = [f for f in files if f.is_file()]
    approved = [f.name for f in present if (_md(f).data or {}).get("status") == "approved"]
    if not present:
        return NOT, "no charter, taxonomy, status model or governance model in global/00-control-plane/"
    if approved and len(approved) == len(files):
        return MET, f"all {len(files)} control-plane files approved"
    return PARTLY, f"{len(present)} of {len(files)} drafted; {len(approved)} approved (owners unassigned, OI-001)"


def item_2(repo, project, manifests):
    files = _md_files(repo / "global")
    stubs = [f for f in files if _is_stub(f)]
    if not files:
        return NOT, "no global/ baseline files"
    if not stubs:
        return MET, f"all {len(files)} global files drafted"
    if len(stubs) == len(files):
        return NOT, f"all {len(files)} global files are stubs awaiting source"
    return PARTLY, f"{len(stubs)} of {len(files)} global files are stubs awaiting source"


def item_3(repo, project, manifests):
    if not manifests:
        return NOT, "no project-manifest.yaml"
    notes, states = [], []
    for name, m in manifests:
        tbd = [k for k in TBD_CHECK_KEYS + ["customer"] if str(m.get(k, "")).strip() == "TBD"]
        owners = [k for k in m if k.endswith("_owner_role") and m.get(k)]
        profiles = m.get("applicable_control_profiles") or []
        if not tbd and owners and profiles:
            states.append(MET)
        else:
            states.append(PARTLY if owners or profiles else NOT)
        notes.append(f"{name}: TBD {', '.join(tbd) or 'none'}; {len(owners)} owner roles; {len(profiles)} control profiles")
    state = MET if all(s == MET for s in states) else (PARTLY if PARTLY in states or MET in states else NOT)
    return state, "; ".join(notes)


def item_4(repo, project, manifests):
    files = [f for p in grlib.project_dirs(repo) if not project or p.name == project
             for f in _md_files(p)]
    if not files:
        return NOT, "no project artifacts"
    with_fm = [f for f in files if _md(f).present and isinstance(_md(f).data, dict)]
    complete = [f for f in with_fm if _md(f).data.get("review_due")]
    if len(complete) == len(files):
        return MET, f"all {len(files)} artifacts carry review_due"
    return (PARTLY if with_fm else NOT), (f"{len(with_fm)} of {len(files)} artifacts have front matter; "
                                          f"review_due null on {len(with_fm) - len(complete)} until approval (OI-016)")


def item_5(repo, project, manifests):
    tbd = []
    for name, m in manifests:
        for k, v in (m.get("authoritative_systems") or {}).items():
            if str(v).strip() == "TBD":
                tbd.append(f"{name}.{k}")
    if not manifests:
        return NOT, "no project manifest"
    if not tbd:
        return MET, "all authoritative systems named"
    return NOT, f"TBD: {', '.join(tbd)}"


def item_6(repo, project, manifests):
    findings = validate.run_all(repo, ["V6"], offline=True)["findings"]
    blocks = [f for f in findings if f["severity"] == "block"]
    if blocks:
        return NOT, f"{len(blocks)} guardrail findings (first: {blocks[0]['path']})"
    return MET, "guardrail scan (V6) clean"


def item_7(repo, project, manifests):
    actions = [m.get("allowed_agent_actions") for _, m in manifests]
    if not manifests or not any(actions):
        return NOT, "allowed_agent_actions is empty; no agents registered (OI-013)"
    return PARTLY, "agents declared; evaluation status and approval boundaries not verified"


def item_8(repo, project, manifests):
    bundles = [len(m.get("context_bundles") or {}) for _, m in manifests]
    if not any(bundles):
        return NOT, "no context bundles declared"
    return PARTLY, f"{sum(bundles)} bundles declared; enforcement in Astra not verified"


def item_9(repo, project, manifests):
    ai, missing = 0, []
    for f in [f for p in grlib.project_dirs(repo) if not project or p.name == project for f in _md_files(p)] + \
            _md_files(repo / "global"):
        fm = _md(f)
        if not isinstance(fm.data, dict) or fm.data.get("provenance") not in ("ai-drafted", "derived-from-code"):
            continue
        ai += 1
        if not fm.data.get("sources"):
            missing.append(grlib.posix(f.relative_to(repo)))
    if not ai:
        return NOT, "no AI-drafted artifacts found"
    if missing:
        return PARTLY, f"{ai - len(missing)} of {ai} AI-drafted artifacts cite sources; missing: {missing[0]}"
    return MET, f"all {ai} AI-drafted artifacts are labelled and cite sources"


def item_10(repo, project, manifests):
    drafted = [repo / "global" / "00-control-plane" / "exception-process.md"]
    drafted += [f for p in grlib.project_dirs(repo) for f in _md_files(p / "07-release-operations")]
    live = [f for f in drafted if f.is_file() and not _is_stub(f)]
    if live:
        return PARTLY, f"{len(live)} process files drafted; release content still missing (OI-026), branch controls not configured (OI-012)"
    return NOT, "exception and release processes are stubs or absent"


def item_11(repo, project, manifests):
    files = [repo / "global" / "00-control-plane" / f for f in RETENTION_FILES]
    files += [f for p in grlib.project_dirs(repo) if not project or p.name == project
              for f in _md_files(p) if "retention" in f.name]
    live = [f for f in files if f.is_file() and not _is_stub(f)]
    if not live:
        return NOT, "retention and disposal content is a stub awaiting source (OI-010)"
    return PARTLY, f"{len(live)} retention file(s) drafted; backup and recovery not established"


def item_12(repo, project, manifests):
    hits = [grlib.posix(f.relative_to(repo)) for f in grlib.walk_files(repo) if f.suffix == ".md"
            and any(w in f.name.lower() for w in ("walkthrough", "drill"))]
    if not hits:
        return NOT, "no walkthrough or escalation-drill record"
    return PARTLY, f"record found: {hits[0]}"


ITEMS = [
    ("Charter, taxonomy, status model and owners approved", item_1),
    ("Global baselines present or marked out of scope", item_2),
    ("Every project has manifest, product link, owners, deployment profile, risk tier, control profile", item_3),
    ("Controlled artifacts carry metadata, owner, status, review date and traceability", item_4),
    ("Authoritative systems and sync direction documented", item_5),
    ("Secrets and raw restricted data absent from the repository", item_6),
    ("Agent registry entries define purpose, tools, limits and approvals", item_7),
    ("Context bundles enforce least privilege and boundaries", item_8),
    ("AI-generated output labelled and cited until approved", item_9),
    ("Change, release, exception and evidence processes testable and auditable", item_10),
    ("Retention, archival, legal hold, backup and recovery established", item_11),
    ("Stakeholders completed an operating walkthrough and escalation drill", item_12),
]


def run(repo: Path, project: str | None = None) -> list[dict]:
    repo = repo.resolve()
    if not (repo / "repo-manifest.yaml").is_file():
        raise ValueError(f"{repo} is not a golden repo (no repo-manifest.yaml)")
    manifests = _manifests(repo, project)
    out = []
    for n, (label, fn) in enumerate(ITEMS, start=1):
        state, evidence = fn(repo, project, manifests)
        out.append({"item": n, "checklist_item": label, "state": state, "evidence": evidence})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--project")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        rows = run(Path(args.repo), args.project)
    except ValueError as e:
        print(f"readiness: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        for r in rows:
            print(f"{r['item']:>2}. [{r['state']:<8}] {r['checklist_item']} -- {r['evidence']}")
        counts = {s: sum(1 for r in rows if r["state"] == s) for s in (MET, PARTLY, NOT)}
        print(f"met {counts[MET]} · partly {counts[PARTLY]} · not met {counts[NOT]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
