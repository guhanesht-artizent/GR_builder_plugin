"""gap_triage.py (party/route, answered_by, groups) and lint_questionnaire.py."""
from __future__ import annotations

import json

import gap_triage
import lint_questionnaire

RAID = """# Sheet: Actions

#### Sheet: Actions (table 1)

| ID | Action | Category | Owner | Status |
| --- | --- | --- | --- | --- |
| AC-01 | Share the formula sheet | Technical | Saeb | Open |
| AC-02 | Share story workflow states | Technical | Roby | Open |
"""
CITE1 = "SRC-010:raid.md#sheet-actions-table-1/AC-01"
CITE2 = "SRC-010:raid.md#sheet-actions-table-1/AC-02"


def _repo(tmp_path, profile: str = ""):
    (tmp_path / "raid.md").write_text(RAID, encoding="utf-8")
    if profile:
        (tmp_path / "gr-profile.yaml").write_text(profile, encoding="utf-8")
    (tmp_path / "ledger").mkdir()
    return tmp_path


PROFILE = "client: Brycer\ndelivery_org: Artizent\ndelivery_people: [Saeb]\nclient_people: [Roby]\n"


def test_owner_column_routes_delivery_owned_gaps_away_from_client(tmp_path):
    repo = _repo(tmp_path, PROFILE)
    gaps = [
        {"field": "formula-signoff", "why": "formula sheet not signed off", "open_items": [], "_citations": [CITE1]},
        {"field": "workflow-states", "why": "workflow states missing", "open_items": [], "_citations": [CITE2]},
    ]
    gap_triage.triage(repo, gaps)
    assert gaps[0]["party"] == "delivery" and gaps[0]["route"] == "delivery-actions"
    assert gaps[1]["party"] == "client" and gaps[1]["route"] == "questionnaire"


def test_without_profile_everything_stays_client_product(tmp_path):
    repo = _repo(tmp_path)
    g = [{"field": "x", "why": "retention period unknown", "open_items": [], "_citations": [CITE1]}]
    gap_triage.triage(repo, g)
    assert g[0]["route"] == "questionnaire"


def test_engagement_sources_and_product_terms(tmp_path):
    repo = _repo(tmp_path, PROFILE + "engagement_sources: [SRC-010]\nproduct_terms: [hotfix]\n")
    g = [
        {"field": "workshop", "why": "workshop dates not locked", "open_items": [], "_citations": [CITE2]},
        {"field": "hotfix-label", "why": "which label marks a hotfix", "open_items": [], "_citations": [CITE2]},
    ]
    gap_triage.triage(repo, g)
    assert g[0]["route"] == "raid"
    assert g[1]["route"] == "questionnaire"


def test_answered_by_needs_subject_overlap_not_status_words(tmp_path):
    repo = _repo(tmp_path)
    claims = [
        {"id": "CLM-0001", "kind": "decision-claim", "text": "Hotfix stories carry the bugfix regression label."},
        {"id": "CLM-0002", "kind": "requirement-claim", "text": "AC-09 Closed; due date TBC."},
    ]
    (repo / "ledger" / "claims.jsonl").write_text("".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8")
    g = [
        {"field": "hotfix-label", "why": "which label marks hotfix stories: bugfix regression?", "open_items": []},
        {"field": "ac-49.due-date", "why": "Due date is TBC while status is Open.", "open_items": []},
    ]
    gap_triage.triage(repo, g)
    assert g[0]["answered_by"] == ["CLM-0001"]
    assert "answered_by" not in g[1]


def test_groups_by_shared_open_item_or_row(tmp_path):
    g = [
        {"open_items": ["OI-001"], "_citations": []},
        {"open_items": ["OI-001"], "_citations": [CITE1]},
        {"open_items": [], "_citations": [CITE1 + ""]},
        {"open_items": ["OI-009"], "_citations": [CITE2]},
    ]
    gap_triage.group_gaps(g)
    assert g[0]["group"] == g[1]["group"] == g[2]["group"]
    assert "group" not in g[3]


PACK = """---
id: QP-GOV-01
answered_by_role: "Product Owner"
---

## Q-GOV-01
What does this row mean?
Gaps: GAP-001

## Q-GOV-02
Which label marks a hotfix?
Gaps: GAP-001, GAP-002
"""


def test_lint_blocks_deictic_duplicate_and_misrouted(tmp_path):
    (tmp_path / "ledger").mkdir()
    (tmp_path / "questionnaires").mkdir()
    rows = [{"id": "GAP-001", "route": "questionnaire"}, {"id": "GAP-002", "route": "delivery-actions"}]
    (tmp_path / "ledger" / "gaps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (tmp_path / "questionnaires" / "QP-GOV-01.md").write_text(PACK, encoding="utf-8")
    rules = {f["rule"] for f in lint_questionnaire.lint(tmp_path) if f["severity"] == "block"}
    assert rules == {"Q1", "Q2", "Q3"}
    assert lint_questionnaire.main(["--repo", str(tmp_path)]) == 1


def test_consumer_needs_flag_only_uncovered(tmp_path):
    (tmp_path / "ledger").mkdir()
    claims = [{"id": "CLM-0001", "text": "New work targets the C# backend and the React frontend."},
              {"id": "CLM-0002", "text": "Tests use xUnit and Playwright."}]
    (tmp_path / "ledger" / "claims.jsonl").write_text("".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8")
    fields = {g["field"] for g in gap_triage.consumer_need_gaps(tmp_path)}
    assert "consumer-need:target-repos" not in fields and "consumer-need:test-tooling" not in fields
    assert "consumer-need:coding-standards" in fields and "consumer-need:branch-and-merge" in fields


def test_regulated_unknown_collapses_and_false_drops(tmp_path):
    gaps = [{"field": "retention", "open_items": ["OI-002"], "seen_in_sources": []},
            {"field": "risk-appetite", "open_items": [], "seen_in_sources": []},
            {"field": "kpi-targets", "open_items": [], "seen_in_sources": []}]
    unknown = gap_triage.apply_regulated(gaps, {"regulated": "unknown"})
    assert sorted(g["field"] for g in unknown) == ["compliance-applicability", "kpi-targets"]
    assert [g for g in unknown if g["field"] == "compliance-applicability"][0]["open_items"] == ["OI-002"]
    assert [g["field"] for g in gap_triage.apply_regulated(gaps, {"regulated": "false"})] == ["kpi-targets"]
    assert len(gap_triage.apply_regulated(gaps, {"regulated": "true"})) == 3


def test_no_profile_keeps_compliance_questions(tmp_path):
    assert gap_triage.load_profile(tmp_path)["regulated"] == "true"
    (tmp_path / "gr-profile.yaml").write_text("client: X\n", encoding="utf-8")
    assert gap_triage.load_profile(tmp_path)["regulated"] == "unknown"


def test_gaps_seen_only_in_superseded_sources_are_dropped(tmp_path):
    (tmp_path / "sources.yaml").write_text("- id: SRC-002\n  supersedes: SRC-001\n- id: SRC-001\n  supersedes: null\n",
                                           encoding="utf-8")
    sup = gap_triage.superseded_sources(tmp_path)
    gaps = [{"seen_in_sources": ["SRC-001"]}, {"seen_in_sources": ["SRC-001", "SRC-002"]}, {"seen_in_sources": []}]
    assert len(gap_triage.drop_superseded(gaps, sup)) == 2


def test_inbox_check_finds_uningested_and_collisions(tmp_path):
    import inbox_check
    repo, inbox = tmp_path / "repo", tmp_path / "inbox"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "src-raid.md").write_text("<!-- converted from Raid_Log.xlsx -->\n", encoding="utf-8")
    (repo / "sources.yaml").write_text("- id: SRC-001\n  stored_at: docs/src-raid.md\n  sha256: x\n", encoding="utf-8")
    for p in ["Raid_Log.xlsx", "runbook.docx", "a/README.md", "b/README.md"]:
        (inbox / p).parent.mkdir(parents=True, exist_ok=True)
        (inbox / p).write_bytes(p.encode())
    r = inbox_check.check(repo, [inbox])
    assert sorted(f.name for f in r["uningested"]) == ["README.md", "README.md", "runbook.docx"]
    assert list(r["collisions"]) == ["readme.md"]


def test_lint_blocks_area_mismatch(tmp_path):
    (tmp_path / "ledger").mkdir()
    (tmp_path / "questionnaires").mkdir()
    (tmp_path / "ledger" / "gaps.jsonl").write_text('{"id": "GAP-001", "route": "questionnaire"}\n', encoding="utf-8")
    (tmp_path / "questionnaires" / "QP-BIZ-01.md").write_text(
        '---\nanswered_by_role: "Product Owner"\n---\n\n## Q-GOV-01\nWho approves the charter?\nGaps: GAP-001\n',
        encoding="utf-8")
    assert [f["rule"] for f in lint_questionnaire.lint(tmp_path)] == ["Q7"]


def test_template_stub_routing_follows_profile(tmp_path):
    assert gap_triage.load_profile(tmp_path)["template_stubs"] == "client"
    (tmp_path / "gr-profile.yaml").write_text("client: X\n", encoding="utf-8")
    assert gap_triage.load_profile(tmp_path)["template_stubs"] == "internal"
