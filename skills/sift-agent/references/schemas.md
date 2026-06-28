# sift-agent JSON output schemas

## sift-agent search output

```jsonc
{
  "query": "linux",
  "engines_used": ["wikipedia", "duckduckgo"],
  "results": [
    {
      "title": "Linux",
      "url": "https://en.wikipedia.org/wiki/Linux",
      "content": "Linux is a family of open-source Unix-like operating systems...",
      "engine": "wikipedia",
      "score": 1.0,
      "category": "general"
    }
  ],
  "answers": [],
  "infoboxes": [],
  "suggestions": [],
  "corrections": [],
  "unresponsive_engines": [
    { "engine": "name", "error_type": "timeout" }
  ],
  "number_of_results": 1,
  "elapsed_seconds": 0.84
}
```

**Notes:**
- Empty collections are always `[]` — never omitted, never `null`
- `error_type` on unresponsive engines: one of `timeout`, `http_error`, `network`, `filter_failed`, `invalid_url`

### With `--fetch` (inline fetch)

Additional fields on each result:

```jsonc
{
  // ... standard result fields
  "markdown": "# Linux\n\n... full page markdown ...",
  "filter": "fit"  // the filter that was used
}
```

Unfetched results get `"markdown": null, "filter": null`. A top-level `fetch_errors[]` is always present when `--fetch` is used.

---

## sift-agent fetch output

```jsonc
{
  "results": [
    {
      "url": "https://example.com",
      "markdown": "# Example Domain\n...",
      "filter": "fit"
      // When piped from search, also:
      // "title": "...",
      // "engine": "...",
      // "score": 1.0,
      // "category": "general",
      // "content": "..."
    }
  ],
  "fetch_errors": [
    { "url": "...", "error_type": "timeout", "message": "timed out" }
  ],
  "elapsed_seconds": 1.23
}
```

**Notes:**
- `error_type`: one of `timeout`, `http_error`, `network`, `filter_failed`, `invalid_url`

---

## sift-agent cache output

### `cache stats`

```jsonc
{
  "root": "/Users/rh/.cache/sift",
  "entries": 12,
  "bytes": 48213
}
```

### `cache clear`

```jsonc
{ "removed": 12 }
```
