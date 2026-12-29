import base64
import hashlib
import os
from typing import Any

from botocore.exceptions import ClientError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict

from app.detect.types import IdentifierType
from app.tokens.tokeniser import TokenMapping

_NONCE_BYTES = 12
_SESSION_PREFIX = "SESSION#"
_TOKEN_PREFIX = "#TOKEN#"


class TokenConflictError(RuntimeError):
    pass


class DestroyedCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data_keys: int
    token_mappings: int


class Vault:
    def __init__(
        self,
        session: Any,
        main_table_name: str,
        keys_table_name: str,
        kms_key_id: str,
    ) -> None:
        self._kms = session.client("kms")
        dynamodb = session.resource("dynamodb")
        self._main = dynamodb.Table(main_table_name)
        self._keys = dynamodb.Table(keys_table_name)
        self._kms_key_id = kms_key_id

    def save(
        self,
        user_hash: str,
        session_id: str,
        mappings: list[TokenMapping],
    ) -> None:
        if not mappings:
            return
        wrapped_key = self._ensure_wrapped_key(user_hash)
        plaintext_key = self._kms.decrypt(CiphertextBlob=wrapped_key)["Plaintext"]
        aesgcm = AESGCM(plaintext_key)
        pk = f"USER#{user_hash}"
        for mapping in mappings:
            nonce = os.urandom(_NONCE_BYTES)
            ciphertext = aesgcm.encrypt(nonce, mapping.value.encode("utf-8"), None)
            value_hash = hashlib.sha256(mapping.value.encode("utf-8")).hexdigest()
            sk = f"{_SESSION_PREFIX}{session_id}{_TOKEN_PREFIX}{mapping.token}"
            try:
                self._main.put_item(
                    Item={
                        "pk": pk,
                        "sk": sk,
                        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
                        "nonce": base64.b64encode(nonce).decode("ascii"),
                        "identifier_type": mapping.identifier_type.value,
                        "value_hash": value_hash,
                    },
                    ConditionExpression="attribute_not_exists(pk) OR value_hash = :h",
                    ExpressionAttributeValues={":h": value_hash},
                )
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                    raise TokenConflictError(mapping.token) from None
                raise

    def load(self, user_hash: str, session_id: str) -> list[TokenMapping]:
        pk = f"USER#{user_hash}"
        wrapped = self._keys.get_item(Key={"pk": pk}).get("Item")
        if wrapped is None:
            return []
        plaintext_key = self._kms.decrypt(
            CiphertextBlob=base64.b64decode(wrapped["wrapped_key"])
        )["Plaintext"]
        aesgcm = AESGCM(plaintext_key)
        items: list[dict[str, Any]] = []
        prefix = f"{_SESSION_PREFIX}{session_id}{_TOKEN_PREFIX}"
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk AND begins_with(sk, :sk)",
            "ExpressionAttributeValues": {":pk": pk, ":sk": prefix},
        }
        while True:
            response = self._main.query(**kwargs)
            items.extend(response.get("Items", []))
            last = response.get("LastEvaluatedKey")
            if last is None:
                break
            kwargs["ExclusiveStartKey"] = last
        mappings: list[TokenMapping] = []
        for item in items:
            token = str(item["sk"])[len(prefix):]
            plaintext = aesgcm.decrypt(
                base64.b64decode(item["nonce"]),
                base64.b64decode(item["ciphertext"]),
                None,
            ).decode("utf-8")
            mappings.append(
                TokenMapping(
                    token=token,
                    identifier_type=IdentifierType(item["identifier_type"]),
                    value=plaintext,
                )
            )
        mappings.sort(key=lambda m: m.token)
        return mappings

    def destroy_user(self, user_hash: str) -> DestroyedCounts:
        pk = f"USER#{user_hash}"
        key_response = self._keys.delete_item(
            Key={"pk": pk}, ReturnValues="ALL_OLD"
        )
        data_keys = 1 if key_response.get("Attributes") else 0
        deleted = 0
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk AND begins_with(sk, :sk)",
            "ExpressionAttributeValues": {":pk": pk, ":sk": _SESSION_PREFIX},
            "ProjectionExpression": "pk, sk",
        }
        while True:
            response = self._main.query(**kwargs)
            for item in response.get("Items", []):
                self._main.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
                deleted += 1
            last = response.get("LastEvaluatedKey")
            if last is None:
                break
            kwargs["ExclusiveStartKey"] = last
        return DestroyedCounts(data_keys=data_keys, token_mappings=deleted)

    def _ensure_wrapped_key(self, user_hash: str) -> bytes:
        pk = f"USER#{user_hash}"
        existing = self._keys.get_item(Key={"pk": pk}).get("Item")
        if existing is not None:
            return base64.b64decode(existing["wrapped_key"])
        generated = self._kms.generate_data_key(
            KeyId=self._kms_key_id, KeySpec="AES_256"
        )
        wrapped = generated["CiphertextBlob"]
        try:
            self._keys.put_item(
                Item={"pk": pk, "wrapped_key": base64.b64encode(wrapped).decode("ascii")},
                ConditionExpression="attribute_not_exists(pk)",
            )
            return wrapped
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        winner = self._keys.get_item(Key={"pk": pk})["Item"]
        return base64.b64decode(winner["wrapped_key"])
