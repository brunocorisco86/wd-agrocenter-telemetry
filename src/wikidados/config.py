"""Carregamento minimalista de configurações via variáveis de ambiente e .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    base_url: str
    api_key: str
    api_secret: str
    timeout_seconds: float = 15.0
    log_level: str = "INFO"
    database_url: str = ""
    webhook_public_base_url: str = ""
    auth_secret: str = ""
    admin_bootstrap_password: str = ""


def _parse_env_file(path: Path) -> dict[str, str]:
    """Parser simples de .env (stdlib).

    # ponytail: parser stdlib sem interpolacao; trocar por pydantic-settings na Fase 2 se houver validacao complexa.
    """
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def load_settings(env_path: str | Path = ".env") -> Settings:
    file_vars = _parse_env_file(Path(env_path))

    def get(name: str, default: str | None = None) -> str:
        val = os.environ.get(name)
        if val is None:
            val = file_vars.get(name, default)
        if val is None or not str(val).strip():
            raise ValueError(f"Variável obrigatória ausente: {name}")
        return str(val).strip()

    def get_optional(name: str, default: str = "") -> str:
        val = os.environ.get(name)
        if val is None:
            val = file_vars.get(name, default)
        return str(val).strip()

    return Settings(
        base_url=get("WIKIDADOS_BASE_URL", "https://api-v2.wikidados.com.br").rstrip("/"),
        api_key=get("WIKIDADOS_API_KEY"),
        api_secret=get("WIKIDADOS_API_SECRET"),
        timeout_seconds=float(get("WIKIDADOS_TIMEOUT_SECONDS", "15")),
        log_level=get("LOG_LEVEL", "INFO").upper(),
        database_url=get_optional("DATABASE_URL"),
        webhook_public_base_url=get_optional("WEBHOOK_PUBLIC_BASE_URL").rstrip("/"),
        auth_secret=get_optional("AUTH_SECRET"),
        admin_bootstrap_password=get_optional("ADMIN_BOOTSTRAP_PASSWORD"),
    )
