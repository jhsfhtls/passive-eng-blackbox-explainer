"""Shared DuckDB read-only helpers for quantitative analytics calculators."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

import duckdb


def is_production_code(rel_path: str) -> bool:
    """Return True if path represents a non-test Python module."""
    return (
        rel_path.endswith(".py")
        and not rel_path.startswith("tests/")
        and not rel_path.endswith("__init__.py")
    )


def file_to_module(rel_path: str) -> str:
    """Convert a relative Python file path into a dotted module name."""
    return rel_path[:-3].replace("/", ".") if rel_path.endswith(".py") else rel_path


def parse_iso_utc(raw_ts: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime."""
    parsed = datetime.fromisoformat(raw_ts)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def resolve_reference_time(
    conn: duckdb.DuckDBPyConnection, reference_time: datetime | None = None
) -> datetime:
    """Resolve deterministic reference timestamp from explicit input or MAX(authored_at)."""
    if reference_time is not None:
        return (
            reference_time.replace(tzinfo=UTC)
            if reference_time.tzinfo is None
            else reference_time.astimezone(UTC)
        )
    row = conn.execute("SELECT MAX(authored_at) FROM commits").fetchone()
    if row is not None and row[0] is not None:
        return parse_iso_utc(str(row[0]))
    return datetime.now(UTC)


def compute_fan_metrics(
    conn: duckdb.DuckDBPyConnection,
) -> tuple[dict[str, int], dict[str, int]]:
    """Compute architectural fan-in and fan-out counts between tracked Python modules."""
    tracked_rows = conn.execute(
        "SELECT DISTINCT file_path FROM file_blame_summary"
    ).fetchall()
    module_to_file = {
        file_to_module(str(r[0])): str(r[0])
        for r in tracked_rows
        if is_production_code(str(r[0]))
    }

    edges: set[tuple[str, str]] = set()
    import_rows = conn.execute(
        "SELECT source_file, target_module, imported_name FROM imports"
    ).fetchall()
    for src_raw, mod_raw, name_raw in import_rows:
        src = str(src_raw)
        if not is_production_code(src):
            continue
        mod = str(mod_raw)
        name = str(name_raw)
        target_file = module_to_file.get(mod) or module_to_file.get(f"{mod}.{name}")
        if target_file is not None and target_file != src:
            edges.add((src, target_file))

    fan_in: dict[str, int] = defaultdict(int)
    fan_out: dict[str, int] = defaultdict(int)
    for src, dst in edges:
        fan_out[src] += 1
        fan_in[dst] += 1
    return dict(fan_in), dict(fan_out)
