"""Unit tests for slice.py and ledger.py (T3.3 / G6 / P3-4 / P3-5)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import ledger
import slice as sl


def test_slice_markdown_headings_tables_and_fences():
    md = (
        "---\n"
        "source_type: document\n"
        "title: Sample BRD\n"
        "---\n\n"
        "# Overview\n\n"
        "Intro text.\n\n"
        "```bash\n"
        "# not a heading inside fence\n"
        "echo hi\n"
        "```\n\n"
        "## Rules\n\n"
        "| Rule ID | Text |\n"
        "| --- | --- |\n"
        "| R-1 | 60 days |\n\n"
        "## Rules\n\n"
        "Second rules section.\n"
    )
    slices = sl.slice_markdown(md, source_id="SRC-001", rel_path="docs/brd.md")
    # Tables split into per-row slices (P3-5); anchors include row id.
    assert [s["anchor"] for s in slices] == ["overview", "rules/R-1", "rules-2"]
    assert slices[0]["has_table"] is False
    assert "# not a heading inside fence" in slices[0]["text"]
    assert slices[1]["has_table"] is True
    assert slices[1]["table_row_id"] == "R-1"
    assert slices[1]["slice_id"] == "SRC-001:docs/brd.md#rules/R-1"
    assert slices[2]["slice_id"] == "SRC-001:docs/brd.md#rules-2"


def test_slice_keeps_prose_after_table():
    md = (
        "## Rules\n\n"
        "| Rule ID | Text |\n"
        "| --- | --- |\n"
        "| R-1 | 60 days |\n\n"
        "Risk tier is TBD pending Security Lead confirmation.\n"
    )
    slices = sl.slice_markdown(md, source_id="SRC-001", rel_path="docs/brd.md")
    anchors = [s["anchor"] for s in slices]
    assert "rules/R-1" in anchors
    assert "rules/after" in anchors
    after = next(s for s in slices if s["anchor"] == "rules/after")
    assert "Risk tier is TBD" in after["text"]


def test_slice_markdown_no_headings():
    md = "Just a plain paragraph with no headings.\n"
    slices = sl.slice_markdown(md, source_id="SRC-002", rel_path="notes.md")
    assert len(slices) == 1
    assert slices[0]["anchor"] == "document"
    assert slices[0]["level"] == 0


def test_slice_repo_uses_register_ids_and_skips_invented(tmp_path: Path, golden: Path):
    """P3-5: --repo only slices registered inputs with real SRC ids."""
    import yaml

    proj = next(p for p in (golden / "projects").iterdir() if p.is_dir())
    sd = proj / "08-evidence-decisions" / "source-documents"
    sd.mkdir(parents=True, exist_ok=True)
    doc = sd / "stories.md"
    doc.write_text(
        "---\nsource_type: document\ntitle: Stories\n---\n\n"
        "## User Stories\n\n| Story ID | Summary |\n| --- | --- |\n"
        "| US-A1-1 | First story. |\n| US-N1-2 | Second story. |\n",
        encoding="utf-8",
    )
    # Unregistered file must be ignored
    (sd / "orphan.md").write_text("# Orphan\n\nShould not be sliced.\n", encoding="utf-8")
    rel = doc.relative_to(golden).as_posix()
    (golden / "sources.yaml").write_text(
        yaml.safe_dump([{
            "id": "SRC-022",
            "type": "document",
            "stored_at": rel,
            "sha256": "a" * 64,
            "received": "2026-12-01",
            "provided_by_role": "Product Owner",
            "classification": "confidential",
            "lint": "pass",
        }], sort_keys=False),
        encoding="utf-8",
    )
    slices = sl.slice_project(golden, project_slug=proj.name)
    assert slices
    assert all(s["source_id"] == "SRC-022" for s in slices)
    assert any(s.get("table_row_id") == "US-A1-1" for s in slices)
    assert any(s.get("table_row_id") == "US-N1-2" for s in slices)
    assert not any("orphan" in s["path"] for s in slices)


def test_ledger_merge_gaps_and_closures(tmp_path: Path, golden: Path):
    exp_dir = tmp_path / "explorer"
    exp_dir.mkdir()
    (exp_dir / "a.json").write_text(json.dumps({
        "slice": "SRC-040#Q-SEC-01",
        "claims": [],
        "gaps": [{
            "field": "risk-tier",
            "why": "Risk tier is TBD pending Security Lead.",
            "ask_role": "Security Lead",
            "priority": "H",
            "citations": ["SRC-040:inputs/answers-sec.md#Q-SEC-01"],
            "open_item": "OI-004",
        }],
        "closures": [{"open_item": "OI-004", "status": "closed", "why": "answered"}],
    }), encoding="utf-8")
    gaps, skipped = ledger.merge_explorer_gaps(exp_dir)
    assert skipped == 0
    assert len(gaps) == 1
    assert gaps[0]["id"] == "GAP-001"
    assert gaps[0]["open_item"] == "OI-004"
    assert gaps[0]["seen_in_sources"] == ["SRC-040"]

    import grlib
    reg = next(p for p in (golden / "projects").iterdir() if p.is_dir()) / "00-governance" / "open-items-register.md"
    oid = grlib.add_open_item(reg, "Risk tier", "needed", "Security Lead", "H")
    proj = next(p for p in (golden / "projects").iterdir() if p.is_dir()).name
    n = ledger.apply_closures_to_register(
        golden, [{"open_item": oid, "status": "closed", "why": "answered"}], project=proj
    )
    assert n >= 1
    assert re.search(rf"\|\s*{re.escape(oid)}\s*\|.*\|\s*Closed\s*\|", reg.read_text(encoding="utf-8"))


def test_ledger_merge_dedupe_and_preserve_ids(tmp_path: Path):
    exp_dir = tmp_path / "explorer"
    exp_dir.mkdir()
    (exp_dir / "01.json").write_text(json.dumps({
        "slice": "SRC-001:a.md#s1",
        "claims": [
            {
                "kind": "rule-claim",
                "text": "The activation window is 60 days.",
                "tier": "document-says",
                "citations": ["SRC-001:a.md#s1"],
            },
            {
                "kind": "bad-kind",
                "text": "Should be skipped.",
                "tier": "document-says",
                "citations": ["SRC-001:a.md#s1"],
            },
        ],
        "gaps": [],
    }), encoding="utf-8")
    (exp_dir / "02.json").write_text(json.dumps({
        "slice": "SRC-002:b.md#s2",
        "claims": [
            {
                "kind": "rule-claim",
                "text": "  the activation   window is 60 days. ",
                "tier": "document-says",
                "citations": ["SRC-002:b.md#s2"],
            },
            {
                "kind": "system-claim",
                "text": "Export already exists.",
                "tier": "document-says",
                "citations": ["SRC-002:b.md#s2"],
            },
        ],
        "gaps": [],
    }), encoding="utf-8")

    claims, skipped = ledger.merge_explorer_outputs(exp_dir)
    assert skipped == 1
    assert len(claims) == 2
    assert claims[0]["id"] == "CLM-0001"
    assert claims[0]["citations"] == ["SRC-001:a.md#s1", "SRC-002:b.md#s2"]
    assert claims[1]["id"] == "CLM-0002"

    # Re-run with existing claims.jsonl preserves CLM-0001/0002 and assigns CLM-0003
    out_jsonl = tmp_path / "claims.jsonl"
    ledger.write_jsonl(out_jsonl, claims)

    exp_dir2 = tmp_path / "explorer2"
    exp_dir2.mkdir()
    (exp_dir2 / "03.json").write_text(json.dumps({
        "slice": "SRC-003:c.md#s3",
        "claims": [
            {
                "kind": "term-claim",
                "text": "FI means Financial Institution.",
                "tier": "document-says",
                "citations": ["SRC-003:c.md#s3"],
            }
        ],
    }), encoding="utf-8")

    claims2, skipped2 = ledger.merge_explorer_outputs(exp_dir2, existing_path=out_jsonl)
    assert skipped2 == 0
    assert [c["id"] for c in claims2] == ["CLM-0001", "CLM-0002", "CLM-0003"]
