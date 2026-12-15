"""Structured logs: JSON lines with request ID, one access line per request, no bodies."""

import json
import logging

from fastapi.testclient import TestClient

from backend.logging_config import JsonFormatter, configure_logging, request_id_var
from backend.main import app

client = TestClient(app)


def test_json_formatter_emits_the_documented_fields():
    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord("credit_risk.api", logging.WARNING, __file__, 1, "hello %s", ("world",), None)
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert set(line) == {"timestamp", "level", "logger", "message", "request_id"}
    assert (line["level"], line["logger"], line["message"], line["request_id"]) == ("WARNING", "credit_risk.api", "hello world", "req-123")


def test_one_access_line_per_request_without_bodies(caplog):
    with caplog.at_level(logging.INFO, logger="credit_risk.access"):
        client.post("/assess", headers={"X-Request-ID": "trace-1"}, json={"AMT_INCOME_TOTAL": 123456789, "AMT_CREDIT": -1})
    lines = [r for r in caplog.records if r.name == "credit_risk.access"]
    assert len(lines) == 1
    line = lines[0]
    assert (line.method, line.path, line.status) == ("POST", "/assess", 422) and line.duration_ms >= 0
    assert "123456789" not in line.getMessage() and "123456789" not in json.dumps(line.__dict__, default=str)


def test_json_format_is_switchable_by_environment(capsys, monkeypatch):
    monkeypatch.setenv("LOG_FORMAT", "json")
    try:
        configure_logging()
        logging.getLogger("credit_risk.test").error("structured")
        out = capsys.readouterr().out.strip().splitlines()[-1]
        assert json.loads(out)["message"] == "structured"
        configure_logging("plain")
        logging.getLogger("credit_risk.test").error("plain text")
        assert "plain text" in capsys.readouterr().out.strip().splitlines()[-1]
    finally:
        configure_logging("plain")
