# One image for both services (API and UI). Build from the repo root:
#   docker build -f docker/Dockerfile -t dataguia .

# ---------- Stage 1: install dependencies with uv ----------
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies first, so this layer is cached while only the code changes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---------- Stage 2: small runtime image, no uv, no build tools ----------
FROM python:3.12-slim AS runtime

# Unprivileged user: if the app is ever compromised, it can't act as root.
RUN groupadd --system --gid 10001 dataguia \
    && useradd --system --uid 10001 --gid dataguia --create-home dataguia

WORKDIR /app

# Code and dependencies are owned by root and read-only for the app user.
COPY --from=builder /app/.venv /app/.venv
COPY locales ./locales
COPY ui ./ui
COPY .streamlit ./.streamlit

# The only folders the app can write to: company workspaces and their daily backups.
RUN mkdir -p /app/data /app/backups && chown dataguia:dataguia /app/data /app/backups

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATAGUIA_DATA_DIR=/app/data \
    DATAGUIA_LOCALES_DIR=/app/locales \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

USER dataguia

EXPOSE 8000 8501

# Default: the API. docker-compose overrides this for the UI.
CMD ["uvicorn", "dataguia.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
