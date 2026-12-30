PAN = "ABCPE1234F"
PAN_TWO = "XYZPE9876K"


def _turn_headers(consented_headers: dict[str, str], session: str) -> dict[str, str]:
    return {**consented_headers, "X-Chilman-Session": session}


def test_same_value_sent_twice_in_one_session_keeps_its_token(
    app_client, consented_headers, fake_model
):
    headers = _turn_headers(consented_headers, "ses-triple")

    fake_model.reply_with("got it")
    r1 = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}], "max_tokens": 32},
    )
    assert r1.status_code == 200, r1.text
    assert any("<PAN_1>" in m.content for m in fake_model.received[-1])
    assert PAN not in str(fake_model.received[-1])

    fake_model.reply_with("ok")
    r2 = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "all good"}], "max_tokens": 32},
    )
    assert r2.status_code == 200, r2.text

    fake_model.reply_with("still noted")
    r3 = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}], "max_tokens": 32},
    )
    assert r3.status_code == 200, r3.text
    sent = " ".join(m.content for m in fake_model.received[-1])
    assert "<PAN_1>" in sent
    assert "<PAN_2>" not in sent
    assert PAN not in sent


def test_restore_on_a_later_turn_unmasks_known_tokens(
    app_client, consented_headers, fake_model
):
    headers = _turn_headers(consented_headers, "ses-later")

    fake_model.reply_with("done")
    app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}], "max_tokens": 32},
    )

    fake_model.reply_with("Your PAN <PAN_1> is confirmed")
    r2 = app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "please confirm"}], "max_tokens": 32},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["choices"][0]["message"]["content"] == f"Your PAN {PAN} is confirmed"


def test_different_new_value_gets_new_token_without_collision(
    app_client, consented_headers, fake_model
):
    headers = _turn_headers(consented_headers, "ses-two-pans")

    fake_model.reply_with("ok")
    app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN}"}], "max_tokens": 32},
    )

    fake_model.reply_with("got both")
    app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": f"PAN {PAN_TWO}"}], "max_tokens": 32},
    )
    sent = " ".join(m.content for m in fake_model.received[-1])
    assert "<PAN_2>" in sent
    assert PAN_TWO not in sent
