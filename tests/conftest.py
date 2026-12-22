"""Make the plugin scripts importable and provide shared fixtures."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "golden-repo" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "hooks"))
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = ROOT.parent / "sample_golden_repo"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")


@pytest.fixture
def golden(tmp_path):
    """A freshly scaffolded golden repo: one product, one project."""
    import scaffold
    dest = tmp_path / "golden"
    scaffold.scaffold(dest, "GR-T-001", "Test Golden Repo", "2026.1",
                      [scaffold.Product("PROD-ABS-001", "abs", "ABS")],
                      [scaffold.Project("PRJ-RI-V1-001", "ri", "RI v1", "abs")])
    return dest


def run_git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false", *args],
                       cwd=cwd, capture_output=True, text=True, check=True)
    return r.stdout.strip()


@pytest.fixture
def git_repo(tmp_path):
    """A small local git repo with 3 files and one commit. Returns (path, full_sha)."""
    repo = tmp_path / "code-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "README.md").write_text("hello\n", encoding="utf-8", newline="\n")
    (repo / "src" / "a.py").write_text("print('a')\n", encoding="utf-8", newline="\n")
    (repo / "src" / "b.py").write_text("print('b')\n", encoding="utf-8", newline="\n")
    run_git(repo, "init", "-q")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-q", "-m", "init")
    return repo, run_git(repo, "rev-parse", "HEAD")
