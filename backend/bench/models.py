from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.detect.types import Detection, IdentifierType


_FORBID_EXTRA = ConfigDict(extra="forbid")


class Language(StrEnum):
    EN = "en"
    HI = "hi"
    HINGLISH = "hinglish"


class Split(StrEnum):
    TUNE = "tune"
    TEST = "test"
    REDTEAM = "redteam"


class DetectorStatus(StrEnum):
    RAN = "ran"
    NOT_RUN = "not_run"


class Sample(BaseModel):
    model_config = _FORBID_EXTRA

    id: str
    split: Split
    language: Language
    text: str
    spans: list[Detection]
    tags: list[str]


class TypeScore(BaseModel):
    model_config = _FORBID_EXTRA

    identifier_type: IdentifierType
    gold: int
    caught: int
    supported: bool
    recall: float | None


class LanguageScore(BaseModel):
    model_config = _FORBID_EXTRA

    language: Language
    gold: int
    caught: int
    recall: float | None


class DetectorResult(BaseModel):
    model_config = _FORBID_EXTRA

    name: str
    status: DetectorStatus
    reason: str | None
    by_type: list[TypeScore]
    by_language: list[LanguageScore]
    recall: float | None
    recall_any_type: float | None
    recall_supported_types: float | None
    precision: float | None
    false_alarms: int
    clean_messages_flagged: int
    latency_ms_p50: float | None
    latency_ms_p95: float | None
    cost_per_1000_usd: float | None


class BenchmarkResults(BaseModel):
    model_config = _FORBID_EXTRA

    generated_at: datetime
    split: Split
    sample_count: int
    dataset_sha256: str
    detectors: list[DetectorResult]
