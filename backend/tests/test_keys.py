import pytest

from app.apps.keys import AppOwnedByAnotherError, InvalidAppIdError, KeyStore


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


@pytest.mark.parametrize("bad_app_id", [
    "App1",
    "my_app",
    "my app",
    "",
    "a" * 65,
    "my:app",
    "my.app",
])
def test_create_rejects_bad_app_id(aws, settings, bad_app_id):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    with pytest.raises(InvalidAppIdError):
        store.create(app_id=bad_app_id, owner_id="dev-1", requests_per_minute=60)


@pytest.mark.parametrize("rpm", [0, -1])
def test_create_rejects_non_positive_rpm(aws, settings, rpm):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    with pytest.raises(ValueError):
        store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=rpm)


def test_same_owner_creates_multiple_keys(aws, settings):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    first = store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    second = store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    assert first != second
    assert store.authenticate(first) is not None
    assert store.authenticate(second) is not None


def test_another_owner_is_refused_and_writes_nothing(aws, settings):
    store = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    store.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    table = aws.session.resource("dynamodb").Table(settings.chilman_main_table)
    before = table.scan()["Count"]
    with pytest.raises(AppOwnedByAnotherError):
        store.create(app_id="app-1", owner_id="dev-2", requests_per_minute=60)
    after = table.scan()["Count"]
    assert after == before
