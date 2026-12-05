# Prompts Prontos para Gerar Infográficos no NotebookLM

Suba o arquivo `01-arquitetura-e-rotas-api-notebooklm.md` (e, se desejar, `docs/UI_SCREENSHOTS_CONTEXT.json`) como fontes no **NotebookLM** e utilize os prompts abaixo na aba **Estúdio → Infográfico / Apresentação**:

---

## Infográfico 1 — Visão Executiva: Como a Plataforma Funciona (Para Diretoria)
> "Crie um infográfico executivo em português do Brasil explicando de forma simples e visual como a plataforma de Telemetria C.Vale conecta os rastreadores da WikiDados, as planilhas do MTech e os produtores rurais. Destaque os 4 blocos principais: (1) Coleta enxuta via Push + 5 min sem sobrecarregar a API, (2) Regras de Balança-a-Balança e Fila de Pátio com alarme >300 min, (3) Voucher PWA para o produtor com múltiplos aviários e (4) Exportações para auditoria (.xlsx, .kmz, .png) com consumo abaixo de 128 MB de RAM."

## Infográfico 2 — Mapa das Rotas de API (Para Gerência de TI & Operações)
> "Gere um infográfico estruturado em 4 colunas mostrando as famílias de rotas da API da plataforma C.Vale: (A) Portaria & Segurança (Auth 3 níveis e Regras Dinâmicas), (B) Tempo Real & Fila da Fábrica (Frota 5m, Pátio numerado, Vouchers PWA), (C) Inteligência & Auditoria (Viagens, Rodagem/Km por caminhão, Entregas de Ração >=10m, POIs >3m, KPIs) e (D) MDM MTech <-> WikiDados (Merge de planilhas e criação unitária de cerca 200m). Use linguagem clara de negócio."

## Infográfico 3 — Ciclo de Vida de uma Viagem & Entrega de Ração
> "Crie um infográfico em linha do tempo (passo a passo) mostrando o ciclo completo de uma viagem na C.Vale: 1. Saída da Balança (sem ir para área interna) -> 2. Nascimento do Voucher Automático -> 3. Trânsito monitorado via Webhook PWA -> 4. Entrada na Granja (>=10 min registra Entrega de Ração com Responsável e Extensionista) -> 5. Retorno à Balança (fecha viagem Fábrica-Fábrica ou Abatedouro-Abatedouro com cálculo por sinuosidade e distância mínima configurável)."

## Infográfico 4 — Qualidade de Dados, Segurança & LGPD
> "Gere um infográfico destacando os controles de qualidade de dados e segurança LGPD do projeto: filtro de 50m + 3 min para POIs, suavização Douglas-Peucker para quilometragem real, bloqueio de batch na criação de cercas (+ Cerca 200m apenas unitário), RBAC de 3 níveis com cookie HttpOnly/Secure e proteção LGPD de dados sensíveis."
