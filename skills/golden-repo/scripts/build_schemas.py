"""Generate the JSON Schemas in ../schemas/ from the controlled vocabularies.

Vocabularies are read from the repo template (templates/repo/shared/controlled-vocabularies),
which was derived from the reference sample. Re-run after a vocabulary changes:

    python build_schemas.py            # writes ../schemas/*.schema.json
    python build_schemas.py --check    # exits 1 if the files on disk are stale

No model calls. Deps: PyYAML.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
VOCAB_DIR = SKILL / "templates" / "repo" / "shared" / "controlled-vocabularies"
OUT = SKILL / "schemas"
BASE = "https://golden-repo-builder.local/schemas/"


def vocab(name: str, key: str = "values") -> list[str]:
    data = yaml.safe_load((VOCAB_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    vals = data[key]
    return [v["value"] if isinstance(v, dict) else v for v in vals]


STATUS = vocab("artifact-status")
TYPES = vocab("artifact-types")
CLASSIF = vocab("data-classification")
DECISION_STATUS = vocab("decision-status")
DEPLOY = vocab("deployment-profiles")
PROVENANCE = vocab("provenance")
ROLES = vocab("roles", "golden_repo_roles")

# ---------- shared fragments ----------
DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
DATE_OR_NULL = {"anyOf": [DATE, {"type": "null"}]}
TBD = {"const": "TBD"}
SHA256 = {"type": "string", "pattern": r"^[0-9a-f]{64}$"}
GIT_SHA = {"type": "string", "pattern": r"^[0-9a-f]{40}$"}
STR = {"type": "string", "minLength": 1}
STR_LIST = {"type": "array", "items": STR}
ROLE = {"type": "string", "minLength": 1, "description": "A role, never a person name. Golden-repo roles: " + ", ".join(ROLES)}
REL_PATH = {"type": "string", "pattern": r"^[^/\\][^\\]*$", "description": "Repo-relative path, forward slashes"}

ID = {
    "SRC": r"^SRC-\d{3,}$",
    "CLM": r"^CLM-\d{4,}$",
    "GAP": r"^GAP-\d{3,}$",
    "OI": r"^OI-\d{3,}$",
    "Q": r"^Q-[A-Z]{2,6}-\d{2,}$",
    "C": r"^(C|SC)-\d{3,}$",
    "GR": r"^GR-[A-Z0-9]+(-[A-Z0-9]+)*-\d{3}$",
    "PROD": r"^PROD-[A-Z0-9]+(-[A-Z0-9]+)*-\d{3}$",
    "PRJ": r"^PRJ-[A-Z0-9]+(-[A-Z0-9]+)*-\d{3}$",
}
CITATION = {
    "type": "string",
    "pattern": r"^SRC-\d{3,}:[^#\s][^#]*(#.+)?$",
    "description": "SRC-id:path[#anchor]  (anchor = heading slug, sheet name, or line range Lx-Ly)",
}


def schema(name: str, title: str, body: dict) -> dict:
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + f"{name}.schema.json", "title": title, **body}


def obj(required: list[str], props: dict, additional: bool = True) -> dict:
    return {"type": "object", "required": required, "properties": props, "additionalProperties": additional}


# ---------- manifests (global/00-control-plane/repo-manifest-schema.yaml) ----------
OWNER_ROLE = ROLE
repo_manifest = schema("repo-manifest", "Root manifest (repo-manifest.yaml)", obj(
    ["golden_repo_id", "name", "status", "owner_role", "global_baseline_version", "approved_deployment_profiles",
     "authoritative_principle", "artifact_metadata_schema", "control_catalog_ref", "agent_registry_ref",
     "last_approved_at", "next_review_due"],
    {
        "golden_repo_id": {"type": "string", "pattern": ID["GR"]},
        "name": STR,
        "status": {"enum": STATUS},
        "owner_role": OWNER_ROLE,
        "global_baseline_version": {"type": "string", "pattern": r"^\d{4}\.\d+$|^TBD$"},
        "approved_deployment_profiles": {"anyOf": [TBD, {"type": "array", "minItems": 1, "items": {"enum": DEPLOY}}]},
        "authoritative_principle": {"const": "controlled-artifacts-only"},
        "artifact_metadata_schema": REL_PATH,
        "manifest_schema": REL_PATH,
        "control_catalog_ref": REL_PATH,
        "agent_registry_ref": REL_PATH,
        "default_data_classification": {"enum": CLASSIF},
        "products": {"type": "array", "items": obj(["product_id", "ref"], {"product_id": {"type": "string", "pattern": ID["PROD"]}, "ref": REL_PATH})},
        "projects": {"type": "array", "items": obj(["project_id", "ref"], {"project_id": {"type": "string", "pattern": ID["PRJ"]}, "ref": REL_PATH, "product_ref": REL_PATH})},
        "last_approved_at": DATE_OR_NULL,
        "next_review_due": DATE_OR_NULL,
    }))

product_manifest = schema("product-manifest", "Product manifest (products/<slug>/product-manifest.yaml)", obj(
    ["product_id", "name", "status", "business_owner_role", "technical_owner_role", "data_owner_role", "primary_domains",
     "approved_deployment_profiles", "global_baseline_version", "last_approved_at", "next_review_due"],
    {
        "product_id": {"type": "string", "pattern": ID["PROD"]},
        "name": STR,
        "status": {"enum": STATUS},
        "business_owner_role": ROLE, "technical_owner_role": ROLE, "data_owner_role": ROLE,
        "primary_domains": STR_LIST,
        "approved_deployment_profiles": {"anyOf": [TBD, {"type": "array", "minItems": 1, "items": {"enum": DEPLOY}}]},
        "global_baseline_version": {"type": "string", "pattern": r"^\d{4}\.\d+$|^TBD$"},
        "default_data_classification": {"enum": CLASSIF},
        "source_commit_read": GIT_SHA,
        "projects": {"type": "array", "items": REL_PATH},
        "last_approved_at": DATE_OR_NULL,
        "next_review_due": DATE_OR_NULL,
    }))

project_manifest = schema("project-manifest", "Project manifest (projects/<slug>/project-manifest.yaml)", obj(
    ["project_id", "name", "status", "customer", "product_ref", "global_baseline_ref", "business_owner_role",
     "technical_owner_role", "security_owner_role", "data_owner_role", "delivery_owner_role", "risk_tier",
     "deployment_profile", "applicable_control_profiles", "authoritative_systems", "allowed_agent_actions",
     "approval_required_for", "last_approved_at", "next_review_due"],
    {
        "project_id": {"type": "string", "pattern": ID["PRJ"]},
        "name": STR,
        "status": {"enum": STATUS},
        "customer": STR,
        "product_ref": REL_PATH,
        "global_baseline_ref": REL_PATH,
        "business_owner_role": ROLE, "technical_owner_role": ROLE, "security_owner_role": ROLE,
        "data_owner_role": ROLE, "delivery_owner_role": ROLE,
        "risk_tier": {"enum": ["low", "medium", "high", "TBD"]},
        "deployment_profile": {"enum": DEPLOY},
        "default_data_classification": {"enum": CLASSIF},
        "applicable_control_profiles": {"type": "array", "items": REL_PATH},
        "regulatory_applicability_ref": REL_PATH,
        "open_items_ref": REL_PATH,
        "authoritative_systems": {"type": "object", "additionalProperties": STR},
        "allowed_agent_actions": STR_LIST,
        "approval_required_for": STR_LIST,
        "context_bundles": {"type": "object", "additionalProperties": obj(["approval", "load"], {
            "approval": {"anyOf": [ROLE, {"type": "array", "items": ROLE}]}, "load": {"type": "array", "items": REL_PATH}})},
        "last_approved_at": DATE_OR_NULL,
        "next_review_due": DATE_OR_NULL,
    }))

# ---------- artifact front matter (shared/schemas/artifact-metadata.yaml) ----------
artifact_front_matter = schema("artifact-front-matter",
    "Artifact front matter (Markdown) or metadata: block of a *.meta.yaml sibling", {
    **obj(
        ["id", "title", "artifact_type", "status", "owner_role", "approver_roles", "applies_to",
         "data_classification", "effective_date", "review_due", "supersedes", "source_of_truth", "provenance", "sources"],
        {
            "id": {"type": "string", "pattern": r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)+$"},
            "title": STR,
            "artifact_type": {"enum": TYPES},
            "status": {"enum": STATUS},
            "owner_role": ROLE,
            "approver_roles": {"type": "array", "minItems": 1, "items": ROLE},
            "applies_to": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": r"^(GR|PROD|PRJ)-"}},
            "related_requirements": STR_LIST,
            "related_controls": {"type": "array", "items": {"type": "string", "pattern": r"^CTRL-"}},
            "data_classification": {"enum": CLASSIF},
            "effective_date": DATE_OR_NULL,
            "review_due": DATE_OR_NULL,
            "supersedes": STR_LIST,
            "source_of_truth": {"const": "golden-repo"},
            "provenance": {"enum": PROVENANCE},
            "sources": STR_LIST,
            "source_sha256": SHA256,
            "decision_status": {"enum": DECISION_STATUS},
            "decision_owner": STR, "needed_by": STR,
            "related_epics": STR_LIST, "related_tests": STR_LIST, "related_decisions": STR_LIST,
            "format": STR, "row_count": {"type": "integer", "minimum": 0}, "header_row": STR_LIST,
        }),
    "allOf": [
        {"if": {"properties": {"provenance": {"const": "source-original"}}, "required": ["provenance"]},
         "then": {"required": ["source_sha256"]}},
        {"if": {"properties": {"provenance": {"enum": ["ai-drafted", "converted-from-source", "derived-from-code"]}}, "required": ["provenance"]},
         "then": {"properties": {"sources": {"minItems": 1}}}},
        {"if": {"properties": {"status": {"enum": ["approved", "active"]}}, "required": ["status"]},
         "then": {"properties": {"effective_date": DATE}}},
    ],
})

# ---------- client inputs (SPEC §3) ----------
input_document = schema("input-document", "Client input: document", obj(
    ["source_type", "title", "provided_by_role", "date", "classification", "supersedes"],
    {"source_type": {"const": "document"}, "title": STR, "provided_by_role": ROLE, "date": DATE,
     "classification": {"enum": CLASSIF}, "supersedes": {"anyOf": [{"type": "null"}, {"type": "string", "pattern": ID["SRC"]}]}},
    additional=False))

input_decision = schema("input-decision", "Client input: decision note", obj(
    ["source_type", "date", "decided_by_role", "decision_status", "affects", "classification"],
    {"source_type": {"const": "decision"}, "title": STR, "date": DATE, "decided_by_role": ROLE,
     "decision_status": {"enum": ["Open", "Resolved", "Superseded"]},
     "affects": {"type": "array", "minItems": 1, "items": STR},
     "classification": {"enum": CLASSIF},
     "supersedes": {"anyOf": [{"type": "null"}, {"type": "string", "pattern": ID["SRC"]}]}},
    additional=False))

input_answers = schema("input-answers", "Client input: answers pack", obj(
    ["source_type", "pack", "answered_by_role", "date"],
    {"source_type": {"const": "answers"}, "pack": {"type": "string", "pattern": r"^QP-[A-Z]{2,6}-\d{2,}$"},
     "answered_by_role": ROLE, "date": DATE, "classification": {"enum": CLASSIF}},
    additional=False))

input_reference = schema("input-reference", "Client input: reference snapshot", obj(
    ["source_type", "url", "retrieved", "pinnable"],
    {"source_type": {"const": "reference"}, "title": STR, "url": {"type": "string", "pattern": r"^https?://"},
     "retrieved": DATE, "pinnable": {"const": False}, "classification": {"enum": CLASSIF}},
    additional=False))

# ---------- source register ----------
TABLE = obj(["heading", "id_column", "rows"], {"heading": STR, "id_column": STR, "rows": {"type": "integer", "minimum": 0}}, additional=False)
source_entry = schema("source-entry", "sources.yaml entry", {
    "type": "object",
    "required": ["id", "type"],
    "properties": {
        "id": {"type": "string", "pattern": ID["SRC"]},
        "type": {"enum": ["document", "decision", "answers", "reference", "code-repo"]},
        "stored_at": REL_PATH, "sha256": SHA256, "received": DATE,
        "provided_by_role": ROLE, "classification": {"enum": CLASSIF},
        "lint": {"enum": ["pass", "fail"]},
        "tables": {"type": "array", "items": TABLE},
        "supersedes": {"anyOf": [{"type": "null"}, {"type": "string", "pattern": ID["SRC"]}]},
        "superseded_by": {"anyOf": [{"type": "null"}, {"type": "string", "pattern": ID["SRC"]}]},
        "repo": STR, "commit": GIT_SHA, "file_hashes": REL_PATH,
        "access": {"enum": ["reachable", "unreachable"]},
        "open_item": {"type": "string", "pattern": ID["OI"]},
    },
    "additionalProperties": False,
    "allOf": [
        {"if": {"properties": {"type": {"const": "code-repo"}}},
         "then": {"required": ["repo", "commit", "file_hashes", "access"],
                  "if": {"properties": {"access": {"const": "unreachable"}}}, "then": {"required": ["open_item"]}},
         "else": {"required": ["stored_at", "sha256", "received", "lint"]}},
    ],
})

# ---------- ledger ----------
claim = schema("claim", "ledger/claims.jsonl record", obj(
    ["id", "kind", "text", "tier", "citations"],
    {
        "id": {"type": "string", "pattern": ID["CLM"]},
        "kind": {"enum": ["requirement-claim", "rule-claim", "term-claim", "decision-claim", "system-claim", "nfr-claim", "risk-claim", "control-claim", "data-claim"]},
        "text": STR,
        "tier": {"enum": ["document-says", "decision", "code-verified", "reference"]},
        "citations": {"type": "array", "minItems": 1, "items": {"anyOf": [CITATION, {"type": "string", "pattern": r"^SRC-\d{3,}@[0-9a-f]{40}:.+$"}]}},
        "conflicts_with": {"type": "array", "items": {"type": "string", "pattern": ID["CLM"]}},
        "verdict": {"enum": ["supported", "unsupported", "contradicted"]},
        "code_verdict": {"enum": ["verified", "contradicted", "partly", "not-determinable"]},
        "target": REL_PATH,
    }, additional=False))

gap = schema("gap", "ledger/gaps.jsonl record", obj(
    ["id", "field", "why", "ask_role", "priority", "seen_in_sources", "open_item"],
    {
        "id": {"type": "string", "pattern": ID["GAP"]},
        "field": STR, "why": STR, "ask_role": ROLE,
        "priority": {"enum": ["H", "M", "L"]},
        "seen_in_sources": {"type": "array", "items": {"type": "string", "pattern": ID["SRC"]}},
        "open_item": {"type": "string", "pattern": ID["OI"]},
        "question": {"type": "string", "pattern": ID["Q"]},
        "party": {"enum": ["client", "delivery", "internal"]},
        "subject": {"enum": ["product", "engagement"]},
        "route": {"enum": ["questionnaire", "delivery-actions", "raid"]},
        "group": {"type": "string", "pattern": r"^GRP-\d{3,}$"},
        "answered_by": {"type": "array", "items": {"type": "string", "pattern": ID["CLM"]}},
    }, additional=False))

open_item = schema("open-item", "Open-items register row (00-governance/open-items-register.md)", obj(
    ["id", "item", "why", "accountable_role", "priority", "status"],
    {
        "id": {"type": "string", "pattern": ID["OI"]},
        "item": STR, "why": STR, "accountable_role": ROLE,
        "priority": {"enum": ["H", "M", "L"]},
        "status": {"type": "string", "pattern": r"^(Open|Partly closed|Closed|Resolved)\b"},
        "closed_by": {"type": "array", "items": {"type": "string", "pattern": ID["SRC"]}},
        "gap": {"type": "string", "pattern": ID["GAP"]},
    }, additional=False))

run_report = schema("run-report", "Script run report (validate/readiness/intake output)", obj(
    ["tool", "started", "finished", "exit_code", "summary", "findings"],
    {
        "tool": STR,
        "version": STR,
        "started": {"type": "string", "format": "date-time"},
        "finished": {"type": "string", "format": "date-time"},
        "exit_code": {"type": "integer"},
        "inputs": STR_LIST,
        "summary": obj(["checked", "block", "warn", "pass"], {k: {"type": "integer", "minimum": 0} for k in ["checked", "block", "warn", "pass"]}),
        "findings": {"type": "array", "items": obj(["layer", "severity", "path", "message"], {
            "layer": {"enum": ["V1", "V2", "V3", "V4", "V5", "V6", "V7", "lint", "readiness", "other"]},
            "severity": {"enum": ["block", "warn", "info"]},
            "path": STR, "pointer": {"type": "string"}, "message": STR,
            "known_gap": {"type": "string"},
        })},
    }))

ALL = {
    "repo-manifest": repo_manifest, "project-manifest": project_manifest, "product-manifest": product_manifest,
    "artifact-front-matter": artifact_front_matter,
    "input-document": input_document, "input-decision": input_decision,
    "input-answers": input_answers, "input-reference": input_reference,
    "source-entry": source_entry, "claim": claim, "gap": gap, "open-item": open_item, "run-report": run_report,
}


def render(s: dict) -> str:
    return json.dumps(s, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    OUT.mkdir(exist_ok=True)
    for name, s in ALL.items():
        p = OUT / f"{name}.schema.json"
        text = render(s)
        if check:
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                stale.append(p.name)
        else:
            p.write_text(text, encoding="utf-8")
    if stale:
        print("stale:", ", ".join(stale))
        return 1
    print(("checked " if check else "wrote ") + f"{len(ALL)} schemas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
