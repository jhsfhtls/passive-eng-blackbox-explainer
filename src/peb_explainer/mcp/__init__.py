"""Read-only stdio MCP server package."""

from peb_explainer.mcp.server import handle_jsonrpc_request, main

__all__ = ["handle_jsonrpc_request", "main"]
