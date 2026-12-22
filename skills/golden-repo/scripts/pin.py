"""Pin a code repo to a full commit: record SHA, per-file SHA-256 inventory, reachability.

    python pin.py --repo GOLDEN_REPO --source URL_OR_LOCAL_PATH (--commit 40HEX | --ref REF)
                  [--local CLONE] [--name NAME] [--path PREFIX ...] [--project SLUG]

* Short SHAs are rejected (`--commit` must be 40 lowercase hex; a short hex `--ref` is rejected too).
* Content hashes are of the committed blobs (not the working tree), one `sha256  path` line per file
  in `inventories/<name>.files.sha256`. `--path` limits the inventory to those folders or files.
* A repo that cannot be read is still registered, `access: unreachable`, with an open item (OI-)
  in the project register; nothing about its code may then be claimed.
No model calls. Deps: PyYAML, jsonschema, git on PATH.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

INDEX_COLUMNS = ["Source", "Original (intake name)", "Kept at", "SHA-256", "Type", "Received"]
SHORT_HEX = re.compile(r"^[0-9a-fA-F]{4,39}$")
BATCH = 400


class PinError(ValueError):
    pass


def check_commit(commit: str) -> None:
    if not grlib.SHA40.match(commit):
        raise PinError(f"commit must be the full 40-character lowercase SHA, got '{commit}' (short SHAs are rejected)")


def _slug(source: str) -> str:
    tail = re.split(r"[\\/]", source.rstrip("/\\"))[-1]
    tail = re.sub(r"\.git$", "", tail)
    return re.sub(r"[^a-z0-9]+", "-", tail.lower()).strip("-") or "repo"


def _no_credentials(url: str) -> None:
    if re.match(r"^[a-z][a-z0-9+.-]*://[^/@\s]+:[^/@\s]+@", url, re.I):
        raise PinError("repo URL embeds credentials; remove them (secrets never go in the golden repo)")


def _commit_exists(clone: Path, commit: str) -> bool:
    return grlib.git(["cat-file", "-e", f"{commit}^{{commit}}"], cwd=clone).returncode == 0


def _resolve_ref(clone: Path, ref: str) -> str | None:
    r = grlib.git(["rev-parse", "--verify", "-q", f"{ref}^{{commit}}"], cwd=clone)
    out = r.stdout.decode().strip()
    return out if r.returncode == 0 and grlib.SHA40.match(out) else None


def inventory(clone: Path, commit: str, prefixes: list[str] | None) -> list[tuple[str, str]]:
    """[(sha256, path)] of every committed file (submodules skipped), sorted by path."""
    r = grlib.git(["ls-tree", "-r", "-z", commit], cwd=clone, timeout=300)
    if r.returncode != 0:
        raise PinError(f"git ls-tree failed: {r.stderr.decode(errors='replace').strip()[:200]}")
    blobs: list[tuple[str, str]] = []
    for rec in r.stdout.split(b"\0"):
        if not rec:
            continue
        meta, _, path_b = rec.partition(b"\t")
        mode, typ, sha = meta.decode().split()
        path = path_b.decode("utf-8", errors="replace")
        if typ != "blob":
            continue
        if prefixes and not any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in prefixes):
            continue
        blobs.append((sha, path))
    out: list[tuple[str, str]] = []
    for i in range(0, len(blobs), BATCH):
        chunk = blobs[i:i + BATCH]
        proc = grlib.git(["cat-file", "--batch"], cwd=clone, timeout=600,
                         input=("".join(f"{s}\n" for s, _ in chunk)).encode())
        data, pos = proc.stdout, 0
        for sha, path in chunk:
            nl = data.index(b"\n", pos)
            header = data[pos:nl].decode().split()
            if len(header) != 3 or header[1] != "blob":
                raise PinError(f"unexpected cat-file output for {path}")
            size = int(header[2])
            content = data[nl + 1: nl + 1 + size]
            out.append((grlib.sha256_bytes(content), path))
            pos = nl + 1 + size + 1
    return sorted(out, key=lambda t: t[1])


def _fetch_to_temp(url: str, commit: str, tmp: Path) -> bool:
    grlib.git(["init", "--bare", "-q", str(tmp)])
    r = grlib.git(["fetch", "--depth", "1", "-q", grlib.normalize_remote(url), commit], cwd=tmp, timeout=300)
    return r.returncode == 0 and _commit_exists(tmp, commit)


def pin(golden: Path, source: str, commit: str | None = None, ref: str | None = None,
        local: Path | None = None, name: str | None = None, paths: list[str] | None = None,
        project: str | None = None, received: str | None = None) -> dict:
    golden = golden.resolve()
    if not (golden / "repo-manifest.yaml").is_file():
        raise PinError(f"{golden} is not a golden repo (no repo-manifest.yaml)")
    if not grlib.git_available():
        raise PinError("git is not available on PATH")
    _no_credentials(source)
    if commit is None and ref is None:
        raise PinError("give --commit (40 hex) or --ref")
    if commit is not None:
        check_commit(commit)
    if ref is not None and SHORT_HEX.match(ref):
        raise PinError(f"--ref '{ref}' looks like a short SHA; give the full 40-character SHA with --commit")

    clone = local or (Path(source) if Path(source).exists() else None)
    tmpdir = None
    reachable = False
    if clone is not None and clone.exists():
        reachable = True
        if commit is None:
            commit = _resolve_ref(clone, ref or "")
            if commit is None:
                reachable = False
        elif not _commit_exists(clone, commit):
            reachable = False
    else:
        if commit is None:  # resolve a ref on the remote
            r = grlib.git(["ls-remote", grlib.normalize_remote(source), ref or ""], timeout=30)
            first = r.stdout.decode().split()
            if r.returncode == 0 and first and grlib.SHA40.match(first[0]):
                commit = first[0]
        if commit is not None and grlib.repo_reachable(source):
            tmpdir = tempfile.TemporaryDirectory()
            if _fetch_to_temp(source, commit, Path(tmpdir.name)):
                clone, reachable = Path(tmpdir.name), True
    if commit is None:
        raise PinError(f"could not resolve --ref '{ref}' to a commit; give the full SHA with --commit")

    try:
        entries = grlib.load_register(golden)
        same = next((e for e in entries if e.get("type") == "code-repo" and e.get("repo") == source
                     and e.get("commit") == commit), None)
        if same:
            return {"id": same["id"], "access": same["access"], "files": None, "skipped": True,
                    "reason": f"{source}@{commit[:12]} already registered as {same['id']}"}
        slug = name or _slug(source)
        inv_dir = golden / "inventories"
        inv_dir.mkdir(exist_ok=True)
        inv_name = f"{slug}.files.sha256"
        if (inv_dir / inv_name).exists():
            inv_name = f"{slug}-{commit[:12]}.files.sha256"
        sid = grlib.next_id("SRC", [e["id"] for e in entries], 3)
        entry: dict = {"id": sid, "type": "code-repo", "repo": source, "commit": commit,
                       "file_hashes": f"inventories/{inv_name}"}
        head = f"# repo: {source}\n# commit: {commit}\n"
        nfiles = 0
        if reachable and clone is not None:
            inv = inventory(clone, commit, paths)
            nfiles = len(inv)
            (inv_dir / inv_name).write_text(head + "".join(f"{h}  {p}\n" for h, p in inv), encoding="utf-8", newline="\n")
            entry["access"] = "reachable"
        else:
            (inv_dir / inv_name).write_text(head + "# unreachable: no files could be hashed\n", encoding="utf-8", newline="\n")
            entry["access"] = "unreachable"
            reg_files = grlib.register_files(golden)
            target = None
            if project:
                target = golden / "projects" / project / "00-governance" / "open-items-register.md"
            elif len(reg_files) == 1:
                target = reg_files[0]
            if target is None or not target.is_file():
                raise PinError("repo is unreachable, so an open item is required: say which project with --project")
            entry["open_item"] = grlib.add_open_item(
                target, f"Code repo unreachable: {source} @ {commit[:12]}",
                "The repo or commit could not be read, so nothing about its code can be claimed or verified. Provide access or a code export.",
                "Delivery Lead", "H")
        entries.append(entry)
        grlib.save_register(golden, entries)
        _index_row(golden, project, sid, source, commit, inv_name, entry["access"], received or grlib.today())
        return {"id": sid, "access": entry["access"], "files": nfiles, "skipped": False,
                "open_item": entry.get("open_item"), "inventory": f"inventories/{inv_name}"}
    finally:
        if tmpdir is not None:
            try:
                tmpdir.cleanup()
            except OSError:
                pass


def _index_row(golden: Path, project: str | None, sid: str, source: str, commit: str, inv: str,
               access: str, received: str) -> None:
    try:
        sdir = grlib.source_dir(golden, project)
    except ValueError:
        return
    idx, heading = grlib.index_file_for(golden, sdir)
    if not idx.is_file():
        return
    grlib.add_index_row(idx, heading, INDEX_COLUMNS,
                        [sid, source, f"Referenced, not copied ({access}); commit `{commit}`",
                         f"n/a; per-file hashes in `inventories/{inv}`", "code-repo", received])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, help="golden repo root")
    ap.add_argument("--source", required=True, help="repo URL or local path")
    ap.add_argument("--commit", help="full 40-char commit SHA")
    ap.add_argument("--ref", help="branch/tag to resolve to a full SHA")
    ap.add_argument("--local", help="local clone to read content from")
    ap.add_argument("--name", help="inventory name (default: from the repo URL)")
    ap.add_argument("--path", action="append", help="limit inventory to this folder/file (repeatable)")
    ap.add_argument("--project", help="project slug for the evidence index / open item")
    ap.add_argument("--received", help="YYYY-MM-DD (default: today)")
    a = ap.parse_args(argv)
    try:
        r = pin(Path(a.repo), a.source, a.commit, a.ref, Path(a.local) if a.local else None, a.name,
                a.path, a.project, a.received)
    except (PinError, subprocess.SubprocessError, ValueError) as e:
        print(f"pin: {e}", file=sys.stderr)
        return 1
    if r.get("skipped"):
        print(r["reason"])
    elif r["access"] == "reachable":
        print(f"{r['id']}  reachable  {r['files']} files hashed -> {r['inventory']}")
    else:
        print(f"{r['id']}  UNREACHABLE  open item {r['open_item']} recorded; no code claims allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
