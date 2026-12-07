from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PSYCOPG_SCHEME = "postgresql+psycopg://"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "production"] = "local"
    cors_origins: str = "http://localhost:3000"
    database_url: str
    supabase_url: str
    supabase_jwt_secret: str = ""
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = ""
    gemini_api_key: str = ""
    gemini_tier: Literal["free", "paid"] = "free"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    token_encryption_key: str = ""
    job_secret: str = ""
    app_url: str = "http://localhost:3000"

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Supabase hands out postgresql:// URLs; SQLAlchemy needs the driver named.
        for scheme in ("postgresql://", "postgres://"):
            if value.startswith(scheme):
                return _PSYCOPG_SCHEME + value[len(scheme) :]
        return value

    @property
    def push_configured(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key and self.vapid_subject)

    @property
    def gmail_configured(self) -> bool:
        return all(
            (
                self.google_client_id,
                self.google_client_secret,
                self.google_redirect_uri,
                self.token_encryption_key,
            )
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
