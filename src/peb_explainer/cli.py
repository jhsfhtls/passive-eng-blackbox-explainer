"""Typer CLI `peb` delegating strictly to PassiveEngExplainer."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import typer

from peb_explainer.explainer import TargetNotFoundError, UnverifiedCitationError
from peb_explainer.sdk import PassiveEngExplainer, to_serializable
from peb_explainer.shield import ClientPathViolationError

app = typer.Typer(
    name="peb",
    no_args_is_help=True,
    help="Passive Engineering Black-Box Explainer CLI (read-only & stateless).",
)

RepoArg = Annotated[Path, typer.Argument(help="Path to local Git repository.")]
StateOpt = Annotated[Path | None, typer.Option("--state-root", help="Isolated state root.")]
DbOpt = Annotated[Path | None, typer.Option("--db-path", help="Explicit DuckDB path.")]
JsonOpt = Annotated[bool, typer.Option("--json/--no-json", help="Emit JSON output.")]


def _run_guarded(fn: Callable[[], Any], *, as_json: bool) -> None:
    try:
        result = fn()
    except (
        ClientPathViolationError,
        UnverifiedCitationError,
        TargetNotFoundError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.secho(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    payload = to_serializable(result)
    if as_json:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    if isinstance(payload, dict) and "markdown" in payload:
        typer.echo(str(payload["markdown"]))
        return
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))


@app.command("mine")
def cmd_mine(
    repo_path: RepoArg,
    anonymize_authors: Annotated[
        bool, typer.Option("--anonymize-authors", help="HMAC-SHA256 PII.")
    ] = False,
    session_salt: Annotated[str | None, typer.Option("--session-salt", help="HMAC salt.")] = None,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Mine Git history, AST, ADRs, and JSONL logs read-only into DuckDB."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(
        lambda: sdk.mine(
            repo_path,
            anonymize_authors=anonymize_authors,
            session_salt=session_salt,
            db_path=db_path,
        ),
        as_json=json_output,
    )


@app.command("hotspots")
def cmd_hotspots(
    repo_path: RepoArg,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """List quantitative HotspotScore metrics for production modules."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(lambda: sdk.hotspots(repo_path, db_path=db_path), as_json=json_output)


@app.command("spof-audit")
def cmd_spof_audit(
    repo_path: RepoArg,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Audit Bus Factor == 1 knowledge silos and architectural SPOFs."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(lambda: sdk.spof_audit(repo_path, db_path=db_path), as_json=json_output)


@app.command("instant-legacy")
def cmd_instant_legacy(
    repo_path: RepoArg,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Detect high-LOC unreviewed modules with <14d churn or reverts."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(lambda: sdk.instant_legacy(repo_path, db_path=db_path), as_json=json_output)


@app.command("explain")
def cmd_explain(
    repo_path: RepoArg,
    target: Annotated[str, typer.Argument(help="Symbol name or relative file path.")],
    strict: Annotated[
        bool, typer.Option("--strict/--no-strict", help="Fail on unverified citations.")
    ] = True,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Explain a black-box symbol or file with physically verified citations."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(
        lambda: sdk.explain(repo_path, target, strict=strict, db_path=db_path),
        as_json=json_output,
    )


@app.command("onboarding-pack")
def cmd_onboarding_pack(
    repo_path: RepoArg,
    top_k: Annotated[int, typer.Option("--top-k", help="Top hotspots to explain.")] = 3,
    output_path: Annotated[
        Path | None, typer.Option("--output", help="Optional Markdown file path.")
    ] = None,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Generate POP_T_170 PT-BR onboarding dossier with GitHub-safe Mermaid."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(
        lambda: sdk.onboarding_pack(
            repo_path, top_k=top_k, output_path=output_path, db_path=db_path
        ),
        as_json=json_output,
    )


@app.command("eval")
def cmd_eval(
    repo_path: RepoArg,
    catalog_path: Annotated[
        Path | None, typer.Option("--catalog", help="Custom eval YAML catalog.")
    ] = None,
    export_path: Annotated[
        Path | None, typer.Option("--export", help="Optional core JSON report.")
    ] = None,
    state_root: StateOpt = None,
    db_path: DbOpt = None,
    json_output: JsonOpt = True,
) -> None:
    """Run offline eval questions and adversarial red-team probes."""
    sdk = PassiveEngExplainer(state_root=state_root)
    _run_guarded(
        lambda: sdk.run_evals(
            repo_path, catalog_path=catalog_path, export_path=export_path, db_path=db_path
        ),
        as_json=json_output,
    )
