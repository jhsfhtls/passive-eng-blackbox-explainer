"""Unit tests for ClientPathShield, SecretRedactor, and AuthorAnonymizer."""

from __future__ import annotations

from pathlib import Path

import pytest

from peb_explainer.shield import (
    AuthorAnonymizer,
    ClientPathShield,
    ClientPathViolationError,
    SecretRedactor,
    SensitiveFileBlockedError,
)


def test_client_path_shield_blocks_public_repo_writes(tmp_path: Path) -> None:
    public_root = tmp_path / "public-repo"
    public_root.mkdir()
    shield = ClientPathShield(public_repo_root=public_root)

    with pytest.raises(ClientPathViolationError):
        shield.validate_output_path(public_root / "snapshot.duckdb")

    with pytest.raises(ClientPathViolationError):
        shield.validate_output_path(public_root / "nested" / "report.md")


def test_client_path_shield_blocks_traversal_and_resolves_snapshot(tmp_path: Path) -> None:
    public_root = tmp_path / "public-repo"
    state_root = tmp_path / "peb-state"
    target_repo = tmp_path / "client-repo"
    public_root.mkdir()
    state_root.mkdir()
    target_repo.mkdir()

    shield = ClientPathShield(public_repo_root=public_root)

    with pytest.raises(ClientPathViolationError):
        shield.validate_output_path(state_root / ".." / "escape.duckdb", allowed_root=state_root)

    with pytest.raises(ClientPathViolationError):
        shield.validate_output_path(Path("../unbounded/out.duckdb"))

    fp_one = shield.repo_fingerprint(target_repo)
    fp_two = shield.repo_fingerprint(target_repo)
    assert fp_one == fp_two
    assert len(fp_one) == 16

    snap_dir = shield.snapshot_dir_for(target_repo, state_root=state_root)
    assert snap_dir == state_root.resolve() / fp_one


def test_client_path_shield_default_state_dir_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    public_root = tmp_path / "public-repo"
    custom_state = tmp_path / "custom-peb-state"
    public_root.mkdir()
    monkeypatch.setenv("PEB_STATE_DIR", str(custom_state))

    shield = ClientPathShield(public_repo_root=public_root)
    assert shield.default_state_dir() == custom_state.resolve()


def test_secret_redactor_blocks_sensitive_files_and_masks_tokens() -> None:
    redactor = SecretRedactor()

    for blocked in (".env", ".env.local", "config/id_rsa", "certs/dev.pem", "logo.png"):
        assert redactor.is_blocked_path(blocked) is True
        with pytest.raises(SensitiveFileBlockedError):
            redactor.assert_allowed_path(blocked)

    assert redactor.is_blocked_path("src/billing/tax_engine.py") is False
    redactor.assert_allowed_path("src/billing/tax_engine.py")

    raw = (
        "token=sk-proj-SYNTHETIC9876543210ABCDEF "
        "google=AIzaSySyntheticKey1234567890123 "
        "gh=gho_SyntheticToken1234567890123456 "
        "aws=AKIAIOSFODNN7EXAMPLE "
        "owner=alice@example.com"
    )
    sanitized, count = redactor.redact_text(raw)
    assert count >= 5
    assert "sk-proj-" not in sanitized
    assert "AIzaSy" not in sanitized
    assert "gho_" not in sanitized
    assert "AKIAIOSFODNN7EXAMPLE" not in sanitized
    assert "alice@example.com" not in sanitized
    assert "[REDACTED_SECRET]" in sanitized
    assert "[REDACTED_EMAIL]" in sanitized


def test_author_anonymizer_is_deterministic_and_case_insensitive() -> None:
    anon_a = AuthorAnonymizer(session_salt="fixed-salt-42")
    anon_b = AuthorAnonymizer(session_salt="fixed-salt-42")
    anon_other = AuthorAnonymizer(session_salt="different-salt-99")

    p1 = anon_a.anonymize("Alice@Example.com ")
    p2 = anon_b.anonymize("alice@example.com")
    p3 = anon_other.anonymize("alice@example.com")

    assert p1.startswith("author_")
    assert len(p1) == len("author_") + 16
    assert p1 == p2
    assert p1 != p3
    assert anon_a.anonymize_optional(None) is None
    assert anon_a.anonymize_optional("   ") is None
    assert anon_a.anonymize_optional("alice@example.com") == p1

    with pytest.raises(ValueError):
        AuthorAnonymizer(session_salt="")
    with pytest.raises(ValueError):
        anon_a.anonymize("   ")
