"""Parser enxuto (stdlib) de planilhas MTech (.xlsx e .csv) para auditoria MDM."""

from __future__ import annotations

import csv
import io
import zipfile
import xml.etree.ElementTree as ET
from typing import Any


def _to_float(raw: str) -> float | None:
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_active_row(norm: dict[str, str]) -> bool:
    if "ativo" not in norm or norm["ativo"] == "":
        return True
    return norm["ativo"].strip().lower() in {"verdadeiro", "true", "1", "sim", "s"}


def _aggregate_mtech_rows(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Aplica regras de negócio MTech:
    - Considerar somente linhas onde Ativo = 'Verdadeiro'.
    - Desconsiderar aviários onde Número do Núcleo é vazio.
    - Fazenda = número do aviário; Nome Fazenda = proprietário; Área = área construída.
    - Agrupa 1:1 por Número do Núcleo (int).
    """
    grouped: dict[int, dict[str, Any]] = {}
    for row in rows:
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not _is_active_row(norm):
            continue
        nuc_raw = (
            norm.get("número do núcleo")
            or norm.get("numero do nucleo")
            or norm.get("nucleo")
            or norm.get("núcleo")
            or ""
        )
        digits = "".join(ch for ch in nuc_raw if ch.isdigit())
        if not digits:
            continue
        nucleo = int(digits)
        nome = norm.get("nome fazenda") or norm.get("nome") or norm.get("granja") or ""
        municipio = norm.get("nome cidade") or norm.get("municipio") or norm.get("município") or norm.get("cidade") or ""
        area = _to_float(norm.get("área") or norm.get("area") or "0") or 0.0
        cap = int(_to_float(norm.get("capacidade cabeças") or norm.get("capacidade cabecas") or "0") or 0)
        bp_assoc = norm.get("código bp associado") or norm.get("codigo bp associado") or ""
        bp_prop = norm.get("código bp propriedade") or norm.get("codigo bp propriedade") or ""
        tipo_av = norm.get("tipo de aviário") or norm.get("tipo de aviario") or norm.get("tipo fazenda") or ""
        ext = norm.get("extensionista") or ""
        lat = _to_float(norm.get("latitude") or norm.get("lat") or "")
        lng = _to_float(norm.get("longitude") or norm.get("lng") or norm.get("lon") or "")

        rec = grouped.get(nucleo)
        if not rec:
            grouped[nucleo] = {
                "nucleo": nucleo,
                "nome": nome,
                "municipio": municipio,
                "qtd_aviarios": 1,
                "area_total": round(area, 2),
                "capacidade_cabecas": cap,
                "codigo_bp_associado": bp_assoc,
                "codigo_bp_propriedade": bp_prop,
                "tipo_aviario": tipo_av,
                "extensionista": ext,
                "lat": lat,
                "lng": lng,
            }
        else:
            rec["qtd_aviarios"] += 1
            rec["area_total"] = round(rec["area_total"] + area, 2)
            rec["capacidade_cabecas"] += cap
            if not rec["nome"] and nome:
                rec["nome"] = nome
            if not rec["extensionista"] and ext:
                rec["extensionista"] = ext
            if rec["lat"] is None and lat is not None:
                rec["lat"] = lat
            if rec["lng"] is None and lng is not None:
                rec["lng"] = lng
    return list(grouped.values())


def parse_mtech_csv(csv_text: str) -> list[dict[str, Any]]:
    raw = csv_text.lstrip("\ufeff").strip()
    if not raw:
        return []
    delim = ";" if ";" in raw.splitlines()[0] else ","
    reader = csv.DictReader(io.StringIO(raw), delimiter=delim)
    return _aggregate_mtech_rows(list(reader))


def parse_mtech_xlsx(xlsx_bytes: bytes) -> list[dict[str, Any]]:
    """Lê a primeira aba de um arquivo .xlsx usando apenas stdlib (zipfile + xml)."""
    ns_uri = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns = {"s": ns_uri}
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("s:si", ns):
                strings.append("".join(t.text or "" for t in si.iter(f"{{{ns_uri}}}t")))
        sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))

    raw_rows: list[dict[str, str]] = []
    headers: dict[str, str] = {}
    for idx, row_el in enumerate(sheet_root.findall(".//s:row", ns)):
        col_vals: dict[str, str] = {}
        for cell in row_el.findall("s:c", ns):
            col = "".join(ch for ch in cell.attrib.get("r", "") if ch.isalpha())
            ctype = cell.attrib.get("t", "")
            val_el = cell.find("s:v", ns)
            if val_el is not None and val_el.text is not None:
                col_vals[col] = strings[int(val_el.text)] if ctype == "s" else val_el.text
        if idx == 0:
            headers = col_vals
            continue
        named = {headers[col]: val for col, val in col_vals.items() if col in headers}
        if named:
            raw_rows.append(named)
    return _aggregate_mtech_rows(raw_rows)
