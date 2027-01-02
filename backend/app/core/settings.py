from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["openai_compatible", "bedrock"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="forbid")

    aws_profile: str | None = None
    aws_region: str
    chilman_model_id: str
    chilman_main_table: str
    chilman_keys_table: str
    chilman_hash_secret: SecretStr
    chilman_kms_key_id: str
    chilman_archive_kms_key_id: str
    chilman_archive_bucket: str
    chilman_log_file: str = ""
    chilman_hash_secret_parameter: str | None = None
    chilman_model_region: str | None = None
    chilman_model_provider: ProviderName = "openai_compatible"
    chilman_llm_base_url: str | None = None
    chilman_llm_api_key: SecretStr | None = None
    chilman_llm_api_key_parameter: str | None = None
    chilman_playground_ip_limit_per_minute: int = 5
    chilman_playground_ip_limit_per_day: int = 30
    chilman_playground_model_limit_per_day: int = 300

    @model_validator(mode="after")
    def _check_openai_compatible_configured(self) -> "Settings":
        if self.chilman_model_provider == "openai_compatible":
            if not self.chilman_llm_base_url:
                raise ValueError("chilman_llm_base_url is required when provider is openai_compatible")
            if self.chilman_llm_api_key is None:
                raise ValueError("chilman_llm_api_key is required when provider is openai_compatible")
        return self

    @property
    def model_region(self) -> str:
        return self.chilman_model_region or self.aws_region


@lru_cache
def get_settings() -> Settings:
    return Settings()
