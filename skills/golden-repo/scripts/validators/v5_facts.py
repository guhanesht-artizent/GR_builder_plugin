"""V5 No invented facts: client-only fields TBD+OI or cited; stubs stay stubs; no `approved` without an
approval-log entry; legal banner on regulatory content. Fail: block."""
from __future__ import annotations

import re
from pathlib import Path

import grlib

from .common import Ctx, Finding, MdFile

L = "V5"
CITE_RE = re.compile(r"SRC-\d{3,}(?:@[0-9a-f]{40})?:\S+")
CLIENT_SOURCE_TYPES = {"document", "decision", "answers"}
LEDGER_ARTIFACT_TYPES = {"register", "evidence-index"}   # mechanical ledgers: a stub may hold rows
BANNER_RE = re.compile(r"^>\s*\*\*Awaiting source\.\*\*")
LEGAL_RE = re.compile(r"(?is)\b(reviewed|review)\b.{0,120}\blegal\b|\blegal\b.{0,120}\b(reviewed|review)\b")
REG_TYPES = {"regulatory-matrix", "regulatory-assessment"}

# client-only fields that live in whole artifacts (a stub must stay a stub and have an OI)
FIELD_FILES = {
    "risk-appetite": ["global/01-company/risk-appetite.md"],
    "policy-index": ["global/01-company/policy-index.md"],
    "security-baseline": ["global/04-security-privacy-regulatory/security-control-baseline.md"],
    "retention": ["global/00-control-plane/retention-and-disposal.md"],
    "regulatory-scope": ["global/04-security-privacy-regulatory/regulatory-applicability-matrix.md",
                         "projects/*/00-governance/regulatory-applicability.md"],
    "role-owners": ["projects/*/00-governance/responsibility-model.md"],
    "kpi-targets": ["projects/*/01-business-product/business-case-and-outcomes.md"],
}
MANIFEST_FIELDS = {  # field id prefix -> keys checked
    "project-manifest": ["customer", "risk_tier", "deployment_profile", "authoritative_systems"],
    "product-manifest": ["approved_deployment_profiles"],
    "repo-manifest": ["approved_deployment_profiles"],
}


def _f(sev, code, path, line, msg):
    return Finding(L, sev, code, path, line, msg)


def _oi_open(oi: dict) -> bool:
    return not re.match(r"(?i)^(closed|resolved)\b", oi["status"].strip())


def _has_open_oi(ctx: Ctx, field: str, project: str | None = None) -> bool:
    for oi in ctx.open_items:
        if project and oi["file"].parent.parent.name != project:
            continue
        if field in oi["text"] and _oi_open(oi):
            return True
    return False


# --------------------------------------------------------------------------- manifests

def _scan_manifest(ctx: Ctx, rel: str, prefix: str, project: str | None) -> list[Finding]:
    out: list[Finding] = []
    p = ctx.root / rel
    if not p.is_file():
        return out
    text = p.read_text(encoding="utf-8")
    try:
        data = grlib.load_yaml(text)
    except Exception:
        return out
    if not isinstance(data, dict):
        return out
    lines = text.splitlines()
    reg = {e["id"]: e for e in ctx.register if "id" in e}

    def line_of(key: str) -> int:
        for i, ln in enumerate(lines, start=1):
            if re.match(rf"^\s*{re.escape(key)}\s*:", ln):
                return i
        return 1

    def cited(ln: int) -> list[str]:
        ctxt = lines[ln - 1] + ("\n" + lines[ln - 2] if ln >= 2 and lines[ln - 2].lstrip().startswith("#") else "")
        return CITE_RE.findall(ctxt)

    def check_value(key: str, val, ln: int, field_id: str) -> None:
        is_tbd = isinstance(val, str) and val.strip().upper() == "TBD"
        if is_tbd:
            if not _has_open_oi(ctx, field_id, project if prefix == "project-manifest" else None):
                out.append(_f("block", "tbd-without-oi", rel, ln, f"{key} is TBD but no open OI mentions '{field_id}'"))
            return
        if val in (None, "", [], {}):
            out.append(_f("block", "empty-client-field", rel, ln, f"{key} is empty: client-only fields are TBD with an OI, or cited"))
            return
        cites = cited(ln)
        if not cites:
            out.append(_f("block", "uncited-client-field", rel, ln,
                          f"{key} holds a client-only value with no citation (add `# SRC-NNN:file#heading` from a document, decision or answers source)"))
            return
        for c in cites:
            sid = c.split("@")[0].split(":")[0]
            ent = reg.get(sid)
            if ent is None:
                out.append(_f("block", "unknown-src", rel, ln, f"{key} cites {sid}, which is not in the register"))
            elif ent.get("type") not in CLIENT_SOURCE_TYPES:
                out.append(_f("block", "client-field-bad-source", rel, ln,
                              f"{key} cites {sid} ({ent.get('type')}); only document, decision or answers sources can set client-only fields"))

    for key in MANIFEST_FIELDS[prefix]:
        if key not in data:
            continue
        val = data[key]
        field_id = f"{prefix}.{key}"
        if isinstance(val, dict) and key == "authoritative_systems":
            for sub, sv in val.items():
                check_value(f"{key}.{sub}", sv, line_of(sub), field_id)
        else:
            check_value(key, val, line_of(key), field_id)
    return out


def check_manifests(ctx: Ctx) -> list[Finding]:
    out = _scan_manifest(ctx, "repo-manifest.yaml", "repo-manifest", None)
    for d in grlib.product_dirs(ctx.root):
        out += _scan_manifest(ctx, f"products/{d.name}/product-manifest.yaml", "product-manifest", None)
    for d in grlib.project_dirs(ctx.root):
        out += _scan_manifest(ctx, f"projects/{d.name}/project-manifest.yaml", "project-manifest", d.name)
    return out


# --------------------------------------------------------------------------- stubs, client-only artifacts

def _stub_violations(m: MdFile) -> list[tuple[int, str]]:
    data = m.fm.data if isinstance(m.fm.data, dict) else {}
    ledger = data.get("artifact_type") in LEDGER_ARTIFACT_TYPES
    bad: list[tuple[int, str]] = []
    in_comment = in_fence = False
    for i, raw in enumerate(m.fm.body.splitlines()):
        n = m.fm.body_line + i
        s = raw.strip()
        if in_comment:
            in_comment = "-->" not in s
            continue
        if s.startswith("<!--"):
            in_comment = "-->" not in s
            continue
        if not s or grlib.HEADING_RE.match(raw) or BANNER_RE.match(s) or s.upper() == "TBD":
            continue
        if s.startswith("|"):
            if ledger or grlib.SEP_RE.match(s):
                continue
            # a header row is fine; data rows are not. Header = row directly followed by a separator row
            nxt = m.fm.body.splitlines()[i + 1].strip() if i + 1 < len(m.fm.body.splitlines()) else ""
            if grlib.SEP_RE.match(nxt):
                continue
            bad.append((n, ""))
            continue
        bad.append((n, ""))
    return bad


def check_stubs(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for m in ctx.artifact_md:
        data = m.fm.data if isinstance(m.fm.data, dict) else None
        if not data or data.get("provenance") != "stub":
            continue
        if data.get("status") != "draft":
            out.append(_f("block", "stub-not-draft", m.rel, grlib.fm_key_line(m.fm.text, "status"), "a stub must have status: draft"))
        viol = _stub_violations(m)
        if viol:
            n, _ = viol[0]
            out.append(_f("block", "stub-has-content", m.rel, n,
                          f"provenance is stub but the file holds content: stubs stay TBD until a client source arrives ({len(viol)} line(s), first here)"))
    return out


def check_client_files(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    reg = {e["id"]: e for e in ctx.register if "id" in e}
    by_rel = {m.rel: m for m in ctx.artifact_md}
    for f in grlib.load_client_only():
        field = f["field"]
        pats = FIELD_FILES.get(field)
        if not pats:
            continue
        rels: list[str] = []
        for pat in pats:
            if "*" in pat:
                rels += [r for r in by_rel if Path(r).match(pat)]
            elif pat in by_rel:
                rels.append(pat)
        for rel in rels:
            m = by_rel[rel]
            data = m.fm.data if isinstance(m.fm.data, dict) else {}
            prov = data.get("provenance")
            if prov == "stub":
                if not _has_open_oi(ctx, field):
                    out.append(_f("block", "stub-without-oi", rel, 1, f"client-only stub has no open OI mentioning '{field}'"))
            elif prov == "derived-from-code":
                out.append(_f("block", "client-field-from-code", rel, grlib.fm_key_line(m.fm.text, "provenance"),
                              f"'{field}' is client-only; code cannot set it"))
            else:
                srcs = [s for s in (data.get("sources") or []) if isinstance(s, str)]
                good = False
                for s in srcs:
                    sm = re.match(r"^(SRC-\d{3,})[:@]", s)
                    if sm and reg.get(sm.group(1), {}).get("type") in CLIENT_SOURCE_TYPES:
                        good = True
                if not good:
                    sev = "block" if ctx.has_register else "warn"
                    out.append(_f(sev, "uncited-client-field", rel, grlib.fm_key_line(m.fm.text, "sources"),
                                  f"'{field}' is client-only: cite a document, decision or answers source (SRC-NNN:...) in sources"))
    return out


# --------------------------------------------------------------------------- approvals, legal banner

def check_approvals(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    logs = []
    for m in ctx.md_files:
        if m.rel.endswith("approval-log.md"):
            logs.append(m.fm.body)  # body only: front matter `applies_to` is not an approval
    log_text = "\n".join(logs)
    items: list[tuple[str, int, str, str]] = []  # rel, line, id, status
    for m in ctx.artifact_md:
        d = m.fm.data if isinstance(m.fm.data, dict) else None
        if d and d.get("status") in ("approved", "active") and isinstance(d.get("id"), str):
            if m.rel.endswith("approval-log.md"):
                continue
            items.append((m.rel, grlib.fm_key_line(m.fm.text, "status"), d["id"], d["status"]))
    for rel, key in [("repo-manifest.yaml", "golden_repo_id")] + \
            [(f"products/{d.name}/product-manifest.yaml", "product_id") for d in grlib.product_dirs(ctx.root)] + \
            [(f"projects/{d.name}/project-manifest.yaml", "project_id") for d in grlib.project_dirs(ctx.root)]:
        p = ctx.root / rel
        if p.is_file():
            try:
                data = grlib.load_yaml(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict) and data.get("status") in ("approved", "active") and data.get(key):
                items.append((rel, 1, str(data[key]), data["status"]))
    for rel, line, ident, status in items:
        if not re.search(rf"(?<![\w-]){re.escape(ident)}(?![\w-])", log_text):
            out.append(_f("block", "approved-without-approval-log", rel, line,
                          f"status is {status} but {ident} has no entry in an approval-log.md; the tool never approves"))
    return out


def check_legal_banner(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for m in ctx.artifact_md:
        d = m.fm.data if isinstance(m.fm.data, dict) else None
        if not d or d.get("provenance") == "stub":
            continue
        regulatory = d.get("artifact_type") in REG_TYPES or "regulatory" in m.rel.lower()
        if regulatory and not LEGAL_RE.search(m.text):
            out.append(_f("block", "missing-legal-banner", m.rel, 1,
                          "regulatory content needs the banner: must be reviewed by Legal before it is relied on"))
    return out


def run(ctx: Ctx) -> list[Finding]:
    return (check_manifests(ctx) + check_stubs(ctx) + check_client_files(ctx)
            + check_approvals(ctx) + check_legal_banner(ctx))
