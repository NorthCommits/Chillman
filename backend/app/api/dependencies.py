import re
from typing import Annotated

import boto3
from fastapi import Depends, Header, Request

from app.api.schemas import (
    MAX_TOTAL_CONTENT,
    SESSION_PURPOSE_PATTERN,
    USER_REF_PATTERN,
    ChatRequest,
    RequestContext,
)
from app.apps.keys import KeyRecord, KeyStore
from app.apps.playground_throttle import PlaygroundThrottleStore, hash_ip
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
from app.llm.openai_compatible import OpenAICompatibleModelClient
from app.vault.vault import Vault

_SESSION_OR_PURPOSE = re.compile(SESSION_PURPOSE_PATTERN)
_USER = re.compile(USER_REF_PATTERN)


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


def get_playground_throttle_store(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> PlaygroundThrottleStore:
    return PlaygroundThrottleStore(
        session=session,
        table_name=settings.chilman_main_table,
        per_minute_limit=settings.chilman_playground_ip_limit_per_minute,
        per_day_limit=settings.chilman_playground_ip_limit_per_day,
        model_per_day_limit=settings.chilman_playground_model_limit_per_day,
    )


def _extract_source_ip(request: Request) -> str:
    event = request.scope.get("aws.event")
    if isinstance(event, dict):
        context = event.get("requestContext")
        if isinstance(context, dict):
            http_context = context.get("http")
            if isinstance(http_context, dict):
                source = http_context.get("sourceIp")
                if isinstance(source, str) and source:
                    return source
            identity = context.get("identity")
            if isinstance(identity, dict):
                source = identity.get("sourceIp")
                if isinstance(source, str) and source:
                    return source
    client = request.scope.get("client")
    if isinstance(client, (tuple, list)) and client:
        host = client[0]
        if isinstance(host, str) and host:
            return host
    return "unknown"


def get_source_ip_hash(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    return hash_ip(settings.chilman_hash_secret, _extract_source_ip(request))


def get_model_client(
    settings: Settings = Depends(get_settings),
    session: boto3.Session = Depends(get_aws_session),
) -> ModelClient:
    if settings.chilman_model_provider == "bedrock":
        return BedrockModelClient(
            model_id=settings.chilman_model_id,
            session=session,
            region_name=settings.model_region,
        )
    assert settings.chilman_llm_base_url is not None
    assert settings.chilman_llm_api_key is not None
    return OpenAICompatibleModelClient(
        model_id=settings.chilman_model_id,
        base_url=settings.chilman_llm_base_url,
        api_key=settings.chilman_llm_api_key.get_secret_value(),
    )


def get_pipeline(
    detector_dep: RuleDetector = Depends(lambda: RuleDetector()),
    vault: Vault = Depends(get_vault),
    consent: ConsentStore = Depends(get_consent_store),
    archive: ArchiveWriter = Depends(get_archive_writer),
    events: EventStore = Depends(get_event_store),
    model: ModelClient = Depends(get_model_client),
    keys: KeyStore = Depends(get_key_store),
) -> ChatPipeline:
    return ChatPipeline(
        detector=detector_dep,
        vault=vault,
        consent=consent,
        archive=archive,
        events=events,
        model=model,
        keys=keys,
    )


def _check(pattern: re.Pattern[str], value: str) -> None:
    if not pattern.fullmatch(value):
        raise ChilmanError(status_code=422, reason="bad_request")


def _parse_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise ChilmanError(status_code=401, reason="bad_key")
    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise ChilmanError(status_code=401, reason="bad_key")
    return token


def authenticate(
    authorization: Annotated[str | None, Header()] = None,
    keys: KeyStore = Depends(get_key_store),
) -> KeyRecord:
    token = _parse_bearer(authorization)
    record = keys.authenticate(token)
    if record is None:
        raise ChilmanError(status_code=401, reason="bad_key")
    return record


def enforce_rate_limit(
    key: KeyRecord = Depends(authenticate),
    keys: KeyStore = Depends(get_key_store),
) -> KeyRecord:
    if not keys.consume_quota(key):
        raise ChilmanError(status_code=429, reason="rate_limited")
    return key


def build_chat_context(
    request: Request,
    body: ChatRequest,
    key: KeyRecord = Depends(authenticate),
    x_chilman_purpose: Annotated[str | None, Header()] = None,
    x_chilman_user: Annotated[str | None, Header()] = None,
    x_chilman_session: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),
) -> RequestContext:
    if not x_chilman_purpose or not x_chilman_user:
        raise ChilmanError(status_code=422, reason="bad_request")
    _check(_SESSION_OR_PURPOSE, x_chilman_purpose)
    _check(_USER, x_chilman_user)
    session_id = x_chilman_session or request.state.request_id
    _check(_SESSION_OR_PURPOSE, session_id)
    total = sum(len(message.content) for message in body.messages)
    if total > MAX_TOTAL_CONTENT:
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
    _check(_USER, user_ref)
    return RequestContext(
        request_id=request.state.request_id,
        app_id=key.app_id,
        user_hash=hash_user(settings.chilman_hash_secret, key.app_id, user_ref),
        user_ref=user_ref,
        purpose="erasure",
        session_id=request.state.request_id,
    )


def build_consent_context(
    request: Request,
    user_ref: str,
    purpose: str,
    key: KeyRecord = Depends(authenticate),
    settings: Settings = Depends(get_settings),
) -> RequestContext:
    _check(_USER, user_ref)
    _check(_SESSION_OR_PURPOSE, purpose)
    return RequestContext(
        request_id=request.state.request_id,
        app_id=key.app_id,
        user_hash=hash_user(settings.chilman_hash_secret, key.app_id, user_ref),
        user_ref=user_ref,
        purpose=purpose,
        session_id=request.state.request_id,
    )
