"""T1.3 intake: lint -> hash -> byte-for-byte copy -> register -> evidence index."""
from __future__ import annotations

import hashlib

import grlib
import intake
import validate
from helpers import FIX, good_doc, findings, codes

GOOD = FIX / "inputs" / "good"
BAD = FIX / "inputs" / "bad"


def test_registers_a_document(golden, tmp_path):
    src = good_doc(tmp_path)
    res = intake.intake(golden, [src], received="2026-12-01")
    assert [r["id"] for r in res["registered"]] == ["SRC-001"] and not res["rejected"]
    stored = golden / "projects/ri/08-evidence-decisions/source-documents/document.md"
    assert stored.read_bytes() == src.read_bytes()  # byte-for-byte
    entry = grlib.load_register(golden)[0]
    assert entry["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
    assert entry == {**entry, "type": "document", "received": "2026-12-01", "lint": "pass", "provided_by_role": "Product Owner",
                     "classification": "confidential", "supersedes": None,
                     "stored_at": "projects/ri/08-evidence-decisions/source-documents/document.md"}
    assert entry["tables"] == [{"heading": "User Stories", "id_column": "Story ID", "rows": 2},
                               {"heading": "Use Cases", "id_column": "UC ID", "rows": 1}]
    assert grlib.source_entry_errors(entry) == []


def test_crlf_original_is_preserved_exactly(golden, tmp_path):
    src = tmp_path / "crlf.md"
    src.write_bytes(good_doc(tmp_path, "tmp.md").read_text(encoding="utf-8").replace("\n", "\r\n").encode())
    assert intake.intake(golden, [src])["registered"]
    assert (golden / "projects/ri/08-evidence-decisions/source-documents/crlf.md").read_bytes() == src.read_bytes()


def test_writes_evidence_index_row(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)], received="2026-12-01")
    idx = (golden / "projects/ri/08-evidence-decisions/evidence-index.md").read_text(encoding="utf-8")
    sha = grlib.load_register(golden)[0]["sha256"]
    assert "| Source | Original (intake name) | Kept at | SHA-256 | Type | Received |" in idx
    assert f"| SRC-001 | document.md | [document.md](source-documents/document.md) | `{sha}` | document | 2026-12-01 |" in idx
    assert "\nTBD\n" in idx.split("## 2.")[1]  # other sections untouched


def test_all_four_types_are_registered(golden, tmp_path):
    (golden / "questionnaires").mkdir()
    (golden / "questionnaires" / "QP-SEC-01.md").write_text("Q-SEC-01\nQ-SEC-02\n", encoding="utf-8")
    doc = good_doc(tmp_path)
    dec = tmp_path / "decision.md"
    dec.write_text((GOOD / "decision.md").read_text(encoding="utf-8").replace("OI-004", "OI-001"), encoding="utf-8")
    files = [doc, dec, GOOD / "answers.md", GOOD / "reference.md"]
    res = intake.intake(golden, files)
    assert not res["rejected"], res["rejected"]
    reg = grlib.load_register(golden)
    assert [e["type"] for e in reg] == ["document", "decision", "answers", "reference"]
    assert "provided_by_role" not in reg[3] and reg[2]["provided_by_role"] == "Security Lead"
    rep = validate.run_all(golden, offline=True)
    assert rep["blocked"] is False, [f for f in rep["findings"] if f["severity"] == "block"][:5]


def test_failing_input_is_not_stored_or_registered(golden, tmp_path, capsys):
    rc = intake.main(["--repo", str(golden), str(BAD / "document-ragged-row.md")])
    assert rc == 1
    cap = capsys.readouterr()
    assert "row has 2 cells" in cap.out and "lint failed, not stored" in cap.err  # problems on stdout as file:line: message
    assert grlib.load_register(golden) == []
    assert not list((golden / "projects/ri/08-evidence-decisions/source-documents").glob("*.md"))


def test_rejection_prints_lint_lines(golden, capsys):
    intake.main(["--repo", str(golden), str(BAD / "document-dup-id.md")])
    assert "duplicate ID 'US-A1-1'" in capsys.readouterr().out


def test_unknown_affects_is_rejected_against_the_repo(golden):
    res = intake.intake(golden, [BAD / "decision-unknown-affects.md"])
    assert res["rejected"] and any("US-Z9-9" in i for i in res["rejected"][0]["issues"])


def test_decision_can_affect_ids_from_a_document_in_the_same_batch(golden, tmp_path):
    dec = tmp_path / "decision.md"
    dec.write_text((GOOD / "decision.md").read_text(encoding="utf-8").replace("OI-004", "OI-001"), encoding="utf-8")
    res = intake.intake(golden, [good_doc(tmp_path), dec])
    assert len(res["registered"]) == 2 and not res["rejected"]


def test_identical_bytes_are_skipped(golden, tmp_path):
    src = good_doc(tmp_path)
    intake.intake(golden, [src])
    again = intake.intake(golden, [src])
    assert again["skipped"] and "SRC-001" in again["skipped"][0]["reason"]
    assert len(grlib.load_register(golden)) == 1


def test_same_name_different_content_gets_a_suffix(golden, tmp_path):
    a = good_doc(tmp_path)
    intake.intake(golden, [a])
    a.write_text(a.read_text(encoding="utf-8") + "\n## More\n\nMore text.\n", encoding="utf-8")
    intake.intake(golden, [a])
    names = sorted(e["stored_at"].rsplit("/", 1)[1] for e in grlib.load_register(golden))
    assert names == ["document-SRC-002.md", "document.md"]


def test_supersede_archives_the_old_original(golden, tmp_path):
    old = good_doc(tmp_path, "v1.md")
    intake.intake(golden, [old])
    v2 = tmp_path / "v2.md"
    v2.write_text(old.read_text(encoding="utf-8").replace("supersedes: null", "supersedes: SRC-001")
                  + "\n## Addendum\n\nChanged.\n", encoding="utf-8")
    res = intake.intake(golden, [v2])
    assert res["registered"][0]["id"] == "SRC-002" and not res["rejected"]
    reg = {e["id"]: e for e in grlib.load_register(golden)}
    assert reg["SRC-001"]["superseded_by"] == "SRC-002"
    assert reg["SRC-001"]["stored_at"] == "projects/ri/09-archive/source-documents/v1.md"
    assert (golden / reg["SRC-001"]["stored_at"]).read_bytes() == old.read_bytes()
    assert not (golden / "projects/ri/08-evidence-decisions/source-documents/v1.md").exists()
    assert "09-archive/source-documents/v1.md" in (golden / "projects/ri/08-evidence-decisions/evidence-index.md").read_text(encoding="utf-8")
    rep = validate.run_all(golden, offline=True)
    assert rep["blocked"] is False, [f for f in rep["findings"] if f["severity"] == "block"][:5]


def test_supersedes_unknown_source_is_rejected(golden, tmp_path):
    bad = tmp_path / "x.md"
    bad.write_text(good_doc(tmp_path, "t.md").read_text(encoding="utf-8").replace("supersedes: null", "supersedes: SRC-077"), encoding="utf-8")
    res = intake.intake(golden, [bad])
    assert res["rejected"] and "SRC-077" in res["rejected"][0]["issues"][0]
    assert grlib.load_register(golden) == []


def test_product_scope(golden, tmp_path):
    res = intake.intake(golden, [good_doc(tmp_path)], product="abs")
    assert res["registered"][0]["stored_at"] == "products/abs/evidence/source-documents/document.md"
    readme = (golden / "products/abs/evidence/README.md").read_text(encoding="utf-8")
    assert "## Source documents" in readme and "SRC-001" in readme


def test_needs_project_when_several(tmp_path):
    import scaffold
    g = tmp_path / "g"
    scaffold.scaffold(g, "GR-M-001", "M", "2026.1", [scaffold.Product("PROD-A-001", "a", "A")],
                      [scaffold.Project("PRJ-B-001", "b", "B", "a"), scaffold.Project("PRJ-C-001", "c", "C", "a")])
    import pytest
    with pytest.raises(ValueError, match="2 projects"):
        intake.intake(g, [good_doc(tmp_path)])
    assert intake.intake(g, [good_doc(tmp_path)], project="c")["registered"]


def test_not_a_golden_repo(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="not a golden repo"):
        intake.intake(tmp_path, [good_doc(tmp_path)])


def test_register_is_valid_and_validators_pass_after_intake(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    assert findings(golden, "V2") == [] and findings(golden, "V3") == []
