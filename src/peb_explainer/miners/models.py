"""Typed data contracts for read-only passive repository mining."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CommitRecord:
    """Normalized Git commit metadata."""

    sha: str
    parent_count: int
    is_merge: bool
    is_revert: bool
    author_id: str
    authored_at: str
    subject: str
    reviewers: tuple[str, ...]
    adr_refs: tuple[str, ...]


@dataclass(frozen=True)
class FileChangeRecord:
    """Per-file line churn extracted from git log --numstat."""

    commit_sha: str
    file_path: str
    added_lines: int
    deleted_lines: int


@dataclass(frozen=True)
class BlameAuthorSummary:
    """Per-file line ownership summary from git blame."""

    file_path: str
    author_id: str
    line_count: int
    total_lines: int
    ownership_ratio: float


@dataclass(frozen=True)
class SymbolRecord:
    """AST or structural symbol extracted from tracked source/doc files."""

    file_path: str
    symbol_name: str
    symbol_kind: str
    start_line: int
    end_line: int
    loc: int
    cyclomatic_complexity: int
    max_nesting_depth: int
    assertion_count: int
    snippet_sha256: str


@dataclass(frozen=True)
class ImportRecord:
    """Static import edge extracted from Python AST."""

    source_file: str
    target_module: str
    imported_name: str
    line_number: int


@dataclass(frozen=True)
class CodeOwnerRecord:
    """Parsed CODEOWNERS rule."""

    pattern: str
    owners: tuple[str, ...]


@dataclass(frozen=True)
class AdrRecord:
    """Parsed Architecture Decision Record metadata."""

    adr_id: str
    file_path: str
    title: str
    status: str
    referenced_paths: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class ErrorSignatureRecord:
    """Structured error signature mined from JSONL logs after secret redaction."""

    event_id: str
    log_file: str
    timestamp: str
    level: str
    error_type: str
    message: str
    target_file: str | None
    target_line: int | None
    redaction_count: int


@dataclass(frozen=True)
class MiningSummary:
    """Summary returned after an idempotent passive repository mining run."""

    repo_path: Path
    repo_fingerprint: str
    head_sha: str
    db_path: Path
    commits_count: int
    file_changes_count: int
    symbols_count: int
    imports_count: int
    adrs_count: int
    error_signatures_count: int
    redactions_count: int
