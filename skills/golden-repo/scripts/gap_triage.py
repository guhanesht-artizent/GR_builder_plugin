"""Gap triage: who a gap belongs to, whether a source already answers it, and which gaps are one question.

Used by gaps.py after merging. Deterministic, stdlib + PyYAML only.

  party    client | delivery | internal   whose answer closes the gap
  subject  product | engagement           about the product, or about running the engagement
  route    questionnaire | delivery-actions | raid
  answered_by  CLM ids of decided/closed claims that look like they already answer the gap
  group    GRP-nnn shared by gaps that cite the same open item or the same source row

Per-client vocabulary comes from an optional `gr-profile.yaml` at the repo root:

    client: Brycer
    regulated: unknown          # unknown | true | false
    delivery_org: Artizent
    delivery_people: [Saeb]     # names that appear in owner columns; never written to GR files
    engagement_terms: [sprint demo, onboarding, licence, kickoff]
    template_stubs: internal       # empty template pages go to the delivery team, not the client (client = old)
    engagement_sources: [SRC-010]   # e.g. the RAID log: gaps cited only from these are about the engagement
    product_terms: [hotfix, defect, metric, formula, ahj, inspection]   # ...unless they name the product
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import grlib

PROFILE_NAME = "gr-profile.yaml"
DEFAULT_ENGAGEMENT_TERMS = [
    "onboarding", "kickoff", "kick-off", "licence", "license", "seat", "invoice", "sow", "statement of work",
    "training session", "demo", "workshop", "access request", "install the tool", "tool install", "pilot",
    "engagement", "status report", "meeting", "timesheet",
]
INTERNAL_MARKERS = ["internal", "our team", "delivery team", "artizent"]
ANCHOR_RE = re.compile(r"^(SRC-\d{3,})(?:@[0-9a-f]{40})?:([^#]+)#([^/]+)/(\S+)$")
DECIDED_RE = re.compile(r"\b(Closed|Decided|Validated|Resolved|Agreed|Approved|Done)\b")
WORD_RE = re.compile(r"[a-z][a-z0-9]{2,}")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "not", "has", "have", "which", "what",
    "who", "when", "how", "does", "should", "would", "could", "source", "sources", "client", "gap", "open",
    "still", "confirm", "need", "needs", "only", "can", "set", "any", "per", "via", "into", "out", "its",
    "their", "there", "been", "being", "will", "all", "each", "one", "two", "more", "than", "also", "use",
    "used", "uses", "say", "says", "said", "added", "linked", "raid", "action", "actions",
    # status / scheduling words carry no subject: two rows that are both "due TBC" answer nothing
    "due", "date", "dates", "tbc", "tbd", "status", "closed", "decided", "validated", "resolved", "agreed",
    "approved", "done", "progress", "next", "step", "yet", "stated", "listed", "decision", "decisions",
    "brycer", "artizent", "confirmed", "confirmation", "owner", "raised", "row", "item", "items",
}


def load_profile(repo: Path) -> dict:
    text, _ = grlib.read_text(repo / PROFILE_NAME)
    data = grlib.load_yaml(text) if text else None
    p = data if isinstance(data, dict) else {}
    # no profile at all keeps the original behaviour (every compliance field is asked)
    reg = (str(p.get("regulated", "unknown")) if text
           else str(grlib.load_structure(repo).get("regulated_default", "true"))).lower()
    return {
        "client": p.get("client") or "",
        "regulated": reg if reg in ("true", "false") else "unknown",
        "delivery_org": p.get("delivery_org") or "",
        "delivery_people": [str(x) for x in p.get("delivery_people") or []],
        "client_people": [str(x) for x in p.get("client_people") or []],
        "engagement_terms": [str(x).lower() for x in p.get("engagement_terms") or []] + DEFAULT_ENGAGEMENT_TERMS,
        # empty template pages: "internal" (builder fills them from sources) once a profile exists
        "template_stubs": (str(p.get("template_stubs", "internal")) if text else "client"),
        "engagement_sources": [str(x) for x in p.get("engagement_sources") or []],
        "product_terms": [str(x).lower() for x in p.get("product_terms") or []],
        "conflicts": p.get("conflicts") if isinstance(p.get("conflicts"), dict) else {},
    }


def _has_name(text: str, names: list[str]) -> bool:
    return any(n and re.search(rf"\b{re.escape(n)}\b", text, re.I) for n in names)


class RowIndex:
    """Owner cell of a cited table row: citation `SRC:path#table-slug/ROWID` → Owner value."""

    def __init__(self, repo: Path):
        self.repo = repo
        self._cache: dict[str, dict[tuple[str, str], str]] = {}

    def _load(self, rel: str) -> dict[tuple[str, str], str]:
        if rel in self._cache:
            return self._cache[rel]
        out: dict[tuple[str, str], str] = {}
        text, _ = grlib.read_text(self.repo / rel)
        if text:
            _, tables = grlib.scan_markdown(text)
            seen: dict[str, int] = {}
            for t in tables:
                base = grlib.slugify(t.heading)
                n = seen.get(base, 0) + 1
                seen[base] = n
                slugs = {base, f"{base}-table-{n}", f"{base}-{n}"}
                cols = [c.strip().lower() for c in t.columns]
                if "owner" not in cols:
                    continue
                oi = cols.index("owner")
                for _, cells in t.rows:
                    if not cells or oi >= len(cells):
                        continue
                    for s in slugs:
                        out[(s, cells[0].strip())] = cells[oi].strip()
        self._cache[rel] = out
        return out

    def owner(self, citation: str) -> str | None:
        m = ANCHOR_RE.match(citation.strip())
        if not m:
            return None
        return self._load(m.group(2)).get((m.group(3), m.group(4)))


def classify(gap: dict, citations: list[str], profile: dict, rows: RowIndex) -> dict:
    """party / subject / route for one gap. Explorer-supplied values win."""
    why = gap.get("why", "")
    party = gap.get("party")
    if party not in ("client", "delivery", "internal"):
        party = None
        delivery = profile["delivery_people"] + ([profile["delivery_org"]] if profile["delivery_org"] else [])
        for c in citations:
            owner = rows.owner(c)
            if not owner:
                continue
            if _has_name(owner, delivery):
                party = "delivery"
            elif _has_name(owner, profile["client_people"]) or (profile["client"] and _has_name(owner, [profile["client"]])):
                party = "client"
            if party:
                break
        if party is None and _has_name(why, delivery) and re.search(r"\b(owner|owned|assigned|raised by|added by)\b", why, re.I):
            party = "delivery"
        party = party or "client"
    subject = gap.get("subject")
    if subject not in ("product", "engagement"):
        low = why.lower() + " " + gap.get("field", "").lower()
        srcs = {c.split("@")[0].split(":")[0] for c in citations}
        from_engagement_log = bool(srcs) and srcs <= set(profile["engagement_sources"])
        if any(t in low for t in profile["product_terms"]):
            subject = "product"
        elif from_engagement_log or any(t in low for t in profile["engagement_terms"]):
            subject = "engagement"
        else:
            subject = "product"
    if party == "client" and subject == "product":
        route = "questionnaire"
    elif party == "client":
        route = "raid"
    else:
        route = "delivery-actions"
    return {"party": party, "subject": subject, "route": route}


def _tokens(text: str) -> set[str]:
    return {w for w in WORD_RE.findall(text.lower()) if w not in STOP}


def load_decided_claims(repo: Path) -> list[tuple[str, set[str]]]:
    """(CLM id, tokens) for decision claims and claims whose text says Closed/Decided/Validated."""
    out = []
    f = repo / "ledger" / "claims.jsonl"
    if not f.is_file():
        return out
    for ln in f.read_text(encoding="utf-8").splitlines():
        try:
            c = json.loads(ln)
        except json.JSONDecodeError:
            continue
        text = c.get("text", "")
        if c.get("kind") == "decision-claim" or DECIDED_RE.search(text):
            if c.get("verdict") == "contradicted":
                continue
            out.append((c.get("id", ""), _tokens(text)))
    return out


def answered_by(gap: dict, claims: list[tuple[str, set[str]]], min_overlap: int = 3, ratio: float = 0.6,
                limit: int = 3) -> list[str]:
    """Claims sharing at least `min_overlap` tokens and `ratio` of the gap's own field+why tokens."""
    gt = _tokens(gap.get("field", "").replace("-", " ") + " " + gap.get("why", ""))
    if len(gt) < 2:
        return []
    scored = []
    for cid, ct in claims:
        n = len(gt & ct)
        if n >= min_overlap and n / len(gt) >= ratio:
            scored.append((n, cid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [cid for _, cid in scored[:limit]]


def group_gaps(gaps: list[dict]) -> None:
    """Union-find over shared open items and shared cited rows; sets g['group'] on groups of 2+."""
    parent = list(range(len(gaps)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first: dict[str, int] = {}
    for i, g in enumerate(gaps):
        keys = [f"oi:{oi}" for oi in g.get("open_items") or []]
        keys += [f"row:{c.split('@')[0].split(':')[0]}#{c.split('#', 1)[1]}" for c in g.get("_citations") or [] if "#" in c]
        for k in keys:
            if k in first:
                parent[find(i)] = find(first[k])
            else:
                first[k] = i
    roots: dict[int, list[int]] = {}
    for i in range(len(gaps)):
        roots.setdefault(find(i), []).append(i)
    n = 0
    for members in sorted((m for m in roots.values() if len(m) > 1), key=lambda m: m[0]):
        n += 1
        for i in members:
            gaps[i]["group"] = f"GRP-{n:03d}"


def triage(repo: Path, gaps: list[dict]) -> dict:
    """Annotate gaps in place. Returns counts by route."""
    profile = load_profile(repo)
    rows = RowIndex(repo)
    claims = load_decided_claims(repo)
    counts: dict[str, int] = {}
    for g in gaps:
        g.update(classify(g, g.get("_citations") or [], profile, rows))
        hits = answered_by(g, claims)
        if hits:
            g["answered_by"] = hits
        counts[g["route"]] = counts.get(g["route"], 0) + 1
    group_gaps(gaps)
    return counts


# --------------------------------------------------------------------------- RC1: what the GR's consumers need

# Each need is covered when any claim matches its pattern. A build agent cannot start without these, whatever
# the client's industry, so they are asked even when no source raises them.
CONSUMER_NEEDS = [
    ("target-repos", "which repositories and front end new work goes into",
     r"\b(repo(?:sitor(?:y|ies))?|front ?end|backend|codebase)\b.{0,80}\b(targets?|new work|is not a source|goes into|build in)\b"
     r"|\b(targets?|new work)\b.{0,80}\b(repo|front ?end|backend|react|angular|blazor|c#|java)\b", "Solution Architect", "H"),
    ("coding-standards", "coding standards and style rules", r"\b(coding|code) (standard|style|convention|guideline)s?\b|\blint(ing|er)? rules?\b",
     "Solution Architect", "H"),
    ("branch-and-merge", "branching, merge request and review rules",
     r"\b(merge request|pull request|branch(ing)? (strategy|model|naming)|code review|definition of done|\bDoD\b)", "Delivery Lead", "H"),
    ("story-exemplar", "an example of a good story or spec", r"\b(acceptance criteria|story template|example (story|spec)|user story format|gherkin)\b",
     "Product Owner", "M"),
    ("test-tooling", "test frameworks and where tests live", r"\b(unit test|test framework|xunit|nunit|jest|playwright|robot framework|cypress|selenium|test suite)\b",
     "Quality Lead", "M"),
    ("off-limits", "areas agents must not change", r"\b(do not (change|touch|modify)|off[- ]limits|must not (change|modify)|read[- ]only|frozen)\b",
     "Solution Architect", "M"),
]


def consumer_need_gaps(repo: Path) -> list[dict]:
    f = repo / "ledger" / "claims.jsonl"
    texts = []
    if f.is_file():
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                texts.append(json.loads(ln).get("text", ""))
            except json.JSONDecodeError:
                continue
    if not texts:
        return []
    out = []
    for key, what, pattern, role, prio in CONSUMER_NEEDS:
        rx = re.compile(pattern, re.I)
        if not any(rx.search(t) for t in texts):
            out.append({"field": f"consumer-need:{key}", "ask_role": role, "priority": prio, "open_items": [],
                        "seen_in": "", "why": f"no source says {what}; build agents need it before the first story"})
    return out


# --------------------------------------------------------------------------- RC1: regulated-only fields

REGULATED_FIELDS = {f["field"] for f in grlib.load_client_only() if f.get("applies_when") == "regulated"}


def apply_regulated(gaps: list[dict], profile: dict) -> list[dict]:
    """regulated: false drops compliance gaps; unknown collapses them into one applicability gap."""
    reg = [g for g in gaps if g["field"] in REGULATED_FIELDS]
    if not reg or profile["regulated"] == "true":
        return gaps
    rest = [g for g in gaps if g["field"] not in REGULATED_FIELDS]
    if profile["regulated"] == "false":
        return rest
    keep = dict(reg[0])
    keep.update({
        "field": "compliance-applicability",
        "why": "whether any regulation or compliance regime applies is not known; "
               f"{len(reg)} compliance fields ({', '.join(sorted(g['field'] for g in reg))}) wait on this answer",
        "ask_role": "Privacy/Compliance Lead", "priority": "H",
        "open_items": [oi for g in reg for oi in g.get("open_items") or []][:1],
        "seen_in_sources": sorted({s for g in reg for s in g.get("seen_in_sources") or []}),
    })
    return rest + [keep]


# --------------------------------------------------------------------------- RC9: version lineage

def superseded_sources(repo: Path) -> set[str]:
    text, _ = grlib.read_text(repo / "sources.yaml")
    data = grlib.load_yaml(text) if text else None
    out = set()
    for s in data or []:
        if isinstance(s, dict):
            sup = s.get("supersedes")
            for x in (sup if isinstance(sup, list) else [sup]):
                if isinstance(x, str) and x.startswith("SRC-"):
                    out.add(x)
    return out


def drop_superseded(gaps: list[dict], superseded: set[str]) -> list[dict]:
    """Drop gaps seen only in sources a newer version replaces."""
    if not superseded:
        return gaps
    return [g for g in gaps if not g.get("seen_in_sources") or not set(g["seen_in_sources"]) <= superseded]
