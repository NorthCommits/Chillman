"""Structured JSON logging. safe_log is the only emission path: never call logger.info/warning/error
with a raw string that may carry caller input (bodies, identifiers, mappings, exception text)."""

import json
import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler

from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings

_PAYLOAD_ATTR = "chilman_payload"


class LogFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str | None = None
    app_id: str | None = None
    route: str | None = None
    status: int | None = None
    duration_ms: int | None = None
    masked_type_counts: dict[str, int] | None = None


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = getattr(record, _PAYLOAD_ATTR, None)
        if payload is None:
            payload = {
                "time": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "event": "unstructured",
            }
        return json.dumps(payload, separators=(",", ":"))


def configure_logging(settings: Settings) -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    formatter = _JsonFormatter()
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    root.addHandler(stream)
    if settings.chilman_log_file:
        rotating = RotatingFileHandler(
            settings.chilman_log_file, maxBytes=10_000_000, backupCount=5
        )
        rotating.setFormatter(formatter)
        root.addHandler(rotating)
    root.setLevel(logging.INFO)


def safe_log(logger: logging.Logger, level: int, event: str, fields: LogFields) -> None:
    validated = LogFields.model_validate(fields.model_dump())
    payload = {
        "time": datetime.now(UTC).isoformat(),
        "level": logging.getLevelName(level),
        "event": event,
    }
    for key, value in validated.model_dump().items():
        if value is not None:
            payload[key] = value
    logger.log(level, "", extra={_PAYLOAD_ATTR: payload})
