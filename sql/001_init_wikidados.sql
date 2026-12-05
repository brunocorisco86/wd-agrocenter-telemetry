-- Schema dedicado no PostgreSQL existente (VPS Hostinger - hermes-db)
CREATE SCHEMA IF NOT EXISTS wikidados;

CREATE TABLE IF NOT EXISTS wikidados.ativos (
    id UUID PRIMARY KEY,
    wikidados_id TEXT NOT NULL UNIQUE,
    placa TEXT NOT NULL DEFAULT '',
    descricao TEXT NOT NULL DEFAULT '',
    tipo TEXT NOT NULL DEFAULT '',
    equipamento_serial TEXT NOT NULL DEFAULT '',
    garagem TEXT NOT NULL DEFAULT '',
    perfil_frota TEXT NOT NULL DEFAULT 'outros',
    base_cerca_id TEXT NOT NULL DEFAULT '',
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE wikidados.ativos ADD COLUMN IF NOT EXISTS garagem TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.ativos ADD COLUMN IF NOT EXISTS perfil_frota TEXT NOT NULL DEFAULT 'outros';
ALTER TABLE wikidados.ativos ADD COLUMN IF NOT EXISTS base_cerca_id TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS wikidados.cercas (
    id UUID PRIMARY KEY,
    wikidados_id TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL DEFAULT '',
    geo_tipo TEXT NOT NULL DEFAULT '',
    geo_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    lat_centro DOUBLE PRECISION,
    lng_centro DOUBLE PRECISION,
    raio_metros DOUBLE PRECISION,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wikidados.entregas_voucher (
    id UUID PRIMARY KEY,
    voucher_token TEXT NOT NULL UNIQUE,
    wikidados_entrega_id TEXT UNIQUE,
    descricao TEXT NOT NULL UNIQUE,
    data_execucao DATE NOT NULL,
    ativo_id UUID NOT NULL REFERENCES wikidados.ativos(id),
    cerca_origem_id UUID NOT NULL REFERENCES wikidados.cercas(id),
    cerca_destino_id UUID REFERENCES wikidados.cercas(id),
    status TEXT NOT NULL DEFAULT 'aguardando',
    produtor_ref TEXT,
    nucleo INTEGER,
    auto_criado BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    delivered_at TIMESTAMPTZ
);

ALTER TABLE wikidados.entregas_voucher ALTER COLUMN cerca_destino_id DROP NOT NULL;
ALTER TABLE wikidados.entregas_voucher ADD COLUMN IF NOT EXISTS nucleo INTEGER;
ALTER TABLE wikidados.entregas_voucher ADD COLUMN IF NOT EXISTS auto_criado BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS wikidados.posicoes_webhook (
    id BIGSERIAL PRIMARY KEY,
    entrega_voucher_id UUID NOT NULL REFERENCES wikidados.entregas_voucher(id) ON DELETE CASCADE,
    placa TEXT NOT NULL DEFAULT '',
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    velocidade DOUBLE PRECISION NOT NULL DEFAULT 0,
    motorista TEXT NOT NULL DEFAULT '',
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wikidados.eventos_sla (
    id BIGSERIAL PRIMARY KEY,
    entrega_voucher_id UUID NOT NULL REFERENCES wikidados.entregas_voucher(id) ON DELETE CASCADE,
    tipo_evento TEXT NOT NULL,
    detalhes JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_entregas_voucher_status_data
    ON wikidados.entregas_voucher (status, data_execucao);

CREATE INDEX IF NOT EXISTS idx_posicoes_webhook_entrega_recent
    ON wikidados.posicoes_webhook (entrega_voucher_id, received_at DESC);

CREATE INDEX IF NOT EXISTS idx_cercas_categoria_nome
    ON wikidados.cercas (categoria, nome);

CREATE TABLE IF NOT EXISTS wikidados.usuarios (
    id UUID PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'supervisor', 'admin')),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Fase 4: Telemetria contínua (5 min), Geocercas, Viagens (Balanças), Entregas de Ração e Segurança

CREATE TABLE IF NOT EXISTS wikidados.posicoes_snapshot (
    id BIGSERIAL PRIMARY KEY,
    ativo_wikidados_id TEXT NOT NULL,
    placa TEXT NOT NULL DEFAULT '',
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    velocidade DOUBLE PRECISION NOT NULL DEFAULT 0,
    cerca_atual_id TEXT NOT NULL DEFAULT '',
    cerca_atual_nome TEXT NOT NULL DEFAULT '',
    cerca_atual_role TEXT NOT NULL DEFAULT '',
    data_hora_gps TEXT NOT NULL DEFAULT '',
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_posicoes_snapshot_ativo_time
    ON wikidados.posicoes_snapshot (ativo_wikidados_id, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_posicoes_snapshot_captured
    ON wikidados.posicoes_snapshot (captured_at);

CREATE TABLE IF NOT EXISTS wikidados.eventos_cerca (
    id BIGSERIAL PRIMARY KEY,
    ativo_wikidados_id TEXT NOT NULL,
    placa TEXT NOT NULL DEFAULT '',
    cerca_wikidados_id TEXT NOT NULL,
    cerca_nome TEXT NOT NULL DEFAULT '',
    cerca_categoria TEXT NOT NULL DEFAULT '',
    cerca_role TEXT NOT NULL DEFAULT '',
    entered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    exited_at TIMESTAMPTZ,
    permanencia_min DOUBLE PRECISION,
    miss_count INTEGER NOT NULL DEFAULT 0,
    last_outside_at TIMESTAMPTZ
);

ALTER TABLE wikidados.eventos_cerca ADD COLUMN IF NOT EXISTS miss_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE wikidados.eventos_cerca ADD COLUMN IF NOT EXISTS last_outside_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_eventos_cerca_open
    ON wikidados.eventos_cerca (ativo_wikidados_id, exited_at);

CREATE TABLE IF NOT EXISTS wikidados.viagens_operacionais (
    id UUID PRIMARY KEY,
    ativo_wikidados_id TEXT NOT NULL,
    placa TEXT NOT NULL DEFAULT '',
    perfil_frota TEXT NOT NULL DEFAULT 'outros',
    tipo_viagem TEXT NOT NULL DEFAULT 'operacional',
    origem_cerca_id TEXT NOT NULL DEFAULT '',
    origem_nome TEXT NOT NULL DEFAULT '',
    destino_cerca_id TEXT NOT NULL DEFAULT '',
    destino_nome TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    km_rodado DOUBLE PRECISION NOT NULL DEFAULT 0,
    last_lat DOUBLE PRECISION,
    last_lng DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'em_andamento',
    excecao_tipo TEXT NOT NULL DEFAULT '',
    excecao_nota TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_viagens_status_started
    ON wikidados.viagens_operacionais (status, started_at DESC);

CREATE TABLE IF NOT EXISTS wikidados.entregas_racao (
    id UUID PRIMARY KEY,
    ativo_wikidados_id TEXT NOT NULL,
    placa TEXT NOT NULL DEFAULT '',
    perfil_frota TEXT NOT NULL DEFAULT 'racao_frango',
    origem_nome TEXT NOT NULL DEFAULT '',
    granja_cerca_id TEXT NOT NULL,
    granja_nome TEXT NOT NULL DEFAULT '',
    nucleo INTEGER,
    chegada_at TIMESTAMPTZ NOT NULL,
    saida_at TIMESTAMPTZ NOT NULL,
    permanencia_min DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE wikidados.entregas_racao ADD COLUMN IF NOT EXISTS nucleo INTEGER;

CREATE TABLE IF NOT EXISTS wikidados.eventos_telemetria (
    id BIGSERIAL PRIMARY KEY,
    wikidados_event_id TEXT NOT NULL UNIQUE,
    serial TEXT NOT NULL DEFAULT '',
    ativo_wikidados_id TEXT NOT NULL DEFAULT '',
    placa TEXT NOT NULL DEFAULT '',
    perfil_frota TEXT NOT NULL DEFAULT 'outros',
    categoria_evento TEXT NOT NULL DEFAULT 'outros',
    descricao TEXT NOT NULL DEFAULT '',
    velocidade DOUBLE PRECISION NOT NULL DEFAULT 0,
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_eventos_telemetria_cat_time
    ON wikidados.eventos_telemetria (categoria_evento, occurred_at DESC);

CREATE TABLE IF NOT EXISTS wikidados.mdm_granjas (
    nucleo INTEGER PRIMARY KEY,
    nome TEXT NOT NULL DEFAULT '',
    municipio TEXT NOT NULL DEFAULT '',
    qtd_aviarios INTEGER NOT NULL DEFAULT 1,
    area_total DOUBLE PRECISION NOT NULL DEFAULT 0,
    capacidade_cabecas INTEGER NOT NULL DEFAULT 0,
    codigo_bp_associado TEXT NOT NULL DEFAULT '',
    codigo_bp_propriedade TEXT NOT NULL DEFAULT '',
    tipo_aviario TEXT NOT NULL DEFAULT '',
    extensionista TEXT NOT NULL DEFAULT '',
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wikidados.app_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO wikidados.app_config (key, value)
VALUES ('min_trip_km', '2.0')
ON CONFLICT (key) DO NOTHING;

ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS qtd_aviarios INTEGER NOT NULL DEFAULT 1;
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS area_total DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS capacidade_cabecas INTEGER NOT NULL DEFAULT 0;
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS codigo_bp_associado TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS codigo_bp_propriedade TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS tipo_aviario TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS extensionista TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS supervisor TEXT NOT NULL DEFAULT '';
ALTER TABLE wikidados.mdm_granjas ADD COLUMN IF NOT EXISTS capacidade_racao_kg DOUBLE PRECISION NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS wikidados.mdm_aviarios (
    aviario_codigo TEXT PRIMARY KEY,
    nucleo INTEGER NOT NULL,
    responsavel TEXT NOT NULL DEFAULT '',
    extensionista TEXT NOT NULL DEFAULT '',
    supervisor TEXT NOT NULL DEFAULT '',
    capacidade_racao_kg DOUBLE PRECISION NOT NULL DEFAULT 0,
    capacidade_alojamento INTEGER NOT NULL DEFAULT 0,
    distancia_fabrica_1 DOUBLE PRECISION,
    distancia_fabrica_2 DOUBLE PRECISION,
    distancia_abatedouro DOUBLE PRECISION,
    tempo_abatedouro_min DOUBLE PRECISION,
    lat_desinfeccao DOUBLE PRECISION,
    lng_desinfeccao DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mdm_aviarios_nucleo
    ON wikidados.mdm_aviarios (nucleo);

ALTER TABLE wikidados.entregas_voucher ADD COLUMN IF NOT EXISTS aviarios JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE wikidados.entregas_voucher ADD COLUMN IF NOT EXISTS nucleos JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE wikidados.entregas_voucher ADD COLUMN IF NOT EXISTS destinatarios JSONB NOT NULL DEFAULT '[]'::jsonb;

INSERT INTO wikidados.app_config (key, value)
VALUES ('default_queue_unit', 'EXPEDICAO FABRICA 2')
ON CONFLICT (key) DO NOTHING;
