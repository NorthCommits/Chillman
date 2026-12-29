from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.llm.client import ChatMessage

REF_PATTERN = r"^[a-z0-9-]{1,64}$"
MAX_TOTAL_CONTENT = 20_000
MAX_OUTPUT_TOKENS = 1024


class BlockReason(StrEnum):
    NO_CONSENT = "no_consent"
    RATE_LIMITED = "rate_limited"
    DETECTION_FAILED = "detection_failed"
    VAULT_FAILED = "vault_failed"
    ARCHIVE_FAILED = "archive_failed"
    MODEL_ERROR = "model_error"
    MODEL_TIMEOUT = "model_timeout"
    EMPTY_MODEL_OUTPUT = "empty_model_output"


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None
    max_tokens: int = Field(default=512, ge=1, le=MAX_OUTPUT_TOKENS)
    stream: Literal[False] = False
    session_id: str | None = None


class RequestContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    app_id: str
    user_hash: str
    user_ref: str
    purpose: str
    session_id: str


class ChatChoiceMessage(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str


class ChatChoice(BaseModel):
    index: int = 0
    message: ChatChoiceMessage
    finish_reason: str = "stop"


class ChatUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChilmanMeta(BaseModel):
    masked_counts: dict[str, int]
    unknown_tokens: list[str]


class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: ChatUsage
    chilman: ChilmanMeta


class RetainedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    what: str
    reason: str
    until: datetime


class ErasureReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    user_ref: str
    erased_at: datetime
    destroyed: dict[str, int]
    retained: list[RetainedItem]
