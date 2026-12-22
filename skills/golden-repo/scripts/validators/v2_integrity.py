"""V2 Source integrity: hashes match, originals unmodified, `sources:` resolve, full SHA + per-file hash,
unreachable -> OI, snapshots hashed, superseded archived. Fail: block.

Works on repos with a `sources.yaml` (written by intake/pin) and on legacy repos that record hashes
only in evidence tables (like the reference sample): every `SHA-256` table column is verified, every
code repo mentioned in an evidence table is checked for reachability, and short commit SHAs are flagged.
"""
from __future__ import annotations

import re
from pathlib import Path

import grlib

from .common import ARCHIVE_DIRS, Ctx, Finding

L = "V2"
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
SRC_CITE = re.compile(r"^SRC-(\d{3,})(?:@([0-9a-fA-F]+))?:(.+)$")
CODE_CITE = re.compile(r"^[\w./-]+@([0-9a-fA-F]{4,64}):.+$")
PATH_LIKE = re.compile(r"^[\w./\-]+\.(md|yaml|yml|csv|json|docx|xlsx|graphqls|txt)(#.*)?$")
SHORT_CITE = re.compile(r"@([0-9a-fA-F]{4,39})(?=:)")
SHORT_COMMIT = re.compile(r"\bcommits?\s+`?([0-9a-fA-F]{7,39})`?(?![0-9a-zA-Z])")
UNPINNED = re.compile(r"(?i)\b(not pinned|unpinned|not hashed|no hash)\b")


def _f(sev, code, path, line, msg):
    return Finding(L, sev, code, path, line, msg)


# --------------------------------------------------------------------------- register

def check_register(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    reg = grlib.REGISTER
    entries = ctx.register
    ids = [e.get("id") for e in entries]
    by_id = {e.get("id"): e for e in entries}
    for i in {x for x in ids if ids.count(x) > 1}:
        out.append(_f("block", "dup-id", reg, 1, f"{i} appears more than once in the register"))
    oi_ids = {o["id"] for o in ctx.open_items}
    for e in entries:
        eid = e.get("id", "?")
        for msg in grlib.source_entry_errors(e):
            out.append(_f("block", "bad-entry", reg, 1, f"{eid}: {msg}"))
        if e.get("type") == "code-repo":
            out += _check_code_entry(ctx, e, oi_ids)
            continue
        stored = e.get("stored_at")
        if not stored:
            continue
        p = ctx.root / stored
        if not p.is_file():
            out.append(_f("block", "missing-original", stored, 1, f"{eid}: registered original is missing"))
            continue
        actual = grlib.sha256_file(p)
        if actual != e.get("sha256"):
            out.append(_f("block", "original-modified", stored, 1,
                          f"{eid}: file hash {actual[:12]}… does not match the registered {str(e.get('sha256'))[:12]}…; originals are never edited"))
        sup = e.get("supersedes")
        if sup and sup not in by_id:
            out.append(_f("block", "bad-supersedes", reg, 1, f"{eid} supersedes {sup}, which is not registered"))
        sb = e.get("superseded_by")
        if sb:
            if sb not in by_id:
                out.append(_f("block", "bad-supersedes", reg, 1, f"{eid} is superseded_by {sb}, which is not registered"))
            if not (ARCHIVE_DIRS & set(stored.split("/"))):
                out.append(_f("block", "superseded-not-archived", stored, 1, f"{eid} is superseded by {sb} but not stored in an archive folder"))
    # originals on disk that nobody registered or hashed (checked after table scan; see run())
    return out


def _check_code_entry(ctx: Ctx, e: dict, oi_ids: set[str]) -> list[Finding]:
    out: list[Finding] = []
    eid = e.get("id", "?")
    commit = e.get("commit", "")
    if not grlib.SHA40.match(str(commit)):
        out.append(_f("block", "short-sha", grlib.REGISTER, 1, f"{eid}: commit must be a full 40-character SHA"))
    inv = e.get("file_hashes")
    if inv:
        ip = ctx.root / inv
        if not ip.is_file():
            out.append(_f("block", "missing-inventory", inv, 1, f"{eid}: per-file hash inventory is missing"))
        else:
            n = 0
            for ln, line in enumerate(ip.read_text(encoding="utf-8").splitlines(), start=1):
                if not line.strip() or line.startswith("#"):
                    continue
                if not re.match(r"^[0-9a-f]{64}  \S", line):
                    out.append(_f("block", "bad-inventory-line", inv, ln, f"{eid}: expected '<sha256>  <path>'"))
                else:
                    n += 1
            if e.get("access") == "reachable" and n == 0:
                out.append(_f("block", "empty-inventory", inv, 1, f"{eid}: reachable repo has no per-file SHA-256 entries"))
    if e.get("access") == "unreachable":
        oi = e.get("open_item")
        if not oi or oi not in oi_ids:
            out.append(_f("block", "unreachable-without-oi", grlib.REGISTER, 1,
                          f"{eid}: unreachable repo {e.get('repo')} has no open item ({oi or 'none given'}) in a project register"))
        else:
            out.append(_f("warn", "unreachable-repo", grlib.REGISTER, 1, f"{eid}: repo is unreachable ({oi}); no code claims are allowed"))
    elif ctx.check_repos and e.get("repo") and ctx.reachable(e["repo"]) is False:
        out.append(_f("block", "repo-now-unreachable", grlib.REGISTER, 1, f"{eid}: recorded reachable, but {e['repo']} cannot be reached now"))
    return out


# --------------------------------------------------------------------------- hash tables in markdown

def check_hash_tables(ctx: Ctx) -> tuple[list[Finding], set[str]]:
    """Verify every SHA-256 table column against files it links to. Returns (findings, verified rel paths)."""
    out: list[Finding] = []
    verified: set[str] = set()
    for m in ctx.md_files:
        _, tables = grlib.scan_markdown(m.fm.body, m.fm.body_line)
        for t in tables:
            sha_cols = [i for i, c in enumerate(t.columns) if re.search(r"(?i)sha-?256", c)]
            if not sha_cols:
                continue
            k = sha_cols[0]
            for line, cells in t.rows:
                if k >= len(cells):
                    continue
                cell = cells[k]
                hashes = HEX64.findall(cell)
                if not hashes:
                    if UNPINNED.search(cell):
                        out.append(_f("block", "unhashed-reference", m.rel, line,
                                      "web/portal source has no snapshot hash; store a reference snapshot with intake so its SHA-256 can be cited"))
                    continue
                target = _row_file(m, cells, k)
                if target is None:
                    continue  # hash of a file inside a code repo or elsewhere: not locally verifiable
                actual = grlib.sha256_file(target)
                rel = ctx.rel(target)
                if actual in hashes:
                    verified.add(rel)
                else:
                    out.append(_f("block", "hash-mismatch", m.rel, line,
                                  f"recorded SHA-256 {hashes[0][:12]}… does not match {rel} ({actual[:12]}…); originals are never edited"))
    return out, verified


def _row_file(m, cells: list[str], skip: int) -> Path | None:
    for i, c in enumerate(cells):
        if i == skip:
            continue
        for tgt in re.findall(r"\]\(\s*<?([^)\s>]+)", c):
            if re.match(r"^[a-z][a-z0-9+.-]*:", tgt, re.I):
                continue
            p = (m.path.parent / tgt.split("#")[0]).resolve()
            if p.is_file() and p.suffix.lower() != ".md":
                return p
    return None


# --------------------------------------------------------------------------- citations, short SHAs, copies

def check_sources_and_shas(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    reg = {e["id"]: e for e in ctx.register if "id" in e}
    for m in ctx.md_files:
        flagged_lines: set[int] = set()
        for n, line in enumerate(m.text.splitlines(), start=1):
            for rx in (SHORT_CITE, SHORT_COMMIT):
                hit = next((x for x in rx.finditer(line) if len(x.group(1)) < 40), None)
                if hit and n not in flagged_lines:
                    flagged_lines.add(n)
                    out.append(_f("block", "short-sha", m.rel, n, f"short commit SHA '{hit.group(1)}'; pins need the full 40-character SHA"))
        data = m.fm.data if isinstance(m.fm.data, dict) else None
        if not data or m.rel.split("/")[0] not in ("global", "shared", "products", "projects") \
                or m.rel.startswith("shared/templates/"):
            continue
        if data.get("provenance") == "source-original" and not data.get("source_sha256"):
            out.append(_f("block", "unhashed-copy", m.rel, grlib.fm_key_line(m.fm.text, "provenance"),
                          "provenance is source-original but there is no source_sha256: a copy of a portal/web/original source must be hashed (register it as a reference input)"))
        srcs = data.get("sources")
        if not isinstance(srcs, list):
            continue
        line = grlib.fm_key_line(m.fm.text, "sources")
        for s in srcs:
            if not isinstance(s, str):
                continue
            sm = SRC_CITE.match(s)
            if sm:
                sid = f"SRC-{sm.group(1)}"
                if sid not in reg:
                    out.append(_f("block", "unknown-src", m.rel, line, f"source '{s}' cites {sid}, which is not in the register"))
                elif sm.group(2):
                    if not grlib.SHA40.match(sm.group(2)):
                        out.append(_f("block", "short-sha", m.rel, line, f"source '{s}' uses a short SHA"))
                    elif reg[sid].get("commit") != sm.group(2):
                        out.append(_f("block", "commit-mismatch", m.rel, line, f"source '{s}' commit differs from the pinned commit of {sid}"))
                continue
            cm = CODE_CITE.match(s)
            if cm:
                if len(cm.group(1)) != 40 and not any(f.line == line and f.code == "short-sha" for f in out):
                    out.append(_f("block", "short-sha", m.rel, line, f"source '{s[:60]}' uses a short SHA"))
                continue
            if PATH_LIKE.match(s) and " " not in s:
                tgt = s.split("#")[0]
                if not ((ctx.root / tgt).exists() or (m.path.parent / tgt).exists()):
                    out.append(_f("block", "unresolved-source", m.rel, line, f"source '{tgt}' does not exist"))
                continue
            out.append(_f("warn", "free-text-source", m.rel, line, f"source is free text, not resolvable: '{s[:70]}'"))
    return out


def check_repo_mentions(ctx: Ctx) -> list[Finding]:
    """Evidence tables naming a repository (`| Repository | `url` |`) that has no register entry: check it is reachable."""
    out: list[Finding] = []
    registered = {e.get("repo") for e in ctx.register if e.get("type") == "code-repo"}
    for m in ctx.md_files:
        _, tables = grlib.scan_markdown(m.fm.body, m.fm.body_line)
        for t in tables:
            for line, cells in t.rows:
                if len(cells) >= 2 and re.fullmatch(r"(?i)\**repositor(y|ies)\**", cells[0].strip()):
                    url = cells[1].strip().strip("`").strip()
                    if not url or url in registered or " " in url:
                        continue
                    state = ctx.reachable(url)
                    if state is None:
                        out.append(_f("warn", "repo-not-checked", m.rel, line, f"repository {url} not checked (--offline)"))
                    elif state is False:
                        out.append(_f("block", "unreachable-repo", m.rel, line,
                                      f"repository {url} is unreachable from here and not registered: pin it with access: unreachable and an open item, or provide access"))
                    else:
                        out.append(_f("warn", "repo-not-registered", m.rel, line, f"repository {url} is reachable but not pinned in sources.yaml"))
    return out


def check_unhashed_originals(ctx: Ctx, verified: set[str]) -> list[Finding]:
    out: list[Finding] = []
    registered = {e.get("stored_at") for e in ctx.register if e.get("stored_at")}
    for p in ctx.all_files:
        rel = ctx.rel(p)
        parts = rel.split("/")
        if "source-documents" not in parts[:-1] or p.name == "README.md" or p.name == ".gitkeep":
            continue
        if rel in registered or rel in verified:
            continue
        out.append(_f("block", "unhashed-original", rel, 1, "original has no SHA-256 in the register or an evidence table"))
    return out


def run(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    if ctx.has_register:
        out += check_register(ctx)
    tab, verified = check_hash_tables(ctx)
    out += tab
    out += check_sources_and_shas(ctx)
    out += check_repo_mentions(ctx)
    out += check_unhashed_originals(ctx, verified)
    return out
