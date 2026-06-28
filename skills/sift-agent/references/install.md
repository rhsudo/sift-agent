# sift-agent — installation and setup

## Prerequisites

- **Python >= 3.12**
- **uv >= 0.11.3** — install from https://astral.sh/uv
- **npx skills** — for skill management (comes with Node.js/npm)

## Installation

### Install as a skill (recommended)

```sh
# From a local path
npx skills add /path/to/sift-agent --skill sift-agent

# From a GitHub repo
npx skills add https://github.com/<user>/sift-agent --skill sift-agent
```

The skill directory is self-contained: it includes source code, dependencies (`pyproject.toml` + `uv.lock`), and documentation. No separate install step is needed.

### Direct invocation (no installation)

```sh
# From the skill directory
cd skills/sift-agent
uv run --project . sift-agent search "query"

# Or specify the path directly
uv run --project skills/sift-agent sift-agent search "query"
```

**First run:** Creates `.venv/` and installs all dependencies (~30-60 seconds). Subsequent runs are fast. See [lifecycle.md](lifecycle.md) for details.

## Project structure

```
skills/sift-agent/
├── SKILL.md                    # Skill entry point
├── references/
│   ├── commands.md             # Full command reference
│   ├── schemas.md              # JSON output schemas
│   ├── install.md              # This file
│   └── lifecycle.md            # Skill lifecycle management
├── src/sift/                   # Source code
│   ├── cli.py                  # Typer entry point (all commands)
│   ├── runner.py               # In-process SearXNG search
│   ├── engines.py              # Engine resolution from settings.yml
│   ├── fetcher.py              # In-process crawl4ai page fetch
│   ├── serialize.py            # JSON serialization
│   ├── inputs.py               # stdin URL resolution
│   ├── cache.py                # On-disk cache
│   ├── bootstrap.py            # Logging + settings init
│   └── data/settings.yml       # Bundled SearXNG settings
├── pyproject.toml              # Distributable project config
├── uv.lock                     # Locked dependency versions
└── .gitignore                  # Excludes .venv/, __pycache__, etc.
```

## Environment variables

sift-agent reads only non-LLM environment variables. LLM-related
environment variables (`SIFT_LLM_*`, `SIFT_VLM`) are no longer
consulted and may be left set without effect.

| Variable | Used by | Notes |
|----------|---------|-------|
| `SEARXNG_SETTINGS_PATH` | bootstrap | Override settings.yml path |
| `XDG_STATE_HOME` | bootstrap | Default log file location |
| `XDG_CACHE_HOME` | cache | Default cache location |
| `UV_PROJECT_ENVIRONMENT` | uv | Custom venv location (see lifecycle.md) |

## Testing

```sh
# All mocked tests (no live network, no browser)
uv run --project skills/sift-agent pytest

# Live crawl test (requires crawl4ai browser bundle)
SEARXNG_CLI_LIVE_CRAWL=1 uv run --project skills/sift-agent pytest -k live
```

## Logging

All logs go to a rotating file (1 MB × 3 backups) at:
- `$XDG_STATE_HOME/sift/sift.log` (defaults to `~/.local/state/sift/sift.log`)

Override with `--log-file` or `--verbose` (raises to DEBUG).

## Caching

Search responses are cached on-disk at `$XDG_CACHE_HOME/sift/` (defaults to `~/.cache/sift/`):
- SHA-256 keyed JSON files
- Default TTL: 3600 seconds (1 hour)
- `--cache-ttl 0` disables expiration
- `--no-cache` bypasses read and write
- `sift-agent cache stats` / `sift-agent cache clear` for management
