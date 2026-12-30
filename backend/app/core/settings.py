from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @property
    def model_region(self) -> str:
        return self.chilman_model_region or self.aws_region


@lru_cache
def get_settings() -> Settings:
    return Settings()
