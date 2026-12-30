from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import (
    build_consent_context,
    build_user_context,
    get_consent_store,
    get_event_store,
    get_pipeline,
    get_vault,
)
from app.api.schemas import (
    ErasureReceipt,
    EventList,
    EventOut,
    RequestContext,
    RetainedItem,
)
from app.audit.events import EventStore
from app.consent.store import ConsentStore
from app.core.pipeline import ChatPipeline
from app.vault.vault import Vault

router = APIRouter()

_ARCHIVE_RETENTION_DAYS = 365


@router.put("/v1/users/{user_ref}/consents/{purpose}", status_code=204)
def grant_consent(
    context: RequestContext = Depends(build_consent_context),
    consent: ConsentStore = Depends(get_consent_store),
) -> Response:
    consent.grant(context.user_hash, context.purpose)
    return Response(status_code=204)


@router.delete("/v1/users/{user_ref}/consents/{purpose}", status_code=204)
def withdraw_consent(
    context: RequestContext = Depends(build_consent_context),
    consent: ConsentStore = Depends(get_consent_store),
) -> Response:
    consent.withdraw(context.user_hash, context.purpose)
    return Response(status_code=204)


@router.get("/v1/users/{user_ref}/events", response_model=EventList)
def list_events(
    context: RequestContext = Depends(build_user_context),
    events: EventStore = Depends(get_event_store),
) -> EventList:
    rows = events.for_user(context.user_hash)
    out = [
        EventOut(
            request_id=event.request_id,
            purpose=event.purpose,
            created_at=event.created_at,
            outcome=event.outcome.value,
            block_reason=event.block_reason.value if event.block_reason else None,
            type_counts={key.value: count for key, count in event.type_counts.items()},
            latency_ms=event.latency_ms,
            input_tokens=event.input_tokens,
            output_tokens=event.output_tokens,
        )
        for event in rows
        if event.app_id == context.app_id
    ]
    return EventList(events=out)


@router.delete("/v1/users/{user_ref}", response_model=ErasureReceipt)
def erase_user(
    context: RequestContext = Depends(build_user_context),
    consent: ConsentStore = Depends(get_consent_store),
    vault: Vault = Depends(get_vault),
    pipeline: ChatPipeline = Depends(get_pipeline),
) -> ErasureReceipt:
    erased_at = datetime.now(UTC)
    consent_deleted = consent.delete_user(context.user_hash)
    counts = vault.destroy_user(context.user_hash)
    pipeline.record_erasure(context)
    return ErasureReceipt(
        request_id=context.request_id,
        user_ref=context.user_ref,
        erased_at=erased_at,
        destroyed={
            "data_keys": counts.data_keys,
            "token_mappings": counts.token_mappings,
            "consent": consent_deleted,
        },
        retained=[
            RetainedItem(
                what="archive",
                reason="legal_hold_1y",
                until=erased_at + timedelta(days=_ARCHIVE_RETENTION_DAYS),
            ),
            RetainedItem(what="events", reason="audit_trail", until=None),
        ],
    )
