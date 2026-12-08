"""Configuration loader for auditable quantitative risk weights."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_RISK_WEIGHTS_PATH = Path(__file__).resolve().parents[3] / "catalog" / "risk_weights.yaml"


@dataclass(frozen=True)
class HotspotWeights:
    """Weights for time-decayed churn and AST complexity hotspot scoring."""

    decay_lambda_per_day: float = 0.015
    churn_weight: float = 0.55
    complexity_weight: float = 0.45
    window_days: int = 180


@dataclass(frozen=True)
class KnowledgeSiloWeights:
    """Thresholds for Bus Factor == 1 knowledge silo and SPOF detection."""

    primary_author_ownership_threshold: float = 0.85
    cross_review_window_days: int = 90
    min_file_lines: int = 30
    min_fan_in_for_spof: int = 2


@dataclass(frozen=True)
class InstantLegacyWeights:
    """Thresholds for detecting unreviewed high-LOC AI-slop debt."""

    added_loc_percentile: int = 90
    churn_window_days: int = 14
    churn_rework_ratio_threshold: float = 0.35
    max_delta_test_assertions: int = 0
    revert_penalty_weight: float = 0.25


@dataclass(frozen=True)
class RiskWeightsConfig:
    """Root configuration loaded from catalog/risk_weights.yaml."""

    version: str
    hotspot: HotspotWeights
    knowledge_silo: KnowledgeSiloWeights
    instant_legacy: InstantLegacyWeights


def _section(raw: dict[str, Any], key: str) -> dict[str, Any]:
    val = raw.get(key)
    if not isinstance(val, dict):
        raise ValueError(f"Missing or invalid '{key}' section in risk_weights.yaml.")
    return val


def load_risk_weights(path: Path | None = None) -> RiskWeightsConfig:
    """Load and validate quantitative risk weights from YAML."""
    target = (path or DEFAULT_RISK_WEIGHTS_PATH).resolve()
    parsed = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"Invalid YAML root in '{target}'.")

    hs = _section(parsed, "hotspot")
    ks = _section(parsed, "knowledge_silo")
    il = _section(parsed, "instant_legacy")

    return RiskWeightsConfig(
        version=str(parsed.get("version", "1.0.0")),
        hotspot=HotspotWeights(
            decay_lambda_per_day=float(hs["decay_lambda_per_day"]),
            churn_weight=float(hs["churn_weight"]),
            complexity_weight=float(hs["complexity_weight"]),
            window_days=int(hs["window_days"]),
        ),
        knowledge_silo=KnowledgeSiloWeights(
            primary_author_ownership_threshold=float(ks["primary_author_ownership_threshold"]),
            cross_review_window_days=int(ks["cross_review_window_days"]),
            min_file_lines=int(ks["min_file_lines"]),
            min_fan_in_for_spof=int(ks["min_fan_in_for_spof"]),
        ),
        instant_legacy=InstantLegacyWeights(
            added_loc_percentile=int(il["added_loc_percentile"]),
            churn_window_days=int(il["churn_window_days"]),
            churn_rework_ratio_threshold=float(il["churn_rework_ratio_threshold"]),
            max_delta_test_assertions=int(il["max_delta_test_assertions"]),
            revert_penalty_weight=float(il["revert_penalty_weight"]),
        ),
    )
