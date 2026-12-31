from typing import Any, Literal, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError
from pydantic import BaseModel

from app.core.errors import ModelFailedError, ModelTimeoutError

# API Gateway gives up at 30 seconds, so there is no room for a second attempt.
BEDROCK_CONFIG = Config(
    connect_timeout=2,
    read_timeout=25,
    retries={"total_max_attempts": 1, "mode": "standard"},
)
_TIMEOUT_CODES = {
    "ThrottlingException",
    "ModelTimeoutException",
    "ServiceUnavailableException",
}


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ModelReply(BaseModel):
    text: str
    input_tokens: int
    output_tokens: int


class ModelClient(Protocol):
    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply: ...


class BedrockModelClient:
    def __init__(
        self,
        model_id: str,
        session: boto3.Session | None = None,
        client: Any | None = None,
        region_name: str | None = None,
    ) -> None:
        if client is None and session is None:
            raise ValueError("one of session or client is required")
        self._model_id = model_id
        self._client = client or session.client(
            "bedrock-runtime", region_name=region_name, config=BEDROCK_CONFIG
        )

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply:
        response = self._converse(messages, max_output_tokens)
        blocks = response["output"]["message"]["content"]
        text = "".join(block["text"] for block in blocks if "text" in block)
        if not text.strip():
            raise ModelFailedError(status_code=502, reason="empty_output")
        return ModelReply(
            text=text,
            input_tokens=response["usage"]["inputTokens"],
            output_tokens=response["usage"]["outputTokens"],
        )

    def _converse(self, messages: list[ChatMessage], max_output_tokens: int) -> dict[str, Any]:
        request: dict[str, Any] = {
            "modelId": self._model_id,
            "messages": [
                {"role": message.role, "content": [{"text": message.content}]}
                for message in messages
                if message.role != "system"
            ],
            "inferenceConfig": {"maxTokens": max_output_tokens},
        }
        system = [{"text": message.content} for message in messages if message.role == "system"]
        if system:
            request["system"] = system
        # AWS error text can quote the request, so nothing from it is kept or chained.
        try:
            return self._client.converse(**request)
        except (ConnectTimeoutError, ReadTimeoutError):
            raise ModelTimeoutError(status_code=504, reason="model_timeout") from None
        except ClientError as error:
            code = error.response["Error"]["Code"]
            if code in _TIMEOUT_CODES:
                raise ModelTimeoutError(
                    status_code=504, reason="model_timeout", provider_error_code=code
                ) from None
            raise ModelFailedError(
                status_code=502, reason="model_error", provider_error_code=code
            ) from None
        except Exception:
            raise ModelFailedError(status_code=502, reason="model_error") from None
