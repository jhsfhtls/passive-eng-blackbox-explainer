# ADR-005: Offline-First Deterministic Execution & Optional LLM Synthesis

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
CI pipelines, air-gapped environments, and cost-controlled workflows require reliable insights without mandatory external LLM calls.

## Decision
1. All mining, metrics, lineage graph construction, citation verification, and onboarding packs run deterministically offline (`USD 0.00`) by default.
2. Optional LLM synthesis follows C.O.R.E. `T1/T2` routing (`POP_T_158`), wraps untrusted repository strings in `<untrusted_data>` (`POP_T_009`), and passes all outputs through `PhysicalCitationVerifier`.

## Consequences
- Reproducible CI behavior at zero marginal token cost with optional narrative enrichment.
