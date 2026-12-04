from __future__ import annotations

from pathlib import Path

import pytest

from wikidados.config import load_settings


def test_load_settings_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("WIKIDADOS_BASE_URL", "WIKIDADOS_API_KEY", "WIKIDADOS_API_SECRET", "WIKIDADOS_TIMEOUT_SECONDS", "LOG_LEVEL"):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        'WIKIDADOS_BASE_URL="https://api-v2.wikidados.com.br/"\n'
        'WIKIDADOS_API_KEY="12345"\n'
        'WIKIDADOS_API_SECRET="secret-xyz"\n'
        'WIKIDADOS_TIMEOUT_SECONDS="10"\n',
        encoding="utf-8",
    )

    settings = load_settings(env_file)
    assert settings.base_url == "https://api-v2.wikidados.com.br"
    assert settings.api_key == "12345"
    assert settings.api_secret == "secret-xyz"
    assert settings.timeout_seconds == 10.0


def test_load_settings_raises_when_missing_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("WIKIDADOS_API_KEY", "WIKIDADOS_API_SECRET"):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text('WIKIDADOS_API_KEY="12345"\n', encoding="utf-8")

    with pytest.raises(ValueError, match="WIKIDADOS_API_SECRET"):
        load_settings(env_file)
