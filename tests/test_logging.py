from __future__ import annotations

import json
import logging

from wikidados.logging_config import JsonFormatter


def test_json_formatter_redacts_sensitive_fields() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="wikidados.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="auth_check",
        args=(),
        exc_info=None,
    )
    record.headers = {"api-key": "00000000000100", "api-secret": "super-secret", "Content-Type": "application/json"}
    record.api_secret = "another-secret"

    rendered = json.loads(formatter.format(record))
    assert rendered["message"] == "auth_check"
    assert rendered["extra"]["headers"]["api-key"] == "***REDACTED***"
    assert rendered["extra"]["headers"]["api-secret"] == "***REDACTED***"
    assert rendered["extra"]["headers"]["Content-Type"] == "application/json"
    assert rendered["extra"]["api_secret"] == "***REDACTED***"
