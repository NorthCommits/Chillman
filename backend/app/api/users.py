from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    build_user_context,
    get_consent_store,
    get_vault,
)
from app.api.schemas import ErasureReceipt, RequestContext, RetainedItem
from app.consent.store import ConsentStore
from app.vault.vault import Vault

router = APIRouter()

_ARCHIVE_RETENTION_DAYS = 365


@router.delete("/v1/users/{user_ref}", response_model=ErasureReceipt)
def erase_user(
    context: RequestContext = Depends(build_user_context),
    consent: ConsentStore = Depends(get_consent_store),
    vault: Vault = Depends(get_vault),
) -> ErasureReceipt:
    erased_at = datetime.now(UTC)
    consent_deleted = consent.delete_user(context.user_hash)
    counts = vault.destroy_user(context.user_hash)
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
            )
        ],
    )
