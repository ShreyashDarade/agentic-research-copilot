# One image for both processes: `research-api` (default) and `research-worker`.
FROM ghcr.io/astral-sh/uv:0.14.0-python3.14-trixie-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-install-project
COPY README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-editable

FROM python:3.14-slim-trixie
RUN groupadd --system --gid 999 app && useradd --system --uid 999 --gid 999 --create-home app
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    API_HOST=0.0.0.0 \
    FASTEMBED_CACHE_PATH=/home/app/embedding-models
USER app
WORKDIR /home/app
# Download the embedding models now, so a new worker starts without network access to them.
RUN python -c "from fastembed import SparseTextEmbedding, TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5'); SparseTextEmbedding('Qdrant/bm25')"
EXPOSE 8000
CMD ["research-api"]
