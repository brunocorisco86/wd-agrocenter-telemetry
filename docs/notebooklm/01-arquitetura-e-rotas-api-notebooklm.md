# Arquitetura, Rotas de API e Regras de Negócio — Telemetria & Vouchers C.Vale

Documento-fonte consolidado para uso no **NotebookLM** (geração de infográficos executivos, resumos visuais e apresentações para a gerência).

---

## 1. Visão Executiva do Sistema

A plataforma **WikiDados Agrocenter (C.Vale)** integra o rastreamento em tempo real da API v2 da WikiDados com o cadastro zootécnico do **MTech** e a operação logística das **Fábricas de Ração** e do **Abatedouro**.

- **Problema resolvido:** A API da WikiDados não possuía voucher nativo compartilhável com o produtor rural, nem cruzamento automático com núcleos/aviários do MTech, regras de balança ou fila de pátio.
- **Solução enxuta:** Camada intermediária em Python/FastAPI + PostgreSQL (`schema wikidados`) rodando em container de **≤ 128 MB RAM** e **≤ 0.5 CPU** na VPS Hostinger.
- **Segurança & LGPD:** Autenticação em 3 níveis (`user`, `supervisor`, `admin`), senhas com `scrypt`, sessão `HMAC-SHA256` em cookie `HttpOnly` + `Secure` (HTTPS), mascaramento de segredos em logs JSON e anonimização de dados em ambientes protegidos.

---

## 2. Fluxo Ponta a Ponta (WikiDados ↔ Plataforma ↔ Operação)

```mermaid
flowchart LR
    WD["API WikiDados v2<br/>(GPS 5m, Eventos 15m, Push Webhook)"] -->|"POST /webhooks/wikidados/{token}<br/>POST /ativo/posicao_atual"| API["Backend FastAPI<br/>(Regras Balança, Sinuosidade, POIs)"]
    MTECH["Planilhas MTech<br/>(Classificação + Dados Cadastrais)"] -->|"POST /api/v1/mdm/granjas/import"| DB[("PostgreSQL<br/>schema wikidados")]
    API <--> DB
    API -->|"POST /cerca (200m)<br/>POST /entrega_sequenciada"| WD
    API -->|"Painel Web + KPIs + Fila"| GESTAO["Gestão / Expedição"]
    API -->|"PWA /r/{token}"| PRODUTOR["Produtor Rural"]
    API -->|".xlsx / .kmz / .png"| EXPORT["Auditorias & Relatórios"]
```

---

## 3. Catálogo de Rotas de API

### 3.1 Rotas Externas Consumidas na WikiDados v2
| Rota WikiDados | Direção | Frequência / Gatilho | Finalidade |
|---|---|---|---|
| `GET /ativo/resumo` | Leitura | Sob demanda (`/sync`) | Sincroniza frota, placas, seriais e garagens |
| `GET /cerca/lista` | Leitura | Sob demanda (`/sync`) | Sincroniza geocercas (`FABRICAS`, `ABATEDOUROS`, `AVICULTURA`, `POIs`) |
| `POST /cerca` | Escrita | Unitário por botão (`+ Cerca 200m`) | Cria geocerca circular de 200m (`N<nucleo>`, `AVICULTURA`) para pendentes |
| `POST /ativo/posicao_atual` | Leitura | A cada 5 min (coletor) | Captura posição, velocidade, cercas, fila, viagens e entregas |
| `POST /eventos_personalizados/lista` | Leitura | A cada 15 min (coletor) | Coleta eventos `queclink_gv350ceu` (frenagem, excesso vel., segurança) |
| `POST /entrega_sequenciada` | Escrita | Na criação de voucher | Registra entrega com `endpointWebhook` exclusivo por token |

### 3.2 Rotas Internas da Nossa Plataforma (por Grupo Funcional)

#### Grupo A — Portaria, Segurança & Administração
- `GET /health`: Verifica saúde da API e conexão PostgreSQL.
- `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`: Autenticação e sessão.
- `GET / POST / PATCH /api/v1/users`: Gestão de usuários (`admin`).
- `GET / PATCH /api/v1/admin/settings`: Regras dinâmicas (`min_trip_km`, `default_queue_unit`).
- `POST /api/v1/sync` e `POST /api/v1/collector/run`: Sincronização manual de catálogos e ciclo de coleta.

#### Grupo B — Tempo Real, Fila de Pátio & Vouchers PWA
- `GET /api/v1/fleet/positions` e `.kmz`: Última posição da frota (com responsável e extensionista quando em granja).
- `GET /api/v1/ativos/{id}/route` e `.kmz`: Trajeto de 24h de um caminhão.
- `GET /api/v1/factory-queue`: Fila de uma fábrica por vez (padrão `EXPEDICAO FABRICA 2`), coordenadas para pins numerados (`1, 2, 3...`) e alerta `> 300 min`.
- `GET / POST / DELETE /api/v1/vouchers` e `PATCH /api/v1/vouchers/{token}/vincular`: Gestão de vouchers com múltiplos aviários (`aviarios[]`).
- `POST /webhooks/wikidados/{voucher_token}`: Receptor push de telemetria em trânsito.
- `GET /r/{voucher_token}` e `GET /api/v1/vouchers/{voucher_token}`: PWA público do produtor com validade (TTL máx. 24h).

#### Grupo C — Inteligência Logística, KPIs & Auditoria
- `GET /api/v1/trips`, `/{uid}`, `/export.xlsx`, `/export.kmz`: Viagens válidas Balança-a-Balança (`fabrica_fabrica` e `abatedouro_abatedouro`).
- `GET /api/v1/rodagem`: Quilometragem e viagens agrupadas por **tipo de caminhão** e por **placa**.
- `GET /api/v1/feed-deliveries`, `/{uid}`, `/export.xlsx`, `/export.kmz`: Entregas de ração (`>= 10 min` em granja) enriquecidas com MTech.
- `GET /api/v1/poi-visits` e `/export.xlsx`: Visitas a postos/oficinas/lavadores (`> 3 min`, buffer de entrada `50m`).
- `GET /api/v1/audit/visits` e `/export.xlsx`: Auditoria por entrada em geocerca.
- `GET /api/v1/kpis`, `/export.kmz`, `/export.xlsx`: Velocidade média (heatmap de maiores velocidades), frenagem brusca (pontos) e eventos de segurança.

#### Grupo D — Cadastro MDM (MTech ↔ WikiDados)
- `GET /api/v1/mdm/granjas`: Auditoria 1:1 (`nucleo` MTech ↔ cerca `N<nucleo>`).
- `POST /api/v1/mdm/granjas/import`: Importa e faz merge das planilhas `classificacao_aviarios` e `dados_cadastrais`.
- `POST /api/v1/mdm/granjas/{nucleo}/criar-cerca`: Criação unitária (sem batch) de cerca `200m` na WikiDados.

---

## 4. Regras de Negócio Chave para Destacar nos Infográficos

1. **Início e Fim de Viagem:** Começa ao sair da **Balança** (sem entrar em área interna de espera/expedição) e encerra ao retornar a uma **Balança** do mesmo tipo (`Fábrica → Fábrica` ou `Abatedouro → Abatedouro`) com distância `>= min_trip_km` (padrão `2,0 km`).
2. **Cálculo de Quilometragem Limpo:** Simplificação **Douglas-Peucker (`50m`)** + índice de sinuosidade + descarte de jitter parado (`<= 2 km/h` e `< 80m`), exibido sempre com **1 casa decimal**.
3. **POIs sem Falsos Positivos:** Margem interna de **50m** na entrada e contagem apenas acima de **3 minutos**.
4. **Alarmes de Pátio (`> 300 min`):** Sinalização visual com sirene (`🚨`) no topo e na fila para possível veículo estacionado ou falha de sensor/hardware.
5. **KMZ Inteligente:** Pontos numerados por ordem (`1, 2, 3...`), exibindo **Responsável + Extensionista** no label quando em granja e **UID** ao clicar no balão.
