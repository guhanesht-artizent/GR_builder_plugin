"""Create a golden repo from templates/repo/.

    python scaffold.py --dest DIR --id GR-DL-001 --name "Deposit & Lending Golden Repo" \\
        --baseline 2026.1 \\
        --product PROD-ABS-001:agentic-banking-solutions:"Agentic Banking Solutions" \\
        --project PRJ-RI-V1-001:relationship-intelligence-v1:"Relationship Intelligence v1":agentic-banking-solutions

Every client-only field (references/client-knowledge.md) is left `TBD` and gets an open item (OI-)
in a project open-items register, with the accountable role and priority from that table.
Nothing is invented: all files are draft / stub. No model calls. Deps: PyYAML.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z -]+)\}\}")
REPO_T = grlib.TEMPLATES / "repo"

# client-only fields owned by a project (one OI per project); product-manifest ones are per product;
# everything else is repo-wide and recorded once, in the first project's register.
PROJECT_FIELDS = {"role-owners", "kpi-targets", "regulatory-scope"}
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


@dataclass
class Product:
    id: str
    slug: str
    name: str


@dataclass
class Project:
    id: str
    slug: str
    name: str
    product_slug: str


def short_prefix(ident: str) -> str:
    """PRJ-RI-V1-001 -> RI-V1 ; PROD-ABS-001 -> ABS."""
    s = re.sub(r"^(PRJ|PROD)-", "", ident)
    return re.sub(r"-\d{3}$", "", s)


def render(text: str, subs: dict[str, str], where: str) -> str:
    def repl(m: re.Match) -> str:
        key = m.group(1).strip().lower()
        if key not in subs:
            raise ValueError(f"unknown placeholder {{{{{m.group(1)}}}}} in {where}")
        return subs[key]
    return PLACEHOLDER_RE.sub(repl, text)


PROJECT_BLOCK_RE = re.compile(r"^## Project: \{\{project-name\}\} \(\{\{project-id\}\}\)\n.*\Z", re.S | re.M)


def expand_project_blocks(text: str, projects: list["Project"]) -> str:
    """Global files may hold one `## Project: {{project-name}} ({{project-id}})` block; repeat it per project."""
    m = PROJECT_BLOCK_RE.search(text)
    if not m:
        return text
    block = m.group(0)
    return text[:m.start()] + "\n".join(
        block.replace("{{project-name}}", j.name).replace("{{project-id}}", j.id).rstrip("\n") + "\n"
        for j in projects)


def copy_tree(src: Path, dst: Path, subs: dict[str, str], projects: list["Project"] | None = None) -> int:
    n = 0
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copyfile(f, target)
        else:
            if projects:
                text = expand_project_blocks(text, projects)
            target.write_text(render(text, subs, str(f)), encoding="utf-8", newline="\n")
        n += 1
    return n


def _repo_manifest_lists(text: str, products: list[Product], projects: list[Project]) -> str:
    block = "products:\n" + "".join(
        f'  - product_id: "{p.id}"\n    ref: products/{p.slug}\n' for p in products)
    block += "projects:\n" + "".join(
        f'  - project_id: "{j.id}"\n    ref: projects/{j.slug}\n    product_ref: products/{j.product_slug}\n'
        for j in projects)
    return re.sub(r"^products:\n.*?(?=^last_approved_at:)", lambda m: block, text, flags=re.S | re.M)


def _client_oi_specs(products: list[Product], projects: list[Project]) -> list[tuple[Project | None, str, str, str, str]]:
    """(project or None for 'first project', field, item, role, priority)."""
    out = []
    first = projects[0]
    for f in grlib.load_client_only():
        field, role, prio = f["field"], f["ask_role"], f["priority"]
        if field.startswith("product-manifest."):
            for p in products:
                out.append((first, f"{field}", f"{field} (products/{p.slug})", role, prio))
        elif field.startswith("project-manifest.") or field in PROJECT_FIELDS:
            for j in projects:
                label = f"{field} (projects/{j.slug})" if len(projects) > 1 else field
                out.append((j, field, label, role, prio))
        else:
            out.append((first, field, field, role, prio))
    return out


def _stamp_oi_comments(path: Path, prefix: str, oi_by_field: dict[str, str]) -> None:
    """Fill the `# client-only; OI-` comments in a manifest with the generated OI ids."""
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, ln in enumerate(lines):
        m = re.match(r"^(\s*)([a-z_]+):(.*?)#\s*client-only;\s*OI-\s*$", ln)
        if m:
            oi = oi_by_field.get(f"{prefix}.{m.group(2)}")
            if oi:
                lines[i] = ln.rstrip()[: -len("OI-")] + oi
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def scaffold(dest: Path, repo_id: str, repo_name: str, baseline: str,
             products: list[Product], projects: list[Project]) -> dict:
    if not products or not projects:
        raise ValueError("at least one product and one project are required")
    slugs = {p.slug for p in products}
    for p in products:
        if not SLUG_RE.match(p.slug):
            raise ValueError(f"bad product slug '{p.slug}' (lowercase letters, digits, hyphens)")
    for j in projects:
        if not SLUG_RE.match(j.slug):
            raise ValueError(f"bad project slug '{j.slug}'")
        if j.product_slug not in slugs:
            raise ValueError(f"project {j.id}: unknown product slug '{j.product_slug}'")
    if not re.match(r"^\d{4}\.\d+$|^TBD$", baseline):
        raise ValueError(f"baseline version '{baseline}' must look like 2026.1 (or TBD)")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"destination {dest} is not empty; refusing to overwrite")
    dest.mkdir(parents=True, exist_ok=True)

    base = {"golden-repo-id": repo_id, "golden-repo-name": repo_name, "baseline-version": baseline}
    files = 0
    for name in ("README.md", "repo-manifest.yaml"):
        text = (REPO_T / name).read_text(encoding="utf-8")
        if name == "repo-manifest.yaml":
            text = _repo_manifest_lists(text, products, projects)
        (dest / name).write_text(render(text, {**base, "product-id": "", "product-slug": "", "project-id": "",
                                               "project-slug": ""}, name), encoding="utf-8", newline="\n")
        files += 1
    files += copy_tree(REPO_T / "global", dest / "global", base, projects)
    files += copy_tree(REPO_T / "shared", dest / "shared", base)

    for p in products:
        mine = [j for j in projects if j.product_slug == p.slug]
        subs = {**base, "product-id": p.id, "product-slug": p.slug, "product-name": p.name,
                "product-prefix": short_prefix(p.id), "project-slug": mine[0].slug if mine else "x",
                "project-id": mine[0].id if mine else "x", "project-name": mine[0].name if mine else "x",
                "project-prefix": short_prefix(mine[0].id) if mine else "x", "project slug": "x", "product slug": p.name}
        files += copy_tree(REPO_T / "products" / "{{product-slug}}", dest / "products" / p.slug, subs)
        pm = dest / "products" / p.slug / "product-manifest.yaml"
        text = pm.read_text(encoding="utf-8")
        refs = "".join(f"  - projects/{j.slug}\n" for j in mine)
        text = re.sub(r"^  - projects/\S*\n", lambda m: refs, text, count=1, flags=re.M)
        pm.write_text(text, encoding="utf-8", newline="\n")
    by_slug = {p.slug: p for p in products}
    for j in projects:
        p = by_slug[j.product_slug]
        subs = {**base, "product-id": p.id, "product-slug": p.slug, "product-name": p.name,
                "product-prefix": short_prefix(p.id), "project-id": j.id, "project-slug": j.slug,
                "project-name": j.name, "project slug": j.name, "product slug": p.name, "project-prefix": short_prefix(j.id)}
        files += copy_tree(REPO_T / "projects" / "{{project-slug}}", dest / "projects" / j.slug, subs)

    # ---- open items for every client-only field
    oi_by_field: dict[str, str] = {}
    created: list[dict] = []
    for proj, field, item, role, prio in _client_oi_specs(products, projects):
        reg = dest / "projects" / proj.slug / "00-governance" / "open-items-register.md"
        oid = grlib.add_open_item(
            reg, f"Client-only field: {item}",
            "Client-only; never inferred from code or another client. Stays TBD until a client document, decision or answers source states it.",
            role, prio)
        key = field if field.startswith(("project-manifest.", "product-manifest.", "repo-manifest.")) else field
        oi_by_field.setdefault(key, oid)
        created.append({"id": oid, "field": item, "register": f"projects/{proj.slug}", "role": role, "priority": prio})
    _stamp_oi_comments(dest / "repo-manifest.yaml", "repo-manifest", oi_by_field)
    for p in products:
        local = {}
        for oi in grlib.read_open_items(dest):
            m = re.match(r"Client-only field: (product-manifest\.\S+) \(products/([^)]+)\)", oi["item"])
            if m and m.group(2) == p.slug:
                local[m.group(1)] = oi["id"]
        _stamp_oi_comments(dest / "products" / p.slug / "product-manifest.yaml", "product-manifest", local)
    for j in projects:
        # per-project OI ids differ; stamp from that project's own register
        local = {}
        for oi in grlib.read_open_items(dest):
            if oi["file"].parent.parent.name == j.slug:
                m = re.match(r"Client-only field: (project-manifest\.\S+)", oi["item"])
                if m:
                    local[m.group(1)] = oi["id"]
        _stamp_oi_comments(dest / "projects" / j.slug / "project-manifest.yaml", "project-manifest", local)
    return {"files": files, "open_items": created, "dest": str(dest)}


def _parse_kv(spec: str, n: int, what: str) -> list[str]:
    parts = spec.split(":")
    if len(parts) != n or not all(parts):
        raise ValueError(f"--{what} expects {n} colon-separated parts, got '{spec}'")
    return parts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dest", required=True)
    ap.add_argument("--id", required=True, help="golden repo id, e.g. GR-DL-001")
    ap.add_argument("--name", required=True)
    ap.add_argument("--baseline", default=f"{dt.date.today().year}.1", help="global baseline version, YYYY.N")
    ap.add_argument("--product", action="append", default=[], metavar="ID:slug:Name")
    ap.add_argument("--project", action="append", default=[], metavar="ID:slug:Name:product-slug")
    args = ap.parse_args(argv)
    try:
        products = [Product(*_parse_kv(s, 3, "product")) for s in args.product]
        projects = [Project(*_parse_kv(s, 4, "project")) for s in args.project]
        res = scaffold(Path(args.dest), args.id, args.name, args.baseline, products, projects)
    except ValueError as e:
        print(f"scaffold: {e}", file=sys.stderr)
        return 1
    print(f"scaffolded {res['files']} files into {res['dest']}")
    for oi in res["open_items"]:
        print(f"  {oi['id']}  {oi['field']}  -> {oi['role']} ({oi['priority']})  [{oi['register']}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
