FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

COPY pyproject.toml uv.lock ./
ARG ML_EXTRA=""
RUN if [ -n "$ML_EXTRA" ]; then uv sync --frozen --no-dev --extra "$ML_EXTRA"; else uv sync --frozen --no-dev; fi
ENV HF_HOME=/var/cache/huggingface

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini

EXPOSE 8000

CMD ["sh", "-c", "uv run --no-sync alembic upgrade head && uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log"]
