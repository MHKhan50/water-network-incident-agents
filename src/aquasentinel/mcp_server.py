"""aquasentinel-agenticops as an MCP server, so other agents and MCP clients can use its tools.

    python -m aquasentinel.mcp_server

Tools are read from aquasentinel-agenticops's own commands (aquasentinel.cli); commands that serve,
send, publish or delete are not offered. See agent_mcp.py.
"""

from __future__ import annotations

from .agent_mcp import serve, tools_for

ENTRIES = ["aquasentinel.cli:main"]
NAME = "aquasentinel-agenticops"
VERSION = "0.1.0"


def main() -> None:
    serve(NAME, VERSION, ENTRIES[0], tools_for(ENTRIES))


if __name__ == "__main__":
    main()
