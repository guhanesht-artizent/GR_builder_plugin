"""T1.6 hooks.json + guard.py: secrets/PAN/person names, writes to registered originals."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import grlib
import guard
import intake
from conftest import ROOT
from helpers import good_doc

GUARD = ROOT / "hooks" / "guard.py"


def write(path, content):
    return {"file_path": str(path), "content": content}


def test_hooks_json_registers_the_guard():
    cfg = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    entry = cfg["hooks"]["PreToolUse"][0]
    assert set(entry["matcher"].split("|")) >= {"Write", "Edit", "MultiEdit"}
    cmd = entry["hooks"][0]["command"]
    assert entry["hooks"][0]["type"] == "command" and "${CLAUDE_PLUGIN_ROOT}/hooks/guard.py" in cmd
    assert GUARD.is_file()


def test_clean_write_is_allowed(golden):
    assert guard.check("Write", write(golden / "projects/ri/notes.md", "# Notes\n\nOwner: Product Owner\npassword: TBD\n")) == []


def test_secret_pan_and_person_name_are_blocked(golden):
    p = golden / "projects/ri/notes.md"
    for bad, kind in [("password: Hunter2Secret!", "credential"), ("card 4111 1111 1111 1111", "payment card"),
                      ("Owner: Jane Smith", "person name"), ("-----BEGIN PRIVATE KEY-----", "private key"),
                      ("mail jane@bigbank.com", "email")]:
        reasons = guard.check("Write", write(p, "# x\n\n" + bad + "\n"))
        assert reasons and kind in reasons[0], (bad, reasons)
        assert "Hunter2" not in reasons[0] and "4111" not in reasons[0] and "Jane" not in reasons[0]


def test_person_name_in_front_matter_role_field(golden):
    text = '---\nid: X-001\nowner_role: "Jane Smith"\n---\n\n# x\n'
    assert guard.check("Write", write(golden / "projects/ri/x.md", text))


def test_edit_and_multiedit_scan_new_text(golden):
    p = str(golden / "projects/ri/x.md")
    assert guard.check("Edit", {"file_path": p, "old_string": "a", "new_string": "api_key = 'abcdef123456'"})
    assert guard.check("MultiEdit", {"file_path": p, "edits": [{"old_string": "a", "new_string": "fine"},
                                                               {"old_string": "b", "new_string": "SSN 123-45-6789"}]})
    assert guard.check("Edit", {"file_path": p, "old_string": "a", "new_string": "fine"}) == []


def test_write_to_registered_original_is_blocked(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    stored = golden / "projects/ri/08-evidence-decisions/source-documents/document.md"
    reasons = guard.check("Write", write(stored, "# replaced\n"))
    assert reasons and "registered original SRC-001" in reasons[0]
    assert guard.check("Edit", {"file_path": str(stored), "old_string": "Commercial", "new_string": "Retail"})
    # relative path with cwd also resolves to the original
    assert guard.check("Write", {"file_path": "projects/ri/08-evidence-decisions/source-documents/document.md",
                                 "content": "x"}, cwd=str(golden))
    # an unregistered neighbour is fine
    assert guard.check("Write", write(stored.with_name("other.md"), "# fine\n")) == []


def test_register_and_inventories_are_script_only(golden, tmp_path):
    intake.intake(golden, [good_doc(tmp_path)])
    assert guard.check("Write", write(golden / "sources.yaml", "- id: SRC-009\n"))
    assert guard.check("Write", write(golden / "inventories/x.files.sha256", "abc"))


def test_writes_outside_a_golden_repo_are_not_policed(tmp_path):
    assert guard.check("Write", write(tmp_path / "script.py", "password = 'Hunter2Secret!'")) == []


def test_new_file_in_a_new_folder_inside_a_repo(golden):
    assert guard.check("Write", write(golden / "projects/ri/brand-new/dir/x.md", "password: Hunter2Secret!"))


def _run(payload: dict | str):
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, str(GUARD)], input=data, capture_output=True, text=True)


def test_process_exit_codes(golden):
    ok = _run({"tool_name": "Write", "tool_input": write(golden / "a.md", "# fine\n")})
    assert ok.returncode == 0 and ok.stderr == ""
    blocked = _run({"tool_name": "Write", "tool_input": write(golden / "a.md", "password: Hunter2Secret!")})
    assert blocked.returncode == 2 and "Blocked by the golden-repo write guard" in blocked.stderr
    assert "Hunter2" not in blocked.stderr
    assert _run("not json").returncode == 1
    assert _run({"tool_name": "Read", "tool_input": {"file_path": str(golden / "a.md")}}).returncode == 0
