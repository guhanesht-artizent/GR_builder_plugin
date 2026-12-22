"""T1.5 validate.py: V1, V2, V3, V5, V6 each block on what SPEC §8 says; JSON + text report; exit codes."""
from __future__ import annotations

import json
import re

import pytest

import grlib
import intake
import pin
import validate
from conftest import needs_git
from helpers import FIX, append, codes, edit, findings, good_doc

PJ = "projects/ri"
REG = f"{PJ}/00-governance/open-items-register.md"


def blocks(root, layer, **kw):
    return codes(findings(root, layer, **kw), "block")


# ------------------------------------------------------------------ V1 structure

def test_v1_clean(golden):
    assert findings(golden, "V1") == []


def test_v1_missing_file_and_folder(golden):
    (golden / PJ / "00-governance" / "approval-log.md").unlink()
    (golden / "products/abs/models/.gitkeep").unlink()
    (golden / "products/abs/models").rmdir()
    fs = findings(golden, "V1")
    assert {"missing-file", "missing-dir"} <= codes(fs, "block")
    assert any("approval-log.md" in f["path"] for f in fs)


def test_v1_listed_project_without_directory(golden):
    import shutil
    shutil.rmtree(golden / PJ)
    assert "missing-dir" in blocks(golden, "V1")


def test_v1_schema_and_vocabulary(golden):
    edit(golden / "global/01-company/risk-appetite.md", "status: draft", "status: bogus")
    edit(golden / PJ / "project-manifest.yaml", "status: draft", "status: bogus")
    fs = [f for f in findings(golden, "V1") if f["code"] == "schema"]
    assert any(f["path"].endswith("risk-appetite.md") and "status" in f["message"] for f in fs)
    assert any(f["path"].endswith("project-manifest.yaml") for f in fs)


def test_v1_front_matter_missing_or_broken(golden):
    (golden / PJ / "extra.md").write_text("# no front matter\n", encoding="utf-8")
    (golden / PJ / "broken.md").write_text("---\nid: [unclosed\n---\n\n# x\n", encoding="utf-8")
    assert {"no-front-matter", "bad-front-matter"} <= blocks(golden, "V1")


def test_v1_duplicate_ids(golden):
    dup = grlib.split_front_matter((golden / "global/01-company/risk-appetite.md").read_text(encoding="utf-8")).data["id"]
    edit(golden / "global/01-company/policy-index.md", "id: GLB-CO-005", f"id: {dup}")
    assert "dup-id" in blocks(golden, "V1")


def test_v1_duplicate_open_item_in_one_register(golden):
    row = next(ln for ln in (golden / REG).read_text(encoding="utf-8").splitlines() if ln.startswith("| OI-001"))
    append(golden / REG, row + "\n")
    assert "dup-id" in blocks(golden, "V1")


def test_v1_broken_links_and_placeholders(golden):
    append(golden / PJ / "README.md", "\nSee [gone](nope/missing.md) and [ok](00-governance/approval-log.md#nope).\n"
                                      "Ignored: `[x](no.md)`\n\n```\n[y](no2.md)\n```\n{{leftover}}\n")
    fs = findings(golden, "V1")
    assert [f["message"] for f in fs if f["code"] == "broken-link"] == ["link target 'nope/missing.md' does not exist"]
    assert "broken-anchor" in codes(fs, "warn") and "unfilled-placeholder" in codes(fs, "block")


def test_v1_not_a_golden_repo(tmp_path):
    assert blocks(tmp_path, "V1") == {"not-a-golden-repo"}


# ------------------------------------------------------------------ V2 source integrity

def test_v2_original_modified_or_missing(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    stored = golden / "projects/ri/08-evidence-decisions/source-documents/document.md"
    stored.write_bytes(stored.read_bytes() + b"\ntampered\n")
    assert "original-modified" in blocks(golden, "V2")
    stored.unlink()
    assert "missing-original" in blocks(golden, "V2")


def test_v2_register_entry_problems(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    reg = grlib.load_register(golden)
    reg[0]["sha256"] = "z" * 64
    (golden / "sources.yaml").write_text(grlib.dump_yaml(reg), encoding="utf-8")
    assert "bad-entry" in blocks(golden, "V2")


def test_v2_short_sha_anywhere_is_blocked(golden):
    append(golden / PJ / "README.md", "\nPinned at commit `8c55357`.\n\nSee crossroads@8c55357:docs/x.md\n")
    fs = [f for f in findings(golden, "V2") if f["code"] == "short-sha"]
    assert len(fs) == 2
    append(golden / PJ / "README.md", "\nFull: " + "c" * 40 + "\n")
    assert len([f for f in findings(golden, "V2") if f["code"] == "short-sha"]) == 2


def test_v2_sources_must_resolve(golden):
    p = golden / "global/01-company/risk-appetite.md"
    edit(p, "sources: []", 'sources:\n  - "global/01-company/does-not-exist.md"\n  - "SRC-042:x.md#h"\n  - "free text source"\n'
                             '  - "global/01-company/policy-index.md#top"\n  - "repo@abc1234:src/a.py"')
    fs = findings(golden, "V2")
    assert {"unresolved-source", "unknown-src", "short-sha"} <= codes(fs, "block")
    assert "free-text-source" in codes(fs, "warn")
    assert len([f for f in fs if f["code"] == "unresolved-source"]) == 1


def test_v2_source_original_needs_a_hash(golden):
    edit(golden / "global/01-company/risk-appetite.md", "provenance: stub", "provenance: source-original")
    assert "unhashed-copy" in blocks(golden, "V2")
    edit(golden / "global/01-company/risk-appetite.md", "provenance: source-original", "provenance: source-original\nsource_sha256: " + "a" * 64)
    assert "unhashed-copy" not in blocks(golden, "V2")


def test_v2_hash_table_mismatch_and_unhashed_reference(golden):
    sd = golden / PJ / "08-evidence-decisions" / "source-documents"
    (sd / "orig.docx").write_bytes(b"binary original")
    good = grlib.sha256_file(sd / "orig.docx")
    (sd / "README.md").write_text("# Originals\n", encoding="utf-8")
    append(sd / "README.md", f"\n| File | SHA-256 |\n| --- | --- |\n| [orig.docx](orig.docx) | `{good}` |\n")
    assert "hash-mismatch" not in blocks(golden, "V2") and "unhashed-original" not in blocks(golden, "V2")
    edit(sd / "README.md", good, "0" * 64)
    assert "hash-mismatch" in blocks(golden, "V2")
    append(sd / "README.md", "\n| Portal page | SHA-256 |\n| --- | --- |\n| guide | Web page. Not pinned. |\n")
    assert "unhashed-reference" in blocks(golden, "V2")


def test_v2_original_without_any_hash(golden):
    (golden / PJ / "08-evidence-decisions" / "source-documents" / "stray.xlsx").write_bytes(b"x")
    assert "unhashed-original" in blocks(golden, "V2")


def test_v2_superseded_must_be_archived(golden, tmp_path):
    old = good_doc(tmp_path, "v1.md")
    intake.intake(golden, [old])
    reg = grlib.load_register(golden)
    reg.append({**reg[0], "id": "SRC-002", "sha256": "b" * 64, "stored_at": reg[0]["stored_at"].replace("v1", "v2"), "supersedes": "SRC-001"})
    reg[0]["superseded_by"] = "SRC-002"
    (golden / "sources.yaml").write_text(grlib.dump_yaml(reg), encoding="utf-8")
    assert "superseded-not-archived" in blocks(golden, "V2")


@needs_git
def test_v2_unreachable_repo_needs_an_open_item(golden):
    pin.pin(golden, "https://127.0.0.1:1/x/y.git", commit="d" * 40, name="y")
    assert not blocks(golden, "V2")
    edit(golden / REG, "Code repo unreachable", "Something else")  # OI id still exists
    assert not blocks(golden, "V2")
    reg = grlib.load_register(golden)
    reg[0]["open_item"] = "OI-099"
    (golden / "sources.yaml").write_text(grlib.dump_yaml(reg), encoding="utf-8")
    assert "unreachable-without-oi" in blocks(golden, "V2")


def test_v2_repo_named_in_a_table_but_unreachable(golden, monkeypatch):
    append(golden / PJ / "README.md", "\n| Item | Value |\n| --- | --- |\n| Repository | `git.example.invalid/team/code` |\n"
                                      f"| Commit | `{'e' * 40}` |\n")
    monkeypatch.setattr(grlib, "repo_reachable", lambda url, timeout=15: False)
    assert "unreachable-repo" in blocks(golden, "V2", offline=False)
    monkeypatch.setattr(grlib, "repo_reachable", lambda url, timeout=15: True)
    fs = findings(golden, "V2", offline=False)
    assert "unreachable-repo" not in codes(fs) and "repo-not-registered" in codes(fs, "warn")
    assert "repo-not-checked" in codes(findings(golden, "V2", offline=True), "warn")


# ------------------------------------------------------------------ V3 input conformance

def test_v3_clean_after_intake(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    assert findings(golden, "V3") == []


def test_v3_row_count_must_match_register(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    reg = grlib.load_register(golden)
    reg[0]["tables"][0]["rows"] = 99
    (golden / "sources.yaml").write_text(grlib.dump_yaml(reg), encoding="utf-8")
    fs = findings(golden, "V3")
    assert "row-count-mismatch" in codes(fs, "block") and "User Stories:2" in fs[0]["message"]


def test_v3_relints_stored_inputs(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    stored = golden / "projects/ri/08-evidence-decisions/source-documents/document.md"
    stored.write_text(stored.read_text(encoding="utf-8").replace("US-A1-2", "US-A1-1"), encoding="utf-8")
    assert "dup-id" in blocks(golden, "V3")


def test_v3_type_mismatch_and_unregistered_input(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    reg = grlib.load_register(golden)
    reg[0]["type"] = "decision"
    (golden / "sources.yaml").write_text(grlib.dump_yaml(reg), encoding="utf-8")
    assert "type-mismatch" in blocks(golden, "V3")
    (golden / "projects/ri/08-evidence-decisions/source-documents/loose.md").write_text(
        (FIX / "inputs/good/reference.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert "unregistered-input" in codes(findings(golden, "V3"), "warn")


# ------------------------------------------------------------------ V5 no invented facts

def test_v5_clean(golden):
    assert findings(golden, "V5") == []


def test_v5_tbd_needs_an_open_oi(golden):
    text = (golden / REG).read_text(encoding="utf-8")
    (golden / REG).write_text("\n".join(l for l in text.splitlines() if not l.startswith("| OI-")) + "\n", encoding="utf-8")
    fs = findings(golden, "V5")
    assert {"tbd-without-oi", "stub-without-oi"} <= codes(fs, "block")
    assert any("project-manifest.risk_tier" in f["message"] for f in fs)


def test_v5_closed_oi_does_not_cover_a_tbd(golden):
    edit(golden / REG, "| Client-only field: project-manifest.customer | ", "| Client-only field: project-manifest.customer | ")
    text = (golden / REG).read_text(encoding="utf-8")
    text = re.sub(r"(\| OI-001 \|.*)\| Open \|", r"\1| Closed |", text)
    (golden / REG).write_text(text, encoding="utf-8")
    assert any("project-manifest.customer" in f["message"] for f in findings(golden, "V5") if f["code"] == "tbd-without-oi")


def test_v5_client_value_needs_a_client_citation(golden, tmp_path):
    pm = golden / PJ / "project-manifest.yaml"
    edit(pm, "customer: TBD", "customer: Acme Bank")
    assert "uncited-client-field" in blocks(golden, "V5")
    intake.intake(golden, [good_doc(tmp_path)])  # SRC-001, a document
    text = pm.read_text(encoding="utf-8")
    pm.write_text(re.sub(r"customer: Acme Bank\s*# client-only; OI-001", "customer: Acme Bank   # SRC-001:document.md#scope", text), encoding="utf-8")
    assert "uncited-client-field" not in blocks(golden, "V5")
    pm.write_text(pm.read_text(encoding="utf-8").replace("SRC-001:document.md#scope", "SRC-042:x.md#y"), encoding="utf-8")
    assert "unknown-src" in blocks(golden, "V5")


def test_v5_code_and_reference_cannot_set_client_fields(golden, tmp_path):
    pm = golden / PJ / "project-manifest.yaml"
    edit(pm, "risk_tier: TBD", "risk_tier: high")
    intake.intake(golden, [FIX / "inputs/good/reference.md"])  # SRC-001 reference
    text = pm.read_text(encoding="utf-8")
    pm.write_text(re.sub(r"risk_tier: high\s*# client-only; OI-002", "risk_tier: high  # SRC-001:reference.md", text), encoding="utf-8")
    fs = [f for f in findings(golden, "V5") if f["code"] == "client-field-bad-source"]
    assert fs and "reference" in fs[0]["message"]


def test_v5_empty_client_field(golden):
    edit(golden / PJ / "project-manifest.yaml", "deployment_profile: TBD", "deployment_profile: ''")
    assert "empty-client-field" in blocks(golden, "V5")


def test_v5_nested_authoritative_systems(golden):
    edit(golden / PJ / "project-manifest.yaml", "  backlog: TBD", "  backlog: Jira")
    fs = [f for f in findings(golden, "V5") if f["code"] == "uncited-client-field"]
    assert fs and "authoritative_systems.backlog" in fs[0]["message"]


def test_v5_stub_must_stay_a_stub(golden):
    p = golden / "global/01-company/risk-appetite.md"
    append(p, "\nThe bank accepts moderate credit risk.\n")
    fs = [f for f in findings(golden, "V5") if f["code"] == "stub-has-content"]
    assert fs and fs[0]["path"].endswith("risk-appetite.md")
    p.write_text(p.read_text(encoding="utf-8").replace("status: draft", "status: proposed"), encoding="utf-8")
    assert "stub-not-draft" in blocks(golden, "V5")


def test_v5_client_only_artifact_from_code_or_uncited(golden, tmp_path):
    p = golden / "global/01-company/risk-appetite.md"
    edit(p, "provenance: stub", "provenance: derived-from-code")
    assert "client-field-from-code" in blocks(golden, "V5")
    edit(p, "provenance: derived-from-code", "provenance: ai-drafted")
    assert "uncited-client-field" in codes(findings(golden, "V5"), "warn")  # no register yet: cannot resolve citations
    intake.intake(golden, [good_doc(tmp_path)])
    assert "uncited-client-field" in blocks(golden, "V5")
    edit(p, "sources: []", 'sources:\n  - "SRC-001:document.md#scope"')
    assert "uncited-client-field" not in blocks(golden, "V5")


def test_v5_approved_needs_an_approval_log_entry(golden):
    charter = golden / PJ / "00-governance/project-charter.md"
    ident = grlib.split_front_matter(charter.read_text(encoding="utf-8")).data["id"]
    edit(charter, "status: draft", "status: approved")
    fs = [f for f in findings(golden, "V5") if f["code"] == "approved-without-approval-log"]
    assert fs and ident in fs[0]["message"]
    append(golden / PJ / "00-governance/approval-log.md", f"\n| {ident} | approved | Product Owner |\n")
    assert "approved-without-approval-log" not in blocks(golden, "V5")
    edit(golden / PJ / "project-manifest.yaml", "status: draft", "status: approved")
    assert "approved-without-approval-log" in blocks(golden, "V5")
    # the front matter of the log (applies_to: the project id) is not an approval
    assert any("PRJ-RI-V1-001" in f["message"] for f in findings(golden, "V5") if f["code"] == "approved-without-approval-log")


def test_v5_regulatory_content_needs_the_legal_banner(golden):
    reg = golden / PJ / "00-governance/regulatory-assessment.md"
    fm = ('---\nid: RI-V1-090\ntitle: "Assessment"\nartifact_type: regulatory-assessment\nstatus: draft\nowner_role: "Privacy/Compliance Lead"\n'
          'approver_roles:\n  - "Privacy/Compliance Lead"\napplies_to:\n  - "PRJ-RI-V1-001"\ndata_classification: confidential\n'
          'effective_date: null\nreview_due: null\nsupersedes: []\nsource_of_truth: golden-repo\nprovenance: ai-drafted\nsources:\n  - "SRC-001:document.md"\n---\n\n# Assessment\n\n')
    reg.write_text(fm + "Applies: GLBA.\n", encoding="utf-8")
    assert "missing-legal-banner" in blocks(golden, "V5")
    reg.write_text(fm + "> Regulatory content must be reviewed by the Legal team before it is relied on.\n\nApplies: GLBA.\n", encoding="utf-8")
    assert "missing-legal-banner" not in blocks(golden, "V5")


# ------------------------------------------------------------------ V6 guardrails

@pytest.mark.parametrize("text,kind", [
    ("password: Hunter2Secret!", "secret"), ("card 4111 1111 1111 1111", "pan"),
    ("Owner: Jane Smith", "person-name"), ("write to jane@bigbank.com", "email"),
    ("Account number: 123456789012", "account"),
])
def test_v6_blocks_leakage(golden, text, kind):
    append(golden / PJ / "README.md", f"\n{text}\n")
    fs = [f for f in findings(golden, "V6") if f["severity"] == "block"]
    assert [f["code"] for f in fs] == [kind] and fs[0]["path"].endswith("projects/ri/README.md")


def test_v6_person_name_in_a_role_field(golden):
    edit(golden / "global/01-company/risk-appetite.md", 'owner_role: "Golden Repo Steward"', 'owner_role: "Jane Smith"')
    assert "person-name" in blocks(golden, "V6")


def test_v6_originals_are_warnings_not_blocks(golden, tmp_path):
    doc = good_doc(tmp_path)
    doc.write_text(doc.read_text(encoding="utf-8") + "\n## Note\n\nCard 4111 1111 1111 1111 appeared.\n", encoding="utf-8")
    intake.intake(golden, [doc])
    fs = findings(golden, "V6")
    assert codes(fs, "warn") == {"pan"} and not codes(fs, "block")


def test_v6_placeholders_are_fine(golden):
    append(golden / PJ / "README.md", "\npassword: <redacted>\napi_key: ${KEY}\nOwner: Product Owner\n")
    assert findings(golden, "V6") == []


# ------------------------------------------------------------------ report + CLI

def test_report_and_exit_codes(golden, tmp_path, capsys):
    out_json, out_txt = tmp_path / "r.json", tmp_path / "r.txt"
    assert validate.main([str(golden), "--offline", "--json", str(out_json), "--text", str(out_txt)]) == 0
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["blocked"] is False and set(rep["layers"]) == {"V1", "V2", "V3", "V5", "V6"}
    assert all(s["status"] == "pass" for s in rep["layers"].values())
    assert "RESULT: ok" in out_txt.read_text(encoding="utf-8")
    append(golden / PJ / "README.md", "\npassword: Hunter2Secret!\n")
    assert validate.main([str(golden), "--offline", "--json", str(out_json)]) == 1
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["blocked"] and rep["layers"]["V6"]["status"] == "block"
    text = capsys.readouterr().out
    assert "RESULT: BLOCKED" in text and "projects/ri/README.md:" in text and "Hunter2" not in text


def test_layer_selection_and_bad_args(golden, capsys):
    rep = validate.run_all(golden, ["V1", "V6"], offline=True)
    assert set(rep["layers"]) == {"V1", "V6"}
    assert validate.main([str(golden), "--layers", "V9"]) == 2
    assert validate.main([str(golden / "nope")]) == 2
