"""ADR Markdown and CODEOWNERS miner."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from peb_explainer.miners.models import AdrRecord, CodeOwnerRecord
from peb_explainer.shield import AuthorAnonymizer, SecretRedactor

_ADR_ID_PATTERN = re.compile(r"\bADR-\d+\b", re.IGNORECASE)
_STATUS_PATTERN = re.compile(r"(?im)^[-*\s]*\**status\**\s*:\s*\**\s*([^\r\n*]+)")
_BACKTICK_PATH_PATTERN = re.compile(r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9_]+)`")


class AdrDocMiner:
    """Indexes Architecture Decision Records and CODEOWNERS rules."""

    def mine_adrs(
        self,
        repo_path: Path,
        rel_paths: Sequence[str],
        *,
        redactor: SecretRedactor,
    ) -> tuple[list[AdrRecord], int]:
        """Parse tracked Markdown ADRs with pre-index secret redaction."""
        records: list[AdrRecord] = []
        total_redactions = 0

        for rel_path in rel_paths:
            lower = rel_path.lower()
            if not (lower.endswith(".md") and ("adr/" in lower or "/adr-" in lower)):
                continue
            full_path = repo_path / rel_path
            if not full_path.is_file():
                continue

            raw_text = full_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            sanitized, red_count = redactor.redact_text(raw_text, redact_emails=True)
            total_redactions += red_count

            id_match = _ADR_ID_PATTERN.search(f"{rel_path}\n{sanitized}")
            adr_id = id_match.group(0).upper() if id_match else Path(rel_path).stem.upper()

            title = Path(rel_path).stem
            summary_lines: list[str] = []
            for line in sanitized.splitlines():
                stripped = line.strip()
                if stripped.startswith("# ") and title == Path(rel_path).stem:
                    title = stripped[2:].strip()
                    continue
                if stripped and not stripped.startswith(("#", "-", "*")):
                    summary_lines.append(stripped)

            status_match = _STATUS_PATTERN.search(sanitized)
            status = status_match.group(1).strip() if status_match else "Unknown"
            referenced_paths = tuple(
                dict.fromkeys(_BACKTICK_PATH_PATTERN.findall(sanitized))
            )
            summary = " ".join(summary_lines)[:400]

            records.append(
                AdrRecord(adr_id, rel_path, title, status, referenced_paths, summary)
            )

        return records, total_redactions

    def mine_codeowners(
        self,
        repo_path: Path,
        rel_paths: Sequence[str],
        *,
        anonymizer: AuthorAnonymizer | None = None,
    ) -> list[CodeOwnerRecord]:
        """Parse CODEOWNERS files into normalized ownership rules."""
        records: list[CodeOwnerRecord] = []
        for rel_path in rel_paths:
            if Path(rel_path).name != "CODEOWNERS":
                continue
            full_path = repo_path / rel_path
            if not full_path.is_file():
                continue
            for raw_line in full_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                tokens = line.split()
                if len(tokens) < 2:
                    continue
                pattern = tokens[0]
                owners = tuple(
                    anonymizer.anonymize(owner) if anonymizer is not None else owner.lower()
                    for owner in tokens[1:]
                )
                records.append(CodeOwnerRecord(pattern=pattern, owners=owners))
        return records
