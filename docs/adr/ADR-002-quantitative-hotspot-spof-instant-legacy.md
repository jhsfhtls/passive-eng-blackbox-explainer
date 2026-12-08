# ADR-002: Quantitative Formulas for Hotspots, SPOFs & Instant AI Legacy

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Engineering teams need reproducible, auditable metrics rather than opaque LLM guesses to locate delivery bottlenecks, single points of failure (SPOFs), and AI-generated legacy debt.

## Decision
1. **`HotspotScore`:** Combines time-decayed churn (`exp(-lambda * age_days)`) and normalized AST structural complexity using weights from `catalog/risk_weights.yaml`.
2. **`KnowledgeSiloIndex` & SPOF:** Flags modules where a single contributor holds `>= 85%` of lines with `0` cross-reviews in the last `90` days and `fan_in >= 2`.
3. **`InstantLegacyRisk`:** Flags windows where `added_loc >= P90` occurs with `delta_test_assertions <= 0` or `churn_within_14d >= 0.35` (plus revert signals).

## Consequences
- Every score is deterministic, explainable, and tunable via `catalog/risk_weights.yaml`.
