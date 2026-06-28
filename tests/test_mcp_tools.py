"""MCP tool tests — drive the `search` and `fetch` tool bodies in-process.

Replaces the old Typer-CLI surface tests. The same FakeCrawler +
stubbed searxng pattern is used; the difference is that we now invoke
the tool via the FastMCP app's `call_tool` machinery so the test
exercises the actual wire-up (handler signature, schema generation,
error routing).
"""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from sift_agent import mcp_server


class _FakeMarkdown:
    def __init__(self, text: str) -> None:
        self.fit_markdown = text
        self.raw_markdown = text


class _FakeResult:
    def __init__(self, url: str, success: bool = True) -> None:
        self.success = success
        self.error_message = "" if success else "boom"
        self.markdown = _FakeMarkdown(f"# md for {url}")


class FakeCrawler:
    def __init__(self, *a, **k):
        self.calls: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def arun(self, url: str, config=None):
        self.calls.append(url)
        if "fail" in url:
            return _FakeResult(url, success=False)
        return _FakeResult(url)


@pytest.fixture
def patch_crawler(monkeypatch):
    import crawl4ai
    monkeypatch.setattr(crawl4ai, "AsyncWebCrawler", FakeCrawler)
    yield


@pytest.fixture
def patch_searx(monkeypatch):
    """Stub searxng so we don't hit the network."""
    import sift_agent.bootstrap as bs
    bs.bootstrap()
    import sift_agent.runner as runner
    runner._initialize_once()

    import searx.search as ss
    from searx.search.models import EngineRef

    class StubProcessor:
        class engine:
            timeout = 1.0

        def get_params(self, sq, category):
            return {}

        def extend_container_if_suspended(self, container):
            return False

        def search(self, query, request_params, container, start_time, timeout):
            container.extend(
                "wikipedia",
                [
                    {
                        "url": "https://a.example",
                        "title": "A",
                        "content": "snip",
                        "engine": "wikipedia",
                    },
                    {
                        "url": "https://b.example",
                        "title": "B",
                        "content": "snip",
                        "engine": "wikipedia",
                    },
                ],
            )

    monkeypatch.setitem(ss.PROCESSORS, "wikipedia", StubProcessor())
    monkeypatch.setattr(
        "sift_agent.engines.resolve_engines",
        lambda names, category: [EngineRef("wikipedia", "general")],
    )
    yield


def _build_app():
    return mcp_server.build_app()


def _unwrap(result) -> dict:
    """FastMCP returns (unstructured_content, structured_content) when the
    tool's return type yields an output schema. Pull the dict either way."""
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    if isinstance(result, list) and result and hasattr(result[0], "text"):
        return json.loads(result[0].text)
    raise AssertionError(f"unexpected tool result: {type(result)!r} {result!r}")


def test_search_tool_basic(patch_searx):
    """`search` returns the same shape as the prior CLI."""
    app = _build_app()

    async def _run():
        data = _unwrap(await app.call_tool(
            "search", {"query": "linux", "engines": ["wikipedia"]}
        ))
        for k in (
            "query", "engines_used", "results", "answers", "infoboxes",
            "suggestions", "corrections", "unresponsive_engines",
            "number_of_results", "elapsed_seconds",
        ):
            assert k in data, k
        assert data["query"] == "linux"
        assert data["results"][0]["title"] == "A"

    asyncio.run(_run())


def test_search_tool_domain_filters(patch_searx):
    """`search` with `allow` filters result hosts."""
    app = _build_app()

    async def _run():
        data = _unwrap(await app.call_tool(
            "search",
            {
                "query": "q",
                "engines": ["wikipedia"],
                "allow": ["a.example"],
                "block": ["b.example"],
            },
        ))
        assert data["number_of_results"] == 1
        assert data["results"][0]["url"] == "https://a.example"

    asyncio.run(_run())


def test_search_tool_unknown_engine_routes_to_tool_error(monkeypatch):
    """Unknown engine → MCP tool error, not a crash. This test does NOT
    use `patch_searx` because that fixture overrides resolve_engines
    with a stub; here we want the real one to surface UnknownEngineError.
    """
    import sift_agent.bootstrap as bs
    bs.bootstrap()
    import sift_agent.runner as runner
    runner._initialize_once()
    # Stub the searx PROCESSORS so the actual network is not hit if
    # the unknown-engine path somehow falls through to a search.
    import searx.search as ss
    monkeypatch.setitem(ss.PROCESSORS, "wikipedia", _StubProcessor())
    app = _build_app()

    async def _run():
        with pytest.raises(ToolError) as ei:
            await app.call_tool(
                "search",
                {"query": "q", "engines": ["definitely-not-an-engine"]},
            )
        assert "unknown engine" in str(ei.value).lower()

    asyncio.run(_run())


class _StubProcessor:
    """No-op processor for the unknown-engine test."""

    class engine:
        timeout = 1.0

    def get_params(self, sq, category):
        return {}

    def extend_container_if_suspended(self, container):
        return False

    def search(self, query, request_params, container, start_time, timeout):
        return None


def test_search_tool_with_fetch_embeds_markdown(patch_searx, patch_crawler):
    """`search` with `fetch=true` embeds markdown + filter into the results."""
    app = _build_app()

    async def _run():
        data = _unwrap(await app.call_tool(
            "search",
            {
                "query": "q",
                "engines": ["wikipedia"],
                "fetch": True,
                "fetch_top": 1,
            },
        ))
        assert "fetch_errors" in data
        # Top 1 should be fetched; the second has markdown=null.
        fetched = [r for r in data["results"] if r.get("markdown")]
        assert len(fetched) == 1
        assert fetched[0]["filter"] == "fit"
        assert fetched[0]["markdown"].startswith("# md for ")

    asyncio.run(_run())


def test_fetch_tool_basic(patch_crawler):
    """`fetch` returns the same shape as the prior CLI's `fetch`."""
    app = _build_app()

    async def _run():
        data = _unwrap(await app.call_tool(
            "fetch", {"urls": ["https://x.example", "https://y.example"]}
        ))
        assert isinstance(data["results"], list)
        assert isinstance(data["fetch_errors"], list)
        assert isinstance(data["elapsed_seconds"], float)
        assert {r["url"] for r in data["results"]} == {
            "https://x.example",
            "https://y.example",
        }

    asyncio.run(_run())


def test_fetch_tool_bm25_without_query_errors(patch_crawler):
    """bm25 filter without query → MCP tool error."""
    app = _build_app()

    async def _run():
        with pytest.raises(ToolError) as ei:
            await app.call_tool(
                "fetch",
                {"urls": ["https://x.example"], "filter": "bm25"},
            )
        assert "bm25" in str(ei.value)

    asyncio.run(_run())


def test_fetch_tool_hard_cap(patch_crawler):
    """More than 100 URLs → tool error."""
    app = _build_app()

    async def _run():
        urls = [f"https://h{n}.example" for n in range(101)]
        with pytest.raises(ToolError) as ei:
            await app.call_tool("fetch", {"urls": urls})
        assert "hard cap" in str(ei.value)

    asyncio.run(_run())


def test_fetch_tool_empty_urls_errors(patch_crawler):
    """No URLs at all → tool error."""
    app = _build_app()

    async def _run():
        with pytest.raises(ToolError):
            await app.call_tool("fetch", {"urls": []})

    asyncio.run(_run())
