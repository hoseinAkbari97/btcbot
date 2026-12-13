ARG UV_VERSION=0.11.28

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM python:3.12-slim

# Development tooling (ruff, pytest, mypy, ...) is opt-in; the runtime image
# does not need it. Build with INSTALL_DEV=true for `make test/lint/format`.
ARG INSTALL_DEV=false

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UV_LINK_MODE=copy

# Install uv for rapid dependency resolution
COPY --from=uv /uv /bin/uv

# Copy the lockfile too, so the install below is fully pinned rather than a
# fresh resolution of the direct dependencies only.
COPY pyproject.toml uv.lock README.md ./

# Install dependencies first (without building the local package). uv export
# reads uv.lock, which pins every transitive dependency.
RUN if [ "$INSTALL_DEV" = "true" ]; then \
        uv export --frozen --no-emit-project --extra dev --no-hashes -o /tmp/requirements.txt; \
    else \
        uv export --frozen --no-emit-project --no-hashes -o /tmp/requirements.txt; \
    fi \
    && uv pip install --system --no-cache -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt

# Copy the actual code
COPY backend/ ./backend/
COPY --chmod=755 scripts/backend-entrypoint.sh /usr/local/bin/backend-entrypoint

# Install the project itself (editable or standard)
RUN uv pip install --system --no-cache --no-deps -e .

RUN useradd -m -u 1000 appuser && \
    mkdir -p /app/data/raw /app/data/parquet && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

ENTRYPOINT ["backend-entrypoint"]
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
