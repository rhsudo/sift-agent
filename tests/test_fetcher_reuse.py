"""Fetcher warm-crawler reuse tests.

The server holds one `AsyncWebCrawler` for the process lifetime; two `fetch`
calls must reuse the held browser (one enter, many `arun`s) rather than pay
a cold launch on every call.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from sift_agent import fetcher


class FakeMarkdown:
    def __init__(self, text: str) -> None:
        self.fit_markdown = text
        self.raw_markdown = text


class FakeResult:
    def __init__(self, url: str) -> None:
        self.success = True
        self.error_message = ""
        self.markdown = FakeMarkdown(f"# md for {url}")


class CountingCrawler:
    """Counts enters/exits and `arun` calls so the test can assert reuse."""

    enters = 0
    exits = 0
    arun_calls: list[str] = []

    def __init__(self, *args, **kwargs) -> None:
        # Track per-instance counters; reset on class vars by the fixture.
        pass

    async def __aenter__(self):
        type(self).enters += 1
        return self

    async def __aexit__(self, *exc):
        type(self).exits += 1
        return False

    async def arun(self, url: str, config=None):
        type(self).arun_calls.append(url)
        return FakeResult(url)


@pytest.fixture
def fake_crawler_module(monkeypatch):
    """Patch `crawl4ai.AsyncWebCrawler` and reset counters per test."""
    import crawl4ai

    CountingCrawler.enters = 0
    CountingCrawler.exits = 0
    CountingCrawler.arun_calls = []
    monkeypatch.setattr(crawl4ai, "AsyncWebCrawler", CountingCrawler)
    yield
    CountingCrawler.enters = 0
    CountingCrawler.exits = 0
    CountingCrawler.arun_calls = []


def test_fetcher_initializes_browser_once(fake_crawler_module):
    async def _run() -> None:
        async with fetcher.Fetcher() as f:
            out1 = await f.fetch(
                ["https://a.example", "https://b.example"],
                fetcher.FetchOptions(),
            )
            out2 = await f.fetch(
                ["https://c.example"], fetcher.FetchOptions()
            )
        assert len(out1.results) == 2
        assert len(out2.results) == 1
        assert out1.errors == []
        assert out2.errors == []

    asyncio.run(_run())

    # The browser was entered exactly once for the whole `async with` and
    # exited exactly once.
    assert CountingCrawler.enters == 1
    assert CountingCrawler.exits == 1
    # All three URLs went through the same crawler instance.
    assert CountingCrawler.arun_calls == [
        "https://a.example",
        "https://b.example",
        "https://c.example",
    ]


def test_fetcher_reuse_across_two_calls_no_second_enter(fake_crawler_module):
    """A second `fetch()` call must NOT trigger a new `__aenter__`."""
    async def _run() -> None:
        async with fetcher.Fetcher() as f:
            await f.fetch(["https://one.example"], fetcher.FetchOptions())
            # No enter should happen between the two fetch calls.
            enters_after_first = CountingCrawler.enters
            await f.fetch(["https://two.example"], fetcher.FetchOptions())
            assert CountingCrawler.enters == enters_after_first

    asyncio.run(_run())
    assert CountingCrawler.enters == 1


def test_fetcher_outside_context_raises():
    async def _run() -> None:
        f = fetcher.Fetcher()
        with pytest.raises(RuntimeError, match="async with"):
            await f.fetch(["https://x.example"], fetcher.FetchOptions())

    asyncio.run(_run())
