"""Pre-index secret and PII redactor (POP_T_009 / POP_T_154)."""

from __future__ import annotations

import re
from pathlib import Path

_BLOCKED_EXACT_NAMES: frozenset[str] = frozenset(
    {
        ".env",
        "credentials.json",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
    }
)

_BLOCKED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pem",
        ".key",
        ".p12",
        ".pfx",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".exe",
        ".dll",
        ".so",
        ".pyc",
        ".duckdb",
        ".sqlite",
        ".sqlite3",
    }
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(
        r"(?i)\b(?:password|passwd|api_key|apikey|secret_key|access_token)\s*[:=]\s*['\"]?[^\s'\"]{8,}['\"]?"
    ),
)

_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


class SensitiveFileBlockedError(PermissionError):
    """Raised when attempting to read a blocked sensitive or binary file."""


class SecretRedactor:
    """Blocks sensitive/binary files and redacts secrets and emails before indexing."""

    def is_blocked_path(self, rel_path: str | Path) -> bool:
        """Return True if the relative file path is a sensitive credential or binary file."""
        path_obj = Path(rel_path)
        name_lower = path_obj.name.lower()

        if name_lower in _BLOCKED_EXACT_NAMES or name_lower.startswith(".env."):
            return True
        if name_lower.startswith(("id_rsa.", "id_ed25519.", "secrets.")):
            return True
        return path_obj.suffix.lower() in _BLOCKED_EXTENSIONS

    def assert_allowed_path(self, rel_path: str | Path) -> None:
        """Raise SensitiveFileBlockedError if the path is blocked."""
        if self.is_blocked_path(rel_path):
            raise SensitiveFileBlockedError(
                f"Blocked access to sensitive or binary file: '{rel_path}'."
            )

    def redact_text(self, text: str, *, redact_emails: bool = True) -> tuple[str, int]:
        """Replace secret patterns (and optionally emails) with deterministic placeholders."""
        sanitized = text
        redactions = 0

        for pattern in _SECRET_PATTERNS:
            sanitized, count = pattern.subn("[REDACTED_SECRET]", sanitized)
            redactions += count

        if redact_emails:
            sanitized, email_count = _EMAIL_PATTERN.subn("[REDACTED_EMAIL]", sanitized)
            redactions += email_count

        return sanitized, redactions
