# WikiDados Agrocenter — Voucher de Rastreio & Telemetria (C.Vale)

Integração minimalista entre a **Agrocenter (Expedição de Ração)** e a **API v2 da WikiDados** (`https://api-v2.wikidados.com.br/doc/`), projetada sob a disciplina **Ponytail** (zero over-engineering, baixo consumo de RAM/CPU para VPS Hostinger 1 core / 4 GB RAM) e planejamento **Superpowers**.

## Resposta Direta sobre o Voucher de Rastreio

- A API WikiDados v2 (**26 endpoints**) **não possui rota nativa de "voucher de rastreio"** ou link público compartilhável.
- **Solução arquitetural validada:** usar `GET /cerca/lista` + `POST /entrega_sequenciada` com **`endpointWebhook`** por destino. Enquanto o caminhão percorre o trecho até a granja, a WikiDados envia cada posição recebida do rastreador via `POST` para o nosso serviço, que gera e serve um **Voucher de Rastreio** próprio (enviado ao produtor via Pub/Sub da Agrocenter e expirado automaticamente na chegada à geocerca).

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
| [docs/adr/0001-arquitetura-voucher-via-entrega-sequenciada-webhook.md](docs/adr/0001-arquitetura-voucher-via-entrega-sequenciada-webhook.md) | ADR-001: Voucher via Entrega Sequenciada + Webhook |
| [docs/adr/0002-stack-ponytail-e-restricoes-vps-hostinger.md](docs/adr/0002-stack-ponytail-e-restricoes-vps-hostinger.md) | ADR-002: Stack Ponytail e restrições da VPS Hostinger |
| [docs/superpowers/specs/2026-12-04-wikidados-voucher-design.md](docs/superpowers/specs/2026-12-04-wikidados-voucher-design.md) | Design Spec (Superpowers) |
| [docs/superpowers/plans/2026-12-04-backlog-e-roadmap.md](docs/superpowers/plans/2026-12-04-backlog-e-roadmap.md) | Backlog priorizado e Roadmap (Fases 0 a 4 + PWA) |
