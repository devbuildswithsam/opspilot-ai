import pytest
from pydantic import ValidationError

from app.core.config import Settings

DB_ENV_VARS = [
    "APP_ENV",
    "APP_NAME",
    "DATABASE_URL",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "AUDIT_DEFAULT_ACTOR",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test here from a clean environment (CI sets DATABASE_URL)."""
    for name in DB_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings() -> Settings:
    return Settings(_env_file=None)  # ignore any local .env file


def test_settings_defaults() -> None:
    settings = make_settings()

    assert settings.app_name == "OpsPilot AI"
    assert settings.app_env == "development"


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")

    assert make_settings().app_env == "test"


def test_empty_settings_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    # A fresh copy of .env.example has empty values like `APP_ENV=`.
    monkeypatch.setenv("APP_ENV", "")
    monkeypatch.setenv("POSTGRES_USER", "")

    settings = make_settings()

    assert settings.app_env == "development"
    assert settings.postgres_user == "opspilot"


def test_database_url_built_from_postgres_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:word/1")  # special characters
    monkeypatch.setenv("POSTGRES_DB", "ops")
    monkeypatch.setenv("POSTGRES_HOST", "db")

    url = make_settings().sqlalchemy_database_url

    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "alice",
        "p@ss:word/1",
        "db",
        5432,
        "ops",
    )


def test_database_url_takes_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@dbhost:6543/prod")
    monkeypatch.setenv("POSTGRES_HOST", "ignored")

    url = make_settings().sqlalchemy_database_url

    assert url.host == "dbhost"
    assert url.port == 6543


def test_plain_postgresql_url_uses_psycopg_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@dbhost/ops")

    assert make_settings().sqlalchemy_database_url.drivername == "postgresql+psycopg"


def test_password_is_hidden_when_printed() -> None:
    assert "opspilot" not in repr(make_settings().postgres_password)


def test_production_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(ValidationError, match="DATABASE_URL must be set"):
        make_settings()


def test_audit_actor_default_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    assert make_settings().audit_default_actor == "local-engineer"

    monkeypatch.setenv("AUDIT_DEFAULT_ACTOR", "ops-team")
    assert make_settings().audit_default_actor == "ops-team"


def test_production_with_database_url_is_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@dbhost/ops")

    assert make_settings().app_env == "production"
