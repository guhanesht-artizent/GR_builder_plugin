"""react-ts adapter: routes, components, API calls. Regex/AST-lite. No model calls."""
from __future__ import annotations

import re
from pathlib import Path

from . import common

RE_PATH = re.compile(r"""\bpath:\s*['"]([^'"]+)['"]""")
RE_BLAZOR_PATH = re.compile(r"""\bblazorPath:\s*['"]([^'"]+)['"]""")
RE_TARGET = re.compile(r"""\btarget:\s*['"](react|blazor)['"]""")
RE_DEST_KEY = re.compile(r"""^\s{2}([a-zA-Z0-9_]+):\s*\{""", re.M)
RE_LAZY = re.compile(r"""component:\s*lazy\s*\(""")
RE_IMPORT_PAGE = re.compile(r"""import\s*\(\s*['"]@/pages/([^'"]+)['"]\s*\)""")
RE_API_REQUEST = re.compile(
    r"""(?:api|client)\.request(?:Binary)?(?:\s*<[^>]*>)?\s*\(\s*['"]([^'"]+)['"]""",
)
RE_METHOD = re.compile(r"""method:\s*['"](GET|POST|PUT|DELETE|PATCH)['"]""", re.I)


def _is_test(path: Path) -> bool:
    n = path.name.lower()
    return ".test." in n or ".spec." in n or n.endswith(".d.ts")


def _area(rel: str) -> str:
    parts = rel.replace("\\", "/").split("/")
    if "components" in parts:
        return "components"
    if "widgets" in parts:
        return "widgets"
    if "pages" in parts:
        return "pages"
    return "other"


def scan(root: Path, repo_name: str = "repo") -> dict:
    root = root.resolve()
    destinations: list[dict] = []
    pages: list[dict] = []
    components: list[dict] = []
    api_calls: list[dict] = []
    api_modules = 0

    src = root / "src"
    search_root = src if src.is_dir() else root

    for path in common.walk_files(search_root, (".ts", ".tsx")):
        if _is_test(path):
            continue
        text = common.read_text(path)
        if text is None:
            continue
        rel = common.posix(path, root)
        sha = common.sha256_file(path)
        name = path.name

        if name.endswith("Routes.ts") or name == "registry.ts":
            for m in RE_DEST_KEY.finditer(text):
                start = m.start()
                window = text[start: start + 900]
                path_m = RE_PATH.search(window)
                if not path_m:
                    continue
                tgt = RE_TARGET.search(window)
                bp = RE_BLAZOR_PATH.search(window)
                destinations.append({
                    "id": m.group(1),
                    "path": path_m.group(1),
                    "target": tgt.group(1) if tgt else None,
                    "blazorPath": bp.group(1) if bp else None,
                    "file": rel,
                    "sha256": sha,
                    "line": common.line_of(text, start),
                })

        if name.endswith("Pages.ts") or name == "pages.ts":
            for m in RE_LAZY.finditer(text):
                window = text[m.start(): m.start() + 400]
                imp = RE_IMPORT_PAGE.search(window)
                pages.append({
                    "lazyImport": imp.group(1) if imp else None,
                    "file": rel,
                    "sha256": sha,
                    "line": common.line_of(text, m.start()),
                })

        area = _area(rel)
        if area in ("components", "widgets") and path.suffix in (".ts", ".tsx"):
            components.append({"file": rel, "sha256": sha, "area": area})
        elif area == "pages" and path.suffix == ".tsx" and path.name[0].isupper():
            components.append({"file": rel, "sha256": sha, "area": "pages"})

        if "/api/client/" in rel.replace("\\", "/") or rel.replace("\\", "/").startswith("src/api/client/"):
            if path.name not in ("http.ts", "index.ts"):
                api_modules += 1
            for m in RE_API_REQUEST.finditer(text):
                window = text[max(0, m.start() - 40): m.end() + 200]
                method_m = RE_METHOD.search(window)
                api_calls.append({
                    "module": rel,
                    "path": m.group(1),
                    "method": method_m.group(1).upper() if method_m else None,
                    "line": common.line_of(text, m.start()),
                    "sha256": sha,
                })

    return {
        "kind": "react-ts",
        "repo": repo_name,
        "counts": {
            "destinations": len(destinations),
            "reactPages": len(pages),
            "pageComponents": sum(1 for c in components if c["area"] == "pages"),
            "uiComponents": sum(1 for c in components if c["area"] == "components"),
            "widgets": sum(1 for c in components if c["area"] == "widgets"),
            "apiClientModules": api_modules,
            "apiCalls": len(api_calls),
        },
        "destinations": destinations,
        "pages": pages,
        "components": components,
        "apiCalls": api_calls,
    }
