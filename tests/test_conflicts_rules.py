"""conflicts.py: definition clashes and id/date de-noising."""
from __future__ import annotations

import conflicts as cf


def _c(i, text, src="SRC-001"):
    return {"id": f"CLM-{i:04d}", "text": text, "citations": [f"{src}:x.md#t/1"]}


def test_same_subject_two_labels_is_a_definition_clash():
    a = _c(1, "metric 'Stories, bugfix, hotfix, trend for milestones' counts bugfix (label \"type::bugfix\") and hotfix (label \"type::bugfix-regression\").")
    b = _c(2, "'hotfix' is the count of stories having label \"type::hotfix\" for milestones trend.")
    assert "definition-clash" in cf.pair_conflict(a, b)["reasons"]


def test_label_spelling_variants_do_not_clash():
    a = _c(1, "Hotfixes are tracked as stories and labelled 'type hotfix' in each milestone.")
    b = _c(2, "'hotfix' is the count of stories having label \"type::hotfix\" in each milestone.")
    hit = cf.pair_conflict(a, b)
    assert not hit or "definition-clash" not in hit["reasons"]


def test_same_term_different_formula_across_sources():
    a = _c(1, "DC-35: Brycer's 'capacity' metric is defect density (bugs raised by QA divided by total stories); target 20-30%.")
    b = _c(2, "Capacity is the share of the month's closed stories that were fixes (bug fixes plus hotfixes); target 30%.", "SRC-002")
    assert "definition-clash" in cf.pair_conflict(a, b)["reasons"]


def test_ids_and_dates_are_not_quantities():
    a = _c(1, "AC-45 hotfix tracking for stories closed 2026-12-16, linked R-02 and DC-29; 5 days to deliver.")
    b = _c(2, "AC-46 hotfix tracking for stories closed 2026-12-17, linked R-03 and DC-30; 5 days to deliver.")
    hit = cf.pair_conflict(a, b)
    assert not hit or "number-mismatch" not in hit["reasons"]


def test_real_quantity_mismatch_still_found():
    a = _c(1, "The activation window for new accounts defaults to 60 days.")
    b = _c(2, "The activation window for new accounts is a 90-day tracker.")
    assert "number-mismatch" in cf.pair_conflict(a, b)["reasons"]
