"""Score explorer skill eval cases: precision / recall on claims.

    python evals/run_skills.py [--skills-dir DIR] [--skill NAME] [--predictions DIR] [--json FILE]

Each case is `evals/skills/<skill>/case-*.json` with `expected.claims` (and optional gaps/closures).
Predictions come from, in order:
  1. `--predictions DIR/<case-id>.json` (object with `claims`, or explorer-shaped `{claims: [...]}`)
  2. sibling `case-NN.got.json` next to the case file
  3. optional `got` field on the case itself

A claim matches when kind and tier agree and normalized text is equal, or token Jaccard ≥ 0.75.
Cases with no prediction count as 0 precision / 0 recall (0/0 → score 0).
No model calls. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SKILLS = ROOT / "skills"
THRESHOLD = 0.90
SOFT_JACCARD = 0.75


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


def match_sets(expected: list[dict], got: list[dict]) -> tuple[int, int, int]:
    """Return (true_positives, expected_count, got_count) with greedy 1-1 matching."""
    used: set[int] = set()
    tp = 0
    for exp in expected:
        for i, g in enumerate(got):
            if i in used:
                continue
            if claim_match(exp, g):
                used.add(i)
                tp += 1
                break
    return tp, len(expected), len(got)


def prf(tp: int, n_exp: int, n_got: int) -> tuple[float, float, float]:
    # Vacuous success: nothing expected and nothing predicted.
    if n_exp == 0 and n_got == 0:
        return 1.0, 1.0, 1.0
    precision = (tp / n_got) if n_got else 0.0
    recall = (tp / n_exp) if n_exp else 0.0
    if precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_prediction(case_path: Path, case: dict, pred_dir: Path | None) -> list[dict] | None:
    cid = case.get("id") or case_path.stem
    if pred_dir is not None:
        for name in (f"{cid}.json", f"{case_path.stem}.json"):
            p = pred_dir / name
            if p.is_file():
                obj = load_json(p)
                claims = obj.get("claims") if isinstance(obj, dict) else None
                return claims if isinstance(claims, list) else []
    sibling = case_path.with_suffix(".got.json")
    if sibling.is_file():
        obj = load_json(sibling)
        claims = obj.get("claims") if isinstance(obj, dict) else None
        return claims if isinstance(claims, list) else []
    if isinstance(case.get("got"), dict) and isinstance(case["got"].get("claims"), list):
        return case["got"]["claims"]
    return None


def iter_cases(skills_dir: Path, skill_filter: str | None) -> list[tuple[str, Path, dict]]:
    out: list[tuple[str, Path, dict]] = []
    if not skills_dir.is_dir():
        return out
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        if skill_filter and skill_dir.name != skill_filter:
            continue
        for case_path in sorted(skill_dir.glob("case-*.json")):
            if case_path.name.endswith(".got.json"):
                continue
            case = load_json(case_path)
            out.append((skill_dir.name, case_path, case))
    return out


def score_all(skills_dir: Path, skill_filter: str | None, pred_dir: Path | None) -> dict:
    by_skill: dict[str, dict] = {}
    cases_out: list[dict] = []
    for skill, path, case in iter_cases(skills_dir, skill_filter):
        expected = (case.get("expected") or {}).get("claims") or []
        if not isinstance(expected, list):
            expected = []
        got = load_prediction(path, case, pred_dir)
        missing = got is None
        got_claims = got or []
        tp, n_exp, n_got = match_sets(expected, got_claims)
        precision, recall, f1 = prf(tp, n_exp, n_got)
        if missing:
            precision = recall = f1 = 0.0
        row = {
            "skill": skill,
            "id": case.get("id") or path.stem,
            "path": str(path.relative_to(skills_dir.parent) if skills_dir.parent in path.parents else path),
            "expected": n_exp,
            "got": None if missing else n_got,
            "tp": tp,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "missing_prediction": missing,
        }
        cases_out.append(row)
        agg = by_skill.setdefault(skill, {"tp": 0, "expected": 0, "got": 0, "cases": 0, "missing": 0})
        agg["cases"] += 1
        if missing:
            agg["missing"] += 1
        else:
            agg["tp"] += tp
            agg["expected"] += n_exp
            agg["got"] += n_got

    skills_summary = {}
    for skill, agg in sorted(by_skill.items()):
        if agg["missing"] == agg["cases"]:
            p = r = f1 = 0.0
        else:
            p, r, f1 = prf(agg["tp"], agg["expected"], agg["got"])
            if agg["missing"]:
                # Missing predictions count as F1=0 toward the skill mean.
                case_f1s = [c["f1"] for c in cases_out if c["skill"] == skill]
                f1 = sum(case_f1s) / agg["cases"] if agg["cases"] else 0.0
        skills_summary[skill] = {
            "cases": agg["cases"],
            "missing_predictions": agg["missing"],
            "expected_claims": agg["expected"],
            "got_claims": agg["got"],
            "tp": agg["tp"],
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "pass": f1 >= THRESHOLD and agg["missing"] == 0,
        }

    overall_tp = sum(s["tp"] for s in skills_summary.values())
    overall_exp = sum(s["expected_claims"] for s in skills_summary.values())
    overall_got = sum(s["got_claims"] for s in skills_summary.values())
    op, ore, of1 = prf(overall_tp, overall_exp, overall_got)
    return {
        "threshold": THRESHOLD,
        "skills": skills_summary,
        "cases": cases_out,
        "overall": {
            "precision": round(op, 4),
            "recall": round(ore, 4),
            "f1": round(of1, 4),
            "pass": all(s["pass"] for s in skills_summary.values()) if skills_summary else False,
        },
    }


def text_report(rep: dict) -> str:
    lines = ["Explorer skill eval scores", f"Threshold: {rep['threshold']:.0%} F1 per skill", ""]
    lines.append(f"{'skill':<28} {'P':>6} {'R':>6} {'F1':>6} {'pass':>5}  cases")
    lines.append("-" * 64)
    for skill, s in rep["skills"].items():
        flag = "yes" if s["pass"] else "no"
        miss = f" ({s['missing_predictions']} missing preds)" if s["missing_predictions"] else ""
        lines.append(
            f"{skill:<28} {s['precision']:6.1%} {s['recall']:6.1%} {s['f1']:6.1%} {flag:>5}  "
            f"{s['cases']}{miss}"
        )
    o = rep["overall"]
    lines.append("-" * 64)
    lines.append(f"{'overall':<28} {o['precision']:6.1%} {o['recall']:6.1%} {o['f1']:6.1%} "
                 f"{'yes' if o['pass'] else 'no':>5}")
    lines.append("")
    for c in rep["cases"]:
        if c["missing_prediction"] or c["f1"] < THRESHOLD:
            tag = "MISSING" if c["missing_prediction"] else f"F1={c['f1']:.1%}"
            lines.append(f"  ! {c['skill']}/{c['id']}: {tag} (exp={c['expected']} got={c['got']} tp={c['tp']})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS)
    ap.add_argument("--skill", help="Score only this skill folder name")
    ap.add_argument("--predictions", type=Path, help="Directory of <case-id>.json prediction files")
    ap.add_argument("--json", dest="json_out", help="Write full score report JSON")
    a = ap.parse_args(argv)
    rep = score_all(a.skills_dir, a.skill, a.predictions)
    print(text_report(rep))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    if not rep["skills"]:
        print("No cases found.", file=sys.stderr)
        return 2
    return 0 if rep["overall"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
