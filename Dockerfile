# Imagem minimalista para VPS Hostinger (1 core / 4 GB RAM)
FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Usuário não-root
RUN adduser -D -H -u 10001 appuser

COPY pyproject.toml README.md ./
COPY src ./src
COPY sql ./sql

RUN pip install --no-cache-dir .

USER appuser

EXPOSE 8000

CMD ["uvicorn", "wikidados.api:get_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
