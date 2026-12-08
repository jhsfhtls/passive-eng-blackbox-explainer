# ADR-001: Read-Only Passive Mining & Local DuckDB Storage

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Analyzing production or legacy Git repositories requires extracting commit history, `--numstat`, blame, AST structure, ADRs, and error logs without ever altering the target working tree or requiring external database servers.

## Decision
1. Execute `git` exclusively via `subprocess` with `shell=False` and an explicit read-only allowlist (`rev-parse`, `ls-files`, `log`, `show`, `blame`), using `git rev-parse --git-common-dir` for full Git worktree compatibility.
2. Persist extracted analytical snapshots in columnar DuckDB/Parquet files under `~/.peb-explainer/<repo_fingerprint>/`, supporting idempotent incremental upserts.

## Consequences
- Zero mutation on target repositories (`git status --porcelain` stays untouched).
- Fast analytical SQL queries offline with zero external infrastructure.
