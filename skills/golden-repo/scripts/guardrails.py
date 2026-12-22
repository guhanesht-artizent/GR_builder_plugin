"""Deterministic leakage detectors shared by validate.py (V6) and the write-guard hook.

Detects: secrets/credentials, payment card numbers (Luhn), bank account numbers / IBAN / SSN,
email addresses, and person names where a role belongs. Findings never echo the matched value.
Heuristics are conservative: a miss is possible, a false block is meant to be rare and fixable
by writing a role, `TBD`, or a placeholder.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from grlib import ROLE_FIELD_RE, load_roles, looks_like_role, split_front_matter


@dataclass
class Hit:
    kind: str     # secret | pan | account | iban | ssn | email | person-name
    line: int
    message: str


PLACEHOLDER = re.compile(
    r"^(tbd|todo|none|null|true|false|n/?a|redacted|changeme|your[-_ ]?\w*|example\w*|dummy\w*|xxx+|\*{3,}|\.{3,}|<[^>]*>|\{\{.*\}\}|\$\{.*\}|\$\w+|%\w+%)$",
    re.I,
)

SECRET_ASSIGN = re.compile(
    r"""(?ix)
    \b(?P<key>[\w.-]*(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?key|auth[_-]?token|
        access[_-]?token|client[_-]?secret|private[_-]?key|credential)s?[\w.-]*)
    ["']?\s*[:=]\s*["']?(?P<val>[^\s"'<>,;)\]}]{6,})
    """)

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("bearer token", re.compile(r"\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{24,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("password in URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@<>{}]{3,}@[^\s/]+", re.I)),
]

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
EMAIL_OK_DOMAINS = re.compile(r"(^|\.)(example\.(com|org|net)|localhost|invalid|test)$|noreply|no-reply", re.I)

PAN_RUN = re.compile(r"(?<![0-9A-Za-z])(\d(?:[ -]?\d){12,18})(?![0-9A-Za-z])")
ACCOUNT = re.compile(
    r"(?i)\b(?:account|acct|routing|iban)\b(?:\s*(?:number|no\.?|num|#|id))?\s*[:#=]?\s*[`'\"]?(\d{8,17})\b")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
SSN = re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])")

PERSON_LABEL = re.compile(
    r"(?ix)^\s*(?:[-*>|]\s*)*\**(?P<label>owner|author|approved\ by|reviewed\ by|decided\ by|prepared\ by|"
    r"contact|assignee|sponsor|requested\ by|raised\ by|signed\ by)\**\s*[:|]\s*\**"
    r"(?P<name>[A-Z][a-z]+(?:\ +[A-Z][a-z.]+){1,2})\**\s*\|?\s*$")


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _pan_iin_ok(d: str) -> bool:
    n = len(d)
    if d[0] == "4":
        return n in (13, 16, 19)
    if d[:2] in {"51", "52", "53", "54", "55"} or 2221 <= int(d[:4]) <= 2720:
        return n == 16
    if d[:2] in {"34", "37"}:
        return n == 15
    if d[:4] == "6011" or d[:2] == "65" or d[:3] in {"644", "645", "646", "647", "648", "649"}:
        return n in (16, 19)
    if d[:2] == "35":
        return n in (16, 19)
    if d[:2] in {"30", "36", "38", "39"}:
        return n in (14, 16)
    return False


def iban_ok(raw: str) -> bool:
    s = raw.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in moved)
    return int(num) % 97 == 1


def _is_placeholder(val: str) -> bool:
    v = val.strip("`'\"")
    return bool(PLACEHOLDER.match(v)) or v.startswith(("$", "{", "<", "[", "(")) or len(set(v)) <= 2


def scan_text(text: str, *, path: str = "", roles: set[str] | None = None) -> list[Hit]:
    roles = roles if roles is not None else load_roles()
    hits: list[Hit] = []
    for n, line in enumerate(text.splitlines(), start=1):
        for label, pat in SECRET_PATTERNS:
            if pat.search(line):
                hits.append(Hit("secret", n, f"possible {label}"))
        for m in SECRET_ASSIGN.finditer(line):
            if not _is_placeholder(m.group("val")):
                hits.append(Hit("secret", n, f"possible credential assigned to '{m.group('key')[:40]}'"))
        for m in PAN_RUN.finditer(line):
            digits = re.sub(r"[ -]", "", m.group(1))
            if _pan_iin_ok(digits) and luhn_ok(digits):
                hits.append(Hit("pan", n, "possible payment card number (Luhn-valid)"))
        for m in ACCOUNT.finditer(line):
            hits.append(Hit("account", n, "possible bank account / routing number"))
        for m in IBAN.finditer(line):
            if iban_ok(m.group(0)):
                hits.append(Hit("iban", n, "possible IBAN (checksum-valid)"))
        if SSN.search(line):
            hits.append(Hit("ssn", n, "possible national ID / SSN"))
        for m in EMAIL.finditer(line):
            if not EMAIL_OK_DOMAINS.search(m.group(0).split("@", 1)[1]) and not EMAIL_OK_DOMAINS.search(m.group(0)):
                hits.append(Hit("email", n, "email address (PII); use a role"))
        pm = PERSON_LABEL.match(line)
        if pm and not looks_like_role(pm.group("name"), roles):
            hits.append(Hit("person-name", n, f"person name after '{pm.group('label')}'; use a role"))
    hits.extend(_scan_role_fields(text, roles))
    return hits


def _scan_role_fields(text: str, roles: set[str]) -> list[Hit]:
    """front matter keys ending _role / _roles must hold roles, not person names."""
    fm = split_front_matter(text)
    if not fm.present or not isinstance(fm.data, dict):
        return []
    hits: list[Hit] = []
    for key, val in fm.data.items():
        if not ROLE_FIELD_RE.search(str(key)):
            continue
        values = val if isinstance(val, list) else [val]
        for v in values:
            if isinstance(v, str) and v.strip() and not looks_like_role(v, roles):
                if re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z.]+){1,2}", v.strip()):
                    line = 1
                    for i, ln in enumerate(fm.text.splitlines(), start=2):
                        if re.match(rf"^{re.escape(str(key))}\s*:", ln):
                            line = i
                            break
                    hits.append(Hit("person-name", line, f"'{key}' holds what looks like a person name; use a role"))
    return hits


def summarize(hits: list[Hit]) -> str:
    return "; ".join(f"line {h.line}: {h.message}" for h in hits[:10])
