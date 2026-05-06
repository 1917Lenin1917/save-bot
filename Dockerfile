FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY uv.lock ./
COPY src ./src

RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev

CMD ["uv", "run", "save-bot"]
