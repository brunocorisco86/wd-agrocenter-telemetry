-- Schema dedicado no PostgreSQL existente (VPS Hostinger - hermes-db)
CREATE SCHEMA IF NOT EXISTS wikidados;

CREATE TABLE IF NOT EXISTS wikidados.ativos (
    id UUID PRIMARY KEY,
    wikidados_id TEXT NOT NULL UNIQUE,
    placa TEXT NOT NULL DEFAULT '',
    descricao TEXT NOT NULL DEFAULT '',
    tipo TEXT NOT NULL DEFAULT '',
    equipamento_serial TEXT NOT NULL DEFAULT '',
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
    cerca_destino_id UUID NOT NULL REFERENCES wikidados.cercas(id),
    status TEXT NOT NULL DEFAULT 'aguardando',
    produtor_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    delivered_at TIMESTAMPTZ
);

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
