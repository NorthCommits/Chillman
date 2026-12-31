from pydantic import BaseModel, ConfigDict, Field

from app.detect.types import IdentifierType


_FORBID_EXTRA = ConfigDict(extra="forbid")

MAX_PLAYGROUND_TEXT_CHARS = 1000


class PlaygroundRequest(BaseModel):
    model_config = _FORBID_EXTRA

    text: str = Field(min_length=1, max_length=MAX_PLAYGROUND_TEXT_CHARS)
    use_model: bool = False


class PlaygroundDetection(BaseModel):
    model_config = _FORBID_EXTRA

    identifier_type: IdentifierType
    start: int
    end: int
    token: str


class PlaygroundResponse(BaseModel):
    model_config = _FORBID_EXTRA

    masked_text: str
    detections: list[PlaygroundDetection]
    reply_masked: str | None = None
    reply_restored: str | None = None
    model_error: str | None = None
