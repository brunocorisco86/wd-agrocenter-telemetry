# WikiDados Agrocenter — Voucher de Rastreio & Telemetria (C.Vale)

Integração minimalista entre a **Agrocenter (Expedição de Ração)** e a **API v2 da WikiDados** (`https://api-v2.wikidados.com.br/doc/`), projetada sob a disciplina **Ponytail** (zero over-engineering, baixo consumo de RAM/CPU para VPS Hostinger 1 core / 4 GB RAM) e planejamento **Superpowers**.

## Resposta Direta sobre o Voucher de Rastreio

- A API WikiDados v2 (**26 endpoints**) **não possui rota nativa de "voucher de rastreio"** ou link público compartilhável.
- **Solução arquitetural validada:** usar `GET /cerca/lista` + `POST /entrega_sequenciada` com **`endpointWebhook`** por destino, além de coletor periódico in-process (`POST /ativo/posicao_atual` a cada 5 min e `POST /eventos_personalizados/lista` a cada 15 min) persistindo telemetria, viagens Balança-a-Balança, entregas de ração, POIs, Fila da Fábrica e Auditoria MDM (`classificacao_aviarios` + `dados_cadastrais`).

## Segurança & Credenciais

- **Zero segredos no código:** todas as chaves (`WIKIDADOS_API_KEY`, `WIKIDADOS_API_SECRET`, `DATABASE_URL`, `AUTH_SECRET`, `ADMIN_BOOTSTRAP_PASSWORD`) são lidas exclusivamente de variáveis de ambiente / `.env` (ignorado pelo Git).
- **Autenticação & RBAC (3 níveis):** senhas com `hashlib.scrypt` + salt aleatório de 16 bytes; sessão `HMAC-SHA256` em cookie `HttpOnly` (`SameSite=Lax`, `Secure` em HTTPS); mascaramento automático de segredos em logs JSON (`logging_config.py`).

## Setup Local (`.venv`)

```bash
cp .env.example .env
# Preencha WIKIDADOS_API_KEY e WIKIDADOS_API_SECRET no .env

python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

### Smoke Test Gentil (somente leitura)

Executa apenas 3 requisições `GET` leves (`/ativo/resumo`, `/cerca/lista`, `/entrega_sequenciada`) com intervalo de 1 segundo entre elas:

```bash
.venv/bin/python -m wikidados.probe
```

## Mapa da Documentação

| Documento | Finalidade |
|---|---|
| [AGENTS.md](AGENTS.md) | Guia operacional e skills locais (Ponytail, Superpowers, ELI5) para agentes |
| [CHANGELOG.md](CHANGELOG.md) | Histórico de versões e entregas |
| [docs/REGRAS_NEGOCIO_ROTAS.md](docs/REGRAS_NEGOCIO_ROTAS.md) | Catálogo **aditivo** das regras de negócio de cada rota da API WikiDados v2 |
| [docs/MER_DER.md](docs/MER_DER.md) | Modelo Entidade-Relacionamento (schema `wikidados` no PostgreSQL existente) |
| [docs/UI_SCREENSHOTS_CONTEXT.json](docs/UI_SCREENSHOTS_CONTEXT.json) | Inventário JSON das 14 telas (Desktop `1280x800` e Mobile `390x844`) extraído de `images/screenshots/` |
| [docs/reports/2026-12-05-rotas-api-gerencia-eli5.html](docs/reports/2026-12-05-rotas-api-gerencia-eli5.html) | Relatório visual ELI5 das rotas de API para a gerência |
| [docs/notebooklm/01-arquitetura-e-rotas-api-notebooklm.md](docs/notebooklm/01-arquitetura-e-rotas-api-notebooklm.md) | Documento-fonte consolidado para gerar infográficos no NotebookLM |
| [docs/notebooklm/02-prompts-infograficos-notebooklm.md](docs/notebooklm/02-prompts-infograficos-notebooklm.md) | Prompts prontos para geração de infográficos no NotebookLM |
| [docs/notebooklm/03-demonstracao-limitacoes-voucher-wikidados-reuniao.md](docs/notebooklm/03-demonstracao-limitacoes-voucher-wikidados-reuniao.md) | Evidências para reunião: ausência de rota de voucher na WikiDados e inviabilidade mobile |
| [docs/notebooklm/04-roteiro-e-prompts-reuniao-segunda.md](docs/notebooklm/04-roteiro-e-prompts-reuniao-segunda.md) | Prompts e roteiro para slides/infográficos da reunião de segunda-feira |
| [docs/adr/0001-arquitetura-voucher-via-entrega-sequenciada-webhook.md](docs/adr/0001-arquitetura-voucher-via-entrega-sequenciada-webhook.md) | ADR-001: Voucher via Entrega Sequenciada + Webhook |
| [docs/adr/0002-stack-ponytail-e-restricoes-vps-hostinger.md](docs/adr/0002-stack-ponytail-e-restricoes-vps-hostinger.md) | ADR-002: Stack Ponytail e restrições da VPS Hostinger |
| [docs/superpowers/specs/2026-12-04-wikidados-voucher-design.md](docs/superpowers/specs/2026-12-04-wikidados-voucher-design.md) | Design Spec (Superpowers) |
| [docs/superpowers/plans/2026-12-04-backlog-e-roadmap.md](docs/superpowers/plans/2026-12-04-backlog-e-roadmap.md) | Backlog priorizado e Roadmap (Fases 0 a 4 + PWA) |
