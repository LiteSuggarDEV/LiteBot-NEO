FROM ghcr.io/astral-sh/uv:0.11.28 AS uv
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    LITEBOT_FONT=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc \
    SQLALCHEMY_DATABASE_URL=sqlite+aiosqlite:////app/data/data.db
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 litebot \
    && useradd --create-home --uid 10001 --gid litebot litebot \
    && install -d -o litebot -g litebot /app/data /app/config /app/logs /app/cache

COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock uv.toml README.md ./
RUN uv sync --locked --no-dev --no-cache --python /usr/local/bin/python
COPY bot.py config.example.toml .env.example ./
COPY litebot_utils/ litebot_utils/
COPY src/ src/
COPY migrations/ migrations/
RUN cp .env.example .env && echo LOG_LEVEL=INFO > .env.prod && echo LOG_LEVEL=DEBUG > .env.dev

USER 10001:10001
EXPOSE 14321
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "-c", "import os,socket; socket.create_connection(('127.0.0.1',int(os.getenv('PORT','14321'))),3).close()"]
CMD ["sh", "-c", "python bot.py --upgrade && exec python bot.py"]
