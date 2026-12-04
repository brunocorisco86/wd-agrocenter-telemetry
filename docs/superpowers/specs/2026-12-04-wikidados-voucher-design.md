# Design Spec — WikiDados Agrocenter Voucher & Telemetria

- **Data:** 2026-12-04
- **Metodologia:** Superpowers + Ponytail (`full`)
- **Status:** Aprovado para Bootstrap (Fase 0)

## 1. Problema e Objetivo

A expedição de ração da Agrocenter (C.Vale) deseja informar o destino de cada caminhão utilizando as **geocercas já cadastradas na WikiDados** e receber um **voucher de rastreio** para enviar ao produtor rural via Pub/Sub. Como a API v2 da WikiDados não fornece voucher nativo, este serviço atua como a camada fina de orquestração, persistência e visualização PWA.

## 2. Fronteiras e Componentes

1. **`wikidados.config`** — Carregamento e validação de variáveis de ambiente (`.env`), sem exposição de credenciais.
2. **`wikidados.logging_config`** — Logs estruturados em JSON com redação automática de chaves sensíveis (`api-key`, `api-secret`, `authorization`, `password`).
3. **`wikidados.client`** — Cliente HTTP enxuto para a API v2 WikiDados (`urllib.request` na Fase 1).
4. **`wikidados.probe`** — Smoke test gentil (3 requisições `GET` espaçadas em 1s, sem retries) para validar autenticação e volume sem gerar overhead.
5. **Camada Voucher + Webhook (Fase 2)** — API HTTP leve (FastAPI + PostgreSQL schema `wikidados`) que:
   - Sincroniza catálogos sob demanda/cache (`ativos`, `cercas`) com baixa frequência.
   - Cria `POST /entrega_sequenciada` com `endpointWebhook` público.
   - Emite `voucher_token` único e devolve URL de rastreio para o Pub/Sub da Agrocenter.
   - Recebe pushes do webhook e atualiza status/posições.
6. **PWA Produtor (Fase 3)** — Página leve (`GET /r/{voucher_token}`) exibindo posição atual e status até a entrega.

## 3. Fluxo de Dados e Privacidade (LGPD)

- O voucher expõe **apenas** dados operacionais estritamente necessários daquela entrega (posição aproximada/atual do caminhão, status do trecho e previsão/chegada), sem expor lista de outros veículos ou dados pessoais sensíveis.
- Expiração automática do voucher ao detectar chegada na geocerca destino ou ao atingir TTL configurável (ex.: 24h após `dataExecucao`).

## 4. Critérios de Sucesso

- **Fase 0/1:** Repositório Git sem segredos no histórico; testes unitários passando; smoke test validando acesso à API WikiDados sem sobrecarga; regras de negócio documentadas.
- **Fase 2:** Criação real de 1 entrega sequenciada de teste + recebimento de webhook na VPS Hostinger com consumo ≤ 128 MB RAM.
- **Fase 3:** Produtor abre o link do voucher no celular (PWA instalável) e acompanha o caminhão até a entrega.
