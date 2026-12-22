"""Detectors shared by V6 and the write guard."""
from __future__ import annotations

import guardrails as g

ROLES = {"Product Owner", "Security Lead", "Golden Repo Steward"}


def kinds(text: str) -> set[str]:
    return {h.kind for h in g.scan_text(text, roles=ROLES)}


def test_secrets_detected():
    assert "secret" in kinds("password: Hunter2Secret!")
    assert "secret" in kinds('api_key = "sk_live_abcdef123456"')
    assert "secret" in kinds("client_secret: 7f3a9c1e2b")
    assert "secret" in kinds("-----BEGIN RSA PRIVATE KEY-----")
    assert "secret" in kinds("AKIAIOSFODNN7EXAMPLE")
    assert "secret" in kinds("Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789")
    assert "secret" in kinds("postgres://app:s3cretpw@db.internal/prod")
    assert "secret" in kinds("token ghp_" + "a" * 36)


def test_placeholders_and_prose_are_not_secrets():
    for ok in ["password: <redacted>", "password: TBD", "api_key: ${API_KEY}", "secret: {{vault}}",
               "The API key is sent in the X-Api-Key header.", "password policy: see policy-index",
               "no passwords, access tokens or raw production data", "password = None", "token: xxxxxxxx"]:
        assert "secret" not in kinds(ok), ok


def test_pan_needs_luhn_and_known_prefix():
    assert "pan" in kinds("card 4111 1111 1111 1111 on file")
    assert "pan" in kinds("5555555555554444")
    assert "pan" in kinds("3782 822463 10005")
    assert "pan" not in kinds("4111 1111 1111 1112")          # fails Luhn
    assert "pan" not in kinds("order 1234567890123456")       # no card prefix
    assert "pan" not in kinds("sha " + "4111111111111111" + "abcdef")  # inside a longer token


def test_account_iban_ssn_email():
    assert "account" in kinds("Account number: 123456789012")
    assert "account" in kinds("routing 021000021")
    assert "iban" in kinds("pay GB82 WEST 1234 5698 7654 32")
    assert "iban" not in kinds("GB82 WEST 1234 5698 7654 33")  # checksum fails
    assert "ssn" in kinds("SSN 123-45-6789")
    assert "email" in kinds("contact jane.doe@bigbank.com")
    assert "email" not in kinds("noreply@kinective.io and a@example.com")


def test_person_names_only_where_a_role_belongs():
    assert "person-name" in kinds("Owner: Jane Smith")
    assert "person-name" in kinds("- **Approved by**: John Q. Public")
    assert "person-name" not in kinds("Owner: Product Owner")
    assert "person-name" not in kinds("Approved by: Security Lead")
    fm = '---\nowner_role: "Jane Smith"\napprover_roles:\n  - "Golden Repo Steward"\n---\n\n# x\n'
    hits = g.scan_text(fm, roles=ROLES)
    assert [h.kind for h in hits] == ["person-name"] and hits[0].line == 2
    ok = '---\nowner_role: "Relationship Manager"\napprover_roles:\n  - "Privacy/Compliance Lead"\n  - "Engineering Leader"\n---\n'
    assert "person-name" not in {h.kind for h in g.scan_text(ok, roles=ROLES)}


def test_hits_never_echo_the_value():
    text = "password: Hunter2Secret!\ncard 4111 1111 1111 1111\nOwner: Jane Smith"
    for h in g.scan_text(text, roles=ROLES):
        assert "Hunter2" not in h.message and "4111" not in h.message and "Jane" not in h.message
    assert "Hunter2" not in g.summarize(g.scan_text(text, roles=ROLES))


def test_luhn_and_iban_helpers():
    assert g.luhn_ok("4111111111111111") and not g.luhn_ok("4111111111111112")
    assert g.iban_ok("GB82WEST12345698765432") and not g.iban_ok("GB82WEST12345698765433")
