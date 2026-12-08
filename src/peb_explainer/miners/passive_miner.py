"""Orchestrator for read-only passive repository mining into DuckDB."""

from __future__ import annotations

from pathlib import Path

from peb_explainer.analytics.duckdb_store import DuckDbStore
from peb_explainer.miners.adr_docs import AdrDocMiner
from peb_explainer.miners.ast_complexity import AstComplexityMiner
from peb_explainer.miners.git_history import GitHistoryMiner
from peb_explainer.miners.jsonl_logs import JsonlErrorLogMiner
from peb_explainer.miners.models import ImportRecord, MiningSummary, SymbolRecord
from peb_explainer.shield import AuthorAnonymizer, ClientPathShield, SecretRedactor


class PassiveRepoMiner:
    """Coordinates read-only Git, AST, ADR, and JSONL miners into an isolated DuckDB store."""

    def __init__(
        self,
        *,
        path_shield: ClientPathShield | None = None,
        redactor: SecretRedactor | None = None,
        anonymizer: AuthorAnonymizer | None = None,
        anonymize_authors: bool = False,
        session_salt: str | None = None,
    ) -> None:
        self.path_shield = path_shield or ClientPathShield()
        self.redactor = redactor or SecretRedactor()
        if anonymizer is not None:
            self.anonymizer: AuthorAnonymizer | None = anonymizer
        elif anonymize_authors:
            self.anonymizer = AuthorAnonymizer(session_salt=session_salt)
        else:
            self.anonymizer = None

        self.git_miner = GitHistoryMiner()
        self.ast_miner = AstComplexityMiner()
        self.adr_miner = AdrDocMiner()
        self.log_miner = JsonlErrorLogMiner()

    def mine(
        self,
        repo_path: Path,
        *,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> MiningSummary:
        """Mine a Git repository read-only and persist snapshot into isolated DuckDB."""
        resolved_repo = repo_path.expanduser().resolve()
        self.git_miner.verify_repo(resolved_repo)
        head_sha = self.git_miner.head_sha(resolved_repo)
        fingerprint = self.path_shield.repo_fingerprint(resolved_repo)

        target_db = (
            self.path_shield.validate_output_path(db_path)
            if db_path is not None
            else (
                self.path_shield.snapshot_dir_for(resolved_repo, state_root=state_root)
                / "analytics.duckdb"
            )
        )

        tracked = self.git_miner.list_tracked_files(resolved_repo)
        allowed_files = [path for path in tracked if not self.redactor.is_blocked_path(path)]

        commits, file_changes, commit_redactions = self.git_miner.mine_commits(
            resolved_repo, redactor=self.redactor, anonymizer=self.anonymizer
        )
        python_files = [path for path in allowed_files if path.endswith(".py")]
        blame_summaries = self.git_miner.mine_blame(
            resolved_repo, python_files, anonymizer=self.anonymizer
        )

        symbols: list[SymbolRecord] = []
        imports: list[ImportRecord] = []
        for rel_path in allowed_files:
            file_symbols, file_imports = self.ast_miner.mine_file(resolved_repo, rel_path)
            symbols.extend(file_symbols)
            imports.extend(file_imports)

        adrs, adr_redactions = self.adr_miner.mine_adrs(
            resolved_repo, allowed_files, redactor=self.redactor
        )
        codeowners = self.adr_miner.mine_codeowners(
            resolved_repo, allowed_files, anonymizer=self.anonymizer
        )
        error_signatures, log_redactions = self.log_miner.mine_logs(
            resolved_repo, allowed_files, redactor=self.redactor
        )
        total_redactions = commit_redactions + adr_redactions + log_redactions

        store = DuckDbStore(target_db, path_shield=self.path_shield)
        store.persist_snapshot(
            repo_fingerprint=fingerprint, head_sha=head_sha, commits=commits,
            file_changes=file_changes, blame_summaries=blame_summaries, symbols=symbols,
            imports=imports, codeowners=codeowners, adrs=adrs,
            error_signatures=error_signatures, redactions_count=total_redactions,
        )

        return MiningSummary(
            repo_path=resolved_repo, repo_fingerprint=fingerprint, head_sha=head_sha,
            db_path=store.db_path, commits_count=len(commits),
            file_changes_count=len(file_changes), symbols_count=len(symbols),
            imports_count=len(imports), adrs_count=len(adrs),
            error_signatures_count=len(error_signatures), redactions_count=total_redactions,
        )
