"""Cliente HTTP minimalista (stdlib urllib) para a API v2 da WikiDados."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any

from .config import Settings

logger = logging.getLogger("wikidados.client")


class WikiDadosError(RuntimeError):
    def __init__(self, status_code: int, path: str, body: str) -> None:
        super().__init__(f"WikiDados HTTP {status_code} em {path}: {body[:200]}")
        self.status_code = status_code
        self.path = path
        self.body = body


class WikiDadosClient:
    """Cliente enxuto para rotas da API v2 WikiDados.

    # ponytail: urllib.request sincrono sem pool; migrar para httpx AsyncClient na Fase 2 se houver concorrencia alta.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _headers(self) -> dict[str, str]:
        return {
            "api-key": self._settings.api_key,
            "api-secret": self._settings.api_secret,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self._settings.base_url}/{path.lstrip('/')}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url=url, data=data, headers=self._headers(), method=method.upper())

        started = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self._settings.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
                logger.info(
                    "wikidados_request_ok",
                    extra={"method": method.upper(), "path": path, "status": resp.status, "elapsed_ms": elapsed_ms},
                )
                return json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            logger.error(
                "wikidados_request_http_error",
                extra={"method": method.upper(), "path": path, "status": exc.code, "elapsed_ms": elapsed_ms},
            )
            raise WikiDadosError(exc.code, path, body) from exc

    # --- Rotas somente leitura (Fase 1 - Discovery) ---

    def listar_ativos_resumo(self) -> Any:
        return self.request("GET", "/ativo/resumo")

    def listar_cercas(self) -> Any:
        return self.request("GET", "/cerca/lista")

    def listar_entregas_sequenciadas(self) -> Any:
        return self.request("GET", "/entrega_sequenciada")

    def obter_entrega_sequenciada(self, entrega_id: str) -> Any:
        return self.request("GET", f"/entrega_sequenciada/{entrega_id}")

    # --- Rotas de escrita (Fase 2 - Voucher) ---

    def criar_entrega_sequenciada(self, payload: dict[str, Any]) -> Any:
        return self.request("POST", "/entrega_sequenciada", payload=payload)

    def criar_cerca(self, payload: dict[str, Any]) -> Any:
        return self.request("POST", "/cerca", payload=payload)
