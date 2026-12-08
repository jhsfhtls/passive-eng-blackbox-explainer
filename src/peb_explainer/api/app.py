"""FastAPI REST API (`/api/v1/*`) bound by default to 127.0.0.1:8060."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from peb_explainer.explainer import TargetNotFoundError, UnverifiedCitationError
from peb_explainer.sdk import PassiveEngExplainer, to_serializable
from peb_explainer.shield import ClientPathViolationError


class RepoRequest(BaseModel):
    """Base request targeting a local Git repository."""

    repo_path: str
    state_root: str | None = None
    db_path: str | None = None


class MineRequest(RepoRequest):
    """Request payload for /api/v1/mine."""

    anonymize_authors: bool = False
    session_salt: str | None = None


class ExplainRequest(RepoRequest):
    """Request payload for /api/v1/explain."""

    target: str
    strict: bool = True


class OnboardingPackRequest(RepoRequest):
    """Request payload for /api/v1/onboarding-pack."""

    top_k: int = 3
    output_path: str | None = None


class EvalRequest(RepoRequest):
    """Request payload for /api/v1/eval."""

    catalog_path: str | None = None
    export_path: str | None = None


def _opt_path(raw: str | None) -> Path | None:
    return Path(raw) if raw is not None else None


def _execute_guarded(fn: Callable[[], Any]) -> Any:
    try:
        return to_serializable(fn())
    except ClientPathViolationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TargetNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UnverifiedCitationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def create_app(sdk: PassiveEngExplainer | None = None) -> FastAPI:
    """Create FastAPI instance wired to PassiveEngExplainer."""
    facade = sdk or PassiveEngExplainer()
    api = FastAPI(title="Passive Engineering Black-Box Explainer API", version="0.1.0")

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "peb-explainer", "version": "0.1.0"}

    @api.post("/api/v1/mine")
    def mine(req: MineRequest) -> Any:
        return _execute_guarded(
            lambda: facade.mine(
                Path(req.repo_path),
                anonymize_authors=req.anonymize_authors,
                session_salt=req.session_salt,
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/hotspots")
    def hotspots(req: RepoRequest) -> Any:
        return _execute_guarded(
            lambda: facade.hotspots(
                Path(req.repo_path),
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/spof-audit")
    def spof_audit(req: RepoRequest) -> Any:
        return _execute_guarded(
            lambda: facade.spof_audit(
                Path(req.repo_path),
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/instant-legacy")
    def instant_legacy(req: RepoRequest) -> Any:
        return _execute_guarded(
            lambda: facade.instant_legacy(
                Path(req.repo_path),
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/explain")
    def explain(req: ExplainRequest) -> Any:
        return _execute_guarded(
            lambda: facade.explain(
                Path(req.repo_path),
                req.target,
                strict=req.strict,
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/onboarding-pack")
    def onboarding_pack(req: OnboardingPackRequest) -> Any:
        return _execute_guarded(
            lambda: facade.onboarding_pack(
                Path(req.repo_path),
                top_k=req.top_k,
                output_path=_opt_path(req.output_path),
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    @api.post("/api/v1/eval")
    def run_eval(req: EvalRequest) -> Any:
        return _execute_guarded(
            lambda: facade.run_evals(
                Path(req.repo_path),
                catalog_path=_opt_path(req.catalog_path),
                export_path=_opt_path(req.export_path),
                db_path=_opt_path(req.db_path),
                state_root=_opt_path(req.state_root),
            )
        )

    return api


app = create_app()


def run_server(host: str = "127.0.0.1", port: int = 8060) -> None:
    """Run local uvicorn server strictly bound to 127.0.0.1:8060 by default."""
    uvicorn.run(app, host=host, port=port)
