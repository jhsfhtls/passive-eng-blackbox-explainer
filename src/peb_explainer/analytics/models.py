"""Typed data contracts for quantitative bottleneck, SPOF, and legacy findings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HotspotMetric:
    """Quantitative hotspot risk metric for a production source module."""

    file_path: str
    weighted_churn: float
    raw_churn_lines: int
    commit_count: int
    ast_complexity: int
    max_nesting_depth: int
    fan_in: int
    fan_out: int
    hotspot_score: float
    risk_level: str


@dataclass(frozen=True)
class KnowledgeSiloFinding:
    """Bus Factor == 1 silo and Single Point of Failure (SPOF) diagnostic."""

    file_path: str
    primary_author_id: str
    primary_ownership_ratio: float
    total_lines: int
    cross_review_count_90d: int
    fan_in: int
    is_knowledge_silo: bool
    is_spof: bool
    silo_index: float


@dataclass(frozen=True)
class InstantLegacyFinding:
    """Detector output for unreviewed high-LOC churn and low-test debt."""

    file_path: str
    total_added_loc: int
    p90_added_loc_threshold: int
    churn_14d_ratio: float
    revert_count: int
    linked_test_assertions: int
    instant_legacy_score: float
    is_instant_legacy: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class AnalyticsReport:
    """Consolidated quantitative engineering intelligence report."""

    repo_fingerprint: str
    head_sha: str
    reference_timestamp: str
    hotspots: tuple[HotspotMetric, ...]
    silos: tuple[KnowledgeSiloFinding, ...]
    instant_legacy: tuple[InstantLegacyFinding, ...]
