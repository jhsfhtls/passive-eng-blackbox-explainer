"""Integration tests for Phase 01 PassiveRepoMiner and DuckDbStore."""

from __future__ import annotations

import subprocess
from pathlib import Path

import duckdb
import pytest

from peb_explainer.analytics import DuckDbStore
from peb_explainer.miners import PassiveRepoMiner
from peb_explainer.shield import ClientPathShield, ClientPathViolationError
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def _git_status(repo: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_passive_miner_idempotency_redaction_and_parquet_export(tmp_path: Path) -> None:
    target_repo = tmp_path / "target_repo"
    state_root = tmp_path / "peb_state"
    parquet_dir = tmp_path / "parquet_out"
    build_synthetic_git_fixture(target_repo, seed=42)

    assert _git_status(target_repo) == ""

    miner = PassiveRepoMiner(anonymize_authors=True, session_salt="test-salt")
    summary_first = miner.mine(target_repo, state_root=state_root)
    assert _git_status(target_repo) == ""

    store = DuckDbStore(summary_first.db_path, path_shield=miner.path_shield)
    counts_first = store.table_counts()

    summary_second = miner.mine(target_repo, state_root=state_root)
    assert _git_status(target_repo) == ""
    counts_second = store.table_counts()

    assert summary_first.db_path == summary_second.db_path
    assert counts_first == counts_second
    assert counts_first["commits"] == 7
    assert counts_first["adr_decisions"] == 1
    assert counts_first["error_signatures"] == 3
    assert counts_first["codeowners"] == 2
    assert counts_first["symbols"] > 0
    assert counts_first["imports"] >= 2

    with duckdb.connect(str(summary_first.db_path), read_only=True) as conn:
        commit_authors = [r[0] for r in conn.execute("SELECT author_id FROM commits").fetchall()]
        blame_authors = [
            r[0] for r in conn.execute("SELECT author_id FROM file_blame_summary").fetchall()
        ]
        log_msgs = [r[0] for r in conn.execute("SELECT message FROM error_signatures").fetchall()]

    assert all(str(a).startswith("author_") for a in commit_authors)
    assert all(str(a).startswith("author_") for a in blame_authors)
    joined_all = "\n".join([*commit_authors, *blame_authors, *log_msgs])
    for forbidden in ("alice@example.com", "bob@example.com", "ops-leak@example.com", "sk-proj-"):
        assert forbidden not in joined_all

    exported = store.export_parquet(parquet_dir)
    assert len(exported) == 9
    assert all(p.is_file() and p.suffix == ".parquet" for p in exported)


def test_passive_miner_blocks_writes_inside_public_repo(tmp_path: Path) -> None:
    target_repo = tmp_path / "target_repo"
    build_synthetic_git_fixture(target_repo, seed=42)

    shield = ClientPathShield()
    miner = PassiveRepoMiner(path_shield=shield)
    forbidden_db = shield.public_repo_root / "forbidden.duckdb"

    with pytest.raises(ClientPathViolationError):
        miner.mine(target_repo, db_path=forbidden_db)
