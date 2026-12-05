from __future__ import annotations

from wikidados.geo import classify_cerca_role, haversine_km, point_in_cerca, sinuosity_adjusted_km


def test_haversine_km_known_distance() -> None:
    # Palotina -> Toledo (~40 km)
    d = haversine_km(-24.283, -53.840, -24.713, -53.743)
    assert 45.0 < d < 55.0


def test_point_in_cerca_circle_and_polygon() -> None:
    circle = {
        "geo_tipo": "circle",
        "lat_centro": -24.28,
        "lng_centro": -53.84,
        "raio_metros": 200.0,
        "geo_json": {"tipo": "circle", "radius": 200},
    }
    assert point_in_cerca(-24.2805, -53.8405, circle) is True
    assert point_in_cerca(-24.30, -53.84, circle) is False

    polygon = {
        "geo_tipo": "polygon",
        "geo_json": {
            "tipo": "polygon",
            "coordinates": [
                {"lat": -24.0, "lng": -53.0},
                {"lat": -24.0, "lng": -54.0},
                {"lat": -25.0, "lng": -54.0},
                {"lat": -25.0, "lng": -53.0},
            ],
        },
    }
    assert point_in_cerca(-24.5, -53.5, polygon) is True
    assert point_in_cerca(-23.5, -53.5, polygon) is False


def test_classify_cerca_role_balancas_e_zonas_internas() -> None:
    assert classify_cerca_role("BALANCA - RACAO C.VALE", "FABRICAS DE RAÇÃO") == "balanca"
    assert classify_cerca_role("BALANCA 2 - ABATEDOURO C043 - CARGA VIVA", "ABATEDOUROS") == "balanca"
    assert classify_cerca_role("ESPERA DE AVES - C043 - PALOTINA", "ABATEDOUROS") == "zona_interna"
    assert classify_cerca_role("LINHAS ABATE - C043 - PALOTINA", "ABATEDOUROS") == "zona_interna"
    assert classify_cerca_role("GS PNEUS E BORRACHARIA - PALOTINA", "MANUTENCAO") == "poi"
    assert classify_cerca_role("N101", "AVICULTURA") == "granja"


def test_poi_buffer_50m_and_sinuosity() -> None:
    circle = {"geo_tipo": "circle", "lat_centro": -24.28, "lng_centro": -53.84, "raio_metros": 100.0}
    # ~78m from center: inside normal 100m, outside with 50m entry buffer (eff 50m)
    assert point_in_cerca(-24.2807, -53.84, circle) is True
    assert point_in_cerca(-24.2807, -53.84, circle, buffer_m=50.0) is False

    # Zig-zag GPS jitter (<30m lateral) along a ~2.2km straight line should be smoothed
    pts = [(-24.2800, -53.8400), (-24.2850, -53.8402), (-24.2900, -53.8398), (-24.2950, -53.8402), (-24.3000, -53.8400)]
    km, si = sinuosity_adjusted_km(pts, epsilon_km=0.05)
    assert km == 2.2
    assert si == 1.0
