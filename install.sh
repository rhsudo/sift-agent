#!/usr/bin/env bash
# sift-agent installer
# Usage:
#   curl -LsSf https://raw.githubusercontent.com/rhsudo/sift-agent/main/install.sh | bash
set -euo pipefail

# Private repo — SSH required (curl|bash only works on a host with the deploy key).
# Use ssh:// URL form: `git+ssh://` is what uv pip accepts (scp-style git@host:path fails).
REPO="ssh://git@github.com/rhsudo/sift-agent.git"
SXNG_REPO="https://github.com/searxng/searxng"
# Pinned searxng commit — keep in sync with pyproject.toml [tool.uv.sources].
# SearXNG has zero git tags; this SHA is the only stable pin that exists.
SXNG_REV="28ef4f744"
# Pinned sift-agent commit — update when cutting a release. No git tags yet; pin to
# the latest known-good commit so install.sh doesn't drift to unreleased code.
SIFT_AGENT_REV="c238cd8bcea8ab8836b70e4f045c83197b38d9ff"
SIFT_AGENT_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/sift-agent"
TOOL_BIN="${HOME}/.local/bin"

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# ── uv ───────────────────────────────────────────────────────────────────────

if command -v uv >/dev/null 2>&1; then
  ok "uv found: $(uv --version)"
else
  info "uv not found — installing"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  command -v uv >/dev/null 2>&1 || \
    die "uv installed but not on PATH — open a new shell and re-run"
  ok "uv installed: $(uv --version)"
fi

# ── venv ─────────────────────────────────────────────────────────────────────

PYTHON="$SIFT_AGENT_HOME/bin/python"
if [ ! -x "$PYTHON" ]; then
  info "creating environment at $SIFT_AGENT_HOME"
  uv venv --clear "$SIFT_AGENT_HOME"
else
  ok "environment exists at $SIFT_AGENT_HOME"
fi

# ── searxng ──────────────────────────────────────────────────────────────────
# SearXNG is not on PyPI and its setup.py imports at build time, so we must
# pre-install its build deps and build with --no-build-isolation.
# Versions pinned to match the resolved uv.lock. Keep in sync with
# pyproject.toml [tool.uv.extra-build-dependencies].

info "installing searxng build dependencies"
uv pip install --quiet --python "$PYTHON" \
  "msgspec==0.21.1" "setuptools==83.0.0" "pyyaml==6.0.3" "babel==2.18.0" \
  "flask==3.1.3" "flask-babel==4.0.0" "jinja2==3.1.6" \
  "lxml==6.1.1" "pygments==2.20.0" "python-dateutil==2.9.0.post0" \
  "httpx[http2]==0.28.1" "httpx-socks[asyncio]==0.10.0" \
  "markdown-it-py==4.2.0" "isodate==0.7.2" "whitenoise==6.12.0" \
  "certifi==2026.5.20" "typing_extensions==4.15.0" "sniffio==1.3.1" \
  "valkey==6.1.1"

info "installing searxng @ $SXNG_REV"
uv pip install --quiet --python "$PYTHON" \
  --no-build-isolation \
  "git+$SXNG_REPO@$SXNG_REV"

# ── sift-agent ───────────────────────────────────────────────────────────────

info "installing sift-agent @ $SIFT_AGENT_REV"
_OVERRIDE=$(mktemp)
printf 'lxml==6.1.1\n' > "$_OVERRIDE"
uv pip install --quiet --python "$PYTHON" \
  --override "$_OVERRIDE" \
  "git+$REPO@$SIFT_AGENT_REV"
rm -f "$_OVERRIDE"

# ── Chromium (crawl4ai/playwright) ───────────────────────────────────────────

info "installing Chromium browser"
"$SIFT_AGENT_HOME/bin/sift-agent" setup >/dev/null

# ── PATH / wrapper ───────────────────────────────────────────────────────────

mkdir -p "$TOOL_BIN"
ln -sf "$SIFT_AGENT_HOME/bin/sift-agent" "$TOOL_BIN/sift-agent"
ok "linked $TOOL_BIN/sift-agent → $SIFT_AGENT_HOME/bin/sift-agent"

case ":$PATH:" in
  *":$TOOL_BIN:"*) ;;
  *)
    printf '\n\033[1;33mnote:\033[0m add %s to your PATH:\n' "$TOOL_BIN"
    printf '  echo '\''export PATH="%s:$PATH"'\'' >> ~/.zshrc\n\n' "$TOOL_BIN"
    ;;
esac

# ── Pi MCP registration ───────────────────────────────────────────────────────
# Register sift-agent as an MCP server for the Pi coding agent (pi) so agents
# get in-process search without a remote SearXNG server. Only touches Pi's own
# config (not the shared ~/.config/mcp/mcp.json, so Claude/Cursor are unaffected).

PI_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
if [ -d "$PI_DIR" ]; then
  info "registering sift-agent with Pi at $PI_DIR/mcp.json"
  "$PYTHON" - "$PI_DIR/mcp.json" "$TOOL_BIN/sift-agent" <<'PY' || die "could not register with Pi"
import json, os, sys
path, binpath = sys.argv[1], sys.argv[2]
data = {}
if os.path.exists(path):
    try:
        data = json.load(open(path))
    except Exception:
        data = {}
data.setdefault("mcpServers", {})["sift-agent"] = {
    "command": binpath,
    "args": ["serve"],
}
tmp = path + ".tmp"
json.dump(data, open(tmp, "w"), indent=2)
os.replace(tmp, path)
print("  ✓ sift-agent registered for Pi")
PY
  ok "restart Pi or run /reload to load the sift-agent tools"
else
  ok "Pi not detected ($PI_DIR missing) — skipping MCP registration"
  printf '  add manually: { "mcpServers": { "sift-agent": { "command": "%s", "args": ["serve"] } } }\n' "$TOOL_BIN/sift-agent"
fi

info "done — sift-agent installed at $TOOL_BIN/sift-agent"
