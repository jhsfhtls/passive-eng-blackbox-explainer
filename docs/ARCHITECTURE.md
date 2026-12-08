# Architecture — `passive-eng-blackbox-explainer`

## 5-Layer Stateless Design

1. **Shield & Privacy (`src/peb_explainer/shield/`):**
   - `ClientPathShield`: blocks writes inside this public repository tree and isolates DuckDB/Parquet snapshots under `~/.peb-explainer/<repo_fingerprint>/`.
   - `SecretRedactor`: blocks sensitive/binary files (`.env`, `.pem`, `.key`, binaries) and masks secret tokens and emails pre-indexation.
   - `AuthorAnonymizer`: optional irreversible `HMAC-SHA256(session_salt, email)` pseudonymization.
2. **Read-Only Miners (`src/peb_explainer/miners/`):**
   - `GitHistoryMiner`: executes strictly allowlisted `git` subcommands (`rev-parse`, `ls-files`, `log`, `show`, `blame`) with `shell=False` and `--git-common-dir` worktree compatibility.
   - `AstComplexityMiner`, `AdrDocMiner`, `JsonlErrorLogMiner`, and `PassiveRepoMiner` orchestrate idempotent ingestion into `DuckDbStore`.
3. **Quantitative Analytics (`src/peb_explainer/analytics/`):**
   - `HotspotCalculator`, `SpofSiloDetector` (`Bus Factor == 1` + `fan_in >= 2`), and `InstantLegacyDetector` (`added_loc >= P90`, `<= 14d` rework, reverts, zero test assertions) driven by `catalog/risk_weights.yaml`.
4. **Lineage & Citation Gate (`src/peb_explainer/explainer/`):**
   - `LineageGraph` connects symbols, commits, ADRs, error signatures, and callers.
   - `PhysicalCitationVerifier` validates every `[path:Lstart-Lend @ commit_sha]` pointer against Git objects and SHA-256 hashes before any explanation is emitted.
5. **4-Interface Facade (`sdk.py`, `cli.py`, `api/app.py`, `mcp/server.py`):**
   - All 4 interfaces delegate to `PassiveEngExplainer`, enforcing identical results and error mappings.

## Architectural Decision Records

- [ADR-001](adr/ADR-001-readonly-mining-and-duckdb.md) — Read-Only Mining & DuckDB
- [ADR-002](adr/ADR-002-quantitative-hotspot-spof-instant-legacy.md) — Quantitative Formulas
- [ADR-003](adr/ADR-003-physical-citation-verifier-gate.md) — Physical Citation Verifier Gate
- [ADR-004](adr/ADR-004-stateless-ip-shield-and-lgpd-anonymization.md) — Stateless IP Shield & LGPD
- [ADR-005](adr/ADR-005-offline-first-dual-execution.md) — Offline-First Dual Execution
