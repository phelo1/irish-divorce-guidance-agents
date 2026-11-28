# 0002. Researcher as an MCP server

Status: accepted

## Context
Retrieval is the one component that several agents (and other clients) need, and it holds the large state (the index).

## Decision
Expose `search_law`, `get_passage` and `cite` as MCP tools (`python -m idg.mcp_server`, stdio). The orchestrator can call the same three methods
in-process (`Researcher`) or through the MCP client (`--transport mcp`); a test runs the real stdio round trip.

## Consequences
Any MCP client (Claude Desktop, other agents) can use the researcher. Tool results are plain JSON. Judgments are only returned as capped, attributed extracts.
The MCP SDK is pinned `<2` because v2 renamed `FastMCP`.
