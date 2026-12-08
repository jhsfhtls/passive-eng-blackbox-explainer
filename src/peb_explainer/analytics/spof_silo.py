"""Bus Factor == 1 knowledge silo and SPOF detector."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import duckdb

from peb_explainer.analytics._helpers import (
    compute_fan_metrics,
    is_production_code,
    parse_iso_utc,
    resolve_reference_time,
)
from peb_explainer.analytics.config import KnowledgeSiloWeights, load_risk_weights
from peb_explainer.analytics.models import KnowledgeSiloFinding


class SpofSiloDetector:
    """Identifies single-author knowledge silos and architectural SPOFs."""

    def __init__(self, weights: KnowledgeSiloWeights | None = None) -> None:
        self.weights = weights or load_risk_weights().knowledge_silo

    def detect(
        self, db_path: Path, *, reference_time: datetime | None = None
    ) -> list[KnowledgeSiloFinding]:
        """Detect Bus Factor == 1 silos and SPOFs from DuckDB blame, commits, and imports."""
        with duckdb.connect(str(db_path), read_only=True) as conn:
            ref_time = resolve_reference_time(conn, reference_time)
            fan_in, _ = compute_fan_metrics(conn)

            blame_rows = conn.execute(
                """
                SELECT file_path, author_id, total_lines, ownership_ratio
                FROM file_blame_summary
                ORDER BY file_path ASC, ownership_ratio DESC, author_id ASC
                """
            ).fetchall()

            primary_by_file: dict[str, tuple[str, int, float]] = {}
            for fp_raw, author_raw, total_raw, ratio_raw in blame_rows:
                fp = str(fp_raw)
                if not is_production_code(fp) or fp in primary_by_file:
                    continue
                primary_by_file[fp] = (str(author_raw), int(total_raw), float(ratio_raw))

            commit_rows = conn.execute(
                """
                SELECT fc.file_path, c.author_id, c.authored_at, c.reviewers_json
                FROM file_changes fc
                JOIN commits c ON fc.commit_sha = c.sha
                """
            ).fetchall()

        window_authors: dict[str, set[str]] = defaultdict(set)
        window_cross_reviews: dict[str, int] = defaultdict(int)
        for fp_raw, author_raw, ts_raw, rev_json_raw in commit_rows:
            fp = str(fp_raw)
            if not is_production_code(fp):
                continue
            age_days = max(0.0, (ref_time - parse_iso_utc(str(ts_raw))).total_seconds() / 86400.0)
            if age_days > self.weights.cross_review_window_days:
                continue
            author_id = str(author_raw)
            window_authors[fp].add(author_id)
            reviewers = json.loads(str(rev_json_raw))
            if any(str(r) != author_id for r in reviewers):
                window_cross_reviews[fp] += 1

        findings: list[KnowledgeSiloFinding] = []
        for fp, (primary_author, total_lines, ratio) in sorted(primary_by_file.items()):
            distinct_extra_authors = max(0, len(window_authors.get(fp, set())) - 1)
            cross_reviews = window_cross_reviews.get(fp, 0) + distinct_extra_authors
            f_in = fan_in.get(fp, 0)

            is_silo = (
                total_lines >= self.weights.min_file_lines
                and ratio >= self.weights.primary_author_ownership_threshold
                and cross_reviews == 0
            )
            is_spof = is_silo and f_in >= self.weights.min_fan_in_for_spof
            review_factor = 1.0 if cross_reviews == 0 else 0.5
            silo_index = round(min(1.0, ratio * review_factor * (1.0 + 0.1 * f_in)), 4)

            findings.append(
                KnowledgeSiloFinding(
                    file_path=fp,
                    primary_author_id=primary_author,
                    primary_ownership_ratio=round(ratio, 4),
                    total_lines=total_lines,
                    cross_review_count_90d=cross_reviews,
                    fan_in=f_in,
                    is_knowledge_silo=is_silo,
                    is_spof=is_spof,
                    silo_index=silo_index,
                )
            )

        findings.sort(
            key=lambda f: (not f.is_spof, not f.is_knowledge_silo, -f.silo_index, f.file_path)
        )
        return findings
