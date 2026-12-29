from datetime import UTC, datetime, timedelta

from app.api.schemas import BlockReason
from app.audit.events import Event, EventStore, Outcome
from app.detect.types import IdentifierType

START = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)


def make_event(request_id: str, user_hash: str, seconds: int) -> Event:
    return Event(
        request_id=request_id,
        app_id="app-1",
        user_hash=user_hash,
        purpose="support",
        created_at=START + timedelta(seconds=seconds),
        outcome=Outcome.COMPLETED,
        block_reason=None,
        type_counts={IdentifierType.PAN: 2},
        latency_ms=120,
        input_tokens=12,
        output_tokens=34,
    )


def test_round_trip(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    event = make_event("r1", "user-a", 0)
    store.write(event)
    assert store.for_user("user-a") == [event]


def test_blocked_reason_round_trip_and_keys(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    event = make_event("r1", "user-a", 0).model_copy(
        update={"outcome": Outcome.BLOCKED, "block_reason": BlockReason.NO_CONSENT}
    )
    store.write(event)
    assert store.for_user("user-a") == [event]
    item = aws.session.resource("dynamodb").Table(aws.main_table).scan()["Items"][0]
    assert item["pk"] == "APP#app-1"
    assert item["sk"] == "EVENT#2026-12-29T10:00:00.000000Z#r1"


def test_null_block_reason_is_stored(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    store.write(make_event("r1", "user-a", 0))
    item = aws.session.resource("dynamodb").Table(aws.main_table).scan()["Items"][0]
    assert item["block_reason"] is None
    assert store.for_user("user-a")[0].block_reason is None


def test_for_user_is_scoped_and_oldest_first(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    store.write(make_event("r3", "user-a", 2))
    store.write(make_event("r2", "user-b", 1))
    store.write(make_event("r1", "user-a", 0))
    assert [event.request_id for event in store.for_user("user-a")] == ["r1", "r3"]


def test_for_user_follows_every_page(aws, monkeypatch) -> None:
    store = EventStore(aws.session, aws.main_table)
    for number in range(32):
        store.write(make_event(f"r{number:02}", "user-a", number))
    query = store._table.query
    pages: list[dict] = []

    def small_pages(**kwargs):
        pages.append(kwargs)
        return query(Limit=5, **kwargs)

    monkeypatch.setattr(store._table, "query", small_pages)
    assert [event.request_id for event in store.for_user("user-a")] == [
        f"r{number:02}" for number in range(32)
    ]
    assert len(pages) > 1


def test_items_hold_types_and_counts_only(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    store.write(make_event("r1", "user-a", 0))
    items = aws.session.resource("dynamodb").Table(aws.main_table).scan()["Items"]
    assert "ABCPE1234F" not in str(items)
    assert items[0]["type_counts"] == {"PAN": 2}
