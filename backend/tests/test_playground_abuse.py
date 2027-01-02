from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_model_client, get_playground_throttle_store
from app.apps.playground_throttle import IpThrottleResult, ThrottleStoreError
from app.core.settings import get_settings
from app.llm.client import ChatMessage, ModelReply
from app.main import create_app


PAN_TEXT = "My PAN is ABCPE1234F"


@dataclass
class FakeModel:
    calls: list[list[ChatMessage]] = field(default_factory=list)

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply:
        self.calls.append(list(messages))
        return ModelReply(text="ok", input_tokens=1, output_tokens=1)


@dataclass
class FakeThrottleStore:
    ip_minute_remaining: int = 10**9
    ip_day_remaining: int = 10**9
    model_allow_remaining: int = 10**9
    ip_seen: list[str] = field(default_factory=list)
    model_calls: int = 0
    raise_on_ip: Exception | None = None
    raise_on_model: Exception | None = None

    def consume_ip(self, ip_hash: str) -> IpThrottleResult:
        if self.raise_on_ip is not None:
            raise self.raise_on_ip
        self.ip_seen.append(ip_hash)
        if self.ip_minute_remaining <= 0:
            return IpThrottleResult.MINUTE_EXCEEDED
        self.ip_minute_remaining -= 1
        if self.ip_day_remaining <= 0:
            return IpThrottleResult.DAY_EXCEEDED
        self.ip_day_remaining -= 1
        return IpThrottleResult.ALLOWED

    def consume_model_call(self) -> bool:
        if self.raise_on_model is not None:
            raise self.raise_on_model
        self.model_calls += 1
        if self.model_allow_remaining <= 0:
            return False
        self.model_allow_remaining -= 1
        return True


@pytest.fixture
def fake_model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def throttle() -> FakeThrottleStore:
    return FakeThrottleStore()


@pytest.fixture
def client(settings, fake_model, throttle) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_model_client] = lambda: fake_model
    app.dependency_overrides[get_playground_throttle_store] = lambda: throttle
    return TestClient(app)


def _post(client: TestClient, **body) -> "TestClient.response":
    return client.post("/v1/playground/run", json={"text": PAN_TEXT, **body})


def test_ip_minute_limit_returns_429_with_rate_limited(
    client: TestClient, throttle: FakeThrottleStore
) -> None:
    throttle.ip_minute_remaining = 0
    response = _post(client)
    assert response.status_code == 429
    assert response.json()["reason"] == "rate_limited"


def test_ip_day_limit_returns_429_with_daily_limit(
    client: TestClient, throttle: FakeThrottleStore
) -> None:
    throttle.ip_minute_remaining = 5
    throttle.ip_day_remaining = 0
    response = _post(client)
    assert response.status_code == 429
    assert response.json()["reason"] == "daily_limit"


def test_below_ip_limit_returns_200(client: TestClient, throttle: FakeThrottleStore) -> None:
    throttle.ip_minute_remaining = 5
    throttle.ip_day_remaining = 5
    response = _post(client)
    assert response.status_code == 200


def test_model_limit_masks_and_returns_model_limit(
    client: TestClient,
    throttle: FakeThrottleStore,
    fake_model: FakeModel,
) -> None:
    throttle.model_allow_remaining = 0
    response = _post(client, use_model=True)
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["model_error"] == "model_limit"
    assert body["reply_masked"] is None
    assert body["reply_restored"] is None
    assert fake_model.calls == []


def test_model_limit_does_not_fire_when_use_model_is_false(
    client: TestClient,
    throttle: FakeThrottleStore,
    fake_model: FakeModel,
) -> None:
    throttle.model_allow_remaining = 0
    response = _post(client, use_model=False)
    assert response.status_code == 200
    assert throttle.model_calls == 0
    assert fake_model.calls == []


def test_throttle_store_failure_masks_and_skips_model_with_throttle_failed(
    client: TestClient,
    throttle: FakeThrottleStore,
    fake_model: FakeModel,
) -> None:
    throttle.raise_on_ip = ThrottleStoreError("boom")
    response = _post(client, use_model=True)
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["model_error"] == "throttle_failed"
    assert fake_model.calls == []


def test_throttle_store_failure_on_model_counter_also_skips_model(
    client: TestClient,
    throttle: FakeThrottleStore,
    fake_model: FakeModel,
) -> None:
    throttle.raise_on_model = ThrottleStoreError("boom")
    response = _post(client, use_model=True)
    assert response.status_code == 200
    body = response.json()
    assert body["masked_text"] == "My PAN is <PAN_1>"
    assert body["model_error"] == "throttle_failed"
    assert fake_model.calls == []




def test_client_supplied_ip_headers_are_ignored(
    client: TestClient, throttle: FakeThrottleStore, settings
) -> None:
    from app.apps.playground_throttle import hash_ip
    client.post(
        "/v1/playground/run",
        json={"text": PAN_TEXT},
        headers={
            "X-Forwarded-For": "1.2.3.4",
            "Forwarded": "for=5.6.7.8",
            "X-Real-IP": "9.9.9.9",
        },
    )
    assert len(throttle.ip_seen) == 1
    forged = hash_ip(settings.chilman_hash_secret, "1.2.3.4")
    assert throttle.ip_seen[0] != forged
    assert throttle.ip_seen[0] != "1.2.3.4"
    assert throttle.ip_seen[0] != "5.6.7.8"


def test_extract_source_ip_reads_api_gateway_v2_request_context_first() -> None:
    from app.api.dependencies import _extract_source_ip
    from starlette.requests import Request

    scope = {
        "type": "http",
        "client": ("127.0.0.1", 1234),
        "headers": [(b"x-forwarded-for", b"1.2.3.4")],
        "aws.event": {
            "requestContext": {"http": {"sourceIp": "203.0.113.55"}}
        },
    }
    request = Request(scope)
    assert _extract_source_ip(request) == "203.0.113.55"


def test_extract_source_ip_falls_back_to_socket_peer_outside_aws() -> None:
    from app.api.dependencies import _extract_source_ip
    from starlette.requests import Request

    scope = {
        "type": "http",
        "client": ("198.51.100.20", 9999),
        "headers": [(b"x-forwarded-for", b"should-be-ignored")],
    }
    request = Request(scope)
    assert _extract_source_ip(request) == "198.51.100.20"
