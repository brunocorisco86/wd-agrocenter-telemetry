"""API HTTP enxuta (FastAPI) para Vouchers, Webhooks, RBAC (3 níveis) e PWA."""

from __future__ import annotations

import asyncio
import base64
import csv
import io
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Protocol

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .auth import create_session_token, has_min_role, hash_password, verify_password, verify_session_token
from .client import WikiDadosClient, WikiDadosError
from .collector import collect_once
from .config import Settings, load_settings
from .exporters import build_kmz, build_xlsx
from .icons import FAVICON_SVG, build_cvale_icon_png
from .logging_config import configure_logging
from .mdm import parse_mtech_bundle_csv, parse_mtech_bundle_xlsx
from .web_pages import render_manifest, render_portal_html, render_pwa_html, render_sw_js

logger = logging.getLogger("wikidados.api")
SESSION_COOKIE = "wd_session"


class VoucherRepoProtocol(Protocol):
    def ping(self) -> bool: ...
    def upsert_ativos(self, ativos: list[dict[str, Any]]) -> int: ...
    def upsert_cercas(self, cercas: list[dict[str, Any]]) -> int: ...
    def get_ativo_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None: ...
    def get_cerca_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None: ...
    def create_entrega_voucher(self, **kwargs: Any) -> dict[str, Any]: ...
    def record_webhook_position(self, **kwargs: Any) -> bool: ...
    def get_voucher_by_token(self, voucher_token: str) -> dict[str, Any] | None: ...
    def link_voucher_to_producer(
        self, *, voucher_token: str, produtor_ref: str | None = None, nucleo: int | None = None, aviarios: list[str] | None = None
    ) -> dict[str, Any] | None: ...
    def list_vouchers(self, limit: int = 50) -> list[dict[str, Any]]: ...
    def delete_voucher(self, voucher_token: str) -> bool: ...
    def clear_all_vouchers(self) -> int: ...
    def list_ativos(self) -> list[dict[str, Any]]: ...
    def list_cercas(self, categoria: str | None = None) -> list[dict[str, Any]]: ...
    def get_user_by_username(self, username: str) -> dict[str, Any] | None: ...
    def create_user(self, *, username: str, password_hash: str, role: str) -> dict[str, Any]: ...
    def list_users(self) -> list[dict[str, Any]]: ...
    def update_user(self, *, user_id: str, role: str | None = None, ativo: bool | None = None) -> dict[str, Any] | None: ...
    def list_ativos_all(self) -> list[dict[str, Any]]: ...
    def update_ativo_profile(self, wikidados_id: str, perfil_frota: str, base_cerca_id: str) -> dict[str, Any] | None: ...
    def bulk_update_ativos_by_garagem(self, garagem: str, perfil_frota: str, base_cerca_id: str) -> int: ...
    def bulk_update_ativos_rows(self, rows: list[tuple[str, str, str]]) -> int: ...
    def upsert_mdm_granjas(self, granjas: list[dict[str, Any]]) -> int: ...
    def upsert_mdm_aviarios(self, aviarios: list[dict[str, Any]]) -> int: ...
    def get_mdm_nucleo_for_cerca(self, nucleo: int) -> dict[str, Any] | None: ...
    def list_mdm_audit(self) -> list[dict[str, Any]]: ...
    def get_latest_fleet_positions(self) -> list[dict[str, Any]]: ...
    def list_trips(
        self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100
    ) -> list[dict[str, Any]]: ...
    def get_trip_with_points(self, trip_uid: str) -> dict[str, Any] | None: ...
    def set_trip_exception(self, trip_id: str, excecao_tipo: str, excecao_nota: str = "") -> dict[str, Any] | None: ...
    def list_feed_deliveries(
        self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100
    ) -> list[dict[str, Any]]: ...
    def get_feed_delivery_with_points(self, delivery_uid: str) -> dict[str, Any] | None: ...
    def list_poi_visits(
        self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100
    ) -> list[dict[str, Any]]: ...
    def search_cerca_visits(
        self, *, start_dt: datetime, end_dt: datetime, query: str = "", placa: str = "", role: str = "", limit: int = 200
    ) -> list[dict[str, Any]]: ...
    def list_factory_queue(self, limit: int = 40) -> dict[str, list[dict[str, Any]]]: ...
    def get_ativo_route(self, ativo_wikidados_id: str, hours: int = 24, limit: int = 300) -> list[dict[str, Any]]: ...
    def list_map_geofences(self) -> list[dict[str, Any]]: ...
    def get_kpis_summary(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> dict[str, Any]: ...
    def get_rodagem_summary(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        perfil_frota: str = "",
    ) -> dict[str, Any]: ...
    def get_setting(self, key: str, default: str = "") -> str: ...
    def set_setting(self, key: str, value: str) -> None: ...


class AdminSettingsRequest(BaseModel):
    min_trip_km: float = Field(ge=0.0, le=500.0)
    default_queue_unit: str = "EXPEDICAO FABRICA 2"


class UpdateAtivoProfileRequest(BaseModel):
    perfil_frota: Literal["racao_frango", "racao_peixe", "aves_vivas", "peixe_vivo", "suinos", "abatedouro", "outros"]
    base_cerca_id: str = ""


class TripExceptionRequest(BaseModel):
    excecao_tipo: Literal["", "pernoite_casa", "reparo"]
    excecao_nota: str = ""


class BulkGaragemRequest(BaseModel):
    garagem: str = Field(min_length=1)
    perfil_frota: Literal["racao_frango", "racao_peixe", "aves_vivas", "peixe_vivo", "suinos", "abatedouro", "outros"]
    base_cerca_id: str = ""


class CsvImportRequest(BaseModel):
    csv_text: str = Field(min_length=1)


class MdmImportRequest(BaseModel):
    csv_text: str | None = None
    xlsx_base64: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["user", "supervisor", "admin"] = "user"


class UpdateUserRequest(BaseModel):
    role: Literal["user", "supervisor", "admin"] | None = None
    ativo: bool | None = None


class CreateVoucherRequest(BaseModel):
    ativo_wikidados_id: str = Field(min_length=1)
    cerca_origem_id: str = Field(min_length=1)
    cerca_destino_id: str = Field(min_length=1)
    data_execucao: date
    observacao: str = ""
    produtor_ref: str | None = None
    aviarios: list[str] = Field(default_factory=list)
    ttl_hours: int = Field(default=24, ge=1, le=24)


class LinkVoucherRequest(BaseModel):
    produtor_ref: str | None = None
    nucleo: int | None = None
    aviarios: list[str] = Field(default_factory=list)


class WikiDadosWebhookPayload(BaseModel):
    placa: str = ""
    marca: str = ""
    modelo: str = ""
    latitude: float
    longitude: float
    motorista: str = ""
    velocidade: float = 0.0


def _build_entrega_payload(
    *,
    descricao: str,
    observacao: str,
    data_execucao: date,
    ativo: dict[str, Any],
    origem: dict[str, Any],
    destino: dict[str, Any],
    webhook_url: str,
) -> dict[str, Any]:
    return {
        "descricao": descricao,
        "observacao": observacao,
        "dataExecucao": data_execucao.isoformat(),
        "ativoId": ativo["wikidados_id"],
        "ativoPlaca": ativo["placa"],
        "ativoDescricao": ativo["descricao"],
        "equipamentoSerial": ativo["equipamento_serial"],
        "pontos": [
            {
                "tipo": "cerca",
                "descricao": origem["nome"],
                "status": "aguardando",
                "cercaId": origem["wikidados_id"],
                "posicao": {"lat": origem["lat_centro"], "lng": origem["lng_centro"]},
            },
            {
                "tipo": "cerca",
                "descricao": destino["nome"],
                "status": "aguardando",
                "cercaId": destino["wikidados_id"],
                "posicao": {"lat": destino["lat_centro"], "lng": destino["lng_centro"]},
                "endpointWebhook": webhook_url,
            },
        ],
    }


def _base_path(request: Request) -> str:
    prefix = request.headers.get("x-forwarded-prefix", "").strip()
    return prefix.rstrip("/")


def create_app(
    settings: Settings | None = None,
    client: WikiDadosClient | None = None,
    repo: VoucherRepoProtocol | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    configure_logging(cfg.log_level)
    wd_client = client or WikiDadosClient(cfg)
    auth_secret = cfg.auth_secret or secrets.token_urlsafe(32)

    if repo is None:  # pragma: no cover - inicialização real em produção
        from .db import PostgresVoucherRepository

        db_repo: VoucherRepoProtocol = PostgresVoucherRepository(cfg.database_url)
        db_repo.init_schema()
        if cfg.admin_bootstrap_password and not db_repo.get_user_by_username("admin"):
            db_repo.create_user(
                username="admin",
                password_hash=hash_password(cfg.admin_bootstrap_password),
                role="admin",
            )
            logger.info("admin_bootstrapped")
    else:
        db_repo = repo

    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # pragma: no cover - background loop em produção
        stop_event = asyncio.Event()
        task: asyncio.Task[None] | None = None

        async def _collector_loop() -> None:
            last_prune = 0.0
            await asyncio.sleep(8)
            while not stop_event.is_set():
                try:
                    await asyncio.to_thread(collect_once, wd_client, db_repo)  # type: ignore[arg-type]
                    now_m = time.monotonic()
                    if now_m - last_prune >= 86400:
                        deleted = await asyncio.to_thread(db_repo.prune_old_records)  # type: ignore[attr-defined]
                        logger.info("daily_prune_done", extra={"deleted": deleted})
                        last_prune = now_m
                except Exception as exc:
                    logger.error("collector_loop_error", extra={"error": str(exc)})
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=300.0)
                except asyncio.TimeoutError:
                    continue

        if repo is None:
            task = asyncio.create_task(_collector_loop())
        try:
            yield
        finally:
            stop_event.set()
            if task:
                task.cancel()

    app = FastAPI(title="WikiDados Agrocenter Voucher & Telemetry API", version="0.4.0", lifespan=lifespan)

    def _current_user(request: Request) -> dict[str, Any]:
        token = request.cookies.get(SESSION_COOKIE, "")
        if not token:
            auth_hdr = request.headers.get("authorization", "")
            if auth_hdr.lower().startswith("bearer "):
                token = auth_hdr[7:].strip()
        payload = verify_session_token(token, auth_secret)
        if not payload:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticação necessária")
        return payload

    def _require_role(request: Request, min_role: Literal["user", "supervisor", "admin"]) -> dict[str, Any]:
        user = _current_user(request)
        if not has_min_role(user["role"], min_role):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requer nível {min_role}")
        return user

    # --- Rotas Públicas & PWA (Fase 3) ---

    @app.get("/health")
    def health() -> dict[str, Any]:
        db_ok = db_repo.ping()
        return {"status": "ok" if db_ok else "degraded", "db": db_ok}

    @app.get("/", response_class=HTMLResponse)
    def portal_page(request: Request) -> HTMLResponse:
        return HTMLResponse(render_portal_html(_base_path(request)))

    @app.get("/r/{voucher_token}", response_class=HTMLResponse)
    def pwa_tracking_page(voucher_token: str, request: Request) -> HTMLResponse:
        return HTMLResponse(render_pwa_html(_base_path(request), voucher_token))

    @app.get("/manifest.json")
    def pwa_manifest(request: Request) -> JSONResponse:
        return JSONResponse(render_manifest(_base_path(request)))

    @app.get("/sw.js", response_class=PlainTextResponse)
    def pwa_service_worker() -> PlainTextResponse:
        return PlainTextResponse(render_sw_js(), media_type="application/javascript")

    @app.get("/favicon.svg")
    def favicon_svg() -> Response:
        return Response(content=FAVICON_SVG, media_type="image/svg+xml")

    @app.get("/icon-192.png")
    def icon_192() -> Response:
        return Response(content=build_cvale_icon_png(192), media_type="image/png")

    @app.get("/icon-512.png")
    def icon_512() -> Response:
        return Response(content=build_cvale_icon_png(512), media_type="image/png")

    # --- Autenticação & Usuários (RBAC 3 níveis) ---

    @app.post("/api/v1/auth/login")
    def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
        user = db_repo.get_user_by_username(body.username.strip())
        if not user or not user.get("ativo", True) or not verify_password(body.password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário ou senha inválidos")

        token = create_session_token(
            user_id=str(user["id"]),
            username=user["username"],
            role=user["role"],
            secret=auth_secret,
        )
        is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(
            key=SESSION_COOKIE,
            value=token,
            httponly=True,
            samesite="lax",
            secure=is_https,
            max_age=86400,
        )
        return {"username": user["username"], "role": user["role"]}

    @app.post("/api/v1/auth/logout")
    def logout(response: Response) -> dict[str, str]:
        response.delete_cookie(SESSION_COOKIE)
        return {"status": "logged_out"}

    @app.get("/api/v1/auth/me")
    def auth_me(request: Request) -> dict[str, Any]:
        user = _current_user(request)
        return {"username": user["usr"], "role": user["role"]}

    @app.get("/api/v1/users")
    def list_users(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "admin")
        return db_repo.list_users()

    @app.post("/api/v1/users", status_code=status.HTTP_201_CREATED)
    def create_user(body: CreateUserRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "admin")
        username = body.username.strip()
        if db_repo.get_user_by_username(username):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Usuário já existe")
        return db_repo.create_user(
            username=username,
            password_hash=hash_password(body.password),
            role=body.role,
        )

    @app.patch("/api/v1/users/{user_id}")
    def update_user(user_id: str, body: UpdateUserRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "admin")
        updated = db_repo.update_user(user_id=user_id, role=body.role, ativo=body.ativo)
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado")
        return updated

    @app.get("/api/v1/admin/settings")
    def get_admin_settings(request: Request) -> dict[str, Any]:
        _require_role(request, "admin")
        try:
            val = float(db_repo.get_setting("min_trip_km", "2.0"))
        except (TypeError, ValueError):
            val = 2.0
        queue_unit = db_repo.get_setting("default_queue_unit", "EXPEDICAO FABRICA 2")
        return {"min_trip_km": val, "default_queue_unit": queue_unit}

    @app.patch("/api/v1/admin/settings")
    def update_admin_settings(body: AdminSettingsRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "admin")
        db_repo.set_setting("min_trip_km", str(body.min_trip_km))
        queue_unit = (body.default_queue_unit or "").strip() or "EXPEDICAO FABRICA 2"
        db_repo.set_setting("default_queue_unit", queue_unit)
        return {"min_trip_km": body.min_trip_km, "default_queue_unit": queue_unit}

    # --- Operação Protegida (user / supervisor) ---

    @app.get("/api/v1/catalogs")
    def get_catalogs(request: Request) -> dict[str, Any]:
        _require_role(request, "user")
        return {"ativos": db_repo.list_ativos(), "cercas": db_repo.list_cercas()}

    @app.get("/api/v1/ativos/all")
    def list_ativos_all(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.list_ativos_all()

    @app.patch("/api/v1/ativos/{wikidados_id}")
    def update_ativo_profile(wikidados_id: str, body: UpdateAtivoProfileRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        updated = db_repo.update_ativo_profile(wikidados_id, body.perfil_frota, body.base_cerca_id)
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ativo não encontrado")
        return updated

    @app.get("/api/v1/fleet/positions")
    def get_fleet_positions(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.get_latest_fleet_positions()

    @app.get("/api/v1/trips")
    def get_trips(request: Request, preset: str = "7d", start: str = "", end: str = "") -> list[dict[str, Any]]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.list_trips(start_dt=start_dt, end_dt=end_dt)

    @app.get("/api/v1/trips/export.xlsx")
    def export_trips_xlsx(request: Request, preset: str = "7d", start: str = "", end: str = "") -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        rows_db = db_repo.list_trips(start_dt=start_dt, end_dt=end_dt, limit=500)
        rows = [
            [
                str(r.get("trip_uid") or r.get("id") or ""),
                r.get("placa", ""),
                r.get("perfil_frota", ""),
                r.get("tipo_viagem", ""),
                r.get("origem_nome", ""),
                r.get("destino_nome", ""),
                r["started_at"].isoformat() if r.get("started_at") else "",
                r["ended_at"].isoformat() if r.get("ended_at") else "",
                r.get("km_rodado", 0),
                r.get("status", ""),
                r.get("excecao_tipo", ""),
            ]
            for r in rows_db
        ]
        xlsx_bytes = build_xlsx(
            ["UID Viagem", "Placa", "Perfil", "Tipo", "Origem", "Destino", "Início", "Fim", "Km", "Status", "Exceção"],
            rows,
            sheet_name="Viagens",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=viagens_cvale.xlsx"},
        )

    @app.get("/api/v1/trips/{trip_uid}")
    def get_trip_detail(trip_uid: str, request: Request) -> dict[str, Any]:
        _require_role(request, "user")
        trip = db_repo.get_trip_with_points(trip_uid)
        if not trip:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        return trip

    @app.get("/api/v1/trips/{trip_uid}/export.kmz")
    def export_trip_kmz(trip_uid: str, request: Request) -> Response:
        _require_role(request, "user")
        trip = db_repo.get_trip_with_points(trip_uid)
        if not trip:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        pts = [
            {
                "lat": p["lat"],
                "lng": p["lng"],
                "placa": trip.get("placa", ""),
                "uid": str(trip.get("trip_uid") or trip_uid),
                "associado_nome": p.get("associado_nome", ""),
                "extensionista": p.get("extensionista", ""),
                "label": p.get("cerca_atual_nome") or "Em rota",
                "velocidade": p.get("velocidade", 0),
                "occurred_at": p.get("data_hora_gps", ""),
            }
            for p in (trip.get("points") or [])
        ]
        return Response(
            content=build_kmz(pts, title=f"Viagem {trip.get('placa', '')} ({trip_uid[:8]})", as_line=True),
            media_type="application/vnd.google-earth.kmz",
            headers={"Content-Disposition": f"attachment; filename=viagem_{trip_uid[:8]}.kmz"},
        )

    @app.get("/api/v1/trips/{trip_uid}/export.xlsx")
    def export_trip_xlsx(trip_uid: str, request: Request) -> Response:
        _require_role(request, "user")
        trip = db_repo.get_trip_with_points(trip_uid)
        if not trip:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        rows = [
            [
                str(trip.get("trip_uid") or ""),
                trip.get("placa", ""),
                p.get("data_hora_gps", ""),
                p.get("velocidade", 0),
                p.get("cerca_atual_nome", ""),
                p.get("lat", ""),
                p.get("lng", ""),
            ]
            for p in (trip.get("points") or [])
        ]
        xlsx_bytes = build_xlsx(
            ["UID Viagem", "Placa", "Data/Hora GPS", "Velocidade (km/h)", "Cerca", "Lat", "Lng"],
            rows,
            sheet_name="Rota Viagem",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=viagem_{trip_uid[:8]}.xlsx"},
        )

    @app.patch("/api/v1/trips/{trip_id}/exception")
    def update_trip_exception(trip_id: str, body: TripExceptionRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        updated = db_repo.set_trip_exception(trip_id, body.excecao_tipo, body.excecao_nota)
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Viagem não encontrada")
        return updated

    @app.get("/api/v1/feed-deliveries")
    def get_feed_deliveries(request: Request, preset: str = "7d", start: str = "", end: str = "") -> list[dict[str, Any]]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.list_feed_deliveries(start_dt=start_dt, end_dt=end_dt)

    @app.get("/api/v1/feed-deliveries/export.xlsx")
    def export_feed_deliveries_xlsx(request: Request, preset: str = "7d", start: str = "", end: str = "") -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        rows_db = db_repo.list_feed_deliveries(start_dt=start_dt, end_dt=end_dt, limit=500)
        rows = [
            [
                str(r.get("delivery_uid") or r.get("id") or ""),
                r.get("associado_nome", ""),
                r.get("nucleo", ""),
                r.get("municipio", ""),
                r.get("qtd_aviarios", 0),
                r.get("area_total", 0),
                r.get("capacidade_cabecas", 0),
                r.get("extensionista", ""),
                r.get("placa", ""),
                r.get("origem_nome", ""),
                r.get("permanencia_min", 0),
                r["chegada_at"].isoformat() if r.get("chegada_at") else "",
                r["saida_at"].isoformat() if r.get("saida_at") else "",
            ]
            for r in rows_db
        ]
        xlsx_bytes = build_xlsx(
            [
                "UID Entrega", "Associado", "Núcleo", "Município", "Aviários", "Área (m²)",
                "Capacidade", "Extensionista", "Placa", "Origem", "Permanência (min)", "Chegada", "Saída",
            ],
            rows,
            sheet_name="Entregas Ração",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=entregas_racao.xlsx"},
        )

    @app.get("/api/v1/feed-deliveries/{delivery_uid}")
    def get_feed_delivery_detail(delivery_uid: str, request: Request) -> dict[str, Any]:
        _require_role(request, "user")
        item = db_repo.get_feed_delivery_with_points(delivery_uid)
        if not item:
            raise HTTPException(status_code=404, detail="Entrega não encontrada")
        return item

    @app.get("/api/v1/feed-deliveries/{delivery_uid}/export.kmz")
    def export_feed_delivery_kmz(delivery_uid: str, request: Request) -> Response:
        _require_role(request, "user")
        item = db_repo.get_feed_delivery_with_points(delivery_uid)
        if not item:
            raise HTTPException(status_code=404, detail="Entrega não encontrada")
        pts = [
            {
                "lat": p["lat"],
                "lng": p["lng"],
                "placa": item.get("placa", ""),
                "uid": str(item.get("delivery_uid") or delivery_uid),
                "associado_nome": p.get("associado_nome") or (item.get("associado_nome", "") if p.get("cerca_atual_role") == "granja" else ""),
                "extensionista": p.get("extensionista") or (item.get("extensionista", "") if p.get("cerca_atual_role") == "granja" else ""),
                "label": p.get("cerca_atual_nome") or item.get("granja_nome", ""),
                "velocidade": p.get("velocidade", 0),
                "occurred_at": p.get("data_hora_gps", ""),
            }
            for p in (item.get("points") or [])
        ]
        return Response(
            content=build_kmz(pts, title=f"Entrega {item.get('associado_nome', '')} N{item.get('nucleo', '')}", as_line=True),
            media_type="application/vnd.google-earth.kmz",
            headers={"Content-Disposition": f"attachment; filename=entrega_{delivery_uid[:8]}.kmz"},
        )

    @app.get("/api/v1/feed-deliveries/{delivery_uid}/export.xlsx")
    def export_feed_delivery_xlsx(delivery_uid: str, request: Request) -> Response:
        _require_role(request, "user")
        item = db_repo.get_feed_delivery_with_points(delivery_uid)
        if not item:
            raise HTTPException(status_code=404, detail="Entrega não encontrada")
        rows = [
            [
                str(item.get("delivery_uid") or ""),
                item.get("associado_nome", ""),
                item.get("nucleo", ""),
                item.get("placa", ""),
                p.get("data_hora_gps", ""),
                p.get("velocidade", 0),
                p.get("cerca_atual_nome", ""),
                p.get("lat", ""),
                p.get("lng", ""),
            ]
            for p in (item.get("points") or [])
        ]
        xlsx_bytes = build_xlsx(
            ["UID Entrega", "Associado", "Núcleo", "Placa", "Data/Hora GPS", "Velocidade", "Cerca", "Lat", "Lng"],
            rows,
            sheet_name="Rota Entrega",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=entrega_{delivery_uid[:8]}.xlsx"},
        )

    @app.get("/api/v1/poi-visits")
    def get_poi_visits(request: Request, preset: str = "7d", start: str = "", end: str = "") -> list[dict[str, Any]]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.list_poi_visits(start_dt=start_dt, end_dt=end_dt)

    @app.get("/api/v1/poi-visits/export.xlsx")
    def export_poi_visits_xlsx(request: Request, preset: str = "7d", start: str = "", end: str = "") -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        rows_db = db_repo.list_poi_visits(start_dt=start_dt, end_dt=end_dt, limit=500)
        rows = [
            [
                r.get("cerca_categoria", ""),
                r.get("cerca_nome", ""),
                r.get("placa", ""),
                r["entered_at"].isoformat() if r.get("entered_at") else "",
                r["exited_at"].isoformat() if r.get("exited_at") else "",
                r.get("permanencia_min", ""),
            ]
            for r in rows_db
        ]
        xlsx_bytes = build_xlsx(
            ["Tipo Estabelecimento", "POI", "Placa", "Entrada", "Saída", "Permanência (min)"],
            rows,
            sheet_name="Visitas POI",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=visitas_poi.xlsx"},
        )

    @app.get("/api/v1/fleet/positions.kmz")
    def export_fleet_kmz(request: Request) -> Response:
        _require_role(request, "user")
        pts = [
            {
                "lat": p["lat"],
                "lng": p["lng"],
                "placa": p.get("placa", ""),
                "associado_nome": p.get("associado_nome", ""),
                "extensionista": p.get("extensionista", ""),
                "label": f"{p.get('perfil_frota', '')} | {p.get('cerca_atual_nome') or 'Em rota'}",
                "velocidade": p.get("velocidade", 0),
                "occurred_at": p.get("data_hora_gps", ""),
            }
            for p in db_repo.get_latest_fleet_positions()
        ]
        return Response(
            content=build_kmz(pts, title="C.Vale Frota Atual"),
            media_type="application/vnd.google-earth.kmz",
            headers={"Content-Disposition": "attachment; filename=frota_atual.kmz"},
        )

    @app.get("/api/v1/ativos/{wikidados_id}/route.kmz")
    def export_ativo_route_kmz(wikidados_id: str, request: Request, hours: int = 24) -> Response:
        _require_role(request, "user")
        pts = [
            {
                "lat": p["lat"],
                "lng": p["lng"],
                "placa": wikidados_id,
                "associado_nome": p.get("associado_nome", ""),
                "extensionista": p.get("extensionista", ""),
                "label": p.get("cerca_atual_nome") or "Em rota",
                "velocidade": p.get("velocidade", 0),
                "occurred_at": p.get("data_hora_gps", ""),
            }
            for p in db_repo.get_ativo_route(wikidados_id, hours=max(1, min(hours, 168)))
        ]
        return Response(
            content=build_kmz(pts, title=f"Rota {wikidados_id}", as_line=True),
            media_type="application/vnd.google-earth.kmz",
            headers={"Content-Disposition": f"attachment; filename=rota_{wikidados_id[:8]}.kmz"},
        )

    @app.get("/api/v1/factory-queue")
    def get_factory_queue(request: Request) -> dict[str, Any]:
        _require_role(request, "user")
        data = db_repo.list_factory_queue()
        return {
            **data,
            "default_queue_unit": db_repo.get_setting("default_queue_unit", "EXPEDICAO FABRICA 2"),
        }

    @app.get("/api/v1/audit/visits")
    def search_audit_visits(
        request: Request,
        preset: str = "7d",
        start: str = "",
        end: str = "",
        q: str = "",
        placa: str = "",
        role: str = "",
    ) -> list[dict[str, Any]]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.search_cerca_visits(start_dt=start_dt, end_dt=end_dt, query=q, placa=placa, role=role)

    @app.get("/api/v1/audit/visits/export.xlsx")
    def export_audit_visits_xlsx(
        request: Request,
        preset: str = "7d",
        start: str = "",
        end: str = "",
        q: str = "",
        placa: str = "",
        role: str = "",
    ) -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        rows_db = db_repo.search_cerca_visits(
            start_dt=start_dt, end_dt=end_dt, query=q, placa=placa, role=role, limit=500
        )
        rows = [
            [
                r.get("placa", ""),
                r.get("cerca_nome", ""),
                r.get("cerca_categoria", ""),
                r.get("cerca_role", ""),
                r["entered_at"].isoformat() if r.get("entered_at") else "",
                r["exited_at"].isoformat() if r.get("exited_at") else "Ainda no local",
                r.get("permanencia_min", ""),
            ]
            for r in rows_db
        ]
        xlsx_bytes = build_xlsx(
            ["Placa", "Ponto / Granja", "Categoria", "Papel", "Entrada", "Saída", "Permanência (min)"],
            rows,
            sheet_name="Auditoria Visitas",
        )
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=auditoria_visitas.xlsx"},
        )

    def _resolve_kpi_window(preset: str, start: str, end: str) -> tuple[datetime, datetime]:
        now = datetime.now(timezone.utc)
        if start and end:
            return (
                datetime.fromisoformat(start).replace(tzinfo=timezone.utc),
                datetime.fromisoformat(end).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc),
            )
        if preset == "today":
            return (now.replace(hour=0, minute=0, second=0, microsecond=0), now)
        if preset == "7d":
            return (now - timedelta(days=7), now)
        if preset == "30d":
            return (now - timedelta(days=30), now)
        return (now - timedelta(hours=24), now)

    @app.get("/api/v1/rodagem")
    def get_rodagem(
        request: Request,
        preset: str = "7d",
        start: str = "",
        end: str = "",
        perfil_frota: str = "",
    ) -> dict[str, Any]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.get_rodagem_summary(start_dt=start_dt, end_dt=end_dt, perfil_frota=perfil_frota)

    @app.get("/api/v1/kpis")
    def get_kpis(
        request: Request,
        preset: str = "24h",
        start: str = "",
        end: str = "",
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> dict[str, Any]:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        return db_repo.get_kpis_summary(start_dt=start_dt, end_dt=end_dt, perfil_frota=perfil_frota, metric=metric)

    @app.get("/api/v1/kpis/export.kmz")
    def export_kpis_kmz(
        request: Request,
        preset: str = "24h",
        start: str = "",
        end: str = "",
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        data = db_repo.get_kpis_summary(start_dt=start_dt, end_dt=end_dt, perfil_frota=perfil_frota, metric=metric)
        kmz_bytes = build_kmz(data.get("map_points", []), title=f"C.Vale KPIs ({metric})")
        return Response(
            content=kmz_bytes,
            media_type="application/vnd.google-earth.kmz",
            headers={"Content-Disposition": f"attachment; filename=kpis_{metric.replace(':', '_')}.kmz"},
        )

    @app.get("/api/v1/kpis/export.xlsx")
    def export_kpis_xlsx(
        request: Request,
        preset: str = "24h",
        start: str = "",
        end: str = "",
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> Response:
        _require_role(request, "user")
        start_dt, end_dt = _resolve_kpi_window(preset, start, end)
        data = db_repo.get_kpis_summary(start_dt=start_dt, end_dt=end_dt, perfil_frota=perfil_frota, metric=metric)
        rows = [
            [p.get("placa", ""), p.get("label", ""), p.get("velocidade", 0), p.get("lat", ""), p.get("lng", ""), p.get("occurred_at", "")]
            for p in data.get("map_points", [])
        ]
        xlsx_bytes = build_xlsx(["Placa", "Evento/Cerca", "Velocidade (km/h)", "Lat", "Lng", "Data/Hora"], rows, sheet_name="KPIs")
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=kpis_{metric.replace(':', '_')}.xlsx"},
        )

    @app.get("/api/v1/map/geofences")
    def get_map_geofences(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.list_map_geofences()

    @app.get("/api/v1/ativos/{wikidados_id}/route")
    def get_ativo_route(wikidados_id: str, request: Request, hours: int = 24) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.get_ativo_route(wikidados_id, hours=max(1, min(hours, 168)))

    @app.post("/api/v1/collector/run")
    def trigger_collector(request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        return collect_once(wd_client, db_repo)  # type: ignore[arg-type]

    @app.post("/api/v1/ativos/bulk-garagem")
    def bulk_garagem(body: BulkGaragemRequest, request: Request) -> dict[str, int]:
        _require_role(request, "supervisor")
        updated = db_repo.bulk_update_ativos_by_garagem(body.garagem, body.perfil_frota, body.base_cerca_id)
        return {"atualizados": updated}

    @app.get("/api/v1/ativos/export.csv")
    def export_ativos_csv(request: Request) -> PlainTextResponse:
        _require_role(request, "user")
        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["wikidados_id", "placa", "descricao", "garagem", "perfil_frota", "base_cerca_id"])
        for a in db_repo.list_ativos_all():
            writer.writerow([
                a.get("wikidados_id", ""),
                a.get("placa", ""),
                a.get("descricao", ""),
                a.get("garagem", ""),
                a.get("perfil_frota", "outros"),
                a.get("base_cerca_id", ""),
            ])
        return PlainTextResponse(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=frota_cvale.csv"},
        )

    @app.post("/api/v1/ativos/import.csv")
    def import_ativos_csv(body: CsvImportRequest, request: Request) -> dict[str, int]:
        _require_role(request, "supervisor")
        raw = body.csv_text.lstrip("\ufeff").strip()
        if not raw:
            raise HTTPException(status_code=400, detail="CSV vazio")
        sample = raw.splitlines()[0]
        delim = ";" if ";" in sample else ","
        reader = csv.DictReader(io.StringIO(raw), delimiter=delim)
        valid_profiles = {"racao_frango", "racao_peixe", "aves_vivas", "peixe_vivo", "suinos", "abatedouro", "outros"}
        rows: list[tuple[str, str, str]] = []
        for row in reader:
            wid = (row.get("wikidados_id") or "").strip()
            perfil = (row.get("perfil_frota") or "outros").strip()
            base = (row.get("base_cerca_id") or "").strip()
            if wid and perfil in valid_profiles:
                rows.append((perfil, base, wid))
        updated = db_repo.bulk_update_ativos_rows(rows)
        return {"atualizados": updated}

    @app.get("/api/v1/mdm/granjas")
    def get_mdm_audit(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.list_mdm_audit()

    @app.post("/api/v1/mdm/granjas/import")
    def import_mdm_granjas(body: MdmImportRequest, request: Request) -> dict[str, int]:
        _require_role(request, "supervisor")
        if body.xlsx_base64:
            bundle = parse_mtech_bundle_xlsx(base64.b64decode(body.xlsx_base64))
        elif body.csv_text:
            bundle = parse_mtech_bundle_csv(body.csv_text)
        else:
            raise HTTPException(status_code=400, detail="Envie csv_text ou xlsx_base64")
        saved = db_repo.upsert_mdm_granjas(bundle["granjas"])
        saved_av = db_repo.upsert_mdm_aviarios(bundle["aviarios"])
        return {"importados": saved, "aviarios_importados": saved_av}

    @app.post("/api/v1/mdm/granjas/{nucleo}/criar-cerca", status_code=status.HTTP_201_CREATED)
    def create_mdm_geofence(nucleo: int, request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        rec = db_repo.get_mdm_nucleo_for_cerca(nucleo)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Núcleo não encontrado no MDM")
        if rec.get("cerca_id"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Geocerca N{nucleo} já cadastrada")
        if rec.get("lat") is None or rec.get("lng") is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Núcleo sem coordenadas no MTech")

        descricao = f"N{nucleo}"
        observacao = str(rec.get("nome") or "").strip()
        payload = {
            "descricao": descricao,
            "categoria": "AVICULTURA",
            "idCategoria": "f51901ee-8f77-4c6a-a8c4-d3b796616338",
            "observacao": observacao,
            "cor": "rgb(220,20,60)",
            "geoPosicao": {
                "tipo": "circle",
                "coordinates": {"lat": float(rec["lat"]), "lng": float(rec["lng"])},
                "radius": 200,
            },
        }
        try:
            wd_resp = wd_client.criar_cerca(payload) or {}
        except WikiDadosError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao criar geocerca na WikiDados (HTTP {exc.status_code})",
            ) from exc

        created_item = wd_resp.get("payload") if isinstance(wd_resp, dict) else None
        if isinstance(created_item, dict) and created_item.get("_id"):
            db_repo.upsert_cercas([created_item])
        else:
            cercas_resp = wd_client.listar_cercas() or {}
            cercas = cercas_resp.get("payload", []) if isinstance(cercas_resp, dict) else []
            if cercas:
                db_repo.upsert_cercas(cercas)

        logger.info("mdm_geofence_created", extra={"nucleo": nucleo, "descricao": descricao})
        return {"status": "created", "descricao": descricao, "observacao": observacao, "radius": 200}

    @app.get("/api/v1/vouchers")
    def list_vouchers(request: Request) -> list[dict[str, Any]]:
        _require_role(request, "user")
        return db_repo.list_vouchers()

    @app.delete("/api/v1/vouchers/{voucher_token}")
    def delete_voucher(voucher_token: str, request: Request) -> dict[str, str]:
        _require_role(request, "supervisor")
        if not db_repo.delete_voucher(voucher_token):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voucher não encontrado")
        return {"status": "deleted"}

    @app.delete("/api/v1/vouchers")
    def clear_vouchers(request: Request) -> dict[str, int]:
        _require_role(request, "supervisor")
        return {"deleted": db_repo.clear_all_vouchers()}

    @app.post("/api/v1/sync")
    def sync_catalogs(request: Request) -> dict[str, int]:
        _require_role(request, "supervisor")
        ativos_resp = wd_client.listar_ativos_resumo() or {}
        time.sleep(1.0)
        cercas_resp = wd_client.listar_cercas() or {}

        ativos = ativos_resp.get("payload", []) if isinstance(ativos_resp, dict) else []
        cercas = cercas_resp.get("payload", []) if isinstance(cercas_resp, dict) else []

        ativos_count = db_repo.upsert_ativos(ativos)
        cercas_count = db_repo.upsert_cercas(cercas)
        logger.info("catalogs_synced", extra={"ativos": ativos_count, "cercas": cercas_count})
        return {"ativos_sincronizados": ativos_count, "cercas_sincronizadas": cercas_count}

    @app.post("/api/v1/vouchers", status_code=status.HTTP_201_CREATED)
    def create_voucher(body: CreateVoucherRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        if not cfg.webhook_public_base_url:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="WEBHOOK_PUBLIC_BASE_URL não configurada",
            )

        ativo = db_repo.get_ativo_by_wikidados_id(body.ativo_wikidados_id)
        if not ativo:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ativo não encontrado; execute /api/v1/sync")
        if not ativo.get("equipamento_serial"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Ativo sem equipamento_serial cadastrado",
            )

        origem = db_repo.get_cerca_by_wikidados_id(body.cerca_origem_id)
        destino = db_repo.get_cerca_by_wikidados_id(body.cerca_destino_id)
        if not origem or not destino:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cerca origem ou destino não encontrada")
        if origem.get("lat_centro") is None or destino.get("lat_centro") is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cerca sem coordenadas centrais resolvidas",
            )

        voucher_token = secrets.token_urlsafe(16)
        descricao = f"AGRO-{body.data_execucao.isoformat()}-{ativo['placa'] or ativo['wikidados_id']}-{voucher_token[:6]}"
        webhook_url = f"{cfg.webhook_public_base_url}/webhooks/wikidados/{voucher_token}"

        entrega_payload = _build_entrega_payload(
            descricao=descricao,
            observacao=body.observacao,
            data_execucao=body.data_execucao,
            ativo=ativo,
            origem=origem,
            destino=destino,
            webhook_url=webhook_url,
        )

        try:
            wd_resp = wd_client.criar_entrega_sequenciada(entrega_payload) or {}
        except WikiDadosError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao registrar entrega na WikiDados (HTTP {exc.status_code})",
            ) from exc

        wd_payload = wd_resp.get("payload") if isinstance(wd_resp, dict) else None
        wikidados_entrega_id = (
            (wd_payload.get("_id") if isinstance(wd_payload, dict) else None)
            or (wd_resp.get("_id") if isinstance(wd_resp, dict) else None)
        )
        expires_at = datetime.now(timezone.utc) + timedelta(hours=body.ttl_hours)

        db_repo.create_entrega_voucher(
            voucher_token=voucher_token,
            wikidados_entrega_id=wikidados_entrega_id,
            descricao=descricao,
            data_execucao=body.data_execucao,
            ativo_id=str(ativo["id"]),
            cerca_origem_id=str(origem["id"]),
            cerca_destino_id=str(destino["id"]),
            produtor_ref=body.produtor_ref,
            aviarios=body.aviarios,
            expires_at=expires_at,
        )

        tracking_url = f"{cfg.webhook_public_base_url}/r/{voucher_token}"
        logger.info("voucher_created", extra={"descricao": descricao, "wikidados_entrega_id": wikidados_entrega_id})
        return {
            "voucher_token": voucher_token,
            "tracking_url": tracking_url,
            "wikidados_entrega_id": wikidados_entrega_id,
            "descricao": descricao,
            "status": "aguardando",
            "expires_at": expires_at.isoformat(),
        }

    @app.patch("/api/v1/vouchers/{voucher_token}/vincular")
    def link_voucher(voucher_token: str, body: LinkVoucherRequest, request: Request) -> dict[str, Any]:
        _require_role(request, "supervisor")
        updated = db_repo.link_voucher_to_producer(
            voucher_token=voucher_token,
            produtor_ref=body.produtor_ref,
            nucleo=body.nucleo,
            aviarios=body.aviarios,
        )
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voucher não encontrado")
        return updated

    # --- Webhook & Consulta Pública do Produtor (via voucher_token) ---

    @app.post("/webhooks/wikidados/{voucher_token}")
    def receive_webhook(voucher_token: str, payload: WikiDadosWebhookPayload) -> dict[str, str]:
        accepted = db_repo.record_webhook_position(
            voucher_token=voucher_token,
            placa=payload.placa,
            lat=payload.latitude,
            lng=payload.longitude,
            velocidade=payload.velocidade,
            motorista=payload.motorista,
        )
        if not accepted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voucher desconhecido")
        return {"status": "received"}

    @app.get("/api/v1/vouchers/{voucher_token}")
    def get_voucher(voucher_token: str) -> dict[str, Any]:
        voucher = db_repo.get_voucher_by_token(voucher_token)
        if not voucher:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voucher não encontrado")

        expires_at = voucher.get("expires_at")
        if isinstance(expires_at, datetime) and expires_at <= datetime.now(timezone.utc):
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="Voucher expirado")
        if voucher.get("status") == "expirado":
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="Voucher expirado")

        ultima_posicao = None
        if voucher.get("ultima_lat") is not None and voucher.get("ultima_lng") is not None:
            ultima_posicao = {
                "lat": voucher["ultima_lat"],
                "lng": voucher["ultima_lng"],
                "velocidade": voucher.get("ultima_velocidade", 0.0),
                "motorista": voucher.get("ultimo_motorista", ""),
                "recebida_em": voucher["ultima_posicao_em"].isoformat() if voucher.get("ultima_posicao_em") else None,
            }

        return {
            "voucher_uid": str(voucher.get("id") or voucher.get("voucher_uid") or ""),
            "voucher_token": voucher["voucher_token"],
            "status": voucher["status"],
            "placa": voucher.get("ativo_placa") or "",
            "data_execucao": str(voucher["data_execucao"]),
            "origem": voucher.get("origem_nome"),
            "destino": voucher.get("destino_nome"),
            "nucleo": voucher.get("nucleo"),
            "nucleos": voucher.get("nucleos") or [],
            "aviarios": voucher.get("aviarios") or [],
            "destinatarios": voucher.get("destinatarios") or [],
            "responsavel": voucher.get("mtech_nome") or voucher.get("produtor_ref") or "",
            "extensionista": voucher.get("extensionista") or "",
            "produtor_ref": voucher.get("produtor_ref"),
            "ultima_posicao": ultima_posicao,
            "route_points": [
                {"lat": p["lat"], "lng": p["lng"], "velocidade": p.get("velocidade", 0.0)}
                for p in (voucher.get("route_points") or [])
            ],
            "expires_at": expires_at.isoformat() if isinstance(expires_at, datetime) else expires_at,
        }

    return app


def get_app() -> FastAPI:  # pragma: no cover - entrypoint uvicorn
    return create_app()
