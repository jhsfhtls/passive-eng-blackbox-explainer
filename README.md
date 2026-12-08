# passive-eng-blackbox-explainer

**Turn passive Git history, AST structure, ADRs, and JSONL logs into auditable engineering intelligence (`HotspotScore`, `SPOF/Silo`, `InstantLegacyRisk`) and 100% physically verified black-box explanations (`0.0%` phantom citations, `USD 0.00` offline default).**

## Architecture at a Glance

```mermaid
flowchart TD
    SRC["Target Git Repo Read-Only + ADRs + JSONL Logs"] --> MINER["PassiveRepoMiner + SecretRedactor"]
    MINER --> DUCK["Isolated DuckDB Snapshot (~/.peb-explainer/)"]
    DUCK --> METRICS["HotspotScore + SpofSiloDetector + InstantLegacyDetector"]
    DUCK --> GRAPH["LineageGraph (Symbol - Commit - ADR - Error)"]
    GRAPH --> EXPL["DeterministicBlackBoxExplainer"]
    EXPL --> VER{"PhysicalCitationVerifier"}
    VER -- "Phantom or Invalid" --> ERR["UnverifiedCitationError (0.0% Hallucination)"]
    VER -- "100% Verified" --> OUT["OnboardingPack POP_T_170 + 4-Interface Parity"]
```

## 4-Interface Parity (`SDK == CLI == REST == MCP`)

- **Python SDK:** `PassiveEngExplainer` (`from peb_explainer import PassiveEngExplainer`)
- **CLI (`peb`):** `peb mine`, `peb hotspots`, `peb spof-audit`, `peb instant-legacy`, `peb explain`, `peb onboarding-pack`, `peb eval`
- **REST API (`FastAPI`, default `127.0.0.1:8060`):** `GET /health`, `POST /api/v1/{mine,hotspots,spof-audit,instant-legacy,explain,onboarding-pack,eval}`
- **Read-Only MCP (`peb-mcp`):** `stdio` JSON-RPC 2.0 server wrapping all responses in `<untrusted_data source="peb_mcp">`

## Quickstart (Offline & Stateless)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"

# Generate deterministic synthetic repository (seed=42) and analyze it
.venv/Scripts/python scripts/build_synthetic_git_fixture.py ../tmp-synthetic-repo --seed 42
.venv/Scripts/peb mine ../tmp-synthetic-repo
.venv/Scripts/peb hotspots ../tmp-synthetic-repo --json
.venv/Scripts/peb spof-audit ../tmp-synthetic-repo --json
.venv/Scripts/peb instant-legacy ../tmp-synthetic-repo --json
.venv/Scripts/peb explain ../tmp-synthetic-repo compute_tax_cents --json
.venv/Scripts/peb eval ../tmp-synthetic-repo --json
```

## Verification Gates

```bash
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m mypy src tests scripts
.venv/Scripts/python -m pytest --cov=peb_explainer --cov-report=term-missing
```
