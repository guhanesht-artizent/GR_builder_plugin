"""Unit tests for slice.py and ledger.py (T3.3 / G6)."""
from __future__ import annotations

import json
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
    assert [s["anchor"] for s in slices] == ["overview", "rules", "rules-2"]
    assert slices[0]["has_table"] is False
    assert "# not a heading inside fence" in slices[0]["text"]
    assert slices[1]["has_table"] is True
    assert slices[1]["slice_id"] == "SRC-001:docs/brd.md#rules"
    assert slices[2]["slice_id"] == "SRC-001:docs/brd.md#rules-2"


def test_slice_markdown_no_headings():
    md = "Just a plain paragraph with no headings.\n"
    slices = sl.slice_markdown(md, source_id="SRC-002", rel_path="notes.md")
    assert len(slices) == 1
    assert slices[0]["anchor"] == "document"
    assert slices[0]["level"] == 0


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
