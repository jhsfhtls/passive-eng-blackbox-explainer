"""POP_T_170 PT-BR Onboarding Pack generator with GitHub-safe Mermaid diagrams."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import duckdb

from peb_explainer.analytics import (
    HotspotCalculator,
    InstantLegacyDetector,
    SpofSiloDetector,
)
from peb_explainer.analytics._helpers import file_to_module, is_production_code
from peb_explainer.explainer import BlackBoxExplanation, DeterministicBlackBoxExplainer
from peb_explainer.shield import ClientPathShield

_HEX_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{3,6}\b")
_FORBIDDEN_MERMAID_RE = re.compile(r"(?i)\b(?:classDef|style)\b|<(?:script|div|span)\b")


@dataclass(frozen=True)
class OnboardingPackResult:
    """Generated POP_T_170 dossier with verified citations and GitHub-safe Mermaid."""

    markdown: str
    mermaid_diagram: str
    verified_citations_count: int
    hotspot_count: int
    spof_count: int
    instant_legacy_count: int
    output_path: Path | None


def validate_github_safe_mermaid(diagram: str) -> None:
    """Validate Mermaid flowchart syntax without classDef, hex colors, or HTML tags."""
    stripped = diagram.strip()
    if not stripped.startswith(("flowchart TD", "flowchart LR")):
        raise ValueError("Mermaid diagram must start with 'flowchart TD' or 'flowchart LR'.")
    if _FORBIDDEN_MERMAID_RE.search(stripped):
        raise ValueError("Mermaid diagram contains forbidden classDef, style, or HTML tag.")
    if _HEX_COLOR_RE.search(stripped):
        raise ValueError("Mermaid diagram must not contain inline hex colors.")


def _node_id(label: str) -> str:
    return "N_" + re.sub(r"[^A-Za-z0-9_]", "_", label)


class OnboardingPackGenerator:
    """Builds a 5-pillar POP_T_170 onboarding dossier in PT-BR from DuckDB + Git."""

    def __init__(self, path_shield: ClientPathShield | None = None) -> None:
        self.path_shield = path_shield or ClientPathShield()

    def generate(
        self,
        repo_path: Path,
        db_path: Path,
        *,
        top_k: int = 3,
        output_path: Path | None = None,
    ) -> OnboardingPackResult:
        """Generate a verified PT-BR onboarding dossier and optional file output."""
        resolved_repo = repo_path.expanduser().resolve()
        hotspots = HotspotCalculator().calculate(db_path)
        silos = SpofSiloDetector().detect(db_path)
        legacy = InstantLegacyDetector().detect(db_path)

        mermaid_diagram = self._build_mermaid(db_path)
        validate_github_safe_mermaid(mermaid_diagram)

        explainer = DeterministicBlackBoxExplainer()
        explanations: list[BlackBoxExplanation] = [
            explainer.explain(resolved_repo, db_path, hs.file_path)
            for hs in hotspots[: max(1, top_k)]
        ]

        verified_citations = sum(e.verified_citations_count for e in explanations)
        spof_count = sum(1 for s in silos if s.is_spof)
        legacy_count = sum(1 for item in legacy if item.is_instant_legacy)

        sections = [
            f"# Dossie de Onboarding Tecnico (`POP_T_170`) — `{resolved_repo.name}`",
            "",
            "## 1. Requisitos e Scorecard Executivo",
            f"- **Hotspots avaliados:** {len(hotspots)}",
            f"- **SPOFs (Bus Factor == 1 & fan-in >= 2):** {spof_count}",
            f"- **Modulos Instant AI Legacy:** {legacy_count}",
            f"- **Citacoes fisicas verificadas (`0.0%` alucinacao):** {verified_citations}",
            "",
            "## 2. Arquitetura, Dependencias e ADRs",
            "```mermaid",
            mermaid_diagram,
            "```",
            "",
            "## 3. Estrutura, Gargalos, SPOFs e Legado Instantaneo",
            "| Arquivo | Hotspot | Risco | Silo / SPOF | Instant Legacy |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]

        silo_map = {s.file_path: s for s in silos}
        legacy_map = {item.file_path: item for item in legacy}
        for hs in hotspots:
            s_flag = "SPOF" if silo_map.get(hs.file_path) and silo_map[hs.file_path].is_spof else (
                "Silo" if silo_map.get(hs.file_path) and silo_map[hs.file_path].is_knowledge_silo
                else "OK"
            )
            l_flag = "SIM" if (
                legacy_map.get(hs.file_path) and legacy_map[hs.file_path].is_instant_legacy
            ) else "NAO"
            sections.append(
                f"| `{hs.file_path}` | {hs.hotspot_score:.2f} | {hs.risk_level} "
                f"| {s_flag} | {l_flag} |"
            )

        sections.extend(["", "## 4. Explicacoes Auditaveis de Caixas-Pretas"])
        for exp in explanations:
            sections.append(f"### `{exp.file_path}` (`{exp.head_sha[:8]}`)")
            for claim in exp.claims:
                sections.append(f"- {claim.statement_pt_br}")
            sections.append("")

        sections.extend(
            [
                "## 5. Setup Local e Verificacao Offline (`USD 0.00`)",
                "- Execucao deterministica offline via `PassiveRepoMiner` + `DuckDbStore`.",
                "- Estado isolado em `~/.peb-explainer/` protegido por `ClientPathShield`.",
            ]
        )

        markdown = "\n".join(sections).rstrip() + "\n"
        written_path: Path | None = None
        if output_path is not None:
            validated = self.path_shield.validate_output_path(output_path)
            validated.parent.mkdir(parents=True, exist_ok=True)
            with validated.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(markdown)
            written_path = validated

        return OnboardingPackResult(
            markdown=markdown,
            mermaid_diagram=mermaid_diagram,
            verified_citations_count=verified_citations,
            hotspot_count=len(hotspots),
            spof_count=spof_count,
            instant_legacy_count=legacy_count,
            output_path=written_path,
        )

    def _build_mermaid(self, db_path: Path) -> str:
        lines = ["flowchart TD"]
        with duckdb.connect(str(db_path), read_only=True) as conn:
            blame_rows = conn.execute(
                "SELECT DISTINCT file_path FROM file_blame_summary"
            ).fetchall()
            prod_files = [
                str(r[0]) for r in blame_rows if is_production_code(str(r[0]))
            ]
            mod_to_file = {file_to_module(fp): fp for fp in prod_files}
            imp_rows = conn.execute(
                "SELECT DISTINCT source_file, target_module, imported_name FROM imports"
            ).fetchall()
            adr_rows = conn.execute(
                "SELECT adr_id, title FROM adr_decisions ORDER BY adr_id ASC"
            ).fetchall()

        edges: set[str] = set()
        for src_raw, mod_raw, name_raw in imp_rows:
            src = str(src_raw)
            if not is_production_code(src):
                continue
            target = mod_to_file.get(str(mod_raw)) or mod_to_file.get(f"{mod_raw}.{name_raw}")
            if target and target != src:
                edges.add(f'    {_node_id(src)}["{src}"] --> {_node_id(target)}["{target}"]')

        for adr_id_raw, title_raw in adr_rows:
            adr_id = str(adr_id_raw)
            lines.append(f'    {_node_id(adr_id)}["{adr_id}: {title_raw}"]')

        if edges:
            lines.extend(sorted(edges))
        else:
            for fp in sorted(prod_files):
                lines.append(f'    {_node_id(fp)}["{fp}"]')
        return "\n".join(lines)
