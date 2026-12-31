import pytest
from pydantic import SecretStr, ValidationError

from app.core.settings import Settings


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "CHILMAN_MODEL_PROVIDER",
        "CHILMAN_LLM_BASE_URL",
        "CHILMAN_LLM_API_KEY",
        "CHILMAN_LLM_API_KEY_PARAMETER",
    ):
        monkeypatch.delenv(name, raising=False)


def _base(**overrides) -> Settings:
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
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_default_provider_is_openai_compatible(monkeypatch) -> None:
    _clear_env(monkeypatch)
    settings = _base(
        chilman_llm_base_url="https://llm.example/v1",
        chilman_llm_api_key=SecretStr("k"),
    )
    assert settings.chilman_model_provider == "openai_compatible"


def test_openai_compatible_requires_base_url(monkeypatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        _base(chilman_llm_api_key=SecretStr("k"))


def test_openai_compatible_requires_api_key(monkeypatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        _base(chilman_llm_base_url="https://llm.example/v1")


def test_bedrock_provider_needs_no_llm_fields(monkeypatch) -> None:
    _clear_env(monkeypatch)
    settings = _base(chilman_model_provider="bedrock")
    assert settings.chilman_llm_base_url is None
    assert settings.chilman_llm_api_key is None


def test_unknown_provider_rejected(monkeypatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        _base(
            chilman_model_provider="other",
            chilman_llm_base_url="x",
            chilman_llm_api_key=SecretStr("k"),
        )
