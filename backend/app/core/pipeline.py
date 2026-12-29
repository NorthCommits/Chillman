import logging
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from app.api.schemas import BlockReason, ChatRequest, RequestContext
from app.apps.keys import KeyRecord, KeyStore
from app.archive.writer import ArchivedMessage, ArchiveRecord, ArchiveWriter
from app.audit.events import Event, EventStore, Outcome
from app.consent.store import ConsentStore
from app.core.errors import ChilmanError, ModelFailedError, ModelTimeoutError
from app.core.logging import LogFields, safe_log
from app.detect.types import Detector, IdentifierType
from app.llm.client import ChatMessage, ModelClient
from app.tokens.tokeniser import (
    TokenSession,
    find_tokens,
    restore,
    tokenise,
)
from app.vault.vault import TokenConflictError, Vault

_logger = logging.getLogger("chilman.pipeline")


class ChatResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    unknown_tokens: list[str]
    masked_counts: dict[str, int]
    input_tokens: int
    output_tokens: int


class PipelineBlocked(ChilmanError):
    pass


def _count_types(counts_by_type: dict[IdentifierType, int]) -> dict[str, int]:
    return {identifier_type.value: count for identifier_type, count in counts_by_type.items()}


def _mask_messages(
    messages: list[ChatMessage],
    detector: Detector,
    session: TokenSession,
    reserved: set[str],
) -> tuple[list[ChatMessage], dict[IdentifierType, int]]:
    masked: list[ChatMessage] = []
    counts: dict[IdentifierType, int] = {}
    for message in messages:
        detections = detector.detect(message.content)
        for detection in detections:
            counts[detection.identifier_type] = counts.get(detection.identifier_type, 0) + 1
        masked_text = tokenise(message.content, detections, session, reserved)
        masked.append(ChatMessage(role=message.role, content=masked_text))
    return masked, counts


class ChatPipeline:
    def __init__(
        self,
        detector: Detector,
        vault: Vault,
        consent: ConsentStore,
        archive: ArchiveWriter,
        events: EventStore,
        model: ModelClient,
        keys: KeyStore,
    ) -> None:
        self._detector = detector
        self._vault = vault
        self._consent = consent
        self._archive = archive
        self._events = events
        self._model = model
        self._keys = keys

    def run(self, context: RequestContext, key: KeyRecord, request: ChatRequest) -> ChatResult:
        started = datetime.now(UTC)

        if not self._keys.consume_quota(key):
            self._write_event(
                context, started, Outcome.BLOCKED, BlockReason.RATE_LIMITED, {}, 0, 0
            )
            raise PipelineBlocked(429, "rate_limited")

        try:
            granted = self._consent.is_granted(context.user_hash, context.purpose)
        except Exception:
            self._write_event(
                context, started, Outcome.FAILED, BlockReason.CONSENT_FAILED, {}, 0, 0
            )
            raise PipelineBlocked(503, "consent_failed") from None
        if not granted:
            self._write_event(
                context, started, Outcome.BLOCKED, BlockReason.NO_CONSENT, {}, 0, 0
            )
            raise PipelineBlocked(403, "no_consent")

        reserved = self._collect_reserved(request)

        try:
            session = TokenSession(existing=self._vault.load(context.user_hash, context.session_id))
            masked, counts = _mask_messages(request.messages, self._detector, session, reserved)
        except Exception:
            self._write_event(
                context, started, Outcome.FAILED, BlockReason.DETECTION_FAILED, {}, 0, 0
            )
            raise PipelineBlocked(503, "detection_failed") from None

        saved = False
        for attempt in range(2):
            try:
                self._vault.save(context.user_hash, context.session_id, session.new_mappings)
                saved = True
                break
            except TokenConflictError:
                if attempt == 0:
                    try:
                        session = TokenSession(
                            existing=self._vault.load(context.user_hash, context.session_id)
                        )
                        masked, counts = _mask_messages(
                            request.messages, self._detector, session, reserved
                        )
                    except Exception:
                        self._write_event(
                            context, started, Outcome.FAILED,
                            BlockReason.DETECTION_FAILED, {}, 0, 0,
                        )
                        raise PipelineBlocked(503, "detection_failed") from None
                    continue
                self._write_event(
                    context, started, Outcome.FAILED, BlockReason.VAULT_FAILED,
                    _count_types(counts), 0, 0,
                )
                raise PipelineBlocked(503, "vault_failed") from None
            except Exception:
                self._write_event(
                    context, started, Outcome.FAILED, BlockReason.VAULT_FAILED,
                    _count_types(counts), 0, 0,
                )
                raise PipelineBlocked(503, "vault_failed") from None
        if not saved:
            raise PipelineBlocked(503, "vault_failed")

        try:
            self._archive.write(
                ArchiveRecord(
                    request_id=context.request_id,
                    app_id=context.app_id,
                    user_hash=context.user_hash,
                    created_at=started,
                    messages=[
                        ArchivedMessage(role=message.role, content=message.content)
                        for message in masked
                    ],
                )
            )
        except Exception:
            self._write_event(
                context, started, Outcome.FAILED, BlockReason.ARCHIVE_FAILED,
                _count_types(counts), 0, 0,
            )
            raise PipelineBlocked(503, "archive_failed") from None

        try:
            reply = self._model.complete(masked, request.max_tokens)
        except ModelTimeoutError:
            self._write_event(
                context, started, Outcome.FAILED, BlockReason.MODEL_TIMEOUT,
                _count_types(counts), 0, 0,
            )
            raise
        except ModelFailedError as error:
            reason = (
                BlockReason.EMPTY_MODEL_OUTPUT
                if error.reason == "empty_output"
                else BlockReason.MODEL_ERROR
            )
            self._write_event(
                context, started, Outcome.FAILED, reason, _count_types(counts), 0, 0,
            )
            raise

        try:
            stored = self._vault.load(context.user_hash, context.session_id)
            restored = restore(reply.text, stored, reserved)
        except Exception:
            self._write_event(
                context, started, Outcome.FAILED, BlockReason.RESTORE_FAILED,
                _count_types(counts), reply.input_tokens, reply.output_tokens,
            )
            raise PipelineBlocked(502, "restore_failed") from None

        self._write_event(
            context, started, Outcome.COMPLETED, None, _count_types(counts),
            reply.input_tokens, reply.output_tokens,
        )
        return ChatResult(
            text=restored.text,
            unknown_tokens=restored.unknown_tokens,
            masked_counts=_count_types(counts),
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
        )

    def record_erasure(self, context: RequestContext) -> None:
        started = datetime.now(UTC)
        self._write_event(context, started, Outcome.ERASED, None, {}, 0, 0)

    def _collect_reserved(self, request: ChatRequest) -> set[str]:
        reserved: set[str] = set()
        for message in request.messages:
            reserved |= find_tokens(message.content)
        return reserved

    def _write_event(
        self,
        context: RequestContext,
        started: datetime,
        outcome: Outcome,
        block_reason: BlockReason | None,
        type_counts: dict[str, int],
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        latency_ms = int((datetime.now(UTC) - started).total_seconds() * 1000)
        try:
            self._events.write(
                Event(
                    request_id=context.request_id,
                    app_id=context.app_id,
                    user_hash=context.user_hash,
                    purpose=context.purpose,
                    created_at=started,
                    outcome=outcome,
                    block_reason=block_reason,
                    type_counts={IdentifierType(name): count for name, count in type_counts.items()},
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            )
        except Exception as exc:
            safe_log(
                _logger,
                logging.ERROR,
                "event_write_failed",
                LogFields(request_id=context.request_id, exception_class=type(exc).__name__),
            )
