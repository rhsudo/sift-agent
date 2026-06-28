"""MCP server: `sift-agent` exposes `search` and `fetch` as MCP tools.

The server is the primary product interface for `sift-agent`. It is launched
by `sift-agent serve` over either stdio (default) or modern Streamable HTTP.

The server holds a warm `AsyncWebCrawler` for the process lifetime (via a
`Fetcher` instance) and reuses it across every `fetch` tool call — that is
the latency win the MCP wrapper exists to deliver.

The browser precheck and the `setup` command live in this module so the
`cli` can dispatch to them without inventing its own logic.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from . import bootstrap as _bootstrap
from . import cache as _cache
from . import engines as _engines
from . import fetcher as _fetcher
from . import runner as _runner
from . import serialize

log = logging.getLogger("sift_agent.mcp")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_PATH = "/mcp"

Transport = Literal["stdio", "streamable-http", "http"]


# ---------------------------------------------------------------------------
# Browser precheck + setup
# ---------------------------------------------------------------------------

_REMEDIATION = (
    "error: chromium browser not found for crawl4ai/playwright.\n"
    "install it by running:  sift-agent setup\n"
)


def _is_chromium_installed() -> bool:
    """Return True if a Chromium executable is reachable by playwright.

    Resolves the executable the same way playwright does so the check is
    stable across `PLAYWRIGHT_BROWSERS_PATH` overrides and OSes.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        # If playwright can't import at all, treat as "cannot determine"
        # and lean toward failing loud — the user is missing the runtime.
        return False

    try:
        with sync_playwright() as p:
            # `executable_path` raises if the bundle is not present.
            return bool(p.chromium.executable_path)
    except Exception:
        return False


def precheck_browser() -> bool:
    """Return True if Chromium is installed. On failure, write remediation
    to stderr and return False. Never writes to stdout.
    """
    if _is_chromium_installed():
        return True
    sys.stderr.write(_REMEDIATION)
    sys.stderr.flush()
    return False


def setup_browser() -> int:
    """Install Chromium for crawl4ai. Idempotent: re-runs are safe.

    Prefers the `crawl4ai-setup` console script (which is shipped by
    crawl4ai and runs `playwright install chromium` plus a warmup), and
    falls back to `python -m playwright install chromium` if it isn't on
    PATH. Returns a Unix-style exit code (0 on success).
    """
    if shutil.which("crawl4ai-setup"):
        cmd = ["crawl4ai-setup"]
    else:
        cmd = [sys.executable, "-m", "playwright", "install", "chromium"]

    print(f"running: {' '.join(cmd)}", file=sys.stderr, flush=True)
    try:
        rc = subprocess.call(cmd)
    except FileNotFoundError as exc:
        print(f"error: setup command not found: {exc}", file=sys.stderr)
        return 2
    if rc != 0:
        print(
            f"error: browser install failed (exit {rc}); see output above",
            file=sys.stderr,
        )
        return rc
    print("chromium installed.", file=sys.stderr, flush=True)
    return 0


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def _lifespan(server: FastMCP) -> AsyncIterator[dict[str, Any]]:
    """Initialize SearXNG and open the warm browser for the process lifetime.

    The yielded dict becomes the lifespan context; tools access it via
    `ctx.request_context.lifespan_context["fetcher"]`.
    """
    log_file = _bootstrap.RESOLVED_LOG_FILE

    # _initialize_once is idempotent and lock-guarded.
    try:
        _runner._initialize_once()
    except _runner.InitError as exc:
        log.exception("searxng init failed during lifespan startup")
        raise RuntimeError(f"searxng initialization failed: {exc}") from exc

    async with _fetcher.Fetcher(log_file=log_file) as f:
        yield {"fetcher": f, "log_file": log_file}


def _make_app(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    streamable_http_path: str = DEFAULT_PATH,
    json_response: bool = False,
) -> FastMCP:
    """Build a configured FastMCP app. Tests can build a private instance
    and exercise the tools without going through `mcp.run`.
    """
    return FastMCP(
        name="sift-agent",
        instructions=(
            "sift-agent exposes two tools: `search` (in-process SearXNG "
            "search) and `fetch` (in-process crawl4ai page fetch). Use "
            "`search` for current web info and `fetch` to read a URL's "
            "content. Both tools return JSON."
        ),
        host=host,
        port=port,
        streamable_http_path=streamable_http_path,
        lifespan=_lifespan,
        json_response=json_response,
    )


# ---------------------------------------------------------------------------
# Tool bodies
# ---------------------------------------------------------------------------


def _normalize_filter(name: str | None) -> str:
    return name or "fit"


def _normalize_concurrency(n: int | None) -> int:
    if n is None or n < 1:
        return 5
    return n


def _run_search_sync(
    *,
    query: str,
    engine_names: list[str] | None,
    category: str,
    page: int,
    lang: str,
    safesearch: int,
    timeout: float | None,
) -> dict:
    """Synchronous body for the `search` tool. The tool wraps this in
    `asyncio.to_thread` so it never blocks the event loop.
    """
    return _runner.run_search(
        query=query,
        engine_names=engine_names,
        category=category,
        page=page,
        lang=lang,
        safesearch=safesearch,
        timeout=timeout,
    )


async def _do_fetch(
    *,
    urls: list[str],
    filter_name: str,
    query: str | None,
    concurrency: int,
    timeout: float,
    ctx: Context | None,
) -> _fetcher.FetchOutcome:
    """Fetch using the warm `Fetcher` from the lifespan (preferred) or
    the one-shot `fetch_urls` fallback (used by direct in-process tests
    that don't have a request context).
    """
    opts = _fetcher.FetchOptions(
        filter=filter_name,  # type: ignore[arg-type]
        query=query,
        timeout=timeout,
        concurrency=concurrency,
    )

    # Bad filter/query combos surface here, not as opaque server errors.
    if filter_name == "bm25" and not query:
        raise ToolError("--filter bm25 requires --query")

    fetcher_obj: _fetcher.Fetcher | None = None
    if ctx is not None:
        try:
            state = ctx.request_context.lifespan_context
            if state:
                fetcher_obj = state.get("fetcher")
        except Exception:
            fetcher_obj = None

    if fetcher_obj is not None:
        try:
            return await fetcher_obj.fetch(urls, opts)
        except _fetcher.CrawlImportError as exc:
            raise ToolError(f"crawl4ai unavailable: {exc}") from exc
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    # No warm browser available (e.g. direct in-process tool invocation
    # in tests). Drive the async pipeline directly — `asyncio.run` is not
    # safe inside a running event loop, so await `_run` inline.
    try:
        return await _fetcher._run(urls, opts)  # noqa: SLF001
    except _fetcher.CrawlImportError as exc:
        raise ToolError(f"crawl4ai unavailable: {exc}") from exc
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def _register_tools(app: FastMCP) -> None:
    """Attach the `search` and `fetch` tools to the given FastMCP app.

    Defining the handlers here (rather than decorating at import time) keeps
    the tools configurable per-app, which is how the in-process tests will
    exercise them.
    """

    @app.tool()
    async def search(
        query: str,
        engines: list[str] | None = None,
        category: str = "general",
        page: int = 1,
        lang: str = "all",
        safesearch: int = 0,
        timeout: float | None = None,
        allow: list[str] | None = None,
        block: list[str] | None = None,
        fetch: bool = False,
        fetch_top: int = 10,
        fetch_concurrency: int = 5,
        fetch_timeout: float = 20.0,
        fetch_filter: str = "fit",
        fetch_query: str | None = None,
        cache_ttl: float = 3600.0,
        no_cache: bool = False,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Run a SearXNG search in-process and return the JSON-serialisable
        result dict. With `fetch=true`, also fetch markdown for the top
        results."""
        if not query or not query.strip():
            raise ToolError("query is required")

        engine_names = (
            [e.strip() for e in engines if e and e.strip()]
            if engines
            else None
        )

        cache_key = _cache.make_key(
            "search",
            {
                "query": query,
                "engines": engine_names,
                "category": category,
                "page": page,
                "lang": lang,
                "safesearch": safesearch,
                "allow": sorted(allow or []),
                "block": sorted(block or []),
            },
        )
        cached = None if no_cache else _cache.get("search", cache_key, cache_ttl)
        try:
            if cached is not None:
                result = cached
            else:
                # Sync `run_search` off the event loop.
                result = await asyncio.to_thread(
                    _run_search_sync,
                    query=query,
                    engine_names=engine_names,
                    category=category,
                    page=page,
                    lang=lang,
                    safesearch=safesearch,
                    timeout=timeout,
                )
                if not no_cache:
                    _cache.set("search", cache_key, result)
        except _engines.UnknownEngineError as exc:
            raise ToolError(f"unknown engine: {exc}") from exc
        except _runner.InitError as exc:
            raise ToolError(f"initialization failed: {exc}") from exc

        if allow or block:
            result["results"] = _runner.apply_domain_filters(
                result.get("results", []) or [], allow, block
            )
            result["number_of_results"] = len(result["results"])

        if fetch:
            urls = [r["url"] for r in result.get("results", []) if r.get("url")]
            if fetch_top > 0:
                urls = urls[:fetch_top]
            urls = urls[:100]
            fetch_outcome = await _do_fetch(
                urls=urls,
                filter_name=_normalize_filter(fetch_filter),
                query=fetch_query or query,
                concurrency=_normalize_concurrency(fetch_concurrency),
                timeout=fetch_timeout,
                ctx=ctx,
            )
            result = serialize.embed_fetch_into_search(result, fetch_outcome)

        return result

    @app.tool()
    async def fetch(
        urls: list[str],
        concurrency: int = 5,
        timeout: float = 20.0,
        filter: str = "fit",
        query: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Fetch markdown for one or more URLs via crawl4ai and return the
        result dict. `urls` may be a list of URL strings."""
        if not urls:
            raise ToolError("at least one url is required")
        if len(urls) > 100:
            raise ToolError(f"too many URLs: {len(urls)} (hard cap is 100)")

        outcome = await _do_fetch(
            urls=urls,
            filter_name=_normalize_filter(filter),
            query=query,
            concurrency=_normalize_concurrency(concurrency),
            timeout=timeout,
            ctx=ctx,
        )
        return serialize.fetched_to_dict(outcome)


# ---------------------------------------------------------------------------
# Module-level app
# ---------------------------------------------------------------------------

_app: FastMCP | None = None


def get_app() -> FastMCP:
    """Return the module-level FastMCP app, building it on first use."""
    global _app
    if _app is None:
        _app = _make_app()
        _register_tools(_app)
    return _app


def build_app(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    streamable_http_path: str = DEFAULT_PATH,
) -> FastMCP:
    """Build a fresh FastMCP app with the tools registered. Used by the
    `serve` entry point so each invocation picks up the user's --host,
    --port, --path from the CLI.
    """
    app = _make_app(
        host=host,
        port=port,
        streamable_http_path=streamable_http_path,
    )
    _register_tools(app)
    return app


# ---------------------------------------------------------------------------
# Entrypoint: precheck + run
# ---------------------------------------------------------------------------


def serve(
    *,
    transport: Transport = "stdio",
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    path: str = DEFAULT_PATH,
) -> None:
    """Run the MCP server, selecting transport and binding.

    Performs the browser precheck first; exits non-zero on failure.
    """
    # Make sure logging is file-only before any stdio I/O. bootstrap() is
    # safe to call multiple times but the searx import is sticky, so only
    # the first call mutates env.
    if "searx" not in sys.modules:
        try:
            _bootstrap.bootstrap()
        except FileNotFoundError as exc:
            sys.stderr.write(f"error: {exc}\n")
            sys.exit(2)

    if not precheck_browser():
        sys.exit(1)

    # Normalize transport names.
    if transport == "http":
        transport = "streamable-http"

    app = build_app(host=host, port=port, streamable_http_path=path)

    log.info(
        "starting sift-agent mcp server: transport=%s host=%s port=%s path=%s",
        transport,
        host,
        port,
        path,
    )
    app.run(transport=transport)
