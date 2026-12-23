"""Deterministic Markdown slicer (T3.3 / P3-5): split Markdown by heading and table row.

    python slice.py --file PATH [--source-id SRC-001] [--base-dir REPO] [--out DIR]
    python slice.py --repo GOLDEN_REPO [--project SLUG] [--out DIR]

Each slice is a JSON object with:
    slice_id, source_id, path, heading, anchor, level, start_line, end_line, has_table, text
    optional: table_row_id (when the slice is one table data row)

`--repo` mode slices registered client inputs only (including under `source-documents/`),
using the register's real `SRC-` ids — never invents colliding ids. Unregistered Markdown is skipped.

Tables under a heading are split into one slice per data row (plus a heading/preamble slice when
non-table prose exists). Fenced code blocks are ignored when detecting headings. Duplicate heading
slugs in the same file are disambiguated with `-2`, `-3`, ... (GitHub-style). No model calls.
Stdlib + PyYAML only.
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


def _split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table_blocks(sec_lines: list[str], start_line: int) -> list[tuple[int, int, list[str], list[list[str]]]]:
    """Find markdown tables in section lines. Returns (abs_start, abs_end, header_cells, data_rows)."""
    blocks = []
    i = 0
    while i < len(sec_lines):
        if "|" not in sec_lines[i]:
            i += 1
            continue
        if i + 1 >= len(sec_lines) or not TABLE_SEP_RE.match(sec_lines[i + 1]):
            i += 1
            continue
        header = _split_row(sec_lines[i])
        j = i + 2
        rows: list[list[str]] = []
        while j < len(sec_lines) and sec_lines[j].strip().startswith("|"):
            rows.append(_split_row(sec_lines[j]))
            j += 1
        abs_start = start_line + i
        abs_end = start_line + j - 1
        blocks.append((abs_start, abs_end, header, rows))
        i = j
    return blocks


def _id_column_index(header: list[str]) -> int | None:
    for i, h in enumerate(header):
        hl = h.lower()
        if hl == "id" or hl.endswith(" id") or hl in {"story id", "control id", "rule id", "epic id"}:
            return i
    return 0 if header else None


def _expand_section_with_tables(
    *,
    source_id: str,
    rel_path: str,
    level: int,
    heading: str,
    anchor: str,
    start_line: int,
    sec_lines: list[str],
) -> list[dict]:
    """Emit heading/preamble slice (if any) plus one slice per table data row."""
    out: list[dict] = []
    blocks = _table_blocks(sec_lines, start_line)
    if not blocks:
        sec_text = "\n".join(sec_lines).strip()
        if not sec_text:
            return []
        out.append({
            "slice_id": f"{source_id}:{rel_path}#{anchor}",
            "source_id": source_id,
            "path": rel_path,
            "heading": heading,
            "anchor": anchor,
            "level": level,
            "start_line": start_line,
            "end_line": start_line + len(sec_lines) - 1,
            "has_table": False,
            "text": sec_text,
        })
        return out

    def _prose_slice(lines: list[str], abs_line: int, suffix: str) -> None:
        text = "\n".join(lines).strip()
        if not text or not any(ln.strip() and not HEADING_RE.match(ln) for ln in lines):
            return
        prose_anchor = anchor if suffix == "pre" else f"{anchor}/{suffix}"
        out.append({
            "slice_id": f"{source_id}:{rel_path}#{prose_anchor}",
            "source_id": source_id,
            "path": rel_path,
            "heading": heading,
            "anchor": prose_anchor,
            "level": level,
            "start_line": abs_line,
            "end_line": abs_line + len(lines) - 1,
            "has_table": False,
            "text": text,
        })

    # Prose before first table
    first_table_rel = blocks[0][0] - start_line
    _prose_slice(sec_lines[:first_table_rel], start_line, "pre")

    for bi, (abs_start, abs_end, header, rows) in enumerate(blocks):
        id_idx = _id_column_index(header)
        header_line = "| " + " | ".join(header) + " |"
        sep_line = "| " + " | ".join("---" for _ in header) + " |"
        for r_i, row in enumerate(rows):
            row_line = "| " + " | ".join(row) + " |"
            row_id = row[id_idx] if id_idx is not None and id_idx < len(row) and row[id_idx] else f"row-{r_i + 1}"
            row_anchor = f"{anchor}/{row_id}"
            row_text = "\n".join([
                f"{'#' * level} {heading}" if level else heading,
                "",
                header_line,
                sep_line,
                row_line,
            ])
            out.append({
                "slice_id": f"{source_id}:{rel_path}#{row_anchor}",
                "source_id": source_id,
                "path": rel_path,
                "heading": heading,
                "anchor": row_anchor,
                "level": level,
                "start_line": abs_start,
                "end_line": abs_end,
                "has_table": True,
                "table_row_id": row_id,
                "text": row_text,
            })
        # Prose between this table and the next (or after the last table)
        after_rel = abs_end - start_line + 1
        if bi + 1 < len(blocks):
            next_rel = blocks[bi + 1][0] - start_line
            mid = sec_lines[after_rel:next_rel]
            if mid:
                _prose_slice(mid, start_line + after_rel, f"between-{bi + 1}")
        else:
            tail = sec_lines[after_rel:]
            if tail:
                _prose_slice(tail, start_line + after_rel, "after")
    return out


def slice_markdown(text: str, *, source_id: str, rel_path: str) -> list[dict]:
    """Split a Markdown document (with optional YAML front matter) into heading/table-row slices."""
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
        out.extend(_expand_section_with_tables(
            source_id=source_id,
            rel_path=rel_path,
            level=level,
            heading=heading,
            anchor=anchor,
            start_line=start_line,
            sec_lines=sec_lines,
        ))
    return out


def slice_file(path: Path, *, source_id: str, base_dir: Path | None = None) -> list[dict]:
    text, err = grlib.read_text(path)
    if text is None:
        raise ValueError(f"cannot read {path}: {err}")
    rel = grlib.posix(path.relative_to(base_dir)) if base_dir else path.name
    return slice_markdown(text, source_id=source_id, rel_path=rel)


def _register_markdown_inputs(repo: Path) -> list[tuple[str, Path]]:
    """Return (SRC-id, absolute path) for registered document/decision/answers/reference inputs."""
    reg = grlib.load_register(repo)
    if not isinstance(reg, list):
        return []
    out: list[tuple[str, Path]] = []
    seen_ids: set[str] = set()
    for entry in reg:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        stored = entry.get("stored_at")
        typ = entry.get("type")
        if not sid or not stored or typ not in {"document", "decision", "answers", "reference"}:
            continue
        sid = str(sid)
        if sid in seen_ids:
            continue
        path = repo / str(stored)
        if not path.is_file() or path.suffix.lower() != ".md":
            continue
        seen_ids.add(sid)
        out.append((sid, path))
    return out


def slice_project(repo: Path, project_slug: str | None = None) -> list[dict]:
    """Slice registered client Markdown inputs for a project (includes source-documents/).

    Only uses real `SRC-` ids from `sources.yaml`. Never invents ids. Unregistered files are skipped.
    """
    projects = grlib.project_dirs(repo)
    if project_slug:
        projects = [p for p in projects if p.name == project_slug]
    if not projects:
        return []
    project = projects[0]
    project_rel = grlib.posix(project.relative_to(repo))

    slices: list[dict] = []
    for src_id, path in _register_markdown_inputs(repo):
        rel = grlib.posix(path.relative_to(repo))
        # Limit to this project when the stored path is under the project (or shared product evidence).
        if rel.startswith("projects/") and not rel.startswith(project_rel + "/"):
            continue
        slices.extend(slice_file(path, source_id=src_id, base_dir=repo))
    return slices


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Split Markdown documents into heading/table-row slices.")
    ap.add_argument("--file", type=Path, help="Single Markdown file to slice")
    ap.add_argument("--source-id", default="SRC-000", help="Source ID for --file mode")
    ap.add_argument("--base-dir", type=Path, help="Base directory for relative path in --file mode")
    ap.add_argument("--repo", type=Path, help="Golden repo root for registered-input slicing")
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
