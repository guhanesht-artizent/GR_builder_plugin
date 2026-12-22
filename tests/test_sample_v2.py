"""T1.8: V2 against ../sample_golden_repo flags unreachable repos, short SHAs and unhashed portal copies."""
from __future__ import annotations

import pytest

import grlib
import validate
from conftest import SAMPLE
from helpers import codes

pytestmark = pytest.mark.skipif(not SAMPLE.is_dir(), reason="../sample_golden_repo not present")


def run(monkeypatch, reachable: bool | None):
    if reachable is not None:  # simulate the network answer: the sample's repos are private GitLab projects
        monkeypatch.setattr(grlib, "repo_reachable", lambda url, timeout=15: reachable)
    return validate.run_all(SAMPLE, ["V2"], offline=reachable is None)["findings"]


def test_flags_short_shas(monkeypatch):
    fs = [f for f in run(monkeypatch, None) if f["code"] == "short-sha"]
    msgs = " ".join(f["message"] for f in fs)
    assert "8c55357" in msgs and "dee03c4" in msgs
    assert "b5eff2c" not in msgs  # the DI codebase is cited with its full 40-char SHA
    assert all(f["severity"] == "block" for f in fs)
    assert any(f["path"].endswith("evidence/README.md") for f in fs)


def test_flags_unreachable_repos(monkeypatch):
    fs = [f for f in run(monkeypatch, False) if f["code"] == "unreachable-repo"]
    urls = " ".join(f["message"] for f in fs)
    assert "crossroads-foundation" in urls and "signingroom/resources" in urls
    assert all(f["severity"] == "block" for f in fs)


def test_offline_does_not_claim_reachability(monkeypatch):
    fs = run(monkeypatch, None)
    assert "unreachable-repo" not in codes(fs) and "repo-not-checked" in codes(fs, "warn")


def test_flags_unhashed_portal_copies(monkeypatch):
    fs = run(monkeypatch, None)
    copies = {f["path"] for f in fs if f["code"] == "unhashed-copy"}
    assert copies == {"products/agentic-banking-solutions/integrations/kinective-gateway/developer-guide.md",
                      "products/agentic-banking-solutions/integrations/kinective-gateway/schema/README.md"}
    refs = [f for f in fs if f["code"] == "unhashed-reference"]
    assert len(refs) == 2 and all("evidence/README.md" in f["path"] for f in refs)


def test_recorded_original_hashes_in_the_sample_verify(monkeypatch):
    fs = run(monkeypatch, None)
    assert "hash-mismatch" not in codes(fs) and "unhashed-original" not in codes(fs) and "missing-original" not in codes(fs)


def test_sample_run_is_blocked_and_reports_every_exit_criterion(monkeypatch):
    rep_codes = codes(run(monkeypatch, False), "block")
    assert {"short-sha", "unreachable-repo", "unhashed-copy", "unhashed-reference"} <= rep_codes
