"""T2.5: answers_intake.py. Runs on a copy of the sample with a tiny issued pack."""
from __future__ import annotations

import json

import answers_intake
import gaps
from conftest import SAMPLE
from helpers import copy_sample

import pytest

needs_sample = pytest.mark.skipif(not SAMPLE.is_dir(), reason="../sample_golden_repo not present")

PACK = """---
id: QP-SEC-01
title: "Questions for Security Lead"
artifact_type: questionnaire-pack
pack: QP-SEC-01
answered_by_role: "Security Lead"
status: draft
---

# Questions for Security Lead

## Q-SEC-01

What is the risk tier for this project: low, medium or high?
Reason: the manifest holds TBD.
Options seen: none in sources.
Gaps: GAP-002

## Q-SEC-02

Which security baseline applies?
Reason: stub.
Options seen: none in sources.
Gaps: GAP-999
"""

ANSWERS = """---
source_type: answers
pack: QP-SEC-01
answered_by_role: "Security Lead"
date: 2026-12-20
---

# Answers to QP-SEC-01

## Q-SEC-01

High. Basis: customer credit decisions are in scope.

## Q-SEC-02

Not decided. Waiting on the vendor review.
"""


@needs_sample
def test_maps_answers_to_open_items(tmp_path):
    root = copy_sample(tmp_path)
    (root / "questionnaires").mkdir()
    (root / "questionnaires" / "QP-SEC-01.md").write_text(PACK, encoding="utf-8")
    gaps.run(root)  # writes the ledger; GAP-002 is risk_tier -> OI-004
    ans = tmp_path / "QP-SEC-01-answers.md"
    ans.write_text(ANSWERS, encoding="utf-8")
    res = answers_intake.run(root, [ans], project="relationship-intelligence-v1")
    assert len(res["registered"]) == 1 and not res["rejected"]
    rows = {r["question"]: r for r in res["map"]}
    assert rows["Q-SEC-01"]["open_items"] == ["OI-004"] and rows["Q-SEC-01"]["answered"]
    assert rows["Q-SEC-02"]["open_items"] == [] and rows["Q-SEC-02"]["answered"]  # "Not decided" is an answer
    saved = [json.loads(x) for x in (root / "ledger" / "answers-map.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {r["question"] for r in saved} == {"Q-SEC-01", "Q-SEC-02"}


@needs_sample
def test_rejected_pack_is_not_registered(tmp_path):
    root = copy_sample(tmp_path)
    bad = tmp_path / "bad.md"
    bad.write_text(ANSWERS.replace("## Q-SEC-02\n\nNot decided. Waiting on the vendor review.\n", "")
                   .replace("pack: QP-SEC-01", "pack: QP-SEC-01\nsurprise: 1"), encoding="utf-8")
    res = answers_intake.run(root, [bad], project="relationship-intelligence-v1")
    assert res["rejected"] and not res["registered"]
