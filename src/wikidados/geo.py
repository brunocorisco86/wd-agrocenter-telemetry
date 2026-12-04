"""Funções geoespaciais puras (stdlib) para cruzamento de cercas e cálculo de distância."""

from __future__ import annotations

import math
from typing import Any

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distância geodésica em km entre dois pontos em graus decimais."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _extract_polygon_points(coords: Any) -> list[tuple[float, float]]:
    if not isinstance(coords, list):
        return []
    pts: list[tuple[float, float]] = []
    for p in coords:
        if isinstance(p, dict) and "lat" in p and "lng" in p:
            pts.append((float(p["lat"]), float(p["lng"])))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            pts.append((float(p[0]), float(p[1])))
    return pts


def point_in_polygon(lat: float, lng: float, polygon: list[tuple[float, float]]) -> bool:
    """Algoritmo Ray-Casting para ponto dentro de polígono."""
    n = len(polygon)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        yi, xi = polygon[i]
        yj, xj = polygon[j]
        intersect = ((yi > lat) != (yj > lat)) and (
            lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersect:
            inside = not inside
        j = i
    return inside


def point_in_cerca(lat: float, lng: float, cerca: dict[str, Any]) -> bool:
    """Verifica se (lat, lng) está dentro de uma cerca (circle ou polygon)."""
    geo_tipo = (cerca.get("geo_tipo") or "").lower()
    geo_json = cerca.get("geo_json") or {}
    if isinstance(geo_json, str):
        import json

        try:
            geo_json = json.loads(geo_json)
        except ValueError:
            geo_json = {}

    if geo_tipo == "circle":
        c_lat = cerca.get("lat_centro")
        c_lng = cerca.get("lng_centro")
        radius_m = cerca.get("raio_metros") or geo_json.get("radius") or 100.0
        if c_lat is None or c_lng is None:
            return False
        return (haversine_km(lat, lng, float(c_lat), float(c_lng)) * 1000.0) <= float(radius_m)

    if geo_tipo == "polygon":
        pts = _extract_polygon_points(geo_json.get("coordinates"))
        if pts:
            return point_in_polygon(lat, lng, pts)

    # Fallback para raio padrão de 100m se só houver centro
    c_lat = cerca.get("lat_centro")
    c_lng = cerca.get("lng_centro")
    if c_lat is not None and c_lng is not None:
        return (haversine_km(lat, lng, float(c_lat), float(c_lng)) * 1000.0) <= 100.0
    return False


def classify_cerca_role(nome: str, categoria: str) -> str:
    """Classifica o papel operacional da cerca conforme regras de negócio C.Vale.

    - 'balanca': marco oficial de início/fim de viagem
    - 'zona_interna': espera/linhas/recepção/expedição (não fragmenta viagem)
    - 'granja': AVICULTURA (destino de entrega de ração)
    - 'poi': POSTOS DE COMBUSTIVEL / MANUTENCAO / LAVADORES
    - 'fabrica': FABRICAS DE RAÇÃO (fora balança/expedição)
    - 'abatedouro': ABATEDOUROS
    - 'outros': demais cercas
    """
    n = (nome or "").upper()
    cat = (categoria or "").upper()

    if "BALANCA" in n or "BALANÇA" in n:
        return "balanca"
    if any(k in n for k in ("ESPERA", "LINHA", "RECEPCAO", "RECEPÇÃO", "EXPEDICAO", "EXPEDIÇÃO")):
        return "zona_interna"
    if "AVICULTURA" in cat:
        return "granja"
    if any(k in cat for k in ("POSTO", "MANUTENCAO", "MANUTENÇÃO", "LAVADOR", "BORRACHARIA")):
        return "poi"
    if "FABRICA" in cat or "FÁBRICA" in cat:
        return "fabrica"
    if "ABATEDOURO" in cat:
        return "abatedouro"
    return "outros"
