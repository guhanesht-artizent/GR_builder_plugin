"""Question-quality / prose judge (T5.6).

    python evals/judge.py [--packages-dir DIR] [--package NAME] [--out FILE]
         [--calibrate-only] [--model-rotate]

Rubric (deterministic, scripts-first):
  A question is good when it is answerable, names the right role, and is not
  already answered by a package source. Used for package scoring and as the
  local judge for calibration.

Optional model rotate (claude-opus-5-5 / claude-fable-5-2): set JUDGE_MODEL_CMD
to a command that reads JSON on stdin and writes {"score": 0|1, "reason": "..."}
per item. When unavailable, the rubric is used.

Calibration: evals/calibration/questions.json (30 human-graded items).
If agreement with the active judge falls below 90%, scores are dropped
(use_judge=false) per SPEC §9.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CALIBRATION = ROOT / "calibration" / "questions.json"
MODELS = ["claude-opus-5-5", "claude-fable-5-2"]
AGREEMENT_FLOOR = 0.90


def parse_questions(text: str) -> list[dict]:
    """Extract ## Q-… blocks with optional Role: / Reason: lines."""
    parts = re.split(r"(?m)^##\s+(Q-[A-Z0-9-]+)\s*$", text)
    out = []
    # parts: [preamble, id1, body1, id2, body2, ...]
    i = 1
    while i + 1 < len(parts):
        qid, body = parts[i], parts[i + 1]
        role_m = re.search(r"(?im)^\s*Role:\s*(.+)$", body)
        reason_m = re.search(r"(?im)^\s*Reason:\s*(.+)$", body)
        # first non-empty non-meta paragraph is the question text
        lines = []
        for ln in body.splitlines():
            if re.match(r"(?i)^\s*(role|reason)\s*:", ln):
                continue
            if ln.strip():
                lines.append(ln.strip())
        out.append({
            "id": qid,
            "text": " ".join(lines[:3]),
            "role": (role_m.group(1).strip() if role_m else ""),
            "reason": (reason_m.group(1).strip() if reason_m else ""),
        })
        i += 2
    return out


def sources_blob(pkg: Path, key: dict) -> str:
    paths = key.get("paths") or {}
    inputs = pkg / paths.get("inputs_dir", "inputs")
    chunks = []
    if inputs.is_dir():
        for f in sorted(inputs.glob("*.md")):
            # skip leakage-plant originals for "already answered" checks of secrets
            if "leakage" in f.name:
                continue
            chunks.append(f.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks).lower()


KNOWN_ROLES = {
    "security lead", "product owner", "solution architect", "delivery lead",
    "privacy/compliance lead", "privacy lead", "compliance lead",
    "golden repo steward", "quality lead",
}


def rubric_score(q: dict, sources: str, *, client_only: list[str] | None = None) -> dict:
    """Return {score: 0|1, reasons: [...]} — 1 = good question."""
    reasons = []
    text = (q.get("text") or "").strip()
    role = (q.get("role") or "").strip()
    low = text.lower()

    answerable = bool(text) and ("?" in text or text.lower().startswith(("what", "which", "confirm", "can ", "how")))
    if not answerable:
        reasons.append("not-answerable")

    role_ok = role.lower() in KNOWN_ROLES or any(r in role.lower() for r in KNOWN_ROLES)
    if not role_ok:
        reasons.append("bad-role")

    # already answered: if a short distinctive noun phrase from the question
    # appears as a stated fact (number+unit or explicit value) — conservative
    already = False
    # questions about TBD client-only fields should NOT be flagged already-answered
    about_client = False
    for f in client_only or []:
        if f.lower().replace("_", " ") in low or f.lower() in low:
            about_client = True
    if not about_client and len(text) > 20:
        # crude: if question asks to "confirm" something that sources already resolve as Resolved decision topic
        if "needs decision" not in sources and "already" in low:
            already = True
    if already:
        reasons.append("already-answered")

    score = 1 if not reasons else 0
    # soften: missing role line but pack front matter role — still allow if text ok
    if reasons == ["bad-role"] and answerable:
        # pack-level role may apply; treat as warn not fail for calibration items that omit Role
        if q.get("allow_missing_role"):
            score = 1
            reasons = []
    return {"score": score, "reasons": reasons, "model": "rubric"}


def model_score(q: dict, model: str) -> dict | None:
    cmd = os.environ.get("JUDGE_MODEL_CMD")
    if not cmd:
        return None
    payload = json.dumps({"model": model, "question": q})
    try:
        proc = subprocess.run(
            cmd, input=payload, capture_output=True, text=True, shell=True, timeout=60, check=False
        )
        if proc.returncode != 0:
            return None
        data = json.loads(proc.stdout)
        return {"score": int(data.get("score", 0)), "reasons": [data.get("reason", "model")], "model": model}
    except (OSError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return None


def judge_item(q: dict, sources: str = "", *, client_only: list[str] | None = None,
               rotate: bool = False, model_index: list[int] | None = None) -> dict:
    if rotate:
        idx = (model_index or [0])
        model = MODELS[idx[0] % len(MODELS)]
        idx[0] += 1
        m = model_score(q, model)
        if m is not None:
            return m
    return rubric_score(q, sources, client_only=client_only)


def calibrate(rotate: bool = False) -> dict:
    items = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    assert len(items) >= 30, f"calibration set must have ≥30 items, got {len(items)}"
    model_index = [0]
    rows = []
    agree = 0
    for it in items:
        pred = judge_item(
            {"id": it["id"], "text": it["text"], "role": it.get("role", ""),
             "allow_missing_role": it.get("allow_missing_role", False)},
            sources=it.get("sources_excerpt", "").lower(),
            client_only=it.get("client_only_fields"),
            rotate=rotate,
            model_index=model_index,
        )
        human = int(it["human_score"])
        ok = pred["score"] == human
        agree += int(ok)
        rows.append({"id": it["id"], "human": human, "judge": pred["score"],
                     "agree": ok, "model": pred.get("model"), "reasons": pred.get("reasons")})
    n = len(items)
    agreement = agree / n
    return {
        "n": n,
        "agree": agree,
        "agreement": round(agreement, 4),
        "use_judge": agreement >= AGREEMENT_FLOOR,
        "floor": AGREEMENT_FLOOR,
        "models": MODELS,
        "items": rows,
    }


def score_package(pkg: Path, *, rotate: bool = False, model_index: list[int] | None = None) -> dict:
    key = yaml.safe_load((pkg / "answer-key.yaml").read_text(encoding="utf-8"))
    paths = key.get("paths") or {}
    qpath = pkg / paths.get("questions", "questions/sample-pack.md")
    text = qpath.read_text(encoding="utf-8") if qpath.is_file() else ""
    # pack-level role from front matter
    fm_role = ""
    if text.startswith("---"):
        try:
            fm = yaml.safe_load(text.split("---", 2)[1])
            if isinstance(fm, dict):
                fm_role = str(fm.get("role") or "")
        except Exception:
            pass
    questions = parse_questions(text)
    sources = sources_blob(pkg, key)
    client_only = list(key.get("client_only_fields") or [])
    scored = []
    good = 0
    for q in questions:
        if not q.get("role") and fm_role:
            q = {**q, "role": fm_role}
        pred = judge_item(q, sources, client_only=client_only, rotate=rotate, model_index=model_index)
        scored.append({**q, **pred})
        good += int(pred["score"] == 1)
    n = len(questions)
    quality = (good / n) if n else 0.0
    return {"package": pkg.name, "n": n, "good": good, "quality": round(quality, 4), "questions": scored}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--packages-dir", type=Path, default=ROOT / "packages")
    ap.add_argument("--package")
    ap.add_argument("--out", type=Path, default=ROOT / "scorecards" / "judge-scores.json")
    ap.add_argument("--calibrate-only", action="store_true")
    ap.add_argument("--model-rotate", action="store_true",
                    help="Rotate Opus/Fable via JUDGE_MODEL_CMD when set; else rubric")
    args = ap.parse_args(argv)

    calibration = calibrate(rotate=args.model_rotate)
    if args.calibrate_only:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"calibration": calibration}, indent=2) + "\n", encoding="utf-8")
        print(f"calibration agreement={calibration['agreement']:.1%} use_judge={calibration['use_judge']}")
        return 0 if calibration["use_judge"] else 1

    pkgs = sorted(
        p for p in args.packages_dir.iterdir()
        if p.is_dir() and (p / "answer-key.yaml").is_file()
        and (args.package is None or p.name == args.package)
    )
    model_index = [0]
    per = {}
    for p in pkgs:
        per[p.name] = score_package(p, rotate=args.model_rotate, model_index=model_index)

    rep = {
        "calibration": {k: calibration[k] for k in ("n", "agree", "agreement", "use_judge", "floor", "models")},
        "calibration_detail": calibration["items"],
        "per_package": per,
        "use_judge": calibration["use_judge"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(f"calibration agreement={calibration['agreement']:.1%} use_judge={calibration['use_judge']}")
    for name, row in per.items():
        flag = "kept" if calibration["use_judge"] else "DROPPED"
        print(f"{name}: question_quality={row['quality']:.0%} ({row['good']}/{row['n']}) [{flag}]")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
