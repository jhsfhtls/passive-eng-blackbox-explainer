# ADR-004: Stateless IP Shield, Pre-Index Secret Redaction & LGPD Anonymization

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
This open-core repository is public, whereas analyzed repositories may contain proprietary business logic, developer emails (PII), or accidental secrets in logs.

## Decision
1. `ClientPathShield` (`POP_T_154`) forbids writing DuckDB snapshots, caches, or client dossiers inside the `passive-eng-blackbox-explainer` repository tree, isolating state in `~/.peb-explainer/`.
2. `SecretRedactor` blocks sensitive/binary files (`.env`, `.pem`, `.key`, credentials) and masks secret tokens and personal emails before DuckDB ingestion.
3. `AuthorAnonymizer` supports `--anonymize-authors` using `HMAC-SHA256(session_salt, email)` for LGPD and labor-privacy compliance.

## Consequences
- Public repo remains 100% stateless and safe from client IP or credential leakage.
