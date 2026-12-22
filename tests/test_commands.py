"""T2.4, T2.6, T2.7: the prompt files reference scripts and agents that exist, and their front matter parses."""
from __future__ import annotations

import re

import pytest

from conftest import ROOT, SCRIPTS
import grlib

PLUGIN = ROOT
SCRIPT_RE = re.compile(r"scripts/([a-z_]+\.py)")


@pytest.mark.parametrize("cmd", sorted((PLUGIN / "commands").glob("gr-*.md")), ids=lambda p: p.stem)
def test_command_scripts_exist(cmd):
    names = set(SCRIPT_RE.findall(cmd.read_text(encoding="utf-8")))
    for n in names:
        assert (SCRIPTS / n).is_file(), f"{cmd.name} calls missing script {n}"


def test_seven_commands_present():
    names = {p.stem for p in (PLUGIN / "commands").glob("gr-*.md")}
    assert {"gr-init", "gr-intake", "gr-gaps", "gr-questionnaire", "gr-answers", "gr-readiness", "gr-decisions"} <= names


@pytest.mark.parametrize("agent,model", [("gr-questionnaire-writer", "claude-haiku-5-5"),
                                         ("gr-decision-explorer", "claude-sonnet-5-5")])
def test_agent_front_matter(agent, model):
    fm = grlib.split_front_matter((PLUGIN / "agents" / f"{agent}.md").read_text(encoding="utf-8"))
    assert fm.present and not fm.error
    assert fm.data["name"] == agent and fm.data["model"] == model


def test_decision_skill_front_matter():
    fm = grlib.split_front_matter((PLUGIN / "skills" / "gr-explore-decisions" / "SKILL.md").read_text(encoding="utf-8"))
    assert fm.data["name"] == "gr-explore-decisions" and fm.data["description"]
