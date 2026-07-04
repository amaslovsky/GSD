# FinAlly multi-stage Dockerfile
# Stage 1: build Next.js static export
# Stage 2: Python + uv runtime serving backend API and frontend static files

# ---- Stage 1: frontend ----
FROM node:20-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: backend + bundled frontend ----
FROM python:3.12-slim

# Install curl for the docker-compose.test.yml healthcheck
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app

# Copy backend (including pyproject.toml and uv.lock) and install deps
COPY backend/ /app/backend/
WORKDIR /app/backend
RUN uv sync --frozen

# Copy frontend static export into /app/static
COPY --from=frontend /build/out /app/static

# Copy db directory placeholder (the runtime volume mounts /app/db)
COPY db/ /app/db/

# Run as non-root for safety
RUN useradd -m -r appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Tell FastAPI where the static frontend lives. (Local dev defaults to
# <repo>/frontend/out; this is the container path.)
ENV FINALLY_STATIC_DIR=/app/static

# --workers 1 because SSE + PriceCache are in-process state
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]