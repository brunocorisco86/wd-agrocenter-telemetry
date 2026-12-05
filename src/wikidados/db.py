"""Persistência enxuta em PostgreSQL (psycopg v3, SQL puro parametrizado)."""

from __future__ import annotations

import json
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .geo import sinuosity_adjusted_km

from .discovery import compute_cerca_center, extract_label

SCHEMA_SQL_PATH = Path(__file__).with_name("schema.sql")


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
                id, wikidados_id, placa, descricao, tipo, equipamento_serial, garagem, perfil_frota, ativo, synced_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (wikidados_id) DO UPDATE SET
                placa = EXCLUDED.placa,
                descricao = EXCLUDED.descricao,
                tipo = EXCLUDED.tipo,
                equipamento_serial = EXCLUDED.equipamento_serial,
                garagem = EXCLUDED.garagem,
                perfil_frota = CASE
                    WHEN wikidados.ativos.perfil_frota = 'outros' THEN EXCLUDED.perfil_frota
                    ELSE wikidados.ativos.perfil_frota
                END,
                ativo = EXCLUDED.ativo,
                synced_at = NOW()
        """
        rows = []
        for item in ativos:
            seriais = item.get("seriais") or []
            serial = str(seriais[0]) if seriais else ""
            situacao = extract_label(item.get("situacao"), "").upper()
            garagem = extract_label(item.get("garagem"), "")
            g_up = garagem.upper()
            if "RAÇÃO" in g_up or "RACAO" in g_up:
                auto_perfil = "racao_frango"
            elif "FRANGO" in g_up or "APANHA" in g_up:
                auto_perfil = "aves_vivas"
            elif "PEIXE" in g_up:
                auto_perfil = "peixe_vivo"
            elif "SUÍNO" in g_up or "SUINO" in g_up:
                auto_perfil = "suinos"
            else:
                auto_perfil = "outros"
            rows.append((
                str(uuid.uuid4()),
                str(item["_id"]),
                str(item.get("placa") or ""),
                str(item.get("descricao") or ""),
                extract_label(item.get("categoria"), ""),
                serial,
                garagem,
                auto_perfil,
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
        aviarios: list[str] | None = None,
        nucleo: int | None = None,
    ) -> dict[str, Any]:
        entrega_id = str(uuid.uuid4())
        with self._connect() as conn:
            with conn.cursor() as cur:
                resolved = self._resolve_destinatarios_cur(cur, aviarios or [], nucleo)
                nucleo_main = nucleo if nucleo is not None else (resolved["nucleos"][0] if resolved["nucleos"] else None)
                cur.execute(
                    """
                    INSERT INTO wikidados.entregas_voucher (
                        id, voucher_token, wikidados_entrega_id, descricao, data_execucao,
                        ativo_id, cerca_origem_id, cerca_destino_id, status, produtor_ref,
                        nucleo, aviarios, nucleos, destinatarios, expires_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'aguardando', %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s)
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
                        nucleo_main,
                        json.dumps(resolved["aviarios"]),
                        json.dumps(resolved["nucleos"]),
                        json.dumps(resolved["destinatarios"]),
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
                a.wikidados_id AS ativo_wikidados_id,
                a.placa AS ativo_placa,
                a.descricao AS ativo_descricao,
                co.nome AS origem_nome,
                co.lat_centro AS origem_lat,
                co.lng_centro AS origem_lng,
                COALESCE(cd.nome, CASE WHEN e.nucleo IS NOT NULL THEN 'N' || e.nucleo::text ELSE 'A definir' END) AS destino_nome,
                cd.lat_centro AS destino_lat,
                cd.lng_centro AS destino_lng,
                COALESCE(m.nome, '') AS mtech_nome,
                COALESCE(m.extensionista, '') AS extensionista,
                p.lat AS ultima_lat,
                p.lng AS ultima_lng,
                p.velocidade AS ultima_velocidade,
                p.motorista AS ultimo_motorista,
                p.received_at AS ultima_posicao_em
            FROM wikidados.entregas_voucher e
            JOIN wikidados.ativos a ON a.id = e.ativo_id
            JOIN wikidados.cercas co ON co.id = e.cerca_origem_id
            LEFT JOIN wikidados.cercas cd ON cd.id = e.cerca_destino_id
            LEFT JOIN wikidados.mdm_granjas m ON m.nucleo = e.nucleo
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
                row = cur.fetchone()
                if not row:
                    return None
                end_bound = row.get("delivered_at") or datetime.now(timezone.utc)
                start_bound = row["created_at"] - timedelta(minutes=15)
                cur.execute(
                    """
                    SELECT lat, lng, velocidade, cerca_atual_nome, data_hora_gps, captured_at
                    FROM wikidados.posicoes_snapshot
                    WHERE ativo_wikidados_id = %s
                      AND captured_at >= %s
                      AND captured_at <= %s
                    ORDER BY captured_at ASC
                    LIMIT 400
                    """,
                    (row["ativo_wikidados_id"], start_bound, end_bound),
                )
                route_points = cur.fetchall()
                if row.get("origem_lat") is not None and row.get("origem_lng") is not None:
                    origin_pt = {
                        "lat": row["origem_lat"],
                        "lng": row["origem_lng"],
                        "velocidade": 0.0,
                        "cerca_atual_nome": row.get("origem_nome") or "Origem",
                        "data_hora_gps": "",
                        "captured_at": row["created_at"],
                    }
                    if not route_points or (
                        abs(float(route_points[0]["lat"]) - float(row["origem_lat"])) > 0.002
                        or abs(float(route_points[0]["lng"]) - float(row["origem_lng"])) > 0.002
                    ):
                        route_points.insert(0, origin_pt)
                if not row.get("ultima_lat") and route_points:
                    last_pt = route_points[-1]
                    row["ultima_lat"] = last_pt["lat"]
                    row["ultima_lng"] = last_pt["lng"]
                    row["ultima_velocidade"] = last_pt["velocidade"]
                    row["ultima_posicao_em"] = last_pt["captured_at"]
                row["route_points"] = route_points
                return row

    def list_vouchers(self, limit: int = 50) -> list[dict[str, Any]]:
        sql = """
            SELECT
                e.id AS voucher_uid, e.voucher_token, e.descricao, e.data_execucao, e.status,
                e.produtor_ref, e.nucleo, e.aviarios, e.nucleos, e.destinatarios,
                e.auto_criado, e.created_at, e.expires_at, e.delivered_at,
                a.placa AS ativo_placa,
                co.nome AS origem_nome,
                COALESCE(cd.nome, CASE WHEN e.nucleo IS NOT NULL THEN 'N' || e.nucleo::text ELSE 'A definir' END) AS destino_nome,
                COALESCE(m.nome, '') AS responsavel,
                COALESCE(m.extensionista, '') AS extensionista
            FROM wikidados.entregas_voucher e
            JOIN wikidados.ativos a ON a.id = e.ativo_id
            JOIN wikidados.cercas co ON co.id = e.cerca_origem_id
            LEFT JOIN wikidados.cercas cd ON cd.id = e.cerca_destino_id
            LEFT JOIN wikidados.mdm_granjas m ON m.nucleo = e.nucleo
            ORDER BY e.created_at DESC
            LIMIT %s
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (limit,))
                return cur.fetchall()

    def delete_voucher(self, voucher_token: str) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM wikidados.entregas_voucher WHERE voucher_token = %s", (voucher_token,))
                deleted = cur.rowcount > 0
            conn.commit()
        return deleted

    def clear_all_vouchers(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM wikidados.entregas_voucher")
                deleted = cur.rowcount
            conn.commit()
        return deleted

    def create_auto_factory_voucher(
        self,
        *,
        ativo_wikidados_id: str,
        origem_cerca_wikidados_id: str,
        started_at: datetime | None = None,
        ttl_hours: int = 24,
    ) -> dict[str, Any] | None:
        """Cria voucher automático (TTL max 24h) na saída de fábrica/abatedouro se não houver um ativo."""
        ttl_clamped = min(24, max(1, ttl_hours))
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, placa FROM wikidados.ativos WHERE wikidados_id = %s", (ativo_wikidados_id,))
                ativo = cur.fetchone()
                cur.execute("SELECT id, nome FROM wikidados.cercas WHERE wikidados_id = %s", (origem_cerca_wikidados_id,))
                origem = cur.fetchone()
                if not ativo or not origem:
                    return None
                cur.execute(
                    """
                    SELECT id FROM wikidados.entregas_voucher
                    WHERE ativo_id = %s AND status IN ('aguardando', 'em_transito') AND expires_at > NOW()
                    LIMIT 1
                    """,
                    (ativo["id"],),
                )
                if cur.fetchone():
                    return None
                voucher_id = str(uuid.uuid4())
                token = secrets.token_urlsafe(16)
                now = started_at or datetime.now(timezone.utc)
                expires_at = now + timedelta(hours=ttl_clamped)
                desc = f"AUTO-{now.date().isoformat()}-{ativo['placa'] or ativo_wikidados_id}-{token[:6]}"
                cur.execute(
                    """
                    INSERT INTO wikidados.entregas_voucher (
                        id, voucher_token, descricao, data_execucao, ativo_id,
                        cerca_origem_id, cerca_destino_id, status, auto_criado, created_at, expires_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, NULL, 'em_transito', TRUE, %s, %s)
                    RETURNING id AS voucher_uid, voucher_token, status, expires_at
                    """,
                    (voucher_id, token, desc, now.date(), ativo["id"], origem["id"], now, expires_at),
                )
                row = cur.fetchone()
            conn.commit()
        return row

    def complete_active_voucher_on_factory_return(self, ativo_wikidados_id: str) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE wikidados.entregas_voucher e
                    SET status = 'concluido', delivered_at = NOW()
                    FROM wikidados.ativos a
                    WHERE e.ativo_id = a.id
                      AND a.wikidados_id = %s
                      AND e.status = 'em_transito'
                    """,
                    (ativo_wikidados_id,),
                )
                cnt = cur.rowcount
            conn.commit()
        return cnt

    def _resolve_destinatarios_cur(self, cur: Any, aviarios: list[str], nucleo: int | None) -> dict[str, Any]:
        clean_av = [str(a).strip() for a in (aviarios or []) if str(a).strip()]
        av_by_nuc: dict[int, list[str]] = {}
        nuc_order: list[int] = []
        if clean_av:
            cur.execute(
                "SELECT aviario_codigo, nucleo, responsavel, extensionista FROM wikidados.mdm_aviarios WHERE aviario_codigo = ANY(%s)",
                (clean_av,),
            )
            av_rows = cur.fetchall()
            av_map = {r["aviario_codigo"]: r for r in av_rows}
            for code in clean_av:
                row = av_map.get(code)
                if row and row.get("nucleo") is not None:
                    n = int(row["nucleo"])
                    av_by_nuc.setdefault(n, []).append(code)
                    if n not in nuc_order:
                        nuc_order.append(n)
        if nucleo is not None and nucleo not in nuc_order:
            nuc_order.insert(0, int(nucleo))
            av_by_nuc.setdefault(int(nucleo), [])
        destinatarios: list[dict[str, Any]] = []
        if nuc_order:
            cur.execute(
                "SELECT nucleo, nome, municipio, extensionista FROM wikidados.mdm_granjas WHERE nucleo = ANY(%s)",
                (nuc_order,),
            )
            gr_map = {int(r["nucleo"]): r for r in cur.fetchall()}
            for n in nuc_order:
                g = gr_map.get(n) or {}
                destinatarios.append(
                    {
                        "nucleo": n,
                        "aviarios": av_by_nuc.get(n, []),
                        "responsavel": g.get("nome") or "",
                        "extensionista": g.get("extensionista") or "",
                        "municipio": g.get("municipio") or "",
                    }
                )
        return {"aviarios": clean_av, "nucleos": nuc_order, "destinatarios": destinatarios}

    def link_voucher_to_producer(
        self,
        *,
        voucher_token: str,
        produtor_ref: str | None = None,
        nucleo: int | None = None,
        aviarios: list[str] | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                resolved = self._resolve_destinatarios_cur(cur, aviarios or [], nucleo)
                nucleo_main = nucleo if nucleo is not None else (resolved["nucleos"][0] if resolved["nucleos"] else None)
                cerca_destino_id = None
                if nucleo_main is not None:
                    cur.execute(
                        """
                        SELECT id FROM wikidados.cercas
                        WHERE UPPER(TRIM(nome)) = %s AND UPPER(categoria) LIKE '%%AVICULTURA%%'
                        LIMIT 1
                        """,
                        (f"N{nucleo_main}",),
                    )
                    c_row = cur.fetchone()
                    if c_row:
                        cerca_destino_id = c_row["id"]
                auto_ref = produtor_ref or (", ".join(d["responsavel"] for d in resolved["destinatarios"] if d["responsavel"]) or None)
                cur.execute(
                    """
                    UPDATE wikidados.entregas_voucher
                    SET produtor_ref = COALESCE(%s, produtor_ref),
                        nucleo = COALESCE(%s, nucleo),
                        cerca_destino_id = COALESCE(%s, cerca_destino_id),
                        aviarios = CASE WHEN %s THEN %s::jsonb ELSE aviarios END,
                        nucleos = CASE WHEN %s THEN %s::jsonb ELSE nucleos END,
                        destinatarios = CASE WHEN %s THEN %s::jsonb ELSE destinatarios END
                    WHERE voucher_token = %s
                    RETURNING id AS voucher_uid, voucher_token, produtor_ref, nucleo, aviarios, nucleos, destinatarios, status
                    """,
                    (
                        auto_ref,
                        nucleo_main,
                        cerca_destino_id,
                        bool(resolved["aviarios"]),
                        json.dumps(resolved["aviarios"]),
                        bool(resolved["nucleos"]),
                        json.dumps(resolved["nucleos"]),
                        bool(resolved["destinatarios"]),
                        json.dumps(resolved["destinatarios"]),
                        voucher_token,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
        return row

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

    # --- Fase 4: Telemetria, Geocercas, Viagens, Entregas Ração & Pruning (1 GB) ---

    def list_ativos_all(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT wikidados_id, placa, descricao, equipamento_serial, garagem, perfil_frota, base_cerca_id, ativo "
                    "FROM wikidados.ativos WHERE ativo = TRUE ORDER BY garagem, placa"
                )
                return cur.fetchall()

    def bulk_update_ativos_by_garagem(self, garagem: str, perfil_frota: str, base_cerca_id: str) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wikidados.ativos SET perfil_frota = %s, base_cerca_id = %s WHERE garagem = %s AND ativo = TRUE",
                    (perfil_frota, base_cerca_id, garagem),
                )
                updated = cur.rowcount
            conn.commit()
        return updated

    def bulk_update_ativos_rows(self, rows: list[tuple[str, str, str]]) -> int:
        """Atualiza (perfil_frota, base_cerca_id, wikidados_id) em lote (importação CSV)."""
        if not rows:
            return 0
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    "UPDATE wikidados.ativos SET perfil_frota = %s, base_cerca_id = %s WHERE wikidados_id = %s",
                    rows,
                )
            conn.commit()
        return len(rows)

    def upsert_mdm_granjas(self, granjas: list[dict[str, Any]]) -> int:
        if not granjas:
            return 0
        sql = """
            INSERT INTO wikidados.mdm_granjas (
                nucleo, nome, municipio, qtd_aviarios, area_total,
                capacidade_cabecas, capacidade_racao_kg, codigo_bp_associado, codigo_bp_propriedade,
                tipo_aviario, extensionista, supervisor, lat, lng, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (nucleo) DO UPDATE SET
                nome = COALESCE(NULLIF(EXCLUDED.nome, ''), wikidados.mdm_granjas.nome),
                municipio = COALESCE(NULLIF(EXCLUDED.municipio, ''), wikidados.mdm_granjas.municipio),
                qtd_aviarios = GREATEST(EXCLUDED.qtd_aviarios, wikidados.mdm_granjas.qtd_aviarios),
                area_total = CASE WHEN EXCLUDED.area_total > 0 THEN EXCLUDED.area_total ELSE wikidados.mdm_granjas.area_total END,
                capacidade_cabecas = CASE WHEN EXCLUDED.capacidade_cabecas > 0 THEN EXCLUDED.capacidade_cabecas ELSE wikidados.mdm_granjas.capacidade_cabecas END,
                capacidade_racao_kg = CASE WHEN EXCLUDED.capacidade_racao_kg > 0 THEN EXCLUDED.capacidade_racao_kg ELSE wikidados.mdm_granjas.capacidade_racao_kg END,
                codigo_bp_associado = COALESCE(NULLIF(EXCLUDED.codigo_bp_associado, ''), wikidados.mdm_granjas.codigo_bp_associado),
                codigo_bp_propriedade = COALESCE(NULLIF(EXCLUDED.codigo_bp_propriedade, ''), wikidados.mdm_granjas.codigo_bp_propriedade),
                tipo_aviario = COALESCE(NULLIF(EXCLUDED.tipo_aviario, ''), wikidados.mdm_granjas.tipo_aviario),
                extensionista = COALESCE(NULLIF(EXCLUDED.extensionista, ''), wikidados.mdm_granjas.extensionista),
                supervisor = COALESCE(NULLIF(EXCLUDED.supervisor, ''), wikidados.mdm_granjas.supervisor),
                lat = COALESCE(EXCLUDED.lat, wikidados.mdm_granjas.lat),
                lng = COALESCE(EXCLUDED.lng, wikidados.mdm_granjas.lng),
                updated_at = NOW()
        """
        params = [
            (
                int(g["nucleo"]),
                str(g.get("nome") or ""),
                str(g.get("municipio") or ""),
                int(g.get("qtd_aviarios") or 1),
                float(g.get("area_total") or 0.0),
                int(g.get("capacidade_cabecas") or 0),
                float(g.get("capacidade_racao_kg") or 0.0),
                str(g.get("codigo_bp_associado") or ""),
                str(g.get("codigo_bp_propriedade") or ""),
                str(g.get("tipo_aviario") or ""),
                str(g.get("extensionista") or ""),
                str(g.get("supervisor") or ""),
                g.get("lat"),
                g.get("lng"),
            )
            for g in granjas
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                nucleos = [int(g["nucleo"]) for g in granjas]
                cur.execute("DELETE FROM wikidados.mdm_granjas WHERE NOT (nucleo = ANY(%s))", (nucleos,))
                cur.executemany(sql, params)
            conn.commit()
        return len(params)

    def upsert_mdm_aviarios(self, aviarios: list[dict[str, Any]]) -> int:
        if not aviarios:
            return 0
        sql = """
            INSERT INTO wikidados.mdm_aviarios (
                aviario_codigo, nucleo, responsavel, extensionista, supervisor,
                capacidade_racao_kg, capacidade_alojamento,
                distancia_fabrica_1, distancia_fabrica_2, distancia_abatedouro, tempo_abatedouro_min,
                lat_desinfeccao, lng_desinfeccao, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (aviario_codigo) DO UPDATE SET
                nucleo = EXCLUDED.nucleo,
                responsavel = COALESCE(NULLIF(EXCLUDED.responsavel, ''), wikidados.mdm_aviarios.responsavel),
                extensionista = COALESCE(NULLIF(EXCLUDED.extensionista, ''), wikidados.mdm_aviarios.extensionista),
                supervisor = COALESCE(NULLIF(EXCLUDED.supervisor, ''), wikidados.mdm_aviarios.supervisor),
                capacidade_racao_kg = CASE WHEN EXCLUDED.capacidade_racao_kg > 0 THEN EXCLUDED.capacidade_racao_kg ELSE wikidados.mdm_aviarios.capacidade_racao_kg END,
                capacidade_alojamento = CASE WHEN EXCLUDED.capacidade_alojamento > 0 THEN EXCLUDED.capacidade_alojamento ELSE wikidados.mdm_aviarios.capacidade_alojamento END,
                distancia_fabrica_1 = COALESCE(EXCLUDED.distancia_fabrica_1, wikidados.mdm_aviarios.distancia_fabrica_1),
                distancia_fabrica_2 = COALESCE(EXCLUDED.distancia_fabrica_2, wikidados.mdm_aviarios.distancia_fabrica_2),
                distancia_abatedouro = COALESCE(EXCLUDED.distancia_abatedouro, wikidados.mdm_aviarios.distancia_abatedouro),
                tempo_abatedouro_min = COALESCE(EXCLUDED.tempo_abatedouro_min, wikidados.mdm_aviarios.tempo_abatedouro_min),
                lat_desinfeccao = COALESCE(EXCLUDED.lat_desinfeccao, wikidados.mdm_aviarios.lat_desinfeccao),
                lng_desinfeccao = COALESCE(EXCLUDED.lng_desinfeccao, wikidados.mdm_aviarios.lng_desinfeccao),
                updated_at = NOW()
        """
        params = [
            (
                str(a["aviario_codigo"]),
                int(a["nucleo"]),
                str(a.get("responsavel") or ""),
                str(a.get("extensionista") or ""),
                str(a.get("supervisor") or ""),
                float(a.get("capacidade_racao_kg") or 0.0),
                int(a.get("capacidade_alojamento") or 0),
                a.get("distancia_fabrica_1"),
                a.get("distancia_fabrica_2"),
                a.get("distancia_abatedouro"),
                a.get("tempo_abatedouro_min"),
                a.get("lat_desinfeccao"),
                a.get("lng_desinfeccao"),
            )
            for a in aviarios
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, params)
            conn.commit()
        return len(params)

    def get_mdm_nucleo_for_cerca(self, nucleo: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        m.nucleo, m.nome, m.lat, m.lng,
                        c.wikidados_id AS cerca_id
                    FROM wikidados.mdm_granjas m
                    LEFT JOIN wikidados.cercas c
                        ON UPPER(TRIM(c.nome)) = 'N' || m.nucleo::text
                       AND UPPER(c.categoria) LIKE '%%AVICULTURA%%'
                    WHERE m.nucleo = %s
                    LIMIT 1
                    """,
                    (nucleo,),
                )
                return cur.fetchone()

    def list_mdm_audit(self) -> list[dict[str, Any]]:
        """Cruza 1:1 nucleo MTech (int) com cerca WikiDados 'N<nucleo>' em AVICULTURA."""
        sql = """
            SELECT
                m.nucleo,
                m.nome AS mtech_nome,
                m.municipio,
                m.qtd_aviarios,
                m.area_total,
                m.extensionista,
                m.supervisor,
                m.capacidade_racao_kg,
                m.lat AS mtech_lat,
                m.lng AS mtech_lng,
                c.wikidados_id AS cerca_id,
                c.nome AS cerca_nome,
                c.geo_tipo,
                c.geo_json,
                c.lat_centro,
                c.lng_centro,
                c.raio_metros,
                CASE WHEN c.wikidados_id IS NOT NULL THEN 'cadastrado' ELSE 'pendente' END AS status_cadastro
            FROM wikidados.mdm_granjas m
            LEFT JOIN wikidados.cercas c
                ON UPPER(TRIM(c.nome)) = 'N' || m.nucleo::text
                AND UPPER(c.categoria) LIKE '%%AVICULTURA%%'
            ORDER BY (c.wikidados_id IS NOT NULL), m.nucleo
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()

    def update_ativo_profile(self, wikidados_id: str, perfil_frota: str, base_cerca_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wikidados.ativos SET perfil_frota = %s, base_cerca_id = %s "
                    "WHERE wikidados_id = %s RETURNING wikidados_id, placa, perfil_frota, base_cerca_id",
                    (perfil_frota, base_cerca_id, wikidados_id),
                )
                row = cur.fetchone()
            conn.commit()
        return row

    def list_cercas_full(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT wikidados_id, nome, categoria, geo_tipo, geo_json, lat_centro, lng_centro, raio_metros "
                    "FROM wikidados.cercas"
                )
                return cur.fetchall()

    def insert_snapshots(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        sql = """
            INSERT INTO wikidados.posicoes_snapshot (
                ativo_wikidados_id, placa, lat, lng, velocidade,
                cerca_atual_id, cerca_atual_nome, cerca_atual_role, data_hora_gps, captured_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        params = [
            (
                r["ativo_wikidados_id"], r["placa"], r["lat"], r["lng"], r["velocidade"],
                r["cerca_atual_id"], r["cerca_atual_nome"], r["cerca_atual_role"],
                r["data_hora_gps"], r["captured_at"],
            )
            for r in rows
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, params)
            conn.commit()
        return len(params)

    def get_latest_fleet_positions(self) -> list[dict[str, Any]]:
        sql = """
            SELECT DISTINCT ON (s.ativo_wikidados_id)
                s.ativo_wikidados_id, s.placa, s.lat, s.lng, s.velocidade,
                s.cerca_atual_nome, s.cerca_atual_role, s.data_hora_gps, s.captured_at,
                COALESCE(a.perfil_frota, 'outros') AS perfil_frota,
                COALESCE(a.base_cerca_id, '') AS base_cerca_id,
                COALESCE(m.nome, '') AS associado_nome,
                COALESCE(m.extensionista, '') AS extensionista
            FROM wikidados.posicoes_snapshot s
            LEFT JOIN wikidados.ativos a ON a.wikidados_id = s.ativo_wikidados_id
            LEFT JOIN wikidados.mdm_granjas m
                ON s.cerca_atual_role = 'granja'
               AND m.nucleo = NULLIF(regexp_replace(s.cerca_atual_nome, '\\D', '', 'g'), '')::int
            ORDER BY s.ativo_wikidados_id, s.captured_at DESC
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()

    def get_open_cerca_event(self, ativo_wikidados_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM wikidados.eventos_cerca "
                    "WHERE ativo_wikidados_id = %s AND exited_at IS NULL "
                    "ORDER BY entered_at DESC LIMIT 1",
                    (ativo_wikidados_id,),
                )
                return cur.fetchone()

    def open_cerca_event(self, **kwargs: Any) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.eventos_cerca (
                        ativo_wikidados_id, placa, cerca_wikidados_id, cerca_nome,
                        cerca_categoria, cerca_role, entered_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        kwargs["ativo_wikidados_id"], kwargs["placa"], kwargs["cerca_wikidados_id"],
                        kwargs["cerca_nome"], kwargs["cerca_categoria"], kwargs["cerca_role"], kwargs["entered_at"],
                    ),
                )
            conn.commit()

    def close_cerca_event(self, event_id: int, exited_at: datetime, permanencia_min: float) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wikidados.eventos_cerca SET exited_at = %s, permanencia_min = %s WHERE id = %s",
                    (exited_at, permanencia_min, event_id),
                )
            conn.commit()

    def increment_cerca_miss(self, event_id: int, outside_at: datetime) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE wikidados.eventos_cerca
                    SET miss_count = miss_count + 1,
                        last_outside_at = COALESCE(last_outside_at, %s)
                    WHERE id = %s
                    RETURNING miss_count
                    """,
                    (outside_at, event_id),
                )
                row = cur.fetchone()
            conn.commit()
        return int(row["miss_count"]) if row else 0

    def reset_cerca_miss(self, event_id: int) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wikidados.eventos_cerca SET miss_count = 0, last_outside_at = NULL WHERE id = %s",
                    (event_id,),
                )
            conn.commit()

    def list_factory_queue(self, limit: int = 40) -> dict[str, list[dict[str, Any]]]:
        """Fila atual (em_fila) e histórico recente de saídas em fábricas/esperas/balanças."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT e.ativo_wikidados_id, e.placa, e.cerca_nome, e.cerca_categoria, e.cerca_role,
                           e.entered_at, ROUND((EXTRACT(EPOCH FROM (NOW() - e.entered_at)) / 60.0)::numeric, 1) AS tempo_atual_min,
                           s.lat, s.lng, s.velocidade
                    FROM wikidados.eventos_cerca e
                    LEFT JOIN LATERAL (
                        SELECT lat, lng, velocidade
                        FROM wikidados.posicoes_snapshot
                        WHERE ativo_wikidados_id = e.ativo_wikidados_id
                        ORDER BY captured_at DESC
                        LIMIT 1
                    ) s ON TRUE
                    WHERE e.exited_at IS NULL
                      AND (e.cerca_role IN ('fabrica', 'zona_interna', 'balanca')
                           OR UPPER(e.cerca_categoria) LIKE '%%FABRICA%%'
                           OR UPPER(e.cerca_categoria) LIKE '%%ABATEDOURO%%')
                    ORDER BY e.entered_at ASC
                    LIMIT %s
                    """,
                    (limit,),
                )
                em_fila = cur.fetchall()
                cur.execute(
                    """
                    SELECT ativo_wikidados_id, placa, cerca_nome, cerca_categoria, cerca_role,
                           entered_at, exited_at, permanencia_min
                    FROM wikidados.eventos_cerca
                    WHERE exited_at IS NOT NULL
                      AND (cerca_role IN ('fabrica', 'zona_interna', 'balanca')
                           OR UPPER(cerca_categoria) LIKE '%%FABRICA%%'
                           OR UPPER(cerca_categoria) LIKE '%%ABATEDOURO%%')
                    ORDER BY exited_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                historico_saidas = cur.fetchall()
        return {"em_fila": em_fila, "historico_saidas": historico_saidas}

    def list_poi_visits(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        poi_filter = (
            "cerca_role = 'poi' AND ("
            "permanencia_min > 3.0 OR "
            "(exited_at IS NULL AND EXTRACT(EPOCH FROM (NOW() - entered_at)) / 60.0 > 3.0)"
            ")"
        )
        with self._connect() as conn:
            with conn.cursor() as cur:
                if start_dt and end_dt:
                    cur.execute(
                        "SELECT ativo_wikidados_id, placa, cerca_nome, cerca_categoria, entered_at, exited_at, permanencia_min "
                        f"FROM wikidados.eventos_cerca WHERE {poi_filter} "
                        "AND entered_at BETWEEN %s AND %s "
                        "ORDER BY cerca_categoria, entered_at DESC LIMIT %s",
                        (start_dt, end_dt, limit),
                    )
                else:
                    cur.execute(
                        "SELECT ativo_wikidados_id, placa, cerca_nome, cerca_categoria, entered_at, exited_at, permanencia_min "
                        f"FROM wikidados.eventos_cerca WHERE {poi_filter} "
                        "ORDER BY cerca_categoria, entered_at DESC LIMIT %s",
                        (limit,),
                    )
                return cur.fetchall()

    def search_cerca_visits(
        self,
        *,
        start_dt: datetime,
        end_dt: datetime,
        query: str = "",
        placa: str = "",
        role: str = "",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        q_like = f"%{query.strip()}%" if query.strip() else ""
        p_like = f"%{placa.strip()}%" if placa.strip() else ""
        r_val = role.strip()
        sql = """
            SELECT
                e.id, e.ativo_wikidados_id, e.placa, e.cerca_wikidados_id,
                e.cerca_nome, e.cerca_categoria, e.cerca_role,
                COALESCE(m.nome, '') AS associado_nome,
                e.entered_at, e.exited_at, e.permanencia_min
            FROM wikidados.eventos_cerca e
            LEFT JOIN wikidados.mdm_granjas m
                ON e.cerca_role = 'granja'
               AND m.nucleo = NULLIF(regexp_replace(e.cerca_nome, '\\D', '', 'g'), '')::int
            WHERE e.entered_at BETWEEN %s AND %s
              AND (%s = '' OR e.cerca_nome ILIKE %s OR COALESCE(m.nome, '') ILIKE %s)
              AND (%s = '' OR e.placa ILIKE %s)
              AND (%s = '' OR e.cerca_role = %s)
            ORDER BY e.entered_at DESC
            LIMIT %s
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (start_dt, end_dt, q_like, q_like, q_like, p_like, p_like, r_val, r_val, limit))
                return cur.fetchall()

    def get_open_trip(self, ativo_wikidados_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM wikidados.viagens_operacionais "
                    "WHERE ativo_wikidados_id = %s AND status = 'em_andamento' "
                    "ORDER BY started_at DESC LIMIT 1",
                    (ativo_wikidados_id,),
                )
                return cur.fetchone()

    def open_trip(self, **kwargs: Any) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.viagens_operacionais (
                        id, ativo_wikidados_id, placa, perfil_frota, origem_cerca_id,
                        origem_nome, started_at, last_lat, last_lng, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'em_andamento')
                    """,
                    (
                        kwargs["id"], kwargs["ativo_wikidados_id"], kwargs["placa"], kwargs["perfil_frota"],
                        kwargs["origem_cerca_id"], kwargs["origem_nome"], kwargs["started_at"],
                        kwargs["last_lat"], kwargs["last_lng"],
                    ),
                )
            conn.commit()

    def update_trip_progress(
        self, trip_id: str, km_delta: float, lat: float, lng: float, excecao_tipo: str = "", excecao_nota: str = ""
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                if excecao_tipo:
                    cur.execute(
                        "UPDATE wikidados.viagens_operacionais "
                        "SET km_rodado = km_rodado + %s, last_lat = %s, last_lng = %s, "
                        "excecao_tipo = %s, excecao_nota = %s WHERE id = %s",
                        (km_delta, lat, lng, excecao_tipo, excecao_nota, trip_id),
                    )
                else:
                    cur.execute(
                        "UPDATE wikidados.viagens_operacionais "
                        "SET km_rodado = km_rodado + %s, last_lat = %s, last_lng = %s WHERE id = %s",
                        (km_delta, lat, lng, trip_id),
                    )
            conn.commit()

    def close_trip(
        self, trip_id: str, destino_cerca_id: str, destino_nome: str, ended_at: datetime, km_delta: float, tipo_viagem: str
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT ativo_wikidados_id, started_at, km_rodado FROM wikidados.viagens_operacionais WHERE id = %s",
                    (trip_id,),
                )
                trip_row = cur.fetchone()
                final_km = round(float((trip_row or {}).get("km_rodado") or 0.0) + km_delta, 1)
                if trip_row and trip_row.get("started_at"):
                    cur.execute(
                        """
                        SELECT lat, lng FROM wikidados.posicoes_snapshot
                        WHERE ativo_wikidados_id = %s AND captured_at BETWEEN %s AND %s
                        ORDER BY captured_at ASC
                        """,
                        (trip_row["ativo_wikidados_id"], trip_row["started_at"], ended_at),
                    )
                    pts = [(float(r["lat"]), float(r["lng"])) for r in cur.fetchall() if r.get("lat") is not None and r.get("lng") is not None]
                    if len(pts) >= 2:
                        simp_km, _si = sinuosity_adjusted_km(pts, epsilon_km=0.05)
                        if simp_km > 0:
                            final_km = simp_km
                cur.execute(
                    """
                    UPDATE wikidados.viagens_operacionais
                    SET destino_cerca_id = %s, destino_nome = %s, ended_at = %s,
                        km_rodado = %s, tipo_viagem = %s, status = 'concluida'
                    WHERE id = %s
                    """,
                    (destino_cerca_id, destino_nome, ended_at, final_km, tipo_viagem, trip_id),
                )
            conn.commit()

    def discard_trip(self, trip_id: str) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM wikidados.viagens_operacionais WHERE id = %s", (trip_id,))
            conn.commit()

    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT value FROM wikidados.app_config WHERE key = %s", (key,))
                row = cur.fetchone()
                return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.app_config (key, value, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()
                    """,
                    (key, value),
                )
            conn.commit()

    def set_trip_exception(self, trip_id: str, excecao_tipo: str, excecao_nota: str = "") -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wikidados.viagens_operacionais SET excecao_tipo = %s, excecao_nota = %s "
                    "WHERE id = %s RETURNING id, placa, excecao_tipo, excecao_nota",
                    (excecao_tipo, excecao_nota, trip_id),
                )
                row = cur.fetchone()
            conn.commit()
        return row

    def list_trips(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                if start_dt and end_dt:
                    cur.execute(
                        "SELECT id, id AS trip_uid, ativo_wikidados_id, placa, perfil_frota, tipo_viagem, origem_nome, destino_nome, "
                        "started_at, ended_at, ROUND(km_rodado::numeric, 1)::float AS km_rodado, status, excecao_tipo, excecao_nota "
                        "FROM wikidados.viagens_operacionais WHERE started_at BETWEEN %s AND %s "
                        "ORDER BY started_at DESC LIMIT %s",
                        (start_dt, end_dt, limit),
                    )
                else:
                    cur.execute(
                        "SELECT id, id AS trip_uid, ativo_wikidados_id, placa, perfil_frota, tipo_viagem, origem_nome, destino_nome, "
                        "started_at, ended_at, ROUND(km_rodado::numeric, 1)::float AS km_rodado, status, excecao_tipo, excecao_nota "
                        "FROM wikidados.viagens_operacionais ORDER BY started_at DESC LIMIT %s",
                        (limit,),
                    )
                return cur.fetchall()

    def get_trip_with_points(self, trip_uid: str) -> dict[str, Any] | None:
        uid_clean = trip_uid.strip().lower()
        if len(uid_clean) < 8:
            return None
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id AS trip_uid, ativo_wikidados_id, placa, perfil_frota, tipo_viagem, "
                    "origem_nome, destino_nome, started_at, ended_at, ROUND(km_rodado::numeric, 1)::float AS km_rodado, status, excecao_tipo "
                    "FROM wikidados.viagens_operacionais "
                    "WHERE LOWER(id::text) LIKE %s ORDER BY started_at DESC LIMIT 1",
                    (f"{uid_clean}%",),
                )
                trip = cur.fetchone()
                if not trip:
                    return None
                end_bound = trip.get("ended_at") or datetime.now(timezone.utc)
                cur.execute(
                    """
                    SELECT s.lat, s.lng, s.velocidade, s.cerca_atual_nome, s.cerca_atual_role,
                           s.data_hora_gps, s.captured_at,
                           COALESCE(m.nome, '') AS associado_nome,
                           COALESCE(m.extensionista, '') AS extensionista
                    FROM wikidados.posicoes_snapshot s
                    LEFT JOIN wikidados.mdm_granjas m
                        ON s.cerca_atual_role = 'granja'
                       AND m.nucleo = NULLIF(regexp_replace(s.cerca_atual_nome, '\\D', '', 'g'), '')::int
                    WHERE s.ativo_wikidados_id = %s AND s.captured_at BETWEEN %s AND %s
                    ORDER BY s.captured_at ASC LIMIT 500
                    """,
                    (trip["ativo_wikidados_id"], trip["started_at"], end_bound),
                )
                trip["points"] = cur.fetchall()
                return trip

    def create_feed_delivery(self, **kwargs: Any) -> None:
        granja_nome = str(kwargs.get("granja_nome") or "")
        digits = "".join(ch for ch in granja_nome if ch.isdigit())
        nucleo = int(digits) if digits else None
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wikidados.entregas_racao (
                        id, ativo_wikidados_id, placa, perfil_frota, origem_nome,
                        granja_cerca_id, granja_nome, nucleo, chegada_at, saida_at, permanencia_min
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        kwargs["id"], kwargs["ativo_wikidados_id"], kwargs["placa"], kwargs["perfil_frota"],
                        kwargs["origem_nome"], kwargs["granja_cerca_id"], granja_nome, nucleo,
                        kwargs["chegada_at"], kwargs["saida_at"], kwargs["permanencia_min"],
                    ),
                )
            conn.commit()

    def list_feed_deliveries(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        where_clause = "WHERE e.saida_at BETWEEN %s AND %s" if (start_dt and end_dt) else ""
        params: tuple[Any, ...] = (start_dt, end_dt, limit) if (start_dt and end_dt) else (limit,)
        sql = f"""
            SELECT
                e.id, e.id AS delivery_uid, e.ativo_wikidados_id, e.placa, e.perfil_frota,
                e.origem_nome, e.granja_nome,
                COALESCE(e.nucleo, NULLIF(regexp_replace(e.granja_nome, '\\D', '', 'g'), '')::int) AS nucleo,
                COALESCE(m.nome, 'Não mapeado no MTech') AS associado_nome,
                COALESCE(m.municipio, '') AS municipio,
                COALESCE(m.qtd_aviarios, 0) AS qtd_aviarios,
                COALESCE(m.area_total, 0) AS area_total,
                COALESCE(m.capacidade_cabecas, 0) AS capacidade_cabecas,
                COALESCE(m.extensionista, '') AS extensionista,
                m.lat AS granja_lat, m.lng AS granja_lng,
                e.chegada_at, e.saida_at, e.permanencia_min
            FROM wikidados.entregas_racao e
            LEFT JOIN wikidados.mdm_granjas m
                ON m.nucleo = COALESCE(e.nucleo, NULLIF(regexp_replace(e.granja_nome, '\\D', '', 'g'), '')::int)
            {where_clause}
            ORDER BY e.saida_at DESC
            LIMIT %s
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall()

    def get_feed_delivery_with_points(self, delivery_uid: str) -> dict[str, Any] | None:
        uid_clean = delivery_uid.strip().lower()
        if len(uid_clean) < 8:
            return None
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        e.id AS delivery_uid, e.ativo_wikidados_id, e.placa, e.perfil_frota,
                        e.origem_nome, e.granja_nome,
                        COALESCE(e.nucleo, NULLIF(regexp_replace(e.granja_nome, '\\D', '', 'g'), '')::int) AS nucleo,
                        COALESCE(m.nome, 'Não mapeado no MTech') AS associado_nome,
                        COALESCE(m.municipio, '') AS municipio,
                        COALESCE(m.qtd_aviarios, 0) AS qtd_aviarios,
                        COALESCE(m.area_total, 0) AS area_total,
                        COALESCE(m.capacidade_cabecas, 0) AS capacidade_cabecas,
                        COALESCE(m.extensionista, '') AS extensionista,
                        e.chegada_at, e.saida_at, e.permanencia_min
                    FROM wikidados.entregas_racao e
                    LEFT JOIN wikidados.mdm_granjas m
                        ON m.nucleo = COALESCE(e.nucleo, NULLIF(regexp_replace(e.granja_nome, '\\D', '', 'g'), '')::int)
                    WHERE LOWER(e.id::text) LIKE %s
                    ORDER BY e.saida_at DESC
                    LIMIT 1
                    """,
                    (f"{uid_clean}%",),
                )
                delivery = cur.fetchone()
                if not delivery:
                    return None
                win_start = delivery["chegada_at"] - timedelta(hours=2)
                cur.execute(
                    """
                    SELECT s.lat, s.lng, s.velocidade, s.cerca_atual_nome, s.cerca_atual_role,
                           s.data_hora_gps, s.captured_at,
                           COALESCE(m.nome, '') AS associado_nome,
                           COALESCE(m.extensionista, '') AS extensionista
                    FROM wikidados.posicoes_snapshot s
                    LEFT JOIN wikidados.mdm_granjas m
                        ON s.cerca_atual_role = 'granja'
                       AND m.nucleo = NULLIF(regexp_replace(s.cerca_atual_nome, '\\D', '', 'g'), '')::int
                    WHERE s.ativo_wikidados_id = %s AND s.captured_at BETWEEN %s AND %s
                    ORDER BY s.captured_at ASC LIMIT 500
                    """,
                    (delivery["ativo_wikidados_id"], win_start, delivery["saida_at"]),
                )
                delivery["points"] = cur.fetchall()
                return delivery

    def insert_telemetry_events(self, events: list[dict[str, Any]]) -> int:
        if not events:
            return 0
        sql = """
            INSERT INTO wikidados.eventos_telemetria (
                wikidados_event_id, serial, ativo_wikidados_id, placa, perfil_frota,
                categoria_evento, descricao, velocidade, lat, lng, occurred_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (wikidados_event_id) DO NOTHING
        """
        params = [
            (
                e["wikidados_event_id"], e["serial"], e["ativo_wikidados_id"], e["placa"], e["perfil_frota"],
                e["categoria_evento"], e["descricao"], e["velocidade"], e["lat"], e["lng"], e["occurred_at"],
            )
            for e in events
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, params)
            conn.commit()
        return len(params)

    def get_ativo_route(self, ativo_wikidados_id: str, hours: int = 24, limit: int = 300) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.lat, s.lng, s.velocidade, s.cerca_atual_nome, s.cerca_atual_role,
                           s.data_hora_gps, s.captured_at,
                           COALESCE(m.nome, '') AS associado_nome,
                           COALESCE(m.extensionista, '') AS extensionista
                    FROM wikidados.posicoes_snapshot s
                    LEFT JOIN wikidados.mdm_granjas m
                        ON s.cerca_atual_role = 'granja'
                       AND m.nucleo = NULLIF(regexp_replace(s.cerca_atual_nome, '\\D', '', 'g'), '')::int
                    WHERE s.ativo_wikidados_id = %s
                      AND s.captured_at >= NOW() - (%s || ' hours')::interval
                    ORDER BY s.captured_at ASC
                    LIMIT %s
                    """,
                    (ativo_wikidados_id, hours, limit),
                )
                return cur.fetchall()

    def list_map_geofences(self) -> list[dict[str, Any]]:
        """Retorna fábricas e somente granjas AVICULTURA que correspondem a núcleos ativos do MTech."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        c.wikidados_id, c.nome, c.categoria, c.geo_tipo, c.geo_json,
                        c.lat_centro, c.lng_centro, c.raio_metros,
                        COALESCE(m.nome, '') AS associado_nome,
                        COALESCE(m.extensionista, '') AS extensionista,
                        COALESCE(m.supervisor, '') AS supervisor
                    FROM wikidados.cercas c
                    LEFT JOIN wikidados.mdm_granjas m
                        ON UPPER(c.categoria) LIKE '%%AVICULTURA%%'
                       AND UPPER(TRIM(c.nome)) = 'N' || m.nucleo::text
                    WHERE UPPER(c.categoria) LIKE '%%FABRICA%%'
                       OR UPPER(c.categoria) LIKE '%%ABATEDOURO%%'
                       OR (UPPER(c.categoria) LIKE '%%AVICULTURA%%' AND m.nucleo IS NOT NULL)
                    ORDER BY c.categoria, c.nome
                    """
                )
                return cur.fetchall()

    def get_kpis_summary(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> dict[str, Any]:
        end_val = end_dt or datetime.now(timezone.utc)
        start_val = start_dt or (end_val - timedelta(hours=24))
        perfil = (perfil_frota or "").strip()

        with self._connect() as conn:
            with conn.cursor() as cur:
                if perfil:
                    cur.execute(
                        """
                        SELECT COALESCE(ROUND(AVG(NULLIF(s.velocidade, 0))::numeric, 1), 0) AS vel_media
                        FROM wikidados.posicoes_snapshot s
                        JOIN wikidados.ativos a ON a.wikidados_id = s.ativo_wikidados_id
                        WHERE s.captured_at BETWEEN %s AND %s AND a.perfil_frota = %s
                        """,
                        (start_val, end_val, perfil),
                    )
                else:
                    cur.execute(
                        "SELECT COALESCE(ROUND(AVG(NULLIF(velocidade, 0))::numeric, 1), 0) AS vel_media "
                        "FROM wikidados.posicoes_snapshot WHERE captured_at BETWEEN %s AND %s",
                        (start_val, end_val),
                    )
                vel = cur.fetchone()

                if perfil:
                    cur.execute(
                        "SELECT COALESCE(ROUND(SUM(km_rodado)::numeric, 1), 0) AS km_total "
                        "FROM wikidados.viagens_operacionais WHERE started_at BETWEEN %s AND %s AND perfil_frota = %s",
                        (start_val, end_val, perfil),
                    )
                else:
                    cur.execute(
                        "SELECT COALESCE(ROUND(SUM(km_rodado)::numeric, 1), 0) AS km_total "
                        "FROM wikidados.viagens_operacionais WHERE started_at BETWEEN %s AND %s",
                        (start_val, end_val),
                    )
                km = cur.fetchone()

                if perfil:
                    cur.execute(
                        "SELECT categoria_evento, COUNT(*) AS qtd FROM wikidados.eventos_telemetria "
                        "WHERE occurred_at BETWEEN %s AND %s AND perfil_frota = %s GROUP BY categoria_evento",
                        (start_val, end_val, perfil),
                    )
                else:
                    cur.execute(
                        "SELECT categoria_evento, COUNT(*) AS qtd FROM wikidados.eventos_telemetria "
                        "WHERE occurred_at BETWEEN %s AND %s GROUP BY categoria_evento",
                        (start_val, end_val),
                    )
                ev_rows = cur.fetchall()

                cur.execute(
                    "SELECT COUNT(*) AS qtd FROM wikidados.eventos_telemetria "
                    "WHERE categoria_evento = 'frenagem_brusca' AND perfil_frota = 'aves_vivas' "
                    "AND occurred_at BETWEEN %s AND %s",
                    (start_val, end_val),
                )
                aves_brake = cur.fetchone()

                # Pontos para Heatmap / Pontos de Evento / Exportação KMZ & XLSX
                if metric.startswith("cat:"):
                    cat_name = metric[4:]
                    cur.execute(
                        """
                        SELECT lat, lng, 0.9 AS weight, descricao AS label, placa, velocidade, occurred_at
                        FROM wikidados.eventos_telemetria
                        WHERE occurred_at BETWEEN %s AND %s
                          AND lat IS NOT NULL AND lng IS NOT NULL
                          AND categoria_evento = %s
                          AND (%s = '' OR perfil_frota = %s)
                        ORDER BY occurred_at DESC
                        LIMIT 600
                        """,
                        (start_val, end_val, cat_name, perfil, perfil),
                    )
                elif metric == "brake":
                    eff_perfil = perfil or "aves_vivas"
                    cur.execute(
                        """
                        SELECT lat, lng, 1.0 AS weight, descricao AS label, placa, velocidade, occurred_at
                        FROM wikidados.eventos_telemetria
                        WHERE occurred_at BETWEEN %s AND %s
                          AND lat IS NOT NULL AND lng IS NOT NULL
                          AND categoria_evento = 'frenagem_brusca'
                          AND perfil_frota = %s
                        ORDER BY occurred_at DESC
                        LIMIT 600
                        """,
                        (start_val, end_val, eff_perfil),
                    )
                elif metric == "security":
                    cur.execute(
                        """
                        SELECT lat, lng,
                               CASE WHEN categoria_evento = 'marcha_lenta' THEN 0.35 ELSE 1.0 END AS weight,
                               descricao AS label, placa, velocidade, occurred_at
                        FROM wikidados.eventos_telemetria
                        WHERE occurred_at BETWEEN %s AND %s
                          AND lat IS NOT NULL AND lng IS NOT NULL
                          AND categoria_evento IN ('seguranca', 'excesso_velocidade', 'marcha_lenta')
                          AND (%s = '' OR perfil_frota = %s)
                        ORDER BY occurred_at DESC
                        LIMIT 600
                        """,
                        (start_val, end_val, perfil, perfil),
                    )
                else:
                    cur.execute(
                        """
                        SELECT s.lat, s.lng,
                               LEAST(1.0, POWER(s.velocidade / 90.0, 2)) AS weight,
                               COALESCE(NULLIF(s.cerca_atual_nome, ''), 'Em rota') AS label,
                               s.placa, s.velocidade, s.captured_at AS occurred_at
                        FROM wikidados.posicoes_snapshot s
                        LEFT JOIN wikidados.ativos a ON a.wikidados_id = s.ativo_wikidados_id
                        WHERE s.captured_at BETWEEN %s AND %s
                          AND s.velocidade > 0
                          AND (%s = '' OR COALESCE(a.perfil_frota, 'outros') = %s)
                        ORDER BY s.velocidade DESC, s.captured_at DESC
                        LIMIT 600
                        """,
                        (start_val, end_val, perfil, perfil),
                    )
                heat_rows = cur.fetchall()

        ev_map = {r["categoria_evento"]: int(r["qtd"]) for r in ev_rows}
        map_points = [
            {
                "lat": float(r["lat"]),
                "lng": float(r["lng"]),
                "weight": float(r["weight"]),
                "label": str(r.get("label") or ""),
                "placa": str(r.get("placa") or ""),
                "velocidade": float(r.get("velocidade") or 0.0),
                "occurred_at": r["occurred_at"].isoformat() if r.get("occurred_at") else "",
            }
            for r in heat_rows
        ]
        return {
            "velocidade_media_kmh": float(vel["vel_media"]) if vel else 0.0,
            "km_rodado_7d": float(km["km_total"]) if km else 0.0,
            "frenagem_brusca_aves_24h": int(aves_brake["qtd"]) if aves_brake else 0,
            "eventos_seguranca_24h": ev_map.get("seguranca", 0) + ev_map.get("excesso_velocidade", 0) + ev_map.get("marcha_lenta", 0),
            "eventos_por_categoria_24h": ev_map,
            "heatmap_points": [[p["lat"], p["lng"], p["weight"]] for p in map_points],
            "map_points": map_points,
        }

    def get_rodagem_summary(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        perfil_frota: str = "",
    ) -> dict[str, Any]:
        end_val = end_dt or datetime.now(timezone.utc)
        start_val = start_dt or (end_val - timedelta(days=7))
        perfil = (perfil_frota or "").strip()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COALESCE(ROUND(SUM(km_rodado)::numeric, 1), 0) AS km_total,
                        COUNT(*) AS total_viagens,
                        COALESCE(ROUND(AVG(km_rodado)::numeric, 1), 0) AS media_km_viagem
                    FROM wikidados.viagens_operacionais
                    WHERE started_at BETWEEN %s AND %s
                      AND (%s = '' OR perfil_frota = %s)
                    """,
                    (start_val, end_val, perfil, perfil),
                )
                totais = cur.fetchone() or {"km_total": 0.0, "total_viagens": 0, "media_km_viagem": 0.0}
                cur.execute(
                    """
                    SELECT
                        perfil_frota,
                        COUNT(*) AS qtd_viagens,
                        COALESCE(ROUND(SUM(km_rodado)::numeric, 1), 0) AS km_total,
                        COALESCE(ROUND(AVG(km_rodado)::numeric, 1), 0) AS media_km
                    FROM wikidados.viagens_operacionais
                    WHERE started_at BETWEEN %s AND %s
                      AND (%s = '' OR perfil_frota = %s)
                    GROUP BY perfil_frota
                    ORDER BY km_total DESC
                    """,
                    (start_val, end_val, perfil, perfil),
                )
                por_tipo = cur.fetchall()
                cur.execute(
                    """
                    SELECT
                        ativo_wikidados_id,
                        placa,
                        perfil_frota,
                        COUNT(*) AS qtd_viagens,
                        COALESCE(ROUND(SUM(km_rodado)::numeric, 1), 0) AS km_total,
                        COALESCE(ROUND(AVG(km_rodado)::numeric, 1), 0) AS media_km
                    FROM wikidados.viagens_operacionais
                    WHERE started_at BETWEEN %s AND %s
                      AND (%s = '' OR perfil_frota = %s)
                    GROUP BY ativo_wikidados_id, placa, perfil_frota
                    ORDER BY km_total DESC
                    """,
                    (start_val, end_val, perfil, perfil),
                )
                por_caminhao = cur.fetchall()
        return {
            "totais": {
                "km_total": float(totais["km_total"] or 0.0),
                "total_viagens": int(totais["total_viagens"] or 0),
                "media_km_viagem": float(totais["media_km_viagem"] or 0.0),
            },
            "por_tipo": [
                {
                    "perfil_frota": r["perfil_frota"],
                    "qtd_viagens": int(r["qtd_viagens"]),
                    "km_total": float(r["km_total"] or 0.0),
                    "media_km": float(r["media_km"] or 0.0),
                }
                for r in por_tipo
            ],
            "por_caminhao": [
                {
                    "ativo_wikidados_id": r["ativo_wikidados_id"],
                    "placa": r["placa"],
                    "perfil_frota": r["perfil_frota"],
                    "qtd_viagens": int(r["qtd_viagens"]),
                    "km_total": float(r["km_total"] or 0.0),
                    "media_km": float(r["media_km"] or 0.0),
                }
                for r in por_caminhao
            ],
        }

    def prune_old_records(self) -> dict[str, int]:
        """Pruning diário respeitando o orçamento de 1 GB."""
        rules = [
            ("posicoes_snapshot", "DELETE FROM wikidados.posicoes_snapshot WHERE captured_at < NOW() - INTERVAL '45 days'"),
            ("posicoes_webhook", "DELETE FROM wikidados.posicoes_webhook WHERE received_at < NOW() - INTERVAL '90 days'"),
            ("eventos_telemetria", "DELETE FROM wikidados.eventos_telemetria WHERE occurred_at < NOW() - INTERVAL '180 days'"),
            ("eventos_cerca", "DELETE FROM wikidados.eventos_cerca WHERE entered_at < NOW() - INTERVAL '365 days'"),
            ("viagens_operacionais", "DELETE FROM wikidados.viagens_operacionais WHERE started_at < NOW() - INTERVAL '730 days'"),
            ("entregas_racao", "DELETE FROM wikidados.entregas_racao WHERE created_at < NOW() - INTERVAL '730 days'"),
        ]
        deleted: dict[str, int] = {}
        with self._connect() as conn:
            with conn.cursor() as cur:
                for name, sql in rules:
                    cur.execute(sql)
                    deleted[name] = cur.rowcount
            conn.commit()
        return deleted
