"""Geração enxuta (stdlib) de favicon SVG e ícones PNG do PWA na paleta C.Vale."""

from __future__ import annotations

import struct
import zlib

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0047AB"/>
  <rect x="3" y="3" width="58" height="58" rx="11" fill="none" stroke="#D4A017" stroke-width="2.5"/>
  <path d="M32 13c-8.3 0-15 6.7-15 15 0 11.2 15 24 15 24s15-12.8 15-24c0-8.3-6.7-15-15-15z" fill="#FFFFFF"/>
  <circle cx="32" cy="28" r="6" fill="#0047AB"/>
  <path d="M22 18a14 14 0 0 1 20 0" fill="none" stroke="#00A8E8" stroke-width="3" stroke-linecap="round"/>
</svg>
"""


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def build_cvale_icon_png(size: int = 192) -> bytes:
    """Gera ícone PNG RGBA minimalista (Azul Cobalto + borda Ouro Velho + pino Branco/Ciano)."""
    cobalt = (0, 71, 171, 255)
    gold = (212, 160, 23, 255)
    white = (255, 255, 255, 255)
    cyan = (0, 168, 232, 255)

    cx = size / 2.0
    cy_pin = size * 0.44
    r_outer = size * 0.23
    r_inner = size * 0.095
    border = max(3, int(size * 0.045))

    rows: list[bytes] = []
    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            in_border = x < border or x >= size - border or y < border or y >= size - border
            px = gold if in_border else cobalt

            dx = x - cx
            dy = y - cy_pin
            dist = (dx * dx + dy * dy) ** 0.5
            # Pino circular + ponta inferior
            in_head = dist <= r_outer
            in_tip = (cy_pin <= y <= size * 0.80) and (abs(dx) <= r_outer * max(0.0, 1.0 - (y - cy_pin) / (size * 0.36)))
            if in_head or in_tip:
                px = white
            if dist <= r_inner:
                px = cyan
            row.extend(px)
        rows.append(bytes(row))

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(b"".join(rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
