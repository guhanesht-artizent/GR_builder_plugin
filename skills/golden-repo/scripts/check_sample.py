"""Validate a golden repo's manifests and artifact front matter against the phase-0 schemas.

    python check_sample.py <golden-repo-root> [--report REPORT.md] [--json out.json]

Checks:
  * repo-manifest.yaml, products/*/product-manifest.yaml, projects/*/project-manifest.yaml
  * YAML front matter of every *.md (files without front matter are listed, not failed)
  * the `metadata:` block of every *.meta.yaml
  * the filled examples inside templates/inputs/*.md (self-test of the input schemas)
Exit code: 0 if no failure, 1 otherwise. No model calls. Deps: PyYAML, jsonschema.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCHEMAS = SKILL / "schemas"
INPUT_TEMPLATES = SKILL / "templates" / "inputs"
FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
EXAMPLE_RE = re.compile(r"FILLED EXAMPLE\s*\n---\r?\n(.*?)\r?\n---\r?\n", re.S)
SKIP_DIRS = {".git", ".vscode", "node_modules"}


class _Loader(yaml.SafeLoader):
    """SafeLoader that keeps dates as ISO strings (schemas validate strings)."""


_Loader.add_constructor("tag:yaml.org,2002:timestamp", lambda l, n: l.construct_scalar(n))


def load_yaml(text: str):
    return yaml.load(text, Loader=_Loader)


def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8")))


def errors(v: Draft202012Validator, data) -> list[str]:
    out = []
    for e in sorted(v.iter_errors(data), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in e.path) or "(root)"
        msg = e.message if len(e.message) < 160 else e.message[:157] + "..."
        out.append(f"{where}: {msg}")
    return out


def walk(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and not (SKIP_DIRS & set(p.relative_to(root).parts)):
            yield p


def run(root: Path) -> dict:
    v = {n: validator(n) for n in ["repo-manifest", "product-manifest", "project-manifest", "artifact-front-matter",
                                   "input-document", "input-decision", "input-answers", "input-reference"]}
    results = []  # {path, kind, errors}
    no_fm = []

    def check(path: str, kind: str, data):
        results.append({"path": path, "kind": kind, "errors": errors(v[kind], data) if data is not None else ["empty or unparseable"]})

    rel = lambda p: p.relative_to(root).as_posix()
    for p in walk(root):
        r = rel(p)
        try:
            if r == "repo-manifest.yaml":
                check(r, "repo-manifest", load_yaml(p.read_text(encoding="utf-8")))
            elif p.name == "product-manifest.yaml":
                check(r, "product-manifest", load_yaml(p.read_text(encoding="utf-8")))
            elif p.name == "project-manifest.yaml":
                check(r, "project-manifest", load_yaml(p.read_text(encoding="utf-8")))
            elif p.name.endswith(".meta.yaml"):
                d = load_yaml(p.read_text(encoding="utf-8")) or {}
                check(r, "artifact-front-matter", d.get("metadata"))
            elif p.suffix == ".md":
                m = FM_RE.match(p.read_text(encoding="utf-8"))
                if m:
                    check(r, "artifact-front-matter", load_yaml(m.group(1)))
                else:
                    no_fm.append(r)
        except yaml.YAMLError as e:
            results.append({"path": r, "kind": "yaml", "errors": [f"YAML parse error: {str(e).splitlines()[0]}"]})

    # self-test: filled examples in the input templates
    for t in sorted(INPUT_TEMPLATES.glob("*.md")):
        m = EXAMPLE_RE.search(t.read_text(encoding="utf-8"))
        kind = f"input-{t.stem}"
        if m:
            check(f"templates/inputs/{t.name}#example", kind, load_yaml(m.group(1)))
        else:
            results.append({"path": f"templates/inputs/{t.name}", "kind": kind, "errors": ["no FILLED EXAMPLE block"]})
    return {"root": str(root), "results": results, "no_front_matter": no_fm}


def write_md(report: dict, out: Path, notes: str):
    res = report["results"]
    by_kind = defaultdict(lambda: [0, 0])
    for r in res:
        by_kind[r["kind"]][0 if not r["errors"] else 1] += 1
    failed = [r for r in res if r["errors"]]
    msg_counts = Counter(re.sub(r"'[^']*'", "'…'", e) for r in failed for e in r["errors"])
    lines = [
        "# Phase 0 report: sample vs schemas",
        "",
        f"Generated {dt.date.today().isoformat()} by `skills/golden-repo/scripts/check_sample.py` against `{Path(report['root']).name}/`. No model calls.",
        "",
        "## Totals",
        "",
        "| Checked as | Pass | Fail |",
        "| --- | --- | --- |",
        *[f"| `{k}` | {p} | {f} |" for k, (p, f) in sorted(by_kind.items())],
        f"| **all** | **{sum(p for p, _ in by_kind.values())}** | **{sum(f for _, f in by_kind.values())}** |",
        "",
        f"Markdown files without front matter (not checked): {len(report['no_front_matter'])}"
        + (": " + ", ".join(f"`{p}`" for p in report["no_front_matter"]) if report["no_front_matter"] else ""),
        "",
        "## Failure patterns",
        "",
        "| Count | Error (values elided) |",
        "| --- | --- |",
        *[f"| {n} | {m.replace('|', '\\|')} |" for m, n in msg_counts.most_common()],
        "",
        "## Failures by file",
        "",
    ]
    if not failed:
        lines.append("None.")
    for r in failed:
        lines.append(f"- `{r['path']}` ({r['kind']})")
        for e in r["errors"]:
            lines.append(f"  - {e}")
    lines += ["", notes.rstrip(), ""]
    out.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--notes", type=Path, help="Markdown appended to the report (classification of failures)")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    rep = run(a.root.resolve())
    if a.json:
        a.json.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    if a.report:
        write_md(rep, a.report, a.notes.read_text(encoding="utf-8") if a.notes else "")
    n_fail = sum(1 for r in rep["results"] if r["errors"])
    print(f"checked {len(rep['results'])}, failed {n_fail}, no front matter {len(rep['no_front_matter'])}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
