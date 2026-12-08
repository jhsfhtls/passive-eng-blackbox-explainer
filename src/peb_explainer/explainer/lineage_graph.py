"""Deterministic DuckDB lineage graph (Symbol <-> Commit <-> ADR <-> Error <-> Callers)."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from peb_explainer.analytics._helpers import file_to_module, is_production_code
from peb_explainer.explainer.models import (
    LineageAdr,
    LineageCommit,
    LineageError,
    LineageSymbol,
    SymbolLineage,
)


class TargetNotFoundError(LookupError):
    """Raised when a requested file path or symbol name does not exist in DuckDB."""


class LineageGraph:
    """Queries DuckDB read-only to assemble deterministic symbol-commit-ADR-error lineage."""

    def resolve(self, db_path: Path, target: str) -> SymbolLineage:
        """Resolve a file path, basename, or symbol name into its full SymbolLineage."""
        cleaned = target.strip().replace("\\", "/")
        if not cleaned:
            raise TargetNotFoundError("Target query must not be empty.")

        with duckdb.connect(str(db_path), read_only=True) as conn:
            head_sha = self._resolve_head_sha(conn)
            file_path = self._resolve_file_path(conn, cleaned)

            sym_rows = conn.execute(
                """
                SELECT symbol_name, symbol_kind, start_line, end_line, loc,
                       cyclomatic_complexity, max_nesting_depth, assertion_count, snippet_sha256
                FROM symbols
                WHERE file_path = ?
                ORDER BY start_line ASC
                """,
                [file_path],
            ).fetchall()
            symbols = tuple(
                LineageSymbol(
                    str(r[0]), str(r[1]), int(r[2]), int(r[3]), int(r[4]),
                    int(r[5]), int(r[6]), int(r[7]), str(r[8]),
                )
                for r in sym_rows
            )

            commit_rows = conn.execute(
                """
                SELECT c.sha, c.author_id, c.authored_at, c.subject, c.is_revert, c.adr_refs_json
                FROM commits c
                JOIN file_changes fc ON c.sha = fc.commit_sha
                WHERE fc.file_path = ?
                ORDER BY c.authored_at DESC
                """,
                [file_path],
            ).fetchall()
            commits = tuple(
                LineageCommit(
                    str(r[0]), str(r[1]), str(r[2]), str(r[3]), bool(r[4]),
                    tuple(str(x) for x in json.loads(str(r[5]))),
                )
                for r in commit_rows
            )

            commit_adr_ids = {ref for c in commits for ref in c.adr_refs}
            adr_rows = conn.execute(
                "SELECT adr_id, file_path, title, status, referenced_paths_json, summary "
                "FROM adr_decisions ORDER BY adr_id ASC"
            ).fetchall()
            adrs = tuple(
                LineageAdr(str(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[5]))
                for r in adr_rows
                if file_path in json.loads(str(r[4])) or str(r[0]) in commit_adr_ids
            )

            err_rows = conn.execute(
                """
                SELECT event_id, level, error_type, message, target_line
                FROM error_signatures
                WHERE target_file = ?
                ORDER BY timestamp DESC
                """,
                [file_path],
            ).fetchall()
            errors = tuple(
                LineageError(
                    str(r[0]), str(r[1]), str(r[2]), str(r[3]),
                    int(r[4]) if r[4] is not None else None,
                )
                for r in err_rows
            )

            mod_name = file_to_module(file_path)
            imp_rows = conn.execute(
                "SELECT DISTINCT source_file, target_module, imported_name FROM imports"
            ).fetchall()
            callers = tuple(
                sorted(
                    {
                        str(r[0])
                        for r in imp_rows
                        if is_production_code(str(r[0]))
                        and str(r[0]) != file_path
                        and (str(r[1]) == mod_name or f"{r[1]}.{r[2]}" == mod_name)
                    }
                )
            )
            deps = tuple(
                sorted(
                    {
                        f"{r[1]}.{r[2]}" if r[1] else str(r[2])
                        for r in imp_rows
                        if str(r[0]) == file_path
                    }
                )
            )

        return SymbolLineage(
            target_query=cleaned,
            file_path=file_path,
            head_sha=head_sha,
            symbols=symbols,
            commits=commits,
            adrs=adrs,
            error_signatures=errors,
            callers=callers,
            dependencies=deps,
        )

    def _resolve_head_sha(self, conn: duckdb.DuckDBPyConnection) -> str:
        row = conn.execute(
            "SELECT head_sha FROM mining_runs ORDER BY mined_at DESC LIMIT 1"
        ).fetchone()
        if row is not None and row[0]:
            return str(row[0])
        fallback = conn.execute(
            "SELECT sha FROM commits ORDER BY authored_at DESC LIMIT 1"
        ).fetchone()
        if fallback is not None and fallback[0]:
            return str(fallback[0])
        raise TargetNotFoundError("No mined head_sha found in DuckDB snapshot.")

    def _resolve_file_path(self, conn: duckdb.DuckDBPyConnection, target: str) -> str:
        for query in (
            "SELECT file_path FROM symbols WHERE file_path = ? LIMIT 1",
            "SELECT file_path FROM file_changes WHERE file_path = ? LIMIT 1",
            "SELECT file_path FROM symbols WHERE symbol_name = ? "
            "ORDER BY file_path ASC, start_line ASC LIMIT 1",
        ):
            row = conn.execute(query, [target]).fetchone()
            if row is not None and row[0]:
                return str(row[0])

        suffix_rows = conn.execute(
            "SELECT DISTINCT file_path FROM symbols ORDER BY file_path ASC"
        ).fetchall()
        for (fp_raw,) in suffix_rows:
            fp = str(fp_raw)
            if fp.endswith(f"/{target}") or Path(fp).name == target:
                return fp

        raise TargetNotFoundError(f"Target '{target}' not found in DuckDB snapshot.")
