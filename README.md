# passive-eng-blackbox-explainer

> **Passive Engineering Intelligence & Verified Code Explainer:** Turn passive Git history, AST structure, ADRs, and JSONL logs into auditable engineering metrics (`HotspotScore`, `SPOF/Silo`, `InstantLegacyRisk`) and 100% physically verified black-box explanations (`0.0%` phantom citations, `USD 0.00` offline default).

---

## 1. Architecture at a Glance

```mermaid
flowchart TD
    SRC["Target Git Repo Read-Only + ADRs + JSONL Logs"] --> MINER["PassiveRepoMiner + SecretRedactor"]
    MINER --> DUCK["Isolated DuckDB Snapshot (~/.peb-explainer/)"]
    DUCK --> METRICS["HotspotScore + SpofSiloDetector + InstantLegacyDetector"]
    DUCK --> GRAPH["LineageGraph (Symbol - Commit - ADR - Error)"]
    GRAPH --> EXPL["DeterministicBlackBoxExplainer"]
    EXPL --> VER{"PhysicalCitationVerifier"}
    VER -- "Phantom or Invalid" --> ERR["UnverifiedCitationError (0.0% Hallucination)"]
    VER -- "100% Verified" --> OUT["OnboardingPack + 4-Interface Parity"]
```

---

## 2. 4-Interface Parity (`SDK == CLI == REST == MCP`)

- **Python SDK:** `PassiveEngExplainer` (`from peb_explainer import PassiveEngExplainer`)
- **CLI (`peb`):** `peb mine`, `peb hotspots`, `peb spof-audit`, `peb instant-legacy`, `peb explain`, `peb onboarding-pack`, `peb eval`
- **REST API (`FastAPI`, default `127.0.0.1:8060`):** `GET /health`, `POST /api/v1/{mine,hotspots,spof-audit,instant-legacy,explain,onboarding-pack,eval}`
- **Read-Only MCP (`peb-mcp`):** `stdio` JSON-RPC 2.0 server wrapping all responses in `<untrusted_data source="peb_mcp">`

---

## 3. Quickstart & Verification Gates (Offline & Stateless)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Generate deterministic synthetic repository (seed=42) and analyze it
python scripts/build_synthetic_git_fixture.py /tmp/tmp-synthetic-repo --seed 42
peb mine /tmp/tmp-synthetic-repo
peb hotspots /tmp/tmp-synthetic-repo --json
peb spof-audit /tmp/tmp-synthetic-repo --json
peb instant-legacy /tmp/tmp-synthetic-repo --json
peb explain /tmp/tmp-synthetic-repo compute_tax_cents --json
peb eval /tmp/tmp-synthetic-repo --json

# Quality & Verification Gates
ruff check .
mypy src tests scripts
pytest --cov=peb_explainer --cov-report=term-missing
```

---

## 4. Repository Map

| Path | Purpose |
| :--- | :--- |
| [`docs/`](docs/) | Architecture notes and design documentation |
| [`catalog/`](catalog/) | Declarative detector thresholds and heuristic rule definitions |
| [`src/peb_explainer/`](src/peb_explainer/) | Miner, DuckDB graph/metrics engine, citation verifier, SDK, CLI, FastAPI, `peb-mcp` |
| [`scripts/`](scripts/) & [`tests/`](tests/) | Synthetic repository generator, bootstrap scripts, and offline `pytest` verification suite |
