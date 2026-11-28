import pytest
pytest.importorskip("mcp")
from idg.mcp_client import McpResearcher


def test_mcp_roundtrip():
    r = McpResearcher(env={"IDG_BACKEND": "public"})
    try:
        assert set(r.tools) == {"search_law", "get_passage", "cite"}
        hits = r.search_law("pension adjustment order", k=3)
        assert hits and "passage_id" in hits[0]
        assert r.get_passage(hits[0]["passage_id"])["excerpt"]
        assert r.cite(hits[0]["passage_id"], "pension")["formatted"]
    finally:
        r.close()
