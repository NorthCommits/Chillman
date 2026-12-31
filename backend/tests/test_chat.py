import logging

import pytest

from app.core.errors import ModelFailedError, ModelTimeoutError

PAN = "ABCPE1234F"


def test_model_never_sees_identifier(app_client, consented_headers, fake_model):
    fake_model.reply_with("Noted <PAN_1>")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    assert response.status_code == 200, response.text
    assert PAN not in str(fake_model.received)
    assert response.json()["choices"][0]["message"]["content"] == f"Noted {PAN}"


def test_system_message_is_masked(app_client, consented_headers, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [
                {"role": "system", "content": f"instructions with PAN {PAN}"},
                {"role": "user", "content": "hello"},
            ]
        },
    )
    assert response.status_code == 200, response.text
    seen = fake_model.received[0]
    system_content = next(m.content for m in seen if m.role == "system")
    assert PAN not in system_content
    assert "<PAN_1>" in system_content


def test_assistant_message_is_masked(app_client, consented_headers, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [
                {"role": "user", "content": "earlier"},
                {"role": "assistant", "content": f"earlier PAN {PAN}"},
                {"role": "user", "content": "now what"},
            ]
        },
    )
    assert response.status_code == 200, response.text
    seen = fake_model.received[0]
    assistant_content = next(m.content for m in seen if m.role == "assistant").lower()
    assert PAN.lower() not in assistant_content
    assert "<pan_1>" in assistant_content


def test_user_typed_token_is_reserved_before_masking(app_client, consented_headers, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [
                {"role": "user", "content": "I previously got <PAN_1>"},
                {"role": "user", "content": f"now I send real PAN {PAN}"},
            ]
        },
    )
    assert response.status_code == 200, response.text
    seen = fake_model.received[0]
    joined = " ".join(m.content for m in seen)
    assert PAN not in joined
    assert "<PAN_1>" in joined
    assert "<PAN_2>" in joined


def test_reshaped_token_is_flagged_as_unknown(app_client, consented_headers, fake_model):
    fake_model.reply_with("here is <pan_1>")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    body = response.json()
    assert body["choices"][0]["message"]["content"] == "here is <pan_1>"
    assert "<pan_1>" in body["chilman"]["unknown_tokens"]


def test_empty_model_output_is_502(app_client, consented_access, fake_model):
    fake_model.raise_on_call = ModelFailedError(status_code=502, reason="empty_output")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 502
    body = response.json()
    assert body["reason"] == "empty_output"
    assert PAN not in response.text


def test_401_missing_authorization(app_client, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401
    assert fake_model.received == []


def test_401_wrong_bearer(app_client, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers={
            "Authorization": "Bearer not-a-real-key",
            "X-Chilman-Purpose": "support",
            "X-Chilman-User": "alice",
        },
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401
    assert fake_model.received == []


def test_401_malformed_authorization(app_client, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers={
            "Authorization": "token-without-bearer-prefix",
            "X-Chilman-Purpose": "support",
            "X-Chilman-User": "alice",
        },
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401


def test_429_rate_limit_writes_event(app_client, settings, aws, fake_model):
    from app.apps.keys import KeyStore
    from app.consent.store import ConsentStore
    from app.core.identity import hash_user

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-1", owner_id="dev-1", requests_per_minute=2)
    user_ref = "alice"
    user_hash = hash_user(settings.chilman_hash_secret, "app-1", user_ref)
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        user_hash, "support"
    )
    headers = {
        "Authorization": f"Bearer {api_key}",
        "X-Chilman-Purpose": "support",
        "X-Chilman-User": user_ref,
    }
    body = {"messages": [{"role": "user", "content": "hi"}]}
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 200
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 200
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 429

    from app.audit.events import EventStore
    stored = EventStore(aws.session, settings.chilman_main_table).for_user(user_hash)
    outcomes = [event.outcome.value for event in stored]
    assert outcomes.count("completed") == 2
    assert outcomes.count("blocked") == 1
    block_reasons = {event.block_reason.value for event in stored if event.outcome.value == "blocked"}
    assert block_reasons == {"rate_limited"}


def test_422_body_does_not_echo_request(app_client, consented_headers, caplog):
    caplog.set_level(logging.DEBUG)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [{"role": "system", "content": f"secret PAN {PAN}"}],
            "max_tokens": 9999,
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body == {"error": "bad_request", "request_id": body["request_id"]}
    assert PAN not in response.text
    for record in caplog.records:
        assert PAN not in record.getMessage()


def test_403_no_consent(app_client, settings, aws, fake_model):
    from app.apps.keys import KeyStore

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "X-Chilman-Purpose": "support",
        "X-Chilman-User": "alice",
    }
    response = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 403
    assert fake_model.received == []


def test_503_consent_store_failure(app_client, consented_headers, fake_model, monkeypatch):
    from app.consent.store import ConsentStore

    def boom(self, user_hash, purpose):
        raise RuntimeError("planted consent failure")

    monkeypatch.setattr(ConsentStore, "is_granted", boom)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 503
    assert response.json()["reason"] == "consent_failed"
    assert fake_model.received == []


def test_503_detection_failure(app_client, consented_headers, fake_model, monkeypatch):
    from app.detect.rules import RuleDetector

    def boom(self, text):
        raise RuntimeError(f"planted PAN {PAN} in the exception")

    monkeypatch.setattr(RuleDetector, "detect", boom)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    assert response.status_code == 503
    assert response.json()["reason"] == "detection_failed"
    assert fake_model.received == []
    assert PAN not in response.text


def test_503_vault_failure(app_client, consented_headers, fake_model, monkeypatch):
    from app.vault.vault import Vault

    def boom(self, *args, **kwargs):
        raise RuntimeError("planted vault failure")

    monkeypatch.setattr(Vault, "save", boom)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    assert response.status_code == 503
    assert response.json()["reason"] == "vault_failed"
    assert fake_model.received == []


def test_503_archive_failure(app_client, consented_headers, fake_model, monkeypatch):
    from app.archive.writer import ArchiveWriter

    def boom(self, record):
        raise RuntimeError("planted archive failure")

    monkeypatch.setattr(ArchiveWriter, "write", boom)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    assert response.status_code == 503
    assert response.json()["reason"] == "archive_failed"
    assert fake_model.received == []


def test_502_restore_failure_returns_bounded_body(
    app_client, consented_headers, fake_model, monkeypatch
):
    from app.core import pipeline as pipeline_module

    def boom(text, mappings, reserved):
        raise RuntimeError("planted restore failure")

    monkeypatch.setattr(pipeline_module, "restore", boom)
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
    assert response.status_code == 502
    body = response.json()
    assert body["reason"] == "restore_failed"
    assert set(body.keys()) == {"error", "reason", "request_id"}


def test_504_model_timeout(app_client, consented_headers, fake_model):
    fake_model.raise_on_call = ModelTimeoutError(status_code=504, reason="model_timeout")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 504


def test_502_model_error(app_client, consented_headers, fake_model):
    fake_model.raise_on_call = ModelFailedError(status_code=502, reason="model_error")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 502


def test_chilman_error_log_carries_aws_code_without_message(
    settings, app_client, consented_headers, fake_model, capfd
):
    from app.core.logging import configure_logging
    configure_logging(settings)
    body_sentinel = "chatbodysentinel747"
    fake_model.raise_on_call = ModelFailedError(
        status_code=502,
        reason="model_error",
        provider_error_code="ValidationException",
    )
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": body_sentinel}]},
    )
    assert response.status_code == 502
    assert "ValidationException" not in response.text

    out = capfd.readouterr().out
    chilman_error_lines = [line for line in out.splitlines() if "chilman_error" in line]
    assert chilman_error_lines, out
    line = chilman_error_lines[-1]
    assert "provider_error_code=ValidationException" in line
    assert "exception_class=ModelFailedError" in line
    assert "status=502" in line
    assert body_sentinel not in line
    assert "model_error" not in line


@pytest.mark.parametrize("bad_header,value", [
    ("X-Chilman-Purpose", "bad#purpose"),
    ("X-Chilman-Purpose", "UPPERCASE"),
    ("X-Chilman-User", "bad#user"),
    ("X-Chilman-User", "A" * 129),
])
def test_422_bad_header_value(app_client, consented_headers, bad_header, value):
    headers = dict(consented_headers)
    headers[bad_header] = value
    response = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("value", ["alice.smith_123-x", "ALLOWED-user.name_42", "a"])
def test_user_header_accepts_wider_chars(app_client, consented_access, fake_model, value, settings, aws):
    from app.consent.store import ConsentStore
    from app.core.identity import hash_user

    user_hash = hash_user(settings.chilman_hash_secret, consented_access.app_id, value)
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        user_hash, "support"
    )
    headers = dict(consented_access.headers)
    headers["X-Chilman-User"] = value
    response = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200


def test_422_bad_session_header(app_client, consented_headers):
    headers = dict(consented_headers)
    headers["X-Chilman-Session"] = "bad#id"
    response = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 422


def test_accepts_valid_session_header(app_client, consented_headers, fake_model):
    headers = dict(consented_headers)
    headers["X-Chilman-Session"] = "ok-session-01"
    response = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200
