"""Structure slots (phase 1): the standard structure reproduces today's paths; a custom one moves them."""
from __future__ import annotations

import pytest

import grlib


def _proj(root, slug="p1"):
    (root / "projects" / slug).mkdir(parents=True)
    return root


def test_standard_slots_match_legacy_paths(tmp_path):
    root = _proj(tmp_path)
    assert grlib.open_items_file(root, "p1") == root / "projects/p1/00-governance/open-items-register.md"
    sdir = grlib.source_dir(root, project="p1")
    assert sdir == root / "projects/p1/08-evidence-decisions/source-documents"
    assert grlib.archive_dir(sdir, root) == root / "projects/p1/09-archive/source-documents"
    f, heading = grlib.index_file_for(root, sdir)
    assert f == root / "projects/p1/08-evidence-decisions/evidence-index.md" and heading.startswith("1. Source")
    pdir = grlib.source_dir(root, product="x")
    assert pdir == root / "products/x/evidence/source-documents"
    assert grlib.archive_dir(pdir, root) == pdir / "archive"
    assert grlib.index_file_for(root, pdir) == (root / "products/x/evidence/README.md", "Source documents")


def test_fact_patterns_come_from_slots(tmp_path):
    assert grlib.fact_patterns(tmp_path, "retention") == ["global/00-control-plane/retention-and-disposal.md"]
    assert "projects/*/00-governance/regulatory-applicability.md" in grlib.fact_patterns(tmp_path, "regulatory-scope")
    assert grlib.fact_patterns(tmp_path, "no-such-fact") == []


CUSTOM = """id: custom
control:
  open_items: ".gr/{project}/open-items.md"
  source_documents: ".gr/{project}/sources"
  product_source_documents: ".gr/products/{product}/sources"
  archive: ".gr/{project}/archive"
  evidence_index: {path: ".gr/{project}/evidence.md", heading: Sources}
  product_evidence_index: {path: ".gr/products/{product}/evidence.md", heading: Sources}
slots:
  kpi-targets: {paths: ["business/{project}.md"], fact: kpi-targets}
"""


def test_custom_structure_moves_control_files(tmp_path):
    root = _proj(tmp_path)
    (root / ".gr").mkdir()
    (root / ".gr" / "structure.yaml").write_text(CUSTOM, encoding="utf-8")
    assert grlib.open_items_file(root, "p1") == root / ".gr/p1/open-items.md"
    sdir = grlib.source_dir(root, project="p1")
    assert sdir == root / ".gr/p1/sources"
    assert grlib.archive_dir(sdir, root) == root / ".gr/p1/archive"
    assert grlib.index_file_for(root, sdir) == (root / ".gr/p1/evidence.md", "Sources")
    assert grlib.fact_patterns(root, "kpi-targets") == ["business/*.md"]
    assert grlib.fact_patterns(root, "retention") == []
    assert grlib.slot_paths(root, "governance") == []


def test_profile_selects_packaged_structure_and_bad_structure_fails(tmp_path):
    (tmp_path / "gr-profile.yaml").write_text("structure: standard\n", encoding="utf-8")
    assert grlib.structure_file(tmp_path).parent.name == "standard"
    (tmp_path / ".gr").mkdir()
    (tmp_path / ".gr" / "structure.yaml").write_text("id: broken\n", encoding="utf-8")
    with pytest.raises(ValueError):
        grlib.load_structure(tmp_path)


BRYCER_LIKE = """id: brycer-like
required: [overview, business-rules]
front_matter: optional
content_roots: [README.md, business, architecture]
id_scheme: {BR: Business rule, GAP: Open question}
control:
  open_items: ".gr/{project}/open-items.md"
  source_documents: ".gr/{project}/sources"
  product_source_documents: ".gr/products/{product}/sources"
  archive: ".gr/{project}/archive"
  evidence_index: {path: ".gr/{project}/evidence.md", heading: Sources}
  product_evidence_index: {path: ".gr/products/{product}/evidence.md", heading: Sources}
slots:
  overview: {paths: [README.md]}
  business-rules: {paths: ["business/business-rule-*.md"]}
  api: {paths: ["architecture/api-*.md"]}
"""


def _v1(root):
    from validators import v1_structure
    from validators.common import Ctx
    ctx = Ctx(root, offline=True)
    return {(f.code, f.path, f.severity) for f in v1_structure.check_tree(ctx) + v1_structure.check_schemas(ctx)
            + v1_structure.check_id_scheme(ctx)}


def test_custom_structure_validation(tmp_path):
    root = tmp_path
    (root / ".gr").mkdir()
    (root / ".gr" / "structure.yaml").write_text(BRYCER_LIKE, encoding="utf-8")
    (root / "business").mkdir()
    (root / "business" / "business-rule-ahj.md").write_text(
        "# Rules\n\n| ID | Rule |\n| --- | --- |\n| BR-AHJ-01 | x |\n| XYZ-01 | y |\n", encoding="utf-8")
    (root / "business" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    found = _v1(root)
    # README.md is required and missing; no template-tree blocks; no front-matter blocks
    assert ("missing-file", "README.md", "block") in found
    assert not any(c == "missing-file" and p != "README.md" for c, p, _ in found)
    assert not any(c == "no-front-matter" for c, _, _ in found)
    assert ("undeclared-page", "business/notes.md", "warn") in found
    assert ("unknown-id-prefix", "business/business-rule-ahj.md", "warn") in found
    (root / "README.md").write_text("# GR\n", encoding="utf-8")
    assert not any(s == "block" for _, _, s in _v1(root))


LAZY = """id: lazy
create: on-content
required: [overview, charter]
front_matter: optional
content_roots: [README.md, business, projects]
control:
  open_items: ".gr/{project}/open-items-register.md"
  source_documents: ".gr/{project}/source-documents"
  product_source_documents: ".gr/products/{product}/source-documents"
  archive: ".gr/{project}/archive"
  evidence_index: {path: ".gr/{project}/evidence-index.md", heading: "1. Source documents → golden-repo artifacts"}
  product_evidence_index: {path: ".gr/products/{product}/evidence.md", heading: Source documents}
slots:
  overview: {paths: [README.md]}
  charter: {paths: ["projects/{project}/00-governance/project-charter.md"]}
  business-rules: {paths: ["business/business-rule-*.md"]}
"""


def _scaffold(tmp_path, structure=None):
    import scaffold
    dest = tmp_path / "gr"
    res = scaffold.scaffold(dest, "GR-T-001", "T", "2026.1",
                            [scaffold.Product("PROD-T-001", "prod", "Prod")],
                            [scaffold.Project("PRJ-T-001", "p1", "P1", "prod")], structure)
    return dest, res


def test_on_content_scaffold_keeps_only_required_and_control(tmp_path):
    s = tmp_path / "structure.yaml"
    s.write_text(LAZY, encoding="utf-8")
    full, rfull = _scaffold(tmp_path / "a")
    lazy, rlazy = _scaffold(tmp_path / "b", s)
    grlib._structure_cache.clear()
    assert rlazy["files"] < rfull["files"] / 3
    assert (lazy / ".gr" / "structure.yaml").is_file()
    reg = grlib.open_items_file(lazy, "p1")
    assert reg == lazy / ".gr/p1/open-items-register.md" and reg.is_file()
    assert len(grlib.read_open_items(lazy)) == len(grlib.read_open_items(full))
    assert (lazy / "projects/p1/00-governance/project-charter.md").is_file()
    assert not (lazy / "projects/p1/01-business-product/personas.md").exists()
    assert not (lazy / "global").exists()
    assert (lazy / "projects/p1/project-manifest.yaml").is_file()
    import gaps
    stub_fields = {g["field"] for g in gaps.find_gaps(lazy, lazy / "projects" / "p1") if "/" in g["field"]}
    assert stub_fields <= {"00-governance/project-charter.md"}


def test_standard_scaffold_unchanged_by_structure_option(tmp_path):
    import scaffold
    assert scaffold.resolve_structure(None) is None and scaffold.resolve_structure("standard") is None
    with pytest.raises(ValueError):
        scaffold.resolve_structure("no-such-structure")


def test_lean_pack_scaffolds_validates_and_asks_compliance_once(tmp_path):
    import scaffold
    import validate
    dest = tmp_path / "lean"
    res = scaffold.scaffold(dest, "GR-LN-001", "Lean", "2026.1",
                            [scaffold.Product("PROD-ABC-001", "prod", "Prod")],
                            [scaffold.Project("PRJ-XY-001", "p1", "P1", "prod")],
                            scaffold.resolve_structure("lean"))
    grlib._structure_cache.clear()
    fields = [oi["field"] for oi in res["open_items"]]
    assert fields[0].startswith("compliance-applicability")
    assert not {"retention", "risk-appetite", "security-baseline", "policy-index", "regulatory-scope"} & set(fields)
    assert "OI-001" in (dest / "projects/p1/project-manifest.yaml").read_text(encoding="utf-8")
    assert not (dest / "global").exists() and not (dest / "shared/templates").exists()
    assert not validate.run_all(dest, offline=True)["blocked"]


def test_regulated_true_keeps_every_compliance_field(tmp_path):
    import scaffold
    res = scaffold.scaffold(tmp_path / "r", "GR-LN-001", "Lean", "2026.1",
                            [scaffold.Product("PROD-ABC-001", "prod", "Prod")],
                            [scaffold.Project("PRJ-XY-001", "p1", "P1", "prod")],
                            scaffold.resolve_structure("lean"), regulated="true")
    fields = {oi["field"] for oi in res["open_items"]}
    assert {"retention", "risk-appetite", "security-baseline"} <= fields
    assert not any(f.startswith("compliance-applicability") for f in fields)


README_V06 = """# GR

## Organization

| File | Use for |
|---|---|
| `business/{module}.md` | What each page is |
| `architecture/api-{module}.md` | Endpoints |

## Identifier scheme

| Type | Meaning |
|---|---|
| `FEAT` | Feature |
| `GAP` | Open question |
"""


def _client_docs(root):
    (root / "business").mkdir(parents=True)
    (root / "architecture").mkdir()
    (root / "data").mkdir()
    (root / "README.md").write_text(README_V06, encoding="utf-8")
    for m in ("ahj", "service-provider"):
        (root / "business" / f"{m}.md").write_text("# x\n\n| ID | F |\n|---|---|\n| FEAT-1 | a |\n", encoding="utf-8")
        (root / "architecture" / f"api-{m}.md").write_text("# api\n", encoding="utf-8")
        (root / "data" / f"data-dictionary-{m}.md").write_text("# dd\n", encoding="utf-8")
    return root


def test_infer_reads_readme_patterns_modules_and_ids(tmp_path):
    import structure_infer
    src = _client_docs(tmp_path / "docs")
    st, notes = structure_infer.infer(src, "client-v1")
    assert st["repeat"]["module"] == ["ahj", "service-provider"]
    paths = {e["paths"][0] for e in st["slots"].values()}
    assert {"business/{module}.md", "architecture/api-{module}.md", "data/data-dictionary-{module}.md", "README.md"} == paths
    assert st["id_scheme"] == {"FEAT": "Feature", "GAP": "Open question"}
    assert st["front_matter"] == "optional"
    assert any("data/data-dictionary-{module}.md" in n for n in notes)  # tree guess flagged for review
    assert not any("business/{module}.md" in n for n in notes)          # README-declared, no review needed


def test_inferred_structure_validates_the_client_docs(tmp_path):
    import structure_infer
    from validators import v1_structure as v
    from validators.common import Ctx
    src = _client_docs(tmp_path / "docs")
    st, _ = structure_infer.infer(src, "client-v1")
    (src / ".gr").mkdir()
    (src / ".gr" / "structure.yaml").write_text(grlib.dump_yaml(st), encoding="utf-8")
    ctx = Ctx(src, offline=True)
    assert v.check_tree(ctx) + v.check_schemas(ctx) + v.check_id_scheme(ctx) == []


def test_extends_and_drop_slots(tmp_path):
    (tmp_path / ".gr").mkdir()
    (tmp_path / ".gr" / "structure.yaml").write_text(
        "id: mine\nextends: lean\ndrop_slots: [test-strategy, nfrs]\n"
        "slots:\n  runbook: {paths: ['projects/{project}/07-release-operations/runbook.md']}\n", encoding="utf-8")
    st = grlib.load_structure(tmp_path)
    assert st["id"] == "mine" and st["create"] == "on-content"
    assert "runbook" in st["slots"] and "nfrs" not in st["slots"] and "glossary" in st["slots"]
    assert "test-strategy" not in st["required"] and "glossary" in st["required"]
    assert grlib.open_items_file(tmp_path, "p1").as_posix().endswith("projects/p1/00-governance/open-items-register.md")


def _claims_repo(tmp_path, structure_text):
    import json
    (tmp_path / ".gr").mkdir(parents=True)
    (tmp_path / ".gr" / "structure.yaml").write_text(structure_text, encoding="utf-8")
    (tmp_path / "projects" / "brycer-ahj").mkdir(parents=True)
    (tmp_path / "ledger").mkdir()
    claims = [
        {"id": "CLM-0001", "kind": "rule-claim", "text": "AHJ names are unique.",
         "citations": ["SRC-001:projects/brycer-ahj/src/src-gr-business__business-rule-ahj.md#rules/BR-1"]},
        {"id": "CLM-0002", "kind": "rule-claim", "text": "Capacity is defect density.",
         "citations": ["SRC-009:projects/brycer-ahj/src/src-formula-sheet.md#t/R1"]},
        {"id": "CLM-0003", "kind": "decision-claim", "text": "DC-35 decided.",
         "citations": ["SRC-010:projects/brycer-ahj/src/raid.md#t/DC-35"]},
        {"id": "CLM-0004", "kind": "system-claim", "text": "GET /ahj lists AHJs.", "target": "keep/me.md",
         "citations": ["SRC-002:x.md#a"]},
    ]
    (tmp_path / "ledger" / "claims.jsonl").write_text("".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8")
    return tmp_path


MODULE_STRUCTURE = """id: t
repeat: {module: [ahj]}
control: {open_items: ".gr/{project}/oi.md"}
slots:
  rules: {paths: ["business/business-rule-{module}.md"], kinds: [rule-claim]}
  api: {paths: ["architecture/api-{module}.md"], kinds: [system-claim]}
"""


def test_placement_uses_kinds_and_module_not_folder_names(tmp_path):
    import json
    import placement
    repo = _claims_repo(tmp_path, MODULE_STRUCTURE)
    r = placement.run(repo, write=True)
    assert r["targets"] == {"business/business-rule-ahj.md": 1, "keep/me.md": 1}
    assert sum(r["unplaced"].values()) == 2  # formula claim names no module; no slot takes decisions
    rows = {c["id"]: c for c in map(json.loads, (repo / "ledger/claims.jsonl").read_text(encoding="utf-8").splitlines())}
    assert rows["CLM-0001"]["target"] == "business/business-rule-ahj.md"
    assert "target" not in rows["CLM-0002"] and rows["CLM-0004"]["target"] == "keep/me.md"


def test_placement_fills_project_and_standard_places_nothing(tmp_path):
    import placement
    repo = _claims_repo(tmp_path / "a", "id: t\nextends: lean\n")
    r = placement.run(repo)
    assert "projects/brycer-ahj/08-evidence-decisions/decision-log.md" in r["targets"]
    std = _claims_repo(tmp_path / "b", "id: s\nextends: standard\n")
    assert set(placement.run(std)["targets"]) == {"keep/me.md"}


def _hashes(root):
    """Content of every file with link targets blanked (migration rewrites links so they keep resolving)."""
    import hashlib
    import re
    return sorted(hashlib.sha256(re.sub(rb"\]\([^)\s]+\)", b"]()", p.read_bytes())).hexdigest()
                  for p in root.rglob("*") if p.is_file() and ".gr/structure.yaml" not in p.as_posix())


def test_migrate_round_trip_loses_no_content_and_fixes_links(tmp_path):
    import scaffold
    import structure_migrate as sm
    dest = tmp_path / "gr"
    scaffold.scaffold(dest, "GR-LN-001", "Lean", "2026.1",
                      [scaffold.Product("PROD-ABC-001", "prod", "Prod")],
                      [scaffold.Project("PRJ-XY-001", "p1", "P1", "prod")], scaffold.resolve_structure("lean"))
    scope = dest / "projects/p1/01-business-product/scope-and-non-goals.md"
    scope.write_text(scope.read_text(encoding="utf-8") + "\nSee [log](../08-evidence-decisions/decision-log.md).\n",
                     encoding="utf-8")
    custom = tmp_path / "custom.yaml"
    custom.write_text(LAZY.replace("charter: {paths", "scope: {paths: [\"business/scope-{project}.md\"]}\n  decision-log: {paths: [\"business/decisions-{project}.md\"]}\n  charter: {paths"),
                      encoding="utf-8")
    before = _hashes(dest)
    grlib._structure_cache.clear()
    r1 = sm.apply(dest, custom, sm.plan(dest, custom))
    assert (dest / "business/scope-p1.md").is_file() and (dest / "business/decisions-p1.md").is_file()
    assert "decisions-p1.md" in (dest / "business/scope-p1.md").read_text(encoding="utf-8")
    assert grlib.open_items_file(dest, "p1") == dest / ".gr/p1/open-items-register.md"
    assert (dest / ".gr/unplaced").is_dir() and r1["moved"] > 0
    r2 = sm.apply(dest, sm.resolve_target("lean"), sm.plan(dest, sm.resolve_target("lean")))
    assert scope.is_file() and "../08-evidence-decisions/decision-log.md" in scope.read_text(encoding="utf-8")
    assert grlib.open_items_file(dest, "p1") == dest / "projects/p1/00-governance/open-items-register.md"
    assert grlib.open_items_file(dest, "p1").is_file()
    # every byte of content survives; only the link lines changed and changed back
    assert _hashes(dest) == before
    assert r2["moved"] > 0
