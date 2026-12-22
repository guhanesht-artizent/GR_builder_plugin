"""T1.4 pin: full SHA only, per-file SHA-256 inventory, reachability, open item when unreachable."""
from __future__ import annotations

import hashlib

import pytest

import grlib
import pin
from conftest import needs_git, run_git
from helpers import findings, codes

pytestmark = needs_git
UNREACHABLE = "https://127.0.0.1:1/nope/missing.git"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_pins_local_repo_with_per_file_hashes(golden, git_repo):
    repo, head = git_repo
    r = pin.pin(golden, str(repo), commit=head, name="code", received="2026-12-01")
    assert r["access"] == "reachable" and r["files"] == 3 and r["id"] == "SRC-001"
    entry = grlib.load_register(golden)[0]
    assert entry == {"id": "SRC-001", "type": "code-repo", "repo": str(repo), "commit": head,
                     "file_hashes": "inventories/code.files.sha256", "access": "reachable"}
    lines = [ln for ln in (golden / entry["file_hashes"]).read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
    assert lines == [f"{sha(b'hello' + bytes([10]))}  README.md",
                     f"{sha(b'print(' + bytes([39]) + b'a' + bytes([39]) + b')' + bytes([10]))}  src/a.py",
                     f"{sha(b'print(' + bytes([39]) + b'b' + bytes([39]) + b')' + bytes([10]))}  src/b.py"]
    assert grlib.source_entry_errors(entry) == []


def test_inventory_hashes_committed_content_not_working_tree(golden, git_repo):
    repo, head = git_repo
    (repo / "README.md").write_text("changed after commit\n", encoding="utf-8")
    pin.pin(golden, str(repo), commit=head, name="code")
    inv = (golden / "inventories/code.files.sha256").read_text(encoding="utf-8")
    assert sha(b"hello\n") in inv and sha(b"changed after commit\n") not in inv


def test_short_sha_is_rejected(golden, git_repo):
    repo, head = git_repo
    for bad in (head[:7], head[:39], head.upper(), "HEAD", ""):
        with pytest.raises(pin.PinError, match="40-character"):
            pin.pin(golden, str(repo), commit=bad)
    assert grlib.load_register(golden) == []


def test_short_sha_as_ref_is_rejected(golden, git_repo):
    repo, head = git_repo
    with pytest.raises(pin.PinError, match="short SHA"):
        pin.pin(golden, str(repo), ref=head[:8])


def test_ref_resolves_to_full_sha(golden, git_repo):
    repo, head = git_repo
    branch = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    pin.pin(golden, str(repo), ref=branch, name="code")
    assert grlib.load_register(golden)[0]["commit"] == head


def test_commit_required(golden, git_repo):
    with pytest.raises(pin.PinError, match="--commit"):
        pin.pin(golden, str(git_repo[0]))


def test_path_filter(golden, git_repo):
    repo, head = git_repo
    r = pin.pin(golden, str(repo), commit=head, name="code", paths=["src"])
    assert r["files"] == 2
    inv = (golden / "inventories/code.files.sha256").read_text(encoding="utf-8")
    assert "README.md" not in inv and "src/a.py" in inv


def test_same_pin_twice_is_skipped_new_commit_is_new_entry(golden, git_repo):
    repo, head = git_repo
    pin.pin(golden, str(repo), commit=head, name="code")
    assert pin.pin(golden, str(repo), commit=head, name="code")["skipped"]
    (repo / "src" / "c.py").write_text("x = 1\n", encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-q", "-m", "second")
    head2 = run_git(repo, "rev-parse", "HEAD")
    r = pin.pin(golden, str(repo), commit=head2, name="code")
    assert r["id"] == "SRC-002" and r["inventory"].startswith("inventories/code-")
    assert len(grlib.load_register(golden)) == 2


def test_unreachable_repo_is_registered_with_an_open_item(golden):
    commit = "a" * 40
    r = pin.pin(golden, UNREACHABLE, commit=commit, name="gone")
    assert r["access"] == "unreachable" and r["open_item"] == "OI-014"
    entry = grlib.load_register(golden)[0]
    assert entry["access"] == "unreachable" and entry["open_item"] == "OI-014" and entry["commit"] == commit
    oi = next(o for o in grlib.read_open_items(golden) if o["id"] == "OI-014")
    assert "Code repo unreachable" in oi["item"] and oi["role"] == "Delivery Lead" and oi["status"] == "Open"
    assert grlib.source_entry_errors(entry) == []
    fs = findings(golden, "V2")
    assert not [f for f in fs if f["severity"] == "block"]
    assert "unreachable-repo" in codes(fs, "warn")


def test_commit_missing_from_local_clone_counts_as_unreachable(golden, git_repo):
    repo, _ = git_repo
    r = pin.pin(golden, str(repo), commit="b" * 40, name="code")
    assert r["access"] == "unreachable" and r["open_item"]


def test_url_with_credentials_is_rejected(golden):
    with pytest.raises(pin.PinError, match="credentials"):
        pin.pin(golden, "https://user:hunter2@example.com/x.git", commit="a" * 40)


def test_remote_url_with_local_clone(golden, git_repo):
    repo, head = git_repo
    r = pin.pin(golden, "https://git.example.com/team/code.git", commit=head, local=repo)
    assert r["access"] == "reachable" and r["files"] == 3
    assert grlib.load_register(golden)[0]["file_hashes"] == "inventories/code.files.sha256"


def test_evidence_index_row_and_validators(golden, git_repo):
    repo, head = git_repo
    pin.pin(golden, str(repo), commit=head, name="code", received="2026-12-01")
    idx = (golden / "projects/ri/08-evidence-decisions/evidence-index.md").read_text(encoding="utf-8")
    assert f"commit `{head}`" in idx and "Referenced, not copied (reachable)" in idx
    assert findings(golden, "V2") == []


def test_v2_flags_a_tampered_inventory(golden, git_repo):
    repo, head = git_repo
    pin.pin(golden, str(repo), commit=head, name="code")
    (golden / "inventories/code.files.sha256").write_text("# header only\n", encoding="utf-8")
    assert "empty-inventory" in codes(findings(golden, "V2"), "block")


def test_cli(golden, git_repo, capsys):
    repo, head = git_repo
    assert pin.main(["--repo", str(golden), "--source", str(repo), "--commit", head[:9]]) == 1
    assert "short SHAs are rejected" in capsys.readouterr().err
    assert pin.main(["--repo", str(golden), "--source", str(repo), "--commit", head, "--name", "code"]) == 0
    assert "3 files hashed" in capsys.readouterr().out
