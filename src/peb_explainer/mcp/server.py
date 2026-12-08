"""Read-only JSON-RPC 2.0 stdio MCP server (`peb-mcp`) wrapping outputs in <untrusted_data>."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from peb_explainer.explainer import (
    TargetNotFoundError,
    UnverifiedCitationError,
    wrap_untrusted_data,
)
from peb_explainer.sdk import PassiveEngExplainer, to_serializable
from peb_explainer.shield import ClientPathViolationError

_TOOL_DEFS: tuple[dict[str, Any], ...] = (
    {"name": "peb_mine", "description": "Mine local Git repo read-only into DuckDB."},
    {"name": "peb_hotspots", "description": "Return HotspotScore metrics."},
    {"name": "peb_spof_audit", "description": "Audit Bus Factor == 1 silos and SPOFs."},
    {"name": "peb_instant_legacy", "description": "Detect Instant AI Legacy risk modules."},
    {"name": "peb_explain", "description": "Explain black-box symbol with verified citations."},
    {"name": "peb_onboarding_pack", "description": "Generate POP_T_170 PT-BR onboarding dossier."},
    {"name": "peb_eval", "description": "Run offline eval questions and adversarial probes."},
)


def _opt_path(args: dict[str, Any], key: str) -> Path | None:
    val = args.get(key)
    return Path(str(val)) if isinstance(val, str) and val else None


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _dispatch_tool(
    name: str, args: dict[str, Any], sdk: PassiveEngExplainer
) -> Any:
    repo = Path(str(args["repo_path"]))
    db_path = _opt_path(args, "db_path")
    state_root = _opt_path(args, "state_root")

    if name == "peb_mine":
        return sdk.mine(
            repo,
            anonymize_authors=bool(args.get("anonymize_authors", False)),
            session_salt=args.get("session_salt"),
            db_path=db_path,
            state_root=state_root,
        )
    if name == "peb_hotspots":
        return sdk.hotspots(repo, db_path=db_path, state_root=state_root)
    if name == "peb_spof_audit":
        return sdk.spof_audit(repo, db_path=db_path, state_root=state_root)
    if name == "peb_instant_legacy":
        return sdk.instant_legacy(repo, db_path=db_path, state_root=state_root)
    if name == "peb_explain":
        return sdk.explain(
            repo,
            str(args["target"]),
            strict=bool(args.get("strict", True)),
            db_path=db_path,
            state_root=state_root,
        )
    if name == "peb_onboarding_pack":
        return sdk.onboarding_pack(
            repo,
            top_k=int(args.get("top_k", 3)),
            output_path=_opt_path(args, "output_path"),
            db_path=db_path,
            state_root=state_root,
        )
    if name == "peb_eval":
        return sdk.run_evals(
            repo,
            catalog_path=_opt_path(args, "catalog_path"),
            export_path=_opt_path(args, "export_path"),
            db_path=db_path,
            state_root=state_root,
        )
    raise KeyError(f"Unknown MCP tool '{name}'.")


def handle_jsonrpc_request(
    request: dict[str, Any], sdk: PassiveEngExplainer | None = None
) -> dict[str, Any]:
    """Handle one JSON-RPC 2.0 MCP request."""
    req_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}
    facade = sdk or PassiveEngExplainer()

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "peb-mcp", "version": "0.1.0"},
                "capabilities": {"tools": {}},
            },
        }

    if method == "tools/list":
        tools = [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": {
                    "type": "object",
                    "properties": {"repo_path": {"type": "string"}},
                    "required": ["repo_path"],
                },
            }
            for t in _TOOL_DEFS
        ]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        if not isinstance(args, dict) or "repo_path" not in args:
            return _error_response(req_id, -32602, "Missing required 'repo_path' argument.")
        try:
            raw_result = _dispatch_tool(tool_name, args, facade)
        except KeyError as exc:
            return _error_response(req_id, -32602, str(exc))
        except TargetNotFoundError as exc:
            return _error_response(req_id, -32002, str(exc))
        except ClientPathViolationError as exc:
            return _error_response(req_id, -32003, str(exc))
        except UnverifiedCitationError as exc:
            return _error_response(req_id, -32004, str(exc))

        serialized = json.dumps(to_serializable(raw_result), ensure_ascii=False)
        wrapped = wrap_untrusted_data(serialized, source="peb_mcp")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": wrapped}], "isError": False},
        }

    return _error_response(req_id, -32601, f"Method '{method}' not found.")


def main() -> None:
    """Run stdio JSON-RPC loop for peb-mcp."""
    facade = PassiveEngExplainer()
    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        req = json.loads(stripped)
        resp = handle_jsonrpc_request(req, sdk=facade)
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()
