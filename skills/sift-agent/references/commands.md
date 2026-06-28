# sift-agent commands — full reference

## sift-agent search

Run a SearXNG search in-process and print JSON results to stdout.

### Flags

| Flag | Default | Env var | Notes |
|------|---------|---------|-------|
| `query` (positional, required) | — | — | Search query string |
| `--engines a,b,c` | (all enabled for category) | — | Comma-separated engine names |
| `--category general` | `general` | — | Must match a category in settings.yml |
| `--page 1` | `1` | — | Page number |
| `--lang all` | `all` | — | BCP-47-ish; `all`/`auto` accepted |
| `--safesearch 0` | `0` | — | `0`, `1`, `2` |
| `--timeout SECONDS` | (engine default) | — | Hard limit in seconds |
| `--settings PATH` | bundled `data/settings.yml` | `SEARXNG_SETTINGS_PATH` | Override settings file |
| `--log-file PATH` | `$XDG_STATE_HOME/sift/sift.log` | — | Rotating file, 1 MB × 3 |
| `--verbose` | off | — | Raises file log level to DEBUG |
| `--fetch` | off | — | Also fetch markdown for top results |
| `--fetch-top N` | `10` | — | How many results to fetch (0 = all, capped at 100) |
| `--concurrency N` | `5` | — | Parallel fetches |
| `--timeout-fetch SECONDS` | `20.0` | — | Per-URL fetch timeout |
| `--filter {fit,raw,bm25}` | `fit` | — | Content filter for crawl4ai |
| `--query STR` | (search query) | — | Filter query for bm25 |
| `--allow DOMAIN` | (none) | — | Repeatable; keep URLs whose host ends in this suffix |
| `--block DOMAIN` | (none) | — | Repeatable; drop URLs whose host ends in this suffix |
| `--cache-ttl SECONDS` | `3600` | — | TTL for cached entries (0 = never expire) |
| `--no-cache` | off | — | Bypass cache entirely |

### Domain filter behavior

`--allow` is applied first (inclusion), then `--block` excludes. Suffix match: `wikipedia.org` matches `en.wikipedia.org` and itself, but NOT `notwikipedia.org`.

### Examples

```sh
# Basic search
sift-agent search "linux kernel scheduler"

# Specific engines
sift-agent search "linux" --engines duckduckgo,wikipedia

# Category and page
sift-agent search "linux" --category it --page 2

# Fetch top 3 results with custom filter
sift-agent search "HTTP/3" --fetch --fetch-top 3 --filter bm25 --query "http/3 protocol"

# Domain filtering
sift-agent search "python releases" --allow python.org --allow wikipedia.org
sift-agent search "open source" --block reddit.com --block twitter.com
```

---

## sift-agent fetch

Fetch full-page markdown for URLs via crawl4ai (in-process). URLs from positional args, stdin (one per line, `#` comments), or piped search JSON.

### Flags

| Flag | Default | Notes |
|------|---------|-------|
| `urls` (positional) | (read from stdin) | URLs to fetch |
| `--concurrency N` | `5` | Parallel fetches |
| `--timeout SECONDS` | `20.0` | Per-URL timeout |
| `--filter {fit,raw,bm25}` | `fit` | Content filter |
| `--query STR` | (none) | Required for `bm25` filter |
| `--log-file PATH` | `$XDG_STATE_HOME/sift/sift.log` | Rotating file |
| `--verbose` | off | Raises file log level |
| `--settings PATH` | bundled | Kept for parity |

### Hard cap

Maximum **100 URLs** per invocation. Exceeding it exits with code 2.

### Examples

```sh
# Fetch URLs from arguments
sift-agent fetch https://en.wikipedia.org/wiki/Linux

# Pipe from search
sift-agent search "linux" --engines wikipedia | sift-agent fetch

# URL list on stdin (blank lines and # comments are ignored)
echo "https://example.com" | sift-agent fetch

# Custom filter with query
sift-agent fetch https://example.com --filter bm25 --query "my topic"
```

### stdin input shapes

1. **Search JSON** from `sift-agent search` — extracts URLs from `results[].url`, passes through `title`, `engine`, `score`, `category`, `content` fields.
2. **Raw URL list** — one URL per line, blank lines and `#`-prefixed comments ignored.
3. **Empty / TTY** — no URLs produced.

---

## sift-agent cache

Inspect or clear sift-agent's on-disk cache at `$XDG_CACHE_HOME/sift/`.

### Subcommands

```sh
sift-agent cache stats   # → {"root": "...", "entries": 12, "bytes": 48213}
sift-agent cache clear   # → {"removed": 12}
```

## Exit code reference

| Code | When | Notes |
|------|------|-------|
| `0` | Success | Even if results are empty |
| `1` | User error | Unknown engine, bad flag, all fetches failed |
| `2` | Internal error | Init failed, no URLs, hard cap exceeded |
| `3` | Dependency missing | crawl4ai not importable |

Special cases:
- `sift-agent fetch`: code 1 when all URLs failed, code 2 when no URLs or hard cap exceeded
- `sift-agent search --fetch`: never demotes exit code on fetch failures (errors in `fetch_errors[]`)
