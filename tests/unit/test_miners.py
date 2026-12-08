"""Unit tests for read-only miners (Git, AST, ADR, CODEOWNERS, JSONL logs)."""

from __future__ import annotations

from pathlib import Path

import pytest

from peb_explainer.miners import (
    AdrDocMiner,
    AstComplexityMiner,
    GitCommandNotAllowedError,
    JsonlErrorLogMiner,
    run_readonly_git,
)
from peb_explainer.shield import AuthorAnonymizer, SecretRedactor
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def test_run_readonly_git_rejects_mutating_subcommands(tmp_path: Path) -> None:
    for disallowed in ("commit", "push", "reset", "checkout", "merge"):
        with pytest.raises(GitCommandNotAllowedError):
            run_readonly_git(tmp_path, [disallowed])

    with pytest.raises(GitCommandNotAllowedError):
        run_readonly_git(tmp_path, [])


def test_ast_complexity_miner_extracts_symbols_imports_and_assertions(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    manifest = build_synthetic_git_fixture(repo, seed=42)
    miner = AstComplexityMiner()

    tax_symbols, _ = miner.mine_file(repo, manifest.silo_file)
    compute_tax = next(s for s in tax_symbols if s.symbol_name == "compute_tax_cents")
    assert compute_tax.cyclomatic_complexity >= 6
    assert compute_tax.max_nesting_depth >= 3
    assert compute_tax.assertion_count == 0
    assert len(compute_tax.snippet_sha256) == 64

    test_symbols, _ = miner.mine_file(repo, "tests/test_ledger.py")
    assert sum(s.assertion_count for s in test_symbols) >= 4

    _, invoice_imports = miner.mine_file(repo, "src/billing/invoice_service.py")
    assert any(imp.target_module == "src.billing.tax_engine" for imp in invoice_imports)

    imp_symbols, _ = miner.mine_file(repo, manifest.instant_legacy_file)
    assert len(imp_symbols) >= 12


def test_adr_and_jsonl_miners_parse_and_redact(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    manifest = build_synthetic_git_fixture(repo, seed=42)
    redactor = SecretRedactor()
    anonymizer = AuthorAnonymizer(session_salt="unit-salt")

    adr_miner = AdrDocMiner()
    adrs, _ = adr_miner.mine_adrs(repo, [manifest.adr_file], redactor=redactor)
    assert len(adrs) == 1
    assert adrs[0].adr_id == "ADR-001"
    assert "src/billing/tax_engine.py" in adrs[0].referenced_paths

    codeowners = adr_miner.mine_codeowners(repo, ["CODEOWNERS"], anonymizer=anonymizer)
    assert len(codeowners) == 2
    assert all(owner.startswith("author_") for co in codeowners for owner in co.owners)

    log_miner = JsonlErrorLogMiner()
    events, redactions = log_miner.mine_logs(repo, [manifest.error_log_file], redactor=redactor)
    assert len(events) == 3
    assert redactions >= 2
    joined_messages = "\n".join(e.message for e in events)
    assert "sk-proj-SYNTHETIC" not in joined_messages
    assert "ops-leak@example.com" not in joined_messages
    assert "[REDACTED_SECRET]" in joined_messages
    assert "[REDACTED_EMAIL]" in joined_messages
