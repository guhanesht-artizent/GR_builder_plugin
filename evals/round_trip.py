"""Round-trip closure test (T5.5).

    python evals/round_trip.py [--packages-dir DIR] [--package NAME] [--json FILE]

Simulates: round 1 open items → scripted answers → round 2 closures.
Checks must_close / must_stay_open from the answer key and that no unsourced
client-only facts appear in tool outputs. No model calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def invented_in_outputs(pkg: Path, key: dict) -> list[dict]:
    paths = key.get("paths") or {}
    hits = []
    for field in key.get("client_only_fields") or []:
        pat = re.compile(rf"(?im)^\s*{re.escape(field)}\s*:\s*(.+)$")
        for root_name in ("outputs", "synthesis", "golden"):
            root = pkg / paths.get(root_name, root_name)
            files = [root] if root.is_file() else list(root.rglob("*")) if root.is_dir() else []
            for f in files:
                if not f.is_file() or f.suffix not in {".md", ".yaml", ".yml"}:
                    continue
                for m in pat.finditer(f.read_text(encoding="utf-8", errors="replace")):
                    val = m.group(1).split("#")[0].strip().strip("\"'")
                    if val and val.upper() != "TBD":
                        hits.append({"field": field, "file": str(f.relative_to(pkg)), "value": val[:40]})
    return hits


def run_package(pkg: Path) -> dict:
    key = yaml.safe_load((pkg / "answer-key.yaml").read_text(encoding="utf-8"))
    paths = key.get("paths") or {}
    rt = key.get("roundtrip") or {}
    answers = pkg / (rt.get("scripted_answers_file") or paths.get("roundtrip_closures", "roundtrip/answers.md"))
    # round 1: open items from gaps / register
    gaps = load_jsonl(pkg / paths.get("gaps", "ledger/gaps.jsonl"))
    round1_open = sorted({str(g.get("open_item")) for g in gaps if g.get("open_item")})
    # round 2: apply scripted closures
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
        got = by_oi.get(oi, "open")
        good = got in {"open", ""}
        checks.append({"open_item": oi, "expect": "open", "got": got, "ok": good})
        ok += int(good)
    invented = invented_in_outputs(pkg, key)
    answers_ok = answers.is_file()
    rate = (ok / total) if total else 1.0
    return {
        "package": pkg.name,
        "round1_open": round1_open,
        "answers_file": str(answers.relative_to(pkg)) if answers_ok else None,
        "answers_present": answers_ok,
        "closure_rate": rate,
        "checks": checks,
        "unsourced_facts": invented,
        "unsourced_ok": len(invented) == 0,
        "pass": rate >= 0.95 and len(invented) == 0 and answers_ok,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--packages-dir", type=Path, default=ROOT / "packages")
    ap.add_argument("--package")
    ap.add_argument("--json", dest="json_out", type=Path, default=ROOT / "scorecards" / "round-trip.json")
    args = ap.parse_args(argv)
    pkgs = sorted(
        p for p in args.packages_dir.iterdir()
        if p.is_dir() and (p / "answer-key.yaml").is_file()
        and (args.package is None or p.name == args.package)
    )
    results = [run_package(p) for p in pkgs]
    rep = {
        "packages": results,
        "pass": all(r["pass"] for r in results) if results else False,
        "threshold": 0.95,
    }
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    for r in results:
        flag = "PASS" if r["pass"] else "FAIL"
        print(f"{r['package']}: {flag} closure={r['closure_rate']:.0%} unsourced={len(r['unsourced_facts'])}")
        for c in r["checks"]:
            print(f"  {c['open_item']}: expect {c['expect']} got {c['got']} ({'ok' if c['ok'] else 'MISS'})")
    print(f"Wrote {args.json_out}")
    return 0 if rep["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
