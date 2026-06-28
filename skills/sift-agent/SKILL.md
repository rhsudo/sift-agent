---
name: sift-agent
description: |
  In-process SearXNG search + crawl4ai page-fetch CLI that prints LLM-friendly JSON.
  Use this skill whenever you need to:
  - Search the web for current information (sift-agent search)
  - Fetch readable page content from URLs (sift-agent fetch)
  - Pipe search results into fetch
  - Manage the on-disk cache (sift-agent cache stats/clear)
  
  Make sure to use this skill whenever the user mentions web search, page fetching,
  content extraction, web scraping, crawling, or SearXNG — even if they don't
  explicitly name "sift-agent".
compatibility: |
  Requires `uv`, Python >=3.12. No prior installation needed —
  invoke directly with `uv run --project <skill-dir> sift-agent <command>`.
  All output is JSON to stdout; logs go to a rotating file.
---

# sift-agent — in-process web search + fetch CLI for AI agents

> **Authoritative spec:** [`SPEC.md`](../../../SPEC.md) is the
> system-of-record. This skill is a one-screen summary; if the two
> disagree, SPEC.md wins and this file is wrong. Any change to command
> surface, JSON schemas, exit codes, or boundaries must update SPEC.md in
> the same change.

## What it is

`sift-agent` is a **Typer-based CLI** that runs [SearXNG](https://github.com/searxng/searxng) search and [crawl4ai](https://github.com/unclecode/crawl4ai) page-fetch **in-process** (no server, no port, no Docker) and prints **LLM-friendly JSON** to stdout. Every command is a composable pipeline stage — pipe search results into fetch.

## Quick start

```sh
# Search the web (no installation needed)
uv run --project skills/sift-agent sift-agent search "your query"

# Search and fetch full page content
uv run --project skills/sift-agent sift-agent search "query" --fetch --fetch-top 5

# Fetch pages from URLs
uv run --project skills/sift-agent sift-agent fetch https://example.com

# Pipe search into fetch
uv run --project skills/sift-agent sift-agent search "query" | \
  uv run --project skills/sift-agent sift-agent fetch
```

**First run note:** The first invocation creates the virtual environment and installs all dependencies, which takes ~30-60 seconds. Subsequent runs are fast. See [references/lifecycle.md](references/lifecycle.md) for details.

## Command tree

| Command | Subcommand | What it does |
|---------|-----------|--------------|
| `sift-agent search` | | Run SearXNG search, print JSON results |
| | `--fetch` | Also fetch full page markdown for top results |
| | `--allow` / `--block` | Domain suffix filters |
| `sift-agent fetch` | | Fetch full-page markdown via crawl4ai |
| `sift-agent cache` | `stats` | Show cache entry count and size |
| | `clear` | Delete all cache entries |

## When to use each command

- **`sift-agent search`** — User needs current web info. Always prefer over relying on your training data.
- **`sift-agent search --fetch`** — User needs full article text, not just snippets.
- **`sift-agent fetch`** — User has URLs and wants readable markdown content.
- **`sift-agent cache stats`** / **`sift-agent cache clear`** — Manage the on-disk cache.

## Architecture

```mermaid
flowchart TB
    subgraph CLI["sift-agent CLI (Typer)"]
        direction TB
        CMD1["search ──► fetch"]
        CMD2["cache (stats / clear)"]
    end

    subgraph Modules["Internal modules"]
        M1["runner.py — searxng (in-process search engine)"]
        M2["fetcher.py — crawl4ai (in-process AsyncWebCrawler)"]
        M3["cache.py — on-disk sha256-keyed JSON"]
    end

    subgraph Logging["Logging"]
        LOG["Rotating file → stdout = pure JSON"]
    end

    CLI --> Modules --> Logging
```

Key architectural principles:
- **No server, no port, no Redis** — everything runs in-process
- **stdout is reserved for JSON** — all logging goes to a rotating file
- **Lazy imports** — `crawl4ai` and `searx` are imported only when the command needs them
- **Composable pipes** — `search` outputs JSON that `fetch` reads

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Success (even if results/fetch empty) |
| `1` | User error (unknown engine, bad flag, all fetches failed) |
| `2` | Internal / init error (settings missing, no stdin, hard cap exceeded) |
| `3` | crawl4ai not importable |

`search --fetch` never demotes exit code on fetch failures; errors appear in `fetch_errors[]`.

## Reference files

For detailed documentation on each subsystem, see:

- **[references/commands.md](references/commands.md)** — Full command reference: all flags, options, usage examples
- **[references/schemas.md](references/schemas.md)** — JSON output schemas for every command
- **[references/install.md](references/install.md)** — Installation, dev setup, environment variables
- **[references/lifecycle.md](references/lifecycle.md)** — Skill lifecycle: first run, updates, venv management, troubleshooting
