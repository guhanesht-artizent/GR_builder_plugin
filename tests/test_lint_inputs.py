"""T1.2 lint_inputs: 100% accuracy on fixtures, CLI format, exit codes, repo-aware ID checks."""
from __future__ import annotations

import re

import yaml

import lint_inputs
from conftest import FIXTURES

EXP = yaml.safe_load((FIXTURES / "inputs" / "expected.yaml").read_text(encoding="utf-8"))
KNOWN = lint_inputs.Known(ids=set(EXP["known_ids"]), questions=set(EXP["known_questions"]))


def codes(path, known=KNOWN):
    return sorted({i.code for i in lint_inputs.lint_file(path, known).issues if i.severity == "error"})


def test_good_fixtures_are_clean():
    for name in EXP["good"]:
        res = lint_inputs.lint_file(FIXTURES / "inputs" / "good" / name, KNOWN)
        assert [i.format() for i in res.errors] == [], name


def test_bad_fixtures_report_exactly_the_expected_codes():
    wrong = {}
    for name, want in EXP["bad"].items():
        got = codes(FIXTURES / "inputs" / "bad" / name)
        if got != sorted(want):
            wrong[name] = (got, sorted(want))
    assert not wrong, wrong


def test_lint_accuracy_is_100_percent():
    total = len(EXP["good"]) + len(EXP["bad"])
    right = sum(1 for n in EXP["good"] if not codes(FIXTURES / "inputs" / "good" / n))
    right += sum(1 for n, w in EXP["bad"].items() if codes(FIXTURES / "inputs" / "bad" / n) == sorted(w))
    assert right == total


def test_issue_format_is_file_line_message(capsys):
    rc = lint_inputs.main([str(FIXTURES / "inputs" / "bad" / "document-ragged-row.md")])
    out = capsys.readouterr().out.strip().splitlines()
    assert rc == 1
    assert len(out) == 1
    m = re.match(r"^(.*document-ragged-row\.md):(\d+): (.+)$", out[0])  # file:line: message (path may hold a drive colon)
    assert m and "row has 2 cells, header has 3" in m.group(3)


def test_ragged_row_points_at_the_row_line():
    res = lint_inputs.lint_file(FIXTURES / "inputs" / "bad" / "document-ragged-row.md")
    text = (FIXTURES / "inputs" / "bad" / "document-ragged-row.md").read_text(encoding="utf-8").splitlines()
    issue = next(i for i in res.issues if i.code == "ragged-row")
    assert "US-A1-2" in text[issue.line - 1]


def test_duplicate_id_points_at_second_occurrence():
    res = lint_inputs.lint_file(FIXTURES / "inputs" / "bad" / "document-dup-id.md")
    issue = next(i for i in res.issues if i.code == "dup-id")
    assert "first seen on line" in issue.message


def test_exit_code_zero_when_clean(capsys):
    assert lint_inputs.main([str(FIXTURES / "inputs" / "good")]) == 0
    assert capsys.readouterr().out == ""


def test_directory_is_expanded_and_failures_exit_1(capsys):
    assert lint_inputs.main([str(FIXTURES / "inputs" / "bad")]) == 1
    out = capsys.readouterr().out
    needs_repo = {"decision-unknown-affects.md", "answers-unknown-q.md"}  # ID existence needs --repo
    for name in EXP["bad"]:
        if name not in needs_repo:
            assert name in out, name


def test_warnings_do_not_fail(tmp_path):
    f = tmp_path / "d.md"
    f.write_text("---\nsource_type: document\ntitle: t\nprovided_by_role: Product Owner\ndate: 2026-01-01\n"
                 "classification: internal\nsupersedes: null\n---\n\n# T\n\n## Empty\n\n| Item ID | Name |\n| --- | --- |\n",
                 encoding="utf-8")
    res = lint_inputs.lint_file(f)
    assert any(i.code == "empty-table" and i.severity == "warn" for i in res.issues)
    assert lint_inputs.main([str(f)]) == 0


def test_cli_checks_affects_against_a_repo(golden, tmp_path, capsys):
    import intake
    doc = tmp_path / "doc.md"
    doc.write_text((FIXTURES / "inputs" / "good" / "document.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert intake.intake(golden, [doc])["registered"]
    dec_ok = tmp_path / "dec-ok.md"
    dec_ok.write_text((FIXTURES / "inputs" / "good" / "decision.md").read_text(encoding="utf-8").replace("OI-004", "OI-001"),
                      encoding="utf-8")
    dec_bad = tmp_path / "dec-bad.md"
    dec_bad.write_text((FIXTURES / "inputs" / "bad" / "decision-unknown-affects.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert lint_inputs.main([str(dec_ok), "--repo", str(golden)]) == 0
    capsys.readouterr()
    assert lint_inputs.main([str(dec_bad), "--repo", str(golden)]) == 1
    assert "US-Z9-9" in capsys.readouterr().out


def test_answers_checked_against_issued_questions(golden, tmp_path):
    (golden / "questionnaires").mkdir()
    (golden / "questionnaires" / "QP-SEC-01.md").write_text("## Q-SEC-01\n\nRisk tier?\n\n## Q-SEC-02\n\nVendor review?\n", encoding="utf-8")
    ok = tmp_path / "ok.md"
    ok.write_text((FIXTURES / "inputs" / "good" / "answers.md").read_text(encoding="utf-8"), encoding="utf-8")
    bad = tmp_path / "bad.md"
    bad.write_text((FIXTURES / "inputs" / "bad" / "answers-unknown-q.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert lint_inputs.main([str(ok), "--repo", str(golden)]) == 0
    assert lint_inputs.main([str(bad), "--repo", str(golden)]) == 1


def test_non_utf8_file_is_an_error(tmp_path):
    f = tmp_path / "x.md"
    f.write_bytes(b"---\nsource_type: document\n---\n\xff\xfe")
    res = lint_inputs.lint_file(f)
    assert res.errors and res.errors[0].code == "unreadable"


def test_templates_filled_examples_lint_clean(tmp_path):
    """The filled examples in templates/inputs/*.md are valid inputs."""
    import re
    import grlib
    for t in ("document", "decision", "answers", "reference"):
        text = (grlib.TEMPLATES / "inputs" / f"{t}.md").read_text(encoding="utf-8")
        m = re.search(r"FILLED EXAMPLE\n(---\n.*?)-->", text, re.S)
        assert m, t
        f = tmp_path / f"{t}.md"
        f.write_text(m.group(1), encoding="utf-8")
        known = lint_inputs.Known(ids={"US-F10-1", "US-F10-2", "OI-021"})
        errs = [i.format() for i in lint_inputs.lint_file(f, known).errors]
        assert errs == [], (t, errs)
