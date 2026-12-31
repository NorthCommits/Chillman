import os
from dataclasses import dataclass, field

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
from pydantic import SecretStr

from app.api.dependencies import get_aws_session, get_model_client
from app.apps.keys import KeyStore
from app.consent.store import ConsentStore
from app.core.identity import hash_user
from app.core.settings import Settings, get_settings
from app.llm.client import ChatMessage, ModelReply
from app.main import create_app

MAIN_TABLE = "chilman-main-test"
KEYS_TABLE = "chilman-keys-test"
ARCHIVE_BUCKET = "chilman-archive-test"
TEST_REGION = "ap-south-1"


@pytest.fixture(scope="session", autouse=True)
def _default_test_env() -> None:
    os.environ.setdefault("AWS_REGION", TEST_REGION)
    os.environ.setdefault("CHILMAN_MODEL_ID", "openai/gpt-oss-20b")
    os.environ.setdefault("CHILMAN_MAIN_TABLE", MAIN_TABLE)
    os.environ.setdefault("CHILMAN_KEYS_TABLE", KEYS_TABLE)
    os.environ.setdefault("CHILMAN_HASH_SECRET", "x" * 64)
    os.environ.setdefault("CHILMAN_LOG_FILE", "")
    os.environ.setdefault("CHILMAN_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    os.environ.setdefault("CHILMAN_ARCHIVE_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    os.environ.setdefault("CHILMAN_ARCHIVE_BUCKET", ARCHIVE_BUCKET)
    os.environ.setdefault("CHILMAN_LLM_BASE_URL", "https://llm.example/v1")
    os.environ.setdefault("CHILMAN_LLM_API_KEY", "test-llm-key")


@dataclass
class AwsFixture:
    session: boto3.Session
    main_table: str
    keys_table: str
    archive_bucket: str
    user_key_id: str
    archive_key_id: str


@dataclass
class FakeModelClient:
    reply_text: str = "ok"
    input_tokens: int = 5
    output_tokens: int = 5
    received: list[list[ChatMessage]] = field(default_factory=list)
    raise_on_call: Exception | None = None

    def reply_with(self, text: str, input_tokens: int = 5, output_tokens: int = 5) -> None:
        self.reply_text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply:
        if self.raise_on_call is not None:
            raise self.raise_on_call
        self.received.append(list(messages))
        return ModelReply(
            text=self.reply_text,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
        )


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    get_settings.cache_clear()
    return Settings(
        _env_file=None,
        aws_profile=None,
        aws_region=TEST_REGION,
        chilman_model_id="openai/gpt-oss-20b",
        chilman_main_table=MAIN_TABLE,
        chilman_keys_table=KEYS_TABLE,
        chilman_hash_secret=SecretStr("0" * 64),
        chilman_kms_key_id="alias/chilman-user-test",
        chilman_archive_kms_key_id="alias/chilman-archive-test",
        chilman_archive_bucket=ARCHIVE_BUCKET,
        chilman_model_provider="openai_compatible",
        chilman_llm_base_url="https://llm.example/v1",
        chilman_llm_api_key=SecretStr("test-llm-key"),
    )


@pytest.fixture
def aws(settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", TEST_REGION)

    with mock_aws():
        session = boto3.Session(region_name=TEST_REGION)
        dynamodb = session.client("dynamodb")
        dynamodb.create_table(
            TableName=MAIN_TABLE,
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
                {"AttributeName": "gsi_pk", "AttributeType": "S"},
                {"AttributeName": "gsi_sk", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "user-time-index",
                    "KeySchema": [
                        {"AttributeName": "gsi_pk", "KeyType": "HASH"},
                        {"AttributeName": "gsi_sk", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        dynamodb.create_table(
            TableName=KEYS_TABLE,
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )

        kms = session.client("kms")
        user_key = kms.create_key(Description="chilman user data keys")["KeyMetadata"]["KeyId"]
        archive_key = kms.create_key(Description="chilman archive key")["KeyMetadata"]["KeyId"]
        kms.create_alias(AliasName="alias/chilman-user-test", TargetKeyId=user_key)
        kms.create_alias(AliasName="alias/chilman-archive-test", TargetKeyId=archive_key)

        s3 = session.client("s3")
        s3.create_bucket(
            Bucket=ARCHIVE_BUCKET,
            CreateBucketConfiguration={"LocationConstraint": TEST_REGION},
        )

        yield AwsFixture(
            session=session,
            main_table=MAIN_TABLE,
            keys_table=KEYS_TABLE,
            archive_bucket=ARCHIVE_BUCKET,
            user_key_id=user_key,
            archive_key_id=archive_key,
        )


@pytest.fixture
def fake_model() -> FakeModelClient:
    return FakeModelClient()


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


@pytest.fixture
def app_client(settings: Settings, aws: AwsFixture, fake_model: FakeModelClient) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_aws_session] = lambda: aws.session
    app.dependency_overrides[get_model_client] = lambda: fake_model
    return TestClient(app, raise_server_exceptions=False)


@dataclass
class ConsentedAccess:
    headers: dict[str, str]
    api_key: str
    app_id: str
    user_ref: str
    user_hash: str
    purpose: str


@pytest.fixture
def consented_access(settings: Settings, aws: AwsFixture) -> ConsentedAccess:
    keys = KeyStore(session=aws.session, table_name=settings.chilman_main_table)
    api_key = keys.create(app_id="app-1", owner_id="dev-1", requests_per_minute=60)
    user_ref = "alice"
    user_hash = hash_user(settings.chilman_hash_secret, "app-1", user_ref)
    consent = ConsentStore(session=aws.session, table_name=settings.chilman_main_table)
    consent.grant(user_hash, "support")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "X-Chilman-Purpose": "support",
        "X-Chilman-User": user_ref,
    }
    return ConsentedAccess(
        headers=headers,
        api_key=api_key,
        app_id="app-1",
        user_ref=user_ref,
        user_hash=user_hash,
        purpose="support",
    )


@pytest.fixture
def consented_headers(consented_access: ConsentedAccess) -> dict[str, str]:
    return consented_access.headers
