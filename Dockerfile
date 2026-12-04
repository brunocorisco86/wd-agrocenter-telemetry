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

RUN pip install --no-cache-dir .

USER appuser

# Fase 1: executa smoke test gentil; na Fase 2 trocar para uvicorn (1 worker)
CMD ["python", "-m", "wikidados.probe"]
