"""iac adapter: CDK stacks. Regex/AST-lite. No model calls."""
from __future__ import annotations

import re
from pathlib import Path

from . import common

RE_CS_STACK = re.compile(
    r"""\b(?:public\s+)?(?:sealed\s+)?(?:partial\s+)?class\s+(\w+Stack)\s*:\s*(NestedStack|Stack)\b"""
)
RE_TS_STACK = re.compile(
    r"""(?:export\s+)?class\s+(\w+Stack)\s+extends\s+(?:cdk\.)?Stack\b"""
)


def scan(root: Path, repo_name: str = "repo") -> dict:
    root = root.resolve()
    stacks: list[dict] = []

    for path in common.walk_files(root, (".cs",)):
        if not path.name.endswith("Stack.cs"):
            continue
        text = common.read_text(path)
        if text is None:
            continue
        for m in RE_CS_STACK.finditer(text):
            stacks.append({
                "name": m.group(1),
                "language": "cs",
                "base": m.group(2),
                "file": common.posix(path, root),
                "sha256": common.sha256_file(path),
                "line": common.line_of(text, m.start()),
            })

    for path in common.walk_files(root, (".ts",)):
        if path.name.endswith(".d.ts") or ".test." in path.name:
            continue
        if "Stack" not in path.name and "stack" not in path.name:
            # still scan infra/cdk folders lightly
            rel = common.posix(path, root).lower()
            if "infra" not in rel and "cdk" not in rel:
                continue
        text = common.read_text(path)
        if text is None:
            continue
        for m in RE_TS_STACK.finditer(text):
            stacks.append({
                "name": m.group(1),
                "language": "ts",
                "base": "Stack",
                "file": common.posix(path, root),
                "sha256": common.sha256_file(path),
                "line": common.line_of(text, m.start()),
            })

    return {
        "kind": "iac",
        "repo": repo_name,
        "counts": {
            "stacks": len(stacks),
            "csharpStacks": sum(1 for s in stacks if s["language"] == "cs"),
            "typescriptStacks": sum(1 for s in stacks if s["language"] == "ts"),
            "nestedStacks": sum(1 for s in stacks if s["base"] == "NestedStack"),
        },
        "stacks": stacks,
    }
