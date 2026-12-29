"""V1 Structure: tree vs template, required files, schemas, unique IDs, vocabularies, links. Fail: block."""
from __future__ import annotations

import re
from urllib.parse import unquote

import grlib

from .common import ARTIFACT_ROOTS, Ctx, Finding, iter_links, schema_errors

L = "V1"
PLACEHOLDER_RE = re.compile(r"\{\{[A-Za-z -]+\}\}")


def _f(sev, code, path, line, msg):
    return Finding(L, sev, code, path, line, msg)


def _template_slugs(ctx: Ctx) -> tuple[list[str], list[str]]:
    """Product and project slugs: from repo-manifest refs, else from the directories present."""
    prods, projs = [], []
    data = None
    try:
        data = grlib.load_yaml((ctx.root / "repo-manifest.yaml").read_text(encoding="utf-8"))
    except Exception:
        pass
    if isinstance(data, dict):
        for p in data.get("products") or []:
            if isinstance(p, dict) and isinstance(p.get("ref"), str):
                prods.append(p["ref"].split("/", 1)[-1])
        for p in data.get("projects") or []:
            if isinstance(p, dict) and isinstance(p.get("ref"), str):
                projs.append(p["ref"].split("/", 1)[-1])
    if not prods:
        prods = [d.name for d in grlib.product_dirs(ctx.root)]
    if not projs:
        projs = [d.name for d in grlib.project_dirs(ctx.root)]
    return prods, projs


def _match(rel: str, pat: str) -> bool:
    import fnmatch
    return fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat.rstrip("/") + "/*") or rel.startswith(pat.rstrip("/") + "/")


def check_declared(ctx: Ctx) -> list[Finding]:
    """Custom structures: required slots exist; pages outside every slot are reported (warn)."""
    out: list[Finding] = []
    for pat in grlib.required_patterns(ctx.root) or []:
        hits = list(ctx.root.glob(pat)) if "*" in pat else [ctx.root / pat] if (ctx.root / pat).exists() else []
        if not hits:
            out.append(_f("block", "missing-file", pat, 1, "required by the structure but missing"))
    declared = grlib.declared_patterns(ctx.root)
    for m in ctx.artifact_md:
        if not any(_match(m.rel, p) for p in declared):
            out.append(_f("warn", "undeclared-page", m.rel, 1, "page is not in any slot of the structure"))
    return out


def check_tree(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    if grlib.required_patterns(ctx.root) is not None:
        return check_declared(ctx)
    tpl = grlib.TEMPLATES / "repo"
    prods, projs = _template_slugs(ctx)
    for slug in prods:
        if not (ctx.root / "products" / slug).is_dir():
            out.append(_f("block", "missing-dir", f"products/{slug}", 1, "product listed in repo-manifest.yaml has no directory"))
    for slug in projs:
        if not (ctx.root / "projects" / slug).is_dir():
            out.append(_f("block", "missing-dir", f"projects/{slug}", 1, "project listed in repo-manifest.yaml has no directory"))
    for f in sorted(tpl.rglob("*")):
        if not f.is_file():
            continue
        parts = f.relative_to(tpl).parts
        if parts[0] == "products" and parts[1] == "{{product-slug}}":
            targets = [("products", s, *parts[2:]) for s in prods]
        elif parts[0] == "projects" and parts[1] == "{{project-slug}}":
            targets = [("projects", s, *parts[2:]) for s in projs]
        else:
            targets = [parts]
        for t in targets:
            rel = "/".join(t)
            if t[-1] == ".gitkeep":
                d = ctx.root.joinpath(*t[:-1])
                if not d.is_dir():
                    out.append(_f("block", "missing-dir", "/".join(t[:-1]), 1, "required folder from the template is missing"))
            elif not (ctx.root / rel).is_file():
                out.append(_f("block", "missing-file", rel, 1, "required file from the template is missing"))
    return out


def check_schemas(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    manifests = [("repo-manifest.yaml", "repo-manifest")]
    manifests += [(f"products/{d.name}/product-manifest.yaml", "product-manifest") for d in grlib.product_dirs(ctx.root)]
    manifests += [(f"projects/{d.name}/project-manifest.yaml", "project-manifest") for d in grlib.project_dirs(ctx.root)]
    for rel, schema in manifests:
        p = ctx.root / rel
        if not p.is_file():
            continue  # reported by check_tree
        try:
            data = grlib.load_yaml(p.read_text(encoding="utf-8"))
        except Exception as e:  # yaml.YAMLError
            out.append(_f("block", "bad-yaml", rel, 1, f"invalid YAML: {str(e).splitlines()[0]}"))
            continue
        for where, msg in schema_errors(ctx.validator(schema), data):
            out.append(_f("block", "schema", rel, 1, f"{schema}: {where}: {msg}"))
    av = ctx.validator("artifact-front-matter")
    fm_policy = grlib.load_structure(ctx.root).get("front_matter", "required")
    for m in ctx.artifact_md:
        if m.rel.startswith("shared/templates/"):
            continue
        if not m.fm.present:
            if fm_policy != "optional":
                out.append(_f("block", "no-front-matter", m.rel, 1, "markdown artifact has no YAML front matter"))
        elif m.fm.error:
            out.append(_f("block", "bad-front-matter", m.rel, 1, m.fm.error))
        elif not isinstance(m.fm.data, dict):
            out.append(_f("block", "bad-front-matter", m.rel, 1, "front matter is not a mapping"))
        else:
            for where, msg in schema_errors(av, m.fm.data):
                key = where.split(".")[0]
                out.append(_f("block", "schema", m.rel, grlib.fm_key_line(m.fm.text, key), f"{where}: {msg}"))
    for p in ctx.all_files:
        if p.name.endswith(".meta.yaml"):
            rel = ctx.rel(p)
            try:
                data = grlib.load_yaml(p.read_text(encoding="utf-8"))
            except Exception as e:
                out.append(_f("block", "bad-yaml", rel, 1, f"invalid YAML: {str(e).splitlines()[0]}"))
                continue
            meta = (data or {}).get("metadata") if isinstance(data, dict) else None
            if not isinstance(meta, dict):
                out.append(_f("block", "schema", rel, 1, "no 'metadata:' block"))
                continue
            for where, msg in schema_errors(av, meta):
                out.append(_f("block", "schema", rel, 1, f"metadata.{where}: {msg}"))
    return out


def check_unique_ids(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    seen: dict[str, str] = {}
    for m in ctx.artifact_md:
        if isinstance(m.fm.data, dict) and isinstance(m.fm.data.get("id"), str):
            i = m.fm.data["id"]
            if i in seen:
                out.append(_f("block", "dup-id", m.rel, grlib.fm_key_line(m.fm.text, "id"),
                              f"id '{i}' is also used by {seen[i]}"))
            else:
                seen[i] = m.rel
    oi_seen: set[tuple[str, str]] = set()  # OI ids are unique within one project register
    for oi in ctx.open_items:
        rel = ctx.rel(oi["file"])
        if (rel, oi["id"]) in oi_seen:
            out.append(_f("block", "dup-id", rel, oi["line"], f"open item {oi['id']} appears more than once in this register"))
        oi_seen.add((rel, oi["id"]))
    return out


def check_placeholders_and_links(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    slug_cache: dict[str, set[str]] = {}

    def slugs(m_rel: str, path, text: str) -> set[str]:
        if m_rel not in slug_cache:
            hs, _ = grlib.scan_markdown(text)
            slug_cache[m_rel] = {grlib.slugify(h.text) for h in hs}
        return slug_cache[m_rel]

    for m in ctx.artifact_md:
        if not m.rel.startswith("shared/templates/"):
            for n, line in enumerate(m.text.splitlines(), start=1):
                if PLACEHOLDER_RE.search(line):
                    out.append(_f("block", "unfilled-placeholder", m.rel, n, f"unfilled template placeholder {PLACEHOLDER_RE.search(line).group(0)}"))
        for n, target in iter_links(m.text):
            if re.match(r"^([a-z][a-z0-9+.-]*:|//)", target, re.I) or target.startswith("{"):
                continue
            path_part, _, anchor = target.partition("#")
            path_part = unquote(path_part)
            if not path_part:
                if anchor and grlib.slugify(unquote(anchor)) not in slugs(m.rel, m.path, m.text) and unquote(anchor).lower() not in slugs(m.rel, m.path, m.text):
                    out.append(_f("warn", "broken-anchor", m.rel, n, f"anchor #{anchor} not found in this file"))
                continue
            dest = (m.path.parent / path_part).resolve()
            if not dest.exists():
                out.append(_f("block", "broken-link", m.rel, n, f"link target '{path_part}' does not exist"))
            elif anchor and dest.suffix == ".md" and dest.is_file():
                text, _ = grlib.read_text(dest)
                if text is not None:
                    hs, _t = grlib.scan_markdown(text)
                    want = unquote(anchor).lower()
                    if want not in {grlib.slugify(h.text) for h in hs} and grlib.slugify(want) not in {grlib.slugify(h.text) for h in hs}:
                        out.append(_f("warn", "broken-anchor", m.rel, n, f"anchor #{anchor} not found in {path_part}"))
    return out


def run(ctx: Ctx) -> list[Finding]:
    if not (ctx.root / "repo-manifest.yaml").is_file():
        return [_f("block", "not-a-golden-repo", "repo-manifest.yaml", 1, "no repo-manifest.yaml at the repo root")]
    return (check_tree(ctx) + check_schemas(ctx) + check_unique_ids(ctx) + check_placeholders_and_links(ctx)
            + check_id_scheme(ctx))


ITEM_ID_RE = re.compile(r"^([A-Z][A-Z0-9]{0,11})-[A-Z0-9]")


def check_id_scheme(ctx: Ctx) -> list[Finding]:
    """Item IDs in the first column of content tables must use a prefix the structure declares (warn)."""
    scheme = grlib.id_scheme(ctx.root)
    if not scheme:
        return []
    out: list[Finding] = []
    for m in ctx.artifact_md:
        _, tables = grlib.scan_markdown(m.text)
        for t in tables:
            for line, cells in t.rows:
                mm = ITEM_ID_RE.match(cells[0].strip("` *")) if cells else None
                if mm and mm.group(1) not in scheme:
                    out.append(_f("warn", "unknown-id-prefix", m.rel, line,
                                  f"ID prefix {mm.group(1)}- is not in the structure's id_scheme"))
    return out
