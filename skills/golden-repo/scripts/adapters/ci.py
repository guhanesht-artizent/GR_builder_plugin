"""ci adapter: pipelines and test tiers. Regex/AST-lite. No model calls."""
from __future__ import annotations

import re
from pathlib import Path

from . import common

RE_JOB = re.compile(r"^([a-zA-Z0-9_./-]+):\s*$", re.M)
RE_STAGE = re.compile(r"^\s*stage:\s*['\"]?([^\s'\"]+)['\"]?", re.M)
RE_STAGES_BLOCK = re.compile(r"^stages:\s*\n((?:\s+-\s+.+\n)+)", re.M)
RE_STAGE_ITEM = re.compile(r"-\s+['\"]?([^\s'\"]+)['\"]?")
RE_TEST_CAT = re.compile(
    r"""TestCategory\s*\(\s*"?(UnitTest|ContainerTest|IntegrationTest)"?\s*\)"""
)
RE_FILTER = re.compile(
    r"""--filter\s+["']([^"']*(?:UnitTest|ContainerTest|IntegrationTest)[^"']*)["']"""
)
RE_GITHUB_JOB = re.compile(r"^  ([a-zA-Z0-9_-]+):\s*$", re.M)


def _parse_gitlab(text: str, rel: str, sha: str) -> dict:
    stages_m = RE_STAGES_BLOCK.search(text)
    stages = RE_STAGE_ITEM.findall(stages_m.group(1)) if stages_m else []
    jobs = []
    # Rough job detection: keys at column 0 that are not reserved
    reserved = {"stages", "variables", "include", "default", "workflow", "image",
                "services", "cache", "before_script", "after_script"}
    for m in RE_JOB.finditer(text):
        name = m.group(1)
        if name in reserved or name.startswith("."):
            continue
        # peek ahead for stage
        window = text[m.end(): m.end() + 400]
        sm = RE_STAGE.search(window)
        jobs.append({
            "name": name,
            "stage": sm.group(1) if sm else None,
        })
    return {"path": rel, "sha256": sha, "format": "gitlab-ci", "stages": stages, "jobs": jobs}


def _parse_github(text: str, rel: str, sha: str) -> dict:
    jobs = [{"name": m.group(1), "stage": None} for m in RE_GITHUB_JOB.finditer(text)]
    return {"path": rel, "sha256": sha, "format": "github-actions", "stages": [], "jobs": jobs}


def scan(root: Path, repo_name: str = "repo") -> dict:
    root = root.resolve()
    files: list[dict] = []
    tiers: dict[str, int] = {"UnitTest": 0, "ContainerTest": 0, "IntegrationTest": 0}
    filters: list[dict] = []

    for path in common.walk_files(root):
        name = path.name
        rel = common.posix(path, root)
        if name in (".gitlab-ci.yml", ".gitlab-ci.yaml"):
            text = common.read_text(path)
            if text is None:
                continue
            files.append(_parse_gitlab(text, rel, common.sha256_file(path)))
            for fm in RE_FILTER.finditer(text):
                filters.append({"file": rel, "filter": fm.group(1),
                                "line": common.line_of(text, fm.start())})
        elif name in ("azure-pipelines.yml", "azure-pipelines.yaml"):
            text = common.read_text(path)
            if text is None:
                continue
            files.append({
                "path": rel, "sha256": common.sha256_file(path),
                "format": "azure-pipelines", "stages": [], "jobs": [],
            })
        elif path.suffix in (".yml", ".yaml") and ".github/workflows" in rel.replace("\\", "/"):
            text = common.read_text(path)
            if text is None:
                continue
            files.append(_parse_github(text, rel, common.sha256_file(path)))

    for path in common.walk_files(root, (".cs", ".py", ".ts", ".tsx", ".js", ".yml", ".yaml")):
        rel_l = common.posix(path, root).lower()
        name_l = path.name.lower()
        looks_test = (
            "test" in rel_l
            or name_l.endswith("tests.cs")
            or ".test." in name_l
            or name_l in (".gitlab-ci.yml", ".gitlab-ci.yaml")
        )
        if not looks_test:
            continue
        text = common.read_text(path)
        if text is None:
            continue
        for m in RE_TEST_CAT.finditer(text):
            tiers[m.group(1)] = tiers.get(m.group(1), 0) + 1

    test_tiers = [{"name": k, "occurrences": v} for k, v in tiers.items() if v > 0]
    return {
        "kind": "ci",
        "repo": repo_name,
        "counts": {
            "pipelineFiles": len(files),
            "jobs": sum(len(f.get("jobs") or []) for f in files),
            "testTierMentions": sum(t["occurrences"] for t in test_tiers),
        },
        "files": files,
        "testTiers": test_tiers,
        "filters": filters,
    }
