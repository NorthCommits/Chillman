import re
import uuid
from typing import Annotated

import boto3
from fastapi import Depends, Header, Request

from app.api.schemas import REF_PATTERN, ChatRequest, RequestContext
from app.apps.keys import KeyRecord, KeyStore
from app.archive.writer import ArchiveWriter
from app.audit.events import EventStore
from app.consent.store import ConsentStore
from app.core.aws import create_session
from app.core.errors import ChilmanError
from app.core.identity import hash_user
from app.core.pipeline import ChatPipeline
from app.core.settings import Settings, get_settings
from app.detect.rules import RuleDetector
from app.llm.client import BedrockModelClient, ModelClient
from app.vault.vault import Vault

_REF = re.compile(REF_PATTERN)


def get_aws_session(settings: Settings = Depends(get_settings)) -> boto3.Session:
    return create_session(settings)


def get_key_store(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> KeyStore:
    return KeyStore(session=session, table_name=settings.chilman_main_table)


def get_consent_store(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> ConsentStore:
    return ConsentStore(session=session, table_name=settings.chilman_main_table)


def get_vault(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> Vault:
    return Vault(
        session=session,
        main_table_name=settings.chilman_main_table,
        keys_table_name=settings.chilman_keys_table,
        kms_key_id=settings.chilman_kms_key_id,
    )


def get_archive_writer(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> ArchiveWriter:
    return ArchiveWriter(
        session=session,
        bucket_name=settings.chilman_archive_bucket,
        kms_key_id=settings.chilman_archive_kms_key_id,
    )


def get_event_store(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> EventStore:
    return EventStore(session=session, table_name=settings.chilman_main_table)


def get_model_client(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> ModelClient:
    return BedrockModelClient(model_id=settings.chilman_model_id, session=session)


def get_pipeline(
    detector_dep: RuleDetector = Depends(lambda: RuleDetector()),
    vault: Vault = Depends(get_vault),
    consent: ConsentStore = Depends(get_consent_store),
    archive: ArchiveWriter = Depends(get_archive_writer),
    events: EventStore = Depends(get_event_store),
    model: ModelClient = Depends(get_model_client),
) -> ChatPipeline:
    return ChatPipeline(
        detector=detector_dep,
        vault=vault,
        consent=consent,
        archive=archive,
        events=events,
        model=model,
    )


def _check_ref(value: str, reason: str) -> None:
    if not _REF.fullmatch(value):
        raise ChilmanError(status_code=422, reason=reason)


def authenticate(
    request: Request,
    x_chilman_api_key: Annotated[str | None, Header()] = None,
    keys: KeyStore = Depends(get_key_store),
) -> KeyRecord:
    if not x_chilman_api_key:
        raise ChilmanError(status_code=401, reason="bad_key")
    record = keys.authenticate(x_chilman_api_key)
    if record is None:
        raise ChilmanError(status_code=401, reason="bad_key")
    if not keys.consume_quota(record):
        raise ChilmanError(status_code=429, reason="rate_limited")
    return record


def build_chat_context(
    request: Request,
    body: ChatRequest,
    key: KeyRecord = Depends(authenticate),
    x_chilman_purpose: Annotated[str | None, Header()] = None,
    x_chilman_user: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),
) -> RequestContext:
    if not x_chilman_purpose:
        raise ChilmanError(status_code=422, reason="bad_request")
    if not x_chilman_user:
        raise ChilmanError(status_code=422, reason="bad_request")
    _check_ref(x_chilman_purpose, "bad_request")
    _check_ref(x_chilman_user, "bad_request")
    session_id = body.session_id or getattr(request.state, "request_id", uuid.uuid4().hex[:16])
    _check_ref(session_id, "bad_request")
    total = sum(len(message.content) for message in body.messages)
    if total > 20_000:
        raise ChilmanError(status_code=422, reason="bad_request")
    return RequestContext(
        request_id=request.state.request_id,
        app_id=key.app_id,
        user_hash=hash_user(settings.chilman_hash_secret, key.app_id, x_chilman_user),
        user_ref=x_chilman_user,
        purpose=x_chilman_purpose,
        session_id=session_id,
    )


def build_user_context(
    request: Request,
    user_ref: str,
    key: KeyRecord = Depends(authenticate),
    settings: Settings = Depends(get_settings),
) -> RequestContext:
    _check_ref(user_ref, "bad_request")
    return RequestContext(
        request_id=request.state.request_id,
        app_id=key.app_id,
        user_hash=hash_user(settings.chilman_hash_secret, key.app_id, user_ref),
        user_ref=user_ref,
        purpose="erasure",
        session_id=request.state.request_id,
    )
