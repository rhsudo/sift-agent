"""HTTP transport end-to-end test: serve the FastMCP app over Streamable
HTTP and exercise `search`/`fetch` from an in-process MCP client.

This test boots uvicorn programmatically (no subprocess) and uses
`mcp.client.streamable_http` to connect at `http://127.0.0.1:<port>/mcp`.
The browser precheck is bypassed because we patch `precheck_browser` to
return True; crawl4ai is patched to a fake crawler so no real browser
process is started.
"""
from __future__ import annotations

import asyncio
import socket
import threading
import time

import pytest
import uvicorn

from sift_agent import mcp_server


class _FakeMarkdown:
    def __init__(self, text: str) -> None:
        self.fit_markdown = text
        self.raw_markdown = text


class _FakeResult:
    def __init__(self, url: str) -> None:
        self.success = True
        self.error_message = ""
        self.markdown = _FakeMarkdown(f"# md for {url}")


class FakeCrawler:
    def __init__(self, *args, **kwargs) -> None:
        self.calls: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def arun(self, url: str, config=None):
        self.calls.append(url)
        return _FakeResult(url)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run_uvicorn(server: uvicorn.Server) -> None:
    asyncio.run(server.serve())


@pytest.fixture
def http_app_with_fake_browser(monkeypatch):
    """Build an app that skips the browser precheck and patches AsyncWebCrawler."""
    # Skip real precheck
    monkeypatch.setattr(mcp_server, "precheck_browser", lambda: True)
    # Patch crawl4ai.AsyncWebCrawler
    import crawl4ai

    monkeypatch.setattr(crawl4ai, "AsyncWebCrawler", FakeCrawler)
    # Use a free loopback port
    port = _free_port()
    app = mcp_server.build_app(host="127.0.0.1", port=port, streamable_http_path="/mcp")
    return app, port


def test_http_endpoint_serves_streamable_mcp(http_app_with_fake_browser):
    """Start the FastMCP app via uvicorn at /mcp and verify a client
    can initialize, list tools, and call `fetch`."""
    app, port = http_app_with_fake_browser

    config = uvicorn.Config(
        app.streamable_http_app(),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    t = threading.Thread(target=_run_uvicorn, args=(server,), daemon=True)
    t.start()

    # Wait for the server to be ready
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "uvicorn server failed to start"

    try:
        asyncio.run(_exercise_http_endpoint(port))
    finally:
        server.should_exit = True
        t.join(timeout=5)


async def _exercise_http_endpoint(port: int) -> None:
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = f"http://127.0.0.1:{port}/mcp"
    async with streamable_http_client(url) as (read, write, _get_id):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            assert "search" in names
            assert "fetch" in names

            # Call the `fetch` tool with the fake crawler backing it.
            result = await session.call_tool(
                "fetch",
                {"urls": ["https://a.example", "https://b.example"]},
            )
            assert result.isError is False, result.content
            data = result.structuredContent or _text_payload(result)
            assert isinstance(data, dict)
            assert len(data["results"]) == 2
            assert {r["url"] for r in data["results"]} == {
                "https://a.example",
                "https://b.example",
            }
            assert data["results"][0]["markdown"].startswith("# md for ")


def _text_payload(result) -> dict:
    """Decode the JSON text from a tool result if structuredContent is absent."""
    import json

    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    return {}


def test_http_fetch_tool_error_routes_to_mcp_error(http_app_with_fake_browser):
    """Bad filter/query combo should return an MCP tool error, not a crash."""
    app, port = http_app_with_fake_browser

    config = uvicorn.Config(
        app.streamable_http_app(),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    t = threading.Thread(target=_run_uvicorn, args=(server,), daemon=True)
    t.start()
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if server.started:
            break
        time.sleep(0.05)
    assert server.started

    try:
        asyncio.run(_exercise_http_bm25_error(port))
    finally:
        server.should_exit = True
        t.join(timeout=5)


async def _exercise_http_bm25_error(port: int) -> None:
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = f"http://127.0.0.1:{port}/mcp"
    async with streamable_http_client(url) as (read, write, _get_id):
        async with ClientSession(read, write) as session:
            await session.initialize()
            # bm25 requires --query; expect an MCP tool error, not a crash.
            result = await session.call_tool(
                "fetch",
                {
                    "urls": ["https://x.example"],
                    "filter": "bm25",
                },
            )
            assert result.isError is True
            # The server should remain responsive for the next call.
            ok = await session.call_tool(
                "fetch",
                {"urls": ["https://y.example"]},
            )
            assert ok.isError is False
