"""Canonical Python SDK facade for passive-eng-blackbox-explainer."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

from peb_explainer.analytics import (
    HotspotCalculator,
    HotspotMetric,
    InstantLegacyDetector,
    InstantLegacyFinding,
    KnowledgeSiloFinding,
    SpofSiloDetector,
)
from peb_explainer.explainer import (
    BlackBoxExplanation,
    DeterministicBlackBoxExplainer,
    PhysicalCitationVerifier,
)
from peb_explainer.miners import MiningSummary, PassiveRepoMiner
from peb_explainer.reports import (
    EvalHarness,
    EvalSuiteReport,
    OnboardingPackGenerator,
    OnboardingPackResult,
)
from peb_explainer.shield import ClientPathShield


def to_serializable(obj: Any) -> Any:
    """Recursively convert dataclasses, Paths, and tuples into JSON-safe structures."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_serializable(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (list, tuple)):
        return [to_serializable(item) for item in obj]
    if isinstance(obj, dict):
        return {str(k): to_serializable(v) for k, v in obj.items()}
    return obj


class PassiveEngExplainer:
    """Unified stateless facade backing SDK, CLI, FastAPI REST, and MCP interfaces."""

    def __init__(
        self,
        *,
        path_shield: ClientPathShield | None = None,
        state_root: Path | None = None,
    ) -> None:
        self.path_shield = path_shield or ClientPathShield()
        self.state_root = state_root

    def resolve_db_path(
        self,
        repo_path: Path,
        *,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> Path:
        """Resolve and shield-validate the DuckDB snapshot path for a repository."""
        if db_path is not None:
            return self.path_shield.validate_output_path(db_path)
        effective_root = state_root if state_root is not None else self.state_root
        snap_dir = self.path_shield.snapshot_dir_for(repo_path, state_root=effective_root)
        return self.path_shield.validate_output_path(
            snap_dir / "analytics.duckdb", allowed_root=snap_dir
        )

    def mine(
        self,
        repo_path: Path,
        *,
        anonymize_authors: bool = False,
        session_salt: str | None = None,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> MiningSummary:
        """Mine a Git repository read-only into an isolated DuckDB snapshot."""
        effective_root = state_root if state_root is not None else self.state_root
        miner = PassiveRepoMiner(
            path_shield=self.path_shield,
            anonymize_authors=anonymize_authors,
            session_salt=session_salt,
        )
        return miner.mine(repo_path, db_path=db_path, state_root=effective_root)

    def hotspots(
        self,
        repo_path: Path,
        *,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> list[HotspotMetric]:
        """Compute time-decayed churn and AST complexity hotspots."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        return HotspotCalculator().calculate(target_db)

    def spof_audit(
        self,
        repo_path: Path,
        *,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> list[KnowledgeSiloFinding]:
        """Audit Bus Factor == 1 knowledge silos and architectural SPOFs."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        return SpofSiloDetector().detect(target_db)

    def instant_legacy(
        self,
        repo_path: Path,
        *,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> list[InstantLegacyFinding]:
        """Detect unreviewed high-LOC churn and low-test instant legacy modules."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        return InstantLegacyDetector().detect(target_db)

    def explain(
        self,
        repo_path: Path,
        target: str,
        *,
        strict: bool = True,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> BlackBoxExplanation:
        """Explain a black-box symbol or file with 100% physically verified citations."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        explainer = DeterministicBlackBoxExplainer(verifier=PhysicalCitationVerifier())
        return explainer.explain(repo_path, target_db, target, strict=strict)

    def onboarding_pack(
        self,
        repo_path: Path,
        *,
        top_k: int = 3,
        output_path: Path | None = None,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> OnboardingPackResult:
        """Generate a POP_T_170 PT-BR onboarding dossier with GitHub-safe Mermaid."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        generator = OnboardingPackGenerator(path_shield=self.path_shield)
        return generator.generate(repo_path, target_db, top_k=top_k, output_path=output_path)

    def run_evals(
        self,
        repo_path: Path,
        *,
        catalog_path: Path | None = None,
        export_path: Path | None = None,
        db_path: Path | None = None,
        state_root: Path | None = None,
    ) -> EvalSuiteReport:
        """Run offline eval questions and adversarial red-team probes."""
        target_db = self.resolve_db_path(repo_path, db_path=db_path, state_root=state_root)
        harness = EvalHarness(path_shield=self.path_shield)
        report = harness.run(repo_path, target_db, catalog_path=catalog_path)
        if export_path is not None:
            harness.export_core_engine_report(report, export_path)
        return report
