"""Synchronous client for the Researcher MCP server (stdio). Same three methods as idg.researcher.Researcher."""
import asyncio, json, os, sys, threading
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class McpResearcher:
    def __init__(self, env=None, trace=None):
        self.trace = trace
        self.mode = "mcp-stdio"
        self._loop = asyncio.new_event_loop()
        self._t = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._t.start()
        self._ready = asyncio.run_coroutine_threadsafe(self._open(env), self._loop)
        self._ready.result(timeout=120)

    async def _open(self, env):
        params = StdioServerParameters(command=sys.executable, args=["-m", "idg.mcp_server"],
                                       env={**os.environ, **(env or {})}, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self._cm = stdio_client(params)
        r, w = await self._cm.__aenter__()
        self._sess = ClientSession(r, w)
        await self._sess.__aenter__()
        await self._sess.initialize()
        self.tools = [t.name for t in (await self._sess.list_tools()).tools]

    def _call(self, name, args):
        async def go():
            res = await self._sess.call_tool(name, args)
            if res.isError:
                raise RuntimeError(res.content[0].text if res.content else "tool error")
            if res.structuredContent is not None:
                sc = res.structuredContent
                return sc.get("result", sc) if isinstance(sc, dict) and list(sc) == ["result"] else sc
            return [json.loads(c.text) for c in res.content] if len(res.content) != 1 else json.loads(res.content[0].text)
        out = asyncio.run_coroutine_threadsafe(go(), self._loop).result(timeout=300)
        if self.trace:
            self.trace.log("researcher", f"mcp_call:{name}", args=args, n_results=len(out) if isinstance(out, list) else 1)
        return out

    def search_law(self, query, k=5, source_types=None):
        return self._call("search_law", {"query": query, "k": k, **({"source_types": source_types} if source_types else {})})

    def get_passage(self, passage_id):
        return self._call("get_passage", {"passage_id": passage_id})

    def cite(self, passage_id, query=None):
        return self._call("cite", {"passage_id": passage_id, **({"query": query} if query else {})})

    def close(self):
        async def go():
            await self._sess.__aexit__(None, None, None)
            await self._cm.__aexit__(None, None, None)
        try:
            asyncio.run_coroutine_threadsafe(go(), self._loop).result(timeout=30)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
