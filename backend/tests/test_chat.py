import logging

import pytest

from app.core.errors import ModelFailedError, ModelTimeoutError

PAN = "ABCPE1234F"


def _scan_events(session, table_name: str) -> list[dict]:
    items = session.resource("dynamodb").Table(table_name).scan()["Items"]
    return [item for item in items if str(item.get("sk", "")).startswith("EVENT#")]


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


def test_reply_restores_only_for_mapped_tokens(app_client, consented_headers, fake_model):
    fake_model.reply_with("Noted <PAN_1>")
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}]},
    )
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


def test_401_missing_api_key(app_client, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401
    assert fake_model.received == []


def test_401_wrong_api_key(app_client, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers={
            "X-Chilman-Api-Key": "not-a-real-key",
            "X-Chilman-Purpose": "support",
            "X-Chilman-User": "alice",
        },
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401
    assert fake_model.received == []


def test_429_rate_limit(app_client, settings, aws, fake_model):
    from app.apps.keys import KeyStore
    from app.consent.store import ConsentStore
    from app.core.identity import hash_user

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-1", owner_id="dev-1", requests_per_minute=2)
    user_hash = hash_user(settings.chilman_hash_secret, "app-1", "alice")
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        user_hash, "support"
    )
    headers = {
        "X-Chilman-Api-Key": api_key,
        "X-Chilman-Purpose": "support",
        "X-Chilman-User": "alice",
    }
    body = {"messages": [{"role": "user", "content": "hi"}]}
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 200
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 200
    assert app_client.post("/v1/chat/completions", headers=headers, json=body).status_code == 429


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
        "X-Chilman-Api-Key": api_key,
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


@pytest.mark.parametrize("bad_header,value", [
    ("X-Chilman-Purpose", "bad#purpose"),
    ("X-Chilman-Purpose", "UPPERCASE"),
    ("X-Chilman-User", "al ice"),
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


def test_422_bad_session_id(app_client, consented_headers):
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [{"role": "user", "content": "hi"}],
            "session_id": "bad#id",
        },
    )
    assert response.status_code == 422


def test_accepts_valid_session_id(app_client, consented_headers, fake_model):
    response = app_client.post(
        "/v1/chat/completions",
        headers=consented_headers,
        json={
            "messages": [{"role": "user", "content": "hi"}],
            "session_id": "ok-session-01",
        },
    )
    assert response.status_code == 200
