"""Black-box lineage graph, deterministic explainer, and physical citation verifier."""

from peb_explainer.explainer.blackbox_explainer import (
    DeterministicBlackBoxExplainer,
    LlmSynthesisFn,
    wrap_untrusted_data,
)
from peb_explainer.explainer.citation_verifier import (
    PhysicalCitationVerifier,
    UnverifiedCitationError,
)
from peb_explainer.explainer.lineage_graph import LineageGraph, TargetNotFoundError
from peb_explainer.explainer.models import (
    BlackBoxExplanation,
    Claim,
    CodeCitation,
    LineageAdr,
    LineageCommit,
    LineageError,
    LineageSymbol,
    SymbolLineage,
)

__all__ = [
    "BlackBoxExplanation",
    "Claim",
    "CodeCitation",
    "DeterministicBlackBoxExplainer",
    "LineageAdr",
    "LineageCommit",
    "LineageError",
    "LineageGraph",
    "LineageSymbol",
    "LlmSynthesisFn",
    "PhysicalCitationVerifier",
    "SymbolLineage",
    "TargetNotFoundError",
    "UnverifiedCitationError",
    "wrap_untrusted_data",
]
