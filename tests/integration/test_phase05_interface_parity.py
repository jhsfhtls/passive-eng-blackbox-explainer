"""End-to-end parity tests proving SDK == CLI == FastAPI REST == MCP."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from peb_explainer import PassiveEngExplainer, to_serializable
from peb_explainer.api import create_app
from peb_explainer.cli import app as cli_app
from peb_explainer.mcp import handle_jsonrpc_request
from peb_explainer.shield import ClientPathShield
from scripts.build_synthetic_git_fixture import build_synthetic_git_fixture


def _unwrap_mcp(resp: dict[str, Any]) -> Any:
    text = str(resp["result"]["content"][0]["text"])
    assert text.startswith('<untrusted_data source="peb_mcp">\n')
    assert text.endswith("\n</untrusted_data>")
    inner = re.sub(r'^<untrusted_data source="peb_mcp">\n|\n</untrusted_data>$', "", text)
    return json.loads(inner)


def test_four_interface_parity_e2e(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    state_root = tmp_path / "peb_state"
    build_synthetic_git_fixture(repo, seed=42)

    sdk = PassiveEngExplainer(state_root=state_root)
    runner = CliRunner()
    client = TestClient(create_app(sdk))

    # 1. Health & MCP handshake
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    init_resp = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, sdk)
    assert init_resp["result"]["serverInfo"]["name"] == "peb-mcp"
    list_resp = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sdk)
    assert len(list_resp["result"]["tools"]) == 7

    # 2. Mine parity
    sdk_mine = to_serializable(sdk.mine(repo))
    cli_mine_res = runner.invoke(
        cli_app, ["mine", str(repo), "--state-root", str(state_root), "--json"]
    )
    assert cli_mine_res.exit_code == 0, cli_mine_res.output
    cli_mine = json.loads(cli_mine_res.output)
    rest_mine = client.post("/api/v1/mine", json={"repo_path": str(repo)}).json()
    mcp_mine = _unwrap_mcp(
        handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "peb_mine", "arguments": {"repo_path": str(repo)}},
            },
            sdk,
        )
    )
    assert (
        sdk_mine["head_sha"] == cli_mine["head_sha"]
        == rest_mine["head_sha"] == mcp_mine["head_sha"]
    )
    assert sdk_mine["commits_count"] == 7

    # 3. Hotspots, SPOF audit, Instant Legacy, Explain, Onboarding Pack, Eval parity
    sr = str(state_root)
    operations: list[
        tuple[str, list[str], str, str, dict[str, Any], Callable[[], Any]]
    ] = [
        ("hotspots", ["hotspots", str(repo), "--state-root", sr, "--json"],
         "/api/v1/hotspots", "peb_hotspots", {"repo_path": str(repo)},
         lambda: sdk.hotspots(repo)),
        ("spof-audit", ["spof-audit", str(repo), "--state-root", sr, "--json"],
         "/api/v1/spof-audit", "peb_spof_audit", {"repo_path": str(repo)},
         lambda: sdk.spof_audit(repo)),
        ("instant-legacy", ["instant-legacy", str(repo), "--state-root", sr, "--json"],
         "/api/v1/instant-legacy", "peb_instant_legacy", {"repo_path": str(repo)},
         lambda: sdk.instant_legacy(repo)),
        ("explain", ["explain", str(repo), "compute_tax_cents", "--state-root", sr, "--json"],
         "/api/v1/explain", "peb_explain",
         {"repo_path": str(repo), "target": "compute_tax_cents"},
         lambda: sdk.explain(repo, "compute_tax_cents")),
        ("onboarding-pack", ["onboarding-pack", str(repo), "--state-root", sr, "--json"],
         "/api/v1/onboarding-pack", "peb_onboarding_pack", {"repo_path": str(repo)},
         lambda: sdk.onboarding_pack(repo)),
        ("eval", ["eval", str(repo), "--state-root", sr, "--json"],
         "/api/v1/eval", "peb_eval", {"repo_path": str(repo)},
         lambda: sdk.run_evals(repo)),
    ]

    for op_name, cli_args, rest_path, mcp_tool, payload, sdk_call in operations:
        sdk_data = to_serializable(sdk_call())
        cli_res = runner.invoke(cli_app, cli_args)
        assert cli_res.exit_code == 0, f"{op_name}: {cli_res.output}"
        cli_data = json.loads(cli_res.output)

        rest_res = client.post(rest_path, json=payload)
        assert rest_res.status_code == 200, f"{op_name}: {rest_res.text}"
        rest_data = rest_res.json()

        mcp_data = _unwrap_mcp(
            handle_jsonrpc_request(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": mcp_tool, "arguments": payload},
                },
                sdk,
            )
        )
        assert sdk_data == cli_data == rest_data == mcp_data, f"Parity mismatch on {op_name}"


def test_interface_error_mappings_across_cli_rest_and_mcp(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    state_root = tmp_path / "peb_state"
    build_synthetic_git_fixture(repo, seed=42)

    sdk = PassiveEngExplainer(state_root=state_root)
    sdk.mine(repo)
    runner = CliRunner()
    client = TestClient(create_app(sdk))
    forbidden_root = ClientPathShield().public_repo_root / "forbidden_state"

    # Not found -> CLI exit 2, REST 404, MCP -32002
    cli_nf = runner.invoke(
        cli_app, ["explain", str(repo), "missing_sym", "--state-root", str(state_root)]
    )
    assert cli_nf.exit_code == 2
    assert client.post(
        "/api/v1/explain", json={"repo_path": str(repo), "target": "missing_sym"}
    ).status_code == 404
    mcp_nf = handle_jsonrpc_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "peb_explain",
                "arguments": {"repo_path": str(repo), "target": "missing_sym"},
            },
        },
        sdk,
    )
    assert mcp_nf["error"]["code"] == -32002

    # Shield violation -> CLI exit 2, REST 403, MCP -32003
    cli_sh = runner.invoke(
        cli_app, ["mine", str(repo), "--state-root", str(forbidden_root)]
    )
    assert cli_sh.exit_code == 2
    assert client.post(
        "/api/v1/mine",
        json={"repo_path": str(repo), "state_root": str(forbidden_root)},
    ).status_code == 403
    mcp_sh = handle_jsonrpc_request(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "peb_mine",
                "arguments": {"repo_path": str(repo), "state_root": str(forbidden_root)},
            },
        },
        sdk,
    )
    assert mcp_sh["error"]["code"] == -32003
