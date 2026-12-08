# passive-eng-blackbox-explainer

Open-Core, **100% stateless** engine for **Passive Engineering Intelligence**, **Instant AI Legacy Detection**, and **Auditable Black-Box Code Explanation** backed by physically verified Git/AST citations.

## Core Guarantees

- **Read-Only Target Mining:** Never modifies a single byte of analyzed repositories; executes strictly allowlisted `git` read commands.
- **Stateless IP Shield (`~/.peb-explainer/`):** Private DuckDB/Parquet snapshots, caches, and reports are blocked from being written inside this public repository tree.
- **Zero Citation Hallucination (`0.0%`):** Every claim is anchored to `[path:Lstart-Lend @ commit_sha]` and checked by `PhysicalCitationVerifier`.
- **Offline-First (`USD 0.00`):** Deterministic Git/AST/DuckDB/ADR/JSONL analysis runs offline by default, with optional LLM synthesis.

## Phase 00 Status (Foundation)

- `catalog/risk_weights.yaml` — Auditable weights for `HotspotScore`, `KnowledgeSiloIndex`, and `InstantLegacyRisk`.
- `docs/adr/ADR-001..005` — Architectural Decision Records covering mining, formulas, citation verification, privacy shield, and offline-first execution.
- `src/peb_explainer/shield/` — `ClientPathShield`, `SecretRedactor`, and `AuthorAnonymizer` (HMAC-SHA256).
- `scripts/build_synthetic_git_fixture.py` — Deterministic (`seed=42`) multi-commit Git fixture generator for offline tests.

## Quick Verification (Phase 00)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m mypy src tests scripts
.venv/Scripts/python -m pytest --cov=peb_explainer --cov-report=term-missing
```
