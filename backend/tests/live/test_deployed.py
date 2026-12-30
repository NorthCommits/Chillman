import os

import httpx
import pytest

PAN = "ABCPE1234F"
PURPOSE = "support"


def _require_env() -> tuple[str, str, str]:
    base = os.environ.get("CHILMAN_LIVE_URL")
    key = os.environ.get("CHILMAN_LIVE_API_KEY")
    user = os.environ.get("CHILMAN_LIVE_USER", "live-tester")
    if not base or not key:
        pytest.skip("CHILMAN_LIVE_URL and CHILMAN_LIVE_API_KEY must be set")
    return base.rstrip("/"), key, user


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    base, api_key, _ = _require_env()
    return httpx.Client(
        base_url=base,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30.0,
    )


def test_live_mask_then_erase_then_blocked(client: httpx.Client) -> None:
    _, _, user = _require_env()
    assert client.put(f"/v1/users/{user}/consents/{PURPOSE}").status_code == 204

    chat = client.post(
        "/v1/chat/completions",
        headers={"X-Chilman-Purpose": PURPOSE, "X-Chilman-User": user},
        json={"messages": [{"role": "user", "content": f"my PAN is {PAN}"}]},
    )
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert "chilman" in body
    assert PAN not in str(body["chilman"])

    erase = client.delete(f"/v1/users/{user}")
    assert erase.status_code == 200
    retained = {item["what"] for item in erase.json()["retained"]}
    assert {"archive", "events"}.issubset(retained)

    follow = client.post(
        "/v1/chat/completions",
        headers={"X-Chilman-Purpose": PURPOSE, "X-Chilman-User": user},
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert follow.status_code == 403
