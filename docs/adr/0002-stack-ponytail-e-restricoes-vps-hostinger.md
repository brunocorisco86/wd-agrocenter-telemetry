# ADR-0002: Disciplina Ponytail e Restrições da VPS Hostinger

- **Status:** Aceita
- **Data:** 2026-12-04
- **Contexto:** O serviço será hospedado em uma VPS Hostinger com **1 vCPU e 4 GB de RAM (~50% já em uso)**, onde já existe um container PostgreSQL em execução.

## Decisão

1. **Disciplina Ponytail (nível `full`):**
   - **Fase 1 (Discovery & Provas de API):** Python 3.12 usando **apenas biblioteca padrão** (`urllib.request`, `json`, `logging`) em runtime e `pytest` em desenvolvimento.
   - **Fase 2 (MVP Voucher):** Introduzir apenas o mínimo necessário: `FastAPI`/`Starlette` + `uvicorn` (1 worker) + `psycopg` (v3, SQL puro parametrizado — sem ORM pesado).
   - **Fase 3 (PWA):** HTML/CSS/JS nativo + `manifest.json` + Service Worker + Leaflet via bundle estático leve (sem build SPA pesado).
2. **Banco de dados:** Reaproveitar o container PostgreSQL existente na VPS usando schema dedicado `wikidados`.
3. **Containerização:** Imagem `python:3.12-alpine`, usuário não-root, limites explícitos no `docker-compose.yml` (`mem_limit: 128m`, `cpus: 0.5`).

## Consequências

- **Positivas:** Footprint estimado de 45–70 MB de RAM em produção; cold start sub-segundo; manutenção simples e legível para humanos e agentes.
- **Teto conhecido (`# ponytail`):** Com 1 worker e SQL direto, atende facilmente dezenas/centenas de entregas simultâneas; escalar para múltiplos workers ou fila assíncrona apenas se o volume de webhooks simultâneos gerar latência p95 > 500 ms.
