"""SPEC §11 skill-preload smoke eval (P3-6).

    python evals/run_preload_smoke.py

Checks that agents declaring `skills: [...]` point at real SKILL.md files whose bodies
contain the expected anchor phrases (stand-in for "skill text is present in the agent"
until a live subagent preload probe is available). Exit 0 on pass.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE = ROOT / "evals" / "skills" / "gr-skill-preload" / "case-01.json"


def split_front_matter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    block = text[3:end]
    data = {}
    for ln in block.splitlines():
        if ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        data[k.strip()] = v.strip()
    # Parse skills: [a, b]
    skills_raw = data.get("skills", "")
    m = re.search(r"\[([^\]]*)\]", skills_raw)
    if m:
        data["skills_list"] = [s.strip() for s in m.group(1).split(",") if s.strip()]
    else:
        data["skills_list"] = []
    return data


def main() -> int:
    case = json.loads(CASE.read_text(encoding="utf-8"))
    agent_path = ROOT / "agents" / f"{case['agent']}.md"
    if not agent_path.is_file():
        print(f"FAIL: missing agent {agent_path}")
        return 1
    fm = split_front_matter(agent_path.read_text(encoding="utf-8"))
    listed = fm.get("skills_list") or []
    errors = []
    for name in case["expected_skills"]:
        if name not in listed:
            errors.append(f"agent skills: missing {name} (have {listed})")
    files = case["expected"]["skill_files"]
    for name, rel in files.items():
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"missing skill file {rel}")
            continue
        body = path.read_text(encoding="utf-8")
        if len(body.strip()) < 80:
            errors.append(f"{rel} too short to preload")
        for phrase in case["expected"]["must_contain"].get(name, []):
            if phrase not in body:
                errors.append(f"{rel} missing phrase {phrase!r}")
    # Fallback instruction present when preload may fail for plugin agents (SPEC §11)
    body = agent_path.read_text(encoding="utf-8")
    if "read `skills/gr-claims/SKILL.md`" not in body and "read the skill" not in body.lower():
        errors.append("writer missing SPEC §11 fallback: read skill files if not preloaded")

    if errors:
        print("FAIL: skill-preload smoke")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("PASS: skill-preload smoke (writer skills resolve to SKILL.md text + read-first fallback)")
    print(f"  agent skills: {listed}")
    print("  note: live injection into plugin agents still needs a runtime probe; this checks files + fallback")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
