"""Exportadores enxutos em stdlib (KMZ e XLSX) para pontos/eventos de KPIs."""

from __future__ import annotations

import html
import io
import zipfile
from typing import Any


def build_kmz(points: list[dict[str, Any]], title: str = "C.Vale Telemetria", as_line: bool = False) -> bytes:
    """Gera arquivo KMZ (KML compactado em ZIP) usando apenas stdlib."""
    placemarks: list[str] = []
    line_coords: list[str] = []
    for idx, p in enumerate(points, start=1):
        lat = p.get("lat")
        lng = p.get("lng")
        if lat is None or lng is None:
            continue
        line_coords.append(f"{lng},{lat},0")
        resp = str(p.get("associado_nome") or "").strip()
        ext = str(p.get("extensionista") or "").strip()
        if resp and ext:
            label_name = f"{idx} • {resp} (Ext: {ext})"
        elif resp:
            label_name = f"{idx} • {resp}"
        elif ext:
            label_name = f"{idx} • Ext: {ext}"
        else:
            label_name = str(idx)
        name = html.escape(label_name)
        uid_part = f"UID: {p['uid']} | " if p.get("uid") else ""
        placa_part = f"Placa: {p['placa']} | " if p.get("placa") else ""
        granja_part = f"Resp: {resp} | " if resp else ""
        ext_part = f"Ext: {ext} | " if ext else ""
        desc = html.escape(
            f"{placa_part}{uid_part}{granja_part}{ext_part}{p.get('label') or ''} | Vel: {round(float(p.get('velocidade') or 0), 1)} km/h | {p.get('occurred_at') or ''}"
        )
        placemarks.append(
            f"<Placemark><name>{name}</name><description>{desc}</description>"
            f"<Point><coordinates>{lng},{lat},0</coordinates></Point></Placemark>"
        )
    if as_line and len(line_coords) >= 2:
        placemarks.insert(
            0,
            f"<Placemark><name>{html.escape(title)} (Rota)</name>"
            f"<LineString><tessellate>1</tessellate><coordinates>{' '.join(line_coords)}</coordinates></LineString></Placemark>",
        )

    kml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        f"<Document><name>{html.escape(title)}</name>\n"
        + "\n".join(placemarks)
        + "\n</Document></kml>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("doc.kml", kml.encode("utf-8"))
    return buf.getvalue()


def _col_letter(idx: int) -> str:
    res = ""
    n = idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def build_xlsx(headers: list[str], rows: list[list[Any]], sheet_name: str = "KPIs") -> bytes:
    """Gera planilha .xlsx mínima válida usando apenas zipfile + XML stdlib."""
    all_rows = [headers, *rows]
    sheet_rows: list[str] = []
    for r_idx, row in enumerate(all_rows, start=1):
        cells: list[str] = []
        for c_idx, val in enumerate(row, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
            else:
                text = html.escape(str(val if val is not None else ""))
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        sheet_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData>'
        '</worksheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/package/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{html.escape(sheet_name[:31])}" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", rels.encode("utf-8"))
        zf.writestr("xl/workbook.xml", workbook.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml.encode("utf-8"))
    return buf.getvalue()
