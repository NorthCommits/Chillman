import os
from dataclasses import dataclass

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
from pydantic import SecretStr

from app.core.settings import Settings, get_settings
from app.main import create_app

MAIN_TABLE = "chilman-main-test"
KEYS_TABLE = "chilman-keys-test"
ARCHIVE_BUCKET = "chilman-archive-test"
TEST_REGION = "ap-south-1"


@pytest.fixture(scope="session", autouse=True)
def _default_test_env() -> None:
    os.environ.setdefault("AWS_REGION", TEST_REGION)
    os.environ.setdefault("CHILMAN_MODEL_ID", "openai.gpt-oss-20b-1:0")
    os.environ.setdefault("CHILMAN_MAIN_TABLE", MAIN_TABLE)
    os.environ.setdefault("CHILMAN_KEYS_TABLE", KEYS_TABLE)
    os.environ.setdefault("CHILMAN_HASH_SECRET", "x" * 64)
    os.environ.setdefault("CHILMAN_LOG_FILE", "")
    os.environ.setdefault("CHILMAN_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    os.environ.setdefault("CHILMAN_ARCHIVE_KMS_KEY_ID", "arn:aws:kms:ap-south-1:000000000000:key/test")
    os.environ.setdefault("CHILMAN_ARCHIVE_BUCKET", ARCHIVE_BUCKET)


@dataclass
class AwsFixture:
    session: boto3.Session
    main_table: str
    keys_table: str
    archive_bucket: str
    user_key_id: str
    archive_key_id: str


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    get_settings.cache_clear()
    return Settings(
        aws_profile=None,
        aws_region=TEST_REGION,
        chilman_model_id="openai.gpt-oss-20b-1:0",
        chilman_main_table=MAIN_TABLE,
        chilman_keys_table=KEYS_TABLE,
        chilman_hash_secret=SecretStr("0" * 64),
        chilman_kms_key_id="alias/chilman-user-test",
        chilman_archive_kms_key_id="alias/chilman-archive-test",
        chilman_archive_bucket=ARCHIVE_BUCKET,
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
def client(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)
