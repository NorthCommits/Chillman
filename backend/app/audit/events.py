import base64
import binascii
import json
import logging
from dataclasses import dataclass
from datetime import UTC
from enum import StrEnum
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError, ParamValidationError
from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.api.schemas import BlockReason
from app.core.logging import LogFields, safe_log
from app.detect.types import IdentifierType

USER_TIME_INDEX = "user-time-index"
# Fixed width, so that string order in the sort keys is time order.
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

_BLOCK_REASON_VALUES = {reason.value for reason in BlockReason}
_logger = logging.getLogger("chilman.events")
_CURSOR_KEYS = {"pk", "sk", "gsi_pk", "gsi_sk"}


class Outcome(StrEnum):
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    ERASED = "erased"


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    app_id: str
    user_hash: str
    purpose: str
    created_at: AwareDatetime
    outcome: Outcome
    block_reason: BlockReason | None
    type_counts: dict[IdentifierType, int]
    latency_ms: int
    input_tokens: int
    output_tokens: int


@dataclass
class EventPage:
    events: list[Event]
    next_cursor: str | None


def _coerce_item(item: dict[str, Any]) -> dict[str, Any]:
    raw = {name: item.get(name) for name in Event.model_fields}
    block_reason = raw.get("block_reason")
    if block_reason is not None and block_reason not in _BLOCK_REASON_VALUES:
        safe_log(
            _logger,
            logging.WARNING,
            "unknown_block_reason",
            LogFields(exception_class="UnknownBlockReason"),
        )
        raw["block_reason"] = None
    return raw


def _encode_cursor(key: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(key, sort_keys=True).encode()).decode()


def _decode_cursor(cursor: str, user_hash: str) -> dict[str, Any]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode())
        parsed = json.loads(decoded.decode())
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise ValueError("bad_cursor") from exc
    if not isinstance(parsed, dict) or set(parsed) != _CURSOR_KEYS:
        raise ValueError("bad_cursor")
    if not all(isinstance(value, str) for value in parsed.values()):
        raise ValueError("bad_cursor")
    if parsed["gsi_pk"] != f"USER#{user_hash}":
        raise ValueError("bad_cursor")
    return parsed


class EventStore:
    def __init__(self, session: boto3.Session, table_name: str) -> None:
        self._table = session.resource("dynamodb").Table(table_name)

    def write(self, event: Event) -> None:
        created_at = event.created_at.astimezone(UTC).strftime(_TIME_FORMAT)
        self._table.put_item(
            Item={
                **event.model_dump(mode="json"),
                "created_at": created_at,
                "pk": f"APP#{event.app_id}",
                "sk": f"EVENT#{created_at}#{event.request_id}",
                "gsi_pk": f"USER#{event.user_hash}",
                "gsi_sk": f"TIME#{created_at}#{event.request_id}",
            }
        )

    def for_user(self, user_hash: str) -> list[Event]:
        query: dict[str, Any] = {
            "IndexName": USER_TIME_INDEX,
            "KeyConditionExpression": Key("gsi_pk").eq(f"USER#{user_hash}"),
            "ScanIndexForward": True,
        }
        events: list[Event] = []
        while True:
            response = self._table.query(**query)
            events.extend(Event.model_validate(_coerce_item(item)) for item in response["Items"])
            if "LastEvaluatedKey" not in response:
                return events
            query["ExclusiveStartKey"] = response["LastEvaluatedKey"]

    def page_for_user(
        self,
        user_hash: str,
        app_id: str,
        limit: int,
        cursor: str | None,
    ) -> EventPage:
        query: dict[str, Any] = {
            "IndexName": USER_TIME_INDEX,
            "KeyConditionExpression": Key("gsi_pk").eq(f"USER#{user_hash}"),
            "FilterExpression": "app_id = :app_id",
            "ExpressionAttributeValues": {":app_id": app_id},
            "ScanIndexForward": True,
            "Limit": limit,
        }
        if cursor:
            query["ExclusiveStartKey"] = _decode_cursor(cursor, user_hash)
        try:
            response = self._table.query(**query)
        except (ClientError, ParamValidationError, TypeError) as exc:
            raise ValueError("bad_cursor") from exc
        events = [Event.model_validate(_coerce_item(item)) for item in response["Items"]]
        last_key = response.get("LastEvaluatedKey")
        next_cursor = _encode_cursor(last_key) if last_key else None
        return EventPage(events=events, next_cursor=next_cursor)
