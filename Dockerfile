# Même image Python pour la construction et l'exécution : le venv pointe vers
# /usr/local/bin/python3.12 et doit le retrouver à l'identique.
ARG PYTHON_IMAGE=python:3.12-slim

FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci
COPY src/frontend/ ./
RUN npm run build

FROM ${PYTHON_IMAGE} AS backend
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
# Python système uniquement (pas de Python géré par uv hors du venv copié),
# bytecode précompilé car la racine est en lecture seule à l'exécution.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
COPY src/backend/pyproject.toml src/backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/backend/zeroloot /app/zeroloot
RUN /app/.venv/bin/python -m compileall -q /app/zeroloot

FROM ${PYTHON_IMAGE}
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    ZEROLOOT_DATA_DIR=/data \
    ZEROLOOT_STATIC_DIR=/app/static \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN groupadd --gid 10001 zeroloot \
    && useradd --uid 10001 --gid 10001 --no-create-home zeroloot \
    && install -d -o 10001 -g 10001 /data
COPY --from=backend /app/.venv /app/.venv
COPY --from=backend /app/zeroloot /app/zeroloot
COPY --from=frontend /src/frontend/dist /app/static
VOLUME ["/data"]
EXPOSE 8000
USER 10001
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
CMD ["uvicorn", "zeroloot.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
