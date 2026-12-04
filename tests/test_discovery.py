from __future__ import annotations

from wikidados.discovery import (
    compute_cerca_center,
    extract_label,
    summarize_cercas,
    summarize_fleet,
)


def test_extract_label_handles_dict_and_string() -> None:
    assert extract_label({"_id": "1", "descricao": "AVICULTURA"}) == "AVICULTURA"
    assert extract_label("FABRICAS DE RAÇÃO") == "FABRICAS DE RAÇÃO"
    assert extract_label(None) == "(vazio)"
    assert extract_label({}) == "(vazio)"


def test_compute_cerca_center_circle_and_polygon() -> None:
    assert compute_cerca_center({"tipo": "circle", "coordinates": {"lat": -24.3, "lng": -53.8}}) == (-24.3, -53.8)
    assert compute_cerca_center({"tipo": "circle", "coordinates": [-24.3, -53.8]}) == (-24.3, -53.8)
    poly = {
        "tipo": "polygon",
        "coordinates": [
            {"lat": -24.0, "lng": -53.0},
            {"lat": -24.0, "lng": -54.0},
            {"lat": -25.0, "lng": -54.0},
            {"lat": -25.0, "lng": -53.0},
        ],
    }
    assert compute_cerca_center(poly) == (-24.5, -53.5)
    assert compute_cerca_center(None) is None


def test_summarize_fleet_and_cercas() -> None:
    ativos = [
        {"_id": "a1", "situacao": {"descricao": "DISPONÍVEL"}, "categoria": {"descricao": "VEÍCULO"}, "seriais": ["s1", "s2"]},
        {"_id": "a2", "situacao": {"descricao": "DESCOMISSIONADO"}, "categoria": {"descricao": "VEÍCULO"}, "seriais": []},
    ]
    cercas = [
        {"_id": "c1", "categoria": "FABRICAS DE RAÇÃO", "geoPosicao": {"tipo": "circle", "coordinates": {"lat": -24.3, "lng": -53.8}}},
        {"_id": "c2", "categoria": "AVICULTURA", "geoPosicao": {"tipo": "polygon", "coordinates": [{"lat": -24.4, "lng": -53.9}, {"lat": -24.6, "lng": -53.7}]}},
    ]

    fleet = summarize_fleet(ativos)
    assert fleet["total_ativos"] == 2
    assert fleet["com_serial"] == 1
    assert fleet["sem_serial"] == 1
    assert fleet["multi_serial"] == 1
    assert fleet["por_situacao"] == {"DISPONÍVEL": 1, "DESCOMISSIONADO": 1}

    geo = summarize_cercas(cercas)
    assert geo["total_cercas"] == 2
    assert geo["com_centro_resolvido"] == 2
    assert geo["por_categoria"] == {"FABRICAS DE RAÇÃO": 1, "AVICULTURA": 1}
    assert geo["por_geo_tipo"] == {"circle": 1, "polygon": 1}
