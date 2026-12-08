"""Instant AI Legacy detector (high-LOC spike + missing assertions + 14d churn/reverts)."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import duckdb

from peb_explainer.analytics._helpers import file_to_module, is_production_code, parse_iso_utc
from peb_explainer.analytics.config import InstantLegacyWeights, load_risk_weights
from peb_explainer.analytics.models import InstantLegacyFinding


def _nearest_rank_percentile(values: list[int], percentile: int) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((percentile / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def _linked_test_assertions(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    test_assertions_rows = conn.execute(
        """
        SELECT file_path, COALESCE(SUM(assertion_count), 0)
        FROM symbols
        WHERE file_path LIKE 'tests/%.py'
        GROUP BY file_path
        """
    ).fetchall()
    test_assertions = {str(r[0]): int(r[1]) for r in test_assertions_rows}
    if not test_assertions:
        return {}

    prod_files = [
        str(r[0])
        for r in conn.execute("SELECT DISTINCT file_path FROM file_blame_summary").fetchall()
        if is_production_code(str(r[0]))
    ]
    module_to_file = {file_to_module(fp): fp for fp in prod_files}

    test_imports = conn.execute(
        """
        SELECT source_file, target_module, imported_name
        FROM imports
        WHERE source_file LIKE 'tests/%.py'
        """
    ).fetchall()

    linked: dict[str, int] = defaultdict(int)
    seen_pairs: set[tuple[str, str]] = set()
    for src_raw, mod_raw, name_raw in test_imports:
        test_file = str(src_raw)
        mod = str(mod_raw)
        name = str(name_raw)
        target = module_to_file.get(mod) or module_to_file.get(f"{mod}.{name}")
        if target is not None and (test_file, target) not in seen_pairs:
            seen_pairs.add((test_file, target))
            linked[target] += test_assertions.get(test_file, 0)

    return dict(linked)


class InstantLegacyDetector:
    """Flags rapid high-LOC modules lacking test assertions or showing <14d rework/reverts."""

    def __init__(self, weights: InstantLegacyWeights | None = None) -> None:
        self.weights = weights or load_risk_weights().instant_legacy

    def detect(self, db_path: Path) -> list[InstantLegacyFinding]:
        """Evaluate every production Python module for Instant AI Legacy debt."""
        with duckdb.connect(str(db_path), read_only=True) as conn:
            linked_tests = _linked_test_assertions(conn)
            rows = conn.execute(
                """
                SELECT fc.file_path, c.authored_at, fc.added_lines, fc.deleted_lines, c.is_revert
                FROM file_changes fc
                JOIN commits c ON fc.commit_sha = c.sha
                ORDER BY fc.file_path ASC, c.authored_at ASC
                """
            ).fetchall()

        per_file_events: dict[str, list[tuple[datetime, int, int, bool]]] = defaultdict(list)
        for fp_raw, ts_raw, added_raw, del_raw, rev_raw in rows:
            fp = str(fp_raw)
            if not is_production_code(fp):
                continue
            per_file_events[fp].append(
                (parse_iso_utc(str(ts_raw)), int(added_raw), int(del_raw), bool(rev_raw))
            )

        if not per_file_events:
            return []

        added_totals = {fp: sum(e[1] for e in evs) for fp, evs in per_file_events.items()}
        p90_threshold = _nearest_rank_percentile(
            list(added_totals.values()), self.weights.added_loc_percentile
        )
        max_added = max(added_totals.values(), default=1)

        findings: list[InstantLegacyFinding] = []
        for fp, events in sorted(per_file_events.items()):
            total_added = added_totals[fp]
            total_churn = sum(e[1] + e[2] for e in events)
            rework_lines = 0
            for idx in range(1, len(events)):
                delta_days = (events[idx][0] - events[idx - 1][0]).total_seconds() / 86400.0
                if delta_days <= self.weights.churn_window_days:
                    rework_lines += events[idx][1] + events[idx][2]

            churn_ratio = round((rework_lines / total_churn) if total_churn > 0 else 0.0, 4)
            revert_count = sum(1 for e in events if e[3])
            assertions = linked_tests.get(fp, 0)

            reasons: list[str] = []
            if total_added >= p90_threshold and total_added >= 50:
                reasons.append("added_loc>=P90")
            if assertions <= self.weights.max_delta_test_assertions:
                reasons.append("zero_test_assertions")
            if churn_ratio >= self.weights.churn_rework_ratio_threshold:
                reasons.append("churn_14d>=threshold")
            if revert_count > 0:
                reasons.append("revert_detected")

            is_legacy = (
                total_added >= p90_threshold
                and total_added >= 50
                and (
                    assertions <= self.weights.max_delta_test_assertions
                    or churn_ratio >= self.weights.churn_rework_ratio_threshold
                    or revert_count > 0
                )
            )
            norm_loc = (total_added / max_added) if max_added > 0 else 0.0
            missing_tests = 1.0 if assertions <= self.weights.max_delta_test_assertions else 0.0
            revert_factor = self.weights.revert_penalty_weight if revert_count > 0 else 0.0
            raw_score = 0.35 * norm_loc + 0.25 * churn_ratio + 0.15 * missing_tests + revert_factor
            score = round(min(1.0, raw_score), 4)
            findings.append(
                InstantLegacyFinding(
                    file_path=fp,
                    total_added_loc=total_added,
                    p90_added_loc_threshold=p90_threshold,
                    churn_14d_ratio=churn_ratio,
                    revert_count=revert_count,
                    linked_test_assertions=assertions,
                    instant_legacy_score=score,
                    is_instant_legacy=is_legacy,
                    reasons=tuple(reasons),
                )
            )

        findings.sort(key=lambda f: (not f.is_instant_legacy, -f.instant_legacy_score, f.file_path))
        return findings
