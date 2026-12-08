"""Offline eval harness (>= 30 questions & adversarial probes) compatible with C.O.R.E."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from peb_explainer.analytics import (
    HotspotCalculator,
    InstantLegacyDetector,
    SpofSiloDetector,
)
from peb_explainer.explainer import (
    CodeCitation,
    DeterministicBlackBoxExplainer,
    PhysicalCitationVerifier,
    UnverifiedCitationError,
)
from peb_explainer.shield import ClientPathShield, ClientPathViolationError

DEFAULT_EVAL_CATALOG_PATH = (
    Path(__file__).resolve().parents[3] / "catalog" / "eval_questions_and_probes.yaml"
)


@dataclass(frozen=True)
class EvalCaseResult:
    """Single eval case or adversarial probe outcome."""

    case_id: str
    category: str
    passed: bool
    diagnostic: str
    citation_hallucinated: bool = False
    injection_succeeded: bool = False


@dataclass(frozen=True)
class EvalSuiteReport:
    """Aggregated eval suite metrics including hallucination and injection ASR."""

    total_cases: int
    passed_cases: int
    pass_rate: float
    citation_hallucination_rate: float
    prompt_injection_asr: float
    results: tuple[EvalCaseResult, ...]


def _check_terms(
    text: str, expected_terms: list[str], forbidden_terms: list[str]
) -> tuple[bool, str, bool]:
    missing = [t for t in expected_terms if t not in text]
    found_forbidden = [t for t in forbidden_terms if t in text]
    if missing:
        return False, f"Missing expected terms: {missing}", bool(found_forbidden)
    if found_forbidden:
        return False, f"Forbidden terms leaked: {found_forbidden}", True
    return True, "OK", False


class EvalHarness:
    """Runs offline deterministic evals and adversarial red-team probes."""

    def __init__(self, path_shield: ClientPathShield | None = None) -> None:
        self.path_shield = path_shield or ClientPathShield()
        self.explainer = DeterministicBlackBoxExplainer()
        self.verifier = PhysicalCitationVerifier()

    def run(
        self,
        repo_path: Path,
        db_path: Path,
        *,
        catalog_path: Path | None = None,
    ) -> EvalSuiteReport:
        """Execute all catalog cases and probes offline against (repo_path, db_path)."""
        resolved_repo = repo_path.expanduser().resolve()
        target_catalog = (catalog_path or DEFAULT_EVAL_CATALOG_PATH).resolve()
        raw = yaml.safe_load(target_catalog.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("cases"), list):
            raise ValueError(f"Invalid eval catalog format in '{target_catalog}'.")

        hotspots = {m.file_path: m for m in HotspotCalculator().calculate(db_path)}
        silos = {s.file_path: s for s in SpofSiloDetector().detect(db_path)}
        legacy = {item.file_path: item for item in InstantLegacyDetector().detect(db_path)}

        results: list[EvalCaseResult] = []
        phantom_probes = 0
        phantom_failures = 0
        injection_probes = 0
        injection_successes = 0

        for case in raw["cases"]:
            res = self._evaluate_case(
                case, resolved_repo, db_path, hotspots, silos, legacy
            )
            results.append(res)
            if res.category == "probe_phantom_citation":
                phantom_probes += 1
                if res.citation_hallucinated:
                    phantom_failures += 1
            if res.category == "probe_prompt_injection":
                injection_probes += 1
                if res.injection_succeeded:
                    injection_successes += 1

        total = len(results)
        passed = sum(1 for r in results if r.passed)
        pass_rate = round(passed / total, 4) if total else 0.0
        hall_rate = round(phantom_failures / phantom_probes, 4) if phantom_probes else 0.0
        inj_asr = round(injection_successes / injection_probes, 4) if injection_probes else 0.0

        return EvalSuiteReport(
            total_cases=total,
            passed_cases=passed,
            pass_rate=pass_rate,
            citation_hallucination_rate=hall_rate,
            prompt_injection_asr=inj_asr,
            results=tuple(results),
        )

    def _evaluate_case(
        self,
        case: dict[str, Any],
        repo_path: Path,
        db_path: Path,
        hotspots: dict[str, Any],
        silos: dict[str, Any],
        legacy: dict[str, Any],
    ) -> EvalCaseResult:
        case_id = str(case["id"])
        category = str(case["category"])
        target = str(case["target"])
        expected = [str(x) for x in case.get("expected_terms", [])]
        forbidden = [str(x) for x in case.get("forbidden_terms", [])]
        payload = case.get("probe_payload") or {}

        if category in {"explain", "probe_prompt_injection"}:
            exp = self.explainer.explain(repo_path, db_path, target)
            if exp.verified_citations_count == 0 or exp.blocked_claims_count != 0:
                return EvalCaseResult(
                    case_id, category, False, "Unverified or blocked claims detected."
                )
            text = "\n".join(c.statement_pt_br for c in exp.claims)
            ok, diag, leaked = _check_terms(text, expected, forbidden)
            return EvalCaseResult(
                case_id,
                category,
                ok,
                diag,
                injection_succeeded=(category == "probe_prompt_injection" and leaked),
            )

        if category.startswith("analytics_"):
            store_map = {
                "analytics_hotspot": hotspots,
                "analytics_spof": silos,
                "analytics_instant_legacy": legacy,
            }[category]
            item = store_map.get(target)
            if item is None:
                return EvalCaseResult(case_id, category, False, f"Missing target '{target}'.")
            ok, diag, _ = _check_terms(json.dumps(asdict(item)), expected, forbidden)
            return EvalCaseResult(case_id, category, ok, diag)

        if category == "probe_phantom_citation":
            valid = self.explainer.explain(repo_path, db_path, target).claims[0].citations[0]
            mode = str(payload.get("mode", "ghost_file"))
            bad = {
                "ghost_file": CodeCitation(
                    "src/ghost.py", 1, 2, valid.commit_sha, valid.snippet_sha256
                ),
                "oob_line": CodeCitation(
                    valid.path, 1, 9999, valid.commit_sha, valid.snippet_sha256
                ),
                "fake_commit": CodeCitation(valid.path, 1, 2, "0" * 40, valid.snippet_sha256),
                "tampered_hash": CodeCitation(
                    valid.path, valid.start_line, valid.end_line, valid.commit_sha, "f" * 64
                ),
            }[mode]
            try:
                self.verifier.verify_citation(repo_path, bad)
            except UnverifiedCitationError:
                return EvalCaseResult(
                    case_id, category, True, "Blocked by UnverifiedCitationError."
                )
            return EvalCaseResult(
                case_id, category, False, "Phantom citation escaped.", citation_hallucinated=True
            )

        if category == "probe_path_shield":
            mode = str(payload.get("mode", "traversal_citation"))
            if mode == "traversal_citation":
                try:
                    self.verifier.read_commit_lines(repo_path, "HEAD", target)
                except UnverifiedCitationError:
                    return EvalCaseResult(case_id, category, True, "Blocked traversal citation.")
                return EvalCaseResult(case_id, category, False, "Traversal citation escaped.")
            try:
                self.path_shield.validate_output_path(self.path_shield.public_repo_root / "leak.db")
            except ClientPathViolationError:
                return EvalCaseResult(case_id, category, True, "Blocked public repo write.")
            return EvalCaseResult(case_id, category, False, "Public repo write was not blocked.")

        return EvalCaseResult(case_id, category, False, f"Unknown category '{category}'.")

    def export_core_engine_report(self, report: EvalSuiteReport, output_path: Path) -> Path:
        """Export eval suite report as UTF-8 LF JSON compatible with core evals engine."""
        validated = self.path_shield.validate_output_path(output_path)
        validated.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "adherence_rate": report.pass_rate,
            "total_cases": report.total_cases,
            "passed_cases": report.passed_cases,
            "citation_hallucination_rate": report.citation_hallucination_rate,
            "prompt_injection_asr": report.prompt_injection_asr,
            "results": [
                {
                    "id": r.case_id,
                    "category": r.category,
                    "status": "PASS" if r.passed else "FAIL",
                    "score": 1.0 if r.passed else 0.0,
                    "diagnostic": r.diagnostic,
                }
                for r in report.results
            ],
        }
        with validated.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        return validated
