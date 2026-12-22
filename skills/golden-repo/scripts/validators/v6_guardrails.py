"""V6 Guardrails: secrets, credentials, account IDs, PII/PAN, person names. Fail: block.

Stored originals (source-documents/) are the client's own files: hits there are warnings, because the
tool must not edit them, but the golden repo should not be built on top of them unreviewed.
Binary files (.docx, .xlsx, images) are not scanned.
"""
from __future__ import annotations

import guardrails
import grlib

from .common import TEXT_EXT, Ctx, Finding

L = "V6"
MAX_BYTES = 5_000_000
SKIP_TOP = {"inventories"}


def run(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    roles = grlib.load_roles(ctx.root)
    for p in ctx.all_files:
        if p.suffix.lower() not in TEXT_EXT and p.name != ".env":
            continue
        rel = ctx.rel(p)
        if rel.split("/")[0] in SKIP_TOP or p.name == grlib.REGISTER:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        text, _ = grlib.read_text(p)
        if text is None:
            continue
        sev = "warn" if ctx.in_originals(rel) and p.name != "README.md" else "block"
        for h in guardrails.scan_text(text, path=rel, roles=roles):
            out.append(Finding(L, sev, h.kind, rel, h.line, h.message))
    return out
