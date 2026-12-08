"""Time-decayed churn and AST complexity hotspot calculator."""

from __future__ import annotations

import math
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
from peb_explainer.analytics.config import HotspotWeights, load_risk_weights
from peb_explainer.analytics.models import HotspotMetric


class HotspotCalculator:
    """Computes HotspotScore = churn_weight * norm_churn + complexity_weight * norm_ast."""

    def __init__(self, weights: HotspotWeights | None = None) -> None:
        self.weights = weights or load_risk_weights().hotspot

    def calculate(
        self, db_path: Path, *, reference_time: datetime | None = None
    ) -> list[HotspotMetric]:
        """Compute hotspot metrics for all production Python modules in DuckDB."""
        with duckdb.connect(str(db_path), read_only=True) as conn:
            ref_time = resolve_reference_time(conn, reference_time)
            fan_in, fan_out = compute_fan_metrics(conn)

            change_rows = conn.execute(
                """
                SELECT fc.file_path, c.authored_at, fc.added_lines, fc.deleted_lines
                FROM file_changes fc
                JOIN commits c ON fc.commit_sha = c.sha
                """
            ).fetchall()

            weighted_churn: dict[str, float] = defaultdict(float)
            raw_churn: dict[str, int] = defaultdict(int)
            commit_counts: dict[str, int] = defaultdict(int)

            for fp_raw, ts_raw, added_raw, deleted_raw in change_rows:
                fp = str(fp_raw)
                if not is_production_code(fp):
                    continue
                delta_s = (ref_time - parse_iso_utc(str(ts_raw))).total_seconds()
                age_days = max(0.0, delta_s / 86400.0)
                if age_days > self.weights.window_days:
                    continue
                churn = int(added_raw) + int(deleted_raw)
                decay = math.exp(-self.weights.decay_lambda_per_day * age_days)
                weighted_churn[fp] += churn * decay
                raw_churn[fp] += churn
                commit_counts[fp] += 1

            sym_rows = conn.execute(
                """
                SELECT file_path, COALESCE(SUM(cyclomatic_complexity), 0),
                       COALESCE(MAX(max_nesting_depth), 0)
                FROM symbols
                GROUP BY file_path
                """
            ).fetchall()
            ast_comp: dict[str, int] = {}
            max_nest: dict[str, int] = {}
            for fp_raw, cyc_raw, nest_raw in sym_rows:
                fp = str(fp_raw)
                if not is_production_code(fp):
                    continue
                nest = int(nest_raw)
                max_nest[fp] = nest
                ast_comp[fp] = int(cyc_raw) + 2 * nest

        all_files = sorted(set(raw_churn) | set(ast_comp))
        if not all_files:
            return []

        max_w_churn = max((weighted_churn[fp] for fp in all_files), default=0.0)
        max_ast = max((ast_comp.get(fp, 0) for fp in all_files), default=0)

        metrics: list[HotspotMetric] = []
        for fp in all_files:
            w_churn = round(weighted_churn[fp], 4)
            comp = ast_comp.get(fp, 0)
            norm_churn = (w_churn / max_w_churn) if max_w_churn > 0.0 else 0.0
            norm_comp = (comp / max_ast) if max_ast > 0 else 0
            score = round(
                self.weights.churn_weight * norm_churn + self.weights.complexity_weight * norm_comp,
                4,
            )
            risk_level = "high" if score >= 0.70 else ("medium" if score >= 0.35 else "low")
            metrics.append(
                HotspotMetric(
                    file_path=fp,
                    weighted_churn=w_churn,
                    raw_churn_lines=raw_churn[fp],
                    commit_count=commit_counts[fp],
                    ast_complexity=comp,
                    max_nesting_depth=max_nest.get(fp, 0),
                    fan_in=fan_in.get(fp, 0),
                    fan_out=fan_out.get(fp, 0),
                    hotspot_score=score,
                    risk_level=risk_level,
                )
            )

        metrics.sort(key=lambda m: (-m.hotspot_score, -m.raw_churn_lines, m.file_path))
        return metrics
