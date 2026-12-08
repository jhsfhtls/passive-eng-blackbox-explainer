"""LGPD-compliant deterministic author pseudonymizer using HMAC-SHA256."""

from __future__ import annotations

import hashlib
import hmac
import secrets


class AuthorAnonymizer:
    """Maps contributor identifiers to irreversible HMAC-SHA256 pseudonyms per session."""

    def __init__(self, session_salt: str | None = None) -> None:
        salt = session_salt if session_salt is not None else secrets.token_hex(16)
        if not salt:
            raise ValueError("session_salt must not be empty.")
        self._salt_bytes = salt.encode("utf-8")

    def anonymize(self, identifier: str) -> str:
        """Return deterministic pseudonym for a contributor name or email."""
        normalized = identifier.strip().lower()
        if not normalized:
            raise ValueError("identifier must not be empty.")
        digest = hmac.new(self._salt_bytes, normalized.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"author_{digest[:16]}"

    def anonymize_optional(self, identifier: str | None) -> str | None:
        """Anonymize an optional contributor identifier if present and non-empty."""
        if identifier is None or not identifier.strip():
            return None
        return self.anonymize(identifier)
