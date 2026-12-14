FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DB_PATH=/app/data/birthdays.db

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY bot.py ./

RUN pip install --upgrade pip && \
    pip install . && \
    adduser --disabled-password --gecos "" botuser && \
    mkdir -p /app/data && \
    chown -R botuser:botuser /app

USER botuser

CMD ["python", "-m", "birthday_bot"]
