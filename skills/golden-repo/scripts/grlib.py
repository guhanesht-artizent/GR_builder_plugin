"""Shared helpers for the golden-repo scripts. Stdlib + PyYAML + jsonschema only. No model calls."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

SKILL = Path(__file__).resolve().parent.parent
SCHEMAS = SKILL / "schemas"
TEMPLATES = SKILL / "templates"
REFERENCES = SKILL / "references"
STRUCTURES = SKILL / "structures"

REGISTER = "sources.yaml"
SKIP_DIRS = {".git", ".vscode", ".venv", "node_modules", "__pycache__"}

SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA64 = re.compile(r"^[0-9a-f]{64}$")
ROLE_FIELD_RE = re.compile(r"_roles?$")


# --------------------------------------------------------------------------- YAML

class _Loader(yaml.SafeLoader):
    """SafeLoader that keeps dates as ISO strings (schemas validate strings)."""


_Loader.add_constructor("tag:yaml.org,2002:timestamp", lambda l, n: l.construct_scalar(n))


def load_yaml(text: str):
    return yaml.load(text, Loader=_Loader)


def dump_yaml(data) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False, width=100)


# --------------------------------------------------------------------------- issues

@dataclass
class Issue:
    path: str
    line: int
    code: str
    message: str
    severity: str = "error"  # error | warn

    def format(self) -> str:
        sev = "" if self.severity == "error" else "warning: "
        return f"{self.path}:{self.line}: {sev}{self.message}"

    def as_dict(self) -> dict:
        return {"path": self.path, "line": self.line, "code": self.code,
                "message": self.message, "severity": self.severity}


# --------------------------------------------------------------------------- files / hashes

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def posix(p: Path | str) -> str:
    return str(p).replace("\\", "/")


def walk_files(root: Path):
    """All files under root, skipping tool/VCS directories, sorted."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            yield Path(dirpath) / fn


def read_text(path: Path) -> tuple[str | None, str | None]:
    """(text, error). Strips a UTF-8 BOM."""
    try:
        raw = path.read_bytes()
    except OSError as e:
        return None, f"cannot read: {e}"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "not valid UTF-8"
    return text.lstrip("\ufeff"), None


# --------------------------------------------------------------------------- front matter

FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)


@dataclass
class FrontMatter:
    data: object | None      # parsed YAML, or None if absent / invalid
    text: str                # raw YAML text
    present: bool
    error: str | None
    body: str
    body_line: int           # 1-based line number where body starts


def split_front_matter(text: str) -> FrontMatter:
    m = FM_RE.match(text)
    if not m:
        return FrontMatter(None, "", False, None, text, 1)
    fm_text = m.group(1)
    body = text[m.end():]
    body_line = text[:m.end()].count("\n") + 1
    try:
        data = load_yaml(fm_text)
        err = None
    except yaml.YAMLError as e:
        data, err = None, f"invalid YAML: {str(e).splitlines()[0] if str(e) else 'parse error'}"
    return FrontMatter(data, fm_text, True, err, body, body_line)


def fm_key_line(fm_text: str, key: str) -> int:
    """1-based file line of a top-level key in the front matter (line 1 is the opening ---)."""
    for i, line in enumerate(fm_text.splitlines(), start=2):
        if re.match(rf"^{re.escape(key)}\s*:", line):
            return i
    return 1


# --------------------------------------------------------------------------- markdown scan

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
SEP_RE = re.compile(r"^\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]*(```|~~~)")


@dataclass
class Heading:
    level: int
    text: str
    line: int


@dataclass
class Table:
    heading: str
    heading_line: int
    line: int                      # header row line
    columns: list[str]
    rows: list[tuple[int, list[str]]]
    sep_ok: bool


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def slugify(heading: str) -> str:
    s = re.sub(r"[`*_~]", "", heading.strip().lower())
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def scan_markdown(body: str, first_line: int = 1) -> tuple[list[Heading], list[Table]]:
    """Headings and tables, ignoring fenced code and HTML comments."""
    headings: list[Heading] = []
    tables: list[Table] = []
    lines = body.splitlines()
    in_fence = False
    in_comment = False
    cur_h, cur_h_line = "", 0
    i = 0
    while i < len(lines):
        raw = lines[i]
        lineno = first_line + i
        s = raw.strip()
        if in_comment:
            if "-->" in s:
                in_comment = False
            i += 1
            continue
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        if s.startswith("<!--"):
            if "-->" not in s:
                in_comment = True
            i += 1
            continue
        m = HEADING_RE.match(raw)
        if m:
            headings.append(Heading(len(m.group(1)), m.group(2).strip(), lineno))
            cur_h, cur_h_line = m.group(2).strip(), lineno
            i += 1
            continue
        if s.startswith("|"):
            start = i
            while i < len(lines) and lines[i].strip().startswith("|"):
                i += 1
            block = lines[start:i]
            cols = split_row(block[0])
            sep_ok = len(block) > 1 and bool(SEP_RE.match(block[1].strip()))
            data = block[2:] if sep_ok else block[1:]
            off = 2 if sep_ok else 1
            rows = [(first_line + start + off + k, split_row(r)) for k, r in enumerate(data)]
            tables.append(Table(cur_h, cur_h_line, first_line + start, cols, rows, sep_ok))
            continue
        i += 1
    return headings, tables


def section_text(body: str, heading: str, level: int = 2) -> str | None:
    """Text under a heading (up to the next heading of the same or higher level); None if absent."""
    lines = body.splitlines()
    for idx, ln in enumerate(lines):
        m = HEADING_RE.match(ln)
        if m and len(m.group(1)) == level and m.group(2).strip().lower() == heading.lower():
            out = []
            for nxt in lines[idx + 1:]:
                m2 = HEADING_RE.match(nxt)
                if m2 and len(m2.group(1)) <= level:
                    break
                out.append(nxt)
            return "\n".join(out)
    return None


def md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


# --------------------------------------------------------------------------- repo layout

def find_repo_root(path: Path) -> Path | None:
    p = path.resolve()
    for cand in [p, *p.parents]:
        if cand.is_dir() and (cand / "repo-manifest.yaml").is_file():
            return cand
    return None


def project_dirs(root: Path) -> list[Path]:
    base = root / "projects"
    return sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []


def product_dirs(root: Path) -> list[Path]:
    base = root / "products"
    return sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []


# --------------------------------------------------------------------------- structure (slots)

_structure_cache: dict[str, dict] = {}


def structure_file(root: Path) -> Path:
    """The structure a GR uses: .gr/structure.yaml, else gr-profile.yaml `structure:`, else standard."""
    own = root / ".gr" / "structure.yaml"
    if own.is_file():
        return own
    prof = root / "gr-profile.yaml"
    if prof.is_file():
        data = load_yaml(prof.read_text(encoding="utf-8"))
        sid = data.get("structure") if isinstance(data, dict) else None
        if isinstance(sid, str) and (STRUCTURES / sid / "structure.yaml").is_file():
            return STRUCTURES / sid / "structure.yaml"
    return STRUCTURES / "standard" / "structure.yaml"


def read_structure(f: Path, _seen: tuple = ()) -> dict:
    """A structure file with `extends:` resolved.

    extends: <packaged id>      start from that structure
    drop_slots: [name, ...]     remove inherited slots
    control / slots             merged key by key over the base (a slot given here replaces the base's)
    other keys                  replace the base's value
    """
    data = load_yaml(f.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{f}: a structure must be a mapping")
    base_id = data.get("extends")
    if base_id:
        base_file = STRUCTURES / str(base_id) / "structure.yaml"
        if not base_file.is_file() or str(base_id) in _seen:
            raise ValueError(f"{f}: cannot extend {base_id!r}")
        base = read_structure(base_file, _seen + (str(base_id),))
        merged = {**base, **{k: v for k, v in data.items() if k not in ("control", "slots", "drop_slots", "extends")}}
        merged["control"] = {**(base.get("control") or {}), **(data.get("control") or {})}
        slots = {**(base.get("slots") or {}), **(data.get("slots") or {})}
        for name in data.get("drop_slots") or []:
            slots.pop(name, None)
        merged["slots"] = slots
        if isinstance(merged.get("required"), list):
            merged["required"] = [n for n in merged["required"] if n in slots or n in merged["control"]]
        merged["id"] = data.get("id", base.get("id"))
        data = merged
    if not isinstance(data.get("control"), dict):
        raise ValueError(f"{f}: a structure needs a `control:` mapping")
    return data


def load_structure(root: Path) -> dict:
    f = structure_file(Path(root))
    key = f"{f.resolve()}:{f.stat().st_mtime_ns}"
    if key not in _structure_cache:
        _structure_cache[key] = read_structure(f)
    return _structure_cache[key]


def _entry(root: Path, name: str) -> dict:
    st = load_structure(root)
    raw = st["control"].get(name)
    if raw is None:
        raw = (st.get("slots") or {}).get(name)
    if raw is None:
        return {}
    if isinstance(raw, str):
        return {"paths": [raw]}
    out = dict(raw)
    if "path" in out:
        out["paths"] = [out.pop("path")]
    return out


def slot_info(root: Path, name: str) -> dict:
    """The slot's entry ({paths, heading, fact, purpose, ...}); {} when the structure has no such slot."""
    return _entry(root, name)


def slot_patterns(root: Path, name: str, **vars: str | None) -> list[str]:
    """Repo-relative path patterns for a slot; a missing variable becomes `*`."""
    out = []
    for p in _entry(root, name).get("paths") or []:
        out.append(re.sub(r"\{(\w+)\}", lambda m: vars.get(m.group(1)) or "*", p))
    return out


def slot_paths(root: Path, name: str, **vars: str | None) -> list[Path]:
    """Paths of a slot. Patterns with `*` are globbed (existing paths only); others are returned as is."""
    out: list[Path] = []
    for pat in slot_patterns(root, name, **vars):
        if "*" in pat:
            out += sorted(root.glob(pat))
        else:
            out.append(root / pat)
    return out


def required_patterns(root: Path) -> list[str] | None:
    """Repo-relative patterns of required pages; None means "every file of the template tree" (standard)."""
    st = load_structure(root)
    if st.get("required", "template") == "template":
        return None
    names = list(st.get("required") or [])
    names += [n for n, e in (st.get("slots") or {}).items() if isinstance(e, dict) and e.get("required")]
    return [p for n in dict.fromkeys(names) for p in slot_patterns(root, n)]


def declared_patterns(root: Path) -> list[str]:
    """Patterns of every slot and control path, for the undeclared-page check."""
    st = load_structure(root)
    names = list(st.get("control") or {}) + list(st.get("slots") or {})
    return [p for n in names for p in slot_patterns(root, n)]


def id_scheme(root: Path) -> dict[str, str]:
    """Item ID prefixes a structure declares ({} = no check)."""
    data = load_structure(root).get("id_scheme")
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def fact_patterns(root: Path, field: str, **vars: str | None) -> list[str]:
    """Path patterns of every slot that holds the client-only fact `field`."""
    slots = load_structure(root).get("slots") or {}
    return [p for name, e in slots.items() if isinstance(e, dict) and e.get("fact") == field
            for p in slot_patterns(root, name, **vars)]


def slot_path(root: Path, name: str, **vars: str | None) -> Path:
    """The single path of a slot with all variables given (control slots)."""
    paths = [p for p in slot_patterns(root, name, **vars)]
    if len(paths) != 1 or "*" in paths[0]:
        raise ValueError(f"slot {name!r} does not resolve to one path with {vars}")
    return root / paths[0]


def source_dir(root: Path, project: str | None = None, product: str | None = None) -> Path:
    if project and product:
        raise ValueError("give --project or --product, not both")
    if product:
        return slot_path(root, "product_source_documents", product=product)
    projects = project_dirs(root)
    if project is None:
        if len(projects) != 1:
            raise ValueError(f"{len(projects)} projects in repo: say which with --project (or use --product)")
        project = projects[0].name
    return slot_path(root, "source_documents", project=project)


def _owner_of(root: Path | None, sdir: Path) -> tuple[Path, str, str] | None:
    """(root, 'project'|'product', slug) for a source-documents dir, found via the structure's control slots."""
    for base in [root] if root else list(sdir.parents):
        for slot, var in (("source_documents", "project"), ("product_source_documents", "product")):
            try:
                pats = slot_patterns(base, slot)
            except (OSError, ValueError):
                continue
            for pat in pats:
                rx = "^" + re.escape(pat).replace(r"\*", "([^/]+)") + "$"
                try:
                    rel = sdir.relative_to(base).as_posix()
                except ValueError:
                    continue
                m = re.match(rx, rel)
                if m:
                    return base, var, m.group(1)
    return None


def archive_dir(sdir: Path, root: Path | None = None) -> Path:
    """Where superseded originals go: the project's archive slot, or <source-documents>/archive for products."""
    own = _owner_of(root, sdir)
    if own and own[1] == "project":
        return slot_path(own[0], "archive", project=own[2])
    return sdir / "archive"


def index_file_for(root: Path, sdir: Path) -> tuple[Path, str]:
    """(file, heading) of the evidence index that lists originals stored in sdir."""
    own = _owner_of(root, sdir)
    if own is None:
        raise ValueError(f"{sdir} is not a source-documents folder of this structure")
    slot = "product_evidence_index" if own[1] == "product" else "evidence_index"
    info = slot_info(root, slot)
    return slot_path(root, slot, **{own[1]: own[2]}), info.get("heading", "Source documents")


# --------------------------------------------------------------------------- register (sources.yaml)

_source_validator: Draft202012Validator | None = None


def source_validator() -> Draft202012Validator:
    global _source_validator
    if _source_validator is None:
        schema = json.loads((SCHEMAS / "source-entry.schema.json").read_text(encoding="utf-8"))
        _source_validator = Draft202012Validator(schema)
    return _source_validator


def source_entry_errors(entry: dict) -> list[str]:
    out = []
    for e in sorted(source_validator().iter_errors(entry), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in e.path) or "(entry)"
        out.append(f"{where}: {e.message[:160]}")
    return out


def load_register(root: Path) -> list[dict]:
    p = root / REGISTER
    if not p.is_file():
        return []
    data = load_yaml(p.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def save_register(root: Path, entries: list[dict]) -> None:
    for e in entries:
        errs = source_entry_errors(e)
        if errs:
            raise ValueError(f"refusing to write invalid register entry {e.get('id')}: {errs[0]}")
    header = "# Source register. Written by intake.py and pin.py only; never edited by hand or by clients.\n"
    (root / REGISTER).write_text(header + dump_yaml(entries), encoding="utf-8", newline="\n")


def next_id(prefix: str, existing: list[str], width: int) -> str:
    nums = [int(m.group(1)) for x in existing if (m := re.match(rf"^{re.escape(prefix)}-(\d+)$", x))]
    return f"{prefix}-{(max(nums) + 1 if nums else 1):0{width}d}"


# --------------------------------------------------------------------------- open items

OI_RE = re.compile(r"^OI-\d{3,}$")


def open_items_file(root: Path, project: str) -> Path:
    return slot_path(root, "open_items", project=project)


def register_files(root: Path) -> list[Path]:
    return [f for d in project_dirs(root) if (f := open_items_file(root, d.name)).is_file()]


def read_open_items(root: Path) -> list[dict]:
    """Rows of every project open-items register: {id, item, why, role, priority, status, file, text}."""
    out = []
    for f in register_files(root):
        text, _ = read_text(f)
        if text is None:
            continue
        fm = split_front_matter(text)
        _, tables = scan_markdown(fm.body, fm.body_line)
        for t in tables:
            cols = [c.lower() for c in t.columns]
            if not cols or cols[0] != "id":
                continue
            for line, cells in t.rows:
                if cells and OI_RE.match(cells[0]):
                    row = dict(zip(cols, cells))
                    out.append({"id": cells[0], "item": row.get("item", ""), "why": row.get("why it matters", ""),
                                "role": row.get("accountable role", ""), "priority": row.get("priority", ""),
                                "status": row.get("status", ""), "file": f, "line": line,
                                "text": " | ".join(cells)})
    return out


def ensure_table(text: str, heading: str, columns: list[str], level: int = 2) -> str:
    """Make sure `## heading` exists and holds a table with these columns (replaces a lone TBD)."""
    head = "| " + " | ".join(columns) + " |\n| " + " | ".join("---" for _ in columns) + " |\n"
    lines = text.split("\n")
    for idx, ln in enumerate(lines):
        m = HEADING_RE.match(ln)
        if m and len(m.group(1)) == level and m.group(2).strip().lower() == heading.lower():
            j = idx + 1
            while j < len(lines) and not HEADING_RE.match(lines[j]):
                if lines[j].strip().startswith("|"):
                    return text
                j += 1
            k = idx + 1
            while k < j and lines[k].strip() != "TBD":
                k += 1
            if k < j:
                lines[k:k + 1] = head.rstrip("\n").split("\n")
            else:
                lines[idx + 1:idx + 1] = [""] + head.rstrip("\n").split("\n")
            return "\n".join(lines)
    if not text.endswith("\n"):
        text += "\n"
    return text + f"\n{'#' * level} {heading}\n\n" + head


def append_table_row(text: str, heading: str, cells: list[object], level: int = 2) -> str:
    """Append a row to the first table under `heading`."""
    lines = text.split("\n")
    start = None
    for idx, ln in enumerate(lines):
        m = HEADING_RE.match(ln)
        if m and len(m.group(1)) == level and m.group(2).strip().lower() == heading.lower():
            start = idx
            break
    if start is None:
        raise ValueError(f"heading not found: {heading}")
    last = None
    seen_table = False
    for j in range(start + 1, len(lines)):
        if HEADING_RE.match(lines[j]):
            break
        if lines[j].strip().startswith("|"):
            seen_table = True
            last = j
        elif seen_table:
            break
    if last is None:
        raise ValueError(f"no table under heading: {heading}")
    lines.insert(last + 1, "| " + " | ".join(md_cell(c) for c in cells) + " |")
    return "\n".join(lines)


def add_open_item(register_file: Path, item: str, why: str, role: str, priority: str) -> str:
    """Append an Open row to a project open-items register; returns the new OI id."""
    text = register_file.read_text(encoding="utf-8")
    ids = [m.group(1) for m in re.finditer(r"^\|\s*(OI-\d+)\s*\|", text, re.M)]
    oid = next_id("OI", ids, 3)
    text = append_table_row(text, "Register", [oid, item, why, role, priority, "Open"])
    register_file.write_text(text, encoding="utf-8", newline="\n")
    return oid


def add_index_row(file: Path, heading: str, columns: list[str], cells: list[object]) -> None:
    text = file.read_text(encoding="utf-8") if file.is_file() else ""
    text = ensure_table(text, heading, columns)
    text = append_table_row(text, heading, cells)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- client-only fields

def load_client_only() -> list[dict]:
    text = (REFERENCES / "client-knowledge.md").read_text(encoding="utf-8")
    m = re.search(r"```yaml\s*\n(client_only_fields:.*?)```", text, re.S)
    if not m:
        return []
    return load_yaml(m.group(1)).get("client_only_fields", [])


# --------------------------------------------------------------------------- roles

DEFAULT_ROLES = [
    "Golden Repo Steward", "Product Owner", "Solution Architect", "Delivery Lead", "Security Lead",
    "Privacy/Compliance Lead", "Data Owner / Steward", "Quality Lead", "Agent Owner", "Operations Owner",
]
ROLE_WORDS = {
    "lead", "leader", "owner", "steward", "architect", "manager", "officer", "engineer", "analyst", "sponsor",
    "administrator", "admin", "director", "head", "team", "committee", "board", "approver", "reviewer",
    "counsel", "council", "office", "group", "department", "developer", "tester", "designer", "scientist",
    "specialist", "consultant", "coordinator", "champion", "executive", "authority", "function", "pod",
    "legal", "compliance", "security", "privacy", "finance", "operations",
}


def load_roles(root: Path | None = None) -> set[str]:
    roles = set(DEFAULT_ROLES)
    if root is not None:
        f = root / "shared" / "controlled-vocabularies" / "roles.yaml"
        if f.is_file():
            try:
                data = load_yaml(f.read_text(encoding="utf-8"))
                roles |= set((data or {}).get("golden_repo_roles", []))
            except yaml.YAMLError:
                pass
    return roles


def looks_like_role(value: str, roles: set[str]) -> bool:
    v = value.strip()
    if v in roles or v.lower() in {r.lower() for r in roles}:
        return True
    if v.upper() == "TBD":
        return True
    return any(w.lower().strip("/,()") in ROLE_WORDS for w in re.split(r"[\s/]+", v))


# --------------------------------------------------------------------------- git

def _git_env() -> dict:
    env = dict(os.environ)
    env.update({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "echo"})
    return env


def git(args: list[str], cwd: Path | None = None, timeout: int = 60, input: bytes | None = None):
    return subprocess.run(["git", "-c", "credential.helper=", *args], cwd=cwd, env=_git_env(),
                          capture_output=True, timeout=timeout, input=input)


def git_available() -> bool:
    try:
        return git(["--version"], timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def normalize_remote(url: str) -> str:
    if re.match(r"^[a-z][a-z0-9+.-]*://", url) or url.startswith("git@") or Path(url).exists():
        return url
    return "https://" + url


def repo_reachable(url: str, timeout: int = 15) -> bool:
    """True if `url` is a local git directory or answers `git ls-remote`."""
    p = Path(url)
    if p.exists():
        return (p / ".git").exists() or (p / "HEAD").exists()
    try:
        r = git(["ls-remote", "--exit-code", "-q", normalize_remote(url)], timeout=timeout)
        return r.returncode in (0, 2)  # 2 = reachable but no matching refs
    except (OSError, subprocess.SubprocessError):
        return False


def today() -> str:
    return dt.date.today().isoformat()


# --------------------------------------------------------------------------- stubs

AWAITING_BANNER_RE = re.compile(r"^\s*(?:>\s*)?\**\s*awaiting source\b", re.I | re.M)


def is_stub(fm: "FrontMatter") -> bool:
    """A stub: `provenance: stub`, or a banner line that starts "Awaiting source" (a placeholder that
    names the missing source). Prose that only mentions the phrase does not count."""
    if isinstance(fm.data, dict) and fm.data.get("provenance") == "stub":
        return True
    return bool(AWAITING_BANNER_RE.search(fm.body))
