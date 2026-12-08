"""Unit and integration tests for Phase 02 quantitative analytics detectors."""

from __future__ import annotations

from pathlib import Path

import pytest

from peb_explainer.analytics import (
    HotspotCalculator,
    InstantLegacyDetector,
    SpofSiloDetector,
    load_risk_weights,
)
from peb_explainer.miners import PassiveRepoMiner
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def test_load_risk_weights_matches_catalog() -> None:
    cfg = load_risk_weights()
    assert cfg.version == "1.0.0"
    assert cfg.hotspot.churn_weight + cfg.hotspot.complexity_weight == pytest.approx(1.0)
    assert cfg.knowledge_silo.primary_author_ownership_threshold == 0.85
    assert cfg.knowledge_silo.min_fan_in_for_spof == 2
    assert cfg.instant_legacy.added_loc_percentile == 90
    assert cfg.instant_legacy.churn_window_days == 14


def test_analytics_engine_detects_planted_hotspot_spof_and_instant_legacy(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "synthetic_repo"
    state_root = tmp_path / "peb_state"
    manifest = build_synthetic_git_fixture(repo, seed=42)

    summary = PassiveRepoMiner(anonymize_authors=False).mine(repo, state_root=state_root)
    db_path = summary.db_path

    hotspots = HotspotCalculator().calculate(db_path)
    by_hs = {m.file_path: m for m in hotspots}
    healthy_hs = by_hs[manifest.healthy_file].hotspot_score
    assert by_hs[manifest.instant_legacy_file].hotspot_score > healthy_hs
    assert by_hs[manifest.silo_file].hotspot_score > healthy_hs
    assert by_hs[manifest.silo_file].fan_in == 2

    silos = SpofSiloDetector().detect(db_path)
    by_silo = {s.file_path: s for s in silos}
    tax_silo = by_silo[manifest.silo_file]
    assert tax_silo.is_knowledge_silo is True
    assert tax_silo.is_spof is True
    assert tax_silo.fan_in == 2
    assert tax_silo.primary_ownership_ratio >= 0.85
    assert tax_silo.cross_review_count_90d == 0
    assert tax_silo.primary_author_id == "alice@example.com"

    ledger_silo = by_silo[manifest.healthy_file]
    assert ledger_silo.is_knowledge_silo is False
    assert ledger_silo.is_spof is False

    legacy_findings = InstantLegacyDetector().detect(db_path)
    assert legacy_findings[0].file_path == manifest.instant_legacy_file
    assert legacy_findings[0].is_instant_legacy is True
    assert legacy_findings[0].linked_test_assertions == 0
    assert legacy_findings[0].revert_count == 1
    assert legacy_findings[0].churn_14d_ratio >= 0.35
    assert "revert_detected" in legacy_findings[0].reasons
    assert "zero_test_assertions" in legacy_findings[0].reasons

    by_legacy = {item.file_path: item for item in legacy_findings}
    ledger_legacy = by_legacy[manifest.healthy_file]
    assert ledger_legacy.is_instant_legacy is False
    assert ledger_legacy.linked_test_assertions >= 4
