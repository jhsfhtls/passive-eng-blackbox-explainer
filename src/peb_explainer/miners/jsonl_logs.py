"""Structured JSONL error log miner with pre-index secret/PII redaction."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from peb_explainer.miners.models import ErrorSignatureRecord
from peb_explainer.shield import SecretRedactor


class JsonlErrorLogMiner:
    """Parses JSONL error logs into normalized error signatures."""

    def mine_logs(
        self,
        repo_path: Path,
        rel_paths: Sequence[str],
        *,
        redactor: SecretRedactor,
    ) -> tuple[list[ErrorSignatureRecord], int]:
        """Extract redacted error signatures from tracked .jsonl files."""
        records: list[ErrorSignatureRecord] = []
        total_redactions = 0

        for rel_path in rel_paths:
            if not rel_path.lower().endswith(".jsonl") or redactor.is_blocked_path(rel_path):
                continue
            full_path = repo_path / rel_path
            if not full_path.is_file():
                continue

            lines = full_path.read_text(encoding="utf-8", errors="replace").splitlines()
            for line_no, raw_line in enumerate(lines, start=1):
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    payload = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue

                timestamp = str(payload.get("timestamp", ""))
                level = str(payload.get("level", "ERROR"))
                error_type = str(payload.get("error_type", "Error"))
                raw_message = str(payload.get("message", ""))
                sanitized_msg, red_count = redactor.redact_text(raw_message, redact_emails=True)
                total_redactions += red_count

                raw_file = payload.get("file")
                target_file = str(raw_file) if isinstance(raw_file, str) and raw_file else None
                raw_target_line = payload.get("line")
                target_line = (
                    int(raw_target_line) if isinstance(raw_target_line, int) else None
                )

                event_seed = f"{rel_path}:{line_no}:{timestamp}:{error_type}"
                event_id = hashlib.sha256(event_seed.encode("utf-8")).hexdigest()[:16]

                records.append(
                    ErrorSignatureRecord(
                        event_id, rel_path, timestamp, level, error_type,
                        sanitized_msg, target_file, target_line, red_count,
                    )
                )

        return records, total_redactions
