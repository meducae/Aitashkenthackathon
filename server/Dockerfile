# API and worker image. Build context: repository root (docker build -f server/Dockerfile .)
FROM python:3.12-slim-bookworm AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/ ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim-bookworm
RUN groupadd --system xray && useradd --system --gid xray --home /app --no-create-home xray \
    && mkdir -p /app/var /app/data && chown -R xray:xray /app/var
WORKDIR /app/server
COPY --from=build --chown=xray:xray /app/server /app/server
COPY --chown=xray:xray data/reference /app/data/reference
ENV PATH="/app/server/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    XRAY_ENV=prod \
    XRAY_VAR_DIR=/app/var \
    XRAY_REFERENCE_DIR=/app/data/reference
USER xray
EXPOSE 8740
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8740/healthz', timeout=2).status == 200 else 1)"
CMD ["xray", "serve", "--host", "0.0.0.0", "--port", "8740", "--workers", "2", "--forwarded-allow-ips", "*"]
