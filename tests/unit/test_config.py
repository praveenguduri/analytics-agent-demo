"""Application configuration tests."""

from typing import Any

from northwind_agent.core.config import Settings


def build_settings(**overrides: object) -> Settings:
    values: dict[str, Any] = {
        "postgres_dsn": "postgresql://agent:secret@localhost:5432/northwind",
        "neo4j_uri": "bolt://localhost:7687",
        "neo4j_username": "neo4j",
        "neo4j_password": "secret",
        "model_base_url": "http://localhost:8080/v1",
        "model_api_key": "secret",
        "langfuse_host": "http://localhost:3000",
        "langfuse_public_key": "public",
        "langfuse_secret_key": "secret",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_settings_use_expected_defaults() -> None:
    settings = build_settings()

    assert settings.app_env == "development"
    assert settings.app_host == "127.0.0.1"
    assert settings.app_port == 8000
    assert settings.app_reload is False
    assert settings.model_name == "gpt-oss-120b"
    assert settings.model_timeout_seconds == 60
    assert settings.llm_planner_enabled is True


def test_settings_keep_secrets_masked() -> None:
    settings = build_settings()

    assert str(settings.postgres_dsn) == "**********"
    assert settings.postgres_dsn.get_secret_value().startswith("postgresql://")
