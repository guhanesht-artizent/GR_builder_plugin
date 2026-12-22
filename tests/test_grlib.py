"""Shared helpers: front matter, markdown scan, tables, IDs."""
from __future__ import annotations

import grlib


def test_front_matter_split_and_line_numbers():
    fm = grlib.split_front_matter("---\na: 1\nb: 2026-01-02\n---\n# H\n")
    assert fm.present and fm.data == {"a": 1, "b": "2026-01-02"} and fm.body_line == 5
    assert grlib.fm_key_line(fm.text, "b") == 3
    assert not grlib.split_front_matter("# H\n").present
    assert grlib.split_front_matter("---\na: [\n---\n").error


def test_front_matter_crlf():
    fm = grlib.split_front_matter("---\r\na: 1\r\n---\r\n# H\r\n")
    assert fm.data == {"a": 1}


def test_scan_ignores_code_and_comments():
    body = "# T\n\n## A\n\n| ID | x |\n| --- | --- |\n| 1 | a |\n\n```\n## Not\n| ID |\n```\n<!--\n## Hidden\n| ID |\n-->\n## B\n"
    hs, ts = grlib.scan_markdown(body)
    assert [h.text for h in hs] == ["T", "A", "B"]
    assert len(ts) == 1 and ts[0].heading == "A" and ts[0].rows == [(7, ["1", "a"])]


def test_split_row_and_slug():
    assert grlib.split_row("| a | b \\| c | d |") == ["a", "b \\| c", "d"]
    assert grlib.slugify("1. Source documents → golden-repo artifacts") == "1-source-documents--golden-repo-artifacts"


def test_next_id_and_table_helpers():
    assert grlib.next_id("SRC", [], 3) == "SRC-001"
    assert grlib.next_id("SRC", ["SRC-009", "SRC-010"], 3) == "SRC-011"
    assert grlib.next_id("OI", ["OI-999"], 3) == "OI-1000"
    text = grlib.ensure_table("# T\n\n## S\n\nTBD\n\n## Z\n\nTBD\n", "S", ["A", "B"])
    text = grlib.append_table_row(text, "S", ["1", "x|y"])
    assert "| A | B |\n| --- | --- |\n| 1 | x\\|y |" in text and text.endswith("## Z\n\nTBD\n")
    assert grlib.ensure_table(text, "S", ["A", "B"]) == text  # idempotent


def test_looks_like_role():
    roles = grlib.load_roles()
    assert grlib.looks_like_role("Security Lead", roles) and grlib.looks_like_role("Relationship Manager", roles)
    assert not grlib.looks_like_role("Jane Smith", roles)
