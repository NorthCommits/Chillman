import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.core.logging import LogFields, configure_logging, safe_log
from app.core.settings import Settings


def _read_json_lines(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def _set_minimal_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHILMAN_HASH_SECRET", "x" * 64)
    monkeypatch.setenv("CHILMAN_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    monkeypatch.setenv("CHILMAN_ARCHIVE_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    monkeypatch.setenv("CHILMAN_ARCHIVE_BUCKET", "chilman-archive-test")
    monkeypatch.setenv("CHILMAN_MAIN_TABLE", "chilman-main-test")
    monkeypatch.setenv("CHILMAN_KEYS_TABLE", "chilman-keys-test")
    monkeypatch.setenv("CHILMAN_MODEL_ID", "openai.gpt-oss-20b-1:0")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")


def test_json_line_carries_expected_fields(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test")
    safe_log(logger, logging.INFO, "request_received", LogFields(
        request_id="req-1",
        app_id="app-1",
        route="/v1/chat/completions",
        status=200,
        duration_ms=42,
        masked_type_counts={"PAN": 1, "PHONE": 2},
    ))
    [record] = _read_json_lines(capsys)
    assert record["event"] == "request_received"
    assert record["request_id"] == "req-1"
    assert record["app_id"] == "app-1"
    assert record["route"] == "/v1/chat/completions"
    assert record["status"] == 200
    assert record["duration_ms"] == 42
    assert record["masked_type_counts"] == {"PAN": 1, "PHONE": 2}
    assert record["level"] == "INFO"
    assert "time" in record


def test_none_fields_are_omitted(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test")
    safe_log(logger, logging.INFO, "request_received", LogFields(request_id="req-1"))
    [record] = _read_json_lines(capsys)
    assert record["request_id"] == "req-1"
    assert "app_id" not in record
    assert "status" not in record


def test_log_fields_rejects_extra_fields():
    with pytest.raises(ValueError):
        LogFields(request_id="req-1", unknown_field="x")  # type: ignore[call-arg]


def test_pan_in_request_body_does_not_reach_logs(settings: Settings, client, capsys):
    configure_logging(settings)
    client.get("/v1/health")
    out = capsys.readouterr().out
    assert "ABCPE1234F" not in out
    assert "2341 2341 2346" not in out


def _close_all_handlers() -> None:
    for name in ("", "chilman", "uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
        lg = logging.getLogger(name)
        for handler in list(lg.handlers):
            lg.removeHandler(handler)
            handler.close()


def test_rotating_file_handler_attaches_when_path_set(tmp_path, monkeypatch, capsys):
    _set_minimal_env(monkeypatch)
    log_path = tmp_path / "chilman.log"
    monkeypatch.setenv("CHILMAN_LOG_FILE", str(log_path))
    from app.core.settings import get_settings
    get_settings.cache_clear()
    settings = get_settings()
    configure_logging(settings)
    try:
        logger = logging.getLogger("chilman.test.rotate")
        safe_log(logger, logging.INFO, "file_write_test", LogFields(request_id="req-f"))
        assert log_path.exists()
        assert "file_write_test" in log_path.read_text()
    finally:
        _close_all_handlers()
        get_settings.cache_clear()


def test_pan_in_exception_never_reaches_any_output(tmp_path, monkeypatch, capfd):
    _set_minimal_env(monkeypatch)
    log_path = tmp_path / "chilman.log"
    monkeypatch.setenv("CHILMAN_LOG_FILE", str(log_path))
    from app.core.settings import get_settings
    get_settings.cache_clear()
    from app.main import create_app
    app = create_app()

    @app.get("/_boom")
    def boom():
        raise RuntimeError("submitted PAN ABCPE1234F failed")

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/_boom")

        assert response.status_code == 500
        assert "ABCPE1234F" not in response.text
        body = response.json()
        assert body["error"] == "internal_error"
        assert "request_id" in body
        assert "ABCPE1234F" not in body["request_id"]

        captured = capfd.readouterr()
        assert "ABCPE1234F" not in captured.out
        assert "ABCPE1234F" not in captured.err
        assert log_path.exists()
        log_text = log_path.read_text()
        assert "ABCPE1234F" not in log_text
        assert '"event":"unhandled_exception"' in log_text
        assert '"exception_class":"RuntimeError"' in log_text
        assert '"status":500' in log_text
    finally:
        _close_all_handlers()
        get_settings.cache_clear()


def test_request_completed_log_uses_route_template(tmp_path, monkeypatch, capfd):
    _set_minimal_env(monkeypatch)
    log_path = tmp_path / "chilman.log"
    monkeypatch.setenv("CHILMAN_LOG_FILE", str(log_path))
    from app.core.settings import get_settings
    get_settings.cache_clear()
    from app.main import create_app
    app = create_app()

    try:
        with TestClient(app) as client:
            response = client.get("/v1/health")

        assert response.status_code == 200
        log_text = log_path.read_text()
        completion_lines = [
            json.loads(line)
            for line in log_text.splitlines()
            if line.strip() and json.loads(line).get("event") == "request_completed"
        ]
        assert len(completion_lines) == 1
        record = completion_lines[0]
        assert record["route"] == "/v1/health"
        assert record["status"] == 200
        assert isinstance(record["duration_ms"], int)
        assert record["request_id"]
    finally:
        _close_all_handlers()
        get_settings.cache_clear()
