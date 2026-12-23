"""T2.2: gaps.py. Fixture checks use tiny trees; the sample check runs on a copy and measures recall."""
from __future__ import annotations

import json

import pytest

import gaps
import grlib
from conftest import SAMPLE
from helpers import copy_sample

needs_sample = pytest.mark.skipif(not SAMPLE.is_dir(), reason="../sample_golden_repo not present")

REGISTER = """---
id: RI-GOV-001
title: "Open Items"
artifact_type: register
---

# Open Items

## Register

| ID | Item | Why it matters | Accountable role | Priority | Status |
| --- | --- | --- | --- | --- | --- |
| OI-001 | Name the sponsor | why | Sponsor | H | Open |
"""


def _repo(root, manifest: str, stub: bool = False, extra: str = ""):
    root.mkdir(parents=True)
    (root / "repo-manifest.yaml").write_text("id: GR-T\n", encoding="utf-8")
    (root / "global").mkdir(parents=True)
    proj = root / "projects" / "p1"
    (proj / "00-governance").mkdir(parents=True)
    (proj / "project-manifest.yaml").write_text(manifest, encoding="utf-8")
    (proj / "00-governance" / "open-items-register.md").write_text(REGISTER, encoding="utf-8")
    body = "Awaiting source (OI-008)." if stub else "Drafted."
    (proj / "00-governance" / "risk-appetite-stub.md").write_text(
        f"---\nid: X\nprovenance: {'stub' if stub else 'authored'}\nowner_role: \"Security Lead\"\n---\n\n{body}\n{extra}",
        encoding="utf-8")
    return root


MANIFEST = ("project_id: PRJ-1\n"
            "customer: TBD                  # OI-006\n"
            "risk_tier: high\n"
            "authoritative_systems:\n"
            "  backlog: TBD                 # OI-005\n"
            "  source_code: github\n")


def test_tbd_fields_become_gaps_with_their_oi(tmp_path):
    root = _repo(tmp_path / "g", MANIFEST)
    found = gaps.run(root)
    fields = {g["field"]: g for g in found}
    assert fields["project-manifest.customer"]["open_item"] == "OI-006"
    assert fields["project-manifest.customer"]["open_items"] == ["OI-006"]
    assert fields["project-manifest.authoritative_systems.backlog"]["ask_role"] == "Delivery Lead"
    assert "project-manifest.risk_tier" not in fields      # set, not TBD
    assert "project-manifest.authoritative_systems.source_code" not in fields


def test_stub_becomes_gap_and_ledger_is_written(tmp_path):
    root = _repo(tmp_path / "g", MANIFEST, stub=True)
    gaps.run(root)
    rows = [json.loads(x) for x in (root / "ledger" / "gaps.jsonl").read_text(encoding="utf-8").splitlines()]
    stub = [r for r in rows if r["field"].endswith("risk-appetite-stub.md")]
    assert stub and stub[0]["ask_role"] == "Security Lead" and stub[0]["open_item"] == "OI-008"


def test_missing_source_is_a_gap_and_external_source_is_not(tmp_path):
    extra = ""
    root = _repo(tmp_path / "g", MANIFEST)
    p = root / "projects" / "p1" / "00-governance" / "x.md"
    p.write_text('---\nid: Y\nowner_role: "Product Owner"\nsources:\n  - "docs/missing.docx"\n'
                 '  - "crossroads@8c55357:docs/a.md"\n---\nSee docs/missing.docx, which OI-029 needs.\n', encoding="utf-8")
    found = {g["field"]: g for g in gaps.run(root)}
    assert "missing-source:docs/missing.docx" in found
    assert found["missing-source:docs/missing.docx"]["open_item"] == "OI-029"
    assert not any("crossroads" in f for f in found)


def test_open_decisions_are_gaps_once_per_field(tmp_path):
    root = _repo(tmp_path / "g", MANIFEST)
    proj = root / "projects" / "p1" / "08-evidence-decisions"
    (proj / "decisions").mkdir(parents=True)
    (proj / "open-decisions.csv").write_text(
        "ID,Status,Resolution,Owner\nOD-13,Open,,Product Owner\nOD-14,Resolved,yes,Product Owner\n", encoding="utf-8")
    (proj / "decisions" / "od-13.md").write_text(
        "---\nid: OD-13\ndecision_status: Open\nowner_role: \"Product Owner\"\n---\nbody\n", encoding="utf-8")
    found = [g for g in gaps.run(root) if g["field"].startswith("decision:")]
    assert [g["field"] for g in found] == ["decision:OD-13"]
    # seen_in_sources is SRC- ids only (gap.schema.json); path-only cites stay out of the ledger field
    assert isinstance(found[0]["seen_in_sources"], list)


def test_register_adds_oi_rows_for_gaps_without_one(tmp_path):
    root = _repo(tmp_path / "g", MANIFEST.replace("  backlog: TBD                 # OI-005", "  backlog: TBD"))
    gaps.run(root, register=True)
    text = (root / "projects" / "p1" / "00-governance" / "open-items-register.md").read_text(encoding="utf-8")
    assert "| OI-002 |" in text and "Gap GAP-" in text
    assert "| Open |" in text


def _sample_recall(root):
    found = gaps.run(root)
    got = {g["open_item"] for g in found if g.get("open_item")}
    register = {o["id"] for o in grlib.read_open_items(root)
                if o["status"].lower().startswith("open") and "resolved" not in o["status"].lower()}
    return got, register


@needs_sample
def test_sample_deterministic_items_are_found(tmp_path):
    """The items the deterministic rules can reach from the sample: TBD manifest fields, stub banners,
    and the placeholder for the threat model. Every other register item needs the explorer agents."""
    root = copy_sample(tmp_path)
    got, _ = _sample_recall(root)
    must_find = {"OI-004", "OI-005", "OI-006", "OI-024", "OI-025"}
    assert must_find <= got


@needs_sample
@pytest.mark.xfail(strict=True, reason="SPEC exit criterion: recall >=95% needs the explorer agents (phase 3); "
                                       "deterministic rules reach about 13% of open register items")
def test_sample_recall_target(tmp_path):
    root = copy_sample(tmp_path)
    got, register = _sample_recall(root)
    assert len(got & register) / len(register) >= 0.95


def test_explorer_gaps_are_ingested_and_malformed_ones_skipped(tmp_path):
    root = _repo(tmp_path / "g", MANIFEST)
    (root / "ledger" / "explorer").mkdir(parents=True)
    payload = {
        "slice": "SRC-012#Risk",
        "claims": [{"text": "x", "kind": "risk-claim", "tier": "document-says", "citations": ["SRC-012:a.md#risk"]}],
        "gaps": [
            {"field": "regulatory-scope", "why": "Scope 'to confirm' with Legal (OI-027).", "ask_role": "Privacy/Compliance Lead",
             "priority": "H", "citations": ["SRC-012:a.md#risk"]},
            {"field": "bad-priority", "why": "x", "ask_role": "Product Owner", "priority": "Z", "citations": []},
            {"field": "person", "why": "x", "ask_role": "jane smith", "priority": "M", "citations": []},
        ],
    }
    (root / "ledger" / "explorer" / "SRC-012.json").write_text(json.dumps(payload), encoding="utf-8")
    (root / "ledger" / "explorer" / "broken.json").write_text("{not json", encoding="utf-8")
    ex, skipped = gaps.explorer_gaps(root, root / "projects" / "p1")
    assert skipped == 3  # two malformed entries and one unreadable file
    assert [g["field"] for g in ex] == ["regulatory-scope"]
    assert ex[0]["open_items"] == ["OI-027"] and ex[0]["seen_in"] == "SRC-012:a.md#risk"
    found = {g["field"] for g in gaps.run(root)}
    assert "regulatory-scope" in found
