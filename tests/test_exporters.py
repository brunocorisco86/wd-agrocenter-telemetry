from __future__ import annotations

import io
import zipfile

from wikidados.exporters import build_kmz, build_xlsx
from wikidados.mdm import parse_mtech_xlsx


def test_build_kmz_produces_valid_kml_zip() -> None:
    raw = build_kmz(
        [
            {"placa": "ABC1D23", "uid": "11111111-aaaa", "lat": -24.28, "lng": -53.84, "velocidade": 50, "label": "Em rota"},
            {"placa": "ABC1D23", "uid": "11111111-aaaa", "lat": -24.29, "lng": -53.85, "velocidade": 0, "label": "N101", "associado_nome": "JOAO DEMO", "extensionista": "MARIA EXT"},
        ],
        as_line=True,
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        assert "doc.kml" in zf.namelist()
        kml = zf.read("doc.kml").decode("utf-8")
        assert "<name>1</name>" in kml
        assert "<name>2 • JOAO DEMO (Ext: MARIA EXT)</name>" in kml
        assert "UID: 11111111-aaaa" in kml
        assert "ABC1D23" in kml
        assert "-53.84,-24.28,0" in kml


def test_build_xlsx_produces_valid_open_xml_zip() -> None:
    raw = build_xlsx(["Placa", "Velocidade"], [["ABC1D23", 55.5]])
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        assert "xl/worksheets/sheet1.xml" in zf.namelist()
        xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "ABC1D23" in xml
        assert "55.5" in xml
