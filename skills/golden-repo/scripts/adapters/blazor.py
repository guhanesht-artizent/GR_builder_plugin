"""blazor/razor adapter: pages and components. Regex/AST-lite. No model calls."""
from __future__ import annotations

import re
from pathlib import Path

from . import common

RE_PAGE = re.compile(r'^\s*@page\s+"([^"]+)"', re.M)
RE_AUTHORIZE = re.compile(
    r"""@attribute\s*\[\s*Authorize(?:\s*\(\s*([^)]*)\s*\))?\]""", re.I
)


def _location(rel: str) -> str:
    parts = rel.replace("\\", "/").split("/")
    if "Pages" in parts:
        return "Pages"
    if "Shared" in parts:
        return "Shared"
    if "Components" in parts or "Component" in parts:
        return "Components"
    return "Other"


def scan(root: Path, repo_name: str = "repo") -> dict:
    root = root.resolve()
    pages: list[dict] = []
    components: list[dict] = []
    page_directives = 0
    pages_dir = 0
    shared_dir = 0
    shared_routable = 0
    razor_files = 0

    for path in common.walk_files(root, (".razor",)):
        text = common.read_text(path)
        if text is None:
            continue
        razor_files += 1
        rel = common.posix(path, root)
        sha = common.sha256_file(path)
        loc = _location(rel)
        routes = RE_PAGE.findall(text)
        page_directives += len(routes)
        auth_m = RE_AUTHORIZE.search(text)
        authorize = auth_m.group(1).strip() if auth_m and auth_m.group(1) else (
            "" if auth_m else None
        )
        entry = {
            "file": rel,
            "sha256": sha,
            "routes": routes,
            "authorize": authorize,
            "location": loc,
            "hasPage": bool(routes),
        }
        if loc == "Pages":
            pages_dir += 1
        elif loc == "Shared":
            shared_dir += 1
            if routes:
                shared_routable += 1
        if routes:
            pages.append(entry)
        else:
            components.append({
                "file": rel,
                "sha256": sha,
                "location": loc,
                "hasPage": False,
            })

    return {
        "kind": "blazor",
        "repo": repo_name,
        "counts": {
            "razorFiles": razor_files,
            "routableFiles": len(pages),
            "pageDirectives": page_directives,
            "pagesDir": pages_dir,
            "sharedDir": shared_dir,
            "sharedRoutable": shared_routable,
            "components": len(components),
        },
        "pages": pages,
        "components": components,
    }
