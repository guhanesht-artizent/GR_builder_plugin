"""T4.1 / T4.5: deterministic adapters + claims-vs-code accuracy on fixture repo."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from conftest import FIXTURES, ROOT, SCRIPTS

sys.path.insert(0, str(SCRIPTS))

from adapters import KINDS, run_adapters  # noqa: E402
import claims_vs_code  # noqa: E402

REPO = FIXTURES / "repo"
ANSWER = REPO / "answer-key.json"
VERDICTS = REPO / "verdicts.json"


@pytest.fixture
def inventories(tmp_path):
    out = tmp_path / "inventories"
    written = run_adapters(
        REPO, out, "fixture",
        kinds=["dotnet", "blazor", "react-ts", "ci", "iac"],
    )
    return out, written


def test_all_adapter_kinds_registered():
    assert set(KINDS) == {"dotnet", "blazor", "react-ts", "ci", "iac"}


def test_dotnet_inventory(inventories):
    out, written = inventories
    data = json.loads(written["dotnet"].read_text(encoding="utf-8"))
    assert data["counts"]["projects"] >= 1
    assert data["counts"]["controllers"] >= 1
    assert data["counts"]["httpActions"] >= 3
    assert data["counts"]["packageVersions"] >= 2
    assert data["counts"]["apiEndpointEnums"] >= 2
    assert any(p["sha256"] for p in data["projects"])
    routes = [r for c in data["endpoints"]["controllers"] for r in c["routes"]]
    assert "users" in routes


def test_blazor_inventory(inventories):
    _, written = inventories
    data = json.loads(written["blazor"].read_text(encoding="utf-8"))
    assert data["counts"]["routableFiles"] >= 1
    assert data["counts"]["pageDirectives"] >= 1
    assert any("/User/List" in p["routes"] for p in data["pages"])
    assert data["counts"]["components"] >= 1
    assert all(p["sha256"] for p in data["pages"])


def test_react_ts_inventory(inventories):
    _, written = inventories
    data = json.loads(written["react-ts"].read_text(encoding="utf-8"))
    assert data["counts"]["destinations"] >= 2
    paths = {d["path"]: d for d in data["destinations"]}
    assert paths["/users"]["target"] == "react"
    assert paths["/legacy-users"]["target"] == "blazor"
    assert data["counts"]["apiCalls"] >= 2
    assert data["counts"]["uiComponents"] >= 1


def test_ci_and_iac(inventories):
    _, written = inventories
    ci = json.loads(written["ci"].read_text(encoding="utf-8"))
    assert ci["counts"]["pipelineFiles"] >= 1
    assert any(j["name"] == "unit_tests" for f in ci["files"] for j in f["jobs"])
    iac = json.loads(written["iac"].read_text(encoding="utf-8"))
    names = {s["name"] for s in iac["stacks"]}
    assert "DemoStack" in names
    assert "UsersNestedStack" in names


def test_run_py_cli(tmp_path):
    import subprocess
    out = tmp_path / "inv"
    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "adapters" / "run.py"),
         "--source", str(REPO), "--out", str(out), "--name", "fixture",
         "--kind", "dotnet", "--kind", "blazor"],
        capture_output=True, text=True, check=False,
    )
    assert r.returncode == 0, r.stderr
    assert (out / "fixture.dotnet.json").is_file()
    assert (out / "fixture.blazor.json").is_file()


def test_code_claim_accuracy_ge_90():
    expected = json.loads(ANSWER.read_text(encoding="utf-8"))["verdicts"]
    got = claims_vs_code.load_verdicts(VERDICTS)
    metrics = claims_vs_code.score_accuracy(got, expected)
    assert metrics["total"] == 10
    assert metrics["accuracy"] >= 0.90
    assert metrics["matched"] >= 9


def test_claims_vs_code_assembles_markdown(golden, tmp_path):
    # add a product named fixture
    prod = golden / "products" / "abs"
    assert prod.is_dir()
    out = claims_vs_code.assemble(
        golden, "abs",
        verdicts_path=VERDICTS,
        source_id="SRC-099",
        commit="a" * 40,
    )
    text = out.read_text(encoding="utf-8")
    assert "provenance: derived-from-code" in text
    assert "Verified" in text
    assert "CLM-9001" in text
    assert "status: draft" in text


def test_gr_code_command_and_agent_wired():
    cmd = (ROOT / "commands" / "gr-code.md").read_text(encoding="utf-8")
    assert "adapters/run.py" in cmd
    assert "claims_vs_code.py" in cmd
    assert "gr-code-explorer" in cmd
    assert "pin.py" in cmd
    agent = ROOT / "agents" / "gr-code-explorer.md"
    fm_text = agent.read_text(encoding="utf-8")
    assert "gr-explore-code" in fm_text
    assert "claude-sonnet-5-5" in fm_text
    skill = ROOT / "skills" / "gr-explore-code" / "SKILL.md"
    assert skill.is_file()
    for stack in ("dotnet", "blazor", "react-ts"):
        assert (ROOT / "skills" / "gr-explore-code" / "references" / "stacks" / f"{stack}.md").is_file()
