# Backlog & Roadmap — WikiDados Agrocenter

> **For agentic workers:** Seguir `superpowers:executing-plans` / `superpowers:test-driven-development` + disciplina `ponytail` (`full`). Cada tarefa deve terminar com teste verificável e commit focado.

**Goal:** Entregar o sistema de Voucher de Rastreio para a Expedição de Ração Agrocenter integrado à API v2 WikiDados e evoluí-lo para telemetria, conferência de visitas em granjas, SLA e uptime em uma VPS Hostinger enxuta.

**Architecture:** Camada fina Python 3.12 + PostgreSQL (schema `wikidados` reaproveitando container existente) baseada em `POST /entrega_sequenciada` + `endpointWebhook` (push em tempo real, zero polling).

**Tech Stack:** Python 3.12 (stdlib Fase 1; FastAPI + uvicorn + psycopg v3 Fase 2), PostgreSQL, Docker Alpine, HTML/CSS/JS + Leaflet PWA (Fase 3), ELI5 HTML Reports.

## Global Constraints

- VPS Hostinger: 1 vCPU, 4 GB RAM (~50% livre) → limite do container `<= 128 MB RAM`, `<= 0.5 CPU`.
- Nunca gerar overhead de pesquisa/polling na API WikiDados.
- Nunca commitar `.env`, credenciais ou dados pessoais (LGPD).
- Manter `docs/REGRAS_NEGOCIO_ROTAS.md` atualizado aditivamente a cada nova descoberta.

---

## Backlog Priorizado por Fase

### Fase 0 — Bootstrap & Governança (Concluída neste ciclo)
- [x] Isolar credenciais em `.env`, criar `.env.example`, `.gitignore` (incluindo `.agents/`) e sanitizar `IDEA.md`.
- [x] Configurar `.venv`, `pyproject.toml`, cliente Python stdlib (`WikiDadosClient`), logs JSON e testes unitários.
- [x] Criar documentação para agentes (`README.md`, `AGENTS.md`, `CHANGELOG.md`), `docs/REGRAS_NEGOCIO_ROTAS.md`, `docs/MER_DER.md`, ADRs (`0001`, `0002`) e specs/planos Superpowers.
- [x] Criar base Docker (`Dockerfile`, `docker-compose.yml`) enxuta para VPS Hostinger.
- [x] Executar `git init` local com commit inicial auditado (zero segredos).

### Fase 1 — Discovery Controlado & Relatório Executivo ELI5 (Concluída)
- [x] Validar em leitura controlada como obter `equipamentoSerial` de um ativo (`GET /ativo/resumo` já retorna `seriais` como lista de strings para os 173 veículos disponíveis, sem N+1).
- [x] Mapear categorias de cercas (`GET /cerca/lista`): `FABRICAS DE RAÇÃO` (8 origens) e `AVICULTURA` (370 granjas destino), além de suporte a `circle` (268) e `polygon` (123) com cálculo de centroide.
- [x] Atualizar `docs/REGRAS_NEGOCIO_ROTAS.md` aditivamente com contratos reais observados.
- [x] Gerar relatório executivo/descritivo em **ELI5** (`docs/reports/2026-12-04-diagnostico-executivo-eli5.html`) para apresentação à gerência.

### Fase 2 — MVP Voucher de Rastreio (Backend + Webhook + Postgres) — Código Pronto (Deploy Pendente de Domínio)
- [x] Criar migração SQL do schema `wikidados` (`sql/001_init_wikidados.sql`: `ativos`, `cercas`, `entregas_voucher`, `posicoes_webhook`, `eventos_sla`).
- [x] Implementar sincronização leve sob demanda de `ativos` e `cercas` (`POST /api/v1/sync`).
- [x] Implementar `POST /api/v1/vouchers` (valida origem/destino/serial, gera `voucher_token`, chama `POST /entrega_sequenciada` com `endpointWebhook` público e devolve payload para Pub/Sub Agrocenter).
- [x] Implementar `POST /webhooks/wikidados/{voucher_token}` (valida token, persiste posição, atualiza status/SLA, responde `200 OK` sem 3xx).
- [x] Implementar `GET /api/v1/vouchers/{voucher_token}` (retorna última posição e status; retorna `410 Gone` quando expirado).
- [x] Deploy containerizado na VPS Hostinger (`hermes_mesh_network` + `hermes-db` + `hermes-caddy` sob `https://brunoconter.tech/telemetria`).

### Segurança & RBAC (3 Níveis) — Incorporado na Fase 2/3
- [x] Autenticação enxuta (`hashlib.scrypt` + cookie `HttpOnly` assinado `HMAC-SHA256`, zero dependências externas).
- [x] Tabela `wikidados.usuarios` com 3 níveis hierárquicos: `user` (consulta entregas), `supervisor` (emite vouchers e sincroniza catálogos) e `admin` (gerencia usuários e permissões).
- [x] Rotas públicas estritamente isoladas: `/health`, `/webhooks/wikidados/{voucher_token}` e `/r/{voucher_token}` (PWA do produtor).

### Fase 3 — PWA de Rastreio para o Produtor & Painel Agrocenter
- [x] Criar página leve `GET /r/{voucher_token}` em HTML/CSS/JS nativo + Leaflet (mapa da última posição + status do trecho + polling leve 15s quando visível).
- [x] Adicionar `manifest.json` e Service Worker mínimo (`/sw.js`) para instalação como PWA no celular do produtor.
- [x] Criar painel web em `GET /` (Login + Expedição Agrocenter + Gestão de Usuários para `admin`), publicado como card em `brunoconter.tech/telemetria/`.

### Fase 4 — Evolução Operacional & Analítica (Backlog Futuro)
- [ ] **Conferência de Visita em Granjas:** cruzar `GET /cerca/lista` + `POST /viagem/via_api` + `POST /eventos_personalizados/lista` para auditar permanência e entregas efetivas.
- [ ] **Telemetria:** coleta programada em janelas curtas via `POST /eventos/entre_datas/por_ativo` para análise de velocidade, ociosidade e rota.
- [ ] **SLA de Entregas:** cálculo de tempo expedição → saída → chegada na granja (`eventos_sla`) + relatórios descritivos/analíticos.
- [ ] **Uptime de Rastreadores:** monitoramento periódico leve via `POST /eventos/ultimos_eventos/por_ativo` alertando caminhões sem sinal há > X horas.
- [ ] **Relatórios Gerenciais ELI5:** painéis visuais periódicos para diretoria/gerência com indicadores de SLA, visitas e uptime.
