# Skill Lifecycle — Managing sift-agent

This document covers how to install, update, and troubleshoot the `sift-agent` skill.

## Installation

Install the skill from a repository:

```sh
npx skills add <repo-url> --skill sift-agent
```

Or add from a local path:

```sh
npx skills add /path/to/sift-agent --skill sift-agent
```

The skill directory is self-contained: it includes source code, dependencies (`pyproject.toml` + `uv.lock`), and documentation. No separate install step is needed.

## First-run behavior

The first invocation triggers automatic virtual environment creation:

```sh
uv run --project skills/sift-agent sift-agent search "hello world"
```

**What happens:**
1. `uv` detects no `.venv/` in the skill directory
2. It resolves all 100+ dependencies from `uv.lock` (including searxng from Git)
3. It creates `.venv/` inside the skill directory (~645MB)
4. It runs the command

**Expected duration:** 30–60 seconds on first run. Subsequent runs are near-instant.

**Disk usage:**
- Skill directory (source + deps): ~10MB
- `.venv/` after first run: ~645MB

## Venv location configuration

By default, the virtual environment lives at `skills/sift-agent/.venv/`. To redirect it elsewhere:

```sh
# Option 1: Set per-session
export UV_PROJECT_ENVIRONMENT=~/.cache/sift-agent/.venv

# Option 2: Add to shell profile (~/.bashrc, ~/.zshrc, etc.)
echo 'export UV_PROJECT_ENVIRONMENT=~/.cache/sift-agent/.venv' >> ~/.zshrc
```

**Why redirect?** Centralizing the venv keeps the skills directory small and avoids duplicating the same environment across multiple skill installations.

**Requirements:** The target directory must be writable. `uv` creates it if it doesn't exist.

## Update procedure

When the skill is updated (via `npx skills update`), the source code and `pyproject.toml` may change. The `uv.lock` and `.venv/` may need to be regenerated.

### Standard update

```sh
# Update the skill
npx skills update sift-agent

# If dependencies changed, regenerate lock and reinstall
cd skills/sift-agent
uv lock
uv run --project . sift-agent --help   # triggers venv rebuild if needed
```

### When venv rebuild is required

Rebuild the venv if:
- `pyproject.toml` dependencies changed
- `uv.lock` was updated
- You see import errors after an update

```sh
# Force clean rebuild
rm -rf skills/sift-agent/.venv
uv run --project skills/sift-agent sift-agent --help
```

## Troubleshooting

### Stale venv

**Symptoms:** `ModuleNotFoundError` after updating the skill.

**Fix:**
```sh
rm -rf skills/sift-agent/.venv
uv run --project skills/sift-agent sift-agent --help
```

### lxml import errors

**Symptoms:** `ImportError: cannot import name 'etree' from 'lxml'`

**Cause:** Version conflict between searxng (requires `lxml==6.1.1`) and crawl4ai (pins `lxml~=5.3`). The skill's `pyproject.toml` forces `lxml==6.1.1` via `override-dependencies`, but a stale or manually-modified venv may have the wrong version.

**Fix:**
```sh
rm -rf skills/sift-agent/.venv
uv run --project skills/sift-agent sift-agent --help
```

### searxng import errors

**Symptoms:** `ImportError: cannot import name 'searx' from 'searxng'`

**Cause:** The Git-pinned searxng commit may have changed its internal API. Check the installed version:

```sh
uv run --project skills/sift-agent python -c "import searxng; print(searxng.__version__)"
```

**Fix:** If the version doesn't match the pinned commit (`2026.5.25+28ef4f744`), regenerate:
```sh
cd skills/sift-agent
rm -rf .venv
uv lock
uv run --project . sift-agent --help
```

### Permission errors

**Symptoms:** `PermissionError` when creating `.venv/` or writing cache.

**Fix:**
```sh
# Check ownership
ls -la skills/sift-agent/

# Fix if needed
chmod -R u+rw skills/sift-agent/

# Or redirect venv to a user-writable location
export UV_PROJECT_ENVIRONMENT=~/.cache/sift-agent/.venv
```

### Cache corruption

**Symptoms:** `JSONDecodeError` or unexpected output from cache.

**Fix:**
```sh
uv run --project skills/sift-agent sift-agent cache clear
```

## Environment variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `SIFT_LLM_HOST` | OpenAI-compatible LLM base URL | `http://localhost:11434/v1` |
| `SIFT_LLM_APIKEY` | API key for LLM endpoint | `ollama` |
| `SIFT_LLM_MODEL` | Model identifier for synthesis | `qwen2.5:3b` |
| `SIFT_VLM` | Enable vision-language model (set to `1`) | unset |
| `UV_PROJECT_ENVIRONMENT` | Custom venv location | `.venv/` in skill dir |

Set via shell or command invocation:
```sh
SIFT_LLM_HOST=https://api.openai.com/v1 \
SIFT_LLM_APIKEY=sk-... \
SIFT_LLM_MODEL=gpt-4o \
uv run --project skills/sift-agent sift-agent search "query" --summary
```
