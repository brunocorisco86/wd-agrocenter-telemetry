# Regras de Negócio Aditivas — Rotas da API WikiDados v2

> **Regra deste arquivo:** este documento é **estritamente aditivo**. Novas descobertas (via Swagger ou validação empírica em produção) devem ser acrescentadas abaixo da rota correspondente com data e origem (`[Swagger]` ou `[Empírico YYYY-MM-DD]`), preservando o histórico de entendimento.

Base URL: `https://api-v2.wikidados.com.br`  
Documentação oficial: `https://api-v2.wikidados.com.br/doc/`

---

## Autenticação & Cabeçalhos Globais

- `[Swagger]` Todas as requisições autenticam via headers HTTP:
  - `api-key: <WIKIDADOS_API_KEY>`
  - `api-secret: <WIKIDADOS_API_SECRET>`
  - `Content-Type: application/json`
- `[Swagger]` Os dados são protegidos pela LGPD e vinculados exclusivamente à empresa da `api-key`.
- `[Swagger]` **Ausência de Voucher nativo:** nenhuma das 26 rotas documentadas gera voucher/link público de rastreio.
- `[Empírico 2026-12-04]` Envelope padrão observado nas respostas `200 OK`: objeto JSON `{ "status", "msg", "payload": [...], "total" }` (`total` presente em `/ativo/resumo` e `/cerca/lista`; ausente em `/entrega_sequenciada` vazia).

---

## 1. Cercas (`GET /cerca/lista`, `POST /cerca`)

- `[Swagger]` `GET /cerca/lista`: sem corpo e sem parâmetros; retorna cercas ativas da empresa (excluídas não aparecem) com categoria já resolvida.
- `[Empírico 2026-12-04]` Smoke test retornou **391 cercas** (~1.76s). Chaves por item em `payload`: `_id`, `categoria`, `cor`, `createdAt`, `descricao`, `geoPosicao`, `idCategoria`, `observacao`, `updatedAt`.
- `[Empírico 2026-12-04]` Distribuição de categorias observada: `AVICULTURA` (370 — granjas destino), `FABRICAS DE RAÇÃO` (8 — origens), `ABATEDOUROS` (5), `GRUPO PADRÃO` (3), `UNIDADES C.VALE` (2), `POSTOS DE COMBUSTIVEL` (1), `MANUTENCAO` (1), `LAVADORES` (1).
- `[Empírico 2026-12-04]` Geometrias observadas: `circle` (268) e `polygon` (123). Como `POST /entrega_sequenciada` exige `posicao: { lat, lng }` (centro de 50 m), cercas do tipo `polygon` exigem cálculo de centroide na camada cliente.
- `[Swagger]` Campos-chave:
  - `_id`: identificador da cerca (usado como `cercaId` em `/entrega_sequenciada`).
  - `idCategoria` / `categoria`: categoria da cerca (string vazia se não vinculada).
  - `geoPosicao.tipo`: `"circle"` ou `"polygon"`.
  - `geoPosicao.coordinates`: no círculo é `{ lat, lng }` (centro); no polígono são vértices em anel aberto (último não repete o primeiro).
  - `geoPosicao.radius`: raio em metros (somente para `circle`).
  - `geoPosicao.linha`: presente apenas em cercas desenhadas como corredor/linha (`largura` em metros).
  - `total`: quantidade total de cercas retornadas.

---

## 2. Entrega Sequenciada (`GET /entrega_sequenciada`, `POST /entrega_sequenciada`, `GET /entrega_sequenciada/{_id}`)

- `[Swagger]` `POST /entrega_sequenciada` grava exatamente o que for enviado, **sem derivar campos** do cadastro.
- `[Swagger]` Campos obrigatórios:
  - `descricao`: **única por empresa**; valor duplicado retorna **HTTP 409**.
  - `dataExecucao`: obrigatório no formato exato `AAAA-MM-DD` (dia civil, sem hora, fuso de São Paulo). Outro formato retorna **HTTP 400** (sem conversão automática).
  - `equipamentoSerial`: serial do rastreador. **Atenção crítica:** se omitido ou incorreto, a API grava a entrega normalmente, mas **nenhuma posição é avaliada** (falha silenciosa!).
  - `pontos`: array com **no mínimo 2 pontos**. O primeiro ponto é a origem (não é destino de nenhum trecho); `N` pontos = `N-1` entregas.
  - Em cada ponto: `tipo` (ex.: `"cerca"`, `"endereco"`), `descricao`, `status` (deve iniciar como `"aguardando"` em todos os pontos), `posicao` (`{ lat, lng }` em graus decimais — obrigatório **mesmo** quando `tipo = "cerca"`, pois define o centro do círculo de **50 m** que detecta chegada).
- `[Swagger]` Regras de vigência (`dataExecucao`):
  - Avalia apenas rotas do dia corrente (fuso São Paulo).
  - Rota iniciada e não concluída continua sendo avaliada após a meia-noite até encerramento.
  - Rota com data futura fica agendada e entra em avaliação no dia informado.
- `[Swagger]` Regras de `endpointWebhook` (opcional por ponto):
  - Sem efeito no primeiro ponto (origem).
  - Enquanto o trecho que chega ao ponto estiver em andamento, **cada posição recebida do rastreador** é enviada por `POST` para a URL com: `placa`, `marca`, `modelo`, `latitude`, `longitude`, `motorista`, `velocidade`.
  - Deve usar `http://` ou `https://` apontando para **nome de domínio público** acessível na internet.
  - **Recusa HTTP 400** para: IP literal (mesmo público), domínio que resolva para rede interna (`10.x`, `172.16-31.x`, `192.168.x`, `127.x`, `169.254.x`).
  - **Não segue redirecionamentos (3xx)**: resposta 3xx é tratada como falha.

---

## 3. Ativos (`GET /ativo`, `GET /ativo/resumo`, `GET /ativo/{_id}`, `POST /ativo/posicao_atual`, `GET /ativo/por_garagem/{garage_id}`)

- `[Swagger]` `GET /ativo/resumo`: lista enxuta com tipo e placa dos ativos da empresa (preferir esta rota para discovery e cache leve).
- `[Empírico 2026-12-04]` Smoke test retornou **178 ativos** (~2.03s). **Descoberta importante:** cada item de `payload` já traz o campo `seriais` (`_id`, `categoria`, `descricao`, `fabricante`, `garagem`, `modelo`, `numeroFrota`, `placa`, `seriais`, `situacao`), eliminando a necessidade de chamadas N+1 por ativo para obter `equipamentoSerial`.
- `[Empírico 2026-12-04]` Estrutura detalhada de `/ativo/resumo`: `categoria`, `modelo`, `fabricante`, `situacao` e `garagem` são objetos `{ _id, descricao }`; `seriais` é uma lista de strings (173 ativos `DISPONÍVEL` possuem seriais — todos com >1 serial — e 5 `DESCOMISSIONADO` sem serial).
- `[Empírico 2026-12-04]` `GET /entrega_sequenciada` retornou `HTTP 200` (~0.68s) com `payload` vazio (`0` entregas), confirmando que o módulo está habilitado para a empresa.
- `[Swagger]` `POST /ativo/posicao_atual`: retorna posição atual dos ativos informados, lida do equipamento principal.
- `[Swagger]` Referência cruzada observada na doc de `POST /entrega_sequenciada`: cita `GET /equipamento_ativo/por_ativo/{ativoId}` para obter `serial` (validar empiricamente se `GET /ativo/{_id}` já devolve o serial do equipamento).

---

## 4. Eventos & Viagens (Evolução: Telemetria, Visitas em Granjas, SLA e Uptime)

- `[Swagger]` `POST /eventos/ultimos_eventos/por_ativo`: último evento de posição de cada equipamento dos ativos informados (ideal para monitorar **uptime** de rastreadores sem sobrecarga).
- `[Swagger]` `POST /eventos/entre_datas/por_ativo` e `POST /eventos/entre_datas/por_serial`: histórico de telemetria em intervalo de datas (usar sempre janelas curtas para não sobrecarregar a API).
- `[Swagger]` `POST /eventos_personalizados/lista`: eventos personalizados no período (útil para alertas de cerca/visita).
- `[Empírico 2026-12-04]` Tecnologia ativa da frota C.Vale: `queclink_gv350ceu` (retornou 8.344 eventos/24h reais, incluindo `Excesso de Velocidade - Critico`, `Excesso de Velocidade - Leve`, `Excesso de Rotação`, `Marcha Lenta`, `Veículo Parado em Rota`, `Entrada na Balança de Ração`, `Abertura de Tela`).
- `[Regra Negócio C.Vale 2026-12-04]` **Viagens oficiais começam e terminam nas Balanças** (`BALANCA*`). Áreas como `ESPERA DE AVES`, `LINHAS ABATE`, `RECEPCAO` e `EXPEDICAO` são zonas internas de fila/descarga e não encerram viagens.
- `[Regra Negócio C.Vale 2026-12-04]` **Entregas de Ração:** permanência `>= 10 min` em cerca `AVICULTURA` para caminhões com perfil `racao_frango` (Fábrica 2) ou `racao_peixe` (Fábrica 3).
- `[Regra Negócio C.Vale 2026-12-04]` **Gestão de Exceções:** entrada em `MANUTENCAO` marca `reparo`; parada fora de cercas operacionais perto/após fim do expediente (`18:00` BRT) marca `pernoite_casa`.
- `[Regra Negócio C.Vale 2026-12-04]` **Auditoria MDM Granjas (MTech ↔ WikiDados 1:1):** no MTech o núcleo é um número inteiro (ex.: `101`); na WikiDados a geocerca correspondente na categoria `AVICULTURA` segue o padrão `N<nucleo>` (ex.: `N101`).
- `[Regra Negócio C.Vale 2026-12-04]` **Dataset MTech (`classificacao_aviarios/export.xlsx` + `dados_cadastrais/export DADOS CADASTRAIS.xlsx`):** considerar apenas `Ativo = 'Verdadeiro'`; desconsiderar aviários sem `Número do Núcleo`; `Fazenda`/`Aviário` = código do aviário (`mdm_aviarios`); `Nome Fazenda`/`Nome Proprietário` = responsável do núcleo; `Extensionista`/`Nome Técnico` = extensionista; `Nome Supervisor` = supervisor; `Capacidade Ração` = capacidade de ração em kg; `Latitude`/`Longitude` fornecem localização para criação unitária de geocercas pendentes (`POST /cerca`, `N<nucleo>`, `AVICULTURA`, raio `200m`).
- `[Regra Negócio C.Vale 2026-12-05]` **Balanças, Áreas Internas e Sinuosidade:** viagens iniciam na saída da Balança apenas quando o veículo **não** está entrando em área interna (`zona_interna`, `fabrica`, `abatedouro`) e encerram no retorno a qualquer Balança do mesmo tipo (inclusive a mesma de origem), aplicando simplificação Douglas-Peucker (`epsilon = 50m`) e índice de sinuosidade com 1 casa decimal (`round(..., 1)`).
- `[Regra Negócio C.Vale 2026-12-05]` **POIs & Alarmes de Pátio:** entrada em POI exige buffer interno de `50m` (anti-jitter) e contabilização apenas para permanência `> 3 min`. Veículos com permanência `> 300 min` na Fila da Fábrica disparam alerta visual (`🚨`) de possível veículo estacionado ou inatividade de sensor/hardware.
- `[Regra Negócio C.Vale 2026-12-05]` **Vouchers Multi-Aviários:** emissão e vínculo aceitam lista de códigos de aviário (`aviarios[]`), resolvendo automaticamente via MER (`mdm_aviarios` + `mdm_granjas`) os núcleos, destinatários e extensionistas exibidos no PWA (`/r/{token}`).
- `[Empírico 2026-12-04]` **Atividades da Frota via `garagem` (`GET /ativo/resumo`):** `TRANSPORTE DE RAÇÃO GRANEL` (71), `TRANSPORTE DE FRANGO VIVO` (55), `TRANSPORTE DE PEIXE VIVO` (31), `TRANSPORTE DE SUÍNOS` (11), `APANHA DE AVES` (5), `DESCOMISSIONADO` (5).
- `[Regra Negócio C.Vale 2026-12-04]` **Origem de Vouchers:** vouchers automáticos (TTL 24h) nascem **somente na saída de Fábrica ou Abatedouro** (usando `exit_ts` como `created_at` e ancorando a coordenada da cerca de origem como primeiro ponto da rota no PWA, mesmo com threshold anti-jitter).
- `[Regra Negócio C.Vale 2026-12-04]` **Viagens Válidas:** apenas **Fábrica → Fábrica** (ração) e **Balança de Abatedouro → Balança de Abatedouro** (peso vivo), com distância mínima configurável dinamicamente em Administração (`min_trip_km`, padrão `2.0 km`). Manobras internas abaixo do mínimo ou outros pares são descartadas.
- `[Swagger]` `POST /viagem/via_api`: viagens já consolidadas pela WikiDados para os rastreadores no intervalo informado (base ideal para **SLA** e **conferência de visitas em granjas**).

---

## 5. Catálogos Auxiliares

- `[Swagger]` `GET /garagem`, `GET /motorista`, `GET /motorista/por_garagem/{garage_id}`, `GET /categoria_ativo`, `GET /tipo_ativo`, `GET /situacao_ativo`.
