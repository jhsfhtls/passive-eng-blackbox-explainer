"""Unit tests for deterministic synthetic Git fixture and risk catalog."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def test_synthetic_git_fixture_is_deterministic_and_complete(tmp_path: Path) -> None:
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"

    manifest_a = build_synthetic_git_fixture(repo_a, seed=42)
    manifest_b = build_synthetic_git_fixture(repo_b, seed=42)

    assert len(manifest_a.commit_shas) == 7
    assert manifest_a.commit_shas == manifest_b.commit_shas

    status = subprocess.run(
        ["git", "-C", str(repo_a), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert status.stdout.strip() == ""

    for rel in (
        manifest_a.silo_file,
        manifest_a.instant_legacy_file,
        manifest_a.healthy_file,
        manifest_a.adr_file,
        manifest_a.error_log_file,
        "CODEOWNERS",
    ):
        assert (repo_a / rel).is_file()

    log_lines = (repo_a / manifest_a.error_log_file).read_text(encoding="utf-8").splitlines()
    assert len(log_lines) == 3
    for raw_line in log_lines:
        record = json.loads(raw_line)
        target_file = repo_a / record["file"]
        total_lines = len(target_file.read_text(encoding="utf-8").splitlines())
        assert 1 <= int(record["line"]) <= total_lines


def test_risk_weights_catalog_schema() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    catalog_path = repo_root / "catalog" / "risk_weights.yaml"
    data = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))

    assert isinstance(data, dict)
    assert set(data.keys()) >= {"version", "hotspot", "knowledge_silo", "instant_legacy"}
    assert data["knowledge_silo"]["primary_author_ownership_threshold"] == 0.85
    assert data["instant_legacy"]["churn_window_days"] == 14
