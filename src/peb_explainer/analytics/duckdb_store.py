"""Columnar DuckDB snapshot store with idempotent ingestion and Parquet export."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import duckdb

from peb_explainer.shield import ClientPathShield

if TYPE_CHECKING:
    from peb_explainer.miners.models import (
        AdrRecord,
        BlameAuthorSummary,
        CodeOwnerRecord,
        CommitRecord,
        ErrorSignatureRecord,
        FileChangeRecord,
        ImportRecord,
        SymbolRecord,
    )

_TABLES: tuple[str, ...] = (
    "mining_runs",
    "commits",
    "file_changes",
    "file_blame_summary",
    "symbols",
    "imports",
    "codeowners",
    "adr_decisions",
    "error_signatures",
)

_SCHEMA_SQL: tuple[str, ...] = (
    "CREATE TABLE IF NOT EXISTS mining_runs (repo_fingerprint VARCHAR NOT NULL, "
    "head_sha VARCHAR NOT NULL, mined_at VARCHAR NOT NULL, commits_count INTEGER NOT NULL, "
    "symbols_count INTEGER NOT NULL, redactions_count INTEGER NOT NULL, "
    "PRIMARY KEY (repo_fingerprint, head_sha))",
    "CREATE TABLE IF NOT EXISTS commits (sha VARCHAR PRIMARY KEY, parent_count INTEGER NOT NULL, "
    "is_merge BOOLEAN NOT NULL, is_revert BOOLEAN NOT NULL, author_id VARCHAR NOT NULL, "
    "authored_at VARCHAR NOT NULL, subject VARCHAR NOT NULL, reviewers_json VARCHAR NOT NULL, "
    "adr_refs_json VARCHAR NOT NULL)",
    "CREATE TABLE IF NOT EXISTS file_changes (commit_sha VARCHAR NOT NULL, "
    "file_path VARCHAR NOT NULL, added_lines INTEGER NOT NULL, deleted_lines INTEGER NOT NULL, "
    "PRIMARY KEY (commit_sha, file_path))",
    "CREATE TABLE IF NOT EXISTS file_blame_summary (file_path VARCHAR NOT NULL, "
    "author_id VARCHAR NOT NULL, line_count INTEGER NOT NULL, total_lines INTEGER NOT NULL, "
    "ownership_ratio DOUBLE NOT NULL, PRIMARY KEY (file_path, author_id))",
    "CREATE TABLE IF NOT EXISTS symbols (file_path VARCHAR NOT NULL, "
    "symbol_name VARCHAR NOT NULL, start_line INTEGER NOT NULL, symbol_kind VARCHAR NOT NULL, "
    "end_line INTEGER NOT NULL, loc INTEGER NOT NULL, cyclomatic_complexity INTEGER NOT NULL, "
    "max_nesting_depth INTEGER NOT NULL, assertion_count INTEGER NOT NULL, "
    "snippet_sha256 VARCHAR NOT NULL, PRIMARY KEY (file_path, symbol_name, start_line))",
    "CREATE TABLE IF NOT EXISTS imports (source_file VARCHAR NOT NULL, "
    "target_module VARCHAR NOT NULL, imported_name VARCHAR NOT NULL, "
    "line_number INTEGER NOT NULL, "
    "PRIMARY KEY (source_file, target_module, imported_name, line_number))",
    "CREATE TABLE IF NOT EXISTS codeowners (pattern VARCHAR PRIMARY KEY, "
    "owners_json VARCHAR NOT NULL)",
    "CREATE TABLE IF NOT EXISTS adr_decisions (adr_id VARCHAR PRIMARY KEY, "
    "file_path VARCHAR NOT NULL, title VARCHAR NOT NULL, status VARCHAR NOT NULL, "
    "referenced_paths_json VARCHAR NOT NULL, summary VARCHAR NOT NULL)",
    "CREATE TABLE IF NOT EXISTS error_signatures (event_id VARCHAR PRIMARY KEY, "
    "log_file VARCHAR NOT NULL, timestamp VARCHAR NOT NULL, level VARCHAR NOT NULL, "
    "error_type VARCHAR NOT NULL, message VARCHAR NOT NULL, target_file VARCHAR, "
    "target_line INTEGER, redaction_count INTEGER NOT NULL)",
)


def _upsert(conn: duckdb.DuckDBPyConnection, sql: str, rows: Iterable[tuple[Any, ...]]) -> None:
    row_list = list(rows)
    if row_list:
        conn.executemany(sql, row_list)


def _replace_all(
    conn: duckdb.DuckDBPyConnection, table: str, sql: str, rows: Iterable[tuple[Any, ...]]
) -> None:
    conn.execute(f"DELETE FROM {table}")
    _upsert(conn, sql, rows)


class DuckDbStore:
    """Manages isolated DuckDB snapshots under ~/.peb-explainer/."""

    def __init__(self, db_path: Path, *, path_shield: ClientPathShield | None = None) -> None:
        self.path_shield = path_shield or ClientPathShield()
        self.db_path = self.path_shield.validate_output_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path), read_only=read_only)

    def init_schema(self) -> None:
        """Create versioned analytical tables if they do not exist."""
        with self._connect() as conn:
            for ddl in _SCHEMA_SQL:
                conn.execute(ddl)

    def persist_snapshot(
        self,
        *,
        repo_fingerprint: str,
        head_sha: str,
        commits: Sequence[CommitRecord],
        file_changes: Sequence[FileChangeRecord],
        blame_summaries: Sequence[BlameAuthorSummary],
        symbols: Sequence[SymbolRecord],
        imports: Sequence[ImportRecord],
        codeowners: Sequence[CodeOwnerRecord],
        adrs: Sequence[AdrRecord],
        error_signatures: Sequence[ErrorSignatureRecord],
        redactions_count: int,
    ) -> None:
        """Persist mined snapshot idempotently inside a single DuckDB transaction."""
        mined_at = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN TRANSACTION")
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO mining_runs VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        repo_fingerprint,
                        head_sha,
                        mined_at,
                        len(commits),
                        len(symbols),
                        redactions_count,
                    ],
                )
                _upsert(
                    conn,
                    "INSERT OR REPLACE INTO commits VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        (
                            c.sha, c.parent_count, c.is_merge, c.is_revert, c.author_id,
                            c.authored_at, c.subject,
                            json.dumps(list(c.reviewers)), json.dumps(list(c.adr_refs)),
                        )
                        for c in commits
                    ),
                )
                _upsert(
                    conn,
                    "INSERT OR REPLACE INTO file_changes VALUES (?, ?, ?, ?)",
                    (
                        (fc.commit_sha, fc.file_path, fc.added_lines, fc.deleted_lines)
                        for fc in file_changes
                    ),
                )
                _upsert(
                    conn,
                    "INSERT OR REPLACE INTO adr_decisions VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        (a.adr_id, a.file_path, a.title, a.status,
                         json.dumps(list(a.referenced_paths)), a.summary)
                        for a in adrs
                    ),
                )
                _upsert(
                    conn,
                    "INSERT OR REPLACE INTO error_signatures VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        (e.event_id, e.log_file, e.timestamp, e.level, e.error_type,
                         e.message, e.target_file, e.target_line, e.redaction_count)
                        for e in error_signatures
                    ),
                )
                _replace_all(
                    conn,
                    "file_blame_summary",
                    "INSERT INTO file_blame_summary VALUES (?, ?, ?, ?, ?)",
                    (
                        (b.file_path, b.author_id, b.line_count, b.total_lines, b.ownership_ratio)
                        for b in blame_summaries
                    ),
                )
                _replace_all(
                    conn,
                    "symbols",
                    "INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        (s.file_path, s.symbol_name, s.start_line, s.symbol_kind, s.end_line,
                         s.loc, s.cyclomatic_complexity, s.max_nesting_depth,
                         s.assertion_count, s.snippet_sha256)
                        for s in symbols
                    ),
                )
                _replace_all(
                    conn,
                    "imports",
                    "INSERT INTO imports VALUES (?, ?, ?, ?)",
                    (
                        (im.source_file, im.target_module, im.imported_name, im.line_number)
                        for im in imports
                    ),
                )
                _replace_all(
                    conn,
                    "codeowners",
                    "INSERT INTO codeowners VALUES (?, ?)",
                    ((co.pattern, json.dumps(list(co.owners))) for co in codeowners),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def table_counts(self) -> dict[str, int]:
        """Return exact row counts for every analytical table."""
        counts: dict[str, int] = {}
        with self._connect(read_only=True) as conn:
            for table_name in _TABLES:
                row = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
                counts[table_name] = int(row[0]) if row is not None else 0
        return counts

    def export_parquet(self, output_dir: Path) -> list[Path]:
        """Export all DuckDB tables as Parquet files to a shield-validated directory."""
        validated_dir = self.path_shield.validate_output_path(output_dir)
        validated_dir.mkdir(parents=True, exist_ok=True)
        exported: list[Path] = []
        with self._connect(read_only=True) as conn:
            for table_name in _TABLES:
                target = self.path_shield.validate_output_path(
                    validated_dir / f"{table_name}.parquet", allowed_root=validated_dir
                )
                posix = target.as_posix().replace("'", "''")
                conn.execute(f"COPY {table_name} TO '{posix}' (FORMAT PARQUET)")
                exported.append(target)
        return exported
