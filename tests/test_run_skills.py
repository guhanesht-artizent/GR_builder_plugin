"""T3.7: evals/run_skills.py scores claim precision/recall."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from conftest import ROOT

RUN = ROOT / "evals" / "run_skills.py"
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


def test_run_skills_scores_baseline(tmp_path):
    out = tmp_path / "score.json"
    r = subprocess.run(
        [sys.executable, str(RUN), "--json", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.is_file(), r.stderr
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
    # harness must produce a report; exit 1 is ok when under threshold
    assert r.returncode in (0, 1)


def test_claim_match_soft_jaccard():
    sys.path.insert(0, str(ROOT / "evals"))
    import run_skills as rs  # noqa: E402

    a = {"kind": "system-claim", "tier": "reference", "text": "Datava is the canonical read model."}
    b = {"kind": "system-claim", "tier": "reference", "text": "Datava is the canonical read model"}
    assert rs.claim_match(a, b)
    c = {"kind": "system-claim", "tier": "reference", "text": "Completely unrelated sentence about envelopes."}
    assert not rs.claim_match(a, c)
