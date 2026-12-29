import hashlib
import re
import secrets
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError
from pydantic import BaseModel, ConfigDict

APP_ID_PATTERN = re.compile(r"^[a-z0-9-]{1,64}$")


class InvalidAppIdError(ValueError):
    pass


class AppOwnedByAnotherError(RuntimeError):
    pass


class KeyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key_hash: str
    app_id: str
    owner_id: str
    requests_per_minute: int


def _hash_plaintext(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode()).hexdigest()


class KeyStore:
    def __init__(self, session: boto3.Session, table_name: str) -> None:
        self._table = session.resource("dynamodb").Table(table_name)

    def create(self, app_id: str, owner_id: str, requests_per_minute: int) -> str:
        if not APP_ID_PATTERN.fullmatch(app_id):
            raise InvalidAppIdError(
                "app_id must match ^[a-z0-9-]{1,64}$"
            )
        if requests_per_minute < 1:
            raise ValueError("requests_per_minute must be >= 1")

        now = datetime.now(UTC).isoformat()
        try:
            self._table.put_item(
                Item={
                    "pk": f"APP#{app_id}",
                    "sk": "OWNER",
                    "app_id": app_id,
                    "owner_id": owner_id,
                    "created_at": now,
                },
                ConditionExpression="attribute_not_exists(pk) OR owner_id = :owner_id",
                ExpressionAttributeValues={":owner_id": owner_id},
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise AppOwnedByAnotherError(
                    "app_id is already claimed by another owner"
                ) from None
            raise

        plaintext = secrets.token_urlsafe(32)
        key_hash = _hash_plaintext(plaintext)
        self._table.put_item(
            Item={
                "pk": f"KEY#{key_hash}",
                "sk": "META",
                "key_hash": key_hash,
                "app_id": app_id,
                "owner_id": owner_id,
                "requests_per_minute": requests_per_minute,
                "created_at": now,
            }
        )
        self._table.put_item(
            Item={
                "pk": f"DEV#{owner_id}",
                "sk": f"APP#{app_id}",
                "owner_id": owner_id,
                "app_id": app_id,
                "created_at": now,
            }
        )
        return plaintext

    def authenticate(self, api_key: str) -> KeyRecord | None:
        key_hash = _hash_plaintext(api_key)
        response = self._table.get_item(Key={"pk": f"KEY#{key_hash}", "sk": "META"})
        item = response.get("Item")
        if item is None:
            return None
        return KeyRecord(
            key_hash=item["key_hash"],
            app_id=item["app_id"],
            owner_id=item["owner_id"],
            requests_per_minute=int(item["requests_per_minute"]),
        )

    def consume_quota(self, record: KeyRecord) -> bool:
        now = datetime.now(UTC)
        bucket = int(now.timestamp()) // 60
        ttl = bucket * 60 + 120
        try:
            self._table.update_item(
                Key={"pk": f"KEY#{record.key_hash}", "sk": f"QUOTA#{bucket}"},
                UpdateExpression="ADD #n :one SET #ttl = if_not_exists(#ttl, :ttl)",
                ConditionExpression="attribute_not_exists(#n) OR #n < :limit",
                ExpressionAttributeNames={"#n": "count", "#ttl": "ttl"},
                ExpressionAttributeValues={
                    ":one": 1,
                    ":limit": record.requests_per_minute,
                    ":ttl": ttl,
                },
            )
            return True
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
