"""dotnet adapter: projects, endpoints, packages. Regex/AST-lite. No model calls."""
from __future__ import annotations

import re
from pathlib import Path

from . import common

RE_ROUTE = re.compile(r"""\[Route\s*\(\s*"([^"]+)"\s*\)\]""")
RE_HTTP = re.compile(
    r"""\[Http(Get|Post|Put|Delete|Patch)(?:\s*\(\s*"([^"]*)"\s*\))?\]""", re.I
)
RE_CONTROLLER = re.compile(r"""\b(?:public\s+)?(?:partial\s+)?class\s+(\w*Controller)\b""")
RE_ENUM_DESC = re.compile(
    r"""\[Description\s*\(\s*"([^"]+)"\s*\)\]\s*\r?\n\s*(\w+)\s*,""", re.M
)
RE_RESOURCES_ADD = re.compile(
    r"""resources\.Add\s*\(\s*"([^"]+)"\s*,"""
    r"""[\s\S]*?"""
    r"""(?:,\s*"([^"]*)")?\s*,\s*"([^"]+)"\s*\)""",
    re.M,
)
RE_HTTP_METHODS_LIST = re.compile(r"""new\s*\(\s*"([A-Z]+)"\s*\)""")


def scan(root: Path, repo_name: str = "repo") -> dict:
    root = root.resolve()
    projects: list[dict] = []
    controllers: list[dict] = []
    enum_eps: list[dict] = []
    cdk_resources: list[dict] = []
    packages_central: list[dict] = []
    fw_counts: dict[str, int] = {}

    for path in common.walk_files(root, (".csproj",)):
        text = common.read_text(path)
        if text is None:
            continue
        rel = common.posix(path, root)
        sha = common.sha256_file(path)
        m_fw = common.RE_TARGET_FW.search(text)
        fw = m_fw.group(1).strip() if m_fw else None
        if fw:
            for part in re.split(r"[;\s]+", fw):
                if part:
                    fw_counts[part] = fw_counts.get(part, 0) + 1
        m_sdk = common.RE_SDK.search(text)
        projects.append({
            "path": rel,
            "sha256": sha,
            "targetFramework": fw,
            "sdk": m_sdk.group(1) if m_sdk else None,
            "packageReferences": common.RE_PKG_REF.findall(text),
            "projectReferences": [
                common.posix(r.replace("\\", "/")) for r in common.RE_PROJ_REF.findall(text)
            ],
        })

    for path in common.walk_files(root, (".props",)):
        if path.name != "Directory.Packages.props":
            continue
        text = common.read_text(path)
        if text is None:
            continue
        for name, ver in common.RE_PKG_VER.findall(text):
            packages_central.append({"id": name, "version": ver,
                                     "file": common.posix(path, root),
                                     "sha256": common.sha256_file(path)})

    for path in common.walk_files(root, (".cs",)):
        text = common.read_text(path)
        if text is None:
            continue
        rel = common.posix(path, root)
        sha = common.sha256_file(path)

        if "Controller" in path.name or RE_CONTROLLER.search(text):
            class_m = RE_CONTROLLER.search(text)
            if class_m or "Controller" in path.name:
                routes = RE_ROUTE.findall(text)
                actions = []
                for hm in RE_HTTP.finditer(text):
                    actions.append({
                        "method": hm.group(1).upper(),
                        "template": hm.group(2) or "",
                        "line": common.line_of(text, hm.start()),
                    })
                if class_m or actions or routes:
                    controllers.append({
                        "file": rel,
                        "sha256": sha,
                        "class": class_m.group(1) if class_m else path.stem,
                        "routes": routes,
                        "actions": actions,
                    })

        if path.name == "TceApiEndpoints.cs" or "TceApiEndpoints" in text[:2000]:
            for m in RE_ENUM_DESC.finditer(text):
                enum_eps.append({
                    "name": m.group(2),
                    "description": m.group(1),
                    "file": rel,
                    "sha256": sha,
                    "line": common.line_of(text, m.start()),
                })

        if "resources.Add(" in text:
            for m in RE_RESOURCES_ADD.finditer(text):
                block = m.group(0)
                methods = RE_HTTP_METHODS_LIST.findall(block)
                cdk_resources.append({
                    "id": m.group(1),
                    "methods": methods,
                    "apiPath": m.group(3),
                    "file": rel,
                    "sha256": sha,
                    "line": common.line_of(text, m.start()),
                })

    http_actions = sum(len(c["actions"]) for c in controllers)
    return {
        "kind": "dotnet",
        "repo": repo_name,
        "counts": {
            "projects": len(projects),
            "controllers": len(controllers),
            "httpActions": http_actions,
            "packageReferences": sum(len(p["packageReferences"]) for p in projects),
            "packageVersions": len(packages_central),
            "apiEndpointEnums": len(enum_eps),
            "cdkResourceAdds": len(cdk_resources),
            "targetFrameworks": fw_counts,
        },
        "projects": projects,
        "endpoints": {
            "controllers": controllers,
            "enum": enum_eps,
            "cdkResources": cdk_resources,
        },
        "packagesCentral": packages_central,
    }
