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


def test_phase_commands_present():
    names = {p.stem for p in (PLUGIN / "commands").glob("gr-*.md")}
    assert {"gr-init", "gr-intake", "gr-gaps", "gr-questionnaire", "gr-answers", "gr-readiness",
            "gr-decisions", "gr-synthesize", "gr-verify"} <= names


@pytest.mark.parametrize("agent,model", [
    ("gr-questionnaire-writer", "claude-haiku-5-5"),
    ("gr-decision-explorer", "claude-sonnet-5-5"),
    ("gr-document-explorer", "claude-sonnet-5-5"),
    ("gr-answer-explorer", "claude-sonnet-5-5"),
    ("gr-reference-explorer", "claude-sonnet-5-5"),
    ("gr-conflict-finder", "claude-sonnet-5-5"),
    ("gr-writer", "claude-sonnet-5-5"),
    ("gr-verifier", "claude-opus-5-5"),
])
def test_agent_front_matter(agent, model):
    fm = grlib.split_front_matter((PLUGIN / "agents" / f"{agent}.md").read_text(encoding="utf-8"))
    assert fm.present and not fm.error
    assert fm.data["name"] == agent and fm.data["model"] == model


@pytest.mark.parametrize("skill", [
    "gr-explore-decisions",
    "gr-explore-documents",
    "gr-explore-answers",
    "gr-explore-references",
    "gr-claims",
])
def test_explorer_skill_front_matter(skill):
    fm = grlib.split_front_matter((PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8"))
    assert fm.data["name"] == skill and fm.data["description"]
