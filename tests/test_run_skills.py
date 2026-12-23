"""T3.7 / P3-2–P3-3: evals/run_skills.py scores claims, gaps, closures, citations."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

RUN = ROOT / "evals" / "run_skills.py"
PREDICT = ROOT / "evals" / "predict_skills.py"
PRELOAD = ROOT / "evals" / "run_preload_smoke.py"
SKILLS = ROOT / "evals" / "skills"


def test_eval_cases_exist_five_each():
    for skill in ("gr-explore-documents", "gr-explore-answers", "gr-explore-references"):
        cases = sorted((SKILLS / skill).glob("case-*.json"))
        cases = [p for p in cases if not p.name.endswith(".got.json")]
        assert len(cases) == 5, skill
        for p in cases:
            obj = json.loads(p.read_text(encoding="utf-8"))
            assert obj["skill"] == skill
            assert isinstance(obj["expected"]["claims"], list)


def test_ans_01_unbundled():
    obj = json.loads((SKILLS / "gr-explore-answers" / "case-01.json").read_text(encoding="utf-8"))
    assert len(obj["expected"]["claims"]) >= 2
    assert all(c["tier"] == "decision" for c in obj["expected"]["claims"])


def test_run_skills_with_refreshed_predictions(tmp_path):
    out = tmp_path / "score.json"
    r = subprocess.run(
        [sys.executable, str(RUN), "--refresh-predictions", "--json", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.is_file(), r.stderr + r.stdout
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert set(rep["skills"]) >= {
        "gr-explore-documents",
        "gr-explore-answers",
        "gr-explore-references",
    }
    for skill, s in rep["skills"].items():
        assert s["cases"] == 5
        assert s["missing_predictions"] == 0
        assert 0.0 <= s["f1"] <= 1.0
        assert "gaps_f1" in s and "closures_f1" in s and "citation_recall" in s
    # Predictions come from predict_skills (slice-derived), not hand-copied keys
    assert (SKILLS / "gr-explore-answers" / "case-01.got.json").is_file()
    got = json.loads((SKILLS / "gr-explore-answers" / "case-01.got.json").read_text(encoding="utf-8"))
    exp = json.loads((SKILLS / "gr-explore-answers" / "case-01.json").read_text(encoding="utf-8"))["expected"]
    assert got != exp
    assert r.returncode in (0, 1)


def test_skill_preload_smoke():
    r = subprocess.run([sys.executable, str(PRELOAD)], cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


def test_conflict_recall_on_sample():
    recall = ROOT / "evals" / "conflict_recall.py"
    if not (ROOT.parent / "sample_golden_repo" / "ledger" / "explorer").is_dir():
        pytest.skip("sample explorer batches missing")
    r = subprocess.run(
        [sys.executable, str(recall), "--min", "15"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads(r.stdout[r.stdout.find("{") :])
    assert rep["found_count"] >= 15, rep
    assert "register fingerprints" in rep["method"]


def test_claim_match_soft_jaccard():
    sys.path.insert(0, str(ROOT / "evals"))
    import run_skills as rs  # noqa: E402

    a = {"kind": "system-claim", "tier": "reference", "text": "Datava is the canonical read model."}
    b = {"kind": "system-claim", "tier": "reference", "text": "Datava is the canonical read model"}
    assert rs.claim_match(a, b)
    c = {"kind": "system-claim", "tier": "reference", "text": "Completely unrelated sentence about envelopes."}
    assert not rs.claim_match(a, c)


def test_gap_and_closure_match():
    sys.path.insert(0, str(ROOT / "evals"))
    import run_skills as rs  # noqa: E402

    assert rs.gap_match(
        {"field": "risk-tier", "why": "Risk tier is TBD pending Security Lead confirmation."},
        {"field": "risk-tier", "why": "Risk tier is TBD pending Security Lead confirmation"},
    )
    assert rs.closure_match(
        {"open_item": "OI-004", "status": "closed"},
        {"open_item": "OI-004", "status": "Closed"},
    )
