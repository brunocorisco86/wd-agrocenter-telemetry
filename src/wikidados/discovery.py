"""Discovery controlado e estatísticas descritivas agregadas (Fase 1).

Analisa ativos e geocercas sem gravar dados sensíveis (LGPD) em disco ou Git.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from typing import Any

from .client import WikiDadosClient
from .config import load_settings
from .logging_config import configure_logging


def extract_label(value: Any, fallback: str = "(vazio)") -> str:
    """Normaliza campos que a API retorna ora como string, ora como dict {_id, descricao}."""
    if isinstance(value, dict):
        text = value.get("descricao") or value.get("nome")
        return str(text).strip() if text else fallback
    if value is None:
        return fallback
    text = str(value).strip()
    return text if text else fallback


def compute_cerca_center(geo_posicao: dict[str, Any] | None) -> tuple[float, float] | None:
    """Retorna (lat, lng) central da cerca para uso em POST /entrega_sequenciada.

    Suporta:
    - circle: coordinates como {lat, lng} ou [lat, lng]
    - polygon: centroide simples (média dos vértices)
    """
    if not isinstance(geo_posicao, dict):
        return None
    coords = geo_posicao.get("coordinates")
    if isinstance(coords, dict) and "lat" in coords and "lng" in coords:
        return (float(coords["lat"]), float(coords["lng"]))
    if isinstance(coords, list) and coords:
        if isinstance(coords[0], (int, float)) and len(coords) >= 2:
            return (float(coords[0]), float(coords[1]))
        points = [
            (float(p["lat"]), float(p["lng"]))
            for p in coords
            if isinstance(p, dict) and "lat" in p and "lng" in p
        ]
        if points:
            lat = sum(p[0] for p in points) / len(points)
            lng = sum(p[1] for p in points) / len(points)
            return (round(lat, 6), round(lng, 6))
        pairs = [
            (float(p[0]), float(p[1]))
            for p in coords
            if isinstance(p, (list, tuple)) and len(p) >= 2
        ]
        if pairs:
            lat = sum(p[0] for p in pairs) / len(pairs)
            lng = sum(p[1] for p in pairs) / len(pairs)
            return (round(lat, 6), round(lng, 6))
    return None


def summarize_fleet(ativos: list[dict[str, Any]]) -> dict[str, Any]:
    situacoes = Counter(extract_label(a.get("situacao")) for a in ativos)
    categorias = Counter(extract_label(a.get("categoria")) for a in ativos)
    com_serial = sum(1 for a in ativos if a.get("seriais"))
    multi_serial = sum(1 for a in ativos if len(a.get("seriais") or []) > 1)
    return {
        "total_ativos": len(ativos),
        "com_serial": com_serial,
        "sem_serial": len(ativos) - com_serial,
        "multi_serial": multi_serial,
        "por_situacao": dict(situacoes.most_common()),
        "por_categoria": dict(categorias.most_common()),
    }


def summarize_cercas(cercas: list[dict[str, Any]]) -> dict[str, Any]:
    categorias = Counter(extract_label(c.get("categoria"), "(sem categoria)") for c in cercas)
    geo_tipos = Counter(extract_label((c.get("geoPosicao") or {}).get("tipo"), "(desconhecido)") for c in cercas)
    com_centro = sum(1 for c in cercas if compute_cerca_center(c.get("geoPosicao")) is not None)
    return {
        "total_cercas": len(cercas),
        "com_centro_resolvido": com_centro,
        "por_categoria": dict(categorias.most_common()),
        "por_geo_tipo": dict(geo_tipos.most_common()),
    }


def run_discovery(client: WikiDadosClient, pause_seconds: float = 1.0) -> dict[str, Any]:
    ativos_resp = client.listar_ativos_resumo() or {}
    time.sleep(pause_seconds)
    cercas_resp = client.listar_cercas() or {}

    ativos = ativos_resp.get("payload", []) if isinstance(ativos_resp, dict) else []
    cercas = cercas_resp.get("payload", []) if isinstance(cercas_resp, dict) else []

    return {
        "frota": summarize_fleet(ativos),
        "cercas": summarize_cercas(cercas),
    }


def main() -> int:  # pragma: no cover
    settings = load_settings()
    logger = configure_logging(settings.log_level)
    client = WikiDadosClient(settings)
    summary = run_discovery(client)
    logger.info("wikidados_discovery_completed", extra={"summary": summary})
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
