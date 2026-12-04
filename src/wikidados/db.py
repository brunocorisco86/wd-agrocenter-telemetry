"""Persistência enxuta em PostgreSQL (psycopg v3, SQL puro parametrizado)."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .discovery import compute_cerca_center, extract_label

SCHEMA_SQL_PATH = Path(__file__).resolve().parents[2] / "sql" / "001_init_wikidados.sql"


class PostgresVoucherRepository:
    """Repositório SQL direto sem ORM (Ponytail).

    # ponytail: conexão por operação; migrar para psycopg_pool.ConnectionPool se concorrência > 20 req/s.
    """

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL não configurada")
        self._database_url = database_url

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._database_url, row_factory=dict_row)

    def init_schema(self) -> None:
        sql_text = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql_text)
            conn.commit()

    def ping(self) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                row = cur.fetchone()
                return bool(row and row["ok"] == 1)

    def upsert_ativos(self, ativos: list[dict[str, Any]]) -> int:
        if not ativos:
            return 0
        sql = """
            INSERT INTO wikidados.ativos (
                id, wikidados_id, placa, descricao, tipo, equipamento_serial, ativo, synced_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (wikidados_id) DO UPDATE SET
                placa = EXCLUDED.placa,
                descricao = EXCLUDED.descricao,
                tipo = EXCLUDED.tipo,
                equipamento_serial = EXCLUDED.equipamento_serial,
                ativo = EXCLUDED.ativo,
                synced_at = NOW()
        """
        rows = []
        for item in ativos:
            seriais = item.get("seriais") or []
            serial = str(seriais[0]) if seriais else ""
            situacao = extract_label(item.get("situacao"), "").upper()
            rows.append((
                str(uuid.uuid4()),
                str(item["_id"]),
                str(item.get("placa") or ""),
                str(item.get("descricao") or ""),
                extract_label(item.get("categoria"), ""),
                serial,
                situacao != "DESCOMISSIONADO",
            ))
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, rows)
            conn.commit()
        return len(rows)

    def upsert_cercas(self, cercas: list[dict[str, Any]]) -> int:
        if not cercas:
            return 0
        sql = """
            INSERT INTO wikidados.cercas (
                id, wikidados_id, nome, categoria, geo_tipo, geo_json,
                lat_centro, lng_centro, raio_metros, synced_at
            ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, NOW())
            ON CONFLICT (wikidados_id) DO UPDATE SET
                nome = EXCLUDED.nome,
                categoria = EXCLUDED.categoria,
                geo_tipo = EXCLUDED.geo_tipo,
                geo_json = EXCLUDED.geo_json,
                lat_centro = EXCLUDED.lat_centro,
                lng_centro = EXCLUDED.lng_centro,
                raio_metros = EXCLUDED.raio_metros,
                synced_at = NOW()
        """
        rows = []
        for item in cercas:
            geo = item.get("geoPosicao") or {}
            center = compute_cerca_center(geo)
            rows.append((
                str(uuid.uuid4()),
                str(item["_id"]),
                str(item.get("descricao") or item.get("nome") or ""),
                extract_label(item.get("categoria"), ""),
                str(geo.get("tipo") or ""),
                json.dumps(geo),
                center[0] if center else None,
                center[1] if center else None,
                float(geo["radius"]) if geo.get("radius") is not None else None,
            ))
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, rows)
            conn.commit()
        return len(rows)

    def get_ativo_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM wikidados.ativos WHERE wikidados_id = %s",
                    (wikidados_id,),
                )
                return cur.fetchone()

    def get_cerca_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM wikidados.cercas WHERE wikidados_id = %s",
                    (wikidados_id,),
                )
                return cur.fetchone()

    def create_entrega_voucher(
        self,
        *,
        voucher_token: str,
        wikidados_entrega_id: str | None,
        descricao: str,
        data_execucao: date,
        ativo_id: str,
        cerca_origem_id: str,
        cerca_destino_id: str,
        produtor_ref: str | None,
        expires_at: datetime,
    ) -> dict[str, Any]:
        entrega_id = str(uuid.uuid4())
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.entregas_voucher (
                        id, voucher_token, wikidados_entrega_id, descricao, data_execucao,
                        ativo_id, cerca_origem_id, cerca_destino_id, status, produtor_ref, expires_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'aguardando', %s, %s)
                    RETURNING *
                    """,
                    (
                        entrega_id,
                        voucher_token,
                        wikidados_entrega_id,
                        descricao,
                        data_execucao,
                        ativo_id,
                        cerca_origem_id,
                        cerca_destino_id,
                        produtor_ref,
                        expires_at,
                    ),
                )
                created = cur.fetchone()
                cur.execute(
                    """
                    INSERT INTO wikidados.eventos_sla (entrega_voucher_id, tipo_evento, detalhes)
                    VALUES (%s, 'voucher_criado', %s::jsonb)
                    """,
                    (entrega_id, json.dumps({"descricao": descricao})),
                )
            conn.commit()
        assert created is not None
        return created

    def record_webhook_position(
        self,
        *,
        voucher_token: str,
        placa: str,
        lat: float,
        lng: float,
        velocidade: float,
        motorista: str,
    ) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, status FROM wikidados.entregas_voucher WHERE voucher_token = %s",
                    (voucher_token,),
                )
                voucher = cur.fetchone()
                if not voucher:
                    return False

                cur.execute(
                    """
                    INSERT INTO wikidados.posicoes_webhook (
                        entrega_voucher_id, placa, lat, lng, velocidade, motorista
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (voucher["id"], placa, lat, lng, velocidade, motorista),
                )
                if voucher["status"] == "aguardando":
                    cur.execute(
                        "UPDATE wikidados.entregas_voucher SET status = 'em_transito' WHERE id = %s",
                        (voucher["id"],),
                    )
                    cur.execute(
                        """
                        INSERT INTO wikidados.eventos_sla (entrega_voucher_id, tipo_evento)
                        VALUES (%s, 'saida_origem')
                        """,
                        (voucher["id"],),
                    )
            conn.commit()
        return True

    def get_voucher_by_token(self, voucher_token: str) -> dict[str, Any] | None:
        sql = """
            SELECT
                e.*,
                a.placa AS ativo_placa,
                a.descricao AS ativo_descricao,
                co.nome AS origem_nome,
                cd.nome AS destino_nome,
                cd.lat_centro AS destino_lat,
                cd.lng_centro AS destino_lng,
                p.lat AS ultima_lat,
                p.lng AS ultima_lng,
                p.velocidade AS ultima_velocidade,
                p.motorista AS ultimo_motorista,
                p.received_at AS ultima_posicao_em
            FROM wikidados.entregas_voucher e
            JOIN wikidados.ativos a ON a.id = e.ativo_id
            JOIN wikidados.cercas co ON co.id = e.cerca_origem_id
            JOIN wikidados.cercas cd ON cd.id = e.cerca_destino_id
            LEFT JOIN LATERAL (
                SELECT lat, lng, velocidade, motorista, received_at
                FROM wikidados.posicoes_webhook
                WHERE entrega_voucher_id = e.id
                ORDER BY received_at DESC
                LIMIT 1
            ) p ON TRUE
            WHERE e.voucher_token = %s
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (voucher_token,))
                return cur.fetchone()

    def list_vouchers(self, limit: int = 50) -> list[dict[str, Any]]:
        sql = """
            SELECT
                e.voucher_token, e.descricao, e.data_execucao, e.status,
                e.created_at, e.expires_at,
                a.placa AS ativo_placa,
                co.nome AS origem_nome,
                cd.nome AS destino_nome
            FROM wikidados.entregas_voucher e
            JOIN wikidados.ativos a ON a.id = e.ativo_id
            JOIN wikidados.cercas co ON co.id = e.cerca_origem_id
            JOIN wikidados.cercas cd ON cd.id = e.cerca_destino_id
            ORDER BY e.created_at DESC
            LIMIT %s
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (limit,))
                return cur.fetchall()

    def list_ativos(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT wikidados_id, placa, descricao, equipamento_serial "
                    "FROM wikidados.ativos WHERE ativo = TRUE AND equipamento_serial <> '' "
                    "ORDER BY placa, descricao"
                )
                return cur.fetchall()

    def list_cercas(self, categoria: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                if categoria:
                    cur.execute(
                        "SELECT wikidados_id, nome, categoria FROM wikidados.cercas "
                        "WHERE categoria = %s ORDER BY nome",
                        (categoria,),
                    )
                else:
                    cur.execute(
                        "SELECT wikidados_id, nome, categoria FROM wikidados.cercas ORDER BY categoria, nome"
                    )
                return cur.fetchall()

    # --- Usuários & RBAC ---

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM wikidados.usuarios WHERE username = %s", (username,))
                return cur.fetchone()

    def create_user(self, *, username: str, password_hash: str, role: str) -> dict[str, Any]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.usuarios (id, username, password_hash, role, ativo)
                    VALUES (%s, %s, %s, %s, TRUE)
                    RETURNING id, username, role, ativo, created_at
                    """,
                    (str(uuid.uuid4()), username, password_hash, role),
                )
                created = cur.fetchone()
            conn.commit()
        assert created is not None
        return created

    def list_users(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, username, role, ativo, created_at FROM wikidados.usuarios ORDER BY username")
                return cur.fetchall()

    def update_user(self, *, user_id: str, role: str | None = None, ativo: bool | None = None) -> dict[str, Any] | None:
        fields: list[str] = []
        params: list[Any] = []
        if role is not None:
            fields.append("role = %s")
            params.append(role)
        if ativo is not None:
            fields.append("ativo = %s")
            params.append(ativo)
        if not fields:
            return None
        params.append(user_id)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE wikidados.usuarios SET {', '.join(fields)} WHERE id = %s "
                    "RETURNING id, username, role, ativo, created_at",
                    tuple(params),
                )
                updated = cur.fetchone()
            conn.commit()
        return updated
