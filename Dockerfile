# sift-agent MCP server image.
#
# The container is the primary distribution unit for the HTTP / litellm path.
# `uv sync` runs in project context, so `[tool.uv.extra-build-dependencies]`
# is honored and the git-based `searxng` dependency builds correctly — the
# exact thing `uv tool install` could not do. searxng source and the Chromium
# browser live inside the image, never on the host.
#
# Build context is the repo root (where this Dockerfile lives):
#   docker build -t sift-agent .
#   docker run --rm -p 8000:8000 sift-agent
#
# Override the bind/port by replacing the CMD args:
#   docker run --rm -p 9000:9000 sift-agent \
#     serve --transport http --host 0.0.0.0 --port 9000

FROM python:3.12-slim

# uv (provides the uv_build backend required by pyproject.toml).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# git is needed to resolve the `searxng @ git+...` dependency.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Stable, build/run-consistent browser cache so the startup precheck resolves
# the same Chromium it was provisioned with.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

WORKDIR /app
COPY . /app

# Resolve and build all deps (searxng builds here thanks to project context).
RUN uv sync --frozen --no-dev

# OS libraries Chromium needs, then provision the browser via the package's
# own `setup` command (crawl4ai-setup -> playwright install chromium + warmup).
RUN uv run playwright install-deps chromium \
    && uv run sift-agent setup

EXPOSE 8000

# `serve` runs the browser precheck first; on a correctly built image it
# passes instantly and otherwise fails loud before binding.
ENTRYPOINT ["uv", "run", "sift-agent"]
CMD ["serve", "--transport", "http", "--host", "0.0.0.0", "--port", "8000"]
