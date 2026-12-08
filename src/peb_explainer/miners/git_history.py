"""Read-only Git history and selective blame miner (allowlist-enforced)."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from peb_explainer.miners.models import BlameAuthorSummary, CommitRecord, FileChangeRecord
from peb_explainer.shield import AuthorAnonymizer, SecretRedactor

ALLOWED_GIT_SUBCOMMANDS: frozenset[str] = frozenset(
    {"rev-parse", "ls-files", "log", "show", "blame"}
)

_TRAILER_PATTERN = re.compile(r"(?im)^(?:reviewed-by|co-authored-by):\s*(.+)$")
_EMAIL_IN_BRACKETS = re.compile(r"<([^<>]+@[^<>]+)>")
_ADR_REF_PATTERN = re.compile(r"\bADR-\d+\b", re.IGNORECASE)


class GitCommandNotAllowedError(PermissionError):
    """Raised when attempting to run a Git subcommand outside the read-only allowlist."""


def run_readonly_git(repo_path: Path, args: Sequence[str], *, timeout_s: float = 30.0) -> str:
    """Execute a strictly allowlisted read-only git subcommand without shell invocation."""
    if not args:
        raise GitCommandNotAllowedError("Empty git command is not allowed.")
    subcommand = args[0]
    if subcommand not in ALLOWED_GIT_SUBCOMMANDS:
        raise GitCommandNotAllowedError(
            f"Git subcommand '{subcommand}' is outside read-only allowlist."
        )
    cmd = ["git", "-C", str(repo_path), *args]
    completed = subprocess.run(
        cmd,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=True,
    )
    return completed.stdout


def _extract_trailer_identities(body: str) -> list[str]:
    identities: list[str] = []
    for match in _TRAILER_PATTERN.finditer(body):
        raw_val = match.group(1).strip()
        email_match = _EMAIL_IN_BRACKETS.search(raw_val)
        identity = email_match.group(1).strip() if email_match else raw_val
        if identity:
            identities.append(identity.lower())
    return list(dict.fromkeys(identities))


def _normalize_contributor(identifier: str, anonymizer: AuthorAnonymizer | None) -> str:
    cleaned = identifier.strip().lower()
    if anonymizer is not None:
        return anonymizer.anonymize(cleaned)
    return cleaned


class GitHistoryMiner:
    """Extracts commit history, churn numstats, trailers, and blame read-only."""

    def verify_repo(self, repo_path: Path) -> Path:
        """Verify target path is a Git checkout or worktree via --git-common-dir."""
        common_dir = run_readonly_git(repo_path, ["rev-parse", "--git-common-dir"]).strip()
        resolved = Path(common_dir)
        if not resolved.is_absolute():
            resolved = (repo_path / resolved).resolve()
        return resolved

    def head_sha(self, repo_path: Path) -> str:
        """Return resolved HEAD commit SHA."""
        return run_readonly_git(repo_path, ["rev-parse", "HEAD"]).strip()

    def list_tracked_files(self, repo_path: Path) -> list[str]:
        """Return sorted tracked repository paths relative to repo root."""
        stdout = run_readonly_git(repo_path, ["ls-files"])
        return sorted(line.strip() for line in stdout.splitlines() if line.strip())

    def mine_commits(
        self,
        repo_path: Path,
        *,
        redactor: SecretRedactor,
        anonymizer: AuthorAnonymizer | None = None,
    ) -> tuple[list[CommitRecord], list[FileChangeRecord], int]:
        """Extract commits and per-file numstat churn with pre-index secret redaction."""
        raw_log = run_readonly_git(
            repo_path,
            [
                "log",
                "--numstat",
                "--date=iso-strict",
                "--format=%x1e%H%x1f%P%x1f%ae%x1f%aI%x1f%s%x1f%b%x1f",
            ],
        )
        commits: list[CommitRecord] = []
        file_changes: list[FileChangeRecord] = []
        total_redactions = 0

        for block in raw_log.split("\x1e"):
            stripped = block.strip()
            if not stripped:
                continue
            parts = stripped.split("\x1f", maxsplit=6)
            if len(parts) < 7:
                continue
            sha, parents_raw, author_email, authored_at, raw_subject, body, numstat_tail = parts
            parent_count = len([p for p in parents_raw.split() if p.strip()])
            sanitized_subject, red_count = redactor.redact_text(raw_subject, redact_emails=True)
            total_redactions += red_count

            reviewer_ids = tuple(
                _normalize_contributor(rev, anonymizer)
                for rev in _extract_trailer_identities(body)
            )
            adr_refs = tuple(
                dict.fromkeys(
                    m.group(0).upper()
                    for m in _ADR_REF_PATTERN.finditer(f"{raw_subject}\n{body}")
                )
            )

            commits.append(
                CommitRecord(
                    sha=sha.strip(), parent_count=parent_count, is_merge=parent_count > 1,
                    is_revert=raw_subject.strip().lower().startswith("revert"),
                    author_id=_normalize_contributor(author_email, anonymizer),
                    authored_at=authored_at.strip(), subject=sanitized_subject.strip(),
                    reviewers=reviewer_ids, adr_refs=adr_refs,
                )
            )

            for stat_line in numstat_tail.splitlines():
                cols = stat_line.split("\t")
                if len(cols) != 3:
                    continue
                added_raw, deleted_raw, rel_path = cols[0].strip(), cols[1].strip(), cols[2].strip()
                if added_raw == "-" or deleted_raw == "-" or redactor.is_blocked_path(rel_path):
                    continue
                file_changes.append(
                    FileChangeRecord(sha.strip(), rel_path, int(added_raw), int(deleted_raw))
                )

        return commits, file_changes, total_redactions

    def mine_blame(
        self,
        repo_path: Path,
        rel_paths: Sequence[str],
        *,
        anonymizer: AuthorAnonymizer | None = None,
    ) -> list[BlameAuthorSummary]:
        """Compute per-file line ownership summaries using git blame --line-porcelain."""
        summaries: list[BlameAuthorSummary] = []

        for rel_path in rel_paths:
            stdout = run_readonly_git(repo_path, ["blame", "--line-porcelain", "--", rel_path])
            if not stdout.strip():
                continue

            counts: Counter[str] = Counter()
            for line in stdout.splitlines():
                if not line.startswith("author-mail "):
                    continue
                raw_email = line[len("author-mail ") :].strip().strip("<>")
                if not raw_email:
                    continue
                counts[_normalize_contributor(raw_email, anonymizer)] += 1

            total_lines = sum(counts.values())
            if total_lines == 0:
                continue

            for author_id, line_count in sorted(counts.items()):
                summaries.append(
                    BlameAuthorSummary(
                        file_path=rel_path,
                        author_id=author_id,
                        line_count=line_count,
                        total_lines=total_lines,
                        ownership_ratio=round(line_count / total_lines, 4),
                    )
                )

        return summaries
