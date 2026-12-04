from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient

from wikidados.api import create_app
from wikidados.auth import hash_password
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
        self.users: dict[str, dict[str, Any]] = {
            "admin": {"id": "u-adm", "username": "admin", "password_hash": hash_password("Admin123"), "role": "admin", "ativo": True},
            "sup": {"id": "u-sup", "username": "sup", "password_hash": hash_password("Sup12345"), "role": "supervisor", "ativo": True},
            "usr": {"id": "u-usr", "username": "usr", "password_hash": hash_password("Usr12345"), "role": "user", "ativo": True},
        }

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
                "categoria": c["categoria"],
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
            "ativo_placa": "ABC1D23",
        }
        self.vouchers[token] = record
        return record

    def record_webhook_position(self, **kwargs: Any) -> bool:
        token = kwargs["voucher_token"]
        if token not in self.vouchers:
            return False
        self.positions.setdefault(token, []).append({**kwargs, "received_at": datetime.now(timezone.utc)})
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

    def list_vouchers(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(self.vouchers.values())[:limit]

    def list_ativos(self) -> list[dict[str, Any]]:
        return list(self.ativos.values())

    def list_cercas(self, categoria: str | None = None) -> list[dict[str, Any]]:
        return list(self.cercas.values())

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        return self.users.get(username)

    def create_user(self, *, username: str, password_hash: str, role: str) -> dict[str, Any]:
        user = {"id": f"u-{len(self.users)+1}", "username": username, "password_hash": password_hash, "role": role, "ativo": True}
        self.users[username] = user
        return {"id": user["id"], "username": username, "role": role, "ativo": True}

    def list_users(self) -> list[dict[str, Any]]:
        return [{"id": u["id"], "username": u["username"], "role": u["role"], "ativo": u["ativo"]} for u in self.users.values()]

    def update_user(self, *, user_id: str, role: str | None = None, ativo: bool | None = None) -> dict[str, Any] | None:
        for u in self.users.values():
            if u["id"] == user_id:
                if role is not None:
                    u["role"] = role
                if ativo is not None:
                    u["ativo"] = ativo
                return {"id": u["id"], "username": u["username"], "role": u["role"], "ativo": u["ativo"]}
        return None


def _make_client() -> tuple[TestClient, FakeWikiDadosClient, FakeVoucherRepo]:
    settings = Settings(
        base_url="https://api-v2.wikidados.com.br",
        api_key="k",
        api_secret="s",
        webhook_public_base_url="https://brunoconter.tech/telemetria",
        auth_secret="test-auth-secret",
    )
    wd = FakeWikiDadosClient()
    repo = FakeVoucherRepo()
    app = create_app(settings=settings, client=wd, repo=repo)  # type: ignore[arg-type]
    return TestClient(app), wd, repo


def test_rbac_three_levels_and_full_voucher_pwa_flow() -> None:
    client, wd, repo = _make_client()

    # 0. Sem login: rotas protegidas retornam 401
    assert client.get("/api/v1/vouchers").status_code == 401
    assert client.post("/api/v1/sync").status_code == 401
    assert client.get("/api/v1/users").status_code == 401

    # 1. Login como 'user': pode consultar vouchers/catálogos, bloqueado (403) em sync/voucher/users
    assert client.post("/api/v1/auth/login", json={"username": "usr", "password": "Usr12345"}).status_code == 200
    assert client.get("/api/v1/vouchers").status_code == 200
    assert client.post("/api/v1/sync").status_code == 403
    assert client.get("/api/v1/users").status_code == 403

    # 2. Login como 'supervisor': pode sincronizar e emitir voucher, bloqueado (403) em users
    assert client.post("/api/v1/auth/login", json={"username": "sup", "password": "Sup12345"}).status_code == 200
    assert client.post("/api/v1/sync").json() == {"ativos_sincronizados": 1, "cercas_sincronizadas": 2}
    assert client.get("/api/v1/users").status_code == 403

    r = client.post(
        "/api/v1/vouchers",
        json={
            "ativo_wikidados_id": "ativo-1",
            "cerca_origem_id": "cerca-fabrica",
            "cerca_destino_id": "cerca-granja",
            "data_execucao": date.today().isoformat(),
        },
    )
    assert r.status_code == 201
    created = r.json()
    token = created["voucher_token"]
    assert created["tracking_url"] == f"https://brunoconter.tech/telemetria/r/{token}"
    assert wd.created_deliveries[0]["pontos"][1]["endpointWebhook"] == (
        f"https://brunoconter.tech/telemetria/webhooks/wikidados/{token}"
    )

    # 3. Login como 'admin': cria novo usuário
    assert client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin123"}).status_code == 200
    assert client.post("/api/v1/users", json={"username": "operador2", "password": "Op123456", "role": "user"}).status_code == 201
    assert len(client.get("/api/v1/users").json()) == 4

    # 4. Webhook público e PWA do Produtor
    assert client.post(
        f"/webhooks/wikidados/{token}",
        json={"placa": "ABC1D23", "latitude": -24.31, "longitude": -53.87, "velocidade": 62.5},
    ).status_code == 200

    pwa = client.get(f"/r/{token}", headers={"X-Forwarded-Prefix": "/telemetria"})
    assert pwa.status_code == 200
    assert '"/telemetria"' in pwa.text

    manifest = client.get("/manifest.json", headers={"X-Forwarded-Prefix": "/telemetria"})
    assert manifest.status_code == 200
    assert manifest.json()["start_url"] == "/telemetria/"
    assert client.get("/sw.js").status_code == 200

    # 5. Expirado retorna 410 Gone
    repo.vouchers[token]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert client.get(f"/api/v1/vouchers/{token}").status_code == 410
