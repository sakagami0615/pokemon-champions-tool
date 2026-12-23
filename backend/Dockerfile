FROM python:3.11.18-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv

ARG APP_UID=1000
ARG APP_GID=1000

ENV UV_SYSTEM_PYTHON=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTEST_ADDOPTS="-o cache_dir=/tmp/.pytest_cache"

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid "${APP_GID}" appuser \
    && useradd --uid "${APP_UID}" --gid "${APP_GID}" --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-emit-project --group dev --format requirements-txt -o /tmp/requirements.txt \
    && uv pip install --system --no-cache --no-deps -r /tmp/requirements.txt \
    && uv pip uninstall --system pip \
    && rm -f /tmp/requirements.txt

COPY src/ ./src/
COPY tests/ ./tests/
COPY config/ ./config/
RUN mkdir -p ./data/sprites \
    && chown -R appuser:appuser ./data

USER appuser

EXPOSE 8000

CMD ["uvicorn", "main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000", "--reload"]
