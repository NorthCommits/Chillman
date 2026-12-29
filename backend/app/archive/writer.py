import base64
import json
import os
from datetime import datetime
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict

_NONCE_BYTES = 12


class ArchivedMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str
    content: str


class ArchiveRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    app_id: str
    user_hash: str
    created_at: datetime
    messages: list[ArchivedMessage]


class ArchiveWriter:
    def __init__(self, session: Any, bucket_name: str, kms_key_id: str) -> None:
        self._kms = session.client("kms")
        self._s3 = session.client("s3")
        self._bucket_name = bucket_name
        self._kms_key_id = kms_key_id

    def write(self, record: ArchiveRecord) -> None:
        generated = self._kms.generate_data_key(
            KeyId=self._kms_key_id, KeySpec="AES_256"
        )
        plaintext_key = generated["Plaintext"]
        wrapped_key = generated["CiphertextBlob"]
        nonce = os.urandom(_NONCE_BYTES)
        serialised = record.model_dump_json().encode("utf-8")
        ciphertext = AESGCM(plaintext_key).encrypt(nonce, serialised, None)
        bundle = json.dumps(
            {
                "nonce": base64.b64encode(nonce).decode("ascii"),
                "wrapped_key": base64.b64encode(wrapped_key).decode("ascii"),
                "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
            }
        ).encode("utf-8")
        key = (
            f"archives/{record.app_id}/"
            f"{record.created_at.isoformat()}/{record.request_id}.bin"
        )
        self._s3.put_object(
            Bucket=self._bucket_name,
            Key=key,
            Body=bundle,
            ServerSideEncryption="aws:kms",
            SSEKMSKeyId=self._kms_key_id,
        )
