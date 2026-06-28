"""Thin argparse entry point for `sift-agent`.

Two subcommands:
- `sift-agent serve` — start the MCP server (stdio or Streamable HTTP).
- `sift-agent setup` — install the Chromium browser for crawl4ai.

The CLI does no work of its own; the MCP server module owns the
precheck, lifespan, and tool bodies.
"""
from __future__ import annotations

import argparse
import sys

from . import mcp_server


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sift-agent",
        description=(
            "sift-agent — search the web via SearXNG and read pages via "
            "crawl4ai, in-process. Exposes the result as an MCP server."
        ),
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # serve ------------------------------------------------------------------
    p_serve = sub.add_parser(
        "serve",
        help="Start the MCP server (default: stdio).",
        description=(
            "Start the sift-agent MCP server. Use --transport http to bind "
            "a Streamable HTTP endpoint on --host/--port at --path "
            "(default /mcp). The endpoint is unauthenticated — bind to "
            "loopback or front with a gateway."
        ),
    )
    p_serve.add_argument(
        "--transport",
        choices=("stdio", "http", "streamable-http"),
        default="stdio",
        help="MCP transport: stdio (default) or http (Streamable HTTP).",
    )
    p_serve.add_argument(
        "--host",
        default=mcp_server.DEFAULT_HOST,
        help=(
            "Bind host for the HTTP transport "
            f"(default: {mcp_server.DEFAULT_HOST})."
        ),
    )
    p_serve.add_argument(
        "--port",
        type=int,
        default=mcp_server.DEFAULT_PORT,
        help=(
            "Bind port for the HTTP transport "
            f"(default: {mcp_server.DEFAULT_PORT})."
        ),
    )
    p_serve.add_argument(
        "--path",
        default=mcp_server.DEFAULT_PATH,
        help=(
            "Streamable HTTP request path "
            f"(default: {mcp_server.DEFAULT_PATH})."
        ),
    )

    # setup ------------------------------------------------------------------
    sub.add_parser(
        "setup",
        help="Install the Chromium browser required by crawl4ai.",
        description=(
            "Install the Chromium browser required by crawl4ai/playwright. "
            "Idempotent — safe to re-run."
        ),
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Argparse entry point. Returns a Unix-style exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        # argparse-level validation for the http port.
        if args.transport in ("http", "streamable-http"):
            if not (1 <= args.port <= 65535):
                parser.error(f"--port must be 1..65535, got {args.port}")
            if not args.path.startswith("/"):
                parser.error(f"--path must start with '/', got {args.path!r}")
        mcp_server.serve(
            transport=args.transport,
            host=args.host,
            port=args.port,
            path=args.path,
        )
        return 0
    elif args.command == "setup":
        return mcp_server.setup_browser()
    else:  # pragma: no cover - argparse `required=True` blocks this
        parser.error(f"unknown command: {args.command}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
