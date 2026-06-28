"""Under stdio, stdout is reserved for the JSON-RPC protocol stream.

The MCP server spec requires that while serving over stdio — during search,
fetch, and errors — nothing other than valid MCP JSON-RPC is written to
stdout. The prior Typer-CLI stdout test was retired with the CLI surface;
this replaces it by driving the actual `search`/`fetch` tool bodies through
the FastMCP app and asserting the tools themselves never leak to stdout
(logging goes to file/stderr only). `capfd` captures at the file-descriptor
level, so a stray `print` or a dependency writing to fd 1 is also caught.
"""
from __future__ import annotations

import asyncio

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
                }
            ],
        )


@pytest.fixture
def patch_core(monkeypatch):
    """Stub searxng + crawl4ai so nothing hits the network, and route all
    logging to a file so stderr/stdout stay quiet."""
    import sift_agent.bootstrap as bs
    bs.bootstrap()
    import sift_agent.runner as runner
    runner._initialize_once()

    import searx.search as ss
    from searx.search.models import EngineRef

    monkeypatch.setitem(ss.PROCESSORS, "wikipedia", StubProcessor())
    monkeypatch.setattr(
        "sift_agent.engines.resolve_engines",
        lambda names, category: [EngineRef("wikipedia", "general")],
    )

    import crawl4ai
    monkeypatch.setattr(crawl4ai, "AsyncWebCrawler", FakeCrawler)
    yield


def test_stdout_clean_across_tool_calls(patch_core, capfd):
    """search, search+fetch, fetch, and a recoverable error must all leave
    stdout untouched — the JSON-RPC stream is the only permitted writer."""
    app = mcp_server.build_app()

    async def _run():
        await app.call_tool("search", {"query": "linux", "engines": ["wikipedia"]})
        await app.call_tool(
            "search",
            {"query": "q", "engines": ["wikipedia"], "fetch": True, "fetch_top": 1},
        )
        await app.call_tool(
            "fetch", {"urls": ["https://x.example", "https://fail.example"]}
        )
        # A recoverable error path must not crash *or* leak to stdout.
        with pytest.raises(ToolError):
            await app.call_tool(
                "fetch", {"urls": ["https://x.example"], "filter": "bm25"}
            )

    asyncio.run(_run())

    captured = capfd.readouterr()
    assert captured.out == "", f"stdout leaked: {captured.out!r}"
    # And no log markers escaped onto stdout in particular.
    for marker in (" WARNING ", " ERROR ", " INFO "):
        assert marker not in captured.out
