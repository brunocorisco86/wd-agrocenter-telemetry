from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from wikidados.collector import TelemetryProcessor, classify_telemetry_event, classify_trip_exception


class FakeCollectorRepo:
    def __init__(self) -> None:
        self.ativos = [
            {"wikidados_id": "a1", "placa": "ABC1D23", "perfil_frota": "racao_frango", "base_cerca_id": "BALANCA - RACAO C.VALE"}
        ]
        self.cercas = [
            {
                "wikidados_id": "c-bal1",
                "nome": "BALANCA - RACAO C.VALE",
                "categoria": "FABRICAS DE RAÇÃO",
                "geo_tipo": "circle",
                "lat_centro": -24.30,
                "lng_centro": -53.80,
                "raio_metros": 200.0,
            },
            {
                "wikidados_id": "c-espera",
                "nome": "ESPERA DE AVES - C043 - PALOTINA",
                "categoria": "ABATEDOUROS",
                "geo_tipo": "circle",
                "lat_centro": -24.40,
                "lng_centro": -53.80,
                "raio_metros": 200.0,
            },
            {
                "wikidados_id": "c-granja",
                "nome": "GRANJA N101",
                "categoria": "AVICULTURA",
                "geo_tipo": "circle",
                "lat_centro": -24.50,
                "lng_centro": -53.80,
                "raio_metros": 200.0,
            },
            {
                "wikidados_id": "c-bal2",
                "nome": "BALANCA 2 - FABRICA 2",
                "categoria": "FABRICAS DE RAÇÃO",
                "geo_tipo": "circle",
                "lat_centro": -24.60,
                "lng_centro": -53.80,
                "raio_metros": 200.0,
            },
        ]
        self.snapshots: list[dict[str, Any]] = []
        self.open_events: dict[str, dict[str, Any]] = {}
        self.closed_events: list[dict[str, Any]] = []
        self.open_trips: dict[str, dict[str, Any]] = {}
        self.closed_trips: list[dict[str, Any]] = []
        self.deliveries: list[dict[str, Any]] = []
        self.auto_vouchers: list[dict[str, Any]] = []
        self.discarded_trips: list[str] = []
        self.settings: dict[str, str] = {"min_trip_km": "2.0"}
        self._seq = 1

    def get_setting(self, key: str, default: str = "") -> str:
        return self.settings.get(key, default)

    def discard_trip(self, trip_id: str) -> None:
        self.discarded_trips.append(trip_id)
        for k, t in list(self.open_trips.items()):
            if t["id"] == trip_id:
                del self.open_trips[k]

    def list_ativos_all(self) -> list[dict[str, Any]]:
        return self.ativos

    def list_cercas_full(self) -> list[dict[str, Any]]:
        return self.cercas

    def insert_snapshots(self, rows: list[dict[str, Any]]) -> int:
        self.snapshots.extend(rows)
        return len(rows)

    def get_open_cerca_event(self, ativo_wikidados_id: str) -> dict[str, Any] | None:
        return self.open_events.get(ativo_wikidados_id)

    def open_cerca_event(self, **kwargs: Any) -> None:
        ev = {"id": self._seq, "miss_count": 0, "last_outside_at": None, **kwargs}
        self._seq += 1
        self.open_events[kwargs["ativo_wikidados_id"]] = ev

    def increment_cerca_miss(self, event_id: int, outside_at: datetime) -> int:
        for ev in self.open_events.values():
            if ev["id"] == event_id:
                ev["miss_count"] += 1
                if ev["last_outside_at"] is None:
                    ev["last_outside_at"] = outside_at
                return ev["miss_count"]
        return 0

    def reset_cerca_miss(self, event_id: int) -> None:
        for ev in self.open_events.values():
            if ev["id"] == event_id:
                ev["miss_count"] = 0
                ev["last_outside_at"] = None

    def close_cerca_event(self, event_id: int, exited_at: datetime, permanencia_min: float) -> None:
        for k, v in list(self.open_events.items()):
            if v["id"] == event_id:
                self.closed_events.append({**v, "exited_at": exited_at, "permanencia_min": permanencia_min})
                del self.open_events[k]

    def get_open_trip(self, ativo_wikidados_id: str) -> dict[str, Any] | None:
        return self.open_trips.get(ativo_wikidados_id)

    def open_trip(self, **kwargs: Any) -> None:
        self.open_trips[kwargs["ativo_wikidados_id"]] = {**kwargs, "km_rodado": 0.0}

    def update_trip_progress(self, trip_id: str, km_delta: float, lat: float, lng: float, excecao_tipo: str = "", excecao_nota: str = "") -> None:
        for t in self.open_trips.values():
            if t["id"] == trip_id:
                t["km_rodado"] += km_delta
                t["last_lat"] = lat
                t["last_lng"] = lng
                if excecao_tipo:
                    t["excecao_tipo"] = excecao_tipo

    def close_trip(self, trip_id: str, destino_cerca_id: str, destino_nome: str, ended_at: datetime, km_delta: float, tipo_viagem: str) -> None:
        for k, t in list(self.open_trips.items()):
            if t["id"] == trip_id:
                t["km_rodado"] += km_delta
                self.closed_trips.append({**t, "destino_cerca_id": destino_cerca_id, "destino_nome": destino_nome, "tipo_viagem": tipo_viagem})
                del self.open_trips[k]

    def create_feed_delivery(self, **kwargs: Any) -> None:
        self.deliveries.append(kwargs)

    def create_auto_factory_voucher(
        self,
        *,
        ativo_wikidados_id: str,
        origem_cerca_wikidados_id: str,
        started_at: datetime | None = None,
        ttl_hours: int = 24,
    ) -> dict[str, Any] | None:
        if any(v["ativo"] == ativo_wikidados_id for v in self.auto_vouchers):
            return None
        self.auto_vouchers.append({"ativo": ativo_wikidados_id, "origem": origem_cerca_wikidados_id, "started_at": started_at})
        return {"voucher_uid": "auto-uid-1", "voucher_token": "tok1"}

    def complete_active_voucher_on_factory_return(self, ativo_wikidados_id: str) -> int:
        return 1

    def insert_telemetry_events(self, events: list[dict[str, Any]]) -> int:
        return len(events)

    def prune_old_records(self) -> dict[str, int]:
        return {}


def test_balanca_trip_internal_zone_and_feed_delivery() -> None:
    repo = FakeCollectorRepo()
    proc = TelemetryProcessor(repo, min_delivery_minutes=10.0)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    # 1. Entra na Balança 1 (origem)
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0)
    assert "a1" in repo.open_events
    assert "a1" not in repo.open_trips

    # 2. Sai da Balança 1 -> abre viagem oficial e cria voucher; passa em Espera (zona interna NÃO fecha viagem!)
    # (como c-espera é Abatedouro, testamos saída para fora primeiro e depois entrada em Espera)
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.35, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=10))
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.37, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=15))
    assert "a1" in repo.open_trips
    assert len(repo.closed_trips) == 0
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.40, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=18))

    # 3. Entra na Granja N101 e permanece 12 min
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.50, "longitude": -53.80, "velocidade": 0}}], now_utc=t0 + timedelta(minutes=25))
    # 1a leitura fora da cerca -> jitter não fecha ainda
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.55, "longitude": -53.80, "velocidade": 50}}], now_utc=t0 + timedelta(minutes=37))
    assert len(repo.deliveries) == 0
    # 2a leitura consecutiva fora da cerca -> confirma saída e registra entrega de ração (>= 10 min)
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.57, "longitude": -53.80, "velocidade": 50}}], now_utc=t0 + timedelta(minutes=42))
    assert len(repo.deliveries) == 1
    assert repo.deliveries[0]["granja_nome"] == "GRANJA N101"

    # 4. Entra na Balança 2 (Fábrica 2) -> fecha viagem válida fabrica_fabrica com km >= 2.0
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.60, "longitude": -53.80, "velocidade": 5}}], now_utc=t0 + timedelta(minutes=45))
    assert len(repo.closed_trips) == 1
    assert repo.closed_trips[0]["tipo_viagem"] == "fabrica_fabrica"
    assert repo.closed_trips[0]["km_rodado"] > 20.0
    # Voucher automático nasceu apenas na saída da Fábrica/Abatedouro (nunca na saída da granja)
    assert len(repo.auto_vouchers) == 1
    assert repo.auto_vouchers[0]["origem"] == "c-bal1"
    assert repo.auto_vouchers[0]["started_at"] == t0 + timedelta(minutes=10)


def test_trip_discarded_when_below_min_km() -> None:
    repo = FakeCollectorRepo()
    repo.settings["min_trip_km"] = "50.0"  # acima da distância ~33km entre c-bal1 e c-bal2
    proc = TelemetryProcessor(repo)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0)
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.35, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=5))
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.37, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=10))
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.60, "longitude": -53.80, "velocidade": 5}}], now_utc=t0 + timedelta(minutes=30))
    assert len(repo.closed_trips) == 0
    assert len(repo.discarded_trips) == 1


def test_geofence_exit_threshold_resets_on_return() -> None:
    repo = FakeCollectorRepo()
    proc = TelemetryProcessor(repo, min_delivery_minutes=10.0, exit_threshold=2)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    # Entra na Balança 1
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0)
    # Oscila 1 vez fora -> não fecha nem abre viagem
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.33, "longitude": -53.80, "velocidade": 10}}], now_utc=t0 + timedelta(minutes=5))
    assert repo.open_events["a1"]["miss_count"] == 1
    assert "a1" not in repo.open_trips
    # Retorna para a cerca -> zera miss_count
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 2}}], now_utc=t0 + timedelta(minutes=10))
    assert repo.open_events["a1"]["miss_count"] == 0
    assert len(repo.closed_events) == 0


def test_classify_telemetry_and_exception() -> None:
    assert classify_telemetry_event("Frenagem Brusca detectada") == "frenagem_brusca"
    assert classify_telemetry_event("Uso de Celular / Distração") == "seguranca"
    assert classify_telemetry_event("Excesso de Velocidade - Critico") == "excesso_velocidade"

    # Reparo em oficina
    exc, _ = classify_trip_exception(
        cerca_role="poi",
        cerca_categoria="MANUTENCAO",
        velocidade=0.0,
        started_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc),
    )
    assert exc == "reparo"

    # Pernoite/casa perto das 18h BRT (20:30 UTC = 17:30 BRT)
    exc2, _ = classify_trip_exception(
        cerca_role="",
        cerca_categoria="",
        velocidade=0.0,
        started_at=datetime(2026, 12, 4, 20, 30, tzinfo=timezone.utc),
        now_utc=datetime(2026, 12, 4, 21, 10, tzinfo=timezone.utc),
    )
    assert exc2 == "pernoite_casa"


def test_round_trip_same_balanca_closes_and_internal_exit_does_not_open() -> None:
    repo = FakeCollectorRepo()
    repo.cercas.append(
        {
            "wikidados_id": "c-exp",
            "nome": "EXPEDICAO FABRICA 1",
            "categoria": "FABRICAS DE RAÇÃO",
            "geo_tipo": "circle",
            "lat_centro": -24.305,
            "lng_centro": -53.80,
            "raio_metros": 150.0,
        }
    )
    proc = TelemetryProcessor(repo, min_delivery_minutes=10.0)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    # 1. Entra na Balança 1 e vai para Expedição (área interna) -> NÃO abre viagem
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0)
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.305, "longitude": -53.80, "velocidade": 5}}], now_utc=t0 + timedelta(minutes=5))
    assert "a1" not in repo.open_trips

    # 2. Passa na Balança 1 e sai para a estrada -> abre viagem
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0 + timedelta(minutes=10))
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.35, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=15))
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.37, "longitude": -53.80, "velocidade": 40}}], now_utc=t0 + timedelta(minutes=20))
    assert "a1" in repo.open_trips

    # 3. Retorna para a MESMA Balança 1 -> fecha viagem fabrica_fabrica
    proc.process_positions([{"ativoId": "a1", "ativoPlaca": "ABC1D23", "posicao": {"latitude": -24.30, "longitude": -53.80, "velocidade": 5}}], now_utc=t0 + timedelta(minutes=40))
    assert len(repo.closed_trips) == 1
    assert repo.closed_trips[0]["origem_cerca_id"] == "c-bal1"
    assert repo.closed_trips[0]["destino_cerca_id"] == "c-bal1"
    assert repo.closed_trips[0]["tipo_viagem"] == "fabrica_fabrica"
