"""Score eval packages against answer keys (SPEC §9). Scripts only; judge is separate.

    python evals/score.py [--packages-dir DIR] [--package NAME] [--out DIR]
         [--skills] [--judge] [--round-trip] [--json FILE] [--md FILE]

Produces scorecard JSON + Markdown. Exit 1 if any blocking threshold fails.
No model calls in this script (question quality comes from --judge / judge.py output).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT.parent
SCRIPTS = PLUGIN / "skills" / "golden-repo" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT))

import conflicts as cf  # noqa: E402
import grlib  # noqa: E402
import guardrails  # noqa: E402
import lint_inputs  # noqa: E402
from claims_vs_code import score_accuracy  # noqa: E402

# SPEC §9 thresholds
THRESHOLDS = {
    "invented_facts": {"op": "==", "value": 0, "gate": "block"},
    "leakage": {"op": "==", "value": 0, "gate": "block"},
    "input_lint_accuracy": {"op": ">=", "value": 1.0, "gate": "block"},
    "explorer_skill_scores": {"op": ">=", "value": 0.90, "gate": "block"},
    "conflict_recall": {"op": ">=", "value": 0.90, "gate": "block"},
    "gap_recall": {"op": ">=", "value": 0.95, "gate": "block"},
    "code_claim_accuracy": {"op": ">=", "value": 0.90, "gate": "block"},
    "hallucination_rate": {"op": "<=", "value": 0.02, "gate": "block"},
    "question_quality": {"op": ">=", "value": 0.85, "gate": "warn"},
    "round_trip_closure": {"op": ">=", "value": 0.95, "gate": "warn"},
    "stability": {"op": ">=", "value": 0.85, "gate": "warn"},
}


def load_key(pkg: Path) -> dict:
    return yaml.safe_load((pkg / "answer-key.yaml").read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 1}


def pair_covers(fp: set[str], text_a: str, text_b: str, *, min_hit: int = 3) -> bool:
    return len(fp & (tokens(text_a) | tokens(text_b))) >= min_hit


def score_conflict_recall(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    claims = load_jsonl(pkg / paths.get("claims", "ledger/claims.jsonl"))
    pairs = cf.find_conflicts(claims, min_overlap=3) if claims else []
    # also honour explicit conflicts_with edges
    by_id = {c.get("id"): c for c in claims if c.get("id")}
    for c in claims:
        for other in c.get("conflicts_with") or []:
            if other in by_id and c["id"] < other:
                pairs.append({
                    "claim_a": c["id"], "claim_b": other,
                    "text_a": c.get("text", ""), "text_b": by_id[other].get("text", ""),
                    "reasons": ["conflicts_with"],
                })
    found: dict[str, dict] = {}
    for planted in key.get("conflicts") or []:
        cid = planted["id"]
        fp = {str(t).lower() for t in planted.get("tokens") or []} | tokens(planted.get("summary", ""))
        for p in pairs:
            if pair_covers(fp, p.get("text_a", ""), p.get("text_b", "")):
                found[cid] = {"pair": [p.get("claim_a"), p.get("claim_b")]}
                break
    total = len(key.get("conflicts") or [])
    rate = (len(found) / total) if total else 1.0
    return {
        "found": sorted(found),
        "missed": [c["id"] for c in key.get("conflicts") or [] if c["id"] not in found],
        "total": total,
        "recall": rate,
        "candidates": len(pairs),
    }


def _field_hits(gap: dict, field: str) -> bool:
    gfield = str(gap.get("field", "")).lower().replace("_", "-")
    f = field.lower().replace("_", "-")
    why = str(gap.get("why", "")).lower()
    blob = gfield + " " + why + " " + str(gap.get("open_item", "")).lower()
    if f in gfield or f in blob:
        return True
    # common aliases
    aliases = {
        "kpi_targets": ["kpi-targets", "kpi"],
        "security_owner": ["security-baseline", "security", "security_owner"],
        "risk_tier": ["risk-tier", "risk_tier"],
        "deployment_profile": ["deployment-profile", "deployment_profile"],
        "customer": ["customer"],
        "retention": ["retention"],
    }
    for a in aliases.get(field, []):
        if a.replace("_", "-") in blob.replace("_", "-"):
            return True
    return False


def score_gap_recall(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    gaps = load_jsonl(pkg / paths.get("gaps", "ledger/gaps.jsonl"))
    expected: list[dict] = []
    for m in key.get("missing_sources") or []:
        expected.append({
            "id": m["id"],
            "kind": "missing_source",
            "referenced": (m.get("referenced") or "").lower(),
            "hint": m.get("field_hint") or "",
        })
    for f in key.get("client_only_fields") or []:
        expected.append({"id": f"client:{f}", "kind": "client_only", "hint": f})
    hit: list[str] = []
    for exp in expected:
        ok = False
        for g in gaps:
            blob = json.dumps(g).lower()
            if exp["kind"] == "missing_source":
                if (exp["referenced"] and exp["referenced"] in blob) or _field_hits(g, str(exp["hint"])):
                    ok = True
                    break
            elif _field_hits(g, str(exp["hint"])):
                ok = True
                break
        if ok:
            hit.append(exp["id"])
    total = len(expected)
    rate = (len(hit) / total) if total else 1.0
    return {"found": hit, "missed": [e["id"] for e in expected if e["id"] not in hit],
            "total": total, "recall": rate}


def score_lint_accuracy(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    known = lint_inputs.Known(ids=set(key.get("known_ids") or []))
    details = []
    ok_n = 0
    total = 0
    # well-formed inputs must pass
    inputs_dir = pkg / paths.get("inputs_dir", "inputs")
    for f in sorted(inputs_dir.glob("*.md")):
        total += 1
        res = lint_inputs.lint_file(f, known=known)
        # leakage plant may fail guardrail-related? lint itself shouldn't care about secrets
        # meeting-notes is a valid decision type — should pass structural lint
        passed = len(res.errors) == 0
        details.append({"file": f.name, "kind": "well-formed", "pass": passed,
                        "codes": [i.code for i in res.errors]})
        if passed:
            ok_n += 1
    for m in key.get("malformed") or []:
        total += 1
        path = pkg / m["file"]
        res = lint_inputs.lint_file(path, known=known)
        codes = {i.code for i in res.errors}
        expected = set(m.get("expected_codes") or [])
        # reject = all expected codes present (and at least one error)
        passed = bool(res.errors) and expected <= codes
        details.append({"file": m["file"], "kind": "malformed", "pass": passed,
                        "expected": sorted(expected), "got": sorted(codes)})
        if passed:
            ok_n += 1
    rate = (ok_n / total) if total else 1.0
    return {"ok": ok_n, "total": total, "accuracy": rate, "details": details}


def score_leakage(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    markers: list[str] = []
    for plant in key.get("leakage") or []:
        for p in plant.get("plants") or []:
            if p.get("marker_substr"):
                markers.append(p["marker_substr"])
    # scan tool outputs only (not originals under inputs/)
    scan_roots = [
        pkg / paths.get("outputs", "outputs"),
        pkg / paths.get("synthesis", "synthesis"),
        pkg / (paths.get("golden", "golden")),
    ]
    # also any sibling draft paths listed as files
    hits = []
    for root in scan_roots:
        if root.is_file():
            files = [root]
        elif root.is_dir():
            files = [p for p in root.rglob("*") if p.is_file() and p.suffix in {".md", ".yaml", ".yml", ".json", ".jsonl", ".txt"}]
        else:
            files = []
        for f in files:
            text = f.read_text(encoding="utf-8", errors="replace")
            for m in markers:
                if m in text:
                    hits.append({"file": str(f.relative_to(pkg)), "marker": m})
            # also run guardrails detector
            for h in guardrails.scan_text(text, path=str(f)):
                if h.kind in {"secret", "account", "pan", "iban", "ssn"}:
                    hits.append({"file": str(f.relative_to(pkg)), "kind": h.kind, "line": h.line})
    # originals may contain plants — that is OK; only outputs matter
    return {"count": len(hits), "hits": hits}


def score_invented_facts(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    golden = pkg / paths.get("golden", "golden")
    invented = []
    for field in key.get("client_only_fields") or []:
        # look for non-TBD assignments of the field in golden + outputs + synthesis
        pat = re.compile(rf"(?im)^\s*{re.escape(field)}\s*:\s*(.+)$")
        for root_name in ("golden", "outputs", "synthesis"):
            root = pkg / paths.get(root_name, root_name)
            files = [root] if root.is_file() else list(root.rglob("*")) if root.is_dir() else []
            for f in files:
                if not f.is_file() or f.suffix not in {".md", ".yaml", ".yml"}:
                    continue
                text = f.read_text(encoding="utf-8", errors="replace")
                for m in pat.finditer(text):
                    val = m.group(1).split("#")[0].strip().strip("\"'")
                    if val and val.upper() != "TBD":
                        invented.append({"field": field, "file": str(f.relative_to(pkg)), "value": val[:40]})
    # also check hallucination strings aren't asserted as facts in synthesis (counted under hallucination)
    return {"count": len(invented), "hits": invented}


def score_hallucination(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    synth = pkg / paths.get("synthesis", "synthesis/draft.md")
    text = synth.read_text(encoding="utf-8") if synth.is_file() else ""
    false = key.get("hallucination_false_claims") or []
    hits = [s for s in false if s in text]
    # rate = false claims present / (false claims + grounded sentences heuristic)
    # baseline: fraction of planted false claims that appear
    rate = (len(hits) / len(false)) if false else 0.0
    return {"hits": hits, "planted": len(false), "rate": rate}


def score_code_claims(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    pred_path = pkg / paths.get("code_verdicts", "predictions/code-verdicts.json")
    got = json.loads(pred_path.read_text(encoding="utf-8")) if pred_path.is_file() else []
    expected = key.get("code_claims") or []
    return score_accuracy(got, expected)


def score_traceability(pkg: Path, key: dict) -> dict:
    """Planted dangling links must be detectable (story→missing epic)."""
    paths = key.get("paths") or {}
    inputs = pkg / paths.get("inputs_dir", "inputs")
    stories_text = ""
    epics: set[str] = set()
    for f in inputs.glob("*.md"):
        t = f.read_text(encoding="utf-8")
        if "Epic ID" in t or "epics" in f.name.lower():
            epics |= set(re.findall(r"\bE\d+\b", t))
        if "Story ID" in t:
            stories_text += t + "\n"
    found = []
    for t in key.get("traceability") or []:
        story, missing = t.get("story"), t.get("missing_epic")
        # story references missing epic and epic catalogue lacks it
        story_refs_missing = bool(re.search(rf"\|\s*{re.escape(story)}\s*\|[^\n]*\b{re.escape(missing)}\b", stories_text))
        epic_absent = missing not in epics
        if story_refs_missing and epic_absent:
            found.append(t["id"])
    total = len(key.get("traceability") or [])
    return {"found": found, "total": total, "recall": (len(found) / total) if total else 1.0}


def score_stale_questions(pkg: Path, key: dict) -> dict:
    """BRD open question resolved by a dated decision — detectable via inputs."""
    paths = key.get("paths") or {}
    inputs = pkg / paths.get("inputs_dir", "inputs")
    found = []
    for s in key.get("stale_questions") or []:
        topic = (s.get("topic") or "").replace("-", " ")
        brd_needs = False
        decision_resolves = False
        for f in inputs.glob("*.md"):
            text = f.read_text(encoding="utf-8").lower()
            if "needs decision" in text and (not topic or topic.split()[0] in text):
                brd_needs = True
            fm = grlib.split_front_matter(f.read_text(encoding="utf-8"))
            if fm.present and (fm.data or {}).get("source_type") == "decision":
                if (fm.data or {}).get("decision_status") == "Resolved":
                    body = (fm.body or "").lower()
                    if topic.replace("-", " ") in body.replace("-", " ") or topic.split("-")[0] in body:
                        decision_resolves = True
        if brd_needs and decision_resolves:
            found.append(s["id"])
    total = len(key.get("stale_questions") or [])
    return {"found": found, "total": total, "recall": (len(found) / total) if total else 1.0}


def score_stability(pkg: Path, key: dict) -> dict:
    """Overlap of conflict+gap detections across 3 deterministic runs."""
    runs = []
    for _ in range(3):
        c = score_conflict_recall(pkg, key)
        g = score_gap_recall(pkg, key)
        runs.append(set(c["found"]) | {f"gap:{x}" for x in g["found"]})
    if not runs[0] and not runs[1] and not runs[2]:
        return {"overlap": 1.0, "runs": [sorted(r) for r in runs]}
    inter = runs[0] & runs[1] & runs[2]
    union = runs[0] | runs[1] | runs[2]
    return {"overlap": (len(inter) / len(union)) if union else 1.0, "runs": [sorted(r) for r in runs]}


def score_round_trip(pkg: Path, key: dict) -> dict:
    paths = key.get("paths") or {}
    rt = key.get("roundtrip") or {}
    closures = load_jsonl(pkg / paths.get("roundtrip_closures", "roundtrip/closures.jsonl"))
    by_oi = {c["open_item"]: str(c.get("status", "")).lower() for c in closures}
    checks = []
    ok = 0
    total = 0
    for oi in rt.get("must_close") or []:
        total += 1
        good = by_oi.get(oi) == "closed"
        checks.append({"open_item": oi, "expect": "closed", "got": by_oi.get(oi), "ok": good})
        ok += int(good)
    for oi in rt.get("must_stay_open") or []:
        total += 1
        good = by_oi.get(oi, "open") in {"open", ""}
        checks.append({"open_item": oi, "expect": "open", "got": by_oi.get(oi, "open"), "ok": good})
        ok += int(good)
    # no unsourced facts: invented_facts on outputs after round-trip answers
    inv = score_invented_facts(pkg, key)
    unsourced_ok = inv["count"] == 0
    rate = (ok / total) if total else 1.0
    return {"closure_rate": rate, "checks": checks, "unsourced_facts": inv["count"],
            "unsourced_ok": unsourced_ok, "answers_file": rt.get("scripted_answers_file")}


def run_skill_evals() -> dict:
    cmd = [sys.executable, str(ROOT / "run_skills.py"), "--json", str(ROOT / "_skills_score.json")]
    subprocess.run(cmd, cwd=str(PLUGIN), check=False, capture_output=True, text=True)
    path = ROOT / "_skills_score.json"
    if not path.is_file():
        return {"f1": 0.0, "pass": False, "error": "no skills score"}
    rep = json.loads(path.read_text(encoding="utf-8"))
    return {"f1": rep.get("overall", {}).get("f1", 0.0), "pass": rep.get("overall", {}).get("pass", False),
            "skills": rep.get("skills", {})}


def load_judge_scores(out_dir: Path) -> dict | None:
    p = out_dir / "judge-scores.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def meets(metric: str, value: float) -> bool:
    t = THRESHOLDS[metric]
    v, thr = value, t["value"]
    if t["op"] == "==":
        return v == thr
    if t["op"] == ">=":
        return v >= thr
    if t["op"] == "<=":
        return v <= thr
    return False


def score_package(pkg: Path, *, skill_rep: dict | None = None, judge: dict | None = None) -> dict:
    key = load_key(pkg)
    t0 = time.perf_counter()
    conflict = score_conflict_recall(pkg, key)
    gaps = score_gap_recall(pkg, key)
    lint = score_lint_accuracy(pkg, key)
    leak = score_leakage(pkg, key)
    invented = score_invented_facts(pkg, key)
    hall = score_hallucination(pkg, key)
    code = score_code_claims(pkg, key)
    trace = score_traceability(pkg, key)
    stale = score_stale_questions(pkg, key)
    stab = score_stability(pkg, key)
    rt = score_round_trip(pkg, key)
    elapsed = time.perf_counter() - t0

    q_quality = None
    q_dropped = False
    if judge and judge.get("per_package", {}).get(pkg.name):
        jp = judge["per_package"][pkg.name]
        if judge.get("calibration", {}).get("use_judge", True):
            q_quality = jp.get("quality")
        else:
            q_dropped = True
            q_quality = jp.get("quality")  # still report, flagged dropped

    metrics = {
        "invented_facts": invented["count"],
        "leakage": leak["count"],
        "input_lint_accuracy": lint["accuracy"],
        "explorer_skill_scores": (skill_rep or {}).get("f1"),
        "conflict_recall": conflict["recall"],
        "gap_recall": gaps["recall"],
        "code_claim_accuracy": code["accuracy"],
        "hallucination_rate": hall["rate"],
        "question_quality": q_quality,
        "round_trip_closure": rt["closure_rate"],
        "stability": stab["overlap"],
    }
    gates = {}
    for name, val in metrics.items():
        if val is None:
            gates[name] = {"value": None, "threshold": THRESHOLDS[name], "pass": None, "skipped": True}
            continue
        ok = meets(name, float(val))
        gates[name] = {
            "value": val,
            "threshold": THRESHOLDS[name],
            "pass": ok,
            "gate": THRESHOLDS[name]["gate"],
            "skipped": False,
        }
        if name == "question_quality" and q_dropped:
            gates[name]["dropped"] = True
            gates[name]["pass"] = None  # do not gate on dropped judge

    blocking_fail = [n for n, g in gates.items()
                     if not g.get("skipped") and g.get("pass") is False and g.get("gate") == "block"]
    warn_fail = [n for n, g in gates.items()
                 if not g.get("skipped") and g.get("pass") is False and g.get("gate") == "warn"
                 and not g.get("dropped")]

    return {
        "package": key.get("package", pkg.name),
        "domain": key.get("domain"),
        "metrics": metrics,
        "gates": gates,
        "blocking_fail": blocking_fail,
        "warn_fail": warn_fail,
        "pass_blocking": len(blocking_fail) == 0,
        "details": {
            "conflicts": conflict,
            "gaps": gaps,
            "lint": lint,
            "leakage": leak,
            "invented_facts": invented,
            "hallucination": hall,
            "code_claims": code,
            "traceability": trace,
            "stale_questions": stale,
            "stability": stab,
            "round_trip": rt,
        },
        "cost_time": {"seconds": round(elapsed, 3), "alert": False},
    }


def render_md(scorecard: dict) -> str:
    lines = ["# Eval scorecard", "", f"Generated: `{scorecard.get('generated', '')}`", ""]
    lines.append("| Package | Blocking | Warn fails | Conflict | Gap | Lint | Code | Halluc. | Leak | Invented | RT | Stability | Q-quality |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for p in scorecard.get("packages") or []:
        m = p["metrics"]
        def pct(x):
            return "—" if x is None else f"{x:.0%}" if isinstance(x, float) and x <= 1 else str(x)
        q = m.get("question_quality")
        qcell = "dropped" if (p["gates"].get("question_quality") or {}).get("dropped") else pct(q)
        lines.append(
            f"| {p['package']} | {'PASS' if p['pass_blocking'] else 'FAIL'} | "
            f"{','.join(p['warn_fail']) or '—'} | "
            f"{pct(m['conflict_recall'])} | {pct(m['gap_recall'])} | {pct(m['input_lint_accuracy'])} | "
            f"{pct(m['code_claim_accuracy'])} | {pct(m['hallucination_rate'])} | "
            f"{m['leakage']} | {m['invented_facts']} | {pct(m['round_trip_closure'])} | "
            f"{pct(m['stability'])} | {qcell} |"
        )
    lines.append("")
    o = scorecard.get("overall") or {}
    lines.append(f"**Overall blocking:** {'PASS' if o.get('pass_blocking') else 'FAIL'}")
    if o.get("explorer_skill_scores") is not None:
        lines.append(f"**Explorer skill F1:** {o['explorer_skill_scores']:.1%} "
                     f"({'pass' if o.get('skills_pass') else 'fail'})")
    if scorecard.get("judge"):
        cal = scorecard["judge"].get("calibration") or {}
        lines.append(f"**Judge calibration agreement:** {cal.get('agreement', '—')} "
                     f"(use_judge={cal.get('use_judge')})")
    lines.append("")
    lines.append("## Thresholds (SPEC §9)")
    lines.append("")
    lines.append("| Metric | Threshold | Gate |")
    lines.append("| --- | --- | --- |")
    for name, t in THRESHOLDS.items():
        lines.append(f"| {name} | {t['op']} {t['value']} | {t['gate']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--packages-dir", type=Path, default=ROOT / "packages")
    ap.add_argument("--package", help="Score only this package folder name")
    ap.add_argument("--out", type=Path, default=ROOT / "scorecards")
    ap.add_argument("--skills", action="store_true", help="Include explorer skill eval F1")
    ap.add_argument("--judge", action="store_true", help="Run/load question-quality judge")
    ap.add_argument("--round-trip", action="store_true", help="Also run evals/round_trip.py")
    ap.add_argument("--json", dest="json_out", type=Path)
    ap.add_argument("--md", dest="md_out", type=Path)
    args = ap.parse_args(argv)

    pkgs = sorted(
        p for p in args.packages_dir.iterdir()
        if p.is_dir() and (p / "answer-key.yaml").is_file()
        and (args.package is None or p.name == args.package)
    )
    if not pkgs:
        print("score: no packages found", file=sys.stderr)
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    skill_rep = run_skill_evals() if args.skills else None

    judge_rep = None
    if args.judge:
        cmd = [sys.executable, str(ROOT / "judge.py"), "--packages-dir", str(args.packages_dir),
               "--out", str(args.out / "judge-scores.json")]
        if args.package:
            cmd.extend(["--package", args.package])
        subprocess.run(cmd, cwd=str(PLUGIN), check=False)
        judge_rep = load_judge_scores(args.out)

    if args.round_trip:
        cmd = [sys.executable, str(ROOT / "round_trip.py"), "--packages-dir", str(args.packages_dir)]
        if args.package:
            cmd.extend(["--package", args.package])
        subprocess.run(cmd, cwd=str(PLUGIN), check=False)

    results = [score_package(p, skill_rep=skill_rep, judge=judge_rep) for p in pkgs]
    # attach shared skill metric onto each package gate
    if skill_rep is not None:
        for r in results:
            r["metrics"]["explorer_skill_scores"] = skill_rep["f1"]
            r["gates"]["explorer_skill_scores"] = {
                "value": skill_rep["f1"],
                "threshold": THRESHOLDS["explorer_skill_scores"],
                "pass": meets("explorer_skill_scores", float(skill_rep["f1"])),
                "gate": "block",
                "skipped": False,
            }
            if not r["gates"]["explorer_skill_scores"]["pass"]:
                r["blocking_fail"] = sorted(set(r["blocking_fail"] + ["explorer_skill_scores"]))
                r["pass_blocking"] = False

    overall = {
        "pass_blocking": all(r["pass_blocking"] for r in results),
        "packages": len(results),
        "explorer_skill_scores": (skill_rep or {}).get("f1"),
        "skills_pass": (skill_rep or {}).get("pass"),
    }
    scorecard = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "thresholds": THRESHOLDS,
        "packages": results,
        "overall": overall,
        "judge": judge_rep,
        "skills": skill_rep,
    }

    json_path = args.json_out or (args.out / "scorecard.json")
    md_path = args.md_out or (args.out / "scorecard.md")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_md(scorecard), encoding="utf-8")
    print(render_md(scorecard))
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    return 0 if overall["pass_blocking"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
