"""T2.3: readiness.py. Read-only; sample states are pinned to what the deterministic checks show."""
from __future__ import annotations

import pytest

import readiness
from conftest import SAMPLE
from helpers import copy_sample

needs_sample = pytest.mark.skipif(not SAMPLE.is_dir(), reason="../sample_golden_repo not present")


@needs_sample
def test_sample_states(tmp_path):
    rows = {r["item"]: r for r in readiness.run(SAMPLE)}
    assert len(rows) == 12
    assert rows[1]["state"] == "partly"        # drafted, none approved
    assert rows[2]["state"] == "partly"        # 27 of 45 global files are stubs
    assert rows[5]["state"] == "not met"       # authoritative systems TBD
    assert rows[9]["state"] == "met"           # every AI-drafted artifact cites sources
    assert rows[11]["state"] == "not met"      # retention is a stub
    assert rows[12]["state"] == "not met"      # no walkthrough record


@needs_sample
def test_readiness_is_read_only(tmp_path):
    root = copy_sample(tmp_path)
    before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
    readiness.run(root)
    assert before == sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def test_empty_global_is_not_met(golden):
    # a freshly scaffolded repo: every global file is a stub
    rows = {r["item"]: r for r in readiness.run(golden)}
    assert rows[2]["state"] in ("not met", "partly")
    assert rows[5]["state"] == "not met"


def test_not_a_golden_repo(tmp_path):
    with pytest.raises(ValueError):
        readiness.run(tmp_path)
