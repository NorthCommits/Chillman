import logging
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_model_client, get_playground_throttle_store
from app.core.errors import ModelFailedError, ModelTimeoutError
from app.core.settings import get_settings
from app.llm.client import ChatMessage, ModelReply
from app.main import create_app


@dataclass
class _PermissiveThrottleStore:
    def consume_ip(self, ip_hash: str) -> bool:
        return True

    def consume_model_call(self) -> bool:
        return True


PAN_TEXT = "My PAN is ABCPE1234F"
PAN_VALUE = "ABCPE1234F"


@dataclass
class FakePlaygroundModel:
    reply_text: str = "ok"
    input_tokens: int = 1
    output_tokens: int = 1
    raise_on_call: Exception | None = None
    calls: list[tuple[list[ChatMessage], int]] = field(default_factory=list)

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply:
        self.calls.append((list(messages), max_output_tokens))
        if self.raise_on_call is not None:
            raise self.raise_on_call
        return ModelReply(
            text=self.reply_text,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
        )


@pytest.fixture
def fake_playground_model() -> FakePlaygroundModel:
    return FakePlaygroundModel()


@pytest.fixture
def playground_client(settings, fake_playground_model) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_model_client] = lambda: fake_playground_model
    app.dependency_overrides[get_playground_throttle_store] = (
        lambda: _PermissiveThrottleStore()
    )
    return TestClient(app)


def test_detects_pan_and_masks_without_calling_model(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": False}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["detections"] == [
        {"identifier_type": "PAN", "start": 10, "end": 20, "token": "<PAN_1>"}
    ]
    assert body["reply_masked"] is None
    assert body["reply_restored"] is None
    assert body["model_error"] is None
    assert fake_playground_model.calls == []


def test_uses_model_and_restores_reply(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    fake_playground_model.reply_text = "Received <PAN_1>"
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["reply_masked"] == "Received <PAN_1>"
    assert body["reply_restored"] == "Received ABCPE1234F"
    assert body["model_error"] is None
    assert PAN_VALUE not in str(fake_playground_model.calls)


def test_model_timeout_still_returns_masked_text(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    fake_playground_model.raise_on_call = ModelTimeoutError(
        status_code=504, reason="model_timeout"
    )
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["reply_masked"] is None
    assert body["reply_restored"] is None
    assert body["model_error"] == "model_timeout"


def test_model_failure_returns_masked_text_with_model_error(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    fake_playground_model.raise_on_call = ModelFailedError(
        status_code=502, reason="model_error"
    )
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["model_error"] == "model_error"


def test_unknown_model_exception_maps_to_model_error(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    fake_playground_model.raise_on_call = RuntimeError("boom")
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["model_error"] == "model_error"


def test_preexisting_token_is_preserved_and_pan_gets_next_number(
    playground_client: TestClient,
) -> None:
    response = playground_client.post(
        "/v1/playground/run",
        json={"text": "<PAN_1> and ABCPE1234F", "use_model": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "<PAN_1> and <PAN_2>"
    assert body["detections"] == [
        {"identifier_type": "PAN", "start": 12, "end": 22, "token": "<PAN_2>"}
    ]


def test_devanagari_aadhaar_offsets_slice_back_to_original(
    playground_client: TestClient,
) -> None:
    aadhaar = "२३४१२३४१२३४६"
    text = f"आधार {aadhaar}"
    response = playground_client.post(
        "/v1/playground/run", json={"text": text, "use_model": False}
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["detections"]) == 1
    detection = body["detections"][0]
    assert detection["identifier_type"] == "AADHAAR"
    assert text[detection["start"] : detection["end"]] == aadhaar
    assert body["masked_text"] == f"आधार {detection['token']}"


def test_text_over_limit_returns_422_without_echoing_input(
    playground_client: TestClient,
) -> None:
    payload_text = "a" * 1001
    response = playground_client.post(
        "/v1/playground/run", json={"text": payload_text, "use_model": False}
    )
    assert response.status_code == 422
    assert payload_text not in response.text


def test_no_aws_clients_are_touched(
    settings, fake_playground_model, monkeypatch: pytest.MonkeyPatch
) -> None:
    import boto3

    def _boom(*args, **kwargs):
        raise AssertionError("boto3 client must not be created in playground")

    monkeypatch.setattr(boto3.Session, "client", _boom)
    monkeypatch.setattr(boto3, "client", _boom)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_model_client] = lambda: fake_playground_model
    app.dependency_overrides[get_playground_throttle_store] = (
        lambda: _PermissiveThrottleStore()
    )
    client = TestClient(app)

    response = client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": False}
    )
    assert response.status_code == 200


def test_captured_logs_do_not_contain_raw_pan(
    playground_client: TestClient,
    fake_playground_model: FakePlaygroundModel,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_playground_model.reply_text = "Received <PAN_1>"
    with caplog.at_level(logging.DEBUG):
        response = playground_client.post(
            "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
        )
    assert response.status_code == 200
    joined = " ".join(record.getMessage() for record in caplog.records)
    joined += " " + " ".join(
        str(getattr(record, "chilman_payload", "")) for record in caplog.records
    )
    assert PAN_VALUE not in joined


def test_reply_is_capped_at_256_tokens(
    playground_client: TestClient, fake_playground_model: FakePlaygroundModel
) -> None:
    fake_playground_model.reply_text = "ok"
    response = playground_client.post(
        "/v1/playground/run", json={"text": PAN_TEXT, "use_model": True}
    )
    assert response.status_code == 200
    assert fake_playground_model.calls
    _, max_output_tokens = fake_playground_model.calls[0]
    assert max_output_tokens == 256
