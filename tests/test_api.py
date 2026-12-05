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

    def criar_cerca(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created_cercas = getattr(self, "created_cercas", [])
        self.created_cercas.append(payload)
        return {"status": 200, "payload": {"_id": "wd-cerca-new", **payload}}


class FakeVoucherRepo:
    def __init__(self) -> None:
        self.ativos: dict[str, dict[str, Any]] = {}
        self.cercas: dict[str, dict[str, Any]] = {}
        self.vouchers: dict[str, dict[str, Any]] = {}
        self.positions: dict[str, list[dict[str, Any]]] = {}
        self.mdm_granjas: dict[int, dict[str, Any]] = {}
        self.settings_kv: dict[str, str] = {"min_trip_km": "2.0"}
        self.users: dict[str, dict[str, Any]] = {
            "admin": {"id": "u-adm", "username": "admin", "password_hash": hash_password("Admin123"), "role": "admin", "ativo": True},
            "sup": {"id": "u-sup", "username": "sup", "password_hash": hash_password("Sup12345"), "role": "supervisor", "ativo": True},
            "usr": {"id": "u-usr", "username": "usr", "password_hash": hash_password("Usr12345"), "role": "user", "ativo": True},
        }

    def get_setting(self, key: str, default: str = "") -> str:
        return self.settings_kv.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        self.settings_kv[key] = value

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
            "voucher_uid": "uid-1234-5678",
            "status": "aguardando",
            "origem_nome": "FABRICA RACAO PALOTINA",
            "destino_nome": "GRANJA TESTE 01",
            "ativo_placa": "ABC1D23",
        }
        self.vouchers[token] = record
        return record

    def link_voucher_to_producer(
        self, *, voucher_token: str, produtor_ref: str | None = None, nucleo: int | None = None, aviarios: list[str] | None = None
    ) -> dict[str, Any] | None:
        v = self.vouchers.get(voucher_token)
        if not v:
            return None
        v["produtor_ref"] = produtor_ref
        v["nucleo"] = nucleo
        v["aviarios"] = aviarios or []
        return {
            "voucher_uid": v["voucher_uid"],
            "voucher_token": voucher_token,
            "produtor_ref": produtor_ref,
            "nucleo": nucleo,
            "aviarios": v["aviarios"],
            "status": v["status"],
        }

    def delete_voucher(self, voucher_token: str) -> bool:
        return self.vouchers.pop(voucher_token, None) is not None

    def clear_all_vouchers(self) -> int:
        n = len(self.vouchers)
        self.vouchers.clear()
        return n

    def get_rodagem_summary(self, **_: Any) -> dict[str, Any]:
        return {
            "totais": {"km_total": 22.5, "total_viagens": 1, "media_km_viagem": 22.5},
            "por_tipo": [{"perfil_frota": "racao_frango", "qtd_viagens": 1, "km_total": 22.5, "media_km": 22.5}],
            "por_caminhao": [{"ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "perfil_frota": "racao_frango", "qtd_viagens": 1, "km_total": 22.5, "media_km": 22.5}],
        }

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

    def list_ativos_all(self) -> list[dict[str, Any]]:
        return [{**a, "garagem": "GARAGEM PALOTINA", "perfil_frota": a.get("perfil_frota", "racao_frango"), "base_cerca_id": a.get("base_cerca_id", "Fábrica 2")} for a in self.ativos.values()]

    def bulk_update_ativos_by_garagem(self, garagem: str, perfil_frota: str, base_cerca_id: str) -> int:
        count = 0
        for a in self.ativos.values():
            a["perfil_frota"] = perfil_frota
            a["base_cerca_id"] = base_cerca_id
            count += 1
        return count

    def bulk_update_ativos_rows(self, rows: list[tuple[str, str, str]]) -> int:
        for perfil, base, wid in rows:
            if wid in self.ativos:
                self.ativos[wid]["perfil_frota"] = perfil
                self.ativos[wid]["base_cerca_id"] = base
        return len(rows)

    def upsert_mdm_aviarios(self, aviarios: list[dict[str, Any]]) -> int:
        return len(aviarios)

    def get_mdm_nucleo_for_cerca(self, nucleo: int) -> dict[str, Any] | None:
        g = self.mdm_granjas.get(nucleo)
        if not g:
            return None
        return {"nucleo": nucleo, "nome": g.get("nome", ""), "lat": g.get("lat"), "lng": g.get("lng"), "cerca_id": None}

    def upsert_mdm_granjas(self, granjas: list[dict[str, Any]]) -> int:
        for g in granjas:
            self.mdm_granjas[g["nucleo"]] = g
        return len(granjas)

    def list_mdm_audit(self) -> list[dict[str, Any]]:
        res = []
        for nuc, g in sorted(self.mdm_granjas.items()):
            matched = next((c for c in self.cercas.values() if c["nome"] == f"N{nuc}"), None)
            res.append({
                "nucleo": nuc,
                "mtech_nome": g["nome"],
                "municipio": g["municipio"],
                "status_cadastro": "cadastrado" if matched else "pendente",
                "cerca_nome": matched["nome"] if matched else None,
            })
        return res

    def update_ativo_profile(self, wikidados_id: str, perfil_frota: str, base_cerca_id: str) -> dict[str, Any] | None:
        a = self.ativos.get(wikidados_id)
        if not a:
            return None
        a["perfil_frota"] = perfil_frota
        a["base_cerca_id"] = base_cerca_id
        return {"wikidados_id": wikidados_id, "placa": a["placa"], "perfil_frota": perfil_frota, "base_cerca_id": base_cerca_id}

    def get_latest_fleet_positions(self) -> list[dict[str, Any]]:
        return [{"ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "lat": -24.28, "lng": -53.84, "velocidade": 45.0, "perfil_frota": "racao_frango"}]

    def list_trips(self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return [{"id": "11111111-1111-1111-1111-111111111111", "trip_uid": "11111111-1111-1111-1111-111111111111", "ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "origem_nome": "BALANCA 1", "destino_nome": "BALANCA 2", "km_rodado": 22.5, "excecao_tipo": ""}]

    def get_trip_with_points(self, trip_uid: str) -> dict[str, Any] | None:
        return {"trip_uid": "11111111-1111-1111-1111-111111111111", "placa": "ABC1D23", "origem_nome": "BALANCA 1", "destino_nome": "BALANCA 2", "km_rodado": 22.5, "points": [{"lat": -24.28, "lng": -53.84, "velocidade": 50.0, "cerca_atual_nome": "Em rota", "data_hora_gps": "04-12-2026 16:00:00"}]}

    def set_trip_exception(self, trip_id: str, excecao_tipo: str, excecao_nota: str = "") -> dict[str, Any] | None:
        return {"id": trip_id, "placa": "ABC1D23", "excecao_tipo": excecao_tipo, "excecao_nota": excecao_nota}

    def list_feed_deliveries(self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return [{"id": "22222222-2222-2222-2222-222222222222", "delivery_uid": "22222222-2222-2222-2222-222222222222", "ativo_wikidados_id": "ativo-1", "associado_nome": "JOAO ASSOCIADO", "nucleo": 101, "municipio": "PALOTINA", "qtd_aviarios": 2, "area_total": 2400.0, "capacidade_cabecas": 40000, "extensionista": "CARLOS", "placa": "ABC1D23", "granja_nome": "N101", "permanencia_min": 14.0}]

    def get_feed_delivery_with_points(self, delivery_uid: str) -> dict[str, Any] | None:
        return {"delivery_uid": "22222222-2222-2222-2222-222222222222", "associado_nome": "JOAO ASSOCIADO", "nucleo": 101, "municipio": "PALOTINA", "extensionista": "CARLOS", "placa": "ABC1D23", "granja_nome": "N101", "permanencia_min": 14.0, "points": [{"lat": -24.35, "lng": -53.90, "velocidade": 0.0, "cerca_atual_nome": "N101", "data_hora_gps": "04-12-2026 16:15:00"}]}

    def list_poi_visits(self, start_dt: datetime | None = None, end_dt: datetime | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return [{"ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "cerca_nome": "POSTO C.VALE", "cerca_categoria": "POSTOS DE COMBUSTIVEL", "permanencia_min": 12.0}]

    def list_factory_queue(self, limit: int = 40) -> dict[str, list[dict[str, Any]]]:
        return {"em_fila": [{"ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "cerca_nome": "EXPEDICAO FABRICA 2", "tempo_atual_min": 25.0}], "historico_saidas": []}

    def search_cerca_visits(self, *, start_dt: datetime, end_dt: datetime, query: str = "", placa: str = "", role: str = "", limit: int = 200) -> list[dict[str, Any]]:
        return [{"ativo_wikidados_id": "ativo-1", "placa": "ABC1D23", "cerca_nome": "N101", "cerca_categoria": "AVICULTURA", "cerca_role": "granja", "permanencia_min": 15.0}]

    def get_ativo_route(self, ativo_wikidados_id: str, hours: int = 24, limit: int = 300) -> list[dict[str, Any]]:
        return [{"lat": -24.28, "lng": -53.84, "velocidade": 45.0, "cerca_atual_nome": "Fábrica 2", "data_hora_gps": "04-12-2026 16:00:00"}]

    def list_map_geofences(self) -> list[dict[str, Any]]:
        return [{"wikidados_id": "cerca-fabrica", "nome": "EXPEDICAO FABRICA 2", "categoria": "FABRICAS DE RAÇÃO", "geo_tipo": "circle", "lat_centro": -24.28, "lng_centro": -53.84, "raio_metros": 200.0}]

    def get_kpis_summary(
        self,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        perfil_frota: str = "",
        metric: str = "speed",
    ) -> dict[str, Any]:
        pts = [{"lat": -24.28, "lng": -53.84, "weight": 0.8, "label": metric, "placa": "ABC1D23", "velocidade": 48.0, "occurred_at": "2026-12-04T16:00:00"}]
        return {"velocidade_media_kmh": 48.2, "km_rodado_7d": 120.5, "frenagem_brusca_aves_24h": 0, "eventos_seguranca_24h": 2, "eventos_por_categoria_24h": {"excesso_velocidade": 2}, "heatmap_points": [[-24.28, -53.84, 0.8]], "map_points": pts}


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
    assert client.get("/favicon.svg").status_code == 200
    assert client.get("/icon-192.png").content.startswith(b"\x89PNG")
    assert client.get("/icon-512.png").content.startswith(b"\x89PNG")

    # 5. Expirado retorna 410 Gone
    repo.vouchers[token]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert client.get(f"/api/v1/vouchers/{token}").status_code == 410

    # 6. Fase 4: Mapa, Dashboards, KPIs e Exceção (usando sessão admin já logada)
    assert client.get("/api/v1/fleet/positions").json()[0]["placa"] == "ABC1D23"
    assert client.get("/api/v1/trips").json()[0]["km_rodado"] == 22.5
    assert client.patch("/api/v1/trips/trip-1/exception", json={"excecao_tipo": "pernoite_casa"}).json()["excecao_tipo"] == "pernoite_casa"
    assert client.get("/api/v1/feed-deliveries").json()[0]["permanencia_min"] == 14.0
    assert client.get("/api/v1/poi-visits").json()[0]["cerca_nome"] == "POSTO C.VALE"
    assert client.get("/api/v1/kpis?preset=7d&perfil_frota=racao_frango&metric=cat:excesso_velocidade").json()["heatmap_points"] == [[-24.28, -53.84, 0.8]]
    assert client.get("/api/v1/kpis/export.kmz?preset=24h&metric=speed").status_code == 200
    assert client.get("/api/v1/kpis/export.xlsx?preset=24h&metric=speed").status_code == 200
    assert client.patch(f"/api/v1/vouchers/{token}/vincular", json={"nucleo": 101, "produtor_ref": "Produtor Teste"}).json()["nucleo"] == 101
    assert client.get("/api/v1/map/geofences").json()[0]["nome"] == "EXPEDICAO FABRICA 2"
    assert len(client.get("/api/v1/ativos/ativo-1/route").json()) == 1
    assert client.get("/api/v1/factory-queue").json()["em_fila"][0]["cerca_nome"] == "EXPEDICAO FABRICA 2"
    assert client.get("/api/v1/poi-visits/export.xlsx?preset=7d").status_code == 200
    assert client.get("/api/v1/fleet/positions.kmz").status_code == 200
    assert client.get("/api/v1/ativos/ativo-1/route.kmz").status_code == 200
    assert client.get("/api/v1/audit/visits?q=N101&role=granja").json()[0]["cerca_nome"] == "N101"
    assert client.get("/api/v1/audit/visits/export.xlsx?q=N101").status_code == 200
    assert client.get("/api/v1/trips/export.xlsx").status_code == 200
    assert client.get("/api/v1/trips/11111111").json()["km_rodado"] == 22.5
    assert client.get("/api/v1/trips/11111111/export.kmz").status_code == 200
    assert client.get("/api/v1/trips/11111111/export.xlsx").status_code == 200
    assert client.get("/api/v1/feed-deliveries/export.xlsx").status_code == 200
    assert client.get("/api/v1/feed-deliveries/22222222").json()["associado_nome"] == "JOAO ASSOCIADO"
    assert client.get("/api/v1/feed-deliveries/22222222/export.kmz").status_code == 200
    assert client.get("/api/v1/feed-deliveries/22222222/export.xlsx").status_code == 200
    r_set = client.patch("/api/v1/admin/settings", json={"min_trip_km": 3.5, "default_queue_unit": "EXPEDICAO FABRICA 3"}).json()
    assert r_set["min_trip_km"] == 3.5
    assert r_set["default_queue_unit"] == "EXPEDICAO FABRICA 3"
    assert client.get("/api/v1/admin/settings").json()["min_trip_km"] == 3.5
    assert client.get("/api/v1/factory-queue").json()["default_queue_unit"] == "EXPEDICAO FABRICA 3"
    assert client.patch("/api/v1/ativos/ativo-1", json={"perfil_frota": "racao_peixe", "base_cerca_id": "Fábrica 3"}).json()["perfil_frota"] == "racao_peixe"

    # 7. Bulk Garagem, Export/Import CSV e Auditoria MDM (1:1 nucleo <-> N+nucleo)
    assert client.post("/api/v1/ativos/bulk-garagem", json={"garagem": "GARAGEM PALOTINA", "perfil_frota": "aves_vivas", "base_cerca_id": ""}).json()["atualizados"] == 1
    csv_out = client.get("/api/v1/ativos/export.csv")
    assert csv_out.status_code == 200 and "GARAGEM PALOTINA" in csv_out.text
    assert client.post("/api/v1/ativos/import.csv", json={"csv_text": "wikidados_id;perfil_frota;base_cerca_id\nativo-1;racao_frango;Fábrica 2"}).json()["atualizados"] == 1

    assert client.post("/api/v1/mdm/granjas/import", json={"csv_text": "nucleo;nome;municipio\n101;Granja 101;Palotina\n999;Granja Pendente;Toledo"}).json()["importados"] == 2
    mdm_rows = client.get("/api/v1/mdm/granjas").json()
    assert len(mdm_rows) == 2 and mdm_rows[0]["status_cadastro"] == "pendente"
    assert client.post("/api/v1/mdm/granjas/999/criar-cerca").status_code == 422
    assert client.post("/api/v1/mdm/granjas/import", json={"csv_text": "nucleo;nome;municipio;lat;lng\n999;Granja Pendente;Toledo;-24.28;-53.84"}).json()["importados"] == 1
    r_cerca = client.post("/api/v1/mdm/granjas/999/criar-cerca")
    assert r_cerca.status_code == 201
    assert r_cerca.json()["descricao"] == "N999"
    assert r_cerca.json()["observacao"] == "Granja Pendente"
    assert wd.created_cercas[0]["categoria"] == "AVICULTURA"
    assert wd.created_cercas[0]["geoPosicao"]["radius"] == 200

    assert client.get("/api/v1/rodagem?preset=7d").json()["totais"]["km_total"] == 22.5
    assert client.delete(f"/api/v1/vouchers/{token}").json()["status"] == "deleted"
    assert client.delete("/api/v1/vouchers").json()["deleted"] == 0
