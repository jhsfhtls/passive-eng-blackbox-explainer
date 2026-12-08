# ADR-003: Physical Citation Verifier Gate (0.0% Hallucination Target)

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
RAG-based code explainers often fabricate file paths, drift line numbers, or omit the historical commit/ADR context behind legacy business rules.

## Decision
Every claim in `BlackBoxExplanation` must attach `CodeCitation(path, start_line, end_line, commit_sha, snippet_sha256)` pointers. Before any interface (SDK, CLI, REST, MCP) returns output, `PhysicalCitationVerifier` checks file existence at `commit_sha`, `1 <= start_line <= end_line <= total_lines`, and snippet hash equality. Any invalid citation raises `UnverifiedCitationError` in strict mode.

## Consequences
- Guarantees `0.0%` phantom citations across deterministic and LLM-synthesized explanations.
