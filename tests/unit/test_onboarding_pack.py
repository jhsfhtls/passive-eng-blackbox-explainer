"""Unit tests for POP_T_170 PT-BR Onboarding Pack generator and Mermaid validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from peb_explainer.miners import PassiveRepoMiner
from peb_explainer.reports import OnboardingPackGenerator, validate_github_safe_mermaid
from peb_explainer.shield import ClientPathShield, ClientPathViolationError
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def test_onboarding_pack_generates_pop_t_170_dossier_and_safe_mermaid(tmp_path: Path) -> None:
    repo = tmp_path / "target_repo"
    state_root = tmp_path / "peb_state"
    out_md = tmp_path / "reports" / "onboarding_pack.md"

    build_synthetic_git_fixture(repo, seed=42)
    summary = PassiveRepoMiner().mine(repo, state_root=state_root)

    generator = OnboardingPackGenerator()
    result = generator.generate(repo, summary.db_path, top_k=3, output_path=out_md)

    assert out_md.is_file()
    assert result.output_path == out_md.resolve()
    assert result.verified_citations_count >= 3
    assert result.spof_count >= 1
    assert result.instant_legacy_count >= 1

    for heading in (
        "## 1. Requisitos e Scorecard Executivo",
        "## 2. Arquitetura, Dependencias e ADRs",
        "## 3. Estrutura, Gargalos, SPOFs e Legado Instantaneo",
        "## 4. Explicacoes Auditaveis de Caixas-Pretas",
        "## 5. Setup Local e Verificacao Offline",
    ):
        assert heading in result.markdown

    assert result.mermaid_diagram.startswith("flowchart TD")
    assert "classDef" not in result.mermaid_diagram
    validate_github_safe_mermaid(result.mermaid_diagram)


def test_validate_github_safe_mermaid_rejects_unsafe_directives() -> None:
    with pytest.raises(ValueError):
        validate_github_safe_mermaid("graph LR\n    A --> B")
    with pytest.raises(ValueError):
        validate_github_safe_mermaid("flowchart TD\n    classDef red fill:#ff0000\n    A --> B")
    with pytest.raises(ValueError):
        validate_github_safe_mermaid("flowchart TD\n    A[\"#00ff00\"] --> B")


def test_onboarding_pack_blocks_writing_inside_public_repo(tmp_path: Path) -> None:
    repo = tmp_path / "target_repo"
    state_root = tmp_path / "peb_state"
    build_synthetic_git_fixture(repo, seed=42)
    summary = PassiveRepoMiner().mine(repo, state_root=state_root)

    shield = ClientPathShield()
    generator = OnboardingPackGenerator(path_shield=shield)
    with pytest.raises(ClientPathViolationError):
        generator.generate(
            repo, summary.db_path, output_path=shield.public_repo_root / "leak_pack.md"
        )
