"""Coletor periódico (5 min), detector de cercas/viagens/entregas e pruning diário (1 GB)."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from .client import WikiDadosClient
from .geo import classify_cerca_role, haversine_km, point_in_cerca

logger = logging.getLogger("wikidados.collector")
SP_TZ = ZoneInfo("America/Sao_Paulo")


class CollectorRepoProtocol(Protocol):
    def list_ativos_all(self) -> list[dict[str, Any]]: ...
    def list_cercas_full(self) -> list[dict[str, Any]]: ...
    def insert_snapshots(self, rows: list[dict[str, Any]]) -> int: ...
    def get_open_cerca_event(self, ativo_wikidados_id: str) -> dict[str, Any] | None: ...
    def open_cerca_event(self, **kwargs: Any) -> None: ...
    def increment_cerca_miss(self, event_id: int, outside_at: datetime) -> int: ...
    def reset_cerca_miss(self, event_id: int) -> None: ...
    def close_cerca_event(self, event_id: int, exited_at: datetime, permanencia_min: float) -> None: ...
    def get_open_trip(self, ativo_wikidados_id: str) -> dict[str, Any] | None: ...
    def open_trip(self, **kwargs: Any) -> None: ...
    def update_trip_progress(self, trip_id: str, km_delta: float, lat: float, lng: float, excecao_tipo: str = "", excecao_nota: str = "") -> None: ...
    def close_trip(self, trip_id: str, destino_cerca_id: str, destino_nome: str, ended_at: datetime, km_delta: float, tipo_viagem: str) -> None: ...
    def discard_trip(self, trip_id: str) -> None: ...
    def get_setting(self, key: str, default: str = "") -> str: ...
    def create_feed_delivery(self, **kwargs: Any) -> None: ...
    def create_auto_factory_voucher(
        self,
        *,
        ativo_wikidados_id: str,
        origem_cerca_wikidados_id: str,
        started_at: datetime | None = None,
        ttl_hours: int = 24,
    ) -> dict[str, Any] | None: ...
    def complete_active_voucher_on_factory_return(self, ativo_wikidados_id: str) -> int: ...
    def insert_telemetry_events(self, events: list[dict[str, Any]]) -> int: ...
    def prune_old_records(self) -> dict[str, int]: ...


def classify_telemetry_event(descricao: str) -> str:
    """Classifica eventos de telemetria e segurança (queclink_gv350ceu e DMS)."""
    d = (descricao or "").lower()
    if any(k in d for k in ("frenagem", "freada", "brusca", "harsh brak")):
        return "frenagem_brusca"
    if any(k in d for k in ("celular", "distracao", "distração", "fadiga", "bocejo", "cigarro", "cinto")):
        return "seguranca"
    if "velocidade" in d:
        return "excesso_velocidade"
    if "marcha lenta" in d:
        return "marcha_lenta"
    if "rotação" in d or "rotacao" in d:
        return "excesso_rotacao"
    if "parado" in d:
        return "parado_em_rota"
    return "outros"


def is_near_or_after_expedient(
    dt_utc: datetime,
    work_start: dt_time = dt_time(6, 0),
    work_end: dt_time = dt_time(18, 0),
    grace_minutes: int = 45,
) -> bool:
    """Verifica se o instante (em São Paulo) está perto do fim ou fora do expediente."""
    local_dt = dt_utc.astimezone(SP_TZ)
    end_dt = local_dt.replace(hour=work_end.hour, minute=work_end.minute, second=0, microsecond=0)
    grace_start = (end_dt - timedelta(minutes=grace_minutes)).time()
    t = local_dt.time()
    return t >= grace_start or t < work_start


def classify_trip_exception(
    *,
    cerca_role: str,
    cerca_categoria: str,
    velocidade: float,
    started_at: datetime,
    now_utc: datetime,
) -> tuple[str, str]:
    """Identifica exceções operacionais: reparo em manutenção ou pernoite/casa fora do expediente."""
    cat_u = (cerca_categoria or "").upper()
    if cerca_role == "poi" and ("MANUTENCAO" in cat_u or "MANUTENÇÃO" in cat_u or "BORRACHARIA" in cat_u):
        return ("reparo", "Veículo entrou em cerca de manutenção/borracharia")
    if not cerca_role and velocidade <= 2.0 and is_near_or_after_expedient(started_at):
        elapsed_min = (now_utc - started_at).total_seconds() / 60.0
        if elapsed_min >= 30.0:
            return ("pernoite_casa", "Parada prolongada fora de cercas perto/após fim do expediente")
    return ("", "")


def _infer_trip_type(origem_cat: str, destino_cat: str) -> str:
    o = (origem_cat or "").upper()
    d = (destino_cat or "").upper()
    if "FABRICA" in o and "FABRICA" in d:
        return "fabrica_fabrica"
    if "ABATEDOURO" in o and "ABATEDOURO" in d:
        return "abatedouro_abatedouro"
    if "FABRICA" in o and "AVICULTURA" in d:
        return "entrega_racao"
    return "operacional"


class TelemetryProcessor:
    """Processa snapshots de 5 min: cercas, viagens nas Balanças, entregas de ração (>=10 min) e exceções."""

    def __init__(
        self,
        repo: CollectorRepoProtocol,
        min_delivery_minutes: float = 10.0,
        exit_threshold: int = 2,
    ) -> None:
        self._repo = repo
        self._min_delivery_minutes = min_delivery_minutes
        self._exit_threshold = max(1, exit_threshold)

    def process_positions(self, positions: list[dict[str, Any]], now_utc: datetime | None = None) -> dict[str, int]:
        now = now_utc or datetime.now(timezone.utc)
        try:
            min_trip_km = float(self._repo.get_setting("min_trip_km", "2.0"))
        except (TypeError, ValueError):
            min_trip_km = 2.0
        ativos_map = {a["wikidados_id"]: a for a in self._repo.list_ativos_all()}
        cercas = self._repo.list_cercas_full()
        cercas_enriched = [
            {**c, "_role": classify_cerca_role(c.get("nome", ""), c.get("categoria", ""))}
            for c in cercas
        ]

        snapshots: list[dict[str, Any]] = []
        events_opened = 0
        trips_closed = 0
        deliveries_created = 0

        for item in positions:
            pos = item.get("posicao")
            if not isinstance(pos, dict):
                continue
            lat = pos.get("latitude")
            lng = pos.get("longitude")
            if lat is None or lng is None:
                continue
            lat_f, lng_f = float(lat), float(lng)
            vel_f = float(pos.get("velocidade") or 0.0)
            ativo_id = str(item.get("ativoId") or "")
            placa = str(item.get("ativoPlaca") or "")
            ativo_meta = ativos_map.get(ativo_id, {})
            perfil = ativo_meta.get("perfil_frota", "outros")

            open_ev = self._repo.get_open_cerca_event(ativo_id)
            open_cerca_id = str(open_ev.get("cerca_wikidados_id") or "") if open_ev else ""
            matched = next(
                (
                    c
                    for c in cercas_enriched
                    if point_in_cerca(
                        lat_f,
                        lng_f,
                        c,
                        buffer_m=50.0 if (c["_role"] == "poi" and str(c["wikidados_id"]) != open_cerca_id) else 0.0,
                    )
                ),
                None,
            )
            cerca_id = str(matched["wikidados_id"]) if matched else ""
            cerca_nome = str(matched.get("nome", "")) if matched else ""
            cerca_cat = str(matched.get("categoria", "")) if matched else ""
            cerca_role = str(matched.get("_role", "")) if matched else ""

            snapshots.append(
                {
                    "ativo_wikidados_id": ativo_id,
                    "placa": placa,
                    "lat": lat_f,
                    "lng": lng_f,
                    "velocidade": vel_f,
                    "cerca_atual_id": cerca_id,
                    "cerca_atual_nome": cerca_nome,
                    "cerca_atual_role": cerca_role,
                    "data_hora_gps": str(pos.get("dataHora") or ""),
                    "captured_at": now,
                }
            )

            # 1. Transição de Geocerca (ENTRADA / SAIDA com threshold anti-jitter)
            if open_ev:
                if open_ev["cerca_wikidados_id"] == cerca_id:
                    if int(open_ev.get("miss_count") or 0) > 0:
                        self._repo.reset_cerca_miss(open_ev["id"])
                else:
                    should_close = False
                    exit_ts = now
                    if cerca_id:
                        # Entrou diretamente em outra cerca -> fecha anterior na hora
                        should_close = True
                    else:
                        # Fora de qualquer cerca: aplica threshold anti-jitter
                        new_misses = self._repo.increment_cerca_miss(open_ev["id"], now)
                        if new_misses >= self._exit_threshold:
                            should_close = True
                            exit_ts = open_ev.get("last_outside_at") or now

                    if should_close:
                        perm_min = max(0.0, (exit_ts - open_ev["entered_at"]).total_seconds() / 60.0)
                        self._repo.close_cerca_event(open_ev["id"], exit_ts, round(perm_min, 1))

                        # Entrega de ração automática se caminhão de ração ficou >= 10 min em AVICULTURA
                        if (
                            open_ev.get("cerca_role") == "granja"
                            and perfil.startswith("racao")
                            and perm_min >= self._min_delivery_minutes
                        ):
                            self._repo.create_feed_delivery(
                                id=str(uuid.uuid4()),
                                ativo_wikidados_id=ativo_id,
                                placa=placa,
                                perfil_frota=perfil,
                                origem_nome=ativo_meta.get("base_cerca_id") or "Fábrica C.Vale",
                                granja_cerca_id=open_ev["cerca_wikidados_id"],
                                granja_nome=open_ev["cerca_nome"],
                                chegada_at=open_ev["entered_at"],
                                saida_at=exit_ts,
                                permanencia_min=round(perm_min, 1),
                            )
                            deliveries_created += 1

                        # Regra das Balanças: saída de Balança inicia viagem oficial somente se não estiver indo para área interna
                        going_internal = bool(matched) and cerca_role in ("zona_interna", "fabrica", "abatedouro")
                        if open_ev.get("cerca_role") == "balanca" and not going_internal and not self._repo.get_open_trip(ativo_id):
                            self._repo.open_trip(
                                id=str(uuid.uuid4()),
                                ativo_wikidados_id=ativo_id,
                                placa=placa,
                                perfil_frota=perfil,
                                origem_cerca_id=open_ev["cerca_wikidados_id"],
                                origem_nome=open_ev["cerca_nome"],
                                started_at=exit_ts,
                                last_lat=lat_f,
                                last_lng=lng_f,
                            )
                        # Auto-voucher nasce SOMENTE quando o veículo SAI de Fábrica/Abatedouro para fora da unidade (nunca em troca interna de sub-cerca)
                        ev_name_cat = f"{open_ev.get('cerca_nome', '')} {open_ev.get('cerca_categoria', '')}".upper()
                        cur_name_cat = f"{cerca_nome} {cerca_cat}".upper()
                        is_origem_unidade = "FABRICA" in ev_name_cat or "FÁBRICA" in ev_name_cat or "ABATEDOURO" in ev_name_cat
                        is_dest_unidade = bool(matched) and ("FABRICA" in cur_name_cat or "FÁBRICA" in cur_name_cat or "ABATEDOURO" in cur_name_cat)
                        if is_origem_unidade and not is_dest_unidade and open_ev.get("cerca_role") in ("fabrica", "abatedouro", "balanca", "zona_interna"):
                            self._repo.create_auto_factory_voucher(
                                ativo_wikidados_id=ativo_id,
                                origem_cerca_wikidados_id=open_ev["cerca_wikidados_id"],
                                started_at=exit_ts,
                                ttl_hours=24,
                            )
                        open_ev = None

            if matched and not open_ev:
                self._repo.open_cerca_event(
                    ativo_wikidados_id=ativo_id,
                    placa=placa,
                    cerca_wikidados_id=cerca_id,
                    cerca_nome=cerca_nome,
                    cerca_categoria=cerca_cat,
                    cerca_role=cerca_role,
                    entered_at=now,
                )
                events_opened += 1

            # Se o veículo está dentro de Fábrica ou Abatedouro, não pode manter voucher ativo em trânsito
            if matched:
                cur_name_cat = f"{cerca_nome} {cerca_cat}".upper()
                if "FABRICA" in cur_name_cat or "FÁBRICA" in cur_name_cat or "ABATEDOURO" in cur_name_cat:
                    self._repo.complete_active_voucher_on_factory_return(ativo_id)

            # 2. Progresso e Fechamento de Viagem (somente na entrada de outra Balança)
            open_trip = self._repo.get_open_trip(ativo_id)
            if open_trip:
                km_delta = 0.0
                if open_trip.get("last_lat") is not None and open_trip.get("last_lng") is not None:
                    km_delta = haversine_km(
                        float(open_trip["last_lat"]),
                        float(open_trip["last_lng"]),
                        lat_f,
                        lng_f,
                    )
                    if vel_f <= 2.0 and km_delta < 0.08:
                        km_delta = 0.0
                if matched and cerca_role == "balanca":
                    origem_cat = next(
                        (c.get("categoria", "") for c in cercas if c["wikidados_id"] == open_trip["origem_cerca_id"]),
                        "",
                    )
                    tipo_viagem = _infer_trip_type(origem_cat, cerca_cat)
                    total_km = round(float(open_trip.get("km_rodado") or 0.0) + km_delta, 1)
                    if total_km >= min_trip_km and tipo_viagem in ("fabrica_fabrica", "abatedouro_abatedouro"):
                        self._repo.close_trip(
                            trip_id=str(open_trip["id"]),
                            destino_cerca_id=cerca_id,
                            destino_nome=cerca_nome,
                            ended_at=now,
                            km_delta=round(km_delta, 1),
                            tipo_viagem=tipo_viagem,
                        )
                        trips_closed += 1
                    else:
                        self._repo.discard_trip(str(open_trip["id"]))
                else:
                    exc_tipo, exc_nota = classify_trip_exception(
                        cerca_role=cerca_role,
                        cerca_categoria=cerca_cat,
                        velocidade=vel_f,
                        started_at=open_trip["started_at"],
                        now_utc=now,
                    )
                    self._repo.update_trip_progress(
                        trip_id=str(open_trip["id"]),
                        km_delta=round(km_delta, 1),
                        lat=lat_f,
                        lng=lng_f,
                        excecao_tipo=exc_tipo,
                        excecao_nota=exc_nota,
                    )

        inserted = self._repo.insert_snapshots(snapshots)
        return {
            "snapshots": inserted,
            "events_opened": events_opened,
            "trips_closed": trips_closed,
            "deliveries_created": deliveries_created,
        }


def collect_once(client: WikiDadosClient, repo: CollectorRepoProtocol, tecnologia: str = "queclink_gv350ceu") -> dict[str, Any]:
    """Executa 1 ciclo gentil de coleta: posições (1 req) + opcionalmente eventos."""
    pos_resp = client.request("POST", "/ativo/posicao_atual", {"ativos": []}) or {}
    positions = pos_resp.get("payload", []) if isinstance(pos_resp, dict) else []
    processor = TelemetryProcessor(repo)
    stats = processor.process_positions(positions)

    now_ts = int(time.time())
    ativos_by_serial = {
        str(a["equipamento_serial"]): a
        for a in repo.list_ativos_all()
        if a.get("equipamento_serial")
    }
    ev_resp = client.request(
        "POST",
        "/eventos_personalizados/lista",
        {"inicio": str(now_ts - 900), "fim": str(now_ts), "eventos": [], "tecnologia": tecnologia},
    ) or {}
    raw_events = ev_resp.get("payload", []) if isinstance(ev_resp, dict) else []
    parsed_events: list[dict[str, Any]] = []
    for item in raw_events:
        ev = item.get("evento") or {}
        serial = str(item.get("serial") or ev.get("serial") or "")
        ativo = ativos_by_serial.get(serial, {})
        desc = str(item.get("descricao") or "")
        ts_raw = ev.get("gpsTime") or ev.get("time") or now_ts
        try:
            occ = datetime.fromtimestamp(int(ts_raw), tz=timezone.utc)
        except (TypeError, ValueError):
            occ = datetime.fromtimestamp(now_ts, tz=timezone.utc)
        parsed_events.append(
            {
                "wikidados_event_id": str(item.get("_id") or f"{serial}-{ts_raw}-{desc[:20]}"),
                "serial": serial,
                "ativo_wikidados_id": str(ativo.get("wikidados_id") or ""),
                "placa": str(ativo.get("placa") or ""),
                "perfil_frota": str(ativo.get("perfil_frota") or "outros"),
                "categoria_evento": classify_telemetry_event(desc),
                "descricao": desc,
                "velocidade": float(ev.get("speed") or 0.0),
                "lat": float(ev["lat"]) if ev.get("lat") is not None else None,
                "lng": float(ev["lng"]) if ev.get("lng") is not None else None,
                "occurred_at": occ,
            }
        )
    ev_count = repo.insert_telemetry_events(parsed_events)
    stats["telemetry_events"] = ev_count
    logger.info("collector_cycle_done", extra=stats)
    return stats
