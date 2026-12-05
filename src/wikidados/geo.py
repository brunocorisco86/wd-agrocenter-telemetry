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


def _point_to_segment_m(lat: float, lng: float, a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distância aproximada em metros de um ponto até o segmento AB."""
    lat_scale = 111320.0
    lng_scale = 111320.0 * math.cos(math.radians(lat))
    px, py = lng * lng_scale, lat * lat_scale
    ax, ay = a[1] * lng_scale, a[0] * lat_scale
    bx, by = b[1] * lng_scale, b[0] * lat_scale
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    t = 0.0 if denom == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify_points_dp(pts: list[tuple[float, float]], epsilon_km: float = 0.05) -> list[tuple[float, float]]:
    """Simplificação Douglas-Peucker para remover vértices de ruído GPS em leituras de 5 min."""
    if len(pts) <= 2:
        return list(pts)
    start, end = pts[0], pts[-1]
    eps_m = epsilon_km * 1000.0
    max_d, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = _point_to_segment_m(pts[i][0], pts[i][1], start, end)
        if d > max_d:
            max_d, idx = d, i
    if max_d > eps_m:
        left = simplify_points_dp(pts[: idx + 1], epsilon_km)
        right = simplify_points_dp(pts[idx:], epsilon_km)
        return left[:-1] + right
    return [start, end]


def sinuosity_adjusted_km(pts: list[tuple[float, float]], epsilon_km: float = 0.05) -> tuple[float, float]:
    """Calcula (km_suavizado, indice_sinuosidade) após simplificação de vértices GPS."""
    if len(pts) < 2:
        return (0.0, 1.0)
    simp = simplify_points_dp(pts, epsilon_km=epsilon_km)
    dist = sum(haversine_km(simp[i][0], simp[i][1], simp[i + 1][0], simp[i + 1][1]) for i in range(len(simp) - 1))
    chord = haversine_km(simp[0][0], simp[0][1], simp[-1][0], simp[-1][1])
    si = (dist / chord) if chord > 0.1 else 1.0
    return (round(dist, 1), round(si, 2))


def point_in_cerca(lat: float, lng: float, cerca: dict[str, Any], buffer_m: float = 0.0) -> bool:
    """Verifica se (lat, lng) está dentro de uma cerca (circle ou polygon), opcionalmente com margem interna."""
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
        radius_m = float(cerca.get("raio_metros") or geo_json.get("radius") or 100.0)
        if c_lat is None or c_lng is None:
            return False
        eff_radius = max(10.0, radius_m - buffer_m) if buffer_m > 0 else radius_m
        return (haversine_km(lat, lng, float(c_lat), float(c_lng)) * 1000.0) <= eff_radius

    if geo_tipo == "polygon":
        pts = _extract_polygon_points(geo_json.get("coordinates"))
        if pts and point_in_polygon(lat, lng, pts):
            if buffer_m <= 0:
                return True
            min_edge = min(_point_to_segment_m(lat, lng, pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
            return min_edge >= buffer_m
        return False

    # Fallback para raio padrão de 100m se só houver centro
    c_lat = cerca.get("lat_centro")
    c_lng = cerca.get("lng_centro")
    if c_lat is not None and c_lng is not None:
        eff_radius = max(10.0, 100.0 - buffer_m) if buffer_m > 0 else 100.0
        return (haversine_km(lat, lng, float(c_lat), float(c_lng)) * 1000.0) <= eff_radius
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
