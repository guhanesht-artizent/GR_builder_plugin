"""Shared context and finding type for the validator layers."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from jsonschema import Draft202012Validator

import grlib

ORIGINALS_DIRS = {"source-documents"}
ARCHIVE_DIRS = {"09-archive", "archive"}
TEXT_EXT = {".md", ".yaml", ".yml", ".json", ".jsonl", ".csv", ".tsv", ".txt", ".graphqls", ".sql",
            ".xml", ".html", ".toml", ".ini", ".cfg", ".sh", ".py", ".env"}
ARTIFACT_ROOTS = ("global", "shared", "products", "projects")


@dataclass
class Finding:
    layer: str
    severity: str          # block | warn
    code: str
    path: str
    line: int
    message: str

    def as_dict(self) -> dict:
        return {"layer": self.layer, "severity": self.severity, "code": self.code,
                "path": self.path, "line": self.line, "message": self.message}

    def format(self) -> str:
        return f"{self.path}:{self.line}: [{self.layer} {self.severity}] {self.code}: {self.message}"


@dataclass
class MdFile:
    path: Path
    rel: str
    text: str
    fm: grlib.FrontMatter


class Ctx:
    def __init__(self, root: Path, offline: bool = False, check_repos: bool = False):
        self.root = root.resolve()
        self.offline = offline
        self.check_repos = check_repos
        self._reach: dict[str, bool] = {}
        self._validators: dict[str, Draft202012Validator] = {}

    def rel(self, p: Path) -> str:
        return grlib.posix(p.resolve().relative_to(self.root))

    def validator(self, name: str) -> Draft202012Validator:
        if name not in self._validators:
            schema = json.loads((grlib.SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
            self._validators[name] = Draft202012Validator(schema)
        return self._validators[name]

    @cached_property
    def register(self) -> list[dict]:
        return grlib.load_register(self.root)

    @cached_property
    def has_register(self) -> bool:
        return (self.root / grlib.REGISTER).is_file()

    @cached_property
    def all_files(self) -> list[Path]:
        return list(grlib.walk_files(self.root))

    def in_originals(self, rel: str) -> bool:
        return bool(ORIGINALS_DIRS & set(rel.split("/")[:-1]))

    @cached_property
    def md_files(self) -> list[MdFile]:
        """Markdown files, excluding stored originals (their README.md index files stay)."""
        out = []
        for p in self.all_files:
            if p.suffix.lower() != ".md":
                continue
            rel = self.rel(p)
            if self.in_originals(rel) and p.name != "README.md":
                continue
            text, err = grlib.read_text(p)
            if text is None:
                continue
            out.append(MdFile(p, rel, text, grlib.split_front_matter(text)))
        return out

    @cached_property
    def artifact_md(self) -> list[MdFile]:
        roots = set(grlib.load_structure(self.root).get("content_roots") or ARTIFACT_ROOTS)
        return [m for m in self.md_files if m.rel.split("/")[0] in roots]

    @cached_property
    def open_items(self) -> list[dict]:
        return grlib.read_open_items(self.root)

    def reachable(self, url: str) -> bool | None:
        """True/False, or None when network checks are disabled (--offline)."""
        if self.offline:
            return None
        if url not in self._reach:
            self._reach[url] = grlib.repo_reachable(url)
        return self._reach[url]


def schema_errors(v: Draft202012Validator, data) -> list[tuple[str, str]]:
    out = []
    for e in sorted(v.iter_errors(data), key=lambda e: list(e.path)):
        where = ".".join(str(p) for p in e.path) or "(root)"
        msg = e.message if len(e.message) < 160 else e.message[:157] + "..."
        out.append((where, msg))
    return out


def iter_links(text: str):
    """(line, target) for markdown links outside fenced code and inline code."""
    in_fence = False
    for n, line in enumerate(text.splitlines(), start=1):
        if grlib.FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = re.sub(r"`[^`]*`", "", line)
        for m in re.finditer(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", clean):
            yield n, m.group(1)
