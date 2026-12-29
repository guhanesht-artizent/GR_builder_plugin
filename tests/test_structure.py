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
