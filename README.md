# sift-agent

An **MCP server** that runs **SearXNG** searches and **crawl4ai**
page-fetches **in-process**, exposing two tools — `search` and `fetch` — to
an LLM agent host over **stdio** (default) or **Streamable HTTP**. It launches
Chromium once and reuses it across every call.

- No Flask server, no Redis, no multi-user state; the server holds one warm
  browser for its process lifetime.
- Bundled minimal `settings.yml` with the default-enabled engines.
- All logs go to a rotating file / stderr; under stdio, stdout carries only
  MCP JSON-RPC.

The server has no shell or skill surface: an agent host reaches it only over
MCP. The tool schemas are derived from the typed handler signatures in
`src/sift_agent/mcp_server.py`, and the behavioural contract (fail-loud
precheck, stdout purity, warm-browser reuse) is pinned by the test suite — so
the code and `tests/` are the source of truth, not a separate spec document.

## Get the code

There is no PyPI release. Both launch paths below build from a local clone of
this (private) repository, so clone it first — the package lives at the repo
root:

```sh
git clone <repo-url> sift-agent
cd sift-agent
```

All subsequent commands are run from that repo root.

## Run as an MCP server

The server is the product surface. Two launch paths:

### A. Container (primary — for the HTTP / gateway path)

`uv tool install` cannot build the git-based `searxng` dependency (it skips
the project's `[tool.uv.extra-build-dependencies]`). The container sidesteps
that entirely: it builds with `uv sync` in project context — where those build
deps *are* honored — and bakes the provisioned Chromium into the image, so
nothing (searxng source or browser) ever lands on the host.

```sh
# Build (context is the repo root) and run the Streamable HTTP endpoint
docker build -t sift-agent .
docker run --rm -p 8000:8000 sift-agent
# -> MCP endpoint at http://127.0.0.1:8000/mcp
```

The endpoint is **unauthenticated**. Keep it on loopback / a trusted network
and front it with a gateway (e.g. litellm) that owns auth. Point the gateway
at the `/mcp` URL:

```yaml
# litellm config.yaml
mcp_servers:
  sift_agent:
    url: "http://127.0.0.1:8000/mcp"
    transport: "http"   # modern Streamable HTTP (not the deprecated HTTP+SSE)
```

Override the bind/port without rebuilding by replacing the command:

```sh
docker run --rm -p 9000:9000 sift-agent \
  serve --transport http --host 0.0.0.0 --port 9000
```

### B. Local stdio (for an agent host that spawns the process)

For a client (opencode, pi, …) that launches the server itself, run it from the
clone via `uv run` — same project context, so searxng builds and no global
install is needed. First provision the browser once with `sift-agent setup`:

```sh
uv run sift-agent setup
```

Then add an `mcpServers` entry that spawns the server over stdio. The agent
host may launch from any working directory, so point `--project` at the
absolute path of the clone:

```jsonc
{
  "mcpServers": {
    "sift-agent": {
      "command": "uv",
      "args": ["run", "--project", "/abs/path/to/sift-agent",
               "sift-agent", "serve"]
    }
  }
}
```

## CLI

The single entry point is `sift-agent` (a thin argparse launcher — no Typer,
no subcommands beyond the two below). Full surface:

| Command | What it does |
| --- | --- |
| `sift-agent serve` | Start the MCP server (default transport: stdio) |
| `sift-agent serve --transport http --host <h> --port <p> --path /mcp` | Bind a Streamable HTTP endpoint |
| `sift-agent setup` | Install the Chromium browser required by crawl4ai (idempotent) |

`serve` flags:

| Flag | Default | Notes |
| --- | --- | --- |
| `--transport {stdio,http,streamable-http}` | `stdio` | `http` is an alias for `streamable-http` |
| `--host` | `127.0.0.1` | Bind host for the HTTP transport |
| `--port` | `8000` | Bind port for the HTTP transport |
| `--path` | `/mcp` | Streamable HTTP request path |

## MCP tools

The server exposes exactly two tools. The authoritative input/output schemas
are the typed handler signatures in `src/sift_agent/mcp_server.py` (FastMCP
derives the JSON schema from them); quick reference:

### `search(query, …) → dict`

In-process SearXNG search. Optional: `engines`, `category`, `page`, `lang`,
`safesearch`, `timeout`, `allow` / `block` (domain suffix filters),
`fetch=true` (also fetch markdown for the top results), `fetch_top`,
`fetch_concurrency`, `fetch_timeout`, `fetch_filter {fit,raw,bm25}`,
`fetch_query`, `cache_ttl`, `no_cache`.

The sync search call is offloaded to a worker thread so the event loop is
never blocked. Bad input (unknown engine, etc.) surfaces as an MCP tool
error; the server stays up.

### `fetch(urls, …) → dict`

In-process crawl4ai page fetch over the warm browser. `urls` is a list
(hard cap 100). Optional: `concurrency`, `timeout`, `filter {fit,raw,bm25}`,
`query` (required for `bm25`).

Result shape: `results[]` (per-URL `url`, `markdown`, `filter`), top-level
`fetch_errors[]` (`url`, `error_type`, `message`), and `elapsed_seconds`.
`error_type` is one of `timeout`, `http_error`, `network`, `filter_failed`,
`invalid_url`.

## Install

### A. One-liner (private forge, primary)

Installs the pinned commit into `$XDG_DATA_HOME/sift-agent`, symlinks
`~/.local/bin/sift-agent`, and provisions Chromium:

```sh
curl -LsSf https://raw.githubusercontent.com/rhsudo/sift-agent/main/install.sh | bash
```

Requires an SSH deploy key for the private repo and network for Chromium.
If Pi is installed, the script also registers sift-agent in Pi's own MCP
config (`<pi agent dir>/mcp.json`) — the shared `~/.config/mcp/mcp.json` is
left untouched, so Claude/Cursor are unaffected. Restart Pi or run `/reload`
after installing. Then point your MCP client at the installed binary:

```jsonc
{ "mcpServers": { "sift-agent": { "command": "/path/to/.local/bin/sift-agent", "args": ["serve"] } } }
```

### B. From a local clone

Same as above but you build from the clone you already have — useful when
editing the code:

```sh
uv sync --no-dev
uv run sift-agent setup
uv run sift-agent serve
```

### Prerequisites

- [`uv`](https://docs.astral.sh/uv/) (provides the `uv_build` backend and
  resolves the git-pinned `searxng` dependency).
- `git` (needed to fetch `searxng @ git+…`).
- For the container path: Docker.

Clone the repo (see [Get the code](#get-the-code)), then choose a path:

- **Container (primary):** see
  [Run as an MCP server § A](#a-container-primary--for-the-http--gateway-path).
  The image is the supported distribution.
- **Local stdio (spawners / development):** see
  [Run as an MCP server § B](#b-local-stdio-for-an-agent-host-that-spawns-the-process).

Run the server in the foreground for debugging:

```sh
uv run sift-agent serve
# or
uv run sift-agent serve --transport http
```

### Why not `uv tool install`?

`uv tool install` does not honor the project's
`[tool.uv.extra-build-dependencies]`, so it cannot build the git-pinned
`searxng` dependency. The container path uses `uv sync` in project context
where the block **is** honored; the local-stdio path does the same via
`uv run` from the clone. Both are explicit, which is why there is no install
script — `uv run sift-agent setup` is the whole install.

## Architecture

```mermaid
flowchart TB
    subgraph Host["Host (stdio) or Container (HTTP)"]
        CLI["sift-agent serve / setup (argparse)"]
    end

    subgraph MCP["MCP server (mcp_server.py)"]
        TOOLS["search / fetch tools"]
        LIFE["Lifespan: SearxNG init + warm AsyncWebCrawler"]
    end

    subgraph Core["In-process core"]
        RUN["runner.py — SearXNG search"]
        FETCH["fetcher.py — crawl4ai Fetcher"]
        CACHE["cache.py — on-disk sha256 JSON"]
    end

    CLI --> TOOLS
    TOOLS --> LIFE
    LIFE --> FETCH
    TOOLS --> RUN
    TOOLS --> CACHE
    RUN --> CACHE
```

Key principles:

- **One process, one warm browser** — the lifespan opens `AsyncWebCrawler`
  once and reuses it across every `fetch` call.
- **Transport-agnostic tools** — the same `search` and `fetch` tool bodies
  back both stdio and Streamable HTTP. The transport only changes how
  `mcp.run` is called.
- **Logging never on stdout under stdio** — JSON-RPC owns stdout; logs go to
  `$XDG_STATE_HOME/sift_agent/sift_agent.log` and stderr.
- **Lazy imports** — `crawl4ai` and `searx` are imported only when needed;
  the lifespan is what actually touches them.

## Test

```sh
uv run pytest
```

The suite covers the reusable core, the MCP tools, the HTTP transport
end-to-end (uvicorn + in-process MCP client), the browser precheck + setup
command, and the warm-crawler reuse.

## Troubleshooting

- **`ImportError: cannot import name 'etree' from 'lxml'`** — a stale venv built
  against the wrong lxml. searxng pins `lxml==6.1.1` and crawl4ai pins `~=5.3`;
  `pyproject.toml` forces `6.1.1` via `override-dependencies`. Rebuild the venv:
  `rm -rf .venv && uv run sift-agent --help`.
- **First agent spawn is slow / times out** — the first `uv run` compiles
  searxng (~30–60s, ~645MB venv). Run `uv run sift-agent setup` once after
  cloning to pre-warm it, then spawns are near-instant.

## License

AGPL-3.0-or-later (matches upstream SearXNG).
