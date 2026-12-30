from datetime import UTC, datetime, timedelta

import pytest

from app.api.schemas import BlockReason
from app.audit.events import Event, EventStore, Outcome
from app.detect.types import IdentifierType

START = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)


def make_event(request_id: str, user_hash: str, app_id: str, seconds: int) -> Event:
    return Event(
        request_id=request_id,
        app_id=app_id,
        user_hash=user_hash,
        purpose="support",
        created_at=START + timedelta(seconds=seconds),
        outcome=Outcome.COMPLETED,
        block_reason=None,
        type_counts={IdentifierType.PAN: 1},
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
    )


def test_page_returns_cursor_and_resumes(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    for number in range(5):
        store.write(make_event(f"r{number}", "user-a", "app-1", number))

    first = store.page_for_user("user-a", "app-1", limit=2, cursor=None)
    assert [event.request_id for event in first.events] == ["r0", "r1"]
    assert first.next_cursor is not None

    second = store.page_for_user("user-a", "app-1", limit=2, cursor=first.next_cursor)
    assert [event.request_id for event in second.events] == ["r2", "r3"]
    assert second.next_cursor is not None

    third = store.page_for_user("user-a", "app-1", limit=2, cursor=second.next_cursor)
    assert [event.request_id for event in third.events] == ["r4"]
    assert third.next_cursor is None


def test_page_filters_by_app(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    store.write(make_event("r0", "user-a", "app-1", 0))
    store.write(make_event("r1", "user-a", "app-2", 1))
    page = store.page_for_user("user-a", "app-1", limit=10, cursor=None)
    assert [event.app_id for event in page.events] == ["app-1"]


def test_bad_cursor_raises(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    with pytest.raises(ValueError):
        store.page_for_user("user-a", "app-1", limit=10, cursor="not-valid")


def test_unknown_block_reason_is_coerced_to_none(aws) -> None:
    store = EventStore(aws.session, aws.main_table)
    event = make_event("r0", "user-a", "app-1", 0)
    event = event.model_copy(update={"block_reason": BlockReason.NO_CONSENT, "outcome": Outcome.BLOCKED})
    store.write(event)
    aws.session.resource("dynamodb").Table(aws.main_table).update_item(
        Key={"pk": "APP#app-1", "sk": f"EVENT#{event.created_at.strftime('%Y-%m-%dT%H:%M:%S.%fZ')}#r0"},
        UpdateExpression="SET block_reason = :r",
        ExpressionAttributeValues={":r": "from_the_future_reason"},
    )
    events = store.for_user("user-a")
    assert len(events) == 1
    assert events[0].block_reason is None

    page = store.page_for_user("user-a", "app-1", limit=10, cursor=None)
    assert len(page.events) == 1
    assert page.events[0].block_reason is None


def test_events_route_paginates_and_returns_cursor(app_client, consented_access, settings, aws) -> None:
    from app.consent.store import ConsentStore

    store = EventStore(aws.session, aws.main_table)
    for number in range(7):
        store.write(
            make_event(f"r{number}", consented_access.user_hash, consented_access.app_id, number)
        )
    ConsentStore(session=aws.session, table_name=settings.chilman_main_table).grant(
        consented_access.user_hash, "support"
    )

    auth = {"Authorization": f"Bearer {consented_access.api_key}"}
    first = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events?limit=3", headers=auth
    ).json()
    assert [event["request_id"] for event in first["events"]] == ["r0", "r1", "r2"]
    assert first["next_cursor"]

    second = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events?limit=3&cursor={first['next_cursor']}",
        headers=auth,
    ).json()
    assert [event["request_id"] for event in second["events"]] == ["r3", "r4", "r5"]


def test_events_route_rejects_bad_limit(app_client, consented_access) -> None:
    auth = {"Authorization": f"Bearer {consented_access.api_key}"}
    response = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events?limit=0", headers=auth
    )
    assert response.status_code == 422
    response = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events?limit=10000", headers=auth
    )
    assert response.status_code == 422


def test_events_route_rejects_bad_cursor(app_client, consented_access) -> None:
    auth = {"Authorization": f"Bearer {consented_access.api_key}"}
    response = app_client.get(
        f"/v1/users/{consented_access.user_ref}/events?cursor=not-base64",
        headers=auth,
    )
    assert response.status_code == 422
