"""API HTTP enxuta (FastAPI) para emissão de Vouchers de Rastreio e recepção de Webhooks."""

from __future__ import annotations

import logging
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Protocol

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from .client import WikiDadosClient, WikiDadosError
from .config import Settings, load_settings
from .logging_config import configure_logging

logger = logging.getLogger("wikidados.api")


class VoucherRepoProtocol(Protocol):
    def ping(self) -> bool: ...
    def upsert_ativos(self, ativos: list[dict[str, Any]]) -> int: ...
    def upsert_cercas(self, cercas: list[dict[str, Any]]) -> int: ...
    def get_ativo_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None: ...
    def get_cerca_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None: ...
    def create_entrega_voucher(self, **kwargs: Any) -> dict[str, Any]: ...
    def record_webhook_position(self, **kwargs: Any) -> bool: ...
    def get_voucher_by_token(self, voucher_token: str) -> dict[str, Any] | None: ...


class CreateVoucherRequest(BaseModel):
    ativo_wikidados_id: str = Field(min_length=1)
    cerca_origem_id: str = Field(min_length=1)
    cerca_destino_id: str = Field(min_length=1)
    data_execucao: date
    observacao: str = ""
    produtor_ref: str | None = None
    ttl_hours: int = Field(default=24, ge=1, le=72)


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


def create_app(
    settings: Settings | None = None,
    client: WikiDadosClient | None = None,
    repo: VoucherRepoProtocol | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    configure_logging(cfg.log_level)
    wd_client = client or WikiDadosClient(cfg)

    if repo is None:  # pragma: no cover - inicialização real em produção
        from .db import PostgresVoucherRepository

        db_repo: VoucherRepoProtocol = PostgresVoucherRepository(cfg.database_url)
    else:
        db_repo = repo

    app = FastAPI(title="WikiDados Agrocenter Voucher API", version="0.2.0")

    @app.get("/health")
    def health() -> dict[str, Any]:
        db_ok = db_repo.ping()
        return {"status": "ok" if db_ok else "degraded", "db": db_ok}

    @app.post("/api/v1/sync")
    def sync_catalogs() -> dict[str, int]:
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
    def create_voucher(body: CreateVoucherRequest) -> dict[str, Any]:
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
            "voucher_token": voucher["voucher_token"],
            "status": voucher["status"],
            "data_execucao": str(voucher["data_execucao"]),
            "origem": voucher.get("origem_nome"),
            "destino": voucher.get("destino_nome"),
            "ultima_posicao": ultima_posicao,
            "expires_at": expires_at.isoformat() if isinstance(expires_at, datetime) else expires_at,
        }

    return app


def get_app() -> FastAPI:  # pragma: no cover - entrypoint uvicorn
    return create_app()
