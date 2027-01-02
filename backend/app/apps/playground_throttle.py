import hashlib
import hmac
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import SecretStr


_IP_HASH_DOMAIN = b"chilman.playground_ip"
_DAY_SECONDS = 86400
_MINUTE_SECONDS = 60
_MINUTE_TTL_SAFETY_SECONDS = 120
_DAY_TTL_SAFETY_SECONDS = 2 * _DAY_SECONDS


THROTTLE_CLIENT_CONFIG = Config(
    connect_timeout=1,
    read_timeout=2,
    retries={"total_max_attempts": 1, "mode": "standard"},
)


def hash_ip(secret: SecretStr, ip: str) -> str:
    key = secret.get_secret_value().encode()
    return hmac.new(key, _IP_HASH_DOMAIN + b":" + ip.encode(), hashlib.sha256).hexdigest()


class IpThrottleResult(str, Enum):
    ALLOWED = "allowed"
    MINUTE_EXCEEDED = "minute_exceeded"
    DAY_EXCEEDED = "day_exceeded"


class ThrottleStoreError(RuntimeError):
    pass


class PlaygroundThrottleStore:
    def __init__(
        self,
        session: Any,
        table_name: str,
        per_minute_limit: int,
        per_day_limit: int,
        model_per_day_limit: int,
    ) -> None:
        self._table = session.resource(
            "dynamodb", config=THROTTLE_CLIENT_CONFIG
        ).Table(table_name)
        self._per_minute = per_minute_limit
        self._per_day = per_day_limit
        self._model_per_day = model_per_day_limit

    def consume_ip(self, ip_hash: str) -> IpThrottleResult:
        now = int(datetime.now(UTC).timestamp())
        minute_bucket = now // _MINUTE_SECONDS
        day_bucket = now // _DAY_SECONDS
        if not self._consume(
            pk=f"PLAYIP#{ip_hash}",
            sk=f"MIN#{minute_bucket}",
            limit=self._per_minute,
            ttl=minute_bucket * _MINUTE_SECONDS + _MINUTE_TTL_SAFETY_SECONDS,
        ):
            return IpThrottleResult.MINUTE_EXCEEDED
        if not self._consume(
            pk=f"PLAYIP#{ip_hash}",
            sk=f"DAY#{day_bucket}",
            limit=self._per_day,
            ttl=day_bucket * _DAY_SECONDS + _DAY_TTL_SAFETY_SECONDS,
        ):
            return IpThrottleResult.DAY_EXCEEDED
        return IpThrottleResult.ALLOWED

    def consume_model_call(self) -> bool:
        now = int(datetime.now(UTC).timestamp())
        day_bucket = now // _DAY_SECONDS
        return self._consume(
            pk="PLAYMODEL",
            sk=f"DAY#{day_bucket}",
            limit=self._model_per_day,
            ttl=day_bucket * _DAY_SECONDS + _DAY_TTL_SAFETY_SECONDS,
        )

    def _consume(self, pk: str, sk: str, limit: int, ttl: int) -> bool:
        try:
            self._table.update_item(
                Key={"pk": pk, "sk": sk},
                UpdateExpression="ADD #n :one SET #ttl = if_not_exists(#ttl, :ttl)",
                ConditionExpression="attribute_not_exists(#n) OR #n < :limit",
                ExpressionAttributeNames={"#n": "count", "#ttl": "ttl"},
                ExpressionAttributeValues={
                    ":one": 1,
                    ":limit": limit,
                    ":ttl": ttl,
                },
            )
            return True
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code == "ConditionalCheckFailedException":
                return False
            raise ThrottleStoreError(code or "throttle_store_error") from error
        except BotoCoreError as error:
            raise ThrottleStoreError(type(error).__name__) from error
