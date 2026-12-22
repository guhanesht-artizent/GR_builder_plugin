"""V3 Input conformance: front matter, headings, table columns, ID column unique, `affects` / Q-IDs exist,
row counts match the register. Fail: block. Re-lints every registered input (lint_inputs.py is the rule set)."""
from __future__ import annotations

import grlib
import lint_inputs

from .common import Ctx, Finding

L = "V3"


def _f(sev, code, path, line, msg):
    return Finding(L, sev, code, path, line, msg)


def run(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    inputs = [e for e in ctx.register if e.get("type") in lint_inputs.INPUT_TYPES and e.get("stored_at")]
    registered = {e["stored_at"] for e in inputs}
    if inputs:
        known = lint_inputs.collect_known(ctx.root)
    for e in inputs:
        p = ctx.root / e["stored_at"]
        if not p.is_file():
            continue  # V2 reports the missing original
        res = lint_inputs.lint_file(p, known, display=e["stored_at"])
        for i in res.issues:
            out.append(_f("block" if i.severity == "error" else "warn", i.code, i.path, i.line, i.message))
        if e["type"] == "document" and res.source_type == "document":
            have = [{"heading": t.heading, "id_column": t.columns[0] if t.columns else "", "rows": len(t.rows)}
                    for t in res.tables]
            want = e.get("tables") or []
            if have != want:
                out.append(_f("block", "row-count-mismatch", e["stored_at"], 1,
                              f"{e['id']}: tables in the file {_fmt(have)} differ from the register {_fmt(want)}"))
        if res.source_type and res.source_type != e["type"]:
            out.append(_f("block", "type-mismatch", e["stored_at"], 1,
                          f"{e['id']}: registered as {e['type']} but front matter says {res.source_type}"))
    for p in ctx.all_files:
        rel = ctx.rel(p)
        if p.suffix == ".md" and ctx.in_originals(rel) and p.name != "README.md" and rel not in registered:
            text, _ = grlib.read_text(p)
            fm = grlib.split_front_matter(text or "")
            if isinstance(fm.data, dict) and fm.data.get("source_type") in lint_inputs.INPUT_TYPES:
                out.append(_f("warn", "unregistered-input", rel, 1, "client input is in source-documents but not in the register; run intake.py"))
    return out


def _fmt(tables: list[dict]) -> str:
    return "[" + ", ".join(f"{t['heading']}:{t['rows']}" for t in tables) + "]"
