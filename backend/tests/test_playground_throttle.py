import os
from concurrent.futures import ThreadPoolExecutor

import boto3
import pytest
from moto import mock_aws

from app.apps.playground_throttle import (
    PlaygroundThrottleStore,
    ThrottleStoreError,
    hash_ip,
)
from pydantic import SecretStr


PLAY_TABLE = "chilman-main-throttle-test"
PLAY_REGION = "ap-south-1"
SECRET = SecretStr("0" * 64)


@pytest.fixture
def throttle_table():
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = PLAY_REGION
    with mock_aws():
        session = boto3.Session(region_name=PLAY_REGION)
        dynamodb = session.client("dynamodb")
        dynamodb.create_table(
            TableName=PLAY_TABLE,
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield session


def _store(
    session,
    *,
    per_minute: int = 5,
    per_day: int = 30,
    model_per_day: int = 300,
) -> PlaygroundThrottleStore:
    return PlaygroundThrottleStore(
        session=session,
        table_name=PLAY_TABLE,
        per_minute_limit=per_minute,
        per_day_limit=per_day,
        model_per_day_limit=model_per_day,
    )


def test_hash_ip_is_keyed_and_never_returns_the_raw_ip() -> None:
    ip = "203.0.113.42"
    digest = hash_ip(SECRET, ip)
    assert ip not in digest
    assert len(digest) == 64
    assert all(c in "0123456789abcdef" for c in digest)
    assert digest == hash_ip(SECRET, ip)
    assert digest != hash_ip(SecretStr("1" * 64), ip)


def test_ip_limit_per_minute_is_enforced(throttle_table) -> None:
    store = _store(throttle_table, per_minute=5, per_day=30)
    ip = hash_ip(SECRET, "203.0.113.1")
    for _ in range(5):
        assert store.consume_ip(ip) is True
    assert store.consume_ip(ip) is False


def test_ip_limit_per_day_is_enforced_even_when_minute_was_ok(
    throttle_table,
) -> None:
    store = _store(throttle_table, per_minute=100, per_day=30)
    ip = hash_ip(SECRET, "203.0.113.2")
    for _ in range(30):
        assert store.consume_ip(ip) is True
    assert store.consume_ip(ip) is False


def test_global_model_limit_is_enforced(throttle_table) -> None:
    store = _store(throttle_table, model_per_day=300)
    for _ in range(300):
        assert store.consume_model_call() is True
    assert store.consume_model_call() is False


def test_limits_are_configurable(throttle_table) -> None:
    store = _store(throttle_table, per_minute=2, per_day=3, model_per_day=1)
    ip = hash_ip(SECRET, "203.0.113.3")
    assert store.consume_ip(ip) is True
    assert store.consume_ip(ip) is True
    assert store.consume_ip(ip) is False
    assert store.consume_model_call() is True
    assert store.consume_model_call() is False


def test_stored_items_carry_a_ttl_attribute(throttle_table) -> None:
    store = _store(throttle_table)
    ip = hash_ip(SECRET, "203.0.113.4")
    assert store.consume_ip(ip) is True
    table = throttle_table.resource("dynamodb").Table(PLAY_TABLE)
    items = table.scan()["Items"]
    assert items, "expected the throttle counter to be written"
    for item in items:
        assert "ttl" in item and int(item["ttl"]) > 0
        assert "pk" in item and item["pk"].startswith(("PLAYIP#", "PLAYMODEL"))


def test_stored_items_never_contain_a_raw_ip(throttle_table) -> None:
    store = _store(throttle_table)
    raw_ip = "198.51.100.77"
    store.consume_ip(hash_ip(SECRET, raw_ip))
    table = throttle_table.resource("dynamodb").Table(PLAY_TABLE)
    items = table.scan()["Items"]
    for item in items:
        for value in item.values():
            assert raw_ip not in str(value)


def test_parallel_consume_ip_never_lets_more_than_the_limit_through(
    throttle_table,
) -> None:
    store = _store(throttle_table, per_minute=5, per_day=1000)
    ip = hash_ip(SECRET, "203.0.113.99")
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: store.consume_ip(ip), range(40)))
    assert results.count(True) == 5
    assert results.count(False) == 35


def test_parallel_consume_model_never_lets_more_than_the_limit_through(
    throttle_table,
) -> None:
    store = _store(throttle_table, model_per_day=3)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store.consume_model_call(), range(20)))
    assert results.count(True) == 3
    assert results.count(False) == 17


def test_underlying_store_errors_surface_as_ThrottleStoreError(
    throttle_table,
) -> None:
    store = _store(throttle_table)
    bad = PlaygroundThrottleStore(
        session=throttle_table,
        table_name="does-not-exist",
        per_minute_limit=5,
        per_day_limit=30,
        model_per_day_limit=300,
    )
    with pytest.raises(ThrottleStoreError):
        bad.consume_ip(hash_ip(SECRET, "192.0.2.1"))
    with pytest.raises(ThrottleStoreError):
        bad.consume_model_call()
    # healthy store still works:
    assert store.consume_model_call() is True
