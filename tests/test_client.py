from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from wikidados.client import WikiDadosClient, WikiDadosError
from wikidados.config import Settings


class _FakeResponse:
    def __init__(self, body: Any, status: int = 200) -> None:
        self._raw = json.dumps(body).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _settings() -> Settings:
    return Settings(
        base_url="https://api-v2.wikidados.com.br",
        api_key="test-key",
        api_secret="test-secret",
        timeout_seconds=5.0,
    )


def test_listar_cercas_sends_auth_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(req: urllib.request.Request, timeout: float) -> _FakeResponse:
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["timeout"] = timeout
        return _FakeResponse({"total": 1, "cercas": [{"_id": "c1"}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = WikiDadosClient(_settings())
    result = client.listar_cercas()

    assert result == {"total": 1, "cercas": [{"_id": "c1"}]}
    assert captured["url"] == "https://api-v2.wikidados.com.br/cerca/lista"
    assert captured["method"] == "GET"
    assert captured["headers"]["api-key"] == "test-key"
    assert captured["headers"]["api-secret"] == "test-secret"
    assert captured["timeout"] == 5.0


def test_http_error_raises_wikidados_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: float) -> _FakeResponse:
        raise urllib.error.HTTPError(
            url=req.full_url,
            code=409,
            msg="Conflict",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error": "descricao duplicada"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = WikiDadosClient(_settings())
    with pytest.raises(WikiDadosError) as exc_info:
        client.listar_entregas_sequenciadas()

    assert exc_info.value.status_code == 409
    assert "descricao duplicada" in exc_info.value.body
