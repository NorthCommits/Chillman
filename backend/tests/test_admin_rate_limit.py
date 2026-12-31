from datetime import UTC, datetime

import pytest

import app.apps.keys as keys_module
from app.apps.keys import KeyStore


class _FrozenDatetime:
    _frozen = datetime(2026, 12, 31, 12, 30, 0, tzinfo=UTC)

    @classmethod
    def now(cls, tz: object | None = None) -> datetime:
        return cls._frozen


@pytest.fixture(autouse=True)
def _freeze_quota_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keys_module, "datetime", _FrozenDatetime)


@pytest.fixture
def small_key(settings, aws):
    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    return keys.create(app_id="app-rl", owner_id="dev-rl", requests_per_minute=2)


def test_put_consent_counted_against_quota(app_client, small_key) -> None:
    auth = {"Authorization": f"Bearer {small_key}"}
    assert app_client.put("/v1/users/u1/consents/support", headers=auth).status_code == 204
    assert app_client.put("/v1/users/u1/consents/support", headers=auth).status_code == 204
    assert app_client.put("/v1/users/u1/consents/support", headers=auth).status_code == 429


def test_events_get_counted_against_quota(app_client, small_key) -> None:
    auth = {"Authorization": f"Bearer {small_key}"}
    assert app_client.get("/v1/users/u1/events", headers=auth).status_code == 200
    assert app_client.get("/v1/users/u1/events", headers=auth).status_code == 200
    assert app_client.get("/v1/users/u1/events", headers=auth).status_code == 429


def test_delete_consent_counted_against_quota(app_client, small_key) -> None:
    auth = {"Authorization": f"Bearer {small_key}"}
    assert app_client.delete("/v1/users/u1/consents/support", headers=auth).status_code == 204
    assert app_client.delete("/v1/users/u1/consents/support", headers=auth).status_code == 204
    assert app_client.delete("/v1/users/u1/consents/support", headers=auth).status_code == 429


def test_chat_and_admin_share_bucket(app_client, settings, aws) -> None:
    from app.consent.store import ConsentStore
    from app.core.identity import hash_user

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-mix", owner_id="dev", requests_per_minute=2)
    user_hash = hash_user(settings.chilman_hash_secret, "app-mix", "alice")
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        user_hash, "support"
    )
    auth = {"Authorization": f"Bearer {api_key}"}

    assert app_client.put("/v1/users/alice/consents/support", headers=auth).status_code == 204
    chat_headers = {**auth, "X-Chilman-Purpose": "support", "X-Chilman-User": "alice"}
    assert app_client.post(
        "/v1/chat/completions",
        headers=chat_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    ).status_code == 200
    third = app_client.get("/v1/users/alice/events", headers=auth)
    assert third.status_code == 429
