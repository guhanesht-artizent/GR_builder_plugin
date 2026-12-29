"""Place ledger claims on the pages of the GR's structure (phase 6).

    python placement.py --repo GOLDEN_REPO [--write] [--project SLUG] [--product SLUG]

For every claim without a `target`, picks the structure slot whose `kinds` include the claim's kind; when
several do, the one whose path and purpose share the most words with the claim and its citation. A `{module}`
in the slot path is filled with the module the claim names (from `repeat.module`); `{project}`/`{product}`
with the only project/product, or the ones given. Claims no slot accepts, or whose module is unknown, are
reported as unplaced and keep no target.

--write sets `target` on the claims in ledger/claims.jsonl (other fields untouched). The writer agent drafts
each target page from the claims placed on it. Deterministic, no model calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

WORD_RE = re.compile(r"[a-z][a-z0-9]{2,}")


def _words(text: str) -> set[str]:
    return set(WORD_RE.findall(text.lower().replace("-", " ").replace("_", " ")))


def _module_for(text: str, modules: list[str]) -> str | None:
    low = text.lower()
    hits = [m for m in modules if re.search(rf"(?<![a-z0-9]){re.escape(m)}(?![a-z0-9])", low)
            or re.search(rf"(?<![a-z0-9]){re.escape(m.replace('-', ' '))}(?![a-z0-9])", low)]
    return max(hits, key=len) if hits else None


def candidates(structure: dict, kind: str) -> list[tuple[str, dict]]:
    return [(n, e) for n, e in (structure.get("slots") or {}).items()
            if isinstance(e, dict) and kind in (e.get("kinds") or [])]


def place(claim: dict, structure: dict, vars: dict[str, str | None]) -> tuple[str | None, str]:
    """(repo-relative target or None, reason)."""
    cands = candidates(structure, claim.get("kind", ""))
    if not cands:
        return None, f"no slot takes {claim.get('kind')}"
    # only the cited file's own name and anchor: folder names (projects/<slug>/...) say nothing about the claim
    cite = " ".join(str(c).split(":", 1)[-1].rsplit("/", 1)[-1] if "#" not in str(c)
                    else str(c).split(":", 1)[-1].split("#")[0].rsplit("/", 1)[-1] + " " + str(c).split("#", 1)[1]
                    for c in claim.get("citations") or [])
    cw = _words(claim.get("text", "") + " " + cite)
    # a claim that names a module belongs on a module page; one that names none, on a page without {module}
    modules = list((structure.get("repeat") or {}).get("module") or [])
    named = _module_for(claim.get("text", "") + " " + cite, modules) if modules else None
    with_mod = [ne for ne in cands if "{module}" in " ".join(ne[1].get("paths") or [])]
    without = [ne for ne in cands if ne not in with_mod]
    if named and with_mod:
        cands = with_mod
    elif not named and without:
        cands = without
    scored = sorted(cands, key=lambda ne: (-len(cw & _words(" ".join(ne[1].get("paths") or []) + " "
                                                            + str(ne[1].get("purpose_text", "")))), ne[0]))
    name, entry = scored[0]
    path = (entry.get("paths") or [None])[0]
    if not path:
        return None, f"slot {name} has no path"
    if "{module}" in path:
        modules = list((structure.get("repeat") or {}).get("module") or [])
        mod = _module_for(claim.get("text", "") + " " + cite, modules)
        if not mod:
            return None, f"slot {name} needs a module; none of {modules} is named"
        path = path.replace("{module}", mod)
    for var in ("project", "product"):
        if "{" + var + "}" in path:
            if not vars.get(var):
                return None, f"slot {name} needs a {var}; say which"
            path = path.replace("{" + var + "}", vars[var])
    return path, name


def run(repo: Path, project: str | None = None, product: str | None = None, write: bool = False) -> dict:
    structure = grlib.load_structure(repo)
    projs, prods = grlib.project_dirs(repo), grlib.product_dirs(repo)
    vars = {"project": project or (projs[0].name if len(projs) == 1 else None),
            "product": product or (prods[0].name if len(prods) == 1 else None)}
    f = repo / "ledger" / "claims.jsonl"
    lines = f.read_text(encoding="utf-8").splitlines() if f.is_file() else []
    out_lines, targets, unplaced = [], Counter(), Counter()
    for ln in lines:
        if not ln.strip():
            out_lines.append(ln)
            continue
        c = json.loads(ln)
        if not c.get("target"):
            target, why = place(c, structure, vars)
            if target:
                c["target"] = target
                targets[target] += 1
            else:
                unplaced[why] += 1
        else:
            targets[c["target"]] += 1
        out_lines.append(json.dumps(c, ensure_ascii=False))
    if write and lines:
        f.write_text("\n".join(out_lines) + "\n", encoding="utf-8", newline="\n")
    return {"structure": structure.get("id"), "targets": dict(targets), "unplaced": dict(unplaced),
            "claims": sum(1 for ln in lines if ln.strip())}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--project")
    ap.add_argument("--product")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    r = run(args.repo, args.project, args.product, args.write)
    placed = sum(r["targets"].values())
    print(f"structure {r['structure']}: {placed} of {r['claims']} claims placed on {len(r['targets'])} pages")
    for t, n in sorted(r["targets"].items(), key=lambda x: -x[1]):
        print(f"  {n:5d}  {t}")
    for why, n in sorted(r["unplaced"].items(), key=lambda x: -x[1]):
        print(f"  unplaced {n:5d}  {why}")
    if not args.write:
        print("(dry run; --write sets target on the claims)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
