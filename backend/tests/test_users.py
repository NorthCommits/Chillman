from datetime import timedelta


def test_erasure_receipt_names_archive_as_retained(app_client, consented_access):
    app_client.post(
        "/v1/chat/completions",
        headers=consented_access.headers,
        json={"messages": [{"role": "user", "content": "PAN ABCPE1234F"}]},
    )
    response = app_client.delete(
        f"/v1/users/{consented_access.user_ref}",
        headers={"X-Chilman-Api-Key": consented_access.api_key},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_ref"] == consented_access.user_ref
    assert body["destroyed"]["consent"] >= 1
    assert body["destroyed"]["data_keys"] >= 1
    assert body["destroyed"]["token_mappings"] >= 1
    assert body["retained"]
    archive = body["retained"][0]
    assert archive["what"] == "archive"
    assert archive["reason"] == "legal_hold_1y"
    from datetime import datetime
    erased = datetime.fromisoformat(body["erased_at"])
    until = datetime.fromisoformat(archive["until"])
    assert until - erased >= timedelta(days=365) - timedelta(seconds=1)


def test_post_erasure_chat_is_403(app_client, consented_access):
    delete_response = app_client.delete(
        f"/v1/users/{consented_access.user_ref}",
        headers={"X-Chilman-Api-Key": consented_access.api_key},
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
        headers={"X-Chilman-Api-Key": consented_access.api_key},
    )
    assert response.status_code == 422


def test_erasure_requires_auth(app_client, consented_access):
    response = app_client.delete(f"/v1/users/{consented_access.user_ref}")
    assert response.status_code == 401
