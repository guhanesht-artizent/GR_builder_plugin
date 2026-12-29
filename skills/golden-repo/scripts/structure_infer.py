"""Propose a GR structure from a client's existing documentation folder (phase 5, "bring your own").

    python structure_infer.py --from CLIENT_DIR [--out structure.proposed.yaml] [--id client-v1]

Deterministic, no model calls. It reads:
  1. the folder tree: files that differ only by one trailing name token across a folder become one slot
     with a `{module}` variable (`architecture/api-ahj.md`, `api-premises.md` -> `architecture/api-{module}.md`);
  2. any README table whose first column is a file pattern (`business/{module}.md` | Use for ...) — these win;
  3. ID prefixes: a README table of `PREFIX | meaning` rows, plus `PREFIX-...` IDs in table first columns;
  4. front matter: optional unless most pages have it.
Every guess the reviewer should check is marked with a `# review:` comment. A person accepts the proposal by
copying it to `.gr/structure.yaml` (or `scaffold.py --structure FILE`).
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grlib  # noqa: E402

PATTERN_CELL_RE = re.compile(r"^`?([\w./-]*\{(\w+)\}[\w./-]*)`?$")
PREFIX_CELL_RE = re.compile(r"^`?([A-Z][A-Z0-9]{1,11})`?$")
ITEM_ID_RE = re.compile(r"^`?([A-Z][A-Z0-9]{1,11})-[A-Z0-9]")
KIND_WORDS = [  # (words in path or purpose, claim kinds)
    (("rule",), ["rule-claim"]),
    (("api", "endpoint", "contract", "frontend", "component", "architecture"), ["system-claim"]),
    (("data", "dictionary", "table", "column", "schema"), ["data-claim", "term-claim"]),
    (("test", "security", "quality", "acceptance"), ["control-claim", "nfr-claim"]),
    (("workflow", "flow", "step"), ["requirement-claim"]),
    (("glossary", "term"), ["term-claim"]),
    (("decision", "adr"), ["decision-claim"]),
]
DEFAULT_CONTROL = {
    "open_items": ".gr/{project}/open-items-register.md",
    "source_documents": ".gr/{project}/source-documents",
    "product_source_documents": ".gr/products/{product}/source-documents",
    "archive": ".gr/{project}/archive",
    "evidence_index": {"path": ".gr/{project}/evidence-index.md", "heading": "1. Source documents → golden-repo artifacts"},
    "product_evidence_index": {"path": ".gr/products/{product}/evidence.md", "heading": "Source documents"},
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "pages"


def _kinds(text: str) -> list[str]:
    low = text.lower()
    out: list[str] = []
    for words, kinds in KIND_WORDS:
        if any(w in low for w in words):
            out += [k for k in kinds if k not in out]
    return out or ["requirement-claim"]


def scan(src: Path) -> dict:
    files = sorted(p for p in src.rglob("*.md") if not any(part.startswith(".") for part in p.relative_to(src).parts))
    rels = [p.relative_to(src).as_posix() for p in files]
    readme_patterns: dict[str, str] = {}
    prefixes: dict[str, str] = {}
    seen_prefixes: Counter = Counter()
    with_fm = 0
    for p, rel in zip(files, rels):
        text, _ = grlib.read_text(p)
        if not text:
            continue
        if grlib.split_front_matter(text).present:
            with_fm += 1
        _, tables = grlib.scan_markdown(text)
        for t in tables:
            for _, cells in t.rows:
                if not cells:
                    continue
                first = cells[0].strip()
                pm = PATTERN_CELL_RE.match(first)
                if pm and p.name.lower() == "readme.md":
                    readme_patterns[pm.group(1)] = cells[1].strip() if len(cells) > 1 else ""
                    continue
                xm = PREFIX_CELL_RE.match(first)
                if xm and p.name.lower() == "readme.md" and len(cells) > 1 and not cells[1].strip().startswith("`"):
                    prefixes.setdefault(xm.group(1), cells[1].strip())
                im = ITEM_ID_RE.match(first)
                if im:
                    seen_prefixes[im.group(1)] += 1
    return {"rels": rels, "readme_patterns": readme_patterns, "prefixes": prefixes,
            "seen_prefixes": seen_prefixes, "with_fm": with_fm}


def module_values(rels: list[str]) -> list[str]:
    """Trailing name parts (1-3 hyphen tokens) shared by files in two or more folders; the longest wins
    (`workflows-service-provider` and `service-provider` give `service-provider`, not `provider`)."""
    where: dict[str, set[str]] = defaultdict(set)
    stems = []
    for rel in rels:
        folder, _, name = rel.rpartition("/")
        stem = name[:-3]
        if stem.lower() == "readme":
            continue
        toks = stem.split("-")
        stems.append(stem)
        for k in range(1, min(3, len(toks)) + 1):
            where["-".join(toks[-k:])].add(folder)
    shared = {v for v, folders in where.items() if len(folders) >= 2}
    out = set()
    for stem in stems:
        hits = [v for v in shared if stem == v or stem.endswith("-" + v)]
        if hits:
            out.add(max(hits, key=len))
    return sorted(out)


def _module_of(stem: str, modules: list[str]) -> str | None:
    hits = [m for m in modules if stem == m or stem.endswith("-" + m)]
    return max(hits, key=len) if hits else None


def infer(src: Path, sid: str) -> tuple[dict, list[str]]:
    info = scan(src)
    rels, notes = info["rels"], []
    modules = module_values(rels)
    slots: dict[str, dict] = {}
    covered: set[str] = set()

    def add(pattern: str, purpose: str, source: str) -> None:
        folder, _, name = pattern.rpartition("/")
        stem = name[:-3].replace("{module}", "").strip("-") or folder.split("/")[-1] or "pages"
        name_ = _slug(f"{folder.split('/')[-1]}-{stem}" if stem != folder.split("/")[-1] else stem)
        rx = "^" + re.escape(pattern).replace(r"\{module\}", "(" + "|".join(map(re.escape, modules or ["x"])) + ")") + "$"
        hits = [r for r in rels if re.match(rx, r)]
        covered.update(hits)
        slots[name_] = {"paths": [pattern], "kinds": _kinds(pattern + " " + purpose), "required": bool(hits)}
        if purpose:
            slots[name_]["purpose_text"] = purpose
        if source == "tree":
            notes.append(f"slot {name_}: pattern {pattern} inferred from file names; check it")

    for pattern, purpose in info["readme_patterns"].items():
        add(pattern, purpose, "readme")
    for rel in rels:
        if rel in covered:
            continue
        folder, _, name = rel.rpartition("/")
        stem = name[:-3]
        tok = _module_of(stem, modules)
        if tok:
            pattern = f"{folder + '/' if folder else ''}{stem[: -len(tok)]}{{module}}.md"
            add(pattern, "", "tree")
        else:
            slot = "overview" if rel.lower() == "readme.md" else _slug(rel[:-3].replace("/", "-"))
            slots[slot] = {"paths": [rel], "kinds": _kinds(rel), "required": True}
            covered.add(rel)
    roots = sorted({r.split("/")[0] for r in rels})
    scheme = dict(info["prefixes"])
    for pre, n in info["seen_prefixes"].items():
        if pre not in scheme and n >= 2:
            scheme[pre] = "seen in tables"
            notes.append(f"id_scheme {pre}: seen {n} times in tables but not described in a README; check it")
    st = {
        "id": sid,
        "version": 1,
        "inferred_from": src.as_posix(),
        "create": "on-content",
        "regulated_default": "unknown",
        "front_matter": "required" if info["with_fm"] > len(rels) / 2 else "optional",
        "content_roots": roots,
        "repeat": {"module": modules},
        "id_scheme": scheme,
        "required": [n for n, e in slots.items() if e.pop("required")],
        "control": DEFAULT_CONTROL,
        "slots": slots,
    }
    if not modules:
        notes.append("no repeated module found; every page is its own slot")
    return st, notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="src", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path("structure.proposed.yaml"))
    ap.add_argument("--id", default=None)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if not args.src.is_dir():
        print(f"structure_infer: {args.src} is not a folder", file=sys.stderr)
        return 1
    st, notes = infer(args.src, args.id or _slug(args.src.name) + "-v1")
    head = ("# Proposed GR structure, inferred by structure_infer.py. Review, then copy to .gr/structure.yaml.\n"
            + "".join(f"# review: {n}\n" for n in notes))
    args.out.write_text(head + grlib.dump_yaml(st), encoding="utf-8", newline="\n")
    print(f"{len(st['slots'])} slots, modules {st['repeat']['module']}, {len(st['id_scheme'])} ID prefixes, "
          f"front matter {st['front_matter']}; {len(notes)} items to review; wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
