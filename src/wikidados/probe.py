"""Smoke test gentil (somente leitura) para validar credenciais e volume básico na API WikiDados.

Executa exatamente 3 requisições GET leves com intervalo de 1s entre elas, sem retries nem loops,
para não gerar overhead no sistema da WikiDados.
"""

from __future__ import annotations

import json
import time
from typing import Any

from .client import WikiDadosClient, WikiDadosError
from .config import load_settings
from .logging_config import configure_logging


def _summarize(payload: Any) -> dict[str, Any]:
    if isinstance(payload, list):
        sample_keys = sorted(payload[0].keys()) if payload and isinstance(payload[0], dict) else []
        return {"type": "list", "count": len(payload), "sample_keys": sample_keys}
    if isinstance(payload, dict):
        summary: dict[str, Any] = {"type": "dict", "keys": sorted(payload.keys())}
        for k, v in payload.items():
            if isinstance(v, list):
                summary[f"{k}_count"] = len(v)
                if v and isinstance(v[0], dict):
                    summary[f"{k}_sample_keys"] = sorted(v[0].keys())
        return summary
    return {"type": type(payload).__name__}


def main() -> int:
    settings = load_settings()
    logger = configure_logging(settings.log_level)
    client = WikiDadosClient(settings)

    checks = [
        ("ativo_resumo", client.listar_ativos_resumo),
        ("cerca_lista", client.listar_cercas),
        ("entrega_sequenciada", client.listar_entregas_sequenciadas),
    ]

    report: dict[str, Any] = {}
    for idx, (name, fn) in enumerate(checks):
        if idx > 0:
            time.sleep(1.0)
        try:
            data = fn()
            report[name] = {"ok": True, "summary": _summarize(data)}
        except WikiDadosError as exc:
            report[name] = {"ok": False, "status": exc.status_code, "error": exc.body[:200]}
        except Exception as exc:  # pragma: no cover - fallback defensivo de rede
            report[name] = {"ok": False, "error": str(exc)}

    logger.info("wikidados_probe_completed", extra={"report": report})
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all(item.get("ok") for item in report.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
