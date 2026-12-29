"""Intake client inputs: lint -> SHA-256 -> copy byte-for-byte -> register -> evidence index.

    python intake.py --repo GOLDEN_REPO [--project SLUG | --product SLUG] FILE...

An input that fails lint is NOT stored or registered; its `file:line: message` problems are printed
and the exit code is 1. An input whose bytes are already registered is skipped. The original is
never modified. `sources.yaml` is written only by this script and pin.py.
No model calls. Deps: PyYAML, jsonschema.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402
import lint_inputs  # noqa: E402

ROLE_KEY = {"document": "provided_by_role", "decision": "decided_by_role", "answers": "answered_by_role"}
INDEX_COLUMNS = ["Source", "Original (intake name)", "Kept at", "SHA-256", "Type", "Received"]


def _store_name(sdir: Path, original: str, sid: str) -> str:
    if not (sdir / original).exists():
        return original
    p = Path(original)
    return f"{p.stem}-{sid}{p.suffix}"


def _supersede(repo: Path, entries: list[dict], old_id: str, new_id: str) -> str | None:
    """Mark old_id superseded, move its original to the archive. Returns an error or None."""
    old = next((e for e in entries if e["id"] == old_id), None)
    if old is None:
        return f"supersedes {old_id}, which is not in the register"
    if old.get("superseded_by"):
        return f"{old_id} is already superseded by {old['superseded_by']}"
    src = repo / old["stored_at"]
    adir = grlib.archive_dir(src.parent, repo)
    adir.mkdir(parents=True, exist_ok=True)
    dst = adir / src.name
    if dst.exists():
        dst = adir / f"{src.stem}-{old_id}{src.suffix}"
    shutil.move(str(src), str(dst))
    old["stored_at"] = grlib.posix(dst.relative_to(repo))
    old["superseded_by"] = new_id
    # keep the evidence index pointing at the archived copy
    idx, _ = grlib.index_file_for(repo, src.parent)
    if idx.is_file():
        new_link = _rel_link(idx, dst)
        text = idx.read_text(encoding="utf-8").replace(f"({_rel_link(idx, src)})", f"({new_link})")
        idx.write_text(text, encoding="utf-8", newline="\n")
    return None


def intake(repo: Path, files: list[Path], project: str | None = None, product: str | None = None,
           received: str | None = None) -> dict:
    """Returns {"registered": [...], "skipped": [...], "rejected": [{"file", "issues"}]}."""
    repo = repo.resolve()
    if not (repo / "repo-manifest.yaml").is_file():
        raise ValueError(f"{repo} is not a golden repo (no repo-manifest.yaml)")
    sdir = grlib.source_dir(repo, project, product)
    sdir.mkdir(parents=True, exist_ok=True)
    idx_file, idx_heading = grlib.index_file_for(repo, sdir)
    received = received or grlib.today()
    known_base = lint_inputs.collect_known(repo)

    # first pass: lint everything (the batch's own ID columns count as known IDs)
    first = [lint_inputs.lint_file(f) for f in files]
    out = {"registered": [], "skipped": [], "rejected": []}
    for f, pre in zip(files, first):
        known = lint_inputs.Known(set(known_base.ids), known_base.questions)
        for other in first:
            for t in other.tables:
                for _, cells in t.rows:
                    if cells and cells[0]:
                        known.ids.add(cells[0])
        pack = (pre.fm or {}).get("pack") if pre.fm else None
        if isinstance(pack, str):
            known.questions = lint_inputs._questions(repo, pack)
        res = lint_inputs.lint_file(f, known)
        if res.errors:
            out["rejected"].append({"file": str(f), "issues": [i.format() for i in res.issues]})
            continue

        entries = grlib.load_register(repo)
        digest = grlib.sha256_file(f)
        dup = next((e for e in entries if e.get("sha256") == digest), None)
        if dup:
            out["skipped"].append({"file": str(f), "reason": f"identical bytes already registered as {dup['id']}"})
            continue
        fm = res.fm or {}
        supersedes = fm.get("supersedes")
        if supersedes and not any(e["id"] == supersedes for e in entries):
            out["rejected"].append({"file": str(f), "issues": [
                f"{f}:1: supersedes {supersedes}, which is not in the register"]})
            continue

        sid = grlib.next_id("SRC", [e["id"] for e in entries], 3)
        name = _store_name(sdir, f.name, sid)
        dst = sdir / name
        shutil.copyfile(f, dst)  # byte-for-byte
        if grlib.sha256_file(dst) != digest:  # paranoia: the copy must hash identically
            dst.unlink()
            raise RuntimeError(f"copy of {f} does not match its hash")

        entry: dict = {"id": sid, "type": res.source_type, "stored_at": grlib.posix(dst.relative_to(repo)),
                       "sha256": digest, "received": received}
        role = fm.get(ROLE_KEY.get(res.source_type or "", ""))
        if role:
            entry["provided_by_role"] = role
        if fm.get("classification"):
            entry["classification"] = fm["classification"]
        entry["lint"] = "pass"
        tabs = [{"heading": t.heading, "id_column": t.columns[0], "rows": len(t.rows)} for t in res.tables
                if res.source_type == "document"]
        if tabs:
            entry["tables"] = tabs
        entry["supersedes"] = supersedes if res.source_type in ("document", "decision") else None
        entries.append(entry)

        if supersedes:
            err = _supersede(repo, entries, supersedes, sid)
            if err:
                dst.unlink()
                out["rejected"].append({"file": str(f), "issues": [f"{f}:1: {err}"]})
                continue
        grlib.save_register(repo, entries)
        grlib.add_index_row(idx_file, idx_heading, INDEX_COLUMNS,
                            [sid, f.name, f"[{name}]({_rel_link(idx_file, dst)})", f"`{digest}`",
                             res.source_type, received])
        out["registered"].append({"id": sid, "file": str(f), "stored_at": entry["stored_at"], "sha256": digest})
    return out


def _rel_link(from_file: Path, to: Path) -> str:
    import os
    return grlib.posix(os.path.relpath(to, from_file.parent))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--repo", required=True, help="golden repo root")
    ap.add_argument("--project", help="project slug (default: the only project)")
    ap.add_argument("--product", help="store under this product's evidence instead of a project")
    ap.add_argument("--received", help="received date YYYY-MM-DD (default: today)")
    args = ap.parse_args(argv)
    try:
        res = intake(Path(args.repo), [Path(f) for f in args.files], args.project, args.product, args.received)
    except (ValueError, RuntimeError) as e:
        print(f"intake: {e}", file=sys.stderr)
        return 1
    for r in res["registered"]:
        print(f"{r['id']}  {r['stored_at']}  sha256={r['sha256'][:12]}…")
    for s in res["skipped"]:
        print(f"skipped {s['file']}: {s['reason']}")
    for r in res["rejected"]:
        for line in r["issues"]:
            print(line)
        print(f"rejected {r['file']}: lint failed, not stored", file=sys.stderr)
    return 1 if res["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
