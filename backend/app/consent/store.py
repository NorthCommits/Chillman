from datetime import UTC, datetime

import boto3
from boto3.dynamodb.conditions import Key


class ConsentStore:
    def __init__(self, session: boto3.Session, table_name: str) -> None:
        self._table = session.resource("dynamodb").Table(table_name)

    def grant(self, user_hash: str, purpose: str) -> None:
        self._write_state(user_hash, purpose, "granted")

    def withdraw(self, user_hash: str, purpose: str) -> None:
        self._write_state(user_hash, purpose, "withdrawn")

    def is_granted(self, user_hash: str, purpose: str) -> bool:
        response = self._table.get_item(
            Key={"pk": f"USER#{user_hash}", "sk": f"CONSENT#{purpose}"}
        )
        item = response.get("Item")
        if item is None:
            return False
        return item.get("state") == "granted"

    def delete_user(self, user_hash: str) -> int:
        pk = f"USER#{user_hash}"
        deleted = 0
        last_key: dict | None = None
        while True:
            params = {
                "KeyConditionExpression": Key("pk").eq(pk)
                & Key("sk").begins_with("CONSENT#"),
            }
            if last_key is not None:
                params["ExclusiveStartKey"] = last_key
            response = self._table.query(**params)
            for item in response.get("Items", []):
                self._table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
                deleted += 1
            last_key = response.get("LastEvaluatedKey")
            if last_key is None:
                break
        return deleted

    def _write_state(self, user_hash: str, purpose: str, state: str) -> None:
        self._table.put_item(
            Item={
                "pk": f"USER#{user_hash}",
                "sk": f"CONSENT#{purpose}",
                "state": state,
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )
