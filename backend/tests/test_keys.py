from app.apps.keys import KeyStore


def test_created_key_authenticates_and_plaintext_is_absent_from_table(aws, settings):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    plaintext = store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    record = store.authenticate(plaintext)
    assert record is not None
    assert record.app_id == "app-1"
    table = aws.session.resource("dynamodb").Table(settings.chilman_main_table)
    items = table.scan()["Items"]
    for item in items:
        for value in item.values():
            assert plaintext not in str(value)


def test_wrong_key_returns_none(aws, settings):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    assert store.authenticate("not-a-real-key") is None


def test_third_call_exceeds_quota_of_two(aws, settings):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    plaintext = store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=2)
    record = store.authenticate(plaintext)
    assert store.consume_quota(record) is True
    assert store.consume_quota(record) is True
    assert store.consume_quota(record) is False
