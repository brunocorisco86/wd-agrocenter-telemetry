from __future__ import annotations

from pathlib import Path

from wikidados.mdm import parse_mtech_bundle_xlsx, parse_mtech_csv, parse_mtech_xlsx


def test_parse_mtech_csv_skips_empty_nucleo_and_aggregates() -> None:
    csv_text = (
        "Fazenda;Nome Fazenda;Ativo;Área;Número do Núcleo;Nome Cidade;Latitude;Longitude\n"
        "AV1;JOAO SILVA;Verdadeiro;1200;101;PALOTINA;-24,28;-53,84\n"
        "AV2;JOAO SILVA;Verdadeiro;1500;101;PALOTINA;-24,28;-53,84\n"
        "AV3;INATIVO;Falso;900;102;PALOTINA;-24,29;-53,82\n"
        "AV4;SEM NUCLEO;Verdadeiro;1000;;PALOTINA;-24,30;-53,80\n"
    )
    items = parse_mtech_csv(csv_text)
    assert len(items) == 1
    assert items[0]["nucleo"] == 101
    assert items[0]["qtd_aviarios"] == 2
    assert items[0]["area_total"] == 2700.0
    assert items[0]["lat"] == -24.28


def test_parse_real_export_xlsx_if_present() -> None:
    xlsx_path = Path("data/raw/classificacao_aviarios/export.xlsx")
    if not xlsx_path.is_file():
        return
    items = parse_mtech_xlsx(xlsx_path.read_bytes())
    assert 350 <= len(items) <= 423
    assert all(isinstance(i["nucleo"], int) and i["qtd_aviarios"] >= 1 for i in items)
    assert any(i["capacidade_cabecas"] > 0 for i in items)


def test_parse_real_dados_cadastrais_if_present() -> None:
    xlsx_path = Path("data/raw/dados_cadastrais/export DADOS CADASTRAIS.xlsx")
    if not xlsx_path.is_file():
        return
    bundle = parse_mtech_bundle_xlsx(xlsx_path.read_bytes())
    assert 350 <= len(bundle["granjas"]) <= 423
    assert len(bundle["aviarios"]) >= 1000
    assert any(g["extensionista"] for g in bundle["granjas"])
    assert any(a["capacidade_racao_kg"] > 0 for a in bundle["aviarios"])
