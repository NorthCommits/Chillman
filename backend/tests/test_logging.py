import logging
import re

import pytest
from fastapi.testclient import TestClient

from app.core.logging import LogFields, configure_logging, safe_log
from app.core.settings import Settings


_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC  ")


def _lines(capsys) -> list[str]:
    out = capsys.readouterr().out
    return [line for line in out.splitlines() if line.strip()]


def _set_minimal_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHILMAN_HASH_SECRET", "x" * 64)
    monkeypatch.setenv("CHILMAN_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    monkeypatch.setenv("CHILMAN_ARCHIVE_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    monkeypatch.setenv("CHILMAN_ARCHIVE_BUCKET", "chilman-archive-test")
    monkeypatch.setenv("CHILMAN_MAIN_TABLE", "chilman-main-test")
    monkeypatch.setenv("CHILMAN_KEYS_TABLE", "chilman-keys-test")
    monkeypatch.setenv("CHILMAN_MODEL_ID", "openai/gpt-oss-20b")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("CHILMAN_LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("CHILMAN_LLM_API_KEY", "test-llm-key")


def test_line_carries_expected_fields(settings: Settings, capsys):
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
    [line] = _lines(capsys)
    assert _TIMESTAMP.match(line)
    assert "INFO  " in line
    assert "request_received" in line
    assert "route=/v1/chat/completions" in line
    assert "status=200" in line
    assert "duration=42ms" in line
    assert "request_id=req-1" in line
    assert "app_id=app-1" in line
    assert "masked_type_counts=PAN:1,PHONE:2" in line


def test_none_fields_are_omitted(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test")
    safe_log(logger, logging.INFO, "request_received", LogFields(request_id="req-1"))
    [line] = _lines(capsys)
    assert "request_id=req-1" in line
    assert "app_id=" not in line
    assert "status=" not in line
    assert "duration=" not in line


def test_empty_masked_counts_renders_none(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test")
    safe_log(logger, logging.INFO, "event", LogFields(request_id="r", masked_type_counts={}))
    [line] = _lines(capsys)
    assert "masked_type_counts=none" in line


def test_newline_values_are_escaped(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test")
    safe_log(logger, logging.INFO, "event", LogFields(request_id="a\nb\rc"))
    [line] = _lines(capsys)
    assert "request_id=a\\nb\\rc" in line
    assert "\n" not in line.replace("\\n", "")
    assert len(_lines(capsys)) == 0


def test_log_fields_rejects_extra_fields():
    with pytest.raises(ValueError):
        LogFields(request_id="req-1", unknown_field="x")  # type: ignore[call-arg]


def test_unstructured_fallback_names_logger_not_message(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test.unstructured")
    logger.warning("secret PAN ABCPE1234F in this message")
    [line] = _lines(capsys)
    assert "unstructured" in line
    assert "logger=chilman.test.unstructured" in line
    assert "ABCPE1234F" not in line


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
        contents = log_path.read_text()
        assert "file_write_test" in contents
        assert "request_id=req-f" in contents
    finally:
        _close_all_handlers()
        get_settings.cache_clear()


def test_exception_payload_never_reaches_any_output(tmp_path, monkeypatch, capfd):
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
        assert "unhandled_exception" in log_text
        assert "exception_class=RuntimeError" in log_text
        assert "status=500" in log_text
    finally:
        _close_all_handlers()
        get_settings.cache_clear()


def test_third_party_loggers_are_quieted(settings: Settings, capsys):
    configure_logging(settings)
    mangum = logging.getLogger("mangum")
    botocore = logging.getLogger("botocore")
    assert mangum.level == logging.WARNING
    assert botocore.level == logging.WARNING

    mangum.info("INFO line from mangum with ABCPE1234F")
    botocore.info("INFO line from botocore with ABCPE1234F")
    out = capsys.readouterr().out
    assert "INFO line" not in out
    assert "ABCPE1234F" not in out


def test_third_party_warnings_hide_message_text(settings: Settings, capsys):
    configure_logging(settings)
    logging.getLogger("mangum").warning("warning body ABCPE1234F")
    logging.getLogger("botocore").warning("warning body ABCPE1234F")
    lines = _lines(capsys)
    assert any("logger=mangum" in line for line in lines)
    assert any("logger=botocore" in line for line in lines)
    assert all("ABCPE1234F" not in line for line in lines)
    assert all("warning body" not in line for line in lines)


def test_log_fields_accept_provider_error_code(settings: Settings, capsys):
    configure_logging(settings)
    logger = logging.getLogger("chilman.test.aws")
    safe_log(logger, logging.WARNING, "chilman_error", LogFields(
        request_id="req-x",
        status=502,
        exception_class="ModelFailedError",
        provider_error_code="ThrottlingException",
    ))
    [line] = _lines(capsys)
    assert "provider_error_code=ThrottlingException" in line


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
            line for line in log_text.splitlines() if "request_completed" in line
        ]
        assert len(completion_lines) == 1
        line = completion_lines[0]
        assert "route=/v1/health" in line
        assert "status=200" in line
        assert re.search(r"duration=\d+ms", line)
        assert re.search(r"request_id=[0-9a-f]{16}", line)
    finally:
        _close_all_handlers()
        get_settings.cache_clear()
