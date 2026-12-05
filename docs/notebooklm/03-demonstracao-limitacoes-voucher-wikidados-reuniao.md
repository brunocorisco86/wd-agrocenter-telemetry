# Evidências Técnicas para Reunião — Limitações da API WikiDados v2 para Voucher e Mobile

Documento-fonte para o **NotebookLM** estruturar a demonstração da reunião de segunda-feira, comprovando que a **WikiDados não possui rotas de API para Voucher** e que seu fluxo nativo **não atende ao produtor rural em dispositivos móveis**.

---

## 1. Resumo Executivo (A Tese em 30 Segundos)

1. **Não existe rota de Voucher na API WikiDados v2:** das **26 rotas** documentadas em `https://api-v2.wikidados.com.br/doc/`, **zero** geram voucher, token público ou link compartilhável de rastreio.
2. **O recurso nativo (`POST /entrega_sequenciada`) é interno e B2B:** exige credenciais corporativas (`API Key` + `API Secret`) e serve apenas para cadastrar trechos internos ou disparar `POST` servidor-para-servidor via `endpointWebhook`.
3. **Inviabilidade no Mobile do Produtor:** sem a nossa camada PWA (`/r/{token}`), o produtor rural teria que usar portal corporativo autenticado (sem interface Mobile-First, sem link de 1 clique no WhatsApp, sem expiração automática por entrega/TTL e sem dados de aviários/destinatário do MTech).

---

## 2. Evidência 1 — Auditoria das 26 Rotas da API WikiDados v2

A auditoria empírica e de documentação (Swagger) confirmou os 5 grupos de rotas da WikiDados v2:

| Grupo WikiDados v2 | Rotas Existentes | O que Fazem | Tem Voucher / Link Público? |
|---|---|---|---|
| **Ativos / Frota** | `GET /ativo`, `/ativo/resumo`, `/ativo/{_id}`, `POST /ativo/posicao_atual`, `GET /ativo/por_garagem/{id}` | Lista veículos, seriais e posição atual | **Não** |
| **Cercas** | `GET /cerca/lista`, `POST /cerca` | Lista e cria geocercas da empresa | **Não** |
| **Entrega Sequenciada** | `GET /entrega_sequenciada`, `POST /entrega_sequenciada`, `GET /entrega_sequenciada/{_id}` | Cadastra pontos de entrega internos e dispara `endpointWebhook` | **Não** (apenas dispara webhook para um servidor) |
| **Eventos & Viagens** | `POST /eventos/ultimos_eventos/por_ativo`, `/eventos/entre_datas/*`, `/eventos_personalizados/lista`, `/viagem/via_api` | Consulta histórico e telemetria bruta | **Não** |
| **Catálogos** | `GET /garagem`, `/motorista`, `/categoria_ativo`, `/tipo_ativo`, `/situacao_ativo` | Cadastros auxiliares internos | **Não** |

### Limitações Críticas de `POST /entrega_sequenciada` (o mais próximo de "entrega")
- **Exige credencial secreta da empresa:** impossível chamar direto do celular do produtor.
- **Falha silenciosa sem `equipamentoSerial`:** se o serial não for enviado, grava a entrega mas não avalia nenhuma posição.
- **Formato rígido (`AAAA-MM-DD`):** rejeita com `HTTP 400` qualquer variação de data.
- **Não gera URL pública nem token:** o campo `endpointWebhook` serve apenas para a WikiDados enviar `POST` para o **nosso backend**, nunca para gerar uma tela ao produtor.
- **Não conhece o MTech:** não sabe o número do núcleo (`N101`), os aviários (`1001, 1002`), o responsável nem o extensionista.

---

## 3. Evidência 2 — Por que o Fluxo Nativo Não Funciona em Mobile para o Produtor

| Critério de Uso em Campo (Celular na Granja) | WikiDados Nativo | Solução C.Vale Agrocenter (PWA) |
|---|---|---|
| **Acesso com 1 clique (WhatsApp / Link)** | Não existe link público por entrega | Sim: `/r/{voucher_token}` abre direto no celular |
| **Interface Mobile-First (`390x844`)** | Portal focado em gestão desktop corporativa | Sim: PWA leve com mapa Leaflet + card legível em 3G/4G |
| **Expiração automática (TTL 24h / retorno à fábrica)** | Não possui ciclo de expiração de link | Sim: retorna `410 Gone` e encerra ao voltar à fábrica/abatedouro |
| **Múltiplos Aviários & Destinatários (MTech)** | Desconhece aviários e núcleos do MTech | Sim: informa aviários (`1001, 1002`), resolve núcleo, produtor e extensionista |
| **Proteção LGPD** | Exposição de painel interno exigiria login de frota inteira | Sim: produtor vê **apenas** a entrega vinculada ao seu token |
| **Custo de Infraestrutura** | N/A (não oferece o recurso) | Container enxuto (`~43 MB RAM` na VPS existente) |

---

## 4. Conclusão para Decisão na Reunião

A camada **WikiDados Agrocenter (C.Vale)** não duplica a WikiDados — ela **preenche a lacuna exata** onde a API da WikiDados termina:
1. Recebe os dados da WikiDados (`endpointWebhook` + coleta leve a cada 5 min).
2. Cruza com o MTech (`379` núcleos / `1.168` aviários) e regras operacionais da C.Vale (Balanças, Fila de Pátio, POIs, Sinuosidade).
3. Entrega ao produtor rural um **Voucher Mobile PWA real, seguro e descartável**.
