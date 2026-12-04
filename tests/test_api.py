from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient

from wikidados.api import create_app
from wikidados.config import Settings


class FakeWikiDadosClient:
    def __init__(self) -> None:
        self.created_deliveries: list[dict[str, Any]] = []

    def listar_ativos_resumo(self) -> dict[str, Any]:
        return {
            "payload": [
                {
                    "_id": "ativo-1",
                    "placa": "ABC1D23",
                    "descricao": "CAMINHAO RACAO 01",
                    "categoria": {"_id": "cat1", "descricao": "VEÍCULO"},
                    "situacao": {"_id": "sit1", "descricao": "DISPONÍVEL"},
                    "seriais": ["862524060788953"],
                }
            ]
        }

    def listar_cercas(self) -> dict[str, Any]:
        return {
            "payload": [
                {
                    "_id": "cerca-fabrica",
                    "descricao": "FABRICA RACAO PALOTINA",
                    "categoria": "FABRICAS DE RAÇÃO",
                    "geoPosicao": {"tipo": "circle", "coordinates": {"lat": -24.28, "lng": -53.84}, "radius": 200},
                },
                {
                    "_id": "cerca-granja",
                    "descricao": "GRANJA TESTE 01",
                    "categoria": "AVICULTURA",
                    "geoPosicao": {"tipo": "circle", "coordinates": {"lat": -24.35, "lng": -53.90}, "radius": 150},
                },
            ]
        }

    def criar_entrega_sequenciada(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created_deliveries.append(payload)
        return {"status": 200, "payload": {"_id": "wd-entrega-999"}}


class FakeVoucherRepo:
    def __init__(self) -> None:
        self.ativos: dict[str, dict[str, Any]] = {}
        self.cercas: dict[str, dict[str, Any]] = {}
        self.vouchers: dict[str, dict[str, Any]] = {}
        self.positions: dict[str, list[dict[str, Any]]] = {}

    def ping(self) -> bool:
        return True

    def upsert_ativos(self, ativos: list[dict[str, Any]]) -> int:
        for idx, a in enumerate(ativos, start=1):
            self.ativos[a["_id"]] = {
                "id": f"uuid-ativo-{idx}",
                "wikidados_id": a["_id"],
                "placa": a["placa"],
                "descricao": a["descricao"],
                "equipamento_serial": a["seriais"][0] if a.get("seriais") else "",
            }
        return len(ativos)

    def upsert_cercas(self, cercas: list[dict[str, Any]]) -> int:
        for idx, c in enumerate(cercas, start=1):
            coords = c["geoPosicao"]["coordinates"]
            self.cercas[c["_id"]] = {
                "id": f"uuid-cerca-{idx}",
                "wikidados_id": c["_id"],
                "nome": c["descricao"],
                "lat_centro": coords["lat"],
                "lng_centro": coords["lng"],
            }
        return len(cercas)

    def get_ativo_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None:
        return self.ativos.get(wikidados_id)

    def get_cerca_by_wikidados_id(self, wikidados_id: str) -> dict[str, Any] | None:
        return self.cercas.get(wikidados_id)

    def create_entrega_voucher(self, **kwargs: Any) -> dict[str, Any]:
        token = kwargs["voucher_token"]
        record = {
            **kwargs,
            "status": "aguardando",
            "origem_nome": "FABRICA RACAO PALOTINA",
            "destino_nome": "GRANJA TESTE 01",
        }
        self.vouchers[token] = record
        return record

    def record_webhook_position(self, **kwargs: Any) -> bool:
        token = kwargs["voucher_token"]
        if token not in self.vouchers:
            return False
        self.positions.setdefault(token, []).append(
            {**kwargs, "received_at": datetime.now(timezone.utc)}
        )
        if self.vouchers[token]["status"] == "aguardando":
            self.vouchers[token]["status"] = "em_transito"
        return True

    def get_voucher_by_token(self, voucher_token: str) -> dict[str, Any] | None:
        v = self.vouchers.get(voucher_token)
        if not v:
            return None
        pos_list = self.positions.get(voucher_token, [])
        last = pos_list[-1] if pos_list else None
        return {
            **v,
            "ultima_lat": last["lat"] if last else None,
            "ultima_lng": last["lng"] if last else None,
            "ultima_velocidade": last["velocidade"] if last else None,
            "ultimo_motorista": last["motorista"] if last else None,
            "ultima_posicao_em": last["received_at"] if last else None,
        }


def _make_client() -> tuple[TestClient, FakeWikiDadosClient, FakeVoucherRepo]:
    settings = Settings(
        base_url="https://api-v2.wikidados.com.br",
        api_key="k",
        api_secret="s",
        webhook_public_base_url="https://rastreio.cvale.exemplo.br",
    )
    wd = FakeWikiDadosClient()
    repo = FakeVoucherRepo()
    app = create_app(settings=settings, client=wd, repo=repo)  # type: ignore[arg-type]
    return TestClient(app), wd, repo


def test_health_sync_voucher_and_webhook_flow() -> None:
    client, wd, repo = _make_client()

    # 1. Health
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": True}

    # 2. Sync
    r = client.post("/api/v1/sync")
    assert r.status_code == 200
    assert r.json() == {"ativos_sincronizados": 1, "cercas_sincronizadas": 2}

    # 3. Create voucher
    r = client.post(
        "/api/v1/vouchers",
        json={
            "ativo_wikidados_id": "ativo-1",
            "cerca_origem_id": "cerca-fabrica",
            "cerca_destino_id": "cerca-granja",
            "data_execucao": date.today().isoformat(),
            "observacao": "Carga 10t",
        },
    )
    assert r.status_code == 201
    created = r.json()
    token = created["voucher_token"]
    assert created["wikidados_entrega_id"] == "wd-entrega-999"
    assert created["tracking_url"] == f"https://rastreio.cvale.exemplo.br/r/{token}"
    assert len(wd.created_deliveries) == 1
    assert wd.created_deliveries[0]["pontos"][1]["endpointWebhook"] == (
        f"https://rastreio.cvale.exemplo.br/webhooks/wikidados/{token}"
    )

    # 4. Webhook push
    r = client.post(
        f"/webhooks/wikidados/{token}",
        json={
            "placa": "ABC1D23",
            "marca": "VOLVO",
            "modelo": "FH",
            "latitude": -24.31,
            "longitude": -53.87,
            "motorista": "JOAO",
            "velocidade": 62.5,
        },
    )
    assert r.status_code == 200
    assert r.json() == {"status": "received"}

    # 5. Query voucher
    r = client.get(f"/api/v1/vouchers/{token}")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "em_transito"
    assert data["ultima_posicao"]["lat"] == -24.31
    assert data["ultima_posicao"]["velocidade"] == 62.5

    # 6. Expired voucher returns 410 Gone
    repo.vouchers[token]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    r = client.get(f"/api/v1/vouchers/{token}")
    assert r.status_code == 410
