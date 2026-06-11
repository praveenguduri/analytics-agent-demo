"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated process configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_reload: bool = False

    postgres_dsn: SecretStr
    analytics_database_role: str = "northwind_agent_readonly"

    neo4j_uri: str
    neo4j_username: str
    neo4j_password: SecretStr

    model_base_url: str
    model_api_key: SecretStr
    model_name: str = "gpt-oss-120b"
    model_timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    llm_planner_enabled: bool = True

    langfuse_host: str
    langfuse_public_key: SecretStr
    langfuse_secret_key: SecretStr

    service_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    session_ttl_seconds: int = Field(default=3_600, ge=60, le=86_400)

    @field_validator("postgres_dsn")
    @classmethod
    def validate_postgres_dsn(cls, value: SecretStr) -> SecretStr:
        """Require an explicit PostgreSQL URI."""

        raw_value = value.get_secret_value()
        if not raw_value.startswith(("postgres://", "postgresql://")):
            raise ValueError("POSTGRES_DSN must contain a PostgreSQL URI")
        return value


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """Load and cache settings for the current process."""

    return Settings()
