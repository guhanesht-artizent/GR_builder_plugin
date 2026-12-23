"""Score explorer skill eval cases: precision / recall on claims, gaps, closures, citations.

    python evals/run_skills.py [--skills-dir DIR] [--skill NAME] [--predictions DIR] [--json FILE]
    python evals/run_skills.py --refresh-predictions

Each case is `evals/skills/<skill>/case-*.json` with `expected.claims` (and optional gaps/closures).
Predictions come from, in order:
  1. `--predictions DIR/<case-id>.json` (explorer-shaped object)
  2. sibling `case-NN.got.json` next to the case file (must be produced by predict_skills / agent run)
  3. optional `got` field on the case itself

With `--refresh-predictions`, regenerates sibling `.got.json` via `predict_skills.py` first
(deterministic slice extraction — not a copy of the answer key).

A claim matches when kind and tier agree and normalized text is equal, or token Jaccard ≥ 0.75.
Gaps match on normalized field (+ soft why). Closures match on open_item + status.
Citation score: fraction of expected claims/gaps whose citation anchors appear in the prediction.
Cases with no prediction count as 0 precision / 0 recall (0/0 → score 0).
No model calls. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SKILLS = ROOT / "skills"
THRESHOLD = 0.90
SOFT_JACCARD = 0.75
GAP_WHY_JACCARD = 0.45
GAP_WHY_JACCARD = 0.45


def norm_text(text: str) -> str:
    s = text.strip().lower()
    s = s.replace("“", '"').replace("”", '"').replace("’", "'")
    s = re.sub(r"\s+", " ", s)
    return s


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", norm_text(text)) if t}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def claim_match(a: dict, b: dict) -> bool:
    if a.get("kind") != b.get("kind") or a.get("tier") != b.get("tier"):
        return False
    ta, tb = norm_text(str(a.get("text", ""))), norm_text(str(b.get("text", "")))
    if ta == tb:
        return True
    return jaccard(tokens(ta), tokens(tb)) >= SOFT_JACCARD


def gap_match(a: dict, b: dict) -> bool:
    def nfield(x: str) -> str:
        return norm_text(x).replace("_", "-")

    fa, fb = nfield(str(a.get("field", ""))), nfield(str(b.get("field", "")))
    if fa != fb:
        # allow risk-tier vs project-manifest.risk-tier
        if fa not in fb and fb not in fa:
            return False
    wa, wb = norm_text(str(a.get("why", ""))), norm_text(str(b.get("why", "")))
    if wa == wb or wa in wb or wb in wa:
        return True
    return jaccard(tokens(wa), tokens(wb)) >= GAP_WHY_JACCARD


def closure_match(a: dict, b: dict) -> bool:
    return (
        str(a.get("open_item", "")) == str(b.get("open_item", ""))
        and str(a.get("status", "")).lower() == str(b.get("status", "")).lower()
    )


def match_sets(expected: list[dict], got: list[dict], matcher) -> tuple[int, int, int]:
    """Return (true_positives, expected_count, got_count) with greedy 1-1 matching."""
    used: set[int] = set()
    tp = 0
    for exp in expected:
        for i, g in enumerate(got):
            if i in used:
                continue
            if matcher(exp, g):
                used.add(i)
                tp += 1
                break
    return tp, len(expected), len(got)


def prf(tp: int, n_exp: int, n_got: int) -> tuple[float, float, float]:
    if n_exp == 0 and n_got == 0:
        return 1.0, 1.0, 1.0
    precision = (tp / n_got) if n_got else 0.0
    recall = (tp / n_exp) if n_exp else 0.0
    if precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def citation_recall(expected_items: list[dict], got_items: list[dict]) -> tuple[float, int, int]:
    """Fraction of expected items whose citation set is covered by some got item's citations."""
    if not expected_items:
        return 1.0, 0, 0
    got_cites: set[str] = set()
    for g in got_items:
        for c in g.get("citations") or []:
            if isinstance(c, str):
                got_cites.add(c)
    hit = 0
    for exp in expected_items:
        cites = [c for c in (exp.get("citations") or []) if isinstance(c, str)]
        if not cites:
            hit += 1
            continue
        if any(c in got_cites for c in cites):
            hit += 1
    return hit / len(expected_items), hit, len(expected_items)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_prediction(case_path: Path, case: dict, pred_dir: Path | None) -> dict | None:
    """Return full explorer payload {claims, gaps, closures} or None if missing."""
    cid = case.get("id") or case_path.stem
    skill = case.get("skill") or case_path.parent.name
    candidates: list[Path] = []
    if pred_dir is not None:
        candidates.extend([
            pred_dir / f"{cid}.json",
            pred_dir / skill / f"{cid}.json",
            pred_dir / f"{case_path.stem}.json",
        ])
    candidates.append(case_path.with_suffix(".got.json"))
    for p in candidates:
        if p.is_file():
            obj = load_json(p)
            return obj if isinstance(obj, dict) else {"claims": []}
    if isinstance(case.get("got"), dict):
        return case["got"]
    return None


def prediction_source(payload: dict | None) -> str:
    if not payload:
        return "missing"
    src = str(payload.get("source") or "").lower()
    if src in {"agent", "explorer", "gr-document-explorer", "gr-answer-explorer", "gr-reference-explorer"}:
        return "agent"
    if src in {"slice-extractor", "predict_skills", "script"}:
        return "script"
    # Sibling .got.json without source → treat as script/legacy
    return src or "legacy"


def iter_cases(skills_dir: Path, skill_filter: str | None) -> list[tuple[str, Path, dict]]:
    out: list[tuple[str, Path, dict]] = []
    if not skills_dir.is_dir():
        return out
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        if skill_filter and skill_dir.name != skill_filter:
            continue
        # Explorer claim evals only (preload smoke lives under gr-skill-preload).
        if not skill_filter and not skill_dir.name.startswith("gr-explore-"):
            continue
        for case_path in sorted(skill_dir.glob("case-*.json")):
            if case_path.name.endswith(".got.json"):
                continue
            case = load_json(case_path)
            if "expected" not in case or "claims" not in (case.get("expected") or {}):
                continue
            out.append((skill_dir.name, case_path, case))
    return out


def score_case(skill: str, path: Path, case: dict, pred_dir: Path | None) -> dict:
    expected = case.get("expected") or {}
    exp_claims = expected.get("claims") if isinstance(expected.get("claims"), list) else []
    exp_gaps = expected.get("gaps") if isinstance(expected.get("gaps"), list) else []
    exp_closures = expected.get("closures") if isinstance(expected.get("closures"), list) else []

    got = load_prediction(path, case, pred_dir)
    missing = got is None
    got = got or {}
    got_claims = got.get("claims") if isinstance(got.get("claims"), list) else []
    got_gaps = got.get("gaps") if isinstance(got.get("gaps"), list) else []
    got_closures = got.get("closures") if isinstance(got.get("closures"), list) else []

    tp_c, n_exp_c, n_got_c = match_sets(exp_claims, got_claims, claim_match)
    tp_g, n_exp_g, n_got_g = match_sets(exp_gaps, got_gaps, gap_match)
    tp_cl, n_exp_cl, n_got_cl = match_sets(exp_closures, got_closures, closure_match)
    cite_r, cite_hit, cite_n = citation_recall(exp_claims + exp_gaps, got_claims + got_gaps)

    p_c, r_c, f1_c = prf(tp_c, n_exp_c, n_got_c)
    p_g, r_g, f1_g = prf(tp_g, n_exp_g, n_got_g)
    p_cl, r_cl, f1_cl = prf(tp_cl, n_exp_cl, n_got_cl)

    # Combined F1: claims always; average in gap/closure F1 when those dimensions are expected or predicted.
    parts = [f1_c]
    if n_exp_g or n_got_g:
        parts.append(f1_g)
    if n_exp_cl or n_got_cl:
        parts.append(f1_cl)
    # Citation recall contributes when there are cited expected items
    if cite_n:
        parts.append(cite_r)
    f1 = sum(parts) / len(parts)

    if missing:
        p_c = r_c = f1_c = f1 = 0.0
        p_g = r_g = f1_g = 0.0
        p_cl = r_cl = f1_cl = 0.0
        cite_r = 0.0

    return {
        "skill": skill,
        "id": case.get("id") or path.stem,
        "path": str(path.relative_to(skills_dir_parent(path)) if False else path),
        "expected": n_exp_c,
        "got": None if missing else n_got_c,
        "tp": tp_c,
        "precision": round(p_c, 4),
        "recall": round(r_c, 4),
        "f1_claims": round(f1_c, 4),
        "gaps": {
            "expected": n_exp_g,
            "got": None if missing else n_got_g,
            "tp": tp_g,
            "precision": round(p_g, 4),
            "recall": round(r_g, 4),
            "f1": round(f1_g, 4),
        },
        "closures": {
            "expected": n_exp_cl,
            "got": None if missing else n_got_cl,
            "tp": tp_cl,
            "precision": round(p_cl, 4),
            "recall": round(r_cl, 4),
            "f1": round(f1_cl, 4),
        },
        "citation_recall": round(cite_r, 4),
        "f1": round(f1, 4),
        "missing_prediction": missing,
    }


def skills_dir_parent(path: Path) -> Path:
    return path.parent.parent


def score_all(skills_dir: Path, skill_filter: str | None, pred_dir: Path | None) -> dict:
    by_skill: dict[str, dict] = {}
    cases_out: list[dict] = []
    for skill, path, case in iter_cases(skills_dir, skill_filter):
        row = score_case(skill, path, case, pred_dir)
        # Fix path display relative to evals/
        try:
            row["path"] = str(path.relative_to(skills_dir.parent))
        except ValueError:
            row["path"] = str(path)
        cases_out.append(row)
        agg = by_skill.setdefault(
            skill,
            {"tp": 0, "expected": 0, "got": 0, "cases": 0, "missing": 0, "f1_sum": 0.0,
             "gap_tp": 0, "gap_exp": 0, "gap_got": 0, "cl_tp": 0, "cl_exp": 0, "cl_got": 0,
             "cite_sum": 0.0},
        )
        agg["cases"] += 1
        if row["missing_prediction"]:
            agg["missing"] += 1
        else:
            agg["tp"] += row["tp"]
            agg["expected"] += row["expected"]
            agg["got"] += row["got"] or 0
            agg["gap_tp"] += row["gaps"]["tp"]
            agg["gap_exp"] += row["gaps"]["expected"]
            agg["gap_got"] += row["gaps"]["got"] or 0
            agg["cl_tp"] += row["closures"]["tp"]
            agg["cl_exp"] += row["closures"]["expected"]
            agg["cl_got"] += row["closures"]["got"] or 0
            agg["cite_sum"] += row["citation_recall"]
        agg["f1_sum"] += row["f1"]

    skills_summary = {}
    for skill, agg in sorted(by_skill.items()):
        if agg["missing"] == agg["cases"]:
            p = r = f1 = 0.0
            gp = gr = gf = 0.0
            cp = cr = cf = 0.0
            cite = 0.0
        else:
            p, r, _ = prf(agg["tp"], agg["expected"], agg["got"])
            gp, gr, gf = prf(agg["gap_tp"], agg["gap_exp"], agg["gap_got"])
            cp, cr, cf = prf(agg["cl_tp"], agg["cl_exp"], agg["cl_got"])
            f1 = agg["f1_sum"] / agg["cases"] if agg["cases"] else 0.0
            cite = agg["cite_sum"] / (agg["cases"] - agg["missing"]) if agg["cases"] > agg["missing"] else 0.0
        skills_summary[skill] = {
            "cases": agg["cases"],
            "missing_predictions": agg["missing"],
            "expected_claims": agg["expected"],
            "got_claims": agg["got"],
            "tp": agg["tp"],
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "gaps_f1": round(gf, 4),
            "closures_f1": round(cf, 4),
            "citation_recall": round(cite, 4),
            "pass": f1 >= THRESHOLD and agg["missing"] == 0,
        }

    overall_tp = sum(s["tp"] for s in skills_summary.values())
    overall_exp = sum(s["expected_claims"] for s in skills_summary.values())
    overall_got = sum(s["got_claims"] for s in skills_summary.values())
    op, ore, of1_claims = prf(overall_tp, overall_exp, overall_got)
    case_f1s = [c["f1"] for c in cases_out]
    of1 = sum(case_f1s) / len(case_f1s) if case_f1s else 0.0
    return {
        "threshold": THRESHOLD,
        "skills": skills_summary,
        "cases": cases_out,
        "overall": {
            "precision": round(op, 4),
            "recall": round(ore, 4),
            "f1_claims": round(of1_claims, 4),
            "f1": round(of1, 4),
            "pass": all(s["pass"] for s in skills_summary.values()) if skills_summary else False,
        },
    }


def text_report(rep: dict) -> str:
    lines = ["Explorer skill eval scores", f"Threshold: {rep['threshold']:.0%} combined F1 per skill", ""]
    lines.append(
        f"{'skill':<28} {'P':>6} {'R':>6} {'F1':>6} {'gap':>6} {'cls':>6} {'cite':>6} {'pass':>5}  cases"
    )
    lines.append("-" * 86)
    for skill, s in rep["skills"].items():
        flag = "yes" if s["pass"] else "no"
        miss = f" ({s['missing_predictions']} missing preds)" if s["missing_predictions"] else ""
        lines.append(
            f"{skill:<28} {s['precision']:6.1%} {s['recall']:6.1%} {s['f1']:6.1%} "
            f"{s['gaps_f1']:6.1%} {s['closures_f1']:6.1%} {s['citation_recall']:6.1%} {flag:>5}  "
            f"{s['cases']}{miss}"
        )
    o = rep["overall"]
    lines.append("-" * 86)
    lines.append(
        f"{'overall':<28} {o['precision']:6.1%} {o['recall']:6.1%} {o['f1']:6.1%} "
        f"{'':>6} {'':>6} {'':>6} {'yes' if o['pass'] else 'no':>5}"
    )
    lines.append("")
    for c in rep["cases"]:
        if c["missing_prediction"] or c["f1"] < THRESHOLD:
            tag = "MISSING" if c["missing_prediction"] else f"F1={c['f1']:.1%}"
            lines.append(
                f"  ! {c['skill']}/{c['id']}: {tag} "
                f"(claims exp={c['expected']} got={c['got']} tp={c['tp']}; "
                f"gaps F1={c['gaps']['f1']:.1%}; closures F1={c['closures']['f1']:.1%}; "
                f"cite={c['citation_recall']:.1%})"
            )
    return "\n".join(lines)


def refresh_predictions(skills_dir: Path, skill: str | None) -> None:
    cmd = [sys.executable, str(ROOT / "predict_skills.py"), "--skills-dir", str(skills_dir), "--write"]
    if skill:
        cmd.extend(["--skill", skill])
    subprocess.run(cmd, check=True, cwd=ROOT.parent)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS)
    ap.add_argument("--skill", help="Score only this skill folder name")
    ap.add_argument("--predictions", type=Path, help="Directory of <case-id>.json prediction files")
    ap.add_argument("--refresh-predictions", action="store_true",
                    help="Regenerate .got.json via predict_skills.py (harness only; not exit evidence)")
    ap.add_argument("--require-agent", action="store_true",
                    help="Fail unless every prediction has source=agent (explorer run)")
    ap.add_argument("--json", dest="json_out", help="Write full score report JSON")
    a = ap.parse_args(argv)
    if a.refresh_predictions:
        refresh_predictions(a.skills_dir, a.skill)
        print("NOTE: --refresh-predictions uses slice extractor, not explorer agents.", file=sys.stderr)
    pred_dir = a.predictions
    if pred_dir is None and (ROOT / "predictions").is_dir():
        pred_dir = ROOT / "predictions"
    rep = score_all(a.skills_dir, a.skill, pred_dir)
    # Annotate prediction provenance
    sources = []
    for skill, path, case in iter_cases(a.skills_dir, a.skill):
        got = load_prediction(path, case, pred_dir)
        sources.append(prediction_source(got))
    rep["prediction_sources"] = {
        "agent": sources.count("agent"),
        "script": sources.count("script"),
        "legacy": sources.count("legacy"),
        "missing": sources.count("missing"),
    }
    print(text_report(rep))
    print(f"Prediction sources: {rep['prediction_sources']}")
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    if not rep["skills"]:
        print("No cases found.", file=sys.stderr)
        return 2
    if a.require_agent and rep["prediction_sources"]["agent"] < len(sources):
        print("FAIL: --require-agent but not all predictions are source=agent explorer runs", file=sys.stderr)
        return 1
    # Exit pass: F1 threshold AND (agent preds OR explicit non-require)
    if a.require_agent and not rep["overall"]["pass"]:
        return 1
    return 0 if rep["overall"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
