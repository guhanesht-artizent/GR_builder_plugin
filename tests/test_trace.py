"""T2.1: trace.py (V4). Sample checks are read-only; fixture checks use a tiny tree built in tmp_path."""
from __future__ import annotations

import pytest

import trace
from conftest import SAMPLE

needs_sample = pytest.mark.skipif(not SAMPLE.is_dir(), reason="../sample_golden_repo not present")


def _tree(root, stories_csv: str, uat_csv: str = "", decision: str = ""):
    root.mkdir(parents=True)
    (root / "repo-manifest.yaml").write_text("id: GR-T\n", encoding="utf-8")
    proj = root / "projects" / "p1"
    (proj / "02-requirements").mkdir(parents=True)
    (proj / "02-requirements" / "epic-inventory.csv").write_text("Epic,Epic Name\nA1,Core\n", encoding="utf-8")
    (proj / "02-requirements" / "user-stories.csv").write_text(stories_csv, encoding="utf-8")
    if uat_csv:
        (proj / "06-quality-security").mkdir(parents=True)
        (proj / "06-quality-security" / "uat.csv").write_text(uat_csv, encoding="utf-8")
    if decision:
        (proj / "08-evidence-decisions" / "decisions").mkdir(parents=True)
        (proj / "08-evidence-decisions" / "decisions" / "od-01.md").write_text(decision, encoding="utf-8")
    return root


STORIES = ("Story ID,Epic,Epic Name,Acceptance Criteria (Given / When / Then)\n"
           "US-A1-1,A1,Core,Given x When y Then z\n"
           "US-A1-2,A1,Core,\n")


def test_dangling_epic_and_missing_ac_and_uat(tmp_path):
    root = _tree(tmp_path / "g", STORIES.replace("US-A1-1,A1", "US-A9-1,A9"))
    rep = trace.run(root)
    codes = {i["code"] for i in rep["issues"]}
    assert "dangling-epic" in codes
    assert "story-no-ac" in codes          # US-A1-2 has an empty AC cell
    assert "story-no-uat" in codes
    assert rep["blocks"] == 1


def test_uat_with_unknown_story_blocks(tmp_path):
    uat = "Test ID,Related Story,Related Use Case\nUAT-1-01,US-A1-9,\n"
    root = _tree(tmp_path / "g", STORIES, uat)
    rep = trace.run(root)
    assert any(i["code"] == "dangling-story" and "US-A1-9" in i["message"] for i in rep["issues"])
    assert rep["blocks"] == 1


def test_decision_with_unknown_affects_blocks(tmp_path):
    decision = "---\nid: OD-01\ndecision_status: Open\naffects:\n  - US-NOPE-1\n---\n# OD-01\n"
    root = _tree(tmp_path / "g", STORIES, decision=decision)
    rep = trace.run(root)
    assert any(i["code"] == "dangling-link" and "US-NOPE-1" in i["message"] for i in rep["issues"])


def test_clean_tree_has_no_blocks(tmp_path):
    uat = "Test ID,Related Story,Related Use Case\nUAT-1-01,US-A1-1,\nUAT-1-02,US-A1-2,\n"
    decision = "---\nid: OD-01\ndecision_status: Open\naffects:\n  - US-A1-1\n---\n# OD-01\n"
    root = _tree(tmp_path / "g", STORIES, uat, decision)
    rep = trace.run(root)
    assert rep["blocks"] == 0
    assert {i["code"] for i in rep["issues"]} <= {"story-no-ac", "story-no-uat"}  # warnings only


@needs_sample
def test_sample_counts_and_known_dangling_links():
    rep = trace.run(SAMPLE)
    stats = rep["projects"]["relationship-intelligence-v1"]
    assert stats["stories"] == 303
    assert stats["uat_cases"] == 313
    # the sample's decision records hold free text in related_requirements: real defects, reported as blocks
    msgs = " ".join(i["message"] for i in rep["issues"] if i["code"] == "dangling-link")
    assert "OD-12" in msgs and "OD-15" in msgs
    assert rep["blocks"] >= 5
