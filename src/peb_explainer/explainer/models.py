"""Typed data contracts for lineage resolution, claims, and verified citations."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CodeCitation:
    """Physically verifiable pointer to an exact file span and commit SHA."""

    path: str
    start_line: int
    end_line: int
    commit_sha: str
    snippet_sha256: str

    def pointer(self) -> str:
        """Render canonical pointer string [path:Lstart-Lend @ short_sha]."""
        return f"[{self.path}:L{self.start_line}-L{self.end_line} @ {self.commit_sha[:8]}]"


@dataclass(frozen=True)
class Claim:
    """Grounded explanation statement backed by one or more CodeCitations."""

    statement_pt_br: str
    citations: tuple[CodeCitation, ...]
    category: str = "behavior"


@dataclass(frozen=True)
class LineageSymbol:
    """Symbol metadata resolved from DuckDB for a target module."""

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
class LineageCommit:
    """Commit touching the resolved target module."""

    sha: str
    author_id: str
    authored_at: str
    subject: str
    is_revert: bool
    adr_refs: tuple[str, ...]


@dataclass(frozen=True)
class LineageAdr:
    """ADR governing or referencing the resolved target module."""

    adr_id: str
    file_path: str
    title: str
    status: str
    summary: str


@dataclass(frozen=True)
class LineageError:
    """Redacted error signature linked to the resolved target module."""

    event_id: str
    level: str
    error_type: str
    message: str
    target_line: int | None


@dataclass(frozen=True)
class SymbolLineage:
    """Deterministic subgraph linking symbol, commits, ADRs, errors, and callers."""

    target_query: str
    file_path: str
    head_sha: str
    symbols: tuple[LineageSymbol, ...]
    commits: tuple[LineageCommit, ...]
    adrs: tuple[LineageAdr, ...]
    error_signatures: tuple[LineageError, ...]
    callers: tuple[str, ...]
    dependencies: tuple[str, ...]


@dataclass(frozen=True)
class BlackBoxExplanation:
    """Auditable explanation whose claims are verified by PhysicalCitationVerifier."""

    target: str
    file_path: str
    head_sha: str
    mode: str
    claims: tuple[Claim, ...]
    verified_citations_count: int
    blocked_claims_count: int
