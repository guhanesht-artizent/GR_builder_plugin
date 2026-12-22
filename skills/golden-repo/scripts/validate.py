"""Validate a golden repo: layers V1, V2, V3, V5, V6 (V4 traceability and V7 grounding come later).

    python validate.py GOLDEN_REPO [--layers V1,V2] [--offline] [--check-repos] [--json FILE] [--text FILE]

Prints a text report; --json writes the same findings as JSON. Exit 1 if any layer has a `block`.
Network: V2 asks `git ls-remote` about repos named in evidence tables but not registered (15 s timeout,
no credentials prompts). `--offline` skips that. `--check-repos` also re-checks registered repos.
No model calls. Deps: PyYAML, jsonschema.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validators import v1_structure, v2_integrity, v3_inputs, v5_facts, v6_guardrails  # noqa: E402
from validators.common import Ctx, Finding  # noqa: E402

LAYERS = {
    "V1": ("Structure", v1_structure),
    "V2": ("Source integrity", v2_integrity),
    "V3": ("Input conformance", v3_inputs),
    "V5": ("No invented facts", v5_facts),
    "V6": ("Guardrails", v6_guardrails),
}


def run_all(root: Path, layers: list[str] | None = None, offline: bool = False, check_repos: bool = False) -> dict:
    ctx = Ctx(root, offline=offline, check_repos=check_repos)
    chosen = layers or list(LAYERS)
    findings: list[Finding] = []
    summary = {}
    for key in chosen:
        name, mod = LAYERS[key]
        fs = mod.run(ctx)
        findings += fs
        blocks = sum(1 for f in fs if f.severity == "block")
        warns = sum(1 for f in fs if f.severity == "warn")
        summary[key] = {"name": name, "status": "block" if blocks else ("warn" if warns else "pass"),
                        "blocks": blocks, "warnings": warns}
    return {"root": str(ctx.root), "blocked": any(s["blocks"] for s in summary.values()),
            "layers": summary, "findings": [f.as_dict() for f in findings]}


def text_report(rep: dict, max_per_layer: int = 200) -> str:
    out = [f"Golden repo validation: {rep['root']}", ""]
    for key, s in rep["layers"].items():
        out.append(f"{key} {s['name']:<20} {s['status'].upper():<6} blocks={s['blocks']} warnings={s['warnings']}")
    out.append("")
    for key in rep["layers"]:
        fs = [f for f in rep["findings"] if f["layer"] == key]
        if not fs:
            continue
        out.append(f"--- {key} ---")
        for f in sorted(fs, key=lambda f: (f["severity"] != "block", f["path"], f["line"]))[:max_per_layer]:
            out.append(f"{f['path']}:{f['line']}: [{f['severity']}] {f['code']}: {f['message']}")
        if len(fs) > max_per_layer:
            out.append(f"... {len(fs) - max_per_layer} more")
        out.append("")
    out.append("RESULT: BLOCKED" if rep["blocked"] else "RESULT: ok (no blocking findings)")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("--layers", help="comma list, e.g. V1,V2 (default: all)")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--check-repos", action="store_true")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--text", dest="text_out")
    a = ap.parse_args(argv)
    layers = [x.strip().upper() for x in a.layers.split(",")] if a.layers else None
    if layers and any(x not in LAYERS for x in layers):
        print(f"unknown layer in {a.layers}; known: {', '.join(LAYERS)}", file=sys.stderr)
        return 2
    root = Path(a.root)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    rep = run_all(root, layers, a.offline, a.check_repos)
    txt = text_report(rep)
    print(txt)
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(rep, indent=2), encoding="utf-8")
    if a.text_out:
        Path(a.text_out).write_text(txt + "\n", encoding="utf-8")
    return 1 if rep["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main())
