"""Researcher agent: three tools over the hybrid index. Served over MCP by idg/mcp_server.py.

  search_law(query, k, source_types)  -> ranked passages (id, citation, pinpoint, url, excerpt, score)
  get_passage(passage_id)             -> the passage text (statutes/rules in full; judgments as a capped extract)
  cite(passage_id, query)             -> a formatted citation with pinpoint, URL and attribution

Backends
  public (default)  offline BM25 over data/public/legislation_chunks.jsonl - statutes and court rules only.
  full              the Version A index (statutes, rules, judgments, guidance; BM25 + bge-small). Needs a local
                    checkout: IDG_TOOL_DIR=/path/to/tool, IDG_VARIANT=eval|full (eval = TEST judgments removed).
"""
import importlib, os, sys
from . import retrieval as R

JUDGMENT_EXTRACT_CHARS = 1200      # judgments are only ever returned as short, attributed extracts
LAW = ("legislation", "court_rules")


def load_backend(mode=None, variant=None):
    mode = mode or os.environ.get("IDG_BACKEND", "public")
    if mode == "public":
        return R.PublicSearcher(), "public"
    tool = os.environ.get("IDG_TOOL_DIR")
    if not tool or not os.path.isdir(tool):
        raise RuntimeError("full backend needs IDG_TOOL_DIR pointing at the Version A tool/ directory")
    sys.path.insert(0, tool)
    sys.modules.pop("retrieval", None)
    full = importlib.import_module("retrieval")
    variant = variant or os.environ.get("IDG_VARIANT", "eval")
    return full.Searcher(variant=variant, use_dense=os.environ.get("IDG_NO_DENSE") != "1"), f"full:{variant}"


class Researcher:
    def __init__(self, backend=None, mode=None, variant=None, trace=None):
        if backend is None:
            backend, self.mode = load_backend(mode, variant)
        else:
            self.mode = "custom"
        self.s = backend
        self.by_id = {c["id"]: c for c in self.s.chunks}
        self.trace = trace
        self.pp = R.pinpoint            # same pinpoint logic in both backends

    # ---- tools -----------------------------------------------------------------------------------
    def search_law(self, query, k=5, source_types=None):
        hits = self.s.search(query, k=k, diversify=True, source_types=source_types)
        out = [self._view(h, query, h.get("score")) for h in hits]
        if self.trace:
            self.trace.log("researcher", "search_law", query=query, k=k, backend=self.mode,
                           passage_ids=[o["passage_id"] for o in out])
        return out

    def get_passage(self, passage_id):
        c = self.by_id.get(passage_id)
        if c is None:
            if self.trace:
                self.trace.log("researcher", "get_passage", passage_id=passage_id, found=False)
            return {"error": f"unknown passage_id {passage_id}"}
        if self.trace:
            self.trace.log("researcher", "get_passage", passage_id=passage_id, found=True)
        return self._view(c, None, None, full=True)

    def cite(self, passage_id, query=None):
        c = self.by_id.get(passage_id)
        if c is None:
            return {"error": f"unknown passage_id {passage_id}"}
        cit = self.pp(c, query) if query else c["citation"]
        att = c.get("attribution") or ("Source: Courts Service of Ireland (extract)" if c["source_type"] == "judgment" else "")
        txt = cit + (f" <{c['url']}>" if c.get("url") else "") + (f" ({att})" if att else "")
        if self.trace:
            self.trace.log("researcher", "cite", passage_id=passage_id, citation=cit)
        return {"passage_id": passage_id, "citation": cit, "url": c.get("url", ""), "attribution": att, "formatted": txt}

    # ---- helpers ---------------------------------------------------------------------------------
    def _view(self, c, query, score, full=False):
        text = c["text"]
        if c["source_type"] == "judgment":
            text = text[:JUDGMENT_EXTRACT_CHARS] + (" [extract]" if len(text) > JUDGMENT_EXTRACT_CHARS else "")
        elif not full:
            text = text[:900]
        return {"passage_id": c["id"], "citation": c["citation"],
                "pinpoint": self.pp(c, query) if query else c["citation"],
                "source_type": c["source_type"], "url": c.get("url", ""), "title": c.get("title", ""),
                "date": str(c.get("date", ""))[:80], "excerpt": text, "score": None if score is None else round(float(score), 5)}
