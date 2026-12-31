from pydantic import SecretStr

from app.core.settings import Settings


def _base(**overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        aws_profile=None,
        aws_region="ap-south-1",
        chilman_model_id="openai.gpt-oss-20b-1:0",
        chilman_main_table="main",
        chilman_keys_table="keys",
        chilman_hash_secret=SecretStr("0" * 64),
        chilman_kms_key_id="alias/user",
        chilman_archive_kms_key_id="alias/archive",
        chilman_archive_bucket="bucket",
        chilman_model_provider="bedrock",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_model_region_defaults_to_aws_region() -> None:
    assert _base().model_region == "ap-south-1"


def test_model_region_overrides_when_set() -> None:
    assert _base(chilman_model_region="us-west-2").model_region == "us-west-2"
