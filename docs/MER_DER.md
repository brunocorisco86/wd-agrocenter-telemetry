# MER / DER — Schema `wikidados` (PostgreSQL Hostinger)

## Premissas de Infraestrutura (Ponytail + VPS Hostinger)

- **Banco reutilizado:** container PostgreSQL já existente na VPS Hostinger (1 core, 4 GB RAM). **Não subir uma segunda instância de banco.**
- **Isolamento lógico:** todas as tabelas residem no schema dedicado `wikidados`.
- **Retenção enxuta:** posições de webhook (`posicoes_webhook`) podem ser podadas/agregadas após conclusão da entrega (ex.: manter histórico detalhado por 30–90 dias e consolidar métricas de SLA).

## Diagrama Entidade-Relacionamento (DER)

```mermaid
erDiagram
    ATIVOS {
        uuid id PK
        text wikidados_id UK "ID do ativo na WikiDados"
        text placa "Placa do veiculo"
        text descricao "Descricao do veiculo"
        text tipo "Tipo do ativo"
        text equipamento_serial "Serial do rastreador (critico p/ entrega)"
        boolean ativo "Status operacional"
        timestamptz synced_at
    }

    CERCAS {
        uuid id PK
        text wikidados_id UK "ID da cerca em GET /cerca/lista"
        text nome "Nome da granja/fabrica"
        text categoria "Categoria resolvida"
        text geo_tipo "circle | polygon"
        jsonb geo_json "Geometria original"
        double lat_centro "Centro para ponto de entrega (50m)"
        double lng_centro "Centro para ponto de entrega (50m)"
        double raio_metros "Raio quando circle"
        timestamptz synced_at
    }

    ENTREGAS_VOUCHER {
        uuid id PK
        text voucher_token UK "Token URL-safe enviado via Pub/Sub"
        text wikidados_entrega_id UK "_id retornado por POST /entrega_sequenciada"
        text descricao UK "Unica na WikiDados (evita HTTP 409)"
        date data_execucao "YYYY-MM-DD (America/Sao_Paulo)"
        uuid ativo_id FK
        uuid cerca_origem_id FK
        uuid cerca_destino_id FK
        text status "aguardando | em_transito | entregue | expirado | cancelado"
        text produtor_ref "Identificador externo Agrocenter (sem PII sensivel)"
        timestamptz created_at
        timestamptz expires_at
        timestamptz delivered_at
    }

    POSICOES_WEBHOOK {
        bigint id PK
        uuid entrega_voucher_id FK
        text placa
        double lat
        double lng
        double velocidade
        text motorista
        timestamptz received_at
    }

    EVENTOS_SLA {
        bigint id PK
        uuid entrega_voucher_id FK
        text tipo_evento "voucher_criado | saida_origem | chegada_destino | voucher_expirado"
        jsonb detalhes
        timestamptz occurred_at
    }

    USUARIOS {
        uuid id PK
        text username UK "Login unico"
        text password_hash "scrypt salt:hash"
        text role "user | supervisor | admin"
        boolean ativo "Status do usuario"
        timestamptz created_at
    }

    MDM_GRANJAS {
        int nucleo PK "Numero do Nucleo MTech (1:1 N+nucleo)"
        text nome "Nome Fazenda (Associado)"
        text municipio "Nome Cidade"
        int qtd_aviarios "Contagem de aviarios (Fazenda)"
        double area_total "Area construida total (m2)"
        int capacidade_cabecas "Capacidade de cabecas"
        text codigo_bp_associado "Codigo BP Associado"
        text codigo_bp_propriedade "Codigo BP Propriedade"
        text tipo_aviario "Tipo de Aviario"
        text extensionista "Extensionista responsavel"
        double lat
        double lng
    }

    ENTREGAS_RACAO {
        uuid id PK "UID da Entrega de Racao"
        text ativo_wikidados_id
        text placa
        text perfil_frota
        text origem_nome
        text granja_cerca_id
        text granja_nome
        int nucleo FK "Join 1:1 MDM_GRANJAS"
        timestamptz chegada_at
        timestamptz saida_at
        double permanencia_min
    }

    ATIVOS ||--o{ ENTREGAS_VOUCHER : "executa"
    CERCAS ||--o{ ENTREGAS_VOUCHER : "origem"
    CERCAS ||--o{ ENTREGAS_VOUCHER : "destino"
    ENTREGAS_VOUCHER ||--o{ POSICOES_WEBHOOK : "recebe"
    ENTREGAS_VOUCHER ||--o{ EVENTOS_SLA : "registra"
```

## Índices Essenciais (Fase 2)

1. `entregas_voucher(voucher_token)` — `UNIQUE`: lookup instantâneo da tela do produtor (`GET /r/{token}`).
2. `entregas_voucher(status, data_execucao)`: listagem rápida de entregas ativas do dia na Expedição.
3. `posicoes_webhook(entrega_voucher_id, received_at DESC)`: busca da última posição em O(1) para o PWA sem varrer a tabela.
4. `cercas(categoria, nome)`: filtro rápido das granjas na tela da Agrocenter.
