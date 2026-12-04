# ADR-0001: Arquitetura de Voucher de Rastreio via Entrega Sequenciada + `endpointWebhook`

- **Status:** Aceita
- **Data:** 2026-12-04
- **Contexto:** A Agrocenter (Expedição de Ração C.Vale) precisa registrar o destino dos caminhões (usando geocercas já cadastradas na WikiDados) e devolver um **voucher de rastreio** que será encaminhado ao produtor via Pub/Sub.

## Descoberta

A auditoria das 26 rotas da API v2 WikiDados (`https://api-v2.wikidados.com.br/doc/`) confirmou que **não existe endpoint nativo para geração de voucher ou link público de rastreio**.

Entretanto, a rota `POST /entrega_sequenciada` oferece:
1. Vinculação direta de pontos de destino a geocercas (`cercaId` de `GET /cerca/lista`) + coordenadas de centro (`50 m` para detecção de chegada).
2. Campo `endpointWebhook` por ponto de destino, que dispara `POST` em tempo real a cada posição recebida do rastreador (`placa`, `marca`, `modelo`, `latitude`, `longitude`, `motorista`, `velocidade`) enquanto o trecho estiver ativo.

## Decisão

Implementar uma **camada fina própria de Voucher de Rastreio**:
1. A Agrocenter chama nosso endpoint de criação de voucher informando caminhão (`ativoId`) e granja destino (`cercaId`).
2. Nosso serviço gera um `voucher_token` URL-safe (criptograficamente aleatório), cadastra a `entrega_sequenciada` na WikiDados com `endpointWebhook` apontando para o nosso domínio público (`https://<dominio>/webhooks/wikidados/<voucher_token>`) e devolve o link do voucher à Agrocenter.
3. Os pushes do webhook são persistidos no PostgreSQL e exibidos no PWA do produtor, expirando o voucher na chegada à cerca ou por TTL máximo.

## Consequências

- **Positivas:** Zero polling contra a API da WikiDados durante o trânsito; controle total sobre expiração, privacidade (LGPD) e UX/PWA do produtor; reaproveitamento total das geocercas já cadastradas na WikiDados.
- **Restrições:** Exige domínio público HTTPS (sem IP literal e sem redirecionamentos 3xx) para receber o `endpointWebhook`; requer garantia de `equipamentoSerial` preenchido ao criar a entrega (caso contrário a WikiDados não avalia posições silenciosamente).
