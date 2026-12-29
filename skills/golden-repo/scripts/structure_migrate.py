"""Move a golden repo to another structure (phase 7). Never deletes content.

    python structure_migrate.py --repo GOLDEN_REPO --to lean|standard|PATH/structure.yaml [--apply]

Every file under a slot (or control path) of the current structure moves to the slot of the same name in the
target structure, keeping its {project}/{product}/{module} values. Files whose slot the target lacks go to
`.gr/unplaced/<old path>`. A file is never written over: if the target path already exists with different
content, the incoming file goes to `.gr/unplaced/` too. Relative markdown links in every page are rewritten to
the new locations. Files in no slot stay where they are (reported). The target structure is then installed as
`.gr/structure.yaml`. Without --apply nothing changes; the plan is printed.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

LINK_RE = re.compile(r"(\]\()([^)\s]+)(\))")
VAR_RE = re.compile(r"\{(\w+)\}")


def _entries(st: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for group in ("control", "slots"):
        for name, raw in (st.get(group) or {}).items():
            if isinstance(raw, str):
                out[name] = [raw]
            elif isinstance(raw, dict):
                out[name] = list(raw.get("paths") or ([raw["path"]] if raw.get("path") else []))
    return out


def _pattern_rx(pat: str) -> re.Pattern:
    """`projects/{project}/x.md` -> regex with named groups; a folder pattern also matches files under it."""
    parts = VAR_RE.split(pat)
    rx = ""
    for i, part in enumerate(parts):
        rx += re.escape(part) if i % 2 == 0 else f"(?P<{part}>[^/]+)"
    return re.compile("^" + rx + r"(?P<_rest>/.+)?$")


def _fill(pat: str, vals: dict[str, str]) -> str | None:
    missing = [v for v in VAR_RE.findall(pat) if v not in vals]
    if missing or "*" in pat or "?" in pat:  # a wildcard target cannot name the file: leave it unplaced
        return None
    return VAR_RE.sub(lambda m: vals[m.group(1)], pat)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def plan(repo: Path, target: Path) -> dict:
    old = _entries(grlib.load_structure(repo))
    new_st = grlib.read_structure(target)
    new = _entries(new_st)
    moves: dict[str, str] = {}
    unplaced: list[str] = []
    stay: list[str] = []
    for f in sorted(p for p in repo.rglob("*") if p.is_file()):
        rel = f.relative_to(repo).as_posix()
        if rel.startswith((".gr/unplaced/", ".git/", "ledger/", "questionnaires/")) or rel in (
                "sources.yaml", "gr-profile.yaml", ".gr/structure.yaml", ".gr/provenance.yaml"):
            continue
        hit = None
        for name, pats in old.items():
            for i, pat in enumerate(pats):
                m = _pattern_rx(pat).match(rel)
                if m:
                    hit = (name, i, {k: v for k, v in m.groupdict().items() if k != "_rest" and v}, m.group("_rest") or "")
                    break
            if hit:
                break
        if not hit:
            stay.append(rel)
            continue
        name, i, vals, rest = hit
        tpats = new.get(name) or []
        dest = _fill(tpats[i], vals) if i < len(tpats) else None  # n-th path of a slot maps to the n-th path
        if dest is None:
            unplaced.append(rel)
            moves[rel] = f".gr/unplaced/{rel}"
        elif dest + rest != rel:
            moves[rel] = dest + rest
    return {"moves": moves, "unplaced": unplaced, "stay": stay, "target_id": new_st.get("id")}


def _rewrite_links(repo: Path, moves: dict[str, str]) -> int:
    """Fix relative links in every markdown file after the moves (old location -> new location)."""
    back = {v: k for k, v in moves.items()}
    changed = 0
    for f in repo.rglob("*.md"):
        rel_new = f.relative_to(repo).as_posix()
        rel_old = back.get(rel_new, rel_new)
        with f.open(encoding="utf-8", errors="replace", newline="") as fh:  # keep the page's own line endings
            text = fh.read()

        def fix(m: re.Match) -> str:
            link = m.group(2)
            if re.match(r"^([a-z][a-z0-9+.-]*:|//|#)", link, re.I):
                return m.group(0)
            path, hsh, anchor = link.partition("#")
            old_target = os.path.normpath(os.path.join(os.path.dirname(rel_old), path)).replace("\\", "/")
            new_target = moves.get(old_target, old_target)
            new_link = os.path.relpath(new_target, os.path.dirname(rel_new) or ".").replace("\\", "/")
            if new_link == path or (rel_old == rel_new and new_target == old_target):
                return m.group(0)
            return m.group(1) + new_link + hsh + anchor + m.group(3)

        new_text = LINK_RE.sub(fix, text)
        if new_text != text:
            with f.open("w", encoding="utf-8", newline="") as fh:
                fh.write(new_text)
            changed += 1
    return changed


def apply(repo: Path, target: Path, p: dict) -> dict:
    done: dict[str, str] = {}
    for src_rel, dst_rel in p["moves"].items():
        src, dst = repo / src_rel, repo / dst_rel
        if any(par.is_file() for par in dst.parents if repo in par.parents or par == repo) or \
                (dst.exists() and (dst.is_dir() or _sha(dst) != _sha(src))):
            dst_rel = f".gr/unplaced/{src_rel}"
            dst = repo / dst_rel
            p["unplaced"].append(src_rel)
        if dst.exists() and _sha(dst) == _sha(src):
            src.unlink()
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        done[src_rel] = dst_rel
    links = _rewrite_links(repo, done)
    for d in sorted((x for x in repo.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):
        if not any(d.iterdir()):
            d.rmdir()
    (repo / ".gr").mkdir(exist_ok=True)
    (repo / ".gr" / "structure.yaml").write_text(target.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    grlib._structure_cache.clear()
    missing = [pat for pat in grlib.required_patterns(repo) or []
               if not (list(repo.glob(pat)) if "*" in pat else (repo / pat).exists())]
    return {"moved": len(done), "links_rewritten": links, "missing_required": missing}


def resolve_target(spec: str) -> Path:
    p = Path(spec)
    if p.is_file():
        return p
    packaged = grlib.STRUCTURES / spec / "structure.yaml"
    if packaged.is_file():
        return packaged
    raise ValueError(f"unknown structure {spec!r}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--to", required=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        target = resolve_target(args.to)
        p = plan(args.repo, target)
    except ValueError as e:
        print(f"structure_migrate: {e}", file=sys.stderr)
        return 1
    for s, d in p["moves"].items():
        print(f"MOVE {s} -> {d}")
    for s in p["stay"]:
        print(f"STAY {s} (in no slot)")
    print(f"{len(p['moves'])} moves ({len(p['unplaced'])} to .gr/unplaced), {len(p['stay'])} files in no slot; "
          f"target {p['target_id']}")
    if args.apply:
        r = apply(args.repo, target, p)
        print(f"applied: {r['moved']} files moved, {r['links_rewritten']} pages had links rewritten")
        for pat in r["missing_required"]:
            print(f"MISSING required by the new structure: {pat} (write it, or scaffold its template)")
    else:
        print("(dry run; --apply makes the moves)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
