from datetime import datetime, timedelta

import pytest


def _auth(consented_access) -> dict[str, str]:
    return {"Authorization": f"Bearer {consented_access.api_key}"}


def test_erasure_receipt_retains_archive_and_events(app_client, consented_access):
    app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "PAN ABCPE1234F"}]},
    )
    response = app_client.delete(
        f"/v1/users/{consented_access.user_ref}",
        headers=_auth(consented_access),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_ref"] == consented_access.user_ref
    assert body["destroyed"]["consent"] >= 1
    assert body["destroyed"]["data_keys"] >= 1
    assert body["destroyed"]["token_mappings"] >= 1
    retained = {item["what"]: item for item in body["retained"]}
    assert "archive" in retained
    assert "events" in retained
    erased = datetime.fromisoformat(body["erased_at"])
    archive_until = datetime.fromisoformat(retained["archive"]["until"])
    assert archive_until - erased >= timedelta(days=365) - timedelta(seconds=1)
    assert retained["events"]["until"] is None


def test_erasure_writes_erasure_event_visible_via_events_route(app_client, consented_access):
    app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    app_client.delete(
        f"/v1/users/{consented_access.user_ref}",
        headers=_auth(consented_access),
    )
    events = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events",
        headers=_auth(consented_access),
    ).json()["events"]
    outcomes = [event["outcome"] for event in events]
    assert "erased" in outcomes
    assert "completed" in outcomes


def test_post_erasure_chat_is_403(app_client, consented_access):
    delete_response = app_client.delete(
        f"/v1/users/{consented_access.user_ref}",
        headers=_auth(consented_access),
    )
    assert delete_response.status_code == 200
    follow_up = app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert follow_up.status_code == 403


def test_user_ref_validation(app_client, consented_access):
    response = app_client.delete(
        "/v1/users/bad%23id",
        headers=_auth(consented_access),
    )
    assert response.status_code == 422


def test_erasure_requires_auth(app_client, consented_access):
    response = app_client.delete(f"/v1/users/{consented_access.user_ref}")
    assert response.status_code == 401


def test_put_consent_grants(app_client, settings, aws):
    from app.apps.keys import KeyStore

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-c", owner_id="dev-1", requests_per_minute=60)
    auth = {"Authorization": f"Bearer {api_key}"}
    user_ref = "bob"

    response = app_client.put(f"/v1/users/{user_ref}/consents/support", headers=auth)
    assert response.status_code == 204

    chat_headers = {**auth, "X-Chilman-Purpose": "support", "X-Chilman-User": user_ref}
    chat = app_client.post(
        "/v1/chat/completions",
        headers=chat_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert chat.status_code == 200


def test_delete_consent_withdraws(app_client, consented_access):
    response = app_client.delete(
        f"/v1/users/{consented_access.user_ref}/consents/support",
        headers=_auth(consented_access),
    )
    assert response.status_code == 204
    follow_up = app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert follow_up.status_code == 403


def test_events_route_scopes_to_app(app_client, settings, aws, fake_model):
    from app.apps.keys import KeyStore
    from app.consent.store import ConsentStore
    from app.core.identity import hash_user

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    key_a = keys.create(app_id="app-a", owner_id="dev-1", requests_per_minute=60)
    key_b = keys.create(app_id="app-b", owner_id="dev-2", requests_per_minute=60)
    hash_a = hash_user(settings.chilman_hash_secret, "app-a", "alice")
    hash_b = hash_user(settings.chilman_hash_secret, "app-b", "alice")
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        hash_a, "support"
    )
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        hash_b, "support"
    )
    app_client.post(
        "/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {key_a}",
            "X-Chilman-Purpose": "support",
            "X-Chilman-User": "alice",
        },
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    body = app_client.get(
        "/v1/users/alice/events",
        headers={"Authorization": f"Bearer {key_b}"},
    ).json()
    assert body["events"] == []


@pytest.mark.parametrize("value", ["alice.smith_01", "User-Name.42", "a" * 128])
def test_user_ref_path_accepts_wider_chars(app_client, settings, aws, value):
    from app.apps.keys import KeyStore

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-v", owner_id="dev-1", requests_per_minute=60)
    response = app_client.put(
        f"/v1/users/{value}/consents/support",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert response.status_code == 204


def test_user_ref_path_rejects_over_limit(app_client, settings, aws):
    from app.apps.keys import KeyStore

    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-v", owner_id="dev-1", requests_per_minute=60)
    response = app_client.put(
        f"/v1/users/{'a' * 129}/consents/support",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert response.status_code == 422
