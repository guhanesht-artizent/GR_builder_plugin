"""Deterministic Markdown slicer (T3.3): split Markdown documents by heading into slices.

    python slice.py --file PATH [--source-id SRC-001] [--base-dir REPO] [--out DIR]
    python slice.py --repo GOLDEN_REPO [--project SLUG] [--out DIR]

Each slice is a JSON object with:
    slice_id, source_id, path, heading, anchor, level, start_line, end_line, has_table, text

Fenced code blocks are ignored when detecting headings. Duplicate heading slugs in the same file
are disambiguated with `-2`, `-3`, ... (GitHub-style). No model calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


def slugify(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s).strip("-")
    return s or "section"


def _has_table(lines: list[str]) -> bool:
    for i in range(1, len(lines)):
        if TABLE_SEP_RE.match(lines[i]) and "|" in lines[i - 1]:
            return True
    return False


def slice_markdown(text: str, *, source_id: str, rel_path: str) -> list[dict]:
    """Split a Markdown document (with optional YAML front matter) into heading slices."""
    fm = grlib.split_front_matter(text)
    body = fm.body if fm.present else text
    body_start_line = fm.body_line if fm.present else 1

    lines = body.splitlines()
    sections: list[tuple[int, str, int, list[str]]] = []  # (level, heading, start_line, lines)

    cur_level = 0
    cur_heading = "Document"
    cur_start = body_start_line
    cur_lines: list[str] = []
    in_fence = False
    fence_char = ""

    for idx, line in enumerate(lines):
        lineno = body_start_line + idx
        fm_match = FENCE_RE.match(line)
        if fm_match:
            ch = fm_match.group(1)[0]
            if not in_fence:
                in_fence = True
                fence_char = ch
            elif ch == fence_char:
                in_fence = False
                fence_char = ""
            cur_lines.append(line)
            continue

        if not in_fence:
            hm = HEADING_RE.match(line)
            if hm:
                if cur_lines and any(ln.strip() for ln in cur_lines):
                    sections.append((cur_level, cur_heading, cur_start, cur_lines))
                cur_level = len(hm.group(1))
                cur_heading = hm.group(2).strip()
                cur_start = lineno
                cur_lines = [line]
                continue

        cur_lines.append(line)

    if cur_lines and any(ln.strip() for ln in cur_lines):
        sections.append((cur_level, cur_heading, cur_start, cur_lines))

    seen_slugs: dict[str, int] = {}
    out: list[dict] = []
    for level, heading, start_line, sec_lines in sections:
        base_slug = slugify(heading)
        count = seen_slugs.get(base_slug, 0) + 1
        seen_slugs[base_slug] = count
        anchor = base_slug if count == 1 else f"{base_slug}-{count}"
        sec_text = "\n".join(sec_lines).strip()
        if not sec_text:
            continue
        out.append({
            "slice_id": f"{source_id}:{rel_path}#{anchor}",
            "source_id": source_id,
            "path": rel_path,
            "heading": heading,
            "anchor": anchor,
            "level": level,
            "start_line": start_line,
            "end_line": start_line + len(sec_lines) - 1,
            "has_table": _has_table(sec_lines),
            "text": sec_text,
        })
    return out


def slice_file(path: Path, *, source_id: str, base_dir: Path | None = None) -> list[dict]:
    text, err = grlib.read_text(path)
    if text is None:
        raise ValueError(f"cannot read {path}: {err}")
    rel = grlib.posix(path.relative_to(base_dir)) if base_dir else path.name
    return slice_markdown(text, source_id=source_id, rel_path=rel)


def slice_project(repo: Path, project_slug: str | None = None) -> list[dict]:
    """Slice all Markdown documents in a project (excluding README.md and source-documents)."""
    projects = grlib.project_dirs(repo)
    if project_slug:
        projects = [p for p in projects if p.name == project_slug]
    if not projects:
        return []
    project = projects[0]

    # Map repo-relative path -> SRC-id from sources.yaml if present
    src_by_path: dict[str, str] = {}
    reg = grlib.load_register(repo)
    if isinstance(reg, list):
        for entry in reg:
            if isinstance(entry, dict) and entry.get("stored_at") and entry.get("id"):
                src_by_path[str(entry["stored_at"])] = str(entry["id"])

    slices: list[dict] = []
    doc_idx = 0
    for f in grlib.walk_files(project):
        if f.suffix.lower() != ".md" or "source-documents" in f.parts or f.name.upper() == "README.MD":
            continue
        rel = grlib.posix(f.relative_to(repo))
        doc_idx += 1
        src_id = src_by_path.get(rel, f"SRC-{doc_idx:03d}")
        slices.extend(slice_file(f, source_id=src_id, base_dir=repo))
    return slices


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Split Markdown documents into heading slices.")
    ap.add_argument("--file", type=Path, help="Single Markdown file to slice")
    ap.add_argument("--source-id", default="SRC-000", help="Source ID for --file mode")
    ap.add_argument("--base-dir", type=Path, help="Base directory for relative path in --file mode")
    ap.add_argument("--repo", type=Path, help="Golden repo root for project slicing")
    ap.add_argument("--project", help="Project slug (default: first project)")
    ap.add_argument("--out", type=Path, help="Write slices.jsonl to this file (or directory)")
    args = ap.parse_args(argv)

    if args.file:
        slices = slice_file(args.file, source_id=args.source_id, base_dir=args.base_dir)
    elif args.repo:
        slices = slice_project(args.repo, project_slug=args.project)
    else:
        ap.error("provide either --file or --repo")

    if args.out:
        out_path = args.out / "slices.jsonl" if args.out.is_dir() else args.out
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for s in slices:
                fh.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"wrote {len(slices)} slices -> {out_path}")
    else:
        print(json.dumps({"count": len(slices), "slices": slices}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
