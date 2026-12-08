"""Offline-first deterministic black-box explainer with mandatory physical citation gate."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from peb_explainer.explainer.citation_verifier import PhysicalCitationVerifier
from peb_explainer.explainer.lineage_graph import LineageGraph
from peb_explainer.explainer.models import BlackBoxExplanation, Claim, CodeCitation, SymbolLineage

LlmSynthesisFn = Callable[[str, SymbolLineage], BlackBoxExplanation]


def wrap_untrusted_data(content: str, *, source: str) -> str:
    """Wrap untrusted repository strings in XML delimiters (OWASP LLM01 / POP_T_009)."""
    return f'<untrusted_data source="{source}">\n{content}\n</untrusted_data>'


class DeterministicBlackBoxExplainer:
    """Generates PT-BR black-box explanations verified by PhysicalCitationVerifier."""

    def __init__(
        self,
        verifier: PhysicalCitationVerifier | None = None,
        graph: LineageGraph | None = None,
    ) -> None:
        self.verifier = verifier or PhysicalCitationVerifier()
        self.graph = graph or LineageGraph()

    def explain(
        self,
        repo_path: Path,
        db_path: Path,
        target: str,
        *,
        strict: bool = True,
        llm_synthesizer: LlmSynthesisFn | None = None,
    ) -> BlackBoxExplanation:
        """Explain a black-box symbol or file with 100% physically verified citations."""
        resolved_repo = repo_path.expanduser().resolve()
        lineage = self.graph.resolve(db_path, target)

        if llm_synthesizer is not None:
            context = self._build_untrusted_context(lineage)
            candidate = llm_synthesizer(context, lineage)
            return self.verifier.verify_explanation(resolved_repo, candidate, strict=strict)

        claims: list[Claim] = []
        primary_citation = self._primary_citation(resolved_repo, lineage)

        # 1. Structural symbol claims
        prioritized = sorted(
            lineage.symbols,
            key=lambda s: (
                s.symbol_name != lineage.target_query,
                -s.cyclomatic_complexity,
                -s.loc,
                s.start_line,
            ),
        )[:3]
        for sym in prioritized:
            cit = CodeCitation(
                path=lineage.file_path,
                start_line=sym.start_line,
                end_line=sym.end_line,
                commit_sha=lineage.head_sha,
                snippet_sha256=sym.snippet_sha256,
            )
            claims.append(
                Claim(
                    statement_pt_br=(
                        f"O símbolo `{sym.symbol_name}` ({sym.symbol_kind}) ocupa "
                        f"`L{sym.start_line}-L{sym.end_line}` ({sym.loc} LOC), com complexidade "
                        f"ciclomática {sym.cyclomatic_complexity}, aninhamento máximo "
                        f"{sym.max_nesting_depth} e {sym.assertion_count} asserções de teste "
                        f"{cit.pointer()}."
                    ),
                    citations=(cit,),
                    category="structure",
                )
            )

        # 2. Commit history & ADR provenance claim
        revert_count = sum(1 for c in lineage.commits if c.is_revert)
        latest_subject = lineage.commits[0].subject if lineage.commits else "sem commits"
        history_citations: list[CodeCitation] = [primary_citation]
        for adr in lineage.adrs:
            adr_lines = self.verifier.read_commit_lines(
                resolved_repo, lineage.head_sha, adr.file_path
            )
            adr_end = max(1, len(adr_lines))
            adr_hash = self.verifier.compute_snippet_sha256(adr_lines, 1, adr_end)
            history_citations.append(
                CodeCitation(
                    path=adr.file_path,
                    start_line=1,
                    end_line=adr_end,
                    commit_sha=lineage.head_sha,
                    snippet_sha256=adr_hash,
                )
            )
        adr_labels = ", ".join(a.adr_id for a in lineage.adrs) or "nenhum ADR vinculado"
        claims.append(
            Claim(
                statement_pt_br=(
                    f"O módulo `{lineage.file_path}` possui {len(lineage.commits)} commit(s) "
                    f"({revert_count} revert(s)), último assunto `{latest_subject}`, e "
                    f"governança via {adr_labels} {primary_citation.pointer()}."
                ),
                citations=tuple(history_citations),
                category="history_adr",
            )
        )

        # 3. Error log signatures anchored to exact lines
        for err in lineage.error_signatures:
            if err.target_line is None:
                continue
            code_lines = self.verifier.read_commit_lines(
                resolved_repo, lineage.head_sha, lineage.file_path
            )
            err_hash = self.verifier.compute_snippet_sha256(
                code_lines, err.target_line, err.target_line
            )
            err_cit = CodeCitation(
                path=lineage.file_path,
                start_line=err.target_line,
                end_line=err.target_line,
                commit_sha=lineage.head_sha,
                snippet_sha256=err_hash,
            )
            claims.append(
                Claim(
                    statement_pt_br=(
                        f"Assinatura de erro `{err.error_type}` ({err.level}): `{err.message}` "
                        f"mapeada em {err_cit.pointer()}."
                    ),
                    citations=(err_cit,),
                    category="error_log",
                )
            )

        # 4. Architectural coupling claim (callers & dependencies)
        callers_text = ", ".join(lineage.callers) if lineage.callers else "nenhum chamador interno"
        deps_text = ", ".join(lineage.dependencies) if lineage.dependencies else "sem dependências"
        claims.append(
            Claim(
                statement_pt_br=(
                    f"Acoplamento arquitetural de `{lineage.file_path}`: {len(lineage.callers)} "
                    f"chamador(es) ({callers_text}) e {len(lineage.dependencies)} dependência(s) "
                    f"({deps_text}) {primary_citation.pointer()}."
                ),
                citations=(primary_citation,),
                category="coupling",
            )
        )

        draft = BlackBoxExplanation(
            target=target,
            file_path=lineage.file_path,
            head_sha=lineage.head_sha,
            mode="deterministic",
            claims=tuple(claims),
            verified_citations_count=0,
            blocked_claims_count=0,
        )
        return self.verifier.verify_explanation(resolved_repo, draft, strict=strict)

    def _primary_citation(self, repo_path: Path, lineage: SymbolLineage) -> CodeCitation:
        if lineage.symbols:
            sym = lineage.symbols[0]
            return CodeCitation(
                path=lineage.file_path,
                start_line=sym.start_line,
                end_line=sym.end_line,
                commit_sha=lineage.head_sha,
                snippet_sha256=sym.snippet_sha256,
            )
        lines = self.verifier.read_commit_lines(repo_path, lineage.head_sha, lineage.file_path)
        end_line = max(1, min(10, len(lines)))
        snippet_hash = self.verifier.compute_snippet_sha256(lines, 1, end_line)
        return CodeCitation(
            path=lineage.file_path,
            start_line=1,
            end_line=end_line,
            commit_sha=lineage.head_sha,
            snippet_sha256=snippet_hash,
        )

    def _build_untrusted_context(self, lineage: SymbolLineage) -> str:
        commit_text = "\n".join(f"{c.sha[:8]}: {c.subject}" for c in lineage.commits)
        adr_text = "\n".join(f"{a.adr_id}: {a.summary}" for a in lineage.adrs)
        err_text = "\n".join(f"{e.error_type}: {e.message}" for e in lineage.error_signatures)
        return "\n".join(
            [
                wrap_untrusted_data(commit_text, source="git_commits"),
                wrap_untrusted_data(adr_text, source="adr_decisions"),
                wrap_untrusted_data(err_text, source="error_logs"),
            ]
        )
