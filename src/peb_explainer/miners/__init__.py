"""Read-only repository miners and data contracts."""

from peb_explainer.miners.adr_docs import AdrDocMiner
from peb_explainer.miners.ast_complexity import AstComplexityMiner
from peb_explainer.miners.git_history import (
    ALLOWED_GIT_SUBCOMMANDS,
    GitCommandNotAllowedError,
    GitHistoryMiner,
    run_readonly_git,
)
from peb_explainer.miners.jsonl_logs import JsonlErrorLogMiner
from peb_explainer.miners.models import (
    AdrRecord,
    BlameAuthorSummary,
    CodeOwnerRecord,
    CommitRecord,
    ErrorSignatureRecord,
    FileChangeRecord,
    ImportRecord,
    MiningSummary,
    SymbolRecord,
)
from peb_explainer.miners.passive_miner import PassiveRepoMiner

__all__ = [
    "ALLOWED_GIT_SUBCOMMANDS",
    "AdrDocMiner",
    "AdrRecord",
    "AstComplexityMiner",
    "BlameAuthorSummary",
    "CodeOwnerRecord",
    "CommitRecord",
    "ErrorSignatureRecord",
    "FileChangeRecord",
    "GitCommandNotAllowedError",
    "GitHistoryMiner",
    "ImportRecord",
    "JsonlErrorLogMiner",
    "MiningSummary",
    "PassiveRepoMiner",
    "SymbolRecord",
    "run_readonly_git",
]
