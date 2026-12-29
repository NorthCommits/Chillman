from app.apps.keys import KeyStore


def _bootstrap_api_key(aws, settings, app_id: str) -> str:
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    return store.create(app_id=app_id, owner_id="dev-e2e", requests_per_minute=60)


def test_end_to_end_public_routes(app_client, aws, settings, fake_model):
    api_key = _bootstrap_api_key(aws, settings, app_id="app-e2e")
    auth = {"Authorization": f"Bearer {api_key}"}
    user_ref = "alice.smith_01"

    response = app_client.put(f"/v1/users/{user_ref}/consents/support", headers=auth)
    assert response.status_code == 204

    turn_headers = {
        **auth,
        "X-Chilman-Purpose": "support",
        "X-Chilman-Session": "ses-e2e",
        "X-Chilman-User": user_ref,
    }
    for turn in range(3):
        fake_model.reply_with(f"reply {turn}")
        response = app_client.post(
            "/v1/chat/completions",
            headers=turn_headers,
            json={
                "messages": [{"role": "user", "content": f"turn {turn} PAN ABCPE1234F"}],
                "max_tokens": 32,
            },
        )
        assert response.status_code == 200, response.text

    events = app_client.get(f"/v1/users/{user_ref}/events", headers=auth).json()["events"]
    assert len(events) == 3

    receipt = app_client.delete(f"/v1/users/{user_ref}", headers=auth).json()
    retained = {item["what"] for item in receipt["retained"]}
    assert retained >= {"archive", "events"}

    follow_up = app_client.post(
        "/v1/chat/completions",
        headers=turn_headers,
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert follow_up.status_code == 403
