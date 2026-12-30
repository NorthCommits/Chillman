from datetime import UTC
from enum import StrEnum
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.api.schemas import BlockReason
from app.detect.types import IdentifierType

USER_TIME_INDEX = "user-time-index"
# Fixed width, so that string order in the sort keys is time order.
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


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
            events.extend(
                Event.model_validate({name: item.get(name) for name in Event.model_fields})
                for item in response["Items"]
            )
            if "LastEvaluatedKey" not in response:
                return events
            query["ExclusiveStartKey"] = response["LastEvaluatedKey"]
