"""MCP server exposing the Researcher: `python -m idg.mcp_server` (stdio transport).

Tools: search_law, get_passage, cite. Backend chosen by IDG_BACKEND (public | full), see idg/researcher.py.
"""
from mcp.server.fastmcp import FastMCP
from .researcher import Researcher

mcp = FastMCP("irish-family-law-researcher")
_R = None


def researcher():
    global _R
    if _R is None:
        _R = Researcher()
    return _R


@mcp.tool()
def search_law(query: str, k: int = 5, source_types: list[str] | None = None) -> list[dict]:
    """Search Irish family-law sources (statutes, court rules; judgments in the full backend). Returns ranked passages with citation, pinpoint, url and excerpt."""
    return researcher().search_law(query, k=k, source_types=source_types)


@mcp.tool()
def get_passage(passage_id: str) -> dict:
    """Return one passage by id (statutes and rules in full; judgments as a short attributed extract)."""
    return researcher().get_passage(passage_id)


@mcp.tool()
def cite(passage_id: str, query: str | None = None) -> dict:
    """Return a formatted citation for a passage, narrowed to the best-matching paragraph when a query is given."""
    return researcher().cite(passage_id, query)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
