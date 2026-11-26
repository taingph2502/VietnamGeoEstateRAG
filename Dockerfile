# Chỉ chứa mã nguồn API. Dữ liệu, .env và khóa không vào image.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

RUN useradd --system app
USER app
CMD ["/app/.venv/bin/geoestate", "serve", "--host", "0.0.0.0", "--port", "8000"]
