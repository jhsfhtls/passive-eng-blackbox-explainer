"""Stateless client path shield (POP_T_154)."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

_PACKAGE_REPO_ROOT = Path(__file__).resolve().parents[3]


class ClientPathViolationError(ValueError):
    """Raised when an output path violates stateless repository isolation."""


@dataclass(frozen=True)
class ClientPathShield:
    """Enforces stateless isolation of DuckDB snapshots, caches, and reports."""

    public_repo_root: Path = _PACKAGE_REPO_ROOT

    def __post_init__(self) -> None:
        object.__setattr__(self, "public_repo_root", self.public_repo_root.resolve())

    def default_state_dir(self) -> Path:
        """Return the default isolated state directory outside the public repository."""
        override = os.environ.get("PEB_STATE_DIR", "").strip()
        base = Path(override) if override else (Path.home() / ".peb-explainer")
        return self.validate_output_path(base)

    def validate_output_path(self, path: Path, *, allowed_root: Path | None = None) -> Path:
        """Validate that output path stays outside public repo and within allowed_root."""
        raw_parts = Path(path).parts
        resolved = path.expanduser().resolve()

        if resolved == self.public_repo_root or resolved.is_relative_to(self.public_repo_root):
            raise ClientPathViolationError(
                f"Output path '{resolved}' is inside public repository '{self.public_repo_root}'."
            )

        if allowed_root is not None:
            resolved_allowed = allowed_root.expanduser().resolve()
            if not resolved.is_relative_to(resolved_allowed):
                raise ClientPathViolationError(
                    f"Path traversal blocked: '{resolved}' escapes '{resolved_allowed}'."
                )
        elif ".." in raw_parts:
            raise ClientPathViolationError(
                f"Unbounded relative path traversal segment '..' rejected in '{path}'."
            )

        return resolved

    def repo_fingerprint(self, repo_path: Path) -> str:
        """Return deterministic 16-char SHA-256 fingerprint for a target repository path."""
        normalized = repo_path.expanduser().resolve().as_posix().lower()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]

    def snapshot_dir_for(self, repo_path: Path, *, state_root: Path | None = None) -> Path:
        """Return validated isolated snapshot directory for a target repository."""
        root = (
            self.validate_output_path(state_root)
            if state_root is not None
            else self.default_state_dir()
        )
        target = root / self.repo_fingerprint(repo_path)
        return self.validate_output_path(target, allowed_root=root)
