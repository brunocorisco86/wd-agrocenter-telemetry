# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Added / Changed (2026-12-05)
- **MER & Auditoria MDM:**
  - Nova tabela `wikidados.mdm_aviarios` (1.161 aviários ativos de `dados_cadastrais`) enriquecendo `mdm_granjas` com responsável, extensionista, supervisor, capacidade de ração e distâncias logísticas.
  - Botão **Atualizar Geocercas** (`POST /api/v1/sync`) e criação unitária (sem batch) de geocerca **`+ Cerca 200m`** (`POST /api/v1/mdm/granjas/{nucleo}/criar-cerca` → `POST /cerca` WikiDados) para itens pendentes com coordenadas.
- **Vouchers Multi-Aviários & Gestão:**
  - Suporte a múltiplos aviários (`aviarios[]`) na emissão e vínculo de vouchers com resolução automática de núcleos/destinatários/extensionistas exibidos no PWA (`/r/{token}`).
  - Exclusão unitária (`DELETE /api/v1/vouchers/{token}`) e limpeza total (`DELETE /api/v1/vouchers`).
- **Dashboards, Fila da Fábrica, Rodagem & KPIs:**
  - **Fila da Fábrica:** exibição de uma unidade por vez (padrão configurável em Admin via `<select>`, default `EXPEDICAO FABRICA 2`), mapa do pátio com geocerca e pins discretos numerados (`1, 2, 3...`), além de seção/alerta `🚨` para permanência `> 300 min`.
  - **Rodagem / Km:** nova seção dedicada (`GET /api/v1/rodagem`) com km e viagens por tipo de frota e por caminhão, cálculo suavizado por sinuosidade/Douglas-Peucker e exibição com 1 casa decimal.
  - **Entregas de Ração:** pesquisa por produtor/núcleo/placa, filtro por tipo de veículo e ordenação por coluna.
  - **POIs:** margem anti-jitter de `50m` na entrada e filtro mínimo `> 3 min`.
  - **KPIs:** layout compacto lado a lado, legenda, botão **Ampliar / Voltar ao normal** no mapa, heatmap focado nas maiores velocidades (`> 0 km/h`) e pontos exatos clicáveis para eventos.
- **Segurança:** cookie de sessão passa a incluir flag `Secure` automaticamente quando servido via HTTPS (`X-Forwarded-Proto: https`).

### Added (Anterior)
- **Fase 4 (Telemetria Contínua, Dashboards, KPIs, Regras de Balanças/Exceções & Mobile-First C.Vale 60/30/10):**
  - Camada geoespacial pura (`src/wikidados/geo.py`) com Haversine, Ray-Casting para polígonos e classificação de Balanças vs Zonas Internas vs POIs.
  - Coletor periódico in-process (`src/wikidados/collector.py`): snapshot a cada 5 min (`POST /ativo/posicao_atual`), eventos `queclink_gv350ceu` a cada 15 min, viagens Balança-a-Balança com km rodado, entregas de ração (`>= 10 min`), gestão de exceções (`pernoite_casa` / `reparo`) e pruning diário dentro do orçamento de 1 GB.
  - UI Mobile-First C.Vale 60/30/10 (`src/wikidados/web_pages.py`) separada em seções (`Mapa`, `Dashboards`, `KPIs`, `Vouchers`, `Admin`).
  - Testes unitários em `tests/test_geo.py`, `tests/test_collector.py` e `tests/test_api.py`.

### Segurança & RBAC (3 níveis) + Fase 3 (PWA & Painel Agrocenter)
  - Autenticação stdlib (`src/wikidados/auth.py` com `hashlib.scrypt` + sessão `HMAC-SHA256` em cookie `HttpOnly`) e tabela `wikidados.usuarios`.
  - Controle de permissão em 3 níveis: `user` (consulta entregas), `supervisor` (emite vouchers e sincroniza catálogos) e `admin` (gerencia usuários).
  - PWA leve do produtor (`GET /r/{voucher_token}`, `/manifest.json`, `/sw.js`) com mapa Leaflet e atualização automática leve (15s quando visível).
  - Painel web autenticado (`GET /`) com suporte a subpath via `X-Forwarded-Prefix` (`/telemetria` em `brunoconter.tech`).
  - Testes automatizados de auth, RBAC e PWA (`tests/test_auth.py`, `tests/test_api.py`).

### Fase 2 (MVP Backend Voucher + Webhook)
  - Schema SQL `sql/001_init_wikidados.sql` (`ativos`, `cercas`, `entregas_voucher`, `posicoes_webhook`, `eventos_sla`) e repositório `PostgresVoucherRepository` (`src/wikidados/db.py`, `psycopg` v3 SQL puro).
  - API FastAPI enxuta (`src/wikidados/api.py`): `GET /health`, `POST /api/v1/sync`, `POST /api/v1/vouchers`, `POST /webhooks/wikidados/{voucher_token}` e `GET /api/v1/vouchers/{voucher_token}` (com `410 Gone` ao expirar).
  - `WikiDadosClient.criar_entrega_sequenciada()` (`POST /entrega_sequenciada`).
  - `Dockerfile` e `docker-compose.yml` configurados para `uvicorn` (1 worker, ≤ 128 MB RAM) na rede `hermes_mesh_network` (`hermes-db` + `hermes-caddy`).
  - Testes automatizados do fluxo completo em `tests/test_api.py`.

### Discovery (Fase 1)
- Módulo `src/wikidados/discovery.py` e testes (`tests/test_discovery.py`) para sumarização agregada da frota e geocercas (sem persistência de PII) e cálculo de centroide para cercas poligonais.
- Relatório executivo visual ELI5 em `docs/reports/2026-12-04-diagnostico-executivo-eli5.html` para apresentação à gerência.
- Mapeamento empírico completo de categorias de cercas (`AVICULTURA`: 370, `FABRICAS DE RAÇÃO`: 8) e frota (`173/178` disponíveis com `seriais`) em `docs/REGRAS_NEGOCIO_ROTAS.md`.

### Bootstrap (Fase 0)
- Bootstrap do repositório Git com `.gitignore` protegendo `.env`, `.venv/` e `.agents/`.
- Migração das credenciais WikiDados para `.env` e criação de `.env.example`.
- Cliente Python minimalista (`src/wikidados/client.py`, stdlib `urllib.request`) seguindo disciplina Ponytail.
- Logs estruturados em JSON com mascaramento automático de credenciais (`src/wikidados/logging_config.py`).
- Smoke test gentil de leitura única (`python -m wikidados.probe`) e suíte de testes unitários (`tests/`).
- Documentação para agentes (`AGENTS.md`, `README.md`), catálogo aditivo de regras de negócio (`docs/REGRAS_NEGOCIO_ROTAS.md`), MER/DER (`docs/MER_DER.md`), ADRs (`0001`, `0002`) e planejamento Superpowers (`docs/superpowers/`).
- Base Docker enxuta (`Dockerfile` Alpine + `docker-compose.yml` com limite de 128 MB RAM).
