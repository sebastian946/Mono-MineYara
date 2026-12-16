# Image for the Mine Yara API. Locally: docker compose from the repository root.
# On a PaaS: build from backend/ (see render.yaml); start.sh migrates and serves on $PORT.
FROM python:3.13-slim

# uv installs the dependencies exactly as pinned in uv.lock. The version is pinned so a new
# uv release cannot change a build.
COPY --from=ghcr.io/astral-sh/uv:0.11.12 /uv /bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install dependencies first so this layer is reused while only the code changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

# Do not run the server as root.
RUN useradd --create-home appuser && chmod +x start.sh
USER appuser

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=4)"

CMD ["./start.sh"]
