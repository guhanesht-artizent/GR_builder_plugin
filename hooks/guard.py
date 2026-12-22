"""PreToolUse write guard for golden repos (Write | Edit | MultiEdit | NotebookEdit).

Reads the hook JSON on stdin. Only acts on files inside a golden repo (a folder with repo-manifest.yaml
above the target). Blocks (exit 2, reason on stderr) when:
  * the target is a registered original (a `stored_at` in sources.yaml), or sources.yaml / inventories/
    (only intake.py and pin.py write those: scripts, not these tools);
  * the new content holds a secret, payment card number, bank account / IBAN / SSN, email address,
    or a person name where a role belongs.
Findings name the kind and line, never the matched value. Limitation: it sees Write-type tools only;
shell redirects are not covered, V6 in validate.py is the backstop.
No model calls. Deps: PyYAML.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "golden-repo" / "scripts"))

import grlib  # noqa: E402
import guardrails  # noqa: E402


def target_path(tool_input: dict, cwd: str | None) -> Path | None:
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute() and cwd:
        p = Path(cwd) / p
    return p


def new_content(tool: str, ti: dict) -> str:
    if tool == "Write":
        return ti.get("content") or ""
    if tool == "Edit":
        return ti.get("new_string") or ""
    if tool == "MultiEdit":
        return "\n".join((e or {}).get("new_string", "") for e in ti.get("edits") or [])
    if tool == "NotebookEdit":
        return ti.get("new_source") or ""
    return ""


def _norm(p: Path) -> str:
    return os.path.normcase(os.path.abspath(p))


def check(tool: str, tool_input: dict, cwd: str | None = None) -> list[str]:
    """Reasons to block; empty list means allow."""
    path = target_path(tool_input, cwd)
    if path is None:
        return []
    root = grlib.find_repo_root(path.parent if path.parent.exists() else _nearest_existing(path.parent))
    if root is None:
        return []
    reasons: list[str] = []
    rel = grlib.posix(Path(os.path.abspath(path)).relative_to(root)) if _inside(path, root) else path.name
    if rel == grlib.REGISTER or rel.startswith("inventories/"):
        reasons.append(f"{rel} is written only by intake.py / pin.py, never by hand or by editing tools")
    else:
        for e in grlib.load_register(root):
            stored = e.get("stored_at")
            if stored and _norm(root / stored) == _norm(path):
                reasons.append(f"{rel} is the registered original {e['id']}; originals are never edited (supersede it with a new input)")
                break
    content = new_content(tool, tool_input)
    if content and not reasons:
        hits = guardrails.scan_text(content, path=rel, roles=grlib.load_roles(root))
        if hits:
            reasons.append("content failed the guardrails: " + guardrails.summarize(hits)
                           + ". Use a role, TBD or a placeholder; never write the value.")
    return reasons


def _inside(path: Path, root: Path) -> bool:
    try:
        Path(os.path.abspath(path)).relative_to(root)
        return True
    except ValueError:
        return False


def _nearest_existing(p: Path) -> Path:
    while not p.exists() and p.parent != p:
        p = p.parent
    return p


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError) as e:
        print(f"golden-repo guard: could not read hook input ({e}); not blocking", file=sys.stderr)
        return 1
    reasons = check(data.get("tool_name", ""), data.get("tool_input") or {}, data.get("cwd"))
    if reasons:
        print("Blocked by the golden-repo write guard: " + " | ".join(reasons), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
