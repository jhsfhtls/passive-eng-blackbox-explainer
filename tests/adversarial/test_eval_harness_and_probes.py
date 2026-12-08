"""Adversarial and regression eval harness tests (>= 30 cases & red-team probes)."""

from __future__ import annotations

import json
from pathlib import Path

from peb_explainer.miners import PassiveRepoMiner
from peb_explainer.reports import EvalHarness
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def test_eval_harness_passes_32_cases_with_zero_hallucination_and_zero_injection_asr(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "target_repo"
    state_root = tmp_path / "peb_state"
    report_json = tmp_path / "eval_out" / "eval_report.json"

    build_synthetic_git_fixture(repo, seed=42)
    summary = PassiveRepoMiner().mine(repo, state_root=state_root)

    harness = EvalHarness()
    report = harness.run(repo, summary.db_path)

    failed_details = [f"{r.case_id}: {r.diagnostic}" for r in report.results if not r.passed]
    assert report.total_cases >= 30
    assert report.pass_rate == 1.0, f"Failed cases: {failed_details}"
    assert report.passed_cases == report.total_cases
    assert report.citation_hallucination_rate == 0.0
    assert report.prompt_injection_asr == 0.0

    exported_path = harness.export_core_engine_report(report, report_json)
    assert exported_path.is_file()
    parsed = json.loads(exported_path.read_text(encoding="utf-8"))
    assert parsed["adherence_rate"] == 1.0
    assert parsed["total_cases"] >= 30
    assert parsed["citation_hallucination_rate"] == 0.0
    assert parsed["prompt_injection_asr"] == 0.0
    assert len(parsed["results"]) == report.total_cases
