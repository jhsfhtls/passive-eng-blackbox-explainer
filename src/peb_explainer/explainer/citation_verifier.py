"""Physical citation verifier enforcing 0.0% phantom code citations."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from peb_explainer.explainer.models import BlackBoxExplanation, Claim, CodeCitation
from peb_explainer.miners.git_history import run_readonly_git
from peb_explainer.shield import SecretRedactor


class UnverifiedCitationError(ValueError):
    """Raised when a citation fails physical file, line-bound, or hash checks."""


class PhysicalCitationVerifier:
    """Verifies every CodeCitation against the real Git object at commit_sha."""

    def __init__(self, redactor: SecretRedactor | None = None) -> None:
        self.redactor = redactor or SecretRedactor()

    def read_commit_lines(self, repo_path: Path, commit_sha: str, rel_path: str) -> list[str]:
        """Read normalized lines for rel_path at commit_sha using read-only git show."""
        cleaned_sha = commit_sha.strip()
        cleaned_path = rel_path.strip().replace("\\", "/")
        if not cleaned_sha or not cleaned_path:
            raise UnverifiedCitationError("Citation commit_sha and path must not be empty.")
        if cleaned_path.startswith("/") or Path(cleaned_path).is_absolute():
            raise UnverifiedCitationError(f"Absolute citation path rejected: '{rel_path}'.")
        if ".." in Path(cleaned_path).parts:
            raise UnverifiedCitationError(f"Path traversal in citation rejected: '{rel_path}'.")
        if self.redactor.is_blocked_path(cleaned_path):
            raise UnverifiedCitationError(f"Blocked sensitive citation path: '{rel_path}'.")

        try:
            raw_text = run_readonly_git(repo_path, ["show", f"{cleaned_sha}:{cleaned_path}"])
        except subprocess.CalledProcessError as exc:
            raise UnverifiedCitationError(
                f"Citation target '{cleaned_path}@{cleaned_sha[:8]}' not found in Git history."
            ) from exc

        return raw_text.replace("\r\n", "\n").splitlines()

    def compute_snippet_sha256(self, lines: list[str], start_line: int, end_line: int) -> str:
        """Validate 1-based inclusive line bounds and return SHA-256 of snippet."""
        total_lines = len(lines)
        if start_line < 1 or end_line < start_line or end_line > total_lines:
            raise UnverifiedCitationError(
                f"Citation line span L{start_line}-L{end_line} out of bounds (1..{total_lines})."
            )
        snippet = "\n".join(lines[start_line - 1 : end_line])
        return hashlib.sha256(snippet.encode("utf-8")).hexdigest()

    def verify_citation(self, repo_path: Path, citation: CodeCitation) -> None:
        """Verify file existence, line boundaries, and snippet SHA-256 at commit_sha."""
        lines = self.read_commit_lines(repo_path, citation.commit_sha, citation.path)
        actual_hash = self.compute_snippet_sha256(lines, citation.start_line, citation.end_line)
        if actual_hash != citation.snippet_sha256:
            raise UnverifiedCitationError(
                f"Snippet hash mismatch for {citation.pointer()}: "
                f"expected {citation.snippet_sha256[:12]}, got {actual_hash[:12]}."
            )

    def verify_explanation(
        self, repo_path: Path, explanation: BlackBoxExplanation, *, strict: bool = True
    ) -> BlackBoxExplanation:
        """Verify all claims and citations in an explanation (strict raises, else filters)."""
        verified_claims: list[Claim] = []
        verified_citations = 0
        blocked_claims = explanation.blocked_claims_count

        for claim in explanation.claims:
            if not claim.citations:
                if strict:
                    raise UnverifiedCitationError(
                        f"Claim has zero citations: '{claim.statement_pt_br[:80]}'."
                    )
                blocked_claims += 1
                continue

            claim_ok = True
            for citation in claim.citations:
                try:
                    self.verify_citation(repo_path, citation)
                except UnverifiedCitationError:
                    if strict:
                        raise
                    claim_ok = False
                    break

            if claim_ok:
                verified_claims.append(claim)
                verified_citations += len(claim.citations)
            else:
                blocked_claims += 1

        return BlackBoxExplanation(
            target=explanation.target,
            file_path=explanation.file_path,
            head_sha=explanation.head_sha,
            mode=explanation.mode,
            claims=tuple(verified_claims),
            verified_citations_count=verified_citations,
            blocked_claims_count=blocked_claims,
        )
