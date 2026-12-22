"""T1.1 scaffold: template tree, placeholders, client-only fields TBD with generated OIs."""
from __future__ import annotations

import pytest

import grlib
import scaffold
import validate
from helpers import findings

TPL = grlib.TEMPLATES / "repo"


def test_every_template_file_is_produced(golden):
    missing = []
    for f in TPL.rglob("*"):
        if f.is_file():
            rel = f.relative_to(TPL).as_posix().replace("{{product-slug}}", "abs").replace("{{project-slug}}", "ri")
            if not (golden / rel).is_file():
                missing.append(rel)
    assert missing == []


def test_no_placeholders_remain(golden):
    left = [p for p in grlib.walk_files(golden) if "{{" in p.read_text(encoding="utf-8")]
    assert left == []


def test_manifests_carry_ids_and_draft_status(golden):
    rm = grlib.load_yaml((golden / "repo-manifest.yaml").read_text(encoding="utf-8"))
    assert rm["golden_repo_id"] == "GR-T-001" and rm["status"] == "draft" and rm["global_baseline_version"] == "2026.1"
    assert rm["products"] == [{"product_id": "PROD-ABS-001", "ref": "products/abs"}]
    assert rm["projects"][0]["ref"] == "projects/ri"
    pj = grlib.load_yaml((golden / "projects/ri/project-manifest.yaml").read_text(encoding="utf-8"))
    assert pj["project_id"] == "PRJ-RI-V1-001" and pj["status"] == "draft"


def test_client_only_fields_are_tbd(golden):
    pj = grlib.load_yaml((golden / "projects/ri/project-manifest.yaml").read_text(encoding="utf-8"))
    assert pj["customer"] == pj["risk_tier"] == pj["deployment_profile"] == "TBD"
    assert set(pj["authoritative_systems"].values()) == {"TBD"}
    assert grlib.load_yaml((golden / "repo-manifest.yaml").read_text(encoding="utf-8"))["approved_deployment_profiles"] == "TBD"
    assert grlib.load_yaml((golden / "products/abs/product-manifest.yaml").read_text(encoding="utf-8"))["approved_deployment_profiles"] == "TBD"


def test_one_open_item_per_client_only_field_with_role_and_priority(golden):
    ois = grlib.read_open_items(golden)
    want = {f["field"]: f for f in grlib.load_client_only()}
    assert len(ois) == len(want)
    for oi in ois:
        field = next(k for k in want if k in oi["item"])
        assert oi["role"] == want[field]["ask_role"] and oi["priority"] == want[field]["priority"]
        assert oi["status"] == "Open"
    assert [o["id"] for o in ois] == [f"OI-{i:03d}" for i in range(1, len(ois) + 1)]


def test_oi_comments_in_manifests_point_at_real_open_items(golden):
    ids = {o["id"] for o in grlib.read_open_items(golden)}
    import re
    for rel in ("repo-manifest.yaml", "products/abs/product-manifest.yaml", "projects/ri/project-manifest.yaml"):
        for m in re.finditer(r"client-only; (OI-\S*)", (golden / rel).read_text(encoding="utf-8")):
            assert m.group(1) in ids, (rel, m.group(1))


def test_stubs_stay_stubs_and_nothing_is_approved(golden):
    for p in golden.rglob("*.md"):
        fm = grlib.split_front_matter(p.read_text(encoding="utf-8"))
        if isinstance(fm.data, dict) and "status" in fm.data:
            assert fm.data["status"] == "draft", p


def test_fresh_scaffold_passes_all_validators(golden):
    rep = validate.run_all(golden, offline=True)
    assert rep["blocked"] is False, [f for f in rep["findings"] if f["severity"] == "block"][:5]


def test_refuses_non_empty_destination(golden):
    with pytest.raises(ValueError, match="not empty"):
        scaffold.scaffold(golden, "GR-X-001", "x", "2026.1", [scaffold.Product("PROD-A-001", "a", "A")],
                          [scaffold.Project("PRJ-B-001", "b", "B", "a")])


def test_rejects_unknown_product_bad_slug_and_bad_baseline(tmp_path):
    prod = [scaffold.Product("PROD-A-001", "a", "A")]
    with pytest.raises(ValueError, match="unknown product"):
        scaffold.scaffold(tmp_path / "x", "GR-X-001", "x", "2026.1", prod, [scaffold.Project("PRJ-B-001", "b", "B", "zzz")])
    with pytest.raises(ValueError, match="bad project slug"):
        scaffold.scaffold(tmp_path / "y", "GR-X-001", "x", "2026.1", prod, [scaffold.Project("PRJ-B-001", "Bad Slug", "B", "a")])
    with pytest.raises(ValueError, match="baseline"):
        scaffold.scaffold(tmp_path / "z", "GR-X-001", "x", "v1", prod, [scaffold.Project("PRJ-B-001", "b", "B", "a")])
    with pytest.raises(ValueError, match="at least one"):
        scaffold.scaffold(tmp_path / "w", "GR-X-001", "x", "2026.1", [], [])


def test_two_projects_two_products(tmp_path):
    dest = tmp_path / "g"
    res = scaffold.scaffold(dest, "GR-M-001", "Multi", "2026.1",
                            [scaffold.Product("PROD-ABS-001", "abs", "ABS"), scaffold.Product("PROD-DI-001", "di", "DI")],
                            [scaffold.Project("PRJ-RI-V1-001", "ri", "RI", "abs"), scaffold.Project("PRJ-DX-001", "dx", "DX", "di")])
    assert res["open_items"]
    for slug in ("ri", "dx"):
        pj = grlib.load_yaml((dest / f"projects/{slug}/project-manifest.yaml").read_text(encoding="utf-8"))
        assert pj["customer"] == "TBD"
    matrix = (dest / "global/04-security-privacy-regulatory/regulatory-applicability-matrix.md").read_text(encoding="utf-8")
    assert "## Project: RI (PRJ-RI-V1-001)" in matrix and "## Project: DX (PRJ-DX-001)" in matrix
    assert "projects/dx" in (dest / "products/di/product-manifest.yaml").read_text(encoding="utf-8")
    assert "projects/ri" not in (dest / "products/di/product-manifest.yaml").read_text(encoding="utf-8")
    rep = validate.run_all(dest, offline=True)
    assert rep["blocked"] is False, [f for f in rep["findings"] if f["severity"] == "block"][:5]
    # each project's register holds its own project-manifest OIs
    for slug in ("ri", "dx"):
        assert any("project-manifest.customer" in o["item"] and o["file"].parent.parent.name == slug
                   for o in grlib.read_open_items(dest))


def test_cli(tmp_path, capsys):
    rc = scaffold.main(["--dest", str(tmp_path / "c"), "--id", "GR-C-001", "--name", "CLI", "--baseline", "2026.2",
                        "--product", "PROD-A-001:a:A", "--project", "PRJ-B-001:b:B:a"])
    assert rc == 0 and "scaffolded" in capsys.readouterr().out
    assert scaffold.main(["--dest", str(tmp_path / "c"), "--id", "GR-C-001", "--name", "CLI",
                          "--product", "PROD-A-001:a:A", "--project", "PRJ-B-001:b:B:a"]) == 1
    assert scaffold.main(["--dest", str(tmp_path / "d"), "--id", "GR-C-001", "--name", "CLI", "--product", "bad"]) == 1


def test_short_prefix():
    assert scaffold.short_prefix("PRJ-RI-V1-001") == "RI-V1" and scaffold.short_prefix("PROD-ABS-001") == "ABS"
