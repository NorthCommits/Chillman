# safe_log is the only emission path; LogFields has no free-text slot so caller input
# (bodies, identifiers, mappings, exception messages) cannot reach a log field. exception_class
# is a bounded set of type names, never user input.

import json
import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler

from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings

_PAYLOAD_ATTR = "chilman_payload"
_ROUTED_LOGGERS = ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi")


class LogFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str | None = None
    app_id: str | None = None
    route: str | None = None
    status: int | None = None
    duration_ms: int | None = None
    masked_type_counts: dict[str, int] | None = None
    exception_class: str | None = None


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


def _build_handlers(settings: Settings) -> list[logging.Handler]:
    formatter = _JsonFormatter()
    handlers: list[logging.Handler] = []
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    handlers.append(stream)
    if settings.chilman_log_file:
        rotating = RotatingFileHandler(
            settings.chilman_log_file, maxBytes=10_000_000, backupCount=5
        )
        rotating.setFormatter(formatter)
        handlers.append(rotating)
    return handlers


def _attach(logger: logging.Logger, handlers: list[logging.Handler], propagate: bool) -> None:
    for existing in list(logger.handlers):
        logger.removeHandler(existing)
        existing.close()
    for handler in handlers:
        logger.addHandler(handler)
    logger.propagate = propagate


def configure_logging(settings: Settings) -> None:
    handlers = _build_handlers(settings)
    root = logging.getLogger()
    _attach(root, handlers, propagate=True)
    root.setLevel(logging.INFO)
    for name in _ROUTED_LOGGERS:
        _attach(logging.getLogger(name), handlers, propagate=False)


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
