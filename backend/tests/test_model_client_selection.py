import boto3
from pydantic import SecretStr

from app.api.dependencies import get_model_client
from app.core.settings import Settings
from app.llm.client import BedrockModelClient
from app.llm.openai_compatible import OpenAICompatibleModelClient


def _settings(**overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        aws_profile=None,
        aws_region="ap-south-1",
        chilman_model_id="openai/gpt-oss-20b",
        chilman_main_table="main",
        chilman_keys_table="keys",
        chilman_hash_secret=SecretStr("0" * 64),
        chilman_kms_key_id="alias/user",
        chilman_archive_kms_key_id="alias/archive",
        chilman_archive_bucket="bucket",
        chilman_model_provider="openai_compatible",
        chilman_llm_base_url="https://llm.example/v1",
        chilman_llm_api_key=SecretStr("test-llm-key"),
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_selects_openai_compatible_by_default() -> None:
    client = get_model_client(settings=_settings(), session=boto3.Session(region_name="ap-south-1"))
    assert isinstance(client, OpenAICompatibleModelClient)


def test_selects_bedrock_when_provider_is_bedrock() -> None:
    client = get_model_client(
        settings=_settings(
            chilman_model_provider="bedrock",
            chilman_model_id="openai.gpt-oss-20b-1:0",
            chilman_llm_base_url=None,
            chilman_llm_api_key=None,
        ),
        session=boto3.Session(region_name="ap-south-1"),
    )
    assert isinstance(client, BedrockModelClient)
