import logging

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_model_client,
    get_playground_throttle_store,
    get_source_ip_hash,
)
from app.api.playground_schemas import (
    PlaygroundDetection,
    PlaygroundRequest,
    PlaygroundResponse,
)
from app.apps.playground_throttle import (
    IpThrottleResult,
    PlaygroundThrottleStore,
    ThrottleStoreError,
)
from app.core.errors import ChilmanError, ModelTimeoutError
from app.core.logging import LogFields, safe_log
from app.detect.rules import RuleDetector
from app.llm.client import ChatMessage, ModelClient
from app.tokens.tokeniser import TokenSession, find_tokens, restore, tokenise

PLAYGROUND_MAX_OUTPUT_TOKENS = 256

router = APIRouter()
_logger = logging.getLogger("chilman.playground")


def _count_types(detections: list[PlaygroundDetection]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for detection in detections:
        key = detection.identifier_type.value
        counts[key] = counts.get(key, 0) + 1
    return counts


def _call_model(model: ModelClient, masked_text: str) -> tuple[str | None, str | None]:
    messages = [ChatMessage(role="user", content=masked_text)]
    try:
        reply = model.complete(messages, PLAYGROUND_MAX_OUTPUT_TOKENS)
    except ModelTimeoutError:
        return None, "model_timeout"
    except Exception:
        return None, "model_error"
    return reply.text, None


@router.post("/v1/playground/run", response_model=PlaygroundResponse)
def playground_run(
    body: PlaygroundRequest,
    model: ModelClient = Depends(get_model_client),
    throttle: PlaygroundThrottleStore = Depends(get_playground_throttle_store),
    source_ip_hash: str = Depends(get_source_ip_hash),
) -> PlaygroundResponse:
    throttle_failed = False
    try:
        ip_result = throttle.consume_ip(source_ip_hash)
    except ThrottleStoreError:
        ip_result = IpThrottleResult.ALLOWED
        throttle_failed = True
    if ip_result == IpThrottleResult.MINUTE_EXCEEDED:
        raise ChilmanError(status_code=429, reason="rate_limited")
    if ip_result == IpThrottleResult.DAY_EXCEEDED:
        raise ChilmanError(status_code=429, reason="daily_limit")

    detector = RuleDetector()
    raw_detections = detector.detect(body.text)
    reserved = find_tokens(body.text)
    session = TokenSession(existing=[])
    masked_text = tokenise(body.text, raw_detections, session, reserved)

    detections: list[PlaygroundDetection] = []
    for detection in raw_detections:
        value = body.text[detection.start : detection.end]
        token = session.token_for(detection.identifier_type, value)
        detections.append(
            PlaygroundDetection(
                identifier_type=detection.identifier_type,
                start=detection.start,
                end=detection.end,
                token=token,
            )
        )

    reply_masked: str | None = None
    reply_restored: str | None = None
    model_error: str | None = None
    if body.use_model:
        model_allowed = False
        if not throttle_failed:
            try:
                model_allowed = throttle.consume_model_call()
            except ThrottleStoreError:
                throttle_failed = True
        if throttle_failed:
            model_error = "throttle_failed"
        elif not model_allowed:
            model_error = "model_limit"
        else:
            reply_masked, model_error = _call_model(model, masked_text)
            if reply_masked is not None:
                result = restore(reply_masked, session.new_mappings, reserved)
                reply_restored = result.text

    safe_log(
        _logger,
        logging.INFO,
        "playground_run",
        LogFields(
            route="/v1/playground/run",
            masked_type_counts=_count_types(detections),
        ),
    )

    return PlaygroundResponse(
        masked_text=masked_text,
        detections=detections,
        reply_masked=reply_masked,
        reply_restored=reply_restored,
        model_error=model_error,
    )
