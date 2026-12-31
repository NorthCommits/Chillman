import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler

from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings

_PAYLOAD_ATTR = "chilman_payload"
_ROUTED_LOGGERS = ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi")
_QUIET_LOGGERS = ("mangum", "botocore", "openai", "httpx", "httpx2", "httpcore")
_LEVEL_WIDTH = 6
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S UTC"
_FIELD_ORDER = (
    "route",
    "status",
    "duration",
    "request_id",
    "app_id",
    "exception_class",
    "provider_error_code",
    "masked_type_counts",
)


class LogFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str | None = None
    app_id: str | None = None
    route: str | None = None
    status: int | None = None
    duration_ms: int | None = None
    masked_type_counts: dict[str, int] | None = None
    exception_class: str | None = None
    provider_error_code: str | None = None


def _scrub(value: str) -> str:
    return value.replace("\n", "\\n").replace("\r", "\\r")


def _render_masked_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "none"
    return ",".join(f"{key}:{counts[key]}" for key in sorted(counts))


def _render_value(key: str, value: object) -> str:
    if key == "masked_type_counts" and isinstance(value, dict):
        return _render_masked_counts(value)
    return _scrub(str(value))


def _render_pairs(payload: dict[str, object]) -> list[str]:
    rendered: dict[str, str] = {}
    duration_ms = payload.get("duration_ms")
    if duration_ms is not None:
        rendered["duration"] = f"{duration_ms}ms"
    for key, value in payload.items():
        if key in ("time", "level", "event", "duration_ms") or value is None:
            continue
        rendered[key] = _render_value(key, value)
    pairs: list[str] = []
    for key in _FIELD_ORDER:
        if key in rendered:
            pairs.append(f"{key}={rendered.pop(key)}")
    for key, value in rendered.items():
        pairs.append(f"{key}={value}")
    return pairs


class _PlainFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = getattr(record, _PAYLOAD_ATTR, None)
        timestamp = datetime.fromtimestamp(record.created, UTC).strftime(_TIME_FORMAT)
        level = record.levelname.ljust(_LEVEL_WIDTH)
        if payload is None:
            return f"{timestamp}  {level}  unstructured  logger={_scrub(record.name)}"
        event = _scrub(str(payload.get("event", "unstructured")))
        pairs = _render_pairs(payload)
        suffix = ("  " + " ".join(pairs)) if pairs else ""
        return f"{timestamp}  {level}  {event}{suffix}"


def _build_handlers(settings: Settings) -> list[logging.Handler]:
    formatter = _PlainFormatter()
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
        existing.close()
        logger.removeHandler(existing)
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
    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def safe_log(logger: logging.Logger, level: int, event: str, fields: LogFields) -> None:
    payload: dict[str, object] = {
        "time": datetime.now(UTC).strftime(_TIME_FORMAT),
        "level": logging.getLevelName(level),
        "event": event,
    }
    for key, value in fields.model_dump(exclude_none=True).items():
        payload[key] = value
    logger.log(level, "", extra={_PAYLOAD_ATTR: payload})
